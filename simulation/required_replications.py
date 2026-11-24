"""Estimate and check replication counts for an absolute precision target."""

from dataclasses import dataclass
from fractions import Fraction
from math import ceil, isfinite
from numbers import Integral, Real
from statistics import stdev

import pandas as pd

from .confidence_intervals import ConfidenceInterval, confidence_interval
from .config import SimulationConfig
from .replications import replicate


@dataclass(frozen=True, eq=False)
class RequiredReplicationsResult:
    """Pilot estimate, final interval, and all completed replication rows.

    The pilot estimate includes the pilot runs and may exceed the execution
    limit. The first `pilot_replications` rows of `replication_results`
    contain the original pilot sample. `pilot_interval` summarizes that sample.
    """

    metric_name: str
    confidence_level: float
    target_half_width: float
    pilot_replications: int
    estimated_required_replications: int
    actual_replications: int
    sample_mean: float
    sample_standard_deviation: float
    confidence_interval_lower: float
    confidence_interval_upper: float
    achieved_half_width: float
    precision_target_met: bool
    pilot_interval: ConfidenceInterval
    replication_results: pd.DataFrame


def _project_count(interval: ConfidenceInterval, beta: float) -> int:
    """Project the count with current variance and t critical value held fixed."""
    # Exact arithmetic here also handles tiny positive targets without overflow.
    ratio = Fraction(interval.half_width) / Fraction(beta)
    return max(interval.n, ceil(interval.n * ratio**2))


def _metric_values(runs: pd.DataFrame, metric_name: str) -> list[float]:
    if metric_name not in runs.columns:
        raise ValueError(f"unknown metric: {metric_name!r}")
    values = runs[metric_name].tolist()
    if any(
        isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value)
        for value in values
    ):
        raise ValueError(f"metric {metric_name!r} must contain one finite numeric value per run")
    return [float(value) for value in values]


def required_replications(
    config: SimulationConfig,
    metric_name: str,
    beta: float,
    *,
    conf: float = 0.95,
    pilot_replications: int = 10,
    max_replications: int = 1000,
    base_seed: int = 1000,
) -> RequiredReplicationsResult:
    """Run a pilot and extend it until the observed t half-width is at most beta.

    Beta is positive and uses the selected metric's units. The projection
    from an interval with count n and half-width h is max(n, ceil(n*(h/beta)^2)).
    It holds the observed variance and t critical value fixed. Each new batch
    uses distinct seeds and all completed observations enter the next C2 interval.
    Missing and nonfinite observations are invalid for this procedure.

    The maximum includes the pilot. Hitting it can leave the target unmet.
    Repeated checks are for precision planning. The usual fixed-sample
    Student's t coverage is not a sequential coverage guarantee.
    """
    if not isinstance(metric_name, str) or not metric_name.strip() or metric_name in {
        "replication", "seed"
    }:
        raise ValueError("metric_name must name a numeric model metric")
    if isinstance(beta, bool) or not isinstance(beta, Real) or not isfinite(beta) or beta <= 0:
        raise ValueError("beta must be finite and positive")
    if isinstance(conf, bool) or not isinstance(conf, Real) or not 0 < conf < 1:
        raise ValueError("conf must be a number strictly between 0 and 1")
    if (
        isinstance(pilot_replications, bool)
        or not isinstance(pilot_replications, Integral)
        or pilot_replications < 2
    ):
        raise ValueError("pilot_replications must be an integer of at least two")
    if (
        isinstance(max_replications, bool)
        or not isinstance(max_replications, Integral)
        or max_replications < pilot_replications
    ):
        raise ValueError("max_replications must be an integer at least as large as the pilot")

    beta = float(beta)
    pilot_count = int(pilot_replications)
    max_count = int(max_replications)
    pilot = replicate(config, pilot_count, base_seed=base_seed)
    values = _metric_values(pilot, metric_name)
    pilot_interval = confidence_interval(values, conf=conf)
    pilot_estimate = _project_count(pilot_interval, beta)
    batches = [pilot]
    interval = pilot_interval
    projected_count = pilot_estimate

    while interval.half_width > beta and interval.n < max_count:
        completed = interval.n
        next_count = min(max_count, max(completed + 1, projected_count))
        batch = replicate(config, next_count - completed, base_seed=int(base_seed) + completed)
        batch["replication"] += completed
        values.extend(_metric_values(batch, metric_name))
        batches.append(batch)
        interval = confidence_interval(values, conf=conf)
        projected_count = _project_count(interval, beta)

    return RequiredReplicationsResult(
        metric_name=metric_name,
        confidence_level=float(conf),
        target_half_width=beta,
        pilot_replications=pilot_count,
        estimated_required_replications=pilot_estimate,
        actual_replications=interval.n,
        sample_mean=interval.mean,
        sample_standard_deviation=stdev(values),
        confidence_interval_lower=interval.lower,
        confidence_interval_upper=interval.upper,
        achieved_half_width=interval.half_width,
        precision_target_met=interval.half_width <= beta,
        pilot_interval=pilot_interval,
        replication_results=pd.concat(batches, ignore_index=True),
    )
