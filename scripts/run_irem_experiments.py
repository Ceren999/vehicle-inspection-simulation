"""Reproduce the I5 (emissions lanes) and I6 (second mechanic) experiments.

Mirrors scripts/run_ceren_campaign.py's C3-pilot-then-fixed-final-sample
methodology, extended to the three-scenario (I5) and two-scenario (I6)
comparisons instead of a single baseline/alternative pair.
"""

import argparse
from dataclasses import asdict, replace
from importlib.metadata import version
from hashlib import sha256
import json
from pathlib import Path
import platform

from matplotlib import pyplot as plt
import pandas as pd

from .experiment_provenance import verify_provenance

from simulation import SimulationConfig
from simulation.analysis import compare_scenarios, export_analysis_csv, summarize_scenarios
from simulation.confidence_intervals import confidence_interval
from simulation.emissions_lane_experiment import (
    BASELINE_LANES,
    LANE_COUNTS,
    DEFAULT_METRICS as LANE_METRICS,
    LaneExperimentResult,
    plot_lane_difference,
    plot_lane_metric,
    run_lane_experiment,
)
from simulation.mechanic_experiment import (
    BASELINE_MECHANICS,
    MECHANIC_COUNTS,
    plot_mechanic_difference,
    plot_mechanic_metric,
    run_mechanic_experiment,
)
from simulation.replications import replicate
from simulation.required_replications import _project_count, required_replications

CONFIDENCE = 0.95
PILOT_N = 20
MEAN_TARGET_MINUTES = 10.0
MIN_N = 60
MAX_N = 150
LANE_PILOT_ROOT = 50000
MECHANIC_PILOT_ROOT = 60000
LANE_FINAL_ROOT = 51000
MECHANIC_FINAL_ROOT = 61000
ONE_LANE_EXTENSION_ROOT = 51300


def _plan_n(config: SimulationConfig, scenarios: dict, metric: str, pilot_root: int) -> tuple[int, list[dict]]:
    """Pilot every scenario on one metric; return the common final n and a planning log."""
    rows = []
    projections = []
    for index, (label, scenario_config) in enumerate(scenarios.items()):
        pilot = required_replications(
            scenario_config, metric, MEAN_TARGET_MINUTES, conf=CONFIDENCE,
            pilot_replications=PILOT_N, max_replications=PILOT_N, base_seed=pilot_root + index * PILOT_N,
        )
        projections.append(pilot.estimated_required_replications)
        rows.append({
            "scenario": label, "pilot_n": PILOT_N,
            "pilot_seed_first": pilot_root + index * PILOT_N,
            "pilot_seed_last": pilot_root + index * PILOT_N + PILOT_N - 1,
            "pilot_std": pilot.sample_standard_deviation,
            "pilot_half_width": pilot.achieved_half_width,
            "c3_projected_n": pilot.estimated_required_replications,
        })
    n = min(MAX_N, max(MIN_N, *projections))
    for row in rows:
        row["final_n_per_scenario"] = n
        row["target_half_width_minutes"] = MEAN_TARGET_MINUTES
    return n, rows


