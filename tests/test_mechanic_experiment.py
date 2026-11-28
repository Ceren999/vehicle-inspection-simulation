"""Scenario construction and real-model checks for the I6 mechanic experiment."""

from dataclasses import replace

import matplotlib.pyplot as plt
import pandas as pd
import pytest

from simulation import SimulationConfig
from simulation.mechanic_experiment import (
    DEFAULT_METRICS,
    MECHANIC_COUNTS,
    run_mechanic_experiment,
    plot_mechanic_difference,
    plot_mechanic_metric,
)
from simulation.replications import replicate

CONFIG = SimulationConfig(arrival_window_minutes=30)


def test_only_mechanics_changes_across_scenarios():
    config = replace(CONFIG, emissions_lanes=3, adjustment_mean=12)
    result = run_mechanic_experiment(config, n=4, metrics="rejection_rate")
    runs = result.replications

    for mechanics, label in zip(MECHANIC_COUNTS, ("1 mechanic", "2 mechanics")):
        expected = replicate(
            replace(config, mechanics=mechanics), 4, base_seed=1000 + 4 * MECHANIC_COUNTS.index(mechanics)
        )
        actual = runs.loc[runs["scenario"] == label].reset_index(drop=True)
        pd.testing.assert_series_equal(actual["seed"], expected["seed"], check_names=False)
        pd.testing.assert_series_equal(
            actual["rejection_rate"], expected["rejection_rate"], check_names=False
        )


def test_scenarios_use_disjoint_seed_blocks_and_expected_labels():
    result = run_mechanic_experiment(CONFIG, n=5, base_seed=200, metrics="rejection_rate")
    runs = result.replications

    assert set(runs["scenario"]) == {"1 mechanic", "2 mechanics"}
    assert runs["seed"].is_unique
    for label, start in zip(("1 mechanic", "2 mechanics"), (200, 205)):
        seeds = sorted(runs.loc[runs["scenario"] == label, "seed"])
        assert seeds == list(range(start, start + 5))


def test_comparison_baseline_is_one_mechanic():
    result = run_mechanic_experiment(CONFIG, n=4, metrics="rejection_rate")
    assert set(result.comparison["alternative_scenario"]) == {"2 mechanics"}


def test_default_metrics_are_adjustment_focused():
    result = run_mechanic_experiment(CONFIG, n=4)
    assert set(result.summary["metric"]) == set(DEFAULT_METRICS)
    assert set(result.comparison["metric"]) == set(DEFAULT_METRICS)


def test_is_reproducible_for_the_same_inputs():
    first = run_mechanic_experiment(CONFIG, n=4, base_seed=777, metrics="rejection_rate")
    second = run_mechanic_experiment(CONFIG, n=4, base_seed=777, metrics="rejection_rate")
    pd.testing.assert_frame_equal(first.replications, second.replications)
    pd.testing.assert_frame_equal(first.summary, second.summary)
    pd.testing.assert_frame_equal(first.comparison, second.comparison)


def test_second_mechanic_relieves_a_saturated_adjustment_bay():
    # Heavy first-failure rates keep the single mechanic very busy; a
    # second mechanic should unambiguously cut the adjustment queue and
    # utilization. Enough runs keep this directional check seed-stable.
    congested = replace(
        CONFIG,
        arrival_window_minutes=240,
        first_emissions_failure_probability=0.6,
        first_brake_suspension_failure_probability=0.5,
    )
    result = run_mechanic_experiment(
        congested, n=20, metrics=["avg_delay_adjustment", "utilization_adjustment"]
    )
    summary = result.summary.set_index(["scenario", "metric"])
    assert (
        summary.loc[("1 mechanic", "avg_delay_adjustment"), "mean"]
        > summary.loc[("2 mechanics", "avg_delay_adjustment"), "mean"]
    )
    assert (
        summary.loc[("1 mechanic", "utilization_adjustment"), "mean"]
        > summary.loc[("2 mechanics", "utilization_adjustment"), "mean"]
    )


def test_plot_helpers_return_ordered_figures():
    result = run_mechanic_experiment(CONFIG, n=4, metrics="rejection_rate")
    means_figure = plot_mechanic_metric(result, "rejection_rate")
    difference_figure = plot_mechanic_difference(result, "rejection_rate")
    try:
        ax, = means_figure.axes
        assert [label.get_text() for label in ax.get_xticklabels()] == ["1 mechanic", "2 mechanics"]
        diff_ax, = difference_figure.axes
        assert diff_ax.get_lines()  # zero reference line
    finally:
        plt.close(means_figure)
        plt.close(difference_figure)


def test_invalid_n():
    with pytest.raises(ValueError, match="n must"):
        run_mechanic_experiment(CONFIG, n=1)
