"""Combined 2D station view + dashboard animation (I7 + I8).

İkisini tek figürde birleştirip FuncAnimation ile animasyon yapıyor. 
to_jshtml() ile Colab'da oynat, durdur ve ileri sar kontrolleri olan HTML oynatıcı olarak gösteriliyor.
"""

from __future__ import annotations

import re

from matplotlib import pyplot as plt
from matplotlib.animation import FuncAnimation

from .animation_controller import AnimationController
from .animation_renderer import build_layout, render_snapshot
from .config import SimulationConfig
from .dashboard import render_dashboard


def _enable_pause_resume(html: str) -> str:
    def toggle_button(match: re.Match[str]) -> str:
        player = match[1]
        return (
            '<button title="Pause / Resume" aria-label="Pause / Resume" onclick="'
            f'const player = {player}; '
            'if (player.direction) { '
            'player.pausedDirection = player.direction; player.pause_animation(); '
            '} else { '
            'const direction = player.pausedDirection; player.pausedDirection = 0; '
            'if (direction < 0) { player.reverse_animation(); } else { player.play_animation(); } '
            '}">'
        )

    # Keep Matplotlib's player and controls, replacing only the pause action.
    return re.sub(
        r'<button title="Pause" aria-label="Pause" onclick="(anim\w+)\.pause_animation\(\)">',
        toggle_button,
        html,
        count=1,
    )


class _VehicleAnimation(FuncAnimation):
    def to_jshtml(self, fps=None, embed_frames=True, default_mode=None):
        html = super().to_jshtml(fps=fps, embed_frames=embed_frames, default_mode=default_mode)
        return _enable_pause_resume(html)


def vehicle_animation(
    controller: AnimationController,
    config: SimulationConfig,
    *,
    interval_ms: int = 200,
) -> FuncAnimation:
    """Build the full visual frontend animation without showing or saving it.

    Frames cover time zero, every distinct event timestamp, and end_time —
    the same frame policy as Ceren's diagnostic preview, so every logged
    transition gets its own frame regardless of the gap to the next one.
    """
    if isinstance(interval_ms, bool) or not isinstance(interval_ms, int) or interval_ms <= 0:
        raise ValueError("interval_ms must be a positive integer")

    layout = build_layout(config)
    times = tuple(dict.fromkeys((0.0, *(event.time_minutes for event in controller.events), controller.end_time)))

    figure, (station_ax, dashboard_ax) = plt.subplots(
        1, 2, figsize=(11, 5.5), gridspec_kw={"width_ratios": [1.6, 1]}
    )

    def update(simulation_time):
        snapshot = controller.seek(simulation_time)
        render_snapshot(station_ax, snapshot, layout)
        render_dashboard(dashboard_ax, snapshot, layout)
        return (station_ax, dashboard_ax)

    return _VehicleAnimation(
        figure, update, frames=times, interval=interval_ms, repeat=False, cache_frame_data=False
    )
