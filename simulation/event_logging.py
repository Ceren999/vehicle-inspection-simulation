"""Validate, order, and export vehicle events emitted by one simulation run."""

from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from math import isfinite
from numbers import Integral, Real
from pathlib import Path

import pandas as pd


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


@dataclass(frozen=True)
class EventValidation:
    """Errors invalidate the stream. Warnings identify incomplete evidence."""

    errors: tuple[str, ...]
    warnings: tuple[str, ...]

    @property
    def valid(self) -> bool:
        return not self.errors


_TEST_STATIONS = {"emissions", "brake_suspension"}
_STATIONS = _TEST_STATIONS | {"registration", "adjustment"}
_VISIT_EVENTS = {"queue_enter", "service_start", "service_end"}
_TEST_EVENTS = {"test_pass", "test_fail_first", "test_fail_retest"}
_RUN_EVENTS = {"arrival", "departure", "rejected"}
_EVENT_TYPES = _VISIT_EVENTS | _TEST_EVENTS | _RUN_EVENTS
_COLUMNS = ["run_id", "event_order", "time_minutes", "vehicle_id", "event_type", "station"]


def _record_error(event: object) -> str | None:
    if not isinstance(event, SimulationEvent):
        return "expected a SimulationEvent"
    time = event.time_minutes
    if isinstance(time, bool) or not isinstance(time, Real) or not isfinite(time) or time < 0:
        return "time_minutes must be finite and nonnegative"
    if isinstance(event.vehicle_id, bool) or not isinstance(event.vehicle_id, Integral) or event.vehicle_id < 1:
        return "vehicle_id must be a positive integer"
    kind = event.event_type
    if not isinstance(kind, str) or kind not in _EVENT_TYPES:
        return f"unknown event_type {kind!r}"
    station = event.station
    if station is not None and (not isinstance(station, str) or station not in _STATIONS):
        return f"unknown station {station!r}"
    if kind in _RUN_EVENTS and station is not None:
        return f"{kind} is a system event and must omit station"
    if kind in _TEST_EVENTS and station is not None and station not in _TEST_STATIONS:
        return f"{kind} requires an inspection test station when station is recorded"
    return None


def _validate_vehicle(history: list[tuple[int, SimulationEvent]]) -> str | None:
    """Return the first contradictory transition for one vehicle, if present."""
    expected = {"arrival"}
    station = None
    test_station = None
    retest = False

    for index, event in history:
        kind = event.event_type
        if kind not in expected or (event.station is not None and event.station != station):
            next_events = ", ".join(sorted(expected)) if expected else "no further events after exit"
            location = f" at {station}" if station else ""
            return (
                f"event {index}, vehicle {event.vehicle_id}: expected {next_events}{location}, "
                f"got {kind} at {event.station}"
            )

        if kind == "arrival":
            expected, station = {"queue_enter"}, "registration"
        elif kind == "queue_enter":
            expected = {"service_start"}
        elif kind == "service_start":
            expected = {"service_end"}
        elif kind == "service_end":
            if station == "registration":
                expected, station = {"queue_enter"}, "emissions"
            elif station == "adjustment":
                expected, station = {"queue_enter"}, test_station
            else:
                expected = {"test_pass", "test_fail_retest" if retest else "test_fail_first"}
        elif kind == "test_fail_first":
            test_station, retest = station, True
            expected, station = {"queue_enter"}, "adjustment"
        elif kind == "test_pass":
            retest = False
            if station == "emissions":
                expected, station = {"queue_enter"}, "brake_suspension"
            else:
                expected, station = {"departure"}, None
        elif kind == "test_fail_retest":
            expected, station = {"rejected"}, None
        else:
            expected = set()
    return None


