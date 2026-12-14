"""Frame policy and real-model integration for the combined I7+I8 preview."""

import matplotlib.pyplot as plt
import pytest

from simulation import SimulationConfig, run_simulation
from simulation.animation_controller import AnimationController
from simulation.event_logging import chronological_events, validate_events
from simulation.visual_preview import vehicle_animation


def test_frames_cover_zero_every_event_time_and_end_time():
    config = SimulationConfig(arrival_window_minutes=20)
    result = run_simulation(config, seed=3)
    report = validate_events(result.events)
    assert not report.errors and not report.warnings

    controller = AnimationController(result)
    animation = vehicle_animation(controller, config)
    try:
        expected = dict.fromkeys(
            (0.0, *(e.time_minutes for e in chronological_events(result.events)), controller.end_time)
        )
        assert tuple(animation.new_frame_seq()) == tuple(expected)
    finally:
        plt.close(animation._fig)


def test_renders_to_html_without_raising():
    config = SimulationConfig(arrival_window_minutes=15)
    result = run_simulation(config, seed=5)
    controller = AnimationController(result)
    animation = vehicle_animation(controller, config, interval_ms=150)
    try:
        html = animation.to_jshtml()
        assert "<script" in html
        assert 'aria-label="Pause / Resume"' in html
        assert "player.pausedDirection = player.direction" in html
        assert 'aria-label="Play"' in html
    finally:
        plt.close(animation._fig)


@pytest.mark.parametrize("interval_ms", [0, -1, 1.5, True])
def test_invalid_interval_ms(interval_ms):
    config = SimulationConfig(arrival_window_minutes=10)
    result = run_simulation(config, seed=1)
    controller = AnimationController(result)
    with pytest.raises(ValueError, match="interval_ms"):
        vehicle_animation(controller, config, interval_ms=interval_ms)
