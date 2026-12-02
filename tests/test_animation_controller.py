"""Playback, state reconstruction, and renderer integration for C7."""

from bisect import bisect_right
from dataclasses import FrozenInstanceError, replace

import matplotlib.pyplot as plt
import pytest

from simulation import SimulationConfig, SimulationEvent, run_simulation
from simulation.animation_controller import AnimationController, StationState
from simulation.animation_preview import diagnostic_animation
from simulation.event_logging import chronological_events, validate_events
from simulation.single_run import STATIONS, busy_count_series, queue_length_series, system_count_series


def _retest_events(*, rejected=False):
    records = [
        (1, "arrival", None),
        (1, "queue_enter", "registration"),
        (2, "service_start", "registration"),
        (3, "service_end", "registration"),
        (3, "queue_enter", "emissions"),
        (3, "service_start", "emissions"),
        (5, "service_end", "emissions"),
        (5, "test_fail_first", "emissions"),
        (5, "queue_enter", "adjustment"),
        (6, "service_start", "adjustment"),
        (8, "service_end", "adjustment"),
        (8, "queue_enter", "emissions"),
        (9, "service_start", "emissions"),
        (11, "service_end", "emissions"),
    ]
    if rejected:
        records += [(11, "test_fail_retest", "emissions"), (11, "rejected", None)]
    else:
        records += [
            (11, "test_pass", "emissions"),
            (11, "queue_enter", "brake_suspension"),
            (11, "service_start", "brake_suspension"),
            (12, "service_end", "brake_suspension"),
            (12, "test_pass", "brake_suspension"),
            (12, "departure", None),
        ]
    return tuple(SimulationEvent(time, 1, kind, station) for time, kind, station in records)


@pytest.mark.parametrize("end_time", [None, 5.0])
def test_empty_stream_has_zero_state_and_no_events(end_time):
    controller = AnimationController([], end_time=end_time)
    assert controller.end_time == (end_time or 0)
    initial = controller.snapshot()
    assert initial.simulation_time == initial.event_index == initial.vehicles_in_system == 0
    assert initial.completed_count == initial.rejected_count == 0
    assert initial.vehicles == {}
    assert initial.stations == dict.fromkeys(STATIONS, StationState())
    assert controller.advance_to_next_event() is None
    assert controller.seek(controller.end_time).event_index == 0


def test_reset_includes_all_time_zero_events():
    events = _retest_events()
    events = tuple(replace(event, time_minutes=event.time_minutes - 1) for event in events)
    controller = AnimationController(events)
    initial = controller.snapshot()
    assert initial.simulation_time == 0
    assert initial.event_index == 2
    assert initial.vehicles_in_system == 1
    assert initial.stations["registration"] == StationState(queued=1)
    controller.seek(controller.end_time)
    assert controller.reset() == initial


def test_forward_backward_seek_ties_and_stable_event_order():
    events = _retest_events()
    unordered = (*events[2:], *events[:2])
    assert not validate_events(unordered).valid
    controller = AnimationController(unordered)
    assert controller.events == chronological_events(unordered) == events
    assert controller.snapshot().vehicles == {}
    first = controller.advance_to_next_event()
    assert first.simulation_time == 1 and first.event_index == 2
    assert first.vehicles[1].status == "queued"
    assert first.stations["registration"] == StationState(queued=1)
    second = controller.seek(2)
    assert second.stations["registration"] == StationState(busy=1)
    assert controller.seek(2.9).event_index == 3
    third = controller.advance_to_next_event()
    assert third.simulation_time == 3 and third.event_index == 6
    assert third.stations["registration"] == StationState()
    assert third.stations["emissions"] == StationState(busy=1)
    assert third.vehicles_in_system == 1
    assert controller.seek(1) == first
    assert controller.seek(3) == third
    assert controller.seek(2) == second


def test_simultaneous_queue_entries_follow_event_order_after_seek_and_reset():
    first = _retest_events()
    second = tuple(replace(event, vehicle_id=9) for event in first)
    controller = AnimationController((*second, *first))
    waiting = controller.seek(1)
    assert waiting.vehicles[9].queue_entry_order == 2
    assert waiting.vehicles[1].queue_entry_order == 4
    assert controller.seek(2).vehicles[9].queue_entry_order is None
    controller.seek(controller.end_time)
    assert controller.seek(1) == waiting
    assert not controller.reset().vehicles
    assert controller.seek(1) == waiting


