"""Event contract and lifecycle checks against synthetic and real model streams."""

from dataclasses import replace

import pandas as pd
import pytest

from simulation import SimulationConfig, SimulationEvent, run_simulation
from simulation.event_logging import (
    chronological_events,
    combine_event_runs,
    events_to_frame,
    export_events_csv,
    filter_vehicle_events,
    group_events_by_vehicle,
    validate_events,
    vehicle_timeline,
)


def _history(*, vehicle_id=1, failed_station=None, rejected=False):
    events = [SimulationEvent(0, vehicle_id, "arrival")]
    time = 0

    def visit(station):
        nonlocal time
        events.extend((
            SimulationEvent(time, vehicle_id, "queue_enter", station),
            SimulationEvent(time, vehicle_id, "service_start", station),
        ))
        time += 1
        events.append(SimulationEvent(time, vehicle_id, "service_end", station))

    visit("registration")
    for station in ("emissions", "brake_suspension"):
        visit(station)
        if station == failed_station:
            events.append(SimulationEvent(time, vehicle_id, "test_fail_first", station))
            visit("adjustment")
            visit(station)
            if rejected:
                events.extend((
                    SimulationEvent(time, vehicle_id, "test_fail_retest", station),
                    SimulationEvent(time, vehicle_id, "rejected"),
                ))
                return tuple(events)
        events.append(SimulationEvent(time, vehicle_id, "test_pass", station))
    events.append(SimulationEvent(time, vehicle_id, "departure"))
    return tuple(events)


@pytest.mark.parametrize("failed_station", ["emissions", "brake_suspension"])
@pytest.mark.parametrize("rejected", [False, True])
def test_valid_retest_and_rejection_routes(failed_station, rejected):
    records = _history(failed_station=failed_station, rejected=rejected)
    assert validate_events(records).valid
    assert chronological_events(records) == records


def test_stable_chronological_order_and_vehicle_timelines():
    first, second = _history(vehicle_id=1), _history(vehicle_id=2)
    stream = tuple(event for pair in zip(first, second) for event in pair)
    assert validate_events(stream).valid
    assert chronological_events(iter(stream)) == stream
    assert group_events_by_vehicle(stream) == {1: first, 2: second}
    assert vehicle_timeline(stream, 2) == second
    assert vehicle_timeline(stream, 3) == ()

    unsorted = (stream[-1], *stream[:-1])
    assert any("nondecreasing" in message for message in validate_events(unsorted).errors)
    ordered = chronological_events(unsorted)
    assert [event.time_minutes for event in ordered] == sorted(event.time_minutes for event in stream)
    final_time = stream[-1].time_minutes
    assert next(event for event in ordered if event.time_minutes == final_time) is stream[-1]
    assert ordered == chronological_events(unsorted)


@pytest.mark.parametrize(
    "event",
    [
        {},
        SimulationEvent(-1, 1, "arrival"),
        SimulationEvent(float("inf"), 1, "arrival"),
        SimulationEvent(float("nan"), 1, "arrival"),
        SimulationEvent("0", 1, "arrival"),
        SimulationEvent(True, 1, "arrival"),
        SimulationEvent(0, True, "arrival"),
        SimulationEvent(0, 0, "arrival"),
        SimulationEvent(0, "1", "arrival"),
        SimulationEvent(0, 1, "unknown"),
        SimulationEvent(0, 1, "queue_enter", 1),
        SimulationEvent(0, 1, "queue_enter", "lane_5"),
        SimulationEvent(0, 1, "arrival", "registration"),
        SimulationEvent(0, 1, "test_pass", "adjustment"),
    ],
)
def test_invalid_records_are_reported_and_not_normalized(event):
    assert not validate_events([event]).valid
    with pytest.raises(ValueError, match="event 1"):
        chronological_events([event])


def test_missing_station_warns_without_fabricating_a_value():
    original = _history(failed_station="emissions")
    stream = (*original[:2], replace(original[2], station=None), *original[3:])
    report = validate_events(stream)
    assert report.valid
    assert len(report.warnings) == 1
    assert "station not recorded" in report.warnings[0]
    assert chronological_events(stream)[2].station is None
    assert pd.isna(events_to_frame(stream).loc[2, "station"])


def test_missing_exit_is_error_for_complete_run_and_warning_for_prefix():
    stream = _history()[:-1]
    assert not validate_events(stream).valid
    report = validate_events(stream, complete=False)
    assert report.valid
    assert report.warnings == ("vehicle 1: no recorded exit",)


