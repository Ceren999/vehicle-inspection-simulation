"""Validate just the Git-tracked source files used by an experiment."""

from hashlib import sha256
from pathlib import Path
import subprocess


MODEL_FILES = (
    "requirements.txt",
    "simulation/__init__.py",
    "simulation/config.py",
    "simulation/model.py",
    "simulation/event_logging.py",
    "simulation/replications.py",
    "simulation/confidence_intervals.py",
    "simulation/required_replications.py",
    "simulation/analysis.py",
)


def _verify(revision: str, paths: tuple[str, ...]) -> str:
    commit = subprocess.check_output(
        ["git", "rev-parse", "--verify", f"{revision}^{{commit}}"], text=True
    ).strip()
    for path in paths:
        expected = subprocess.check_output(["git", "show", f"{commit}:{path}"])
        if Path(path).read_bytes() != expected:
            raise ValueError(f"{path} differs from recorded revision {commit}")
    return commit


def verify_provenance(
    model_commit: str, runner_commit: str, *, runner_files: tuple[str, ...]
) -> dict:
    """Verify shared model/statistics separately from runner and experiment code."""
    runner_paths = ("scripts/experiment_provenance.py", *runner_files)
    return {
        "model_and_analysis_commit": _verify(model_commit, MODEL_FILES),
        "runner_commit": _verify(runner_commit, runner_paths),
        "source_sha256": {
            path: sha256(Path(path).read_bytes()).hexdigest()
            for path in (*MODEL_FILES, *runner_paths)
        },
    }
