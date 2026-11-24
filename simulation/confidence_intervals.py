"""Student's t confidence intervals for independent replication observations."""

from collections.abc import Iterable, Mapping
from math import isfinite, isnan, sqrt
from numbers import Real
from statistics import mean, stdev
from typing import NamedTuple

import pandas as pd
from scipy.stats import t


class ConfidenceInterval(NamedTuple):
    """Sample mean, two-sided bounds, half-width, and retained sample count."""

    mean: float
    lower: float
    upper: float
    half_width: float
    n: int


def confidence_interval(values: Iterable[float], conf: float = 0.95) -> ConfidenceInterval:
    """Compute a two-sided Student's t interval from one-dimensional data.

    Accepts a Pandas Series, numeric array, or other iterable of real values.
    Missing observations (None, NaN, pandas.NA, or pandas.NaT) are omitted.
    At least two observations must remain. Infinite and nonnumeric values
    raise ValueError. Constant samples yield a zero-width interval.
    """
    if isinstance(conf, bool) or not isinstance(conf, Real) or not 0 < conf < 1:
        raise ValueError("conf must be a number strictly between 0 and 1")
    if (
        isinstance(values, (str, bytes, Mapping))
        or not isinstance(values, Iterable)
        or getattr(values, "ndim", 1) != 1
    ):
        raise ValueError("values must be a one-dimensional iterable of numbers")

    sample = []
    for value in values:
        if value is None or value is pd.NA or value is pd.NaT:
            continue
        if isinstance(value, bool) or not isinstance(value, Real):
            raise ValueError("values must contain only real numbers or missing observations")
        observation = float(value)
        if isnan(observation):
            continue
        if not isfinite(observation):
            raise ValueError("values must be finite")
        sample.append(observation)

    n = len(sample)
    if n < 2:
        raise ValueError("at least two nonmissing observations are required")

    center = mean(sample)
    standard_error = stdev(sample) / sqrt(n)
    critical_value = t.isf((1 - conf) / 2, df=n - 1)
    half_width = float(critical_value * standard_error)
    return ConfidenceInterval(center, center - half_width, center + half_width, half_width, n)
