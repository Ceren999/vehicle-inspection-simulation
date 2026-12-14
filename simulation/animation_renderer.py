"""2D station-layout renderer for one AnimationController snapshot (I7).

Draws the four stations as zones (queue strip + numbered service slots),
with one marker per vehicle placed by its actual logged state — not just
aggregate counts — so queueing, service, and the re-test loop back through
adjustment are all visible as vehicle movement between zones across frames.

Layout mirrors simulation/event_graph.py's station positions (registration
top, emissions upper-middle, brake_suspension lower-middle, adjustment off
to the side) so the static event graph and this animation read as the same
mental model of the facility.
"""

from __future__ import annotations

from dataclasses import dataclass

from matplotlib.patches import Circle, Rectangle

from .animation_controller import STATIONS, AnimationSnapshot
from .config import SimulationConfig

#: Dört istasyonun ekrandaki dikdörtgen alanları. Yerleşim event graph ile aynı mantıkta: kayıt üstte, testler ortada, atölye yanda.
_ZONES: dict[str, tuple[float, float, float, float]] = {
    "registration": (-1.0, 14.6, 8.0, 3.0), 
    "emissions": (-1.0, 8.6, 8.0, 3.0),
    "brake_suspension": (-1.0, 2.6, 8.0, 3.0),
    "adjustment": (10.5, 5.6, 8.0, 3.0),
}
_CAPACITY_FIELD = {
    "registration": "registration_clerks",
    "emissions": "emissions_lanes",
    "brake_suspension": "brake_suspension_lanes",
    "adjustment": "mechanics",
}
_LABELS = {
    "registration": "Registration",
    "emissions": "Emissions",
    "brake_suspension": "Brake & Suspension",
    "adjustment": "Adjustment",
}
_MAX_QUEUE_SHOWN = 10
_VEHICLE_RADIUS = 0.28
_NORMAL_COLOR = "#4477AA"
_RETEST_COLOR = "#EE7733"
_SLOT_EMPTY_COLOR = "#E8EEFC"
_SLOT_EDGE_COLOR = "#2448A8"

ENTRY_POINT = (-4.5, 16.1)
DEPART_POINT = (8.5, 3.0)
REJECT_POINT = (10.5, 11.0)


@dataclass(frozen=True)
class RenderLayout:
    """Precomputed, config-dependent positions reused across frames."""

    zones: dict[str, tuple[float, float, float, float]]
    capacities: dict[str, int]

    @property
    def xlim(self) -> tuple[float, float]:
        return (-6.0, 20.0)

    @property
    def ylim(self) -> tuple[float, float]:
        return (0.5, 18.5)

#Servis slotlarını config'teki kapasiteye göre oluşturuyor.
def build_layout(config: SimulationConfig) -> RenderLayout:
    """Capture each station's capacity once so per-frame draws stay cheap."""
    return RenderLayout(
        zones=dict(_ZONES),
        capacities={name: getattr(config, field) for name, field in _CAPACITY_FIELD.items()},
    )


