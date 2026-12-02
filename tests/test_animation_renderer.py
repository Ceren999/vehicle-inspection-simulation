"""Layout, capacity, and vehicle-placement checks for the I7 2D renderer."""

import matplotlib.pyplot as plt
from matplotlib.colors import to_rgba

from simulation import SimulationConfig, SimulationEvent, run_simulation
from simulation.animation_controller import AnimationController
from simulation.animation_renderer import (
    DEPART_POINT,
    ENTRY_POINT,
    REJECT_POINT,
    _NORMAL_COLOR,
    _RETEST_COLOR,
    _queue_slot_positions,
    build_layout,
    render_snapshot,
)

CONFIG = SimulationConfig(emissions_lanes=2, registration_clerks=2, brake_suspension_lanes=2, mechanics=1)


def _events():
    # Vehicle 1: first-fail at emissions, adjustment, re-test pass, then
    # passes brake/suspension and departs — exercises the full re-test loop.
    # Vehicle 2: arrives while 1 is mid-registration, then passes directly.
    records = [
        (1, 1, "arrival", None),
        (1, 1, "queue_enter", "registration"),
        (2, 1, "service_start", "registration"),
        (3, 1, "service_end", "registration"),
        (3, 1, "queue_enter", "emissions"),
        (3, 1, "service_start", "emissions"),
        (5, 1, "service_end", "emissions"),
        (5, 1, "test_fail_first", "emissions"),
        (5, 1, "queue_enter", "adjustment"),
        (6, 1, "service_start", "adjustment"),
        (8, 1, "service_end", "adjustment"),
        (8, 1, "queue_enter", "emissions"),
        (9, 1, "service_start", "emissions"),
        (11, 1, "service_end", "emissions"),
        (11, 1, "test_pass", "emissions"),
        (11, 1, "queue_enter", "brake_suspension"),
        (11, 1, "service_start", "brake_suspension"),
        (12, 1, "service_end", "brake_suspension"),
        (12, 1, "test_pass", "brake_suspension"),
        (12, 1, "departure", None),
        (2, 2, "arrival", None),
        (2, 2, "queue_enter", "registration"),
        (4, 2, "service_start", "registration"),
        (5, 2, "service_end", "registration"),
        (5, 2, "queue_enter", "emissions"),
        (6, 2, "service_start", "emissions"),
        (7, 2, "service_end", "emissions"),
        (7, 2, "test_pass", "emissions"),
        (7, 2, "queue_enter", "brake_suspension"),
        (7, 2, "service_start", "brake_suspension"),
        (8, 2, "service_end", "brake_suspension"),
        (8, 2, "test_pass", "brake_suspension"),
        (8, 2, "departure", None),
    ]
    return tuple(SimulationEvent(time, vehicle_id, kind, station) for time, vehicle_id, kind, station in records)


def _vehicle_id_texts(ax):
    return {text.get_text() for text in ax.texts if text.get_text().isdigit()}


def _circle_colors(ax):
    from matplotlib.patches import Circle

    return [patch.get_facecolor() for patch in ax.patches if isinstance(patch, Circle)]


def test_build_layout_reads_capacities_from_config():
    config = SimulationConfig(emissions_lanes=3, mechanics=2)
    layout = build_layout(config)
    assert layout.capacities == {
        "registration": 2, "emissions": 3, "brake_suspension": 2, "adjustment": 2,
    }


def test_vehicle_in_service_and_queued_are_both_drawn():
    controller = AnimationController(_events(), end_time=12.0)
    layout = build_layout(CONFIG)
    fig, ax = plt.subplots()
    try:
        # At t=3.5, vehicle 1 is in service at emissions and vehicle 2 is
        # still queued at registration (its service_start is at t=4).
        render_snapshot(ax, controller.seek(3.5), layout)
        assert {"1", "2"} <= _vehicle_id_texts(ax)
    finally:
        plt.close(fig)


def test_retesting_vehicle_uses_the_retest_color():
    controller = AnimationController(_events(), end_time=12.0)
    layout = build_layout(CONFIG)
    fig, ax = plt.subplots()
    try:
        # At t=9, vehicle 1 is back in service at emissions for its re-test.
        render_snapshot(ax, controller.seek(9.0), layout)
        colors = _circle_colors(ax)
        assert to_rgba(_RETEST_COLOR) in colors
    finally:
        plt.close(fig)


