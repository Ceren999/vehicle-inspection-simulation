"""Compare adjustment-bay staffing using independent replications (I6).

Project 17 lists adding a second mechanic to the adjustment bay as a factor
to experiment with. This module runs 1 and 2 mechanics through Ceren's C1
replication tool, then compares them with C5's scenario summaries and
Welch differences against the project's default staffing (1 mechanic).
"""

from dataclasses import dataclass, replace
from numbers import Integral

import pandas as pd

from .analysis import compare_scenarios, plot_scenario_differences, plot_scenario_means, replication_table, summarize_scenarios
from .config import SimulationConfig
from .replications import replicate

MECHANIC_COUNTS = (1, 2)
BASELINE_MECHANICS = 1

#: Metrics most affected by adjustment-bay capacity: the bay's own delay,
#: queue, and utilization, plus the two system-wide outcomes the re-test
#: loop drives.
DEFAULT_METRICS = (
    "avg_delay_adjustment",
    "avg_queue_length_adjustment",
    "utilization_adjustment",
    "avg_time_in_system",
    "rejection_rate",
)


def _scenario_label(mechanics: int) -> str:
    return f"{mechanics} mechanic" if mechanics == 1 else f"{mechanics} mechanics"


@dataclass(frozen=True, eq=False)
class MechanicExperimentResult:
    """Replication rows, per-scenario summaries, and comparisons against the baseline."""

    replications: pd.DataFrame
    summary: pd.DataFrame
    comparison: pd.DataFrame


def run_mechanic_experiment(
    config: SimulationConfig,
    n: int = 30,
    *,
    base_seed: int = 1000,
    conf: float = 0.95,
    metrics=DEFAULT_METRICS,
) -> MechanicExperimentResult:
    """Run n replications for 1 and 2 mechanics and compare them.

    Every other input stays at ``config``'s values. Each scenario gets a
    disjoint seed block of size n starting at ``base_seed + index * n``,
    so the two samples are independent. The 1-mechanic scenario (the
    project's default staffing) is the comparison baseline; pass
    ``metrics=None`` to summarize every model metric instead of the
    adjustment-focused default.
    """
    if isinstance(n, bool) or not isinstance(n, Integral) or n < 2:
        raise ValueError("n must be an integer of at least two")
    n = int(n)

    labeled_runs = {
        _scenario_label(mechanics): replicate(replace(config, mechanics=mechanics), n, base_seed=base_seed + index * n)
        for index, mechanics in enumerate(MECHANIC_COUNTS)
    }

    return MechanicExperimentResult(
        replications=replication_table(labeled_runs),
        summary=summarize_scenarios(labeled_runs, metrics=metrics, conf=conf),
        comparison=compare_scenarios(labeled_runs, _scenario_label(BASELINE_MECHANICS), metrics=metrics, conf=conf),
    )


def _ordered_summary(result: MechanicExperimentResult) -> pd.DataFrame:
    order = [_scenario_label(mechanics) for mechanics in MECHANIC_COUNTS]
    summary = result.summary.copy()
    summary["scenario"] = pd.Categorical(summary["scenario"], categories=order, ordered=True)
    return summary.sort_values("scenario")


def plot_mechanic_metric(result: MechanicExperimentResult, metric: str):
    """Scenario-mean bar chart (1 then 2 mechanics) with t intervals for one metric."""
    return plot_scenario_means(_ordered_summary(result), metric)


def plot_mechanic_difference(result: MechanicExperimentResult, metric: str):
    """Zero-referenced Welch-interval chart of 2 mechanics versus the baseline."""
    return plot_scenario_differences(result.comparison, metric)