def _extend_one_lane(
    archive: Path, reproduced: LaneExperimentResult, config: SimulationConfig
) -> tuple[LaneExperimentResult, dict]:
    """Keep all historical rows and add one fixed, variance-planned batch."""
    original = pd.read_csv(archive, float_precision="round_trip")
    pd.testing.assert_frame_equal(
        original, reproduced.replications, check_dtype=False, rtol=1e-11, atol=1e-11
    )
    metric = "avg_delay_emissions"
    historical = original.loc[original["scenario"] == "1 lane", metric]
    original_ci = confidence_interval(historical, CONFIDENCE)
    projected = _project_count(original_ci, MEAN_TARGET_MINUTES)
    total = max(original_ci.n, min(MAX_N, projected))
    extra_n = total - original_ci.n
    if original["seed"].between(ONE_LANE_EXTENSION_ROOT, ONE_LANE_EXTENSION_ROOT + extra_n - 1).any():
        raise ValueError("Extension seed block overlaps archived observations")
    combined = original
    if extra_n:
        added = replicate(config, extra_n, base_seed=ONE_LANE_EXTENSION_ROOT)
        added.insert(0, "scenario", "1 lane")
        added["replication"] += original_ci.n
        one_lane = original["scenario"].eq("1 lane")
        combined = pd.concat([original.loc[one_lane], added, original.loc[~one_lane]], ignore_index=True)
    summary = summarize_scenarios(combined, metrics=LANE_METRICS, conf=CONFIDENCE)
    comparison = compare_scenarios(combined, "2 lanes", metrics=LANE_METRICS, conf=CONFIDENCE)
    final_ci = confidence_interval(combined.loc[combined["scenario"] == "1 lane", metric], CONFIDENCE)
    return LaneExperimentResult(combined, summary, comparison), {
        "metric": metric,
        "historical_n": original_ci.n,
        "historical_half_width_minutes": original_ci.half_width,
        "target_half_width_minutes": MEAN_TARGET_MINUTES,
        "c3_projected_n": projected,
        "max_one_lane_n": MAX_N,
        "additional_n": extra_n,
        "additional_seed_first": ONE_LANE_EXTENSION_ROOT if extra_n else None,
        "additional_seed_last": ONE_LANE_EXTENSION_ROOT + extra_n - 1 if extra_n else None,
        "final_n": final_ci.n,
        "final_half_width_minutes": final_ci.half_width,
        "target_met": final_ci.half_width <= MEAN_TARGET_MINUTES,
        "archive_sha256": sha256(archive.read_bytes()).hexdigest(),
    }


