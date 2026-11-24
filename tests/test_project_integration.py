"""Exercise the public C1–C7 workflow against the real SimPy model."""

from bisect import bisect_right

import pandas as pd
import pytest
from matplotlib import pyplot as plt

from simulation import SimulationConfig, run_simulation
from simulation.analysis import compare_scenarios, export_analysis_csv, summarize_scenarios
from simulation.animation_controller import AnimationController
from simulation.animation_preview import diagnostic_animation
from simulation.campaign_analysis import campaign_configs, run_campaign_analysis
from simulation.confidence_intervals import confidence_interval
from simulation.event_logging import chronological_events, events_to_frame, export_events_csv, validate_events
from simulation.replications import replicate
from simulation.required_replications import required_replications
from simulation.single_run import STATIONS, busy_count_series, queue_length_series, validate_against_metrics


def test_replication_statistics_campaign_and_exports(tmp_path):
    config = SimulationConfig(arrival_window_minutes=30)
    metric = "avg_time_in_system"
    single = run_simulation(config, seed=1000)
    runs = replicate(config, n=4, base_seed=1000)
    pd.testing.assert_frame_equal(runs, replicate(config, n=4, base_seed=1000))
    assert runs["seed"].tolist() == [1000, 1001, 1002, 1003]
    assert runs.iloc[0][list(single.metrics)].to_dict() == single.metrics

    estimate = required_replications(
        config, metric, beta=0.001, pilot_replications=4, max_replications=6, base_seed=1000
    )
    pd.testing.assert_frame_equal(estimate.replication_results.iloc[:4], runs)
    assert estimate.pilot_interval == confidence_interval(runs[metric])
    final_ci = confidence_interval(estimate.replication_results[metric])
    assert estimate.actual_replications == final_ci.n == 6
    assert estimate.replication_results["seed"].tolist() == list(range(1000, 1006))
    assert estimate.achieved_half_width == final_ci.half_width
    assert estimate.precision_target_met == (final_ci.half_width <= estimate.target_half_width)

    baseline, campaign = campaign_configs(config)
    assert (baseline.first_emissions_failure_probability, campaign.first_emissions_failure_probability) == (0.15, 0.075)
    assert (baseline.first_brake_suspension_failure_probability, campaign.first_brake_suspension_failure_probability) == (0.10, 0.05)
    assert baseline.retest_failure_probability == campaign.retest_failure_probability == 0.20

    result = run_campaign_analysis(config, n=4, baseline_seed=1000, campaign_seed=2000)
    assert result.replications["seed"].is_unique
    baseline_runs = result.replications.query("scenario == 'baseline'").drop(columns="scenario")
    pd.testing.assert_frame_equal(baseline_runs, runs)
    all_runs = result.replications
    passed = all_runs["vehicles_passed_direct"] + all_runs["vehicles_passed_retest"]
    assert (passed + all_runs["vehicles_rejected"]).equals(all_runs["vehicles_arrived"])
    assert all_runs["vehicles_arrived"].gt(0).all()
    assert all_runs["rejection_rate"].tolist() == pytest.approx(
        all_runs["vehicles_rejected"] / all_runs["vehicles_arrived"]
    )

    selected = [metric, "vehicles_arrived", "rejection_rate", "utilization_emissions"]
    summary = summarize_scenarios(result.replications, metrics=selected)
    comparison = compare_scenarios(result.replications, "baseline", metrics=selected)
    assert summary.set_index(["scenario", "metric"])["mean"]["baseline", metric] == estimate.pilot_interval.mean
    assert comparison.set_index("metric")["unit"].to_dict() == {
        metric: "minutes",
        "vehicles_arrived": "vehicles per run",
        "rejection_rate": "proportion",
        "utilization_emissions": "proportion",
    }
    c4 = result.comparison.set_index("metric").loc[selected]
    c5 = comparison.set_index("metric")
    for legacy, shared in (
        ("absolute_change", "difference"),
        ("difference_ci_lower", "difference_ci_lower"),
        ("difference_ci_upper", "difference_ci_upper"),
    ):
        assert c4[legacy].tolist() == pytest.approx(c5[shared])

    paths = export_analysis_csv(tmp_path / "tables", all_runs, summary, comparison)
    for name, expected in (
        ("replication_results", all_runs),
        ("scenario_summary", summary),
        ("scenario_comparison", comparison),
    ):
        loaded = pd.read_csv(paths[name], float_precision="round_trip")
        pd.testing.assert_frame_equal(loaded, expected, check_exact=True)


def test_model_horizon_event_log_playback_and_html(tmp_path):
    config = SimulationConfig(arrival_window_minutes=12)
    result = run_simulation(config, seed=42)
    report = validate_events(result.events)
    assert report.valid and not report.warnings
    ordered = chronological_events(result.events)
    assert ordered == result.events and ordered
    arrivals = [event for event in ordered if event.event_type == "arrival"]
    assert all(event.time_minutes < config.arrival_window_minutes for event in arrivals)
    end_time = max(config.arrival_window_minutes, ordered[-1].time_minutes)
    assert ordered[-1].time_minutes > config.arrival_window_minutes
    assert result.metrics["simulation_duration_minutes"] == end_time
    assert validate_against_metrics(config, result) == {}

    frame = events_to_frame(ordered, run_id="integration-42")
    assert frame["event_order"].tolist() == list(range(1, len(ordered) + 1))
    path = export_events_csv(frame, tmp_path / "vehicle_events.csv")
    loaded = pd.read_csv(
        path, float_precision="round_trip", dtype={"run_id": "string", "event_type": "string", "station": "string"},
    )
    pd.testing.assert_frame_equal(loaded, frame, check_exact=True)

    controller = AnimationController(result)
    queue = {station: queue_length_series(ordered, station) for station in STATIONS}
    busy = {station: busy_count_series(ordered, station) for station in STATIONS}

    def count_at(series, time):
        times, values = series
        return values[bisect_right(times, time) - 1]

    for time in (end_time / 2, end_time, 0, end_time / 2):
        snapshot = controller.seek(time)
        for station in STATIONS:
            assert snapshot.stations[station].queued == count_at(queue[station], time)
            assert snapshot.stations[station].busy == count_at(busy[station], time)
    assert snapshot == AnimationController(ordered, end_time=end_time).seek(end_time / 2)

    preview = diagnostic_animation(controller)
    try:
        expected_frames = len({0, end_time, *(event.time_minutes for event in ordered)})
        assert preview.to_jshtml().count("data:image/png;base64,") == expected_frames
        final = controller.snapshot()
        assert final.simulation_time == end_time and final.vehicles_in_system == 0
        assert final.completed_count == len(arrivals) == result.metrics["vehicles_arrived"]
        assert final.rejected_count == result.metrics["vehicles_rejected"]
    finally:
        plt.close(plt.gcf())
