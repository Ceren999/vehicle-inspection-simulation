"""Focused tests of the runner's Git checks and extension seed policy."""

from dataclasses import replace
from pathlib import Path
import subprocess

import pandas as pd
import pytest

from scripts import experiment_provenance, run_irem_experiments
from simulation import SimulationConfig
from simulation.emissions_lane_experiment import LaneExperimentResult


def _commit(message):
    subprocess.run(
        ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "commit", "-qm", message],
        check=True,
    )
    return subprocess.check_output(["git", "rev-parse", "HEAD"], text=True).strip()


def test_model_and_runner_provenance_ignore_unrelated_changes(monkeypatch, tmp_path):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(experiment_provenance, "MODEL_FILES", ("model.py",))
    subprocess.run(["git", "init", "-q"], check=True)
    model = Path("model.py")
    model.write_text("model source\n")
    subprocess.run(["git", "add", "model.py"], check=True)
    historical_sha = _commit("Record model")

    helper = Path("scripts/experiment_provenance.py")
    helper.parent.mkdir()
    helper.write_text("provenance helper\n")
    runner = Path("runner.py")
    runner.write_text("runner source\n")
    subprocess.run(["git", "add", "."], check=True)
    runner_sha = _commit("Add runner")
    Path("unrelated.py").write_text("unrelated source\n")
    verify = lambda: experiment_provenance.verify_provenance(
        historical_sha, runner_sha, runner_files=("runner.py",)
    )
    record = verify()
    assert record["model_and_analysis_commit"] == historical_sha
    assert record["runner_commit"] == runner_sha
    assert set(record["source_sha256"]) == {"model.py", "runner.py", str(helper)}

    runner.write_text("changed runner\n")
    with pytest.raises(ValueError, match="runner.py differs"):
        verify()
    runner.write_text("runner source\n")
    model.write_text("changed model\n")
    with pytest.raises(ValueError, match="model.py differs"):
        verify()


def test_one_lane_extension_preserves_archived_rows_and_adds_disjoint_seeds():
    path = Path(__file__).resolve().parents[1] / "results/irem_experiments/lane_experiment/replication_results.csv"
    archived = pd.read_csv(path, float_precision="round_trip")
    original = LaneExperimentResult(archived, pd.DataFrame(), pd.DataFrame())
    result, plan = run_irem_experiments._extend_one_lane(
        path, original, replace(SimulationConfig(), emissions_lanes=1)
    )
    assert plan["final_n"] == plan["historical_n"] + plan["additional_n"]
    assert plan["additional_n"] > 0
    assert result.replications["seed"].is_unique
    retained = result.replications[result.replications["seed"].isin(archived["seed"])].reset_index(drop=True)
    pd.testing.assert_frame_equal(retained, archived)
    remaining = result.summary.query("metric == 'avg_delay_emissions'").set_index("scenario")
    assert remaining.loc["2 lanes", "n"] == remaining.loc["3 lanes", "n"] == 68
    assert remaining.loc["1 lane", "ci_half_width"] == plan["final_half_width_minutes"]
