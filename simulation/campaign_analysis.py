"""Compare baseline and pre-inspection campaign scenarios with independent runs."""

from dataclasses import dataclass, replace
from math import sqrt
from numbers import Integral, Real
from statistics import variance

import numpy as np
import pandas as pd
from scipy.stats import t

from .confidence_intervals import confidence_interval
from .config import SimulationConfig
from .replications import replicate


_STATIONS = ("registration", "emissions", "brake_suspension", "adjustment")
_METRICS = {
    "avg_time_in_system": ("Average time in system", "minutes"),
    "avg_time_in_system_passed_direct": ("Average time in system, direct pass", "minutes"),
    "avg_time_in_system_passed_retest": ("Average time in system, re-test pass", "minutes"),
    "avg_time_in_system_rejected": ("Average time in system, rejected", "minutes"),
    "avg_number_in_system": ("Average number in system", "vehicles"),
    "simulation_duration_minutes": ("Observation period", "minutes"),
    "rejection_rate": ("Rejection rate", "proportion"),
    "vehicles_arrived": ("Vehicles admitted and processed", "vehicles per run"),
    "vehicles_passed_direct": ("Vehicles passed directly", "vehicles per run"),
    "vehicles_passed_retest": ("Vehicles passed after re-test", "vehicles per run"),
    "vehicles_rejected": ("Vehicles rejected", "vehicles per run"),
    **{f"avg_delay_{station}": (f"Mean visit wait, {station}", "minutes") for station in _STATIONS},
    **{f"avg_queue_length_{station}": (f"Average queue length, {station}", "vehicles") for station in _STATIONS},
    **{f"utilization_{station}": (f"Resource utilization, {station}", "proportion") for station in _STATIONS},
}


@dataclass(frozen=True, eq=False)
class CampaignResult:
    """Replication rows, scenario summaries, and campaign-minus-baseline comparisons."""

    replications: pd.DataFrame
    summary: pd.DataFrame
    comparison: pd.DataFrame


def campaign_configs(config: SimulationConfig) -> tuple[SimulationConfig, SimulationConfig]:
    """Return baseline and campaign configurations in that order."""
    if not isinstance(config, SimulationConfig):
        raise TypeError("config must be a SimulationConfig")
    baseline = replace(
        config,
        first_emissions_failure_probability=0.15,
        first_brake_suspension_failure_probability=0.10,
        retest_failure_probability=0.20,
    )
    campaign = replace(
        baseline,
        first_emissions_failure_probability=0.075,
        first_brake_suspension_failure_probability=0.05,
    )
    return baseline, campaign


def _metric_values(runs: pd.DataFrame, metric: str, scenario: str) -> list[float]:
    if metric not in runs.columns:
        raise ValueError(f"{scenario} is missing required model metric {metric!r}")
    values = runs[metric]
    if values.dtype.kind not in "iuf" or not np.isfinite(values.to_numpy(dtype=float, na_value=np.nan)).all():
        raise ValueError(f"{scenario} metric {metric!r} requires finite numeric observations")
    return values.astype(float).tolist()


def _welch_half_width(baseline: list[float], campaign: list[float], conf: float) -> float:
    baseline_component = variance(baseline) / len(baseline)
    campaign_component = variance(campaign) / len(campaign)
    total = baseline_component + campaign_component
    if total == 0:
        return 0.0
    # Normalize before squaring to keep the degrees-of-freedom calculation stable.
    df = 1 / (
        (baseline_component / total) ** 2 / (len(baseline) - 1)
        + (campaign_component / total) ** 2 / (len(campaign) - 1)
    )
    return float(t.isf((1 - conf) / 2, df=df) * sqrt(total))


def run_campaign_analysis(
    config: SimulationConfig,
    n: int = 30,
    *,
    baseline_seed: int = 1000,
    campaign_seed: int | None = None,
    conf: float = 0.95,
) -> CampaignResult:
    """Run n replications per scenario and compare model metrics.

    Each seed is the scenario's root plus its zero-based run offset. The
    default campaign root follows the baseline seed range. Explicit ranges
    must be disjoint. The comparison reports campaign minus baseline in the
    metric's units, relative percentage change when the baseline is nonzero,
    and an independent-sample Welch interval for the signed difference.
    """
    if isinstance(n, bool) or not isinstance(n, Integral) or n < 2:
        raise ValueError("n must be an integer of at least two")
    if isinstance(conf, bool) or not isinstance(conf, Real) or not 0 < conf < 1:
        raise ValueError("conf must be a number strictly between 0 and 1")
    if isinstance(baseline_seed, bool) or not isinstance(baseline_seed, Integral) or baseline_seed < 0:
        raise ValueError("baseline_seed must be a nonnegative integer")
    n = int(n)
    baseline_seed = int(baseline_seed)
    if campaign_seed is None:
        campaign_seed = baseline_seed + n
    if isinstance(campaign_seed, bool) or not isinstance(campaign_seed, Integral) or campaign_seed < 0:
        raise ValueError("campaign_seed must be a nonnegative integer")
    campaign_seed = int(campaign_seed)
    if abs(campaign_seed - baseline_seed) < n:
        raise ValueError("baseline and campaign seed ranges must be disjoint")

    baseline_config, campaign_config = campaign_configs(config)
    baseline = replicate(baseline_config, n, base_seed=baseline_seed)
    campaign = replicate(campaign_config, n, base_seed=campaign_seed)
    baseline.insert(0, "scenario", "baseline")
    campaign.insert(0, "scenario", "campaign")

    summary_rows = []
    comparison_rows = []
    for metric, (_, unit) in _METRICS.items():
        baseline_values = _metric_values(baseline, metric, "baseline")
        campaign_values = _metric_values(campaign, metric, "campaign")
        baseline_ci = confidence_interval(baseline_values, conf)
        campaign_ci = confidence_interval(campaign_values, conf)
        metadata = {"metric": metric, "unit": unit, "confidence_level": float(conf)}
        for scenario, interval in (("baseline", baseline_ci), ("campaign", campaign_ci)):
            summary_rows.append({"scenario": scenario, **metadata, **interval._asdict()})

        difference = campaign_ci.mean - baseline_ci.mean
        half_width = _welch_half_width(baseline_values, campaign_values, conf)
        comparison_rows.append({
            **metadata,
            "baseline_mean": baseline_ci.mean,
            "campaign_mean": campaign_ci.mean,
            "absolute_change": difference,
            "percentage_change": 100 * difference / baseline_ci.mean if baseline_ci.mean else np.nan,
            "difference_ci_lower": difference - half_width,
            "difference_ci_upper": difference + half_width,
        })

    return CampaignResult(
        replications=pd.concat([baseline, campaign], ignore_index=True),
        summary=pd.DataFrame(summary_rows),
        comparison=pd.DataFrame(comparison_rows),
    )


def plot_campaign_metric(result: CampaignResult, metric: str):
    """Return a Matplotlib figure with the two means and scenario t intervals."""
    if metric not in _METRICS:
        raise ValueError(f"unknown campaign metric: {metric!r}")
    from matplotlib import pyplot as plt

    summary = result.summary.loc[result.summary["metric"] == metric]
    title, unit = _METRICS[metric]
    confidence = summary["confidence_level"].iloc[0]
    figure, ax = plt.subplots(layout="constrained")
    ax.bar(
        summary["scenario"].str.capitalize(),
        summary["mean"],
        yerr=summary["half_width"],
        capsize=6,
        color=["#4477AA", "#228855"],
    )
    ax.set_title(f"{title}\nMeans with {confidence:.0%} confidence intervals")
    ax.set_ylabel(unit.capitalize())
    return figure
