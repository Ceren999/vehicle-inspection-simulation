"""Minimal Matplotlib diagnostic for the animation controller's public contract."""

from matplotlib import pyplot as plt
from matplotlib.animation import FuncAnimation

from .animation_controller import AnimationController


def diagnostic_animation(controller: AnimationController, *, interval_ms: int = 200) -> FuncAnimation:
    """Build an event-stepped count preview without showing or saving it.

    Frames cover time zero, every distinct event timestamp, and end_time.
    The display interval is constant regardless of the simulated gap.
    The callback seeks the supplied controller and shows its snapshot.
    """
    if isinstance(interval_ms, bool) or not isinstance(interval_ms, int) or interval_ms <= 0:
        raise ValueError("interval_ms must be a positive integer")
    times = tuple(dict.fromkeys(
        (0.0, *(event.time_minutes for event in controller.events), controller.end_time)
    ))
    figure, ax = plt.subplots(figsize=(5, 2.4))
    ax.set_axis_off()
    ax.set_title("Inspection station counts")
    text = ax.text(0.05, 0.90, "", va="top", family="monospace", transform=ax.transAxes)

    def update(simulation_time):
        snapshot = controller.seek(simulation_time)
        lines = [
            f"{snapshot.simulation_time:.2f} min | In system {snapshot.vehicles_in_system}",
            f"Exited {snapshot.completed_count} | Rejected {snapshot.rejected_count}",
            "",
            "Station                Queue   Busy",
        ]
        lines.extend(
            f"{station:<21} {counts.queued:>5} {counts.busy:>6}"
            for station, counts in snapshot.stations.items()
        )
        text.set_text("\n".join(lines))
        return (text,)

    return FuncAnimation(
        figure, update, frames=times, interval=interval_ms, repeat=False, cache_frame_data=False
    )
