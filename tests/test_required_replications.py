"""Precision planning checks and real SimPy integration tests."""

from statistics import stdev
from unittest.mock import patch

import pandas as pd
import pytest

from simulation import SimulationConfig
from simulation import required_replications as c3
from simulation.confidence_intervals import confidence_interval
from simulation.replications import replicate


CONFIG = SimulationConfig(arrival_window_minutes=30)
METRIC = "avg_delay_emissions"


def _replicate_values(values, first_seed=1000):
    def replicate_sample(config, n, base_seed):
        offset = base_seed - first_seed
        return pd.DataFrame({
            "replication": range(1, n + 1),
            "seed": range(base_seed, base_seed + n),
            METRIC: values[offset:offset + n],
        })

    return replicate_sample


def test_pilot_projection_uses_c1_and_c2_and_preserves_completed_runs():
    # For [1, 2, 3, 4, 5], the 95% t half-width is about 1.963.
    # With beta=1, ceil(5 * 1.963**2) is 20.
    values = [1, 2, 3, 4, 5] * 4
    with (
        patch.object(c3, "replicate", side_effect=_replicate_values(values)) as run,
        patch.object(c3, "confidence_interval", wraps=confidence_interval) as interval,
    ):
        result = c3.required_replications(CONFIG, METRIC, 1, pilot_replications=5)

    assert [call.args for call in run.call_args_list] == [(CONFIG, 5), (CONFIG, 15)]
    assert [call.kwargs["base_seed"] for call in run.call_args_list] == [1000, 1005]
    assert interval.call_count == 2
    assert result.pilot_interval == confidence_interval(values[:5])
    assert result.estimated_required_replications == result.actual_replications == 20
    assert result.precision_target_met
    assert result.replication_results["replication"].tolist() == list(range(1, 21))
    assert result.replication_results["seed"].tolist() == list(range(1000, 1020))
    assert result.replication_results[METRIC].tolist() == values


def test_zero_variance_stops_after_default_pilot():
    with patch.object(c3, "replicate", side_effect=_replicate_values([7] * 10)) as run:
        result = c3.required_replications(CONFIG, METRIC, 0.01)

    run.assert_called_once_with(CONFIG, 10, base_seed=1000)
    assert result.pilot_replications == result.estimated_required_replications == 10
    assert result.actual_replications == 10
    assert result.sample_standard_deviation == result.achieved_half_width == 0
    assert result.confidence_interval_lower == result.confidence_interval_upper == 7
    assert result.precision_target_met


def test_variance_increase_triggers_another_batch_up_to_the_limit():
    values = [1, 2, 3, 4, 5] + [0, 100] * 9
    with patch.object(c3, "replicate", side_effect=_replicate_values(values)) as run:
        result = c3.required_replications(
            CONFIG, METRIC, 1, pilot_replications=5, max_replications=23
        )

    assert [call.args[1] for call in run.call_args_list] == [5, 15, 3]
    assert [call.kwargs["base_seed"] for call in run.call_args_list] == [1000, 1005, 1020]
    assert result.estimated_required_replications == 20
    assert result.actual_replications == 23
    assert result.achieved_half_width > 1
    assert not result.precision_target_met


def test_tiny_positive_target_honors_the_limit():
    with patch.object(c3, "replicate", side_effect=_replicate_values([1, 2, 3])):
        result = c3.required_replications(
            CONFIG, METRIC, 1e-300, pilot_replications=2, max_replications=3
        )
    assert result.estimated_required_replications > 3
    assert result.actual_replications == 3
    assert not result.precision_target_met


@pytest.mark.parametrize("beta", [0, -1, float("nan"), float("inf"), True])
def test_invalid_target(beta):
    with pytest.raises(ValueError, match="beta"):
        c3.required_replications(CONFIG, METRIC, beta)


@pytest.mark.parametrize("conf", [0, 1, float("nan"), True])
def test_invalid_confidence(conf):
    with pytest.raises(ValueError, match="conf"):
        c3.required_replications(CONFIG, METRIC, 1, conf=conf)


@pytest.mark.parametrize("metric", ["", "unknown", "seed", "replication", None])
def test_invalid_metric(metric):
    with pytest.raises(ValueError, match="metric"):
        c3.required_replications(CONFIG, metric, 1)


@pytest.mark.parametrize(
    "settings",
    [
        {"pilot_replications": 1},
        {"pilot_replications": 2.5},
        {"max_replications": 9},
        {"max_replications": 10.5},
        {"max_replications": True},
    ],
)
def test_invalid_replication_limits(settings):
    with pytest.raises(ValueError, match="replications"):
        c3.required_replications(CONFIG, METRIC, 1, **settings)


@pytest.mark.parametrize("bad_value", [None, float("nan"), float("inf"), "missing", True])
def test_invalid_metric_observation(bad_value):
    with patch.object(c3, "replicate", side_effect=_replicate_values([1, bad_value])):
        with pytest.raises(ValueError, match="finite numeric value"):
            c3.required_replications(CONFIG, METRIC, 1, pilot_replications=2)


def test_insufficient_observations_are_rejected():
    incomplete_pilot = pd.DataFrame({METRIC: [1]})
    with patch.object(c3, "replicate", return_value=incomplete_pilot):
        with pytest.raises(ValueError, match="at least two"):
            c3.required_replications(CONFIG, METRIC, 1, pilot_replications=2)


@pytest.mark.parametrize("metric", [METRIC, "avg_time_in_system"])
def test_real_model_is_reproducible_and_final_interval_matches_samples(metric):
    settings = dict(pilot_replications=3, max_replications=6, base_seed=250, conf=0.9)
    result = c3.required_replications(CONFIG, metric, 0.000001, **settings)
    repeated = c3.required_replications(CONFIG, metric, 0.000001, **settings)
    runs = result.replication_results
    pd.testing.assert_frame_equal(runs, repeated.replication_results)
    pd.testing.assert_frame_equal(runs, replicate(CONFIG, result.actual_replications, 250))
    interval = confidence_interval(runs[metric], conf=0.9)
    assert result.actual_replications == interval.n == 6
    assert result.sample_standard_deviation == stdev(runs[metric])
    assert result.sample_mean == interval.mean
    assert result.confidence_interval_lower == interval.lower
    assert result.confidence_interval_upper == interval.upper
    assert result.achieved_half_width == interval.half_width
    assert not result.precision_target_met
