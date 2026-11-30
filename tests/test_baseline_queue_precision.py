"""Checks for baseline queue precision using the real SimPy model."""

from hashlib import sha256
import json
from math import ceil

import pandas as pd
import pytest

from scripts import run_baseline_queue_precision as study
from simulation import SimulationConfig
from simulation.confidence_intervals import confidence_interval
from simulation.replications import replicate


CONFIG = SimulationConfig(arrival_window_minutes=60)
METRICS = {
    "avg_delay_registration",
    "avg_delay_emissions",
    "avg_delay_brake_suspension",
    "avg_delay_adjustment",
}


def test_one_shared_sample_matches_raw_pilot_and_final_intervals():
    runs, intervals, plan = study.analyze_queues(
        CONFIG, beta=0.001, pilot_n=4, max_n=6, base_seed=71000
    )
    expected = replicate(CONFIG, 6, base_seed=71000)
    pd.testing.assert_frame_equal(runs.drop(columns="scenario"), expected)
    assert runs["seed"].tolist() == list(range(71000, 71006))
    assert runs["seed"].is_unique
    assert len(intervals) == len(plan) == 4
    assert set(intervals["metric"]) == set(plan["metric"]) == METRICS
    assert set(intervals["unit"]) == set(plan["unit"]) == {"minutes"}
    assert set(intervals["confidence_level"]) == {0.95}
    assert not intervals["target_met"].all()

    by_metric = plan.set_index("metric")
    for row in intervals.itertuples():
        pilot = confidence_interval(expected[row.metric].iloc[:4])
        final = confidence_interval(expected[row.metric])
        estimated = max(pilot.n, ceil(pilot.n * (pilot.half_width / row.beta) ** 2))
        assert row.pilot_n == pilot.n == 4
        assert row.final_n == final.n == 6
        assert row.pilot_estimated_required_n == estimated
        assert by_metric.loc[row.metric, "pilot_half_width"] == pilot.half_width
        assert (row.mean, row.ci_lower, row.ci_upper, row.ci_half_width) == pytest.approx(final[:4])
        assert row.target_met == (final.half_width <= row.beta)


def test_plan_can_stop_at_pilot_when_all_delays_are_constant():
    empty = SimulationConfig(arrival_window_minutes=0.000001)
    runs, intervals, plan = study.analyze_queues(empty, pilot_n=3, max_n=5, base_seed=42)
    assert len(runs) == 3
    assert intervals["target_met"].all()
    assert (intervals["ci_half_width"] == 0).all()
    assert (plan["pilot_estimated_required_n"] == 3).all()


@pytest.mark.parametrize("options", [{"beta": -1}, {"beta": float("inf")}, {"pilot_n": 1}, {"pilot_n": 6, "max_n": 3}])
def test_invalid_planning_parameters(options):
    with pytest.raises(ValueError):
        study.analyze_queues(CONFIG, **options)


def test_output_metadata_and_csv_roundtrip(tmp_path, monkeypatch):
    monkeypatch.setattr(study, "verify_provenance", lambda *args, **kwargs: {
        "model_and_analysis_commit": "model-sha", "runner_commit": "runner-sha", "source_sha256": {}
    })
    output = tmp_path / "queue-study"
    study.run(output, beta=3.5, pilot_n=3, max_n=4, base_seed=73000)
    record = json.loads((output / "reproducibility.json").read_text())
    runs = pd.read_csv(output / "replication_results.csv", float_precision="round_trip")
    intervals = pd.read_csv(output / "queue_confidence_intervals.csv", float_precision="round_trip")
    plan = pd.read_csv(output / "replication_planning.csv", float_precision="round_trip")
    assert record["pilot_seed_range_inclusive"] == [73000, 73002]
    assert record["final_seed_range_inclusive"] == [73000, int(runs["seed"].iloc[-1])]
    assert record["final_n"] == len(runs)
    assert record["baseline_config"]["arrival_window_minutes"] == 480
    assert set(record["queue_metrics"]) == set(plan["metric"]) == set(intervals["metric"]) == METRICS
    assert (intervals["final_n"] == len(runs)).all()
    assert (plan["final_n"] == len(runs)).all()
    assert set(record["artifact_sha256"]) == {
        "replication_results.csv", "queue_confidence_intervals.csv", "replication_planning.csv",
        "queue_confidence_intervals.png",
    }
    for filename, digest in record["artifact_sha256"].items():
        assert sha256((output / filename).read_bytes()).hexdigest() == digest
    with pytest.raises(FileExistsError):
        study.run(output, pilot_n=3, max_n=4)
