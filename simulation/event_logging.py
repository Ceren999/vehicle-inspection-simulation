"""Shared event record contract for the model, logger, and animation."""

from dataclasses import dataclass


@dataclass(frozen=True)
class SimulationEvent:
    """One vehicle event with a simulation timestamp in minutes.

    vehicle_id is unique per vehicle within a run. event_type describes the
    transition, and station identifies the affected station when applicable.
    """

    time_minutes: float
    vehicle_id: int
    event_type: str
    station: str | None = None


# TODO(Ceren): Implement event collection and agree on event names with İrem.
