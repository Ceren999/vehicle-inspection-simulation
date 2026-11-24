"""Shared scenario summaries, independent contrasts, tables, and plots."""

from collections.abc import Iterable, Mapping
from math import isfinite, sqrt
from numbers import Integral, Real
from pathlib import Path
from statistics import mean, stdev, variance
from typing import TYPE_CHECKING

import numpy as np
import pandas as pd
from scipy.stats import t

from .confidence_intervals import confidence_interval

if TYPE_CHECKING:
    from matplotlib.figure import Figure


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


def _metric_values(runs: pd.DataFrame, metric: str, scenario: str) -> list[float]:
    if metric not in runs.columns:
        raise ValueError(f"{scenario} is missing required model metric {metric!r}")
    values = runs[metric].tolist()
    if any(
        isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value)
        for value in values
    ):
        raise ValueError(f"{scenario} metric {metric!r} requires finite numeric observations")
    return [float(value) for value in values]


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


_METADATA = ["scenario", "replication", "seed"]


def replication_table(data: Mapping[str, pd.DataFrame] | pd.DataFrame) -> pd.DataFrame:
    """Copy labeled runs or combine a mapping from scenario names to C1 frames.

    Metadata columns come first. Metric columns retain their numeric values.
    Each scenario must contain runs with distinct replication numbers and seeds.
    """
    if isinstance(data, pd.DataFrame):
        runs = data.copy()
    else:
        if not isinstance(data, Mapping) or not data:
            raise ValueError("provide a labeled DataFrame or a nonempty scenario mapping")
        frames = []
        for scenario, frame in data.items():
            if not isinstance(frame, pd.DataFrame) or "scenario" in frame:
                raise ValueError("scenario mappings must contain unlabeled C1 DataFrames")
            if frame.empty or not frame.columns.is_unique or not {"replication", "seed"}.issubset(frame.columns):
                raise ValueError(f"scenario {scenario!r} requires rows and unique replication and seed columns")
            # Preserve booleans for validation instead of letting concat turn them into 0/1.
            boolean_columns = frame.select_dtypes(include="bool").columns
            frame = frame.astype(dict.fromkeys(boolean_columns, object))
            frames.append(frame.assign(scenario=scenario))
        runs = pd.concat(frames, ignore_index=True)

    if runs.empty or not runs.columns.is_unique or not set(_METADATA).issubset(runs.columns):
        raise ValueError("runs must contain rows and unique scenario, replication, and seed columns")
    if not runs["scenario"].map(lambda name: isinstance(name, str) and bool(name.strip())).all():
        raise ValueError("scenario labels must be nonempty strings")
    for column, minimum in (("replication", 1), ("seed", 0)):
        if not runs[column].map(
            lambda value: isinstance(value, Integral) and not isinstance(value, bool) and value >= minimum
        ).all():
            raise ValueError(f"{column} must contain integers of at least {minimum}")
        if runs.duplicated(["scenario", column]).any():
            raise ValueError(f"{column} must be unique within each scenario")

    metrics = runs.columns.drop(_METADATA)
    if not len(metrics) or not all(isinstance(metric, str) and metric.strip() for metric in metrics):
        raise ValueError("runs must contain named metric columns")
    return runs.loc[:, [*_METADATA, *metrics]].reset_index(drop=True)


def _scenario_samples(runs, metrics, conf):
    if isinstance(conf, bool) or not isinstance(conf, Real) or not 0 < conf < 1:
        raise ValueError("conf must be a number strictly between 0 and 1")
    available = runs.columns.drop(_METADATA)
    if metrics is None:
        selected = list(available)
    else:
        selected = [metrics] if isinstance(metrics, str) else list(metrics)
    if (
        not selected
        or any(not isinstance(metric, str) or metric not in available for metric in selected)
        or len(set(selected)) != len(selected)
    ):
        raise ValueError("metrics must select distinct existing model metric columns")

    samples = {}
    for scenario, group in runs.groupby("scenario", sort=False):
        if len(group) < 2:
            raise ValueError(f"scenario {scenario!r} requires at least two replications")
        samples[scenario] = {metric: _metric_values(group, metric, scenario) for metric in selected}
    return samples


