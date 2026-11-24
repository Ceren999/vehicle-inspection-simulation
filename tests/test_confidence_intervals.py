"""Numerical and input checks for run-level t intervals."""

import numpy as np
import pandas as pd
import pytest

from simulation.confidence_intervals import confidence_interval


def test_t_interval_for_known_sample():
    result = confidence_interval(np.array([1, 2, 3, 4, 5]))
    # Sample variance = 2.5 and the 97.5th percentile of t(4) = 2.7764451.
    assert result == pytest.approx((3, 1.0367568, 4.9632432, 1.9632432, 5))


def test_series_drops_missing_and_uses_two_observations():
    values = pd.Series([2, None, np.nan, pd.NA, 4], dtype="Float64")
    result = confidence_interval(values, conf=0.90)
    # Standard error = 1 and the 95th percentile of t(1) = 6.3137515.
    assert result == pytest.approx((3, -3.3137515, 9.3137515, 6.3137515, 2))


def test_constant_sample_collapses_to_mean():
    assert confidence_interval([7, 7, 7]) == (7, 7, 7, 0, 3)


@pytest.mark.parametrize("values", [[], [1], [None, np.nan], [1, None]])
def test_insufficient_data(values):
    with pytest.raises(ValueError, match="at least two"):
        confidence_interval(values)


@pytest.mark.parametrize("conf", [0, 1, -0.1, np.nan, True, "0.95"])
def test_invalid_confidence_level(conf):
    with pytest.raises(ValueError, match="conf must"):
        confidence_interval([1, 2], conf=conf)


@pytest.mark.parametrize("values", [[1, np.inf], [1, "2"], [[1], [2]], [1, True], 3])
def test_invalid_samples(values):
    with pytest.raises(ValueError, match="values must"):
        confidence_interval(values)