def _queue_slot_positions(zone: tuple[float, float, float, float], count: int) -> list[tuple[float, float]]:
    x0, y0, width, height = zone
    queue_width = width * 0.5
    if count <= 0:
        return []
    per_row = max(1, int(queue_width // (2 * _VEHICLE_RADIUS + 0.12)))
    positions = []
    for i in range(count):
        row, col = divmod(i, per_row)
        x = x0 + 0.4 + col * (2 * _VEHICLE_RADIUS + 0.12)
        y = y0 + height - 0.6 - row * (2 * _VEHICLE_RADIUS + 0.12)
        positions.append((x, y))
    return positions


def _service_slot_positions(zone: tuple[float, float, float, float], capacity: int) -> list[tuple[float, float]]:
    x0, y0, width, height = zone
    service_x = x0 + width * 0.68
    if capacity <= 1:
        return [(service_x, y0 + height / 2)]
    spacing = (height - 0.8) / (capacity - 1) if capacity > 1 else 0.0
    return [(service_x, y0 + 0.4 + i * spacing) for i in range(capacity)]


def _draw_zone(ax, name: str, zone: tuple[float, float, float, float], capacity: int) -> None:
    x0, y0, width, height = zone
    ax.add_patch(
        Rectangle(
            (x0, y0), width, height, facecolor="#FAFBFF", edgecolor="#9AA5B1",
            linewidth=1.2, linestyle="--", zorder=1,
        )
    )
    ax.annotate(
        f"{_LABELS[name]} (c={capacity})", (x0 + width / 2, y0 + height + 0.18),
        ha="center", va="bottom", fontsize=9, fontweight="bold", zorder=2,
    )
    for position in _service_slot_positions(zone, capacity):
        ax.add_patch(
            Circle(position, _VEHICLE_RADIUS + 0.08, facecolor=_SLOT_EMPTY_COLOR, edgecolor=_SLOT_EDGE_COLOR,
                   linewidth=1.2, linestyle=":", zorder=2)
        )


def _vehicle_marker(ax, xy, *, retesting: bool, vehicle_id: int):
    color = _RETEST_COLOR if retesting else _NORMAL_COLOR
    ax.add_patch(Circle(xy, _VEHICLE_RADIUS, facecolor=color, edgecolor="black", linewidth=0.8, zorder=4))
    ax.annotate(
        str(vehicle_id), xy, ha="center", va="center", fontsize=6, color="white", fontweight="bold", zorder=5,
    )


def render_snapshot(ax, snapshot: AnimationSnapshot, layout: RenderLayout) -> None:
    """Clear and redraw one frame: station zones, capacity slots, and vehicles.

    Clears ``ax`` first, so it is safe to call every frame on the same
    reused Axes in a FuncAnimation callback.
    """
    ax.clear()
    ax.set_xlim(*layout.xlim)
    ax.set_ylim(*layout.ylim)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"t = {snapshot.simulation_time:.1f} min", fontsize=11, fontweight="bold")

    for name in STATIONS:
        _draw_zone(ax, name, layout.zones[name], layout.capacities[name])

    for label, point, face, edge in (
        ("Entry", ENTRY_POINT, "white", "#333333"),
        ("Depart", DEPART_POINT, "#CFE8CF", "#2E7D32"),
        ("Reject", REJECT_POINT, "#F5C6C6", "#B71C1C"),
    ):
        ax.add_patch(Circle(point, 0.35, facecolor=face, edgecolor=edge, linewidth=1.2, zorder=2))
        ax.annotate(
            label, point, xytext=(point[0] + 0.55, point[1]),
            ha="left", va="center", fontsize=7, zorder=3,
        )

    by_station: dict[str, dict[str, list[int]]] = {
        name: {"queued": [], "in_service": []} for name in STATIONS
    }
    arriving: list[int] = []
    for vehicle_id, state in snapshot.vehicles.items():
        if state.status == "arrived":
            arriving.append(vehicle_id)
        elif state.status == "queued" and state.station in by_station:
            by_station[state.station]["queued"].append(vehicle_id)
        elif state.status == "in_service" and state.station in by_station:
            by_station[state.station]["in_service"].append(vehicle_id)

    for vehicle_id in sorted(arriving):
        _vehicle_marker(ax, ENTRY_POINT, retesting=False, vehicle_id=vehicle_id)

    for name in STATIONS:
        zone = layout.zones[name]
        # Controller snapshots have a recorded order. Hand-built snapshots
        # without it retain their mapping order for those vehicles.
        queued_ids = sorted(
            by_station[name]["queued"],
            key=lambda vehicle_id: snapshot.vehicles[vehicle_id].queue_entry_order or 0,
        )
        shown, overflow = queued_ids[:_MAX_QUEUE_SHOWN], queued_ids[_MAX_QUEUE_SHOWN:]
        for vehicle_id, position in zip(shown, _queue_slot_positions(zone, len(shown))):
            retesting = snapshot.vehicles[vehicle_id].is_retesting
            _vehicle_marker(ax, position, retesting=retesting, vehicle_id=vehicle_id)
        if overflow:
            x0, y0, width, height = zone
            ax.annotate(
                f"+{len(overflow)} more", (x0 + 0.4, y0 + 0.2), ha="left", va="bottom",
                fontsize=7, style="italic", color="#555555", zorder=3,
            )

        service_ids = sorted(by_station[name]["in_service"])
        for vehicle_id, position in zip(service_ids, _service_slot_positions(zone, layout.capacities[name])):
            retesting = snapshot.vehicles[vehicle_id].is_retesting
            _vehicle_marker(ax, position, retesting=retesting, vehicle_id=vehicle_id)
