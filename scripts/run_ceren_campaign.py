"""Reproduce the prespecified C4 experiment from the repository root."""

import argparse
from dataclasses import asdict
from importlib.metadata import version
import json
from pathlib import Path
import platform

from matplotlib import pyplot as plt
import pandas as pd

from .experiment_provenance import verify_provenance

from simulation import SimulationConfig
from simulation.analysis import (
    compare_scenarios,
    export_analysis_csv,
    plot_scenario_differences,
    plot_scenario_means,
    summarize_scenarios,
)
from simulation.campaign_analysis import campaign_configs, run_campaign_analysis
from simulation.required_replications import required_replications


PRIMARY = "avg_time_in_system"
SECONDARY = (
    "avg_delay_emissions", "avg_delay_brake_suspension", "avg_delay_adjustment",
    "avg_queue_length_adjustment", "utilization_adjustment", "rejection_rate",
    "vehicles_arrived", "vehicles_passed_direct", "vehicles_passed_retest",
    "vehicles_rejected",
)
CONFIDENCE = 0.95
PILOT_N = 30
MEAN_TARGET = 3.5
DIFFERENCE_TARGET = 5.0
MIN_N = 100
MAX_N = 800
PILOT_ROOTS = {"baseline": 1000, "campaign": 2000}
FINAL_ROOTS = {"baseline": 10000, "campaign": 20000}


def run(output: Path, model_commit: str, *, runner_commit: str = "HEAD") -> None:
    provenance = verify_provenance(
        model_commit, runner_commit, runner_files=('scripts/run_ceren_campaign.py', 'simulation/campaign_analysis.py'),
    )
    output.mkdir(parents=True, exist_ok=False)
    config = SimulationConfig()
    scenarios = dict(zip(("baseline", "campaign"), campaign_configs(config), strict=True))
    pilots = {
        name: required_replications(
            scenario, PRIMARY, MEAN_TARGET, conf=CONFIDENCE, pilot_replications=PILOT_N,
            max_replications=PILOT_N, base_seed=PILOT_ROOTS[name],
        )
        for name, scenario in scenarios.items()
    }
    n = min(MAX_N, max(MIN_N, *(pilot.estimated_required_replications for pilot in pilots.values())))
    result = run_campaign_analysis(
        config, n, conf=CONFIDENCE, baseline_seed=FINAL_ROOTS["baseline"],
        campaign_seed=FINAL_ROOTS["campaign"],
    )
    summary = summarize_scenarios(result.replications, conf=CONFIDENCE)
    comparison = compare_scenarios(result.replications, "baseline", conf=CONFIDENCE)
    export_analysis_csv(output, result.replications, summary, comparison)

    primary_means = summary.loc[summary["metric"] == PRIMARY].set_index("scenario")
    primary_difference = comparison.set_index("metric").loc[PRIMARY]
    difference_half_width = (primary_difference.difference_ci_upper - primary_difference.difference_ci_lower) / 2
    planning = []
    for name, pilot in pilots.items():
        final = primary_means.loc[name]
        planning.append({
            "estimand": name, "pilot_n": PILOT_N, "pilot_seed_first": PILOT_ROOTS[name],
            "pilot_seed_last": PILOT_ROOTS[name] + PILOT_N - 1,
            "pilot_std_minutes": pilot.sample_standard_deviation,
            "pilot_half_width_minutes": pilot.achieved_half_width,
            "c3_projected_n": pilot.estimated_required_replications,
            "final_n_per_scenario": n, "target_half_width_minutes": MEAN_TARGET,
            "final_half_width_minutes": final.ci_half_width,
            "target_met": final.ci_half_width <= MEAN_TARGET,
        })
    planning.append({
        "estimand": "campaign_minus_baseline", "pilot_n": pd.NA,
        "pilot_seed_first": pd.NA, "pilot_seed_last": pd.NA, "pilot_std_minutes": pd.NA,
        "pilot_half_width_minutes": pd.NA, "c3_projected_n": pd.NA, "final_n_per_scenario": n,
        "target_half_width_minutes": DIFFERENCE_TARGET, "final_half_width_minutes": difference_half_width,
        "target_met": difference_half_width <= DIFFERENCE_TARGET,
    })
    pd.DataFrame(planning).to_csv(output / "replication_planning.csv", index=False)

    for metric, make_plot, data, label in (
        (PRIMARY, plot_scenario_means, summary, "primary_means"),
        (PRIMARY, plot_scenario_differences, comparison, "primary_difference"),
        ("avg_delay_adjustment", plot_scenario_differences, comparison, "adjustment_wait_difference"),
        ("rejection_rate", plot_scenario_differences, comparison, "rejection_rate_difference"),
    ):
        figure = make_plot(data, metric)
        figure.savefig(output / f"{label}.png", dpi=140)
        plt.close(figure)

    metadata = {
        **provenance,
        "scenario_configs": {name: asdict(scenario) for name, scenario in scenarios.items()},
        "seed_policy": "Each seed is the scenario/phase root plus its zero-based run offset. Pilot and final ranges are disjoint.",
        "pilot_seed_ranges_inclusive": {name: [root, root + PILOT_N - 1] for name, root in PILOT_ROOTS.items()},
        "final_seed_ranges_inclusive": {name: [root, root + n - 1] for name, root in FINAL_ROOTS.items()},
        "pilot_replications_per_scenario": PILOT_N,
        "final_replications_per_scenario": n,
        "final_replication_floor": MIN_N,
        "final_replication_cap": MAX_N,
        "confidence_level": CONFIDENCE,
        "primary_metric": PRIMARY,
        "secondary_metrics": list(SECONDARY),
        "exported_metrics": comparison["metric"].tolist(),
        "mean_target_half_width_minutes": MEAN_TARGET,
        "difference_target_half_width_minutes": DIFFERENCE_TARGET,
        "termination": "Admit before closing and measure through the later of closing and the last exit.",
        "methods": "C3 pilot Student t projections, fresh fixed-size C4 final runs, C2 Student t mean intervals and C4/C5 Welch–Satterthwaite difference intervals.",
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
    args = parser.parse_args()
    run(args.output, args.model_commit, runner_commit=args.runner_commit)
