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

    # Arrivals stop after this many minutes; vehicles already in the system
    # keep draining through the remaining stations until they finish.
    arrival_window_minutes: float = 8 * 60
    # Lower bound applied to every sampled service duration (O1 assumption).
    min_service_duration: float = 0.1

    def __post_init__(self) -> None:
        for capacity_name in (
            "registration_clerks",
            "emissions_lanes",
            "brake_suspension_lanes",
            "mechanics",
        ):
            if getattr(self, capacity_name) < 1:
                raise ValueError(f"{capacity_name} must be at least 1")

        for probability_name in (
            "first_emissions_failure_probability",
            "first_brake_suspension_failure_probability",
            "retest_failure_probability",
        ):
            value = getattr(self, probability_name)
            if not 0.0 <= value <= 1.0:
                raise ValueError(f"{probability_name} must be between 0 and 1")

        if self.interarrival_mean <= 0:
            raise ValueError("interarrival_mean must be positive")
        if self.arrival_window_minutes <= 0:
            raise ValueError("arrival_window_minutes must be positive")
        if self.min_service_duration < 0:
            raise ValueError("min_service_duration must not be negative")
