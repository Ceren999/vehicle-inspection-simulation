"""Event graph (Schruben notation) for the vehicle inspection station model.

Every node drawn here is a genuine EVENT (a circle) — there are no station
"boxes". Each station (registration, emissions, adjustment, brake_suspension)
is served by the same three events, since ``model._visit_station`` is shared
code: ARRIVE(v, s) joins the FCFS queue, START(v, s) begins service once a
server is free, END(v, s) finishes service and fires the routing edges that
send the vehicle to its next event.

Left panel: the generic per-station template, shown once.
Right panel: the full network of concrete ARRIVE/START/END events for all
four stations, wired together exactly as ``run_simulation`` routes vehicles —
including the re-test loop through the shared adjustment bay.

Solid edges are unconditional scheduling edges labeled with their time
delay. Dashed edges are conditional scheduling edges labeled with the
triggering condition (and delay, when not 0).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch

_SOLID = {"arrowstyle": "-|>", "linestyle": "-", "color": "black", "linewidth": 1.4, "mutation_scale": 18}
_DASHED = {"arrowstyle": "-|>", "linestyle": "--", "color": "#2b2b2b", "linewidth": 1.3, "mutation_scale": 18}

# Station display order top -> bottom in the network panel. Adjustment sits
# between emissions and brake_suspension so every re-test feedback edge
# (adjustment <-> emissions, adjustment <-> brake_suspension) connects
# adjacent rows and stays short and unambiguous.
_ROW_ORDER = ("registration", "emissions", "adjustment", "brake_suspension")
_SHORT = {"registration": "REG", "emissions": "EMI", "adjustment": "ADJ", "brake_suspension": "BRK"}


def _edge(ax, start, end, *, conditional: bool, label: str = "", rad: float = 0.0, shrink: float = 19, label_pos: float = 0.5):
    style = _DASHED if conditional else _SOLID
    arrow = FancyArrowPatch(
        start,
        end,
        connectionstyle=f"arc3,rad={rad}",
        shrinkA=shrink,
        shrinkB=shrink,
        **style,
    )
    ax.add_patch(arrow)
    if label:
        # Point on the same quadratic Bezier arc matplotlib uses for arc3,
        # so the label sits ON the curve instead of across the chord.
        mx, my = (1 - label_pos) ** 2 * start[0] + 2 * (1 - label_pos) * label_pos * _control(start, end, rad)[0] + label_pos**2 * end[0], (
            1 - label_pos
        ) ** 2 * start[1] + 2 * (1 - label_pos) * label_pos * _control(start, end, rad)[1] + label_pos**2 * end[1]
        ax.annotate(
            label,
            (mx, my),
            ha="center",
            va="center",
            fontsize=7.2,
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9),
            zorder=5,
        )


def _control(start, end, rad):
    mx, my = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
    dx, dy = end[0] - start[0], end[1] - start[1]
    # Perpendicular offset matching matplotlib's arc3 connection style.
    return mx - rad * dy / 2, my + rad * dx / 2


def _self_loop(ax, xy, label, dx=0.45, rad=1.4, voffset=0.0, side="above"):
    sign = 1 if side == "above" else -1
    left = (xy[0] - dx, xy[1] + sign * voffset)
    right = (xy[0] + dx, xy[1] + sign * voffset)
    start, end = (right, left) if side == "above" else (left, right)
    arrow = FancyArrowPatch(start, end, connectionstyle=f"arc3,rad={sign * rad}", shrinkA=2, shrinkB=2, **_DASHED)
    ax.add_patch(arrow)
    label_y = xy[1] + sign * (voffset + rad * 0.95)
    ax.annotate(
        label,
        (xy[0], label_y),
        ha="center",
        va="bottom" if side == "above" else "top",
        fontsize=7.2,
        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.9),
        zorder=5,
    )


def _event_node(ax, xy, name, state_change: str = "", radius: float = 0.55, state_pos: str = "below", name_fontsize: float = 7.6):
    circle = Circle(xy, radius, facecolor="#e8eefc", edgecolor="#2448a8", linewidth=1.5, zorder=3)
    ax.add_patch(circle)
    ax.annotate(name, xy, ha="center", va="center", fontsize=name_fontsize, fontweight="bold", zorder=4)
    if not state_change:
        return
    offsets = {
        "below": ((0, -radius - 0.16), "top", "center"),
        "above": ((0, radius + 0.16), "bottom", "center"),
        "left": ((-radius - 0.16, 0), "center", "right"),
        "right": ((radius + 0.16, 0), "center", "left"),
    }
    (dx, dy), va, ha = offsets[state_pos]
    ax.annotate(
        state_change,
        (xy[0] + dx, xy[1] + dy),
        ha=ha,
        va=va,
        fontsize=6.6,
        color="#333333",
        zorder=4,
        bbox=dict(boxstyle="round,pad=0.08", fc="white", ec="none", alpha=0.85),
    )


def _draw_station_template(ax):
    ax.set_title("Generic station template\n(applies to every station s)", fontsize=10)

    arrive = (0.0, 0.0)
    start = (3.0, 0.0)
    end = (6.0, 0.0)

    _event_node(ax, arrive, "ARRIVE\n(v, s)", "Q_s += 1", state_pos="above")
    _event_node(ax, start, "START\n(v, s)", "Q_s -= 1\nB_s += 1", state_pos="above")
    _event_node(ax, end, "END\n(v, s)", "B_s -= 1", state_pos="above")

    _edge(ax, arrive, start, conditional=True, label="0\n[B_s < c_s]")
    _edge(ax, start, end, conditional=False, label="Service(s)")
    _edge(ax, end, start, conditional=True, label="0  [Q_s > 0]\n(next vehicle v')", rad=-0.5)

    ax.annotate(
        "END(v, s) also fires the routing edges\nshown in the network panel ->",
        (3.0, -2.0),
        ha="center",
        va="top",
        fontsize=7.6,
        style="italic",
        color="#555555",
    )

    ax.set_xlim(-1.5, 7.5)
    ax.set_ylim(-2.6, 2.2)
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")


def _draw_network_panel(ax):
    ax.set_title("Network-level routing — every node is a real event (no station boxes)", fontsize=10)

    x_arrive, x_start, x_end = 0.0, 3.2, 6.4
    row_y = {"registration": 16.0, "emissions": 10.8, "adjustment": 5.6, "brake_suspension": 0.4}

    run = (-7.0, 16.0)
    arrival = (-2.0, 16.0)
    stop = (-7.0, 13.0)
    depart = (9.4, 0.4)
    reject = (9.8, 8.2)

    nodes = {}
    for station in _ROW_ORDER:
        y = row_y[station]
        code = _SHORT[station]
        nodes[f"arrive_{station}"] = (x_arrive, y)
        nodes[f"start_{station}"] = (x_start, y)
        nodes[f"end_{station}"] = (x_end, y)
        _event_node(ax, (x_arrive, y), f"ARR\n{code}", "Q += 1", state_pos="above")
        _event_node(ax, (x_start, y), f"START\n{code}", "Q -= 1\nB += 1", state_pos="above")
        _event_node(ax, (x_end, y), f"END\n{code}", "B -= 1", state_pos="above")
        _edge(ax, (x_arrive, y), (x_start, y), conditional=True, label="0 [B<c]")
        _edge(ax, (x_start, y), (x_end, y), conditional=False, label="Service")
        _edge(ax, (x_end, y), (x_start, y), conditional=True, label="0 [Q>0]", rad=0.55)

    _event_node(ax, run, "RUN", "N=0, Q=B=0\narrivals_open=T", radius=0.68, state_pos="left", name_fontsize=8.2)
    _event_node(ax, stop, "STOP", "arrivals_open=F", radius=0.65, state_pos="left", name_fontsize=8.2)
    _event_node(ax, arrival, "ARRIVAL", "N += 1", radius=0.78, state_pos="below", name_fontsize=7.3)
    _event_node(ax, depart, "DEPART", "N -= 1", radius=0.65, state_pos="right", name_fontsize=8.0)
    _event_node(ax, reject, "REJECT", "N -= 1", radius=0.65, state_pos="right", name_fontsize=8.0)

    # External arrival generator.
    _edge(ax, run, arrival, conditional=False, label="Exp(interarrival)")
    _edge(ax, run, stop, conditional=False, label="T_close")
    _self_loop(ax, arrival, "Exp(interarrival)\n[arrivals_open]", side="above", voffset=0.55)
    _edge(ax, arrival, nodes["arrive_registration"], conditional=False, label="0")

    # Registration -> Emissions (always).
    _edge(ax, nodes["end_registration"], nodes["arrive_emissions"], conditional=False, label="0", rad=-0.08)

    # Emissions outcomes. The three edges leaving END_EMI toward the lower
    # rows run roughly parallel, so each label sits at a different point
    # along its own curve (near the END_EMI end, middle, or ARR_BRK end)
    # instead of bunching up in the same spot.
    _edge(ax, nodes["end_emissions"], nodes["arrive_adjustment"], conditional=True, label="[1st fail], p1", rad=0.0, label_pos=0.3)
    _edge(
        ax,
        nodes["end_emissions"],
        nodes["arrive_brake_suspension"],
        conditional=True,
        label="[pass]",
        rad=-0.65,
        label_pos=0.68,
    )
    _edge(ax, nodes["end_emissions"], reject, conditional=True, label="[retest fail], p_retest", rad=0.25)

    # Adjustment feedback: back to whichever station failed.
    _edge(
        ax,
        nodes["end_adjustment"],
        nodes["arrive_emissions"],
        conditional=True,
        label="[from emissions]",
        rad=0.35,
        label_pos=0.65,
    )
    _edge(
        ax,
        nodes["end_adjustment"],
        nodes["arrive_brake_suspension"],
        conditional=True,
        label="[from brake/susp.]",
        rad=-0.35,
        label_pos=0.65,
    )

    # Brake/suspension outcomes.
    _edge(ax, nodes["end_brake_suspension"], nodes["arrive_adjustment"], conditional=True, label="[1st fail], p2", rad=0.0, label_pos=0.3)
    _edge(ax, nodes["end_brake_suspension"], depart, conditional=True, label="[pass]", rad=0.1)
    _edge(ax, nodes["end_brake_suspension"], reject, conditional=True, label="[retest fail], p_retest", rad=-0.35)

    ax.set_xlim(-8.0, 12.5)
    ax.set_ylim(-2.2, 18.5)
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")


def build_event_graph_figure() -> plt.Figure:
    """Build the two-panel event graph figure matching ``run_simulation``.

    The template panel's content is much shorter (aspect-wise) than the
    network panel's, so they get their own grid row heights instead of
    sharing one equal-height subplot row — otherwise the template panel
    would float, aspect-locked, inside a box far taller than its content.
    """
    fig = plt.figure(figsize=(20, 9.5))
    gs = fig.add_gridspec(
        2, 2, width_ratios=[1, 1.9], height_ratios=[1, 2.1], hspace=0.15, left=0.02, right=0.99, top=0.91, bottom=0.11
    )
    ax_template = fig.add_subplot(gs[0, 0])
    ax_network = fig.add_subplot(gs[:, 1])
    ax_template.set_anchor("N")
    _draw_station_template(ax_template)
    _draw_network_panel(ax_network)

    fig.suptitle(
        "Event Graph — Periodic Vehicle Inspection Station with Re-Test Loop",
        fontsize=14,
        fontweight="bold",
    )
    legend_text = (
        "REG = registration, EMI = emissions, ADJ = adjustment, BRK = brake_suspension. State variables: N "
        "(vehicles in system); Q, B, c per station (queue length, busy servers, capacity); arrivals_open (bool).  "
        "Per-vehicle attributes: attempt count at each test station (1 = first try, 2 = re-test).\n"
        "Solid arrow = unconditional scheduling edge, labeled with its time delay. Dashed arrow = conditional "
        "scheduling edge, labeled [condition] and delay (0 unless noted). p1, p2 = first-attempt failure "
        "probabilities (emissions, brake/suspension); p_retest = re-test failure probability (same for both "
        "stations). [pass] fires with probability (1 - p1) on the first attempt or (1 - p_retest) on the "
        "re-test — same edge, attempt-dependent probability."
    )
    fig.text(0.5, 0.015, legend_text, ha="center", va="bottom", fontsize=8.4, wrap=True)
    return fig


def save_event_graph(path: str | Path = "event_graph.png", dpi: int = 160) -> Path:
    """Render the event graph and save it as a PNG, returning the saved path."""
    fig = build_event_graph_figure()
    out_path = Path(path)
    fig.savefig(out_path, dpi=dpi, bbox_inches="tight")
    plt.close(fig)
    return out_path


if __name__ == "__main__":
    saved = save_event_graph()
    print(f"Saved {saved.resolve()}")