def test_non_retesting_vehicle_uses_the_normal_color():
    controller = AnimationController(_events(), end_time=12.0)
    layout = build_layout(CONFIG)
    fig, ax = plt.subplots()
    try:
        # At t=2, vehicle 1 is a first-attempt registration visit.
        render_snapshot(ax, controller.seek(2.0), layout)
        colors = _circle_colors(ax)
        assert to_rgba(_NORMAL_COLOR) in colors
        assert to_rgba(_RETEST_COLOR) not in colors
    finally:
        plt.close(fig)


def test_render_clears_the_previous_frame():
    from matplotlib.patches import Circle

    def vehicle_circle_count(ax):
        return sum(
            1 for patch in ax.patches
            if isinstance(patch, Circle) and patch.get_facecolor() in (to_rgba(_NORMAL_COLOR), to_rgba(_RETEST_COLOR))
        )

    controller = AnimationController(_events(), end_time=12.0)
    layout = build_layout(CONFIG)
    fig, ax = plt.subplots()
    try:
        render_snapshot(ax, controller.seek(1.0), layout)
        first_frame_vehicles = len(_vehicle_id_texts(ax))
        assert vehicle_circle_count(ax) == first_frame_vehicles

        render_snapshot(ax, controller.seek(9.0), layout)
        second_frame_vehicles = len(_vehicle_id_texts(ax))
        # A leftover first-frame marker would inflate this beyond the
        # second snapshot's own vehicle count.
        assert vehicle_circle_count(ax) == second_frame_vehicles
    finally:
        plt.close(fig)


def test_queue_overflow_shows_a_count_instead_of_unbounded_markers():
    # Built directly as a snapshot (bypassing the C6-validated controller)
    # since this checks pure rendering logic, not a replayable event stream.
    from simulation.animation_controller import AnimationSnapshot, StationState, VehicleState

    vehicles = {vehicle_id: VehicleState("queued", "emissions") for vehicle_id in range(1, 13)}
    stations = {
        "registration": StationState(),
        "emissions": StationState(queued=12, busy=0),
        "brake_suspension": StationState(),
        "adjustment": StationState(),
    }
    snapshot = AnimationSnapshot(
        simulation_time=0.0, vehicles=vehicles, stations=stations,
        vehicles_in_system=12, completed_count=0, rejected_count=0, event_index=12,
    )
    layout = build_layout(CONFIG)
    fig, ax = plt.subplots()
    try:
        render_snapshot(ax, snapshot, layout)
        overflow_texts = [text.get_text() for text in ax.texts if "more" in text.get_text()]
        assert overflow_texts == ["+2 more"]
    finally:
        plt.close(fig)


def test_emissions_markers_follow_audited_fcfs_order():
    config = SimulationConfig(arrival_window_minutes=60, emissions_lanes=1)
    controller = AnimationController(run_simulation(config, seed=42))
    layout = build_layout(config)
    fig, ax = plt.subplots()
    try:
        for time in (15.487063, controller.end_time, 15.487063):
            render_snapshot(ax, controller.seek(time), layout)
            labels = {text.xy: text.get_text() for text in ax.texts if text.get_text().isdigit()}
            positions = _queue_slot_positions(layout.zones["emissions"], 3)
            if time == controller.end_time:
                assert not labels
            else:
                assert [labels[position] for position in positions] == ["3", "5", "4"]
    finally:
        plt.close(fig)


def test_entry_and_exit_labels_do_not_cover_original_markers():
    from matplotlib.patches import Circle

    fig, ax = plt.subplots()
    try:
        render_snapshot(ax, AnimationController(_events()).snapshot(), build_layout(CONFIG))
        fig.canvas.draw()
        renderer = fig.canvas.get_renderer()
        for name, point in (("Entry", ENTRY_POINT), ("Depart", DEPART_POINT), ("Reject", REJECT_POINT)):
            marker, = [patch for patch in ax.patches if isinstance(patch, Circle) and patch.center == point]
            label, = [text for text in ax.texts if text.get_text() == name]
            assert label.xy == point
            assert label.get_window_extent(renderer).x0 > marker.get_window_extent(renderer).x1
    finally:
        plt.close(fig)

