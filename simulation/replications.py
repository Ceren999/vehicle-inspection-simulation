"""Run independent replications and collect the model's numeric metrics."""

from math import isfinite
from numbers import Integral

import pandas as pd

from .config import SimulationConfig
from .model import run_simulation


def _validate_config(config: SimulationConfig) -> None:
    if not isinstance(config, SimulationConfig):
        raise TypeError("config must be a SimulationConfig")

    for name in ("registration_clerks", "emissions_lanes", "brake_suspension_lanes", "mechanics"):
        capacity = getattr(config, name)
        if isinstance(capacity, bool) or not isinstance(capacity, Integral):
            raise ValueError(f"{name} must be a positive integer")

    for name in ("interarrival_mean", "adjustment_mean", "arrival_window_minutes"):
        value = getattr(config, name)
        if not isfinite(value) or value <= 0:
            raise ValueError(f"{name} must be finite and positive")

    if not isfinite(config.min_service_duration):
        raise ValueError("min_service_duration must be finite")

    minimum, mode, maximum = config.registration_triangular
    mean, std = config.emissions_normal
    low, high = config.brake_suspension_uniform
    if not all(isfinite(value) for value in (minimum, mode, maximum, mean, std, low, high)):
        raise ValueError("distribution parameters must be finite")
    if not 0 <= minimum <= mode <= maximum:
        raise ValueError("registration_triangular requires 0 <= minimum <= mode <= maximum")
    if std < 0:
        raise ValueError("emissions_normal standard deviation must be nonnegative")
    if not 0 <= low <= high:
        raise ValueError("brake_suspension_uniform requires 0 <= minimum <= maximum")


def replicate(config: SimulationConfig, n: int, base_seed: int = 1000) -> pd.DataFrame:
    """Return one row per run with replication (1-based), seed, and model metrics.

    Each run gets a fresh model environment and seed base_seed + offset,
    where offset starts at zero. Use nonoverlapping seed ranges for independent
    scenario samples. The frame includes the model's metric names verbatim.
    """
    _validate_config(config)
    if isinstance(n, bool) or not isinstance(n, Integral) or n < 1:
        raise ValueError("n must be a positive integer")
    if isinstance(base_seed, bool) or not isinstance(base_seed, Integral) or base_seed < 0:
        raise ValueError("base_seed must be a nonnegative integer")

    rows = []
    for offset in range(int(n)):
        result = run_simulation(config, seed=int(base_seed) + offset)
        rows.append({"replication": offset + 1, "seed": result.seed, **result.metrics})
    return pd.DataFrame.from_records(rows)