@pytest.mark.parametrize("station, options, vehicle_id", [
    ("emissions", {"emissions_lanes": 1, "first_emissions_failure_probability": 1}, 1),
    ("brake_suspension", {"brake_suspension_lanes": 1, "first_brake_suspension_failure_probability": 1}, 2),
])
def test_retest_enters_behind_waiting_vehicles(station, options, vehicle_id):
    config = SimulationConfig(
        arrival_window_minutes=60, interarrival_mean=2, retest_failure_probability=0, **options
    )
    result = run_simulation(config, seed=42)
    visits = [
        (order, event.time_minutes)
        for order, event in enumerate(result.events, start=1)
        if event.vehicle_id == vehicle_id and event.station == station and event.event_type == "queue_enter"
    ]
    (first_order, _), (retest_order, retest_time) = visits
    controller = AnimationController(result)
    resumed = controller.seek(retest_time)
    returning = resumed.vehicles[vehicle_id]
    assert returning.is_retesting
    assert returning.status == "queued"
    assert returning.queue_entry_order == retest_order > first_order
    assert any(
        other_id > vehicle_id and state.queue_entry_order < retest_order
        for other_id, state in resumed.vehicles.items()
        if state.station == station and state.status == "queued"
    )
    controller.seek(controller.end_time)
    assert controller.seek(retest_time) == resumed


@pytest.mark.parametrize("rejected", [False, True])
def test_adjustment_retest_and_terminal_outcomes(rejected):
    controller = AnimationController(_retest_events(rejected=rejected))
    adjustment = controller.seek(5)
    assert adjustment.stations["emissions"] == StationState()
    assert adjustment.stations["adjustment"] == StationState(queued=1)
    assert adjustment.vehicles[1].pending_retest_station == "emissions"
    assert not adjustment.vehicles[1].is_retesting
    assert controller.seek(6).stations["adjustment"] == StationState(busy=1)
    retest = controller.seek(8)
    assert retest.stations["adjustment"] == StationState()
    assert retest.stations["emissions"] == StationState(queued=1)
    assert retest.vehicles[1].is_retesting
    assert controller.seek(9).stations["emissions"] == StationState(busy=1)
    if not rejected:
        brakes = controller.seek(11)
        assert brakes.vehicles[1].pending_retest_station is None
        assert not brakes.vehicles[1].is_retesting
        assert brakes.stations["brake_suspension"] == StationState(busy=1)
    final = controller.seek(controller.end_time)
    assert final.vehicles[1].status == ("rejected" if rejected else "departed")
    assert final.vehicles[1].failed_stations == ("emissions",)
    assert final.vehicles[1].pending_retest_station is None
    assert final.vehicles_in_system == 0
    assert final.completed_count == 1
    assert final.rejected_count == int(rejected)
    assert final.stations == dict.fromkeys(STATIONS, StationState())
    assert controller.advance_to_next_event() is None
    assert controller.seek(5) == adjustment


def test_snapshots_cannot_mutate_controller_or_change_on_later_seeks():
    controller = AnimationController(_retest_events())
    snapshot = controller.seek(1)
    with pytest.raises(TypeError):
        snapshot.vehicles[1] = None
    with pytest.raises(TypeError):
        snapshot.stations["registration"] = None
    with pytest.raises(FrozenInstanceError):
        snapshot.vehicles[1].status = "changed"
    with pytest.raises(FrozenInstanceError):
        snapshot.vehicles[1].queue_entry_order = 99
    with pytest.raises(FrozenInstanceError):
        snapshot.stations["registration"].queued = 10
    with pytest.raises(FrozenInstanceError):
        snapshot.event_index = 999
    controller.seek(controller.end_time)
    assert snapshot.vehicles[1].status == "queued"
    assert snapshot.stations["registration"].queued == 1
    assert snapshot.event_index == 2


def test_playback_speed_mapping_does_not_change_simulation_state():
    controller = AnimationController(_retest_events(), speed=2)
    assert controller.time_for_frame(15, fps=10) == 3
    assert controller.playback_seconds_for_time(3) == 1.5
    assert controller.time_for_frame(900, fps=10) == controller.end_time
    assert controller.snapshot().simulation_time == 0
    at_three = controller.seek(3)
    controller.speed = 0.5
    assert controller.time_for_frame(60, fps=10) == 3
    assert controller.playback_seconds_for_time(3) == 6
    assert controller.snapshot() == at_three