def summarize_scenarios(
    data: Mapping[str, pd.DataFrame] | pd.DataFrame,
    *,
    metrics: Iterable[str] | str | None = None,
    conf: float = 0.95,
) -> pd.DataFrame:
    """Return numeric sample statistics and C2 intervals per scenario and metric.

    Selected metrics require at least two finite numeric observations in each
    scenario. Unknown metric units are represented by None.
    """
    samples = _scenario_samples(replication_table(data), metrics, conf)
    rows = []
    for scenario, scenario_metrics in samples.items():
        for metric, values in scenario_metrics.items():
            interval = confidence_interval(values, conf)
            rows.append({
                "scenario": scenario,
                "metric": metric,
                "n": interval.n,
                "mean": interval.mean,
                "sample_std": stdev(values),
                "ci_lower": interval.lower,
                "ci_upper": interval.upper,
                "ci_half_width": interval.half_width,
                "confidence_level": float(conf),
                "unit": _METRICS.get(metric, (None, None))[1],
            })
    return pd.DataFrame(rows)


def compare_scenarios(
    data: Mapping[str, pd.DataFrame] | pd.DataFrame,
    baseline: str,
    *,
    metrics: Iterable[str] | str | None = None,
    conf: float = 0.95,
) -> pd.DataFrame:
    """Compare each other scenario with baseline using independent Welch intervals.

    Differences are alternative minus baseline, in the original units. Relative
    percent change is undefined for zero baselines and unknown metric scales.
    Each contrasted seed set must be disjoint from the baseline seed set.
    """
    runs = replication_table(data)
    seeds = runs.groupby("scenario", sort=False)["seed"].agg(set)
    if not isinstance(baseline, str) or baseline not in seeds or len(seeds) < 2:
        raise ValueError("name an existing baseline and provide at least one alternative")
    for alternative in seeds.index.drop(baseline):
        if not seeds[baseline].isdisjoint(seeds[alternative]):
            raise ValueError(f"{baseline!r} and {alternative!r} must have disjoint seed sets")

    samples = _scenario_samples(runs, metrics, conf)
    base_metrics = samples.pop(baseline)
    base_means = {metric: mean(values) for metric, values in base_metrics.items()}
    rows = []
    for alternative, alternative_metrics in samples.items():
        for metric, values in alternative_metrics.items():
            baseline_mean = base_means[metric]
            alternative_mean = mean(values)
            difference = alternative_mean - baseline_mean
            half_width = _welch_half_width(base_metrics[metric], values, conf)
            unit = _METRICS.get(metric, (None, None))[1]
            rows.append({
                "baseline_scenario": baseline,
                "alternative_scenario": alternative,
                "metric": metric,
                "baseline_mean": baseline_mean,
                "alternative_mean": alternative_mean,
                "difference": difference,
                "percent_change": 100 * difference / baseline_mean if baseline_mean and unit else np.nan,
                "difference_ci_lower": difference - half_width,
                "difference_ci_upper": difference + half_width,
                "confidence_level": float(conf),
                "unit": unit,
            })
    return pd.DataFrame(rows)


