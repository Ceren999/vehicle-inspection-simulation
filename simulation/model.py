"""Public contract for one SimPy replication."""

from dataclasses import dataclass

from .config import SimulationConfig
from .event_logging import SimulationEvent


@dataclass(frozen=True)
class SimulationResult:
    """Outputs from one completed replication.

    seed records the run's random seed. metrics maps stable metric names to
    numeric run-level observations, for example mean waiting time in minutes,
    completed vehicle counts, and utilization fractions. İrem will define
    the final metric names and measurement rules.

    events contains the run's vehicle events in nondecreasing simulation-time
    order. Ties preserve the order in which events were recorded.
    """

    seed: int
    metrics: dict[str, float | int]
    events: tuple[SimulationEvent, ...]


def run_simulation(config: SimulationConfig, seed: int) -> SimulationResult:
    """Run one independent replication with the given inputs and random seed."""
    # TODO(İrem): Implement SimPy processes, routing, resources, and measurements.
    raise NotImplementedError("The SimPy model is pending implementation.")
