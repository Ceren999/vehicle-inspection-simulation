"""Single-run validation: event-log reconstruction must match run_simulation's
own internally tracked metrics (Project 17, I4)."""

from simulation import SimulationConfig, run_simulation
from simulation.single_run import (
    STATIONS,
    plot_overview,
    reconstruct_vehicle_outcomes,
    validate_against_metrics,
)

BASE_CONFIG = SimulationConfig()


def test_reconstructed_metrics_match_reported_metrics_across_seeds():
    for seed in (1, 2, 3, 42, 100):
        result = run_simulation(BASE_CONFIG, seed=seed)
        mismatches = validate_against_metrics(BASE_CONFIG, result)
        assert mismatches == {}, f"seed={seed}: {mismatches}"


def test_reconstructed_vehicle_outcomes_match_metrics():
    result = run_simulation(BASE_CONFIG, seed=7)
    outcomes = reconstruct_vehicle_outcomes(result.events)

    assert len(outcomes["passed_direct"]) == result.metrics["vehicles_passed_direct"]
    assert len(outcomes["passed_retest"]) == result.metrics["vehicles_passed_retest"]
    assert len(outcomes["rejected"]) == result.metrics["vehicles_rejected"]


def test_plot_overview_builds_one_axes_pair_per_station_plus_system():
    result = run_simulation(BASE_CONFIG, seed=9)
    fig = plot_overview(result)
    try:
        assert len(fig.axes) == len(STATIONS) * 2 + 1
    finally:
        import matplotlib.pyplot as plt

        plt.close(fig)