def format_table(table: pd.DataFrame, decimals: int = 3) -> pd.DataFrame:
    """Return a display copy with rounded cells and percentage/rate labels."""
    if isinstance(decimals, bool) or not isinstance(decimals, Integral) or decimals < 0:
        raise ValueError("decimals must be a nonnegative integer")
    formatted = table.copy()
    proportions = table["unit"].eq("proportion")
    point_columns = {
        "difference", "difference_ci_lower", "difference_ci_upper", "sample_std", "ci_half_width",
    }
    for column in table.select_dtypes(include="number"):
        if column in {"n", "replication", "seed"}:
            continue
        if column == "confidence_level":
            formatted[column] = table[column].map(lambda value: f"{value:.{decimals}%}")
        elif column == "percent_change":
            formatted[column] = table[column].map(
                lambda value: "—" if pd.isna(value) else f"{value:.{decimals}f}%"
            )
        else:
            suffix = " pp" if column in point_columns else "%"
            formatted[column] = [
                "—" if pd.isna(value) else
                f"{100 * value:.{decimals}f}{suffix}" if is_proportion else f"{value:.{decimals}f}"
                for value, is_proportion in zip(table[column], proportions)
            ]
    formatted["unit"] = table["unit"].replace({"proportion": "percent"}).fillna("—")
    return formatted.rename(columns=lambda column: column.replace("_", " ").capitalize())


def prepare_plot_data(table: pd.DataFrame, metric: str) -> pd.DataFrame:
    """Select a single metric with a common unit and confidence level for plotting."""
    selected = table.loc[table["metric"] == metric].copy()
    if selected.empty:
        raise ValueError(f"no plot data for metric {metric!r}")
    if selected["unit"].nunique(dropna=False) != 1 or selected["confidence_level"].nunique() != 1:
        raise ValueError("plot data must share a unit and confidence level")
    return selected


def plot_scenario_means(summary: pd.DataFrame, metric: str, *, colors=None) -> "Figure":
    """Return a figure with scenario means and two-sided t intervals."""
    from matplotlib import pyplot as plt

    data = prepare_plot_data(summary, metric)
    title = _METRICS.get(metric, (metric, None))[0]
    confidence = data["confidence_level"].iloc[0]
    unit = data["unit"].iloc[0]
    figure, ax = plt.subplots(layout="constrained")
    ax.bar(data["scenario"], data["mean"], yerr=data["ci_half_width"], capsize=6, color=colors)
    ax.set_title(f"{title}\nMeans with {confidence:.0%} confidence intervals")
    ax.set_ylabel(unit.capitalize() if pd.notna(unit) else "Unit unspecified")
    return figure


def plot_scenario_differences(comparison: pd.DataFrame, metric: str) -> "Figure":
    """Return a zero-referenced figure with alternative-minus-baseline Welch intervals."""
    from matplotlib import pyplot as plt

    data = prepare_plot_data(comparison, metric)
    title = _METRICS.get(metric, (metric, None))[0]
    confidence = data["confidence_level"].iloc[0]
    unit = data["unit"].iloc[0]
    values = data["difference"]
    error = np.vstack((values - data["difference_ci_lower"], data["difference_ci_upper"] - values))
    labels = data["alternative_scenario"] + " − " + data["baseline_scenario"]
    figure, ax = plt.subplots(layout="constrained")
    ax.errorbar(values.to_numpy(), labels.tolist(), xerr=error, fmt="o", capsize=6)
    ax.axvline(0, color="0.4", linestyle="--")
    ax.set_title(f"{title}\nDifferences with {confidence:.0%} Welch intervals")
    ax.set_xlabel(unit.capitalize() if pd.notna(unit) else "Unit unspecified")
    return figure


def export_analysis_csv(
    output_dir: str | Path,
    replications: pd.DataFrame,
    summary: pd.DataFrame,
    comparison: pd.DataFrame,
) -> dict[str, Path]:
    """Write three UTF-8 tables using exclusive creation and return their paths."""
    directory = Path(output_dir)
    directory.mkdir(parents=True, exist_ok=True)
    tables = {
        "replication_results": replications,
        "scenario_summary": summary,
        "scenario_comparison": comparison,
    }
    paths = {name: directory / f"{name}.csv" for name in tables}
    for path in paths.values():
        if path.exists():
            raise FileExistsError(f"analysis CSV already exists: {path}")

    created = []
    try:
        for name, frame in tables.items():
            path = paths[name]
            with path.open("x", encoding="utf-8", newline="") as file:
                created.append(path)
                frame.to_csv(file, index=False)
    except Exception:
        for path in created:
            path.unlink()
        raise
    return paths