def validate_events(
    events: Iterable[SimulationEvent], *, complete: bool = True
) -> EventValidation:
    """Check order, field values, and each vehicle's route within a single run.

    With complete=False, a valid history may stop before its terminal event.
    A missing station on a station-scoped event warrants a warning. Checks
    still enforce the event sequence and any station references that exist.
    Diagnostic event numbers are one-based positions in the supplied stream.
    """
    errors = []
    warnings = []
    histories = defaultdict(list)
    previous_time = -1.0
    for index, event in enumerate(events, start=1):
        error = _record_error(event)
        if error is not None:
            errors.append(f"event {index}: {error}")
            continue
        if event.time_minutes < previous_time:
            errors.append(f"event {index}: timestamps must be nondecreasing")
        previous_time = event.time_minutes
        if event.station is None and event.event_type not in _RUN_EVENTS:
            warnings.append(f"event {index}, vehicle {event.vehicle_id}: station not recorded")
        histories[event.vehicle_id].append((index, event))

    if not errors:
        for vehicle_id, history in histories.items():
            error = _validate_vehicle(history)
            if error is not None:
                errors.append(error)
            elif history[-1][1].event_type not in {"departure", "rejected"}:
                diagnostics = errors if complete else warnings
                diagnostics.append(f"vehicle {vehicle_id}: no recorded exit")
    return EventValidation(tuple(errors), tuple(warnings))


def chronological_events(events: Iterable[SimulationEvent]) -> tuple[SimulationEvent, ...]:
    """Return original records in time order, keeping input order on ties.

    Reject invalid records. Use validate_events for chronology and lifecycle
    diagnostics on the original stream or full validation of the sorted stream.
    """
    records = tuple(events)
    for index, event in enumerate(records, start=1):
        error = _record_error(event)
        if error is not None:
            raise ValueError(f"event {index}: {error}")
    return tuple(sorted(records, key=lambda event: event.time_minutes))


def group_events_by_vehicle(
    events: Iterable[SimulationEvent],
) -> dict[int, tuple[SimulationEvent, ...]]:
    """Group one run by vehicle ID, preserving each vehicle's chronological order."""
    groups = defaultdict(list)
    for event in chronological_events(events):
        groups[event.vehicle_id].append(event)
    return {vehicle_id: tuple(history) for vehicle_id, history in groups.items()}


def vehicle_timeline(events: Iterable[SimulationEvent], vehicle_id: int) -> tuple[SimulationEvent, ...]:
    """Return one vehicle's ordered events from a single run, or an empty tuple."""
    return group_events_by_vehicle(events).get(vehicle_id, ())


def events_to_frame(events: Iterable[SimulationEvent], *, run_id: str | None = None) -> pd.DataFrame:
    """Build one run's event table with a one-based chronological event_order."""
    if run_id is not None and (not isinstance(run_id, str) or not run_id.strip()):
        raise ValueError("run_id must be a nonempty string when supplied")
    frame = pd.DataFrame.from_records(
        (
            (run_id, order, event.time_minutes, event.vehicle_id, event.event_type, event.station)
            for order, event in enumerate(chronological_events(events), start=1)
        ),
        columns=_COLUMNS,
    )
    return frame.astype({
        "run_id": "string", "event_order": "int64", "time_minutes": "float64",
        "vehicle_id": "int64", "event_type": "string", "station": "string",
    })


def combine_event_runs(runs: Mapping[str, Iterable[SimulationEvent]]) -> pd.DataFrame:
    """Stack run tables in mapping order. Event order and vehicle IDs are run-local."""
    frames = []
    for run_id, events in runs.items():
        if not isinstance(run_id, str) or not run_id.strip():
            raise ValueError("combined runs require nonempty string run IDs")
        frames.append(events_to_frame(events, run_id=run_id))
    return pd.concat(frames, ignore_index=True) if frames else events_to_frame(())


def filter_vehicle_events(
    frame: pd.DataFrame, vehicle_id: int, *, run_id: str | None = None
) -> pd.DataFrame:
    """Select vehicle rows. Multi-run tables require an explicit run_id."""
    if run_id is None and frame["run_id"].nunique(dropna=False) > 1:
        raise ValueError("run_id is required when filtering a multi-run table")
    selected = frame["vehicle_id"].eq(vehicle_id)
    if run_id is not None:
        selected &= frame["run_id"].eq(run_id).fillna(False)
    return frame.loc[selected].reset_index(drop=True)


def export_events_csv(frame: pd.DataFrame, path: str | Path) -> Path:
    """Write a C6 event table as UTF-8 CSV. Raise if the destination exists."""
    destination = Path(path)
    records = frame.loc[:, _COLUMNS]
    with destination.open("x", encoding="utf-8", newline="") as file:
        records.to_csv(file, index=False)
    return destination
