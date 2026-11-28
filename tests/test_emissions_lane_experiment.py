"""Scenario construction and real-model checks for the I5 lane experiment."""

from dataclasses import replace

import matplotlib.pyplot as plt
import pandas as pd
import pytest

from simulation import SimulationConfig
from simulation.emissions_lane_experiment import (
    DEFAULT_METRICS,
    LANE_COUNTS,
    run_lane_experiment,
    plot_lane_difference,
    plot_lane_metric,
)
from simulation.replications import replicate

CONFIG = SimulationConfig(arrival_window_minutes=30)


def test_only_emissions_lanes_changes_across_scenarios():
    config = replace(CONFIG, mechanics=3, adjustment_mean=12)
    result = run_lane_experiment(config, n=4, metrics="rejection_rate")
    runs = result.replications

    for lanes, label in zip(LANE_COUNTS, ("1 lane", "2 lanes", "3 lanes")):
        expected = replicate(
            replace(config, emissions_lanes=lanes), 4, base_seed=1000 + 4 * LANE_COUNTS.index(lanes)
        )
        actual = runs.loc[runs["scenario"] == label].reset_index(drop=True)
        pd.testing.assert_series_equal(actual["seed"], expected["seed"], check_names=False)
        pd.testing.assert_series_equal(
            actual["rejection_rate"], expected["rejection_rate"], check_names=False
        )


def test_scenarios_use_disjoint_seed_blocks_and_expected_labels():
    result = run_lane_experiment(CONFIG, n=5, base_seed=200, metrics="rejection_rate")
    runs = result.replications

    assert set(runs["scenario"]) == {"1 lane", "2 lanes", "3 lanes"}
    assert runs["seed"].is_unique
    for label, start in zip(("1 lane", "2 lanes", "3 lanes"), (200, 205, 210)):
        seeds = sorted(runs.loc[runs["scenario"] == label, "seed"])
        assert seeds == list(range(start, start + 5))


def test_comparison_baseline_is_two_lanes():
    result = run_lane_experiment(CONFIG, n=4, metrics="rejection_rate")
    assert set(result.comparison["alternative_scenario"]) == {"1 lane", "3 lanes"}
    assert "2 lanes" not in set(result.comparison["alternative_scenario"])


def test_default_metrics_are_emissions_focused():
    result = run_lane_experiment(CONFIG, n=4)
    assert set(result.summary["metric"]) == set(DEFAULT_METRICS)
    assert set(result.comparison["metric"]) == set(DEFAULT_METRICS)


def test_is_reproducible_for_the_same_inputs():
    first = run_lane_experiment(CONFIG, n=4, base_seed=777, metrics="rejection_rate")
    second = run_lane_experiment(CONFIG, n=4, base_seed=777, metrics="rejection_rate")
    pd.testing.assert_frame_equal(first.replications, second.replications)
    pd.testing.assert_frame_equal(first.summary, second.summary)
    pd.testing.assert_frame_equal(first.comparison, second.comparison)


def test_more_lanes_relieve_a_saturated_emissions_station():
    # Heavily loaded single lane vs. three lanes should unambiguously show
    # lower queueing and utilization with more capacity; enough runs keep
    # this directional check from being seed-sensitive.
    congested = replace(CONFIG, arrival_window_minutes=240, emissions_normal=(8.0, 1.0))
    result = run_lane_experiment(
        congested, n=20, metrics=["avg_delay_emissions", "utilization_emissions"]
    )
    summary = result.summary.set_index(["scenario", "metric"])
    assert (
        summary.loc[("1 lane", "avg_delay_emissions"), "mean"]
        > summary.loc[("3 lanes", "avg_delay_emissions"), "mean"]
    )
    assert (
        summary.loc[("1 lane", "utilization_emissions"), "mean"]
        > summary.loc[("3 lanes", "utilization_emissions"), "mean"]
    )


def test_plot_helpers_return_ordered_figures():
    result = run_lane_experiment(CONFIG, n=4, metrics="rejection_rate")
    means_figure = plot_lane_metric(result, "rejection_rate")
    difference_figure = plot_lane_difference(result, "rejection_rate")
    try:
        ax, = means_figure.axes
        assert [label.get_text() for label in ax.get_xticklabels()] == ["1 lane", "2 lanes", "3 lanes"]
        diff_ax, = difference_figure.axes
        assert diff_ax.get_lines()  # zero reference line
    finally:
        plt.close(means_figure)
        plt.close(difference_figure)


def test_invalid_n():
    with pytest.raises(ValueError, match="n must"):
        run_lane_experiment(CONFIG, n=1)
