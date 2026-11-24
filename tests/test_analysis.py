"""C5 schema, inference, exports, figures and real-model integration."""

from pathlib import Path
from statistics import stdev

import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pytest
from scipy.stats import ttest_ind

from simulation import SimulationConfig
from simulation.analysis import (
    compare_scenarios,
    export_analysis_csv,
    format_table,
    plot_scenario_differences,
    plot_scenario_means,
    prepare_plot_data,
    replication_table,
    summarize_scenarios,
)
from simulation.campaign_analysis import run_campaign_analysis
from simulation.confidence_intervals import confidence_interval
from simulation.replications import replicate


def _runs(seed, delays, rates):
    return pd.DataFrame({
        "avg_delay_emissions": delays,
        "replication": range(1, len(delays) + 1),
        "seed": range(seed, seed + len(delays)),
        "rejection_rate": rates,
    })


@pytest.fixture
def scenarios():
    return {
        "temel": _runs(0, [1., 2., 3.], [0.1, 0.2, 0.3]),
        "alternatif": _runs(10, [2., 5., 6., 8.], [0.2, 0.3, 0.4, 0.5]),
        "üçüncü": _runs(20, [0., 0.], [0., 0.]),
    }


def test_replication_schema_and_input_not_modified(scenarios):
    runs = replication_table(scenarios)
    assert list(runs) == ["scenario", "replication", "seed", "avg_delay_emissions", "rejection_rate"]
    assert runs["scenario"].tolist() == ["temel"] * 3 + ["alternatif"] * 4 + ["üçüncü"] * 2
    assert all("scenario" not in frame for frame in scenarios.values())
    pd.testing.assert_frame_equal(replication_table(runs), runs)


def test_summary_schema_sample_std_and_c2_interval(scenarios):
    summary = summarize_scenarios(scenarios, conf=0.9)
    assert list(summary) == [
        "scenario", "metric", "n", "mean", "sample_std", "ci_lower", "ci_upper",
        "ci_half_width", "confidence_level", "unit"
    ]
    assert len(summary) == 6
    values = [1., 2., 3.]
    expected = confidence_interval(values, conf=0.9)
    row = summary.set_index(["scenario", "metric"]).loc[("temel", "avg_delay_emissions")]
    assert row[["mean", "ci_lower", "ci_upper", "ci_half_width", "n"]].tolist() == pytest.approx(expected)
    assert row.sample_std == stdev(values)
    assert row.confidence_level == 0.9
    assert row.unit == "minutes"


def test_multiple_scenarios_and_unequal_sample_welch(scenarios):
    table = compare_scenarios(scenarios, "temel", conf=0.9)
    assert list(table) == [
        "baseline_scenario", "alternative_scenario", "metric", "baseline_mean",
        "alternative_mean", "difference", "percent_change", "difference_ci_lower",
        "difference_ci_upper", "confidence_level", "unit"
    ]
    assert table["alternative_scenario"].tolist() == ["alternatif"] * 2 + ["üçüncü"] * 2
    for row in table.itertuples():
        base = scenarios[row.baseline_scenario][row.metric]
        alt = scenarios[row.alternative_scenario][row.metric]
        expected = ttest_ind(alt, base, equal_var=False).confidence_interval(0.9)
        assert row.difference == pytest.approx(alt.mean() - base.mean())
        assert (row.difference_ci_lower, row.difference_ci_upper) == pytest.approx(expected)


def test_units_and_display_rate_conventions(scenarios):
    table = compare_scenarios(scenarios, "temel", metrics="rejection_rate")
    displayed = format_table(table, decimals=1)
    assert displayed.loc[0, "Baseline mean"] == "20.0%"
    assert displayed.loc[0, "Difference"] == "15.0 pp"
    assert displayed.loc[0, "Percent change"] == "75.0%"
    assert table.loc[0, "unit"] == "proportion"
    assert table.loc[0, "difference"] == pytest.approx(0.15)


def test_zero_baseline_constant_values_and_unknown_unit(scenarios):
    runs = replication_table(scenarios).assign(custom_metric=2.)
    table = compare_scenarios(runs, "üçüncü")
    zero = table.query("metric == 'rejection_rate'")
    unknown = table.query("metric == 'custom_metric'")
    assert zero["percent_change"].isna().all()
    assert unknown["unit"].isna().all() and unknown["percent_change"].isna().all()
    assert not unknown[["difference", "difference_ci_lower", "difference_ci_upper"]].to_numpy().any()