@pytest.mark.parametrize("bad", [-1, True, float("inf"), float("nan"), "1", 13])
def test_rejects_invalid_seek_times(bad):
    controller = AnimationController(_retest_events())
    with pytest.raises(ValueError, match="simulation_time"):
        controller.seek(bad)


@pytest.mark.parametrize("bad", [0, -1, True, float("inf"), float("nan")])
def test_rejects_invalid_speed_or_frame_rate(bad):
    with pytest.raises(ValueError, match="speed"):
        AnimationController([], speed=bad)
    with pytest.raises(ValueError, match="fps"):
        AnimationController([]).time_for_frame(0, fps=bad)


def test_rejects_bad_boundaries_frames_and_event_streams():
    events = _retest_events()
    with pytest.raises(ValueError, match="end_time"):
        AnimationController(events, end_time=11)
    with pytest.raises(ValueError, match="frame_index"):
        AnimationController(events).time_for_frame(0.5, fps=10)
    with pytest.raises(ValueError, match="time_minutes"):
        AnimationController([replace(events[0], time_minutes=-1)])
    with pytest.raises(ValueError, match="no recorded exit"):
        AnimationController(events[:-1])
    with pytest.raises(ValueError, match="station not recorded"):
        AnimationController([events[0], replace(events[1], station=None), *events[2:]])


def test_simulation_result_uses_closing_horizon_even_when_there_are_no_arrivals():
    config = SimulationConfig(arrival_window_minutes=0.000001)
    result = run_simulation(config, seed=42)
    assert result.events == ()
    controller = AnimationController(result)
    assert controller.end_time == config.arrival_window_minutes
    assert controller.seek(controller.end_time).vehicles_in_system == 0


def test_real_model_matches_single_run_counts_at_every_event_time():
    config = SimulationConfig(arrival_window_minutes=60, first_emissions_failure_probability=0.8)
    result = run_simulation(config, seed=42)
    assert validate_events(result.events).valid
    controller = AnimationController(result)
    reference = AnimationController(iter(result.events), end_time=controller.end_time)
    queue_series = {station: queue_length_series(result.events, station) for station in STATIONS}
    busy_series = {station: busy_count_series(result.events, station) for station in STATIONS}
    system_series = system_count_series(result.events)

    def count_at(series, time):
        timestamps, values = series
        return values[bisect_right(timestamps, time) - 1]

    orders = {station: {} for station in STATIONS}
    seen = 0
    event_times = [event.time_minutes for event in result.events]
    for time in sorted({0, controller.end_time, *event_times}):
        snapshot = controller.seek(time)
        applied = bisect_right(event_times, time)
        for order, event in enumerate(result.events[seen:applied], start=seen + 1):
            if event.event_type == "queue_enter":
                orders[event.station][event.vehicle_id] = order
            elif event.event_type == "service_start":
                del orders[event.station][event.vehicle_id]
        seen = applied
        assert snapshot.vehicles_in_system == count_at(system_series, time)
        for station in STATIONS:
            assert snapshot.stations[station] == StationState(
                count_at(queue_series[station], time), count_at(busy_series[station], time)
            )
            assert {
                vehicle_id: state.queue_entry_order
                for vehicle_id, state in snapshot.vehicles.items()
                if state.status == "queued" and state.station == station
            } == orders[station]

    final = controller.snapshot()
    assert final.completed_count == result.metrics["vehicles_arrived"]
    assert final.rejected_count == result.metrics["vehicles_rejected"]
    assert final.event_index == len(result.events)
    assert final == reference.seek(reference.end_time)
    assert controller.seek(10) == reference.seek(10)


def test_diagnostic_preview_covers_all_timestamps_and_renders_html():
    controller = AnimationController(_retest_events(rejected=True), end_time=15)
    animation = diagnostic_animation(controller, interval_ms=100)
    try:
        assert list(animation.new_frame_seq()) == [0, 1, 2, 3, 5, 6, 8, 9, 11, 15]
        assert "data:image/png;base64," in animation.to_jshtml()
        assert controller.snapshot().simulation_time == 15
        assert controller.snapshot().rejected_count == 1
    finally:
        plt.close(plt.gcf())
    with pytest.raises(ValueError, match="interval_ms"):
        diagnostic_animation(controller, interval_ms=0)
