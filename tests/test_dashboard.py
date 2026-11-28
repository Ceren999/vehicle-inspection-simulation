"""Content checks for the I8 dashboard panel."""

import matplotlib.pyplot as plt

from simulation import SimulationConfig, SimulationEvent
from simulation.animation_controller import AnimationController
from simulation.animation_renderer import build_layout
from simulation.dashboard import render_dashboard

CONFIG = SimulationConfig(emissions_lanes=2, registration_clerks=2, brake_suspension_lanes=2, mechanics=1)


def _events():
    # Vehicle 1: passes both tests directly and departs at t=6.
    # Vehicle 2: fails emissions on both attempts (first try + re-test, with
    # the required adjustment visit in between) and is rejected at t=12.
    records = [
        (1, 1, "arrival", None),
        (1, 1, "queue_enter", "registration"),
        (2, 1, "service_start", "registration"),
        (3, 1, "service_end", "registration"),
        (3, 1, "queue_enter", "emissions"),
        (3, 1, "service_start", "emissions"),
        (5, 1, "service_end", "emissions"),
        (5, 1, "test_pass", "emissions"),
        (5, 1, "queue_enter", "brake_suspension"),
        (5, 1, "service_start", "brake_suspension"),
        (6, 1, "service_end", "brake_suspension"),
        (6, 1, "test_pass", "brake_suspension"),
        (6, 1, "departure", None),
        (2, 2, "arrival", None),
        (2, 2, "queue_enter", "registration"),
        (2, 2, "service_start", "registration"),
        (4, 2, "service_end", "registration"),
        (4, 2, "queue_enter", "emissions"),
        (4, 2, "service_start", "emissions"),
        (6, 2, "service_end", "emissions"),
        (6, 2, "test_fail_first", "emissions"),
        (6, 2, "queue_enter", "adjustment"),
        (7, 2, "service_start", "adjustment"),
        (9, 2, "service_end", "adjustment"),
        (9, 2, "queue_enter", "emissions"),
        (10, 2, "service_start", "emissions"),
        (12, 2, "service_end", "emissions"),
        (12, 2, "test_fail_retest", "emissions"),
        (12, 2, "rejected", None),
    ]
    return tuple(SimulationEvent(time, vehicle_id, kind, station) for time, vehicle_id, kind, station in records)


def _texts(ax):
    return " | ".join(text.get_text() for text in ax.texts)


def test_dashboard_reports_clock_and_outcome_counts():
    controller = AnimationController(_events(), end_time=12.0)
    layout = build_layout(CONFIG)
    fig, ax = plt.subplots()
    try:
        render_dashboard(ax, controller.seek(12.0), layout)
        text = _texts(ax)
        assert "t = 12.0 min" in text
        assert "On site: 0" in text
        assert "Passed: 1" in text
        assert "Rejected: 1" in text
    finally:
        plt.close(fig)


def test_dashboard_reports_per_station_queue_and_busy_counts():
    controller = AnimationController(_events(), end_time=12.0)
    layout = build_layout(CONFIG)
    fig, ax = plt.subplots()
    try:
        # At t=4, vehicle 1 is in service at emissions and vehicle 2 just
        # started service at emissions too (both lanes busy, no queue).
        render_dashboard(ax, controller.seek(4.0), layout)
        text = _texts(ax)
        assert "Emissions — queue 0, busy 2/2" in text
        assert "100% busy" in text
    finally:
        plt.close(fig)


def test_dashboard_clears_the_previous_frame():
    controller = AnimationController(_events(), end_time=12.0)
    layout = build_layout(CONFIG)
    fig, ax = plt.subplots()
    try:
        render_dashboard(ax, controller.seek(1.0), layout)
        render_dashboard(ax, controller.seek(7.0), layout)
        text = _texts(ax)
        assert text.count("t = ") == 1
    finally:
        plt.close(fig)


def test_dashboard_draws_control_buttons_with_plain_ascii_labels():
    # Every button label must render with matplotlib's default font (no
    # glyph-fallback warnings), so the buttons never show up as
    # missing-glyph boxes in any environment, including a fresh Colab
    # runtime. Plain ASCII sidesteps font support entirely.
    from simulation.dashboard import _BUTTONS

    controller = AnimationController(_events(), end_time=12.0)
    layout = build_layout(CONFIG)
    fig, ax = plt.subplots()
    try:
        render_dashboard(ax, controller.seek(1.0), layout)
        text = _texts(ax)
        for label in _BUTTONS:
            assert label in text
            assert label.isascii()
    finally:
        plt.close(fig)
