"""Scenario, statistical, and real-model checks for the campaign experiment."""

from dataclasses import replace
from io import StringIO
from unittest.mock import patch

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from scipy.stats import ttest_ind

from simulation import SimulationConfig
from simulation.campaign_analysis import campaign_configs, plot_campaign_metric, run_campaign_analysis
from simulation.confidence_intervals import confidence_interval
from simulation.replications import replicate


CONFIG = SimulationConfig(arrival_window_minutes=30)
METRIC = "avg_delay_emissions"


def test_campaign_only_changes_first_attempt_failure_probabilities():
    config = replace(
        CONFIG, emissions_lanes=3, adjustment_mean=12,
        first_emissions_failure_probability=0.7,
        first_brake_suspension_failure_probability=0.8,
        retest_failure_probability=0.9,
    )
    baseline, campaign = campaign_configs(config)
    assert baseline == replace(
        config,
        first_emissions_failure_probability=0.15,
        first_brake_suspension_failure_probability=0.10,
        retest_failure_probability=0.20,
    )
    assert campaign == replace(
        baseline,
        first_emissions_failure_probability=0.075,
        first_brake_suspension_failure_probability=0.05,
    )


def test_actual_model_schema_reproducibility_and_distinct_default_seeds():
    result = run_campaign_analysis(CONFIG, 4, baseline_seed=70)
    repeated = run_campaign_analysis(CONFIG, 4, baseline_seed=70)
    baseline, campaign = campaign_configs(CONFIG)
    expected_runs = pd.concat(
        [
            replicate(baseline, 4, base_seed=70).assign(scenario="baseline"),
            replicate(campaign, 4, base_seed=74).assign(scenario="campaign"),
        ],
        ignore_index=True,
    )
    columns = ["scenario", "replication", "seed"]
    metrics = expected_runs.columns.drop(columns)
    assert list(result.replications.columns) == [*columns, *metrics]
    pd.testing.assert_frame_equal(result.replications, expected_runs[[*columns, *metrics]])
    assert result.replications["seed"].is_unique
    pd.testing.assert_frame_equal(result.replications, repeated.replications)
    pd.testing.assert_frame_equal(result.summary, repeated.summary)
    pd.testing.assert_frame_equal(result.comparison, repeated.comparison)
    assert list(result.summary.columns) == [
        "scenario", "metric", "unit", "confidence_level", "mean", "lower", "upper", "half_width", "n"
    ]
    assert list(result.comparison.columns) == [
        "metric", "unit", "confidence_level", "baseline_mean", "campaign_mean", "absolute_change",
        "percentage_change", "difference_ci_lower", "difference_ci_upper",
    ]
    assert set(result.summary["metric"]) == set(result.comparison["metric"]) == set(metrics)
    assert len(result.summary) == 2 * len(metrics)
    assert len(result.comparison) == len(metrics)


def test_scenario_intervals_and_welch_interval_match_independent_reference():
    baseline = replicate(CONFIG, 4)
    campaign = baseline.copy()
    baseline[METRIC] = [1.0, 2.0, 3.0, 6.0]
    campaign[METRIC] = [2.0, 4.0, 6.0, 12.0]
    with patch("simulation.campaign_analysis.replicate", side_effect=[baseline, campaign]) as runs:
        result = run_campaign_analysis(CONFIG, 4, baseline_seed=50, campaign_seed=10, conf=0.90)
    assert [call.kwargs["base_seed"] for call in runs.call_args_list] == [50, 10]

    summary = result.summary.query("metric == @METRIC").set_index("scenario")
    for name, values in (("baseline", baseline[METRIC]), ("campaign", campaign[METRIC])):
        expected = confidence_interval(values, conf=0.90)
        assert summary.loc[name, list(expected._fields)].tolist() == pytest.approx(expected)

    expected_difference = ttest_ind(campaign[METRIC], baseline[METRIC], equal_var=False)
    interval = expected_difference.confidence_interval(confidence_level=0.90)
    row = result.comparison.set_index("metric").loc[METRIC]
    assert row.baseline_mean == 3
    assert row.campaign_mean == 6
    assert row.absolute_change == 3
    assert row.percentage_change == 100
    assert row.difference_ci_lower == pytest.approx(interval.low)
    assert row.difference_ci_upper == pytest.approx(interval.high)


def test_zero_baseline_percentage_and_constant_samples():
    baseline = replicate(CONFIG, 3)
    campaign = baseline.copy()
    baseline[METRIC] = 0.0
    campaign[METRIC] = 2.0
    with patch("simulation.campaign_analysis.replicate", side_effect=[baseline, campaign]):
        result = run_campaign_analysis(CONFIG, 3)
    row = result.comparison.set_index("metric").loc[METRIC]
    assert np.isnan(row.percentage_change)
    assert row.absolute_change == row.difference_ci_lower == row.difference_ci_upper == 2


@pytest.mark.parametrize(
    ("kwargs", "message"),
    [
        ({"n": 1}, "n must"),
        ({"n": True}, "n must"),
        ({"n": 3.5}, "n must"),
        ({"conf": 1}, "conf must"),
        ({"conf": float("nan")}, "conf must"),
        ({"baseline_seed": -1}, "baseline_seed"),
        ({"campaign_seed": 1.5}, "campaign_seed"),
        ({"baseline_seed": 50, "campaign_seed": 52, "n": 3}, "disjoint"),
    ],
)
def test_invalid_arguments(kwargs, message):
    with pytest.raises(ValueError, match=message):
        run_campaign_analysis(CONFIG, **kwargs)


def test_invalid_config():
    with pytest.raises(TypeError, match="SimulationConfig"):
        run_campaign_analysis({}, 2)


def test_missing_metric_error_names_scenario_and_metric():
    baseline = replicate(CONFIG, 3)
    campaign = baseline.drop(columns=METRIC)
    with patch("simulation.campaign_analysis.replicate", side_effect=[baseline, campaign]):
        with pytest.raises(ValueError, match=f"campaign is missing.*{METRIC}"):
            run_campaign_analysis(CONFIG, 3)


@pytest.mark.parametrize("invalid", [np.nan, np.inf, "invalid", True])
def test_invalid_metric_observations(invalid):
    baseline = replicate(CONFIG, 3)
    campaign = baseline.assign(**{METRIC: invalid})
    with patch("simulation.campaign_analysis.replicate", side_effect=[baseline, campaign]):
        with pytest.raises(ValueError, match="finite numeric"):
            run_campaign_analysis(CONFIG, 3)


def test_plot_has_scenario_means_error_bars_and_one_unit():
    result = run_campaign_analysis(CONFIG, 3)
    figure = plot_campaign_metric(result, METRIC)
    try:
        ax, = figure.axes
        assert ax.get_ylabel() == "Minutes"
        assert "95%" in ax.get_title()
        bars, = ax.containers[-1:]
        assert bars.errorbar is not None
        assert [bar.get_height() for bar in bars] == pytest.approx(
            result.summary.query("metric == @METRIC")["mean"].tolist()
        )
    finally:
        plt.close(figure)
    with pytest.raises(ValueError, match="unknown campaign metric"):
        plot_campaign_metric(result, "unknown")


def test_tables_can_be_exported_with_pandas_csv():
    result = run_campaign_analysis(CONFIG, 3)
    for frame in (result.replications, result.summary, result.comparison):
        csv = frame.to_csv(index=False)
        imported = pd.read_csv(StringIO(csv))
        pd.testing.assert_frame_equal(imported, frame)