def test_entry_exit_and_service_sequence_contradictions():
    stream = _history()
    cases = [
        (stream[1:], "expected arrival"),
        ((stream[0], *stream), "expected queue_enter"),
        ((*stream, stream[-1]), "no further events after exit"),
        ((stream[0], *stream[2:]), "expected queue_enter"),
        ((*stream[:2], replace(stream[2], station="emissions"), *stream[3:]), "registration"),
        ((*stream[:-1], replace(stream[-1], event_type="rejected")), "expected departure"),
    ]
    for events, reason in cases:
        assert any(reason in error for error in validate_events(events).errors)


def test_retest_must_return_to_same_station_and_second_failure_forces_rejection():
    stream = _history(failed_station="emissions", rejected=True)
    retry_queue = next(
        i + 1 for i, event in enumerate(stream) if event.station == "adjustment" and event.event_type == "service_end"
    )
    wrong_station = replace(stream[retry_queue], station="brake_suspension")
    report = validate_events((*stream[:retry_queue], wrong_station, *stream[retry_queue + 1:]))
    assert any("expected queue_enter at emissions" in error for error in report.errors)
    repeat_failure = replace(stream[-2], event_type="test_fail_first")
    report = validate_events((*stream[:-2], repeat_failure, stream[-1]))
    assert any("test_fail_retest" in error for error in report.errors)
    report = validate_events((*stream[:-1], replace(stream[-1], event_type="departure")))
    assert any("expected rejected" in error for error in report.errors)


def test_frame_schema_and_run_local_collisions():
    first, second = _history(), _history(failed_station="emissions")
    frame = combine_event_runs({"run-1": first, "run-2": second})
    assert list(frame) == ["run_id", "event_order", "time_minutes", "vehicle_id", "event_type", "station"]
    assert frame["vehicle_id"].unique().tolist() == [1]
    assert frame.loc[frame["run_id"].eq("run-2"), "event_order"].tolist() == list(range(1, len(second) + 1))
    assert str(frame["vehicle_id"].dtype) == "int64"
    assert str(frame["time_minutes"].dtype) == "float64"
    with pytest.raises(ValueError, match="run_id is required"):
        filter_vehicle_events(frame, 1)
    pd.testing.assert_frame_equal(filter_vehicle_events(frame, 1, run_id="run-2"), events_to_frame(second, run_id="run-2"))
    assert filter_vehicle_events(frame, 2, run_id="run-2").empty
    assert events_to_frame(()).dtypes.equals(frame.dtypes)
    assert validate_events(()).valid


def test_csv_preserves_utf8_timestamps_missing_fields_and_integer_ids(tmp_path):
    event = SimulationEvent(0.12345678901234566, 2**53 + 1, "arrival")
    frame = events_to_frame([event], run_id="001–İrem")
    destination = export_events_csv(frame, tmp_path / "events.csv")
    loaded = pd.read_csv(
        destination,
        encoding="utf-8",
        dtype={"run_id": "string", "event_type": "string", "station": "string"},
        keep_default_na=False,
        na_values={"run_id": [""], "station": [""]},
        float_precision="round_trip",
    )
    pd.testing.assert_frame_equal(frame, loaded, check_exact=True)
    with pytest.raises(FileExistsError):
        export_events_csv(events_to_frame(()), destination)
    assert "001–İrem" in destination.read_text(encoding="utf-8")


@pytest.mark.parametrize("run_id", ["", " ", 1])
def test_invalid_run_id(run_id):
    with pytest.raises(ValueError, match="run_id"):
        events_to_frame((), run_id=run_id)


@pytest.mark.parametrize(
    "probabilities",
    [
        {},
        {"first_emissions_failure_probability": 1, "retest_failure_probability": 1},
        {"first_brake_suspension_failure_probability": 1, "retest_failure_probability": 0},
    ],
)
def test_real_model_is_valid_and_deterministic(probabilities):
    config = SimulationConfig(arrival_window_minutes=60, **probabilities)
    first = run_simulation(config, seed=42)
    second = run_simulation(config, seed=42)
    report = validate_events(first.events)
    assert report.valid and not report.warnings
    assert chronological_events(first.events) == first.events == second.events
    assert len(group_events_by_vehicle(first.events)) == first.metrics["vehicles_arrived"] > 0
    pd.testing.assert_frame_equal(events_to_frame(first.events), events_to_frame(second.events))
