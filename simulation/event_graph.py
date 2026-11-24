"""Event graph (Schruben notation) for the vehicle inspection station model.

Draws two panels that mirror ``simulation.model.run_simulation`` exactly:

- a generic per-station template (ARRIVE -> START -> END), since every
  station (registration, emissions, brake_suspension, adjustment) is served
  by the same ``_visit_station`` logic in the code;
- the network-level routing graph showing how vehicles move between
  stations, including the re-test loop through the adjustment bay and the
  pass/first-failure/second-failure branches.

Solid edges are unconditional scheduling edges labeled with their time
delay. Dashed edges are conditional scheduling edges labeled with the
triggering condition (and delay, when not 0).
"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch, FancyBboxPatch

_SOLID = {"arrowstyle": "-|>", "linestyle": "-", "color": "black", "linewidth": 1.3, "mutation_scale": 14}
_DASHED = {"arrowstyle": "-|>", "linestyle": "--", "color": "#444444", "linewidth": 1.2, "mutation_scale": 14}


def _edge(ax, start, end, *, conditional: bool, label: str = "", rad: float = 0.0, shrink: float = 16):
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
        mx, my = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
        offset = 0.22 if rad == 0 else rad * 1.1
        ax.annotate(
            label,
            (mx, my + offset),
            ha="center",
            va="center",
            fontsize=7.3,
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85),
            zorder=5,
        )


def _self_loop(ax, xy, label, dx=0.4, rad=1.3, voffset=0.35):
    left = (xy[0] - dx, xy[1] + voffset)
    right = (xy[0] + dx, xy[1] + voffset)
    arrow = FancyArrowPatch(right, left, connectionstyle=f"arc3,rad={rad}", shrinkA=2, shrinkB=2, **_DASHED)
    ax.add_patch(arrow)
    ax.annotate(
        label,
        (xy[0], xy[1] + voffset + rad * 0.85),
        ha="center",
        va="bottom",
        fontsize=7.3,
        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.85),
        zorder=5,
    )


def _event_node(ax, xy, name, state_change: str = "", radius: float = 0.4):
    circle = Circle(xy, radius, facecolor="#e8eefc", edgecolor="#2448a8", linewidth=1.4, zorder=3)
    ax.add_patch(circle)
    ax.annotate(name, xy, ha="center", va="center", fontsize=8.2, fontweight="bold", zorder=4)
    if state_change:
        ax.annotate(
            state_change,
            (xy[0], xy[1] - radius - 0.14),
            ha="center",
            va="top",
            fontsize=7,
            color="#333333",
            zorder=4,
        )


def _station_box(ax, xy, name, width=2.1, height=0.8):
    box = FancyBboxPatch(
        (xy[0] - width / 2, xy[1] - height / 2),
        width,
        height,
        boxstyle="round,pad=0.05,rounding_size=0.08",
        facecolor="#fff3d6",
        edgecolor="#9a6b00",
        linewidth=1.4,
        zorder=3,
    )
    ax.add_patch(box)
    ax.annotate(name, xy, ha="center", va="center", fontsize=8.2, fontweight="bold", zorder=4)


def _draw_station_template(ax):
    ax.set_title("Generic station template\n(applies to every station s)", fontsize=10)

    arrive = (0.0, 0.0)
    start = (2.4, 0.0)
    end = (4.8, 0.0)

    _event_node(ax, arrive, "ARRIVE(v, s)", "Q_s += 1")
    _event_node(ax, start, "START(v, s)", "Q_s -= 1\nB_s += 1")
    _event_node(ax, end, "END(v, s)", "B_s -= 1")

    _edge(ax, arrive, start, conditional=True, label="0\n[B_s < c_s]")
    _edge(ax, start, end, conditional=False, label="Service(s)")
    _edge(ax, end, start, conditional=True, label="0  [Q_s > 0]\n(next vehicle v')", rad=-0.55)

    ax.annotate(
        "END(v, s) also fires the routing edges\nshown in the network panel ->",
        (2.4, -1.75),
        ha="center",
        va="top",
        fontsize=7.5,
        style="italic",
        color="#555555",
    )

    ax.set_xlim(-1.3, 6.1)
    ax.set_ylim(-2.3, 1.7)
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")


def _draw_network_panel(ax):
    ax.set_title("Network-level routing (macro view)", fontsize=10)

    run = (0.0, 4.4)
    stop = (0.0, 0.6)
    reg = (3.6, 4.4)
    emi = (8.0, 4.4)
    brk = (12.4, 2.6)
    adj = (9.2, -1.3)
    depart = (16.2, 2.6)
    reject = (12.4, 6.4)

    _event_node(ax, run, "RUN", "N=0, Q_*=B_*=0\narrivals_open=true", radius=0.5)
    _event_node(ax, stop, "STOP_\nARRIVALS", "arrivals_open=false", radius=0.5)
    _station_box(ax, reg, "Registration\n(c = clerks)")
    _station_box(ax, emi, "Emissions\n(c = lanes)")
    _station_box(ax, brk, "Brake &\nSuspension\n(c = lanes)")
    _station_box(ax, adj, "Adjustment\n(c = mechanics)")
    _event_node(ax, depart, "DEPART(v)", "N -= 1", radius=0.5)
    _event_node(ax, reject, "REJECT(v)", "N -= 1", radius=0.5)

    _edge(ax, run, reg, conditional=False, label="Exp(interarrival)")
    _edge(ax, run, stop, conditional=False, label="T_close")
    _self_loop(ax, reg, "Exp(interarrival)\n[arrivals_open]")

    _edge(ax, reg, emi, conditional=False, label="0")
    _edge(ax, emi, brk, conditional=True, label="[pass]", rad=0.12)
    _edge(ax, emi, adj, conditional=True, label="[1st fail], p1", rad=-0.15)
    _edge(ax, emi, reject, conditional=True, label="[retest fail], p_retest\n(from emissions)", rad=0.22)

    _edge(ax, adj, emi, conditional=True, label="[came from emissions]", rad=0.4)
    _edge(ax, adj, brk, conditional=True, label="[came from brake/suspension]", rad=-0.35)

    _edge(ax, brk, depart, conditional=True, label="[pass]", rad=0.12)
    _edge(ax, brk, adj, conditional=True, label="[1st fail], p2", rad=-0.15)
    _edge(ax, brk, reject, conditional=True, label="[retest fail], p_retest\n(from brake/suspension)", rad=-0.3)

    ax.set_xlim(-1.6, 17.6)
    ax.set_ylim(-2.6, 7.6)
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")


def build_event_graph_figure() -> plt.Figure:
    """Build the two-panel event graph figure matching ``run_simulation``."""
    fig, axes = plt.subplots(1, 2, figsize=(19, 8.5), gridspec_kw={"width_ratios": [1, 1.7]})
    _draw_station_template(axes[0])
    _draw_network_panel(axes[1])

    fig.suptitle(
        "Event Graph — Periodic Vehicle Inspection Station with Re-Test Loop",
        fontsize=13,
        fontweight="bold",
    )
    legend_text = (
        "State variables: N (vehicles in system); Q_s, B_s, c_s per station s in "
        "{registration, emissions, brake_suspension, adjustment} (queue length, busy servers, capacity); "
        "arrivals_open (bool).  Per-vehicle attributes: attempt count at each test station (1 = first try, "
        "2 = re-test), failed_station(v).\n"
        "Solid arrow = unconditional scheduling edge, labeled with its time delay. "
        "Dashed arrow = conditional scheduling edge, labeled [condition] and delay (0 unless noted). "
        "p1, p2 = first-attempt failure probabilities (emissions, brake/suspension); p_retest = re-test "
        "failure probability (same for both stations). [pass] fires with probability (1 - p1) on the first "
        "attempt or (1 - p_retest) on the re-test — same edge, attempt-dependent probability."
    )
    fig.text(0.5, 0.015, legend_text, ha="center", va="bottom", fontsize=8.2, wrap=True)
    fig.tight_layout(rect=(0, 0.1, 1, 0.93))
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
