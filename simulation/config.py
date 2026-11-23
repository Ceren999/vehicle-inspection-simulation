"""Baseline configuration for Project 17. All time parameters are in minutes."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SimulationConfig:
    """Inputs for one inspection station run.

    Triangular parameters are ordered (minimum, mode, maximum).
    Normal parameters are (mean, standard deviation). Uniform parameters are
    (minimum, maximum). Exponential parameters are means, not rates.
    Resource counts are capacities. Probabilities are fractions in [0, 1].
    """

    interarrival_mean: float = 4.0
    registration_triangular: tuple[float, float, float] = (2.0, 3.0, 5.0)
    emissions_normal: tuple[float, float] = (8.0, 1.5)
    brake_suspension_uniform: tuple[float, float] = (6.0, 10.0)
    adjustment_mean: float = 15.0

    registration_clerks: int = 2
    emissions_lanes: int = 2
    brake_suspension_lanes: int = 2
    mechanics: int = 1

    first_emissions_failure_probability: float = 0.15
    first_brake_suspension_failure_probability: float = 0.10
    retest_failure_probability: float = 0.20

    # TODO(İrem): Define run termination, input validation, and experiment factors.
