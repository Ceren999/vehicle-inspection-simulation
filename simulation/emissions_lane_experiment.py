"""Compare emissions-lane configurations using independent replications (I5).

Project 17 lists the number of emissions lanes (1, 2, 3) as a factor to
experiment with. This module runs each configuration through Ceren's C1
replication tool, then compares them with C5's scenario summaries and
Welch differences against the project's default capacity (2 lanes).
"""

from dataclasses import dataclass, replace
from numbers import Integral

import pandas as pd

from .analysis import compare_scenarios, plot_scenario_differences, plot_scenario_means, replication_table, summarize_scenarios
from .config import SimulationConfig
from .replications import replicate

LANE_COUNTS = (1, 2, 3)
BASELINE_LANES = 2

#: Metrics most affected by emissions capacity: the station's own delay,
#: queue, and utilization, plus the two system-wide outcomes it drives.
DEFAULT_METRICS = (
    "avg_delay_emissions",
    "avg_queue_length_emissions",
    "utilization_emissions",
    "avg_time_in_system",
    "rejection_rate",
)


def _scenario_label(lanes: int) -> str:
    return f"{lanes} lane" if lanes == 1 else f"{lanes} lanes"


@dataclass(frozen=True, eq=False)
class LaneExperimentResult:
    """Replication rows, per-scenario summaries, and comparisons against the baseline."""

    replications: pd.DataFrame
    summary: pd.DataFrame
    comparison: pd.DataFrame


def run_lane_experiment(
    config: SimulationConfig,
    n: int = 30,
    *,
    base_seed: int = 1000,
    conf: float = 0.95,
    metrics=DEFAULT_METRICS,
) -> LaneExperimentResult:
    """Run n replications for 1, 2, and 3 emissions lanes and compare them.

    Every other input stays at ``config``'s values. Each scenario gets a
    disjoint seed block of size n starting at ``base_seed + index * n``,
    so the three samples are independent. The 2-lane scenario (the
    project's default capacity) is the comparison baseline; pass
    ``metrics=None`` to summarize every model metric instead of the
    emissions-focused default.
    """
    if isinstance(n, bool) or not isinstance(n, Integral) or n < 2:
        raise ValueError("n must be an integer of at least two")
    n = int(n)

    labeled_runs = {
        _scenario_label(lanes): replicate(replace(config, emissions_lanes=lanes), n, base_seed=base_seed + index * n)
        for index, lanes in enumerate(LANE_COUNTS)
    }

    return LaneExperimentResult(
        replications=replication_table(labeled_runs),
        summary=summarize_scenarios(labeled_runs, metrics=metrics, conf=conf),
        comparison=compare_scenarios(labeled_runs, _scenario_label(BASELINE_LANES), metrics=metrics, conf=conf),
    )


def _ordered_summary(result: LaneExperimentResult) -> pd.DataFrame:
    order = [_scenario_label(lanes) for lanes in LANE_COUNTS]
    summary = result.summary.copy()
    summary["scenario"] = pd.Categorical(summary["scenario"], categories=order, ordered=True)
    return summary.sort_values("scenario")


def plot_lane_metric(result: LaneExperimentResult, metric: str):
    """Scenario-mean bar chart (1, 2, then 3 lanes) with t intervals for one metric."""
    return plot_scenario_means(_ordered_summary(result), metric)


def plot_lane_difference(result: LaneExperimentResult, metric: str):
    """Zero-referenced Welch-interval chart of each lane count versus the baseline."""
    return plot_scenario_differences(result.comparison, metric)
