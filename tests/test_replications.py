"""Checks of replication metadata and metrics from the real model."""

from dataclasses import replace

import pandas as pd
import pytest

from simulation import SimulationConfig, run_simulation
from simulation.replications import replicate


CONFIG = SimulationConfig(arrival_window_minutes=30)


def test_fixed_seed_reproduces_the_replication_table():
    pd.testing.assert_frame_equal(replicate(CONFIG, 3), replicate(CONFIG, 3))


def test_result_columns_and_values_match_individual_model_runs():
    runs = replicate(CONFIG, 3, base_seed=20)
    results = [run_simulation(CONFIG, seed) for seed in (20, 21, 22)]

    assert runs.shape == (3, len(results[0].metrics) + 2)
    assert list(runs.columns) == ["replication", "seed", *results[0].metrics]
    assert runs["replication"].tolist() == [1, 2, 3]
    assert runs["seed"].tolist() == [20, 21, 22]
    assert {
        "avg_delay_emissions",
        "avg_queue_length_emissions",
        "utilization_emissions",
        "avg_time_in_system",
        "rejection_rate",
    } <= set(runs.columns)
    assert list(runs.select_dtypes(include="number").columns) == list(runs.columns)
    assert runs.drop(columns=["replication", "seed"]).to_dict("records") == [
        result.metrics for result in results
    ]


@pytest.mark.parametrize("n", [0, -1, 1.5, True])
def test_invalid_replication_count(n):
    with pytest.raises(ValueError, match="n must"):
        replicate(CONFIG, n)


@pytest.mark.parametrize("seed", [-1, 1.5, True])
def test_invalid_base_seed(seed):
    with pytest.raises(ValueError, match="base_seed"):
        replicate(CONFIG, 1, base_seed=seed)


def test_invalid_config_type():
    with pytest.raises(TypeError, match="SimulationConfig"):
        replicate({}, 1)


@pytest.mark.parametrize(
    "fields",
    [
        {"arrival_window_minutes": float("inf")},
        {"adjustment_mean": 0},
        {"emissions_lanes": 1.5},
        {"emissions_normal": (8, -1)},
        {"registration_triangular": (2, 5, 3)},
        {"brake_suspension_uniform": (10, 6)},
    ],
)
def test_invalid_config_values(fields):
    with pytest.raises(ValueError):
        replicate(replace(CONFIG, **fields), 1)
