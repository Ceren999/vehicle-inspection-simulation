"""Plan a shared baseline sample and report all four queue-delay intervals."""

import argparse
import json
import platform
from dataclasses import asdict
from hashlib import sha256
from importlib.metadata import version
from math import isfinite
from numbers import Integral, Real
from pathlib import Path

import pandas as pd
from matplotlib import pyplot as plt

from simulation import SimulationConfig
from simulation.analysis import summarize_scenarios
from simulation.confidence_intervals import confidence_interval
from simulation.replications import replicate
from simulation.required_replications import _metric_values, _project_count

from .experiment_provenance import verify_provenance


QUEUES = {
    "avg_delay_registration": "Registration",
    "avg_delay_emissions": "Emissions",
    "avg_delay_brake_suspension": "Brake/suspension",
    "avg_delay_adjustment": "Adjustment bay",
}
CONFIDENCE = 0.95


def analyze_queues(
    config: SimulationConfig,
    *,
    beta: float = 3.5,
    pilot_n: int = 30,
    max_n: int = 800,
    base_seed: int = 70000,
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Return shared baseline runs, final queue intervals and the pilot plan.

    Keep the shared pilot and extend in batches to the largest C3
    projection among unmet queues, up to the cap.
    """
    if isinstance(beta, bool) or not isinstance(beta, Real) or not isfinite(beta) or beta <= 0:
        raise ValueError("beta must be a positive, finite half-width in minutes")
    if isinstance(pilot_n, bool) or not isinstance(pilot_n, Integral) or pilot_n < 2:
        raise ValueError("pilot_n must be an integer of at least two")
    if isinstance(max_n, bool) or not isinstance(max_n, Integral) or max_n < pilot_n:
        raise ValueError("max_n must be an integer at least as large as pilot_n")
    beta, pilot_n, max_n = float(beta), int(pilot_n), int(max_n)
    pilot = replicate(config, pilot_n, base_seed=base_seed)
    def intervals_for(runs):
        return {
            metric: confidence_interval(_metric_values(runs, metric), conf=CONFIDENCE)
            for metric in QUEUES
        }

    current_intervals = intervals_for(pilot)
    planning = []
    for metric, queue in QUEUES.items():
        interval = current_intervals[metric]
        planning.append({
            "queue": queue,
            "metric": metric,
            "unit": "minutes",
            "pilot_n": interval.n,
            "pilot_mean": interval.mean,
            "pilot_ci_lower": interval.lower,
            "pilot_ci_upper": interval.upper,
            "pilot_half_width": interval.half_width,
            "pilot_estimated_required_n": _project_count(interval, beta),
            "beta": beta,
        })
    plan = pd.DataFrame(planning)
    runs = pilot
    checkpoints = [pilot_n]
    while len(runs) < max_n:
        unmet = [interval for interval in current_intervals.values() if interval.half_width > beta]
        if not unmet:
            break
        completed = len(runs)
        projected = max(_project_count(interval, beta) for interval in unmet)
        target_n = min(max_n, max(completed + 1, projected))
        extra = replicate(config, target_n - completed, base_seed=int(base_seed) + completed)
        extra["replication"] += completed
        runs = pd.concat([runs, extra], ignore_index=True)
        checkpoints.append(target_n)
        current_intervals = intervals_for(runs)
    runs.insert(0, "scenario", "baseline")

    summary = summarize_scenarios(runs, metrics=QUEUES, conf=CONFIDENCE).drop(columns="scenario")
    intervals = plan[["queue", "metric", "pilot_n", "pilot_estimated_required_n", "beta"]].merge(
        summary.rename(columns={"n": "final_n"}), on="metric", validate="one_to_one"
    )
    intervals["target_met"] = intervals["ci_half_width"] <= beta
    plan["max_n"] = max_n
    plan["final_n"] = len(runs)
    plan["checked_sample_sizes"] = " ".join(map(str, checkpoints))
    return runs, intervals, plan


def run(
    output: Path,
    *,
    model_commit: str = "HEAD",
    runner_commit: str = "HEAD",
    beta: float = 3.5,
    pilot_n: int = 30,
    max_n: int = 800,
    base_seed: int = 70000,
) -> None:
    """Run the default baseline and write tables, plot and provenance."""
    provenance = verify_provenance(
        model_commit, runner_commit, runner_files=("scripts/run_baseline_queue_precision.py",)
    )
    if output.exists():
        raise FileExistsError(f"Choose a new output directory: {output}")

    config = SimulationConfig()
    runs, intervals, plan = analyze_queues(
        config, beta=beta, pilot_n=pilot_n, max_n=max_n, base_seed=base_seed
    )
    output.mkdir(parents=True, exist_ok=False)
    for filename, frame in (
        ("replication_results.csv", runs),
        ("queue_confidence_intervals.csv", intervals),
        ("replication_planning.csv", plan),
    ):
        frame.to_csv(output / filename, index=False)

    figure, axes = plt.subplots(figsize=(8, 4), layout="constrained")
    axes.errorbar(
        intervals["mean"].to_numpy(), intervals["queue"].tolist(),
        xerr=intervals["ci_half_width"].to_numpy(), fmt="o", capsize=4,
    )
    axes.invert_yaxis()
    axes.set_xlabel("Mean waiting time per visit (minutes)")
    axes.set_title("Baseline queue delays with 95% Student t intervals")
    axes.grid(axis="x", alpha=0.25)
    figure.savefig(output / "queue_confidence_intervals.png", dpi=140)
    plt.close(figure)

    metadata = {
        **provenance,
        "baseline_config": asdict(config),
        "queue_metrics": QUEUES,
        "confidence_level": CONFIDENCE,
        "beta_minutes": float(beta),
        "pilot_n": int(pilot_n),
        "max_n": int(max_n),
        "final_n": len(runs),
        "pilot_seed_range_inclusive": [int(base_seed), int(base_seed) + int(pilot_n) - 1],
        "final_seed_range_inclusive": [int(runs["seed"].iloc[0]), int(runs["seed"].iloc[-1])],
        "seed_policy": "Consecutive disjoint seeds within the shared sample. The pilot is the retained prefix.",
        "sample_plan": "One shared pilot with extensions to the largest unmet C3 projection, capped at max_n.",
        "checked_sample_sizes": [int(n) for n in plan["checked_sample_sizes"].iloc[0].split()],
        "termination": "Admit before closing and measure through the later of closing and the last exit.",
        "environment": {
            "python": platform.python_version(), "system": platform.system(), "machine": platform.machine(),
            "packages": {name: version(name) for name in ("simpy", "numpy", "pandas", "scipy", "matplotlib")},
        },
        "artifact_sha256": {file.name: sha256(file.read_bytes()).hexdigest() for file in sorted(output.iterdir())},
    }
    (output / "reproducibility.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="A fresh output directory")
    parser.add_argument("--model-commit", default="HEAD")
    parser.add_argument("--runner-commit", default="HEAD")
    parser.add_argument("--beta", type=float, default=3.5, help="Team-selected half-width target in minutes")
    parser.add_argument("--pilot-n", type=int, default=30)
    parser.add_argument("--max-n", type=int, default=800)
    parser.add_argument("--base-seed", type=int, default=70000)
    args = parser.parse_args()
    run(
        args.output, model_commit=args.model_commit, runner_commit=args.runner_commit,
        beta=args.beta, pilot_n=args.pilot_n, max_n=args.max_n, base_seed=args.base_seed,
    )
