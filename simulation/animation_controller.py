"""Deterministic playback of one model run, independent of the renderer."""

from collections.abc import Iterable, Mapping
from dataclasses import dataclass, replace
from math import isfinite
from numbers import Integral, Real
from types import MappingProxyType

from .event_logging import SimulationEvent, chronological_events, validate_events
from .model import SimulationResult


STATIONS = ("registration", "emissions", "brake_suspension", "adjustment")
_STATUS = {
    "arrival": "arrived",
    "queue_enter": "queued",
    "service_start": "in_service",
    "service_end": "service_ended",
    "test_pass": "test_passed",
    "test_fail_first": "adjustment_required",
    "test_fail_retest": "retest_failed",
    "departure": "departed",
    "rejected": "rejected",
}


@dataclass(frozen=True)
class VehicleState:
    """Latest state and the 1-based event order of its current queue entry."""

    status: str
    station: str | None
    pending_retest_station: str | None = None
    failed_stations: tuple[str, ...] = ()
    queue_entry_order: int | None = None

    @property
    def is_retesting(self) -> bool:
        """Whether the vehicle is queued or in service for its re-test."""
        return (
            self.pending_retest_station is not None
            and self.station == self.pending_retest_station
            and self.status in {"queued", "in_service"}
        )


@dataclass(frozen=True)
class StationState:
    """Vehicles waiting and vehicles currently receiving service at a station."""

    queued: int = 0
    busy: int = 0


@dataclass(frozen=True)
class AnimationSnapshot:
    """Immutable state after all events at or before simulation_time."""

    simulation_time: float
    vehicles: Mapping[int, VehicleState]
    stations: Mapping[str, StationState]
    vehicles_in_system: int
    completed_count: int
    rejected_count: int
    event_index: int


def _nonnegative_number(value: float, name: str) -> float:
    if isinstance(value, bool) or not isinstance(value, Real) or not isfinite(value) or value < 0:
        raise ValueError(f"{name} must be a finite nonnegative number")
    return float(value)


class AnimationController:
    """Replay a complete C6 stream or a SimulationResult as station-level state.

    C6 normalizes chronology and retains the recorded order of simultaneous
    events. Missing stations on station events are rejected because counts
    cannot be attributed reliably. A result supplies the full observation
    horizon by default. A raw stream defaults to the time of its last event.
    """

    def __init__(
        self,
        source: SimulationResult | Iterable[SimulationEvent],
        *,
        end_time: float | None = None,
        speed: float = 1.0,
    ) -> None:
        if isinstance(source, SimulationResult):
            if end_time is None:
                end_time = source.metrics["simulation_duration_minutes"]
            source = source.events
        self._events = chronological_events(source)
        report = validate_events(self._events)
        if report.errors or report.warnings:
            raise ValueError("event stream cannot be replayed: " + "; ".join(report.errors + report.warnings))
        last_time = self._events[-1].time_minutes if self._events else 0.0
        self._end_time = _nonnegative_number(last_time if end_time is None else end_time, "end_time")
        if self._end_time < last_time:
            raise ValueError("end_time cannot be before the last event")
        self.speed = speed
        self._clear()
        self._seek(0.0)

    @property
    def events(self) -> tuple[SimulationEvent, ...]:
        return self._events

    @property
    def end_time(self) -> float:
        return self._end_time

    @property
    def speed(self) -> float:
        """Simulated minutes per playback second, relative to a 1x rate."""
        return self._speed

    @speed.setter
    def speed(self, multiplier: float) -> None:
        speed = _nonnegative_number(multiplier, "speed")
        if speed == 0:
            raise ValueError("speed must be positive")
        self._speed = speed

    def _clear(self) -> None:
        self._simulation_time = 0.0
        self._event_index = 0
        self._vehicles: dict[int, VehicleState] = {}
        self._stations = dict.fromkeys(STATIONS, StationState())
        self._completed_count = 0
        self._rejected_count = 0

    def _apply(self, event: SimulationEvent) -> None:
        kind = event.event_type
        vehicle_id = event.vehicle_id
        station = event.station
        status = _STATUS[kind]
        if kind == "arrival":
            self._vehicles[vehicle_id] = VehicleState(status, station)
            return

        previous = self._vehicles[vehicle_id]
        pending = previous.pending_retest_station
        failures = previous.failed_stations
        queue_entry_order = None
        if kind == "queue_enter":
            counts = self._stations[station]
            self._stations[station] = replace(counts, queued=counts.queued + 1)
            queue_entry_order = self._event_index + 1
        elif kind == "service_start":
            counts = self._stations[station]
            self._stations[station] = StationState(counts.queued - 1, counts.busy + 1)
        elif kind == "service_end":
            counts = self._stations[station]
            self._stations[station] = replace(counts, busy=counts.busy - 1)
        elif kind == "test_fail_first":
            pending = station
            failures += (station,)
        elif kind in {"test_pass", "test_fail_retest"}:
            pending = None
        elif kind in {"departure", "rejected"}:
            self._completed_count += 1
            self._rejected_count += int(kind == "rejected")
        self._vehicles[vehicle_id] = VehicleState(
            status, station, pending, failures, queue_entry_order
        )

    def _seek(self, target: float) -> None:
        if target < self._simulation_time:
            self._clear()
        while (
            self._event_index < len(self._events)
            and self._events[self._event_index].time_minutes <= target
        ):
            self._apply(self._events[self._event_index])
            self._event_index += 1
        self._simulation_time = target

    def snapshot(self) -> AnimationSnapshot:
        """Copy the current state into a read-only snapshot.

        Vehicles already exited remain in the mapping. Completed is the
        number of exits including rejections. event_index counts applied events.
        """
        return AnimationSnapshot(
            simulation_time=self._simulation_time,
            vehicles=MappingProxyType(self._vehicles.copy()),
            stations=MappingProxyType(self._stations.copy()),
            vehicles_in_system=len(self._vehicles) - self._completed_count,
            completed_count=self._completed_count,
            rejected_count=self._rejected_count,
            event_index=self._event_index,
        )

    def seek(self, simulation_time: float) -> AnimationSnapshot:
        """Move to a time in [0, end_time], applying all events at that time."""
        target = _nonnegative_number(simulation_time, "simulation_time")
        if target > self.end_time:
            raise ValueError("simulation_time cannot exceed end_time")
        self._seek(target)
        return self.snapshot()

    def advance_to_next_event(self) -> AnimationSnapshot | None:
        """Seek to the next distinct event time, or return None when exhausted."""
        if self._event_index == len(self._events):
            return None
        return self.seek(self._events[self._event_index].time_minutes)

    def reset(self) -> AnimationSnapshot:
        """Rebuild the time-zero snapshot, including any events logged at zero."""
        self._clear()
        return self.seek(0.0)

    def time_for_frame(self, frame_index: int, fps: float) -> float:
        """Map a zero-based frame to simulation minutes, clamped at end_time."""
        if isinstance(frame_index, bool) or not isinstance(frame_index, Integral) or frame_index < 0:
            raise ValueError("frame_index must be a nonnegative integer")
        rate = _nonnegative_number(fps, "fps")
        if rate == 0:
            raise ValueError("fps must be positive")
        return min(self.end_time, int(frame_index) / rate * self.speed)

    def playback_seconds_for_time(self, simulation_time: float) -> float:
        """Return the elapsed playback seconds for a time at the current speed."""
        target = _nonnegative_number(simulation_time, "simulation_time")
        if target > self.end_time:
            raise ValueError("simulation_time cannot exceed end_time")
        return target / self.speed