def run(
    output: Path,
    model_commit: str,
    *,
    runner_commit: str = "HEAD",
    extend_one_lane_from: Path | None = None,
) -> None:
    provenance = verify_provenance(
        model_commit, runner_commit, runner_files=('scripts/run_irem_experiments.py', 'simulation/emissions_lane_experiment.py', 'simulation/mechanic_experiment.py'),
    )
    output.mkdir(parents=True, exist_ok=False)
    config = SimulationConfig()

    lane_scenarios = {lanes: replace(config, emissions_lanes=lanes) for lanes in LANE_COUNTS}
    mechanic_scenarios = {mechanics: replace(config, mechanics=mechanics) for mechanics in MECHANIC_COUNTS}

    lane_n, lane_plan = _plan_n(config, lane_scenarios, "avg_delay_emissions", LANE_PILOT_ROOT)
    mechanic_n, mechanic_plan = _plan_n(config, mechanic_scenarios, "avg_delay_adjustment", MECHANIC_PILOT_ROOT)

    lane_result = run_lane_experiment(config, lane_n, base_seed=LANE_FINAL_ROOT, conf=CONFIDENCE)
    mechanic_result = run_mechanic_experiment(config, mechanic_n, base_seed=MECHANIC_FINAL_ROOT, conf=CONFIDENCE)

    lane_dir, mechanic_dir = output / "lane_experiment", output / "mechanic_experiment"
    export_analysis_csv(lane_dir, lane_result.replications, lane_result.summary, lane_result.comparison)
    export_analysis_csv(mechanic_dir, mechanic_result.replications, mechanic_result.summary, mechanic_result.comparison)
    pd.DataFrame(lane_plan).to_csv(lane_dir / "replication_planning.csv", index=False)
    pd.DataFrame(mechanic_plan).to_csv(mechanic_dir / "replication_planning.csv", index=False)

    plots = [
        ("avg_delay_emissions", plot_lane_metric, lane_result, "emissions_delay_means", lane_dir),
        ("utilization_emissions", plot_lane_metric, lane_result, "emissions_utilization_means", lane_dir),
        ("avg_time_in_system", plot_lane_metric, lane_result, "time_in_system_means", lane_dir),
        ("avg_delay_emissions", plot_lane_difference, lane_result, "emissions_delay_difference", lane_dir),
        ("rejection_rate", plot_lane_difference, lane_result, "rejection_rate_difference", lane_dir),
        ("avg_delay_adjustment", plot_mechanic_metric, mechanic_result, "adjustment_delay_means", mechanic_dir),
        ("utilization_adjustment", plot_mechanic_metric, mechanic_result, "adjustment_utilization_means", mechanic_dir),
        ("avg_time_in_system", plot_mechanic_metric, mechanic_result, "time_in_system_means", mechanic_dir),
        ("avg_delay_adjustment", plot_mechanic_difference, mechanic_result, "adjustment_delay_difference", mechanic_dir),
        ("rejection_rate", plot_mechanic_difference, mechanic_result, "rejection_rate_difference", mechanic_dir),
    ]
    extension = None
    if extend_one_lane_from is not None:
        expanded, extension = _extend_one_lane(extend_one_lane_from, lane_result, lane_scenarios[1])
        expanded_dir = output / "lane_experiment_expanded"
        export_analysis_csv(expanded_dir, expanded.replications, expanded.summary, expanded.comparison)
        pd.DataFrame([extension]).to_csv(expanded_dir / "replication_planning.csv", index=False)
        plots.extend(
            (metric, make_plot, expanded, label, expanded_dir)
            for metric, make_plot, _, label, directory in plots.copy() if directory == lane_dir
        )

    for metric, make_plot, result, label, out_dir in plots:
        figure = make_plot(result, metric)
        figure.savefig(out_dir / f"{label}.png", dpi=140)
        plt.close(figure)

    metadata = {
        **provenance,
        "lane_scenario_configs": {str(k): asdict(v) for k, v in lane_scenarios.items()},
        "mechanic_scenario_configs": {str(k): asdict(v) for k, v in mechanic_scenarios.items()},
        "final_seed_ranges_inclusive": {
            experiment: {
                str(scenario): [root + i * n, root + (i + 1) * n - 1]
                for i, scenario in enumerate(scenarios)
            }
            for experiment, scenarios, root, n in (
                ("lane", LANE_COUNTS, LANE_FINAL_ROOT, lane_n),
                ("mechanic", MECHANIC_COUNTS, MECHANIC_FINAL_ROOT, mechanic_n),
            )
        },
        "one_lane_extension": extension,
        "baseline_lanes": BASELINE_LANES,
        "baseline_mechanics": BASELINE_MECHANICS,
        "seed_policy": "Each seed is the scenario/phase root plus its zero-based run offset. Pilot and final ranges are disjoint.",
        "lane_final_replications_per_scenario": lane_n,
        "mechanic_final_replications_per_scenario": mechanic_n,
        "pilot_replications_per_scenario": PILOT_N,
        "mean_target_half_width_minutes": MEAN_TARGET_MINUTES,
        "final_replication_floor": MIN_N,
        "final_replication_cap": MAX_N,
        "confidence_level": CONFIDENCE,
        "termination": "Admit before closing and measure through the later of closing and the last exit.",
        "methods": "C3 pilot Student t projections (one pilot per scenario, common final n), C1 fresh fixed-size final runs, C2 Student t mean intervals, C5 Welch-Satterthwaite difference intervals.",
        "environment": {
            "python": platform.python_version(), "system": platform.system(), "machine": platform.machine(),
            "packages": {package: version(package) for package in ("simpy", "numpy", "pandas", "scipy", "matplotlib")},
        },
    }
    (output / "reproducibility.json").write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path, help="A new directory for generated results")
    parser.add_argument("--model-commit", default="HEAD", help="Expected Git revision of simulation code")
    parser.add_argument("--runner-commit", default="HEAD", help="Expected Git revision of the runner and scenario code")
    parser.add_argument("--extend-one-lane-from", type=Path, help="Historical I5 replication CSV to extend")
    args = parser.parse_args()
    run(
        args.output, args.model_commit, runner_commit=args.runner_commit,
        extend_one_lane_from=args.extend_one_lane_from,
    )