@pytest.mark.parametrize("change", [np.nan, np.inf, "invalid", True])
def test_missing_or_invalid_observation_is_reported(scenarios, change):
    scenarios["alternatif"]["rejection_rate"] = change
    with pytest.raises(ValueError, match="alternatif.*rejection_rate.*finite numeric"):
        summarize_scenarios(scenarios, metrics="rejection_rate")
    assert len(summarize_scenarios(scenarios, metrics="avg_delay_emissions")) == 3


def test_missing_metric_column_in_one_scenario_is_reported(scenarios):
    scenarios["alternatif"] = scenarios["alternatif"].drop(columns="rejection_rate")
    with pytest.raises(ValueError, match="alternatif.*rejection_rate"):
        compare_scenarios(scenarios, "temel")


@pytest.mark.parametrize("rows", [0, 1])
def test_insufficient_observations(scenarios, rows):
    scenarios["alternatif"] = scenarios["alternatif"].head(rows)
    with pytest.raises(ValueError, match="alternatif.*(rows|at least two)"):
        summarize_scenarios(scenarios)


def test_overlapping_or_duplicate_seeds_are_explicitly_rejected(scenarios):
    scenarios["alternatif"]["seed"] = range(2, 6)
    assert len(summarize_scenarios(scenarios)) == 6
    with pytest.raises(ValueError, match="disjoint seed"):
        compare_scenarios(scenarios, "temel")
    scenarios["alternatif"]["seed"] = 10
    with pytest.raises(ValueError, match="seed must be unique"):
        replication_table(scenarios)


def test_invalid_scenario_labels_and_baseline(scenarios):
    with pytest.raises(ValueError, match="scenario labels"):
        replication_table({"": scenarios["temel"]})
    with pytest.raises(ValueError, match="existing baseline"):
        compare_scenarios(scenarios, "missing")


def test_invalid_metric_selection_and_confidence(scenarios):
    with pytest.raises(ValueError, match="existing model metric"):
        summarize_scenarios(scenarios, metrics="unknown")
    with pytest.raises(ValueError, match="conf must"):
        compare_scenarios(scenarios, "temel", conf=1)


def test_csv_round_trip_and_no_overwrite(tmp_path, scenarios):
    runs = replication_table(scenarios)
    runs.loc[0, "avg_delay_emissions"] = np.nextafter(1.0, 2.0)
    summary = summarize_scenarios(runs)
    comparison = compare_scenarios(runs, "temel")
    directory = tmp_path / "results"
    paths = export_analysis_csv(directory, runs, summary, comparison)
    for name, frame in zip(paths, (runs, summary, comparison)):
        path = paths[name]
        assert path == directory / (name + ".csv")
        pd.testing.assert_frame_equal(
            pd.read_csv(path, encoding="utf-8", float_precision="round_trip"), frame
        )
    original = {path: path.read_bytes() for path in paths.values()}
    with pytest.raises(FileExistsError):
        export_analysis_csv(directory, runs, summary, comparison)
    assert all(Path(path).read_bytes() == content for path, content in original.items())


def test_plots_select_one_metric_and_show_intervals_and_zero(scenarios):
    summary = summarize_scenarios(scenarios)
    comparison = compare_scenarios(scenarios, "temel")
    metric = "avg_delay_emissions"
    assert len(prepare_plot_data(summary, metric)) == 3
    means = plot_scenario_means(summary, metric)
    differences = plot_scenario_differences(comparison, metric)
    try:
        assert means.axes[0].get_ylabel() == "Minutes"
        assert len(means.axes[0].patches) == 3
        assert means.axes[0].containers[-1].errorbar is not None
        assert differences.axes[0].get_xlabel() == "Minutes"
        assert len(differences.axes[0].containers) == 1
        assert list(differences.axes[0].lines[-1].get_xdata()) == [0, 0]
    finally:
        plt.close(means)
        plt.close(differences)


def test_c4_outputs_match_shared_analysis_with_real_model():
    config = SimulationConfig(arrival_window_minutes=30)
    campaign = run_campaign_analysis(config, n=5)
    summary = summarize_scenarios(campaign.replications)
    table = compare_scenarios(campaign.replications, "baseline")
    for row in campaign.comparison.itertuples():
        c5 = table.set_index("metric").loc[row.metric]
        assert [
            c5.baseline_mean, c5.alternative_mean, c5.difference,
            c5.difference_ci_lower, c5.difference_ci_upper,
        ] == pytest.approx([
            row.baseline_mean, row.campaign_mean, row.absolute_change,
            row.difference_ci_lower, row.difference_ci_upper,
        ])
    assert len(summary) == len(campaign.summary)
    assert summary.set_index("metric").loc["vehicles_arrived", "unit"].tolist() == [
        "vehicles per run", "vehicles per run"
    ]
    assert replicate(config, 2)["seed"].is_unique
