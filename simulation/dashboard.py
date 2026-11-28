"""Text/bar dashboard panel for one AnimationController snapshot (I8).

Shows the simulation clock, each station's queue and occupancy, and the
running passed/rejected/on-site counts. Pairs with
simulation.animation_renderer's 2D station view in the same figure.
"""

from __future__ import annotations

from matplotlib.patches import Rectangle

from .animation_controller import STATIONS, AnimationSnapshot
from .animation_renderer import RenderLayout

_LABELS = {
    "registration": "Registration",
    "emissions": "Emissions",
    "brake_suspension": "Brake & Suspension",
    "adjustment": "Adjustment",
}
_BAR_COLOR = "#4477AA"
_BAR_BACKGROUND = "#E8EEFC"


def render_dashboard(ax, snapshot: AnimationSnapshot, layout: RenderLayout) -> None:
    """Clear and redraw the dashboard for one frame on a dedicated Axes."""
    ax.clear()
    ax.set_xlim(0, 10)
    ax.set_ylim(0, 10)
    ax.axis("off")

    passed = snapshot.completed_count - snapshot.rejected_count
    ax.annotate(
        f"t = {snapshot.simulation_time:.1f} min",
        (0.3, 9.4), ha="left", va="top", fontsize=13, fontweight="bold",
    )
    ax.annotate(
        f"On site: {snapshot.vehicles_in_system}   "
        f"Passed: {passed}   Rejected: {snapshot.rejected_count}",
        (0.3, 8.5), ha="left", va="top", fontsize=10,
    )

    row_height = 1.55
    top = 7.3
    for index, name in enumerate(STATIONS):
        counts = snapshot.stations[name]
        capacity = layout.capacities[name]
        y = top - index * row_height
        ax.annotate(
            f"{_LABELS[name]} — queue {counts.queued}, busy {counts.busy}/{capacity}",
            (0.3, y), ha="left", va="bottom", fontsize=9,
        )
        bar_x, bar_width, bar_height = 0.3, 9.4, 0.45
        bar_y = y - 0.65
        ax.add_patch(Rectangle((bar_x, bar_y), bar_width, bar_height, facecolor=_BAR_BACKGROUND, edgecolor="#9AA5B1"))
        fraction = min(1.0, counts.busy / capacity) if capacity else 0.0
        if fraction > 0:
            ax.add_patch(Rectangle((bar_x, bar_y), bar_width * fraction, bar_height, facecolor=_BAR_COLOR))
        ax.annotate(
            f"{100 * fraction:.0f}% busy", (bar_x + bar_width + 0.1, bar_y + bar_height / 2),
            ha="left", va="center", fontsize=7, color="#333333",
        )
