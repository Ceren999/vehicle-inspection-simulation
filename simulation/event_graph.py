"""Araç muayene istasyonu modeli için olay çizgesi (Schruben gösterimi).

Burada çizilen her düğüm gerçek bir OLAY'ı (bir daire) temsil eder; 
istasyonları gösteren "kutular" bulunmaz. Her istasyon (kayıt, emisyon, fren-süspansiyon, ayarlama) aynı üç olay tarafından yönetilir; 
zira ``model._visit_station`` ortak bir kod bloğudur: ARRIVE(v, s) aracı ilk gelen ilk hizmet alır (FCFS) kuyruğuna ekler, 
START(v, s) bir hizmet birimi boşaldığında işlemi başlatır, 
END(v, s) ise hizmeti sonlandırıp aracı bir sonraki olayına yönlendiren bağlantıları tetikler.

Düzen: Ana akış (kayıt -> emisyon -> fren-süspansiyon -> ayrılış) tek bir sütun üzerinde aşağıya doğru ilerler. 
Ayarlama istasyonu ise yan tarafta, diğer iki test istasyonuyla aynı sütun hizasında yer alır; 
ancak bu yalnızca mantıksal bir yerleşimdir. Ayarlama istasyonuna ait ARRIVE/START/END üçlüsü, 
emisyon ve fren-süspansiyon satırlarının arasına değil, ana sütunun yanına konumlandırılmıştır. 
Böylece ana akış bağlantıları bu istasyonun etrafından dolanmak zorunda kalmaz; 
ayrıca ayarlama geri bildirim bağlantılarının her biri (ayarlama istasyonu ile başarısız olan istasyon arasındaki bağlantı) 
kısa ve net bir geçiş yolu oluşturur.

Tüm bağlantılar, düğüm dairelerine matplotlib'in `patchA/patchB` özellikleri kullanılarak bağlanır 
(sabit bir nokta üzerinden daraltma yöntemi yerine). 
Bu sayede, şeklin ölçeği değişse bile ok uçları daire sınırında doğru konumda kalır; 
sabit nokta üzerinden daraltma yöntemi ise yalnızca belirli bir ölçekte düzgün çalışır, 
şekil yeniden boyutlandırıldığında ise ok uçlarının düğüm dairesinin içinde kalıp görünmez olmasına yol açar.

Düz çizgiler, üzerlerinde zaman gecikmesi belirtilen, koşulsuz zamanlama bağlantılarıdır. 
Kesik çizgiler ise tetikleyici koşulun (ve sıfırdan farklıysa zaman gecikmesinin) belirtildiği, koşullu zamanlama bağlantılarıdır.

"""

from __future__ import annotations

from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.patches import Circle, FancyArrowPatch

from .config import SimulationConfig

_SOLID = {"arrowstyle": "-|>", "linestyle": "-", "color": "black", "linewidth": 1.4, "mutation_scale": 18}
_DASHED = {"arrowstyle": "-|>", "linestyle": "--", "color": "#2b2b2b", "linewidth": 1.3, "mutation_scale": 18}

_SHORT = {"registration": "REG", "emissions": "EMI", "brake_suspension": "BRK", "adjustment": "ADJ"}


def _control(start, end, rad):
    mx, my = (start[0] + end[0]) / 2, (start[1] + end[1]) / 2
    dx, dy = end[0] - start[0], end[1] - start[1]
    # Perpendicular offset matching matplotlib's arc3 connection style.
    return mx - rad * dy / 2, my + rad * dx / 2


def _edge(ax, start, end, *, conditional: bool, label: str = "", rad: float = 0.0, label_pos: float = 0.5, patch_a=None, patch_b=None):
    """Draw a scheduling edge. Clips to patch_a/patch_b's own boundary when
    given (always use the node Circle objects here) so the arrowhead lands
    exactly on the circle's edge no matter how the figure is scaled."""
    style = _DASHED if conditional else _SOLID
    arrow = FancyArrowPatch(
        start,
        end,
        connectionstyle=f"arc3,rad={rad}",
        patchA=patch_a,
        patchB=patch_b,
        shrinkA=3 if patch_a is not None else 12,
        shrinkB=3 if patch_b is not None else 12,
        **style,
    )
    ax.add_patch(arrow)
    if label:
        # Point on the same quadratic Bezier arc matplotlib uses for arc3,
        # so the label sits ON the curve (close to its own arrowhead) instead
        # of floating across the chord where it could be mistaken for a
        # neighboring edge's label.
        cx, cy = _control(start, end, rad)
        t = label_pos
        mx = (1 - t) ** 2 * start[0] + 2 * (1 - t) * t * cx + t**2 * end[0]
        my = (1 - t) ** 2 * start[1] + 2 * (1 - t) * t * cy + t**2 * end[1]
        ax.annotate(
            label,
            (mx, my),
            ha="center",
            va="center",
            fontsize=7.4,
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.92),
            zorder=5,
        )


def _routed_edge(ax, points, *, conditional: bool, label: str = "", label_point=None, patch_b=None):
    """Draw a multi-segment polyline edge (sharp right-angle corners).

    Used for the two long adjustment-return edges: a single arc3 curve
    through the busy central zone made them hard to tell apart (and made
    them look like they crossed to the wrong target). Routing them as an
    explicit path around the outside removes the ambiguity entirely — only
    the final segment carries the arrowhead, clipped to patch_b (the target
    node's Circle) so it lands on the boundary regardless of figure scale.
    """
    style = _DASHED if conditional else _SOLID
    if len(points) > 2:
        xs = [p[0] for p in points[:-1]]
        ys = [p[1] for p in points[:-1]]
        ax.plot(xs, ys, linestyle=style["linestyle"], color=style["color"], linewidth=style["linewidth"], zorder=2)
    arrow = FancyArrowPatch(
        points[-2],
        points[-1],
        arrowstyle=style["arrowstyle"],
        linestyle=style["linestyle"],
        color=style["color"],
        linewidth=style["linewidth"],
        mutation_scale=style["mutation_scale"],
        patchB=patch_b,
        shrinkA=0,
        shrinkB=3 if patch_b is not None else 12,
    )
    ax.add_patch(arrow)
    if label:
        lx, ly = label_point if label_point is not None else points[len(points) // 2]
        ax.annotate(
            label,
            (lx, ly),
            ha="center",
            va="center",
            fontsize=7.4,
            bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.92),
            zorder=5,
        )


def _self_loop(ax, xy, label, patch, dx=0.45, rad=1.4, voffset=0.0, side="above"):
    sign = 1 if side == "above" else -1
    left = (xy[0] - dx, xy[1] + sign * voffset)
    right = (xy[0] + dx, xy[1] + sign * voffset)
    start, end = (right, left) if side == "above" else (left, right)
    arrow = FancyArrowPatch(
        start, end, connectionstyle=f"arc3,rad={sign * rad}", patchA=patch, patchB=patch, shrinkA=3, shrinkB=3, **_DASHED
    )
    ax.add_patch(arrow)
    label_y = xy[1] + sign * (voffset + rad * 0.95)
    ax.annotate(
        label,
        (xy[0], label_y),
        ha="center",
        va="bottom" if side == "above" else "top",
        fontsize=7.4,
        bbox=dict(boxstyle="round,pad=0.12", fc="white", ec="none", alpha=0.92),
        zorder=5,
    )


def _event_node(ax, xy, name, state_change: str = "", radius: float = 0.62, state_pos: str = "above", name_fontsize: float = 8.4):
    """Draw one event node and return its Circle patch (pass this to _edge's
    patch_a/patch_b so edges clip to the real circle boundary)."""
    circle = Circle(xy, radius, facecolor="#e8eefc", edgecolor="#2448a8", linewidth=1.6, zorder=3)
    ax.add_patch(circle)
    ax.annotate(name, xy, ha="center", va="center", fontsize=name_fontsize, fontweight="bold", zorder=4)
    if state_change:
        offsets = {
            "below": ((0, -radius - 0.32), "top", "center"),
            "above": ((0, radius + 0.32), "bottom", "center"),
            "left": ((-radius - 0.32, 0), "center", "right"),
            "right": ((radius + 0.32, 0), "center", "left"),
        }
        (dx, dy), va, ha = offsets[state_pos]
        ax.annotate(
            state_change,
            (xy[0] + dx, xy[1] + dy),
            ha=ha,
            va=va,
            fontsize=7.2,
            color="#333333",
            zorder=4,
            bbox=dict(boxstyle="round,pad=0.08", fc="white", ec="none", alpha=0.88),
        )
    return circle


def _station_triple(ax, nodes, patches, station, xy_arrive, xy_start, xy_end, state_pos="above"):
    code = _SHORT[station]
    nodes[f"arrive_{station}"] = xy_arrive
    nodes[f"start_{station}"] = xy_start
    nodes[f"end_{station}"] = xy_end
    patches[f"arrive_{station}"] = _event_node(ax, xy_arrive, f"ARR\n{code}", "Q += 1", state_pos=state_pos)
    patches[f"start_{station}"] = _event_node(ax, xy_start, f"START\n{code}", "Q -= 1\nB += 1", state_pos=state_pos)
    patches[f"end_{station}"] = _event_node(ax, xy_end, f"END\n{code}", "B -= 1", state_pos=state_pos)
    _edge(
        ax, xy_arrive, xy_start, conditional=True, label="0 [B<c]",
        patch_a=patches[f"arrive_{station}"], patch_b=patches[f"start_{station}"],
    )
    _edge(
        ax, xy_start, xy_end, conditional=False, label="Service",
        patch_a=patches[f"start_{station}"], patch_b=patches[f"end_{station}"],
    )
    loop_rad = 0.55 if state_pos == "above" else -0.55
    _edge(
        ax, xy_end, xy_start, conditional=True, label="0 [Q>0]", rad=loop_rad,
        patch_a=patches[f"end_{station}"], patch_b=patches[f"start_{station}"],
    )


def _draw_network(ax):
    x_arrive, x_start, x_end = 0.0, 3.2, 6.4
    y_reg, y_emi, y_brk = 16.0, 10.0, 4.0

    run = (-8.4, 16.0)
    arrival = (-3.0, 16.0)
    close = (-8.4, 12.6)
    # REJECT sits in its own zone, clear above the emissions/adjustment/
    # brake_suspension corridor, so its two incoming edges (fired only from
    # END, once a test result is known) fan out from END_EMI/END_BRK without
    # ever running alongside the short END->ARR_ADJ first-failure edges.
    reject = (15.0, 16.5)
    depart = (9.2, 4.0)

    # Adjustment sits off to the right of REJECT/DEPART, vertically centered
    # between the emissions and brake_suspension rows, with its own triple
    # DRAWN BELOW the main row line (state text placed "below") so its
    # labels never collide with the long return arcs passing above it.
    x_adj_arrive, x_adj_start, x_adj_end = 13.2, 16.4, 19.6
    y_adj = 7.0

    nodes: dict[str, tuple[float, float]] = {}
    patches: dict[str, Circle] = {}
    _station_triple(ax, nodes, patches, "registration", (x_arrive, y_reg), (x_start, y_reg), (x_end, y_reg))
    _station_triple(ax, nodes, patches, "emissions", (x_arrive, y_emi), (x_start, y_emi), (x_end, y_emi))
    _station_triple(ax, nodes, patches, "brake_suspension", (x_arrive, y_brk), (x_start, y_brk), (x_end, y_brk))
    _station_triple(
        ax,
        nodes,
        patches,
        "adjustment",
        (x_adj_arrive, y_adj),
        (x_adj_start, y_adj),
        (x_adj_end, y_adj),
        state_pos="below",
    )

    run_p = _event_node(ax, run, "RUN", "N=0, Q=B=0\narrivals_open=T", radius=0.72, state_pos="left", name_fontsize=9.0)
    close_p = _event_node(ax, close, "CLOSE\nARRIVALS", "arrivals_open=F", radius=0.88, state_pos="below", name_fontsize=7.4)
    arrival_p = _event_node(ax, arrival, "ARRIVAL", "N += 1", radius=0.82, state_pos="below", name_fontsize=7.6)
    reject_p = _event_node(ax, reject, "REJECT", "N -= 1", radius=0.68, state_pos="right", name_fontsize=8.6)
    depart_p = _event_node(ax, depart, "DEPART", "N -= 1", radius=0.68, state_pos="right", name_fontsize=8.6)

    # External arrival generator.
    arrival_schedule = "Exp(mean 4 min)\n" "[t_candidate < T_close]"
    _edge(ax, run, arrival, conditional=True, label=arrival_schedule, patch_a=run_p, patch_b=arrival_p)
    _edge(ax, run, close, conditional=False, label="T_close", patch_a=run_p, patch_b=close_p)
    _self_loop(ax, arrival, arrival_schedule, arrival_p, side="above", voffset=0.6)
    _edge(ax, arrival, nodes["arrive_registration"], conditional=False, label="0", patch_a=arrival_p, patch_b=patches["arrive_registration"])

    # Main flow: registration -> emissions -> brake_suspension, straight down
    # the column, with nothing else sharing that column's x-range.
    _edge(
        ax, nodes["end_registration"], nodes["arrive_emissions"], conditional=False, label="0", rad=-0.08,
        patch_a=patches["end_registration"], patch_b=patches["arrive_emissions"],
    )
    _edge(
        ax, nodes["end_emissions"], nodes["arrive_brake_suspension"], conditional=True, label="[pass]", rad=-0.08, label_pos=0.78,
        patch_a=patches["end_emissions"], patch_b=patches["arrive_brake_suspension"],
    )
    _edge(
        ax, nodes["end_brake_suspension"], depart, conditional=True, label="[pass]", rad=0.12, label_pos=0.42,
        patch_a=patches["end_brake_suspension"], patch_b=depart_p,
    )

    # First-failure edges into adjustment: short hops to the side. Labels
    # sit near ARR_ADJ (the common target) so they read unambiguously even
    # though both edges leave the same general area.
    _edge(
        ax,
        nodes["end_emissions"],
        nodes["arrive_adjustment"],
        conditional=True,
        label="[1st fail], p1",
        rad=0.25,
        label_pos=0.62,
        patch_a=patches["end_emissions"],
        patch_b=patches["arrive_adjustment"],
    )
    _edge(
        ax,
        nodes["end_brake_suspension"],
        nodes["arrive_adjustment"],
        conditional=True,
        label="[1st fail], p2",
        rad=-0.25,
        label_pos=0.62,
        patch_a=patches["end_brake_suspension"],
        patch_b=patches["arrive_adjustment"],
    )

    # Adjustment feedback: routed explicitly around the OUTSIDE (right, then
    # top/bottom, then left) instead of a single arc through the busy
    # central zone — a curved arc there made the two returns hard to tell
    # apart and could even read as landing on the wrong station. Emissions'
    # return approaches ARR_EMI from directly above; brake/suspension's
    # approaches ARR_BRK from directly below. The two paths never meet.
    x_loop = x_adj_end + 2.0
    y_top = y_reg + 2.3
    y_bottom = y_brk - 5.0
    end_adj = nodes["end_adjustment"]
    arrive_emi = nodes["arrive_emissions"]
    arrive_brk = nodes["arrive_brake_suspension"]

    # The emissions return can't drop straight down at x=0 all the way from
    # y_top to ARR_EMI — that column is shared by ARR_REG, which sits right
    # in the way at y_reg. Detour through the gap between the registration
    # and emissions rows (x_detour, y_gap) instead, then drop the final
    # short stretch into ARR_EMI from directly above.
    x_detour = x_end + 1.6
    y_gap = (y_reg + y_emi) / 2 + 1.0
    _routed_edge(
        ax,
        [
            end_adj,
            (x_loop, y_adj),
            (x_loop, y_top),
            (x_detour, y_top),
            (x_detour, y_gap),
            (arrive_emi[0], y_gap),
            arrive_emi,
        ],
        conditional=True,
        label="[from emissions]",
        label_point=((x_loop + x_detour) / 2, y_top + 0.5),
        patch_b=patches["arrive_emissions"],
    )
    # Nothing sits below the brake_suspension row at x=0, so this one can
    # run straight in from below without a detour.
    _routed_edge(
        ax,
        [end_adj, (x_loop, y_adj), (x_loop, y_bottom), (arrive_brk[0], y_bottom), arrive_brk],
        conditional=True,
        label="[from brake/susp.]",
        label_point=((x_loop + arrive_brk[0]) / 2, y_bottom - 0.5),
        patch_b=patches["arrive_brake_suspension"],
    )

    # Retest-fail edges into REJECT, fired only from END (the test result is
    # only known once the test finishes, never from ARRIVE).
    _edge(
        ax, nodes["end_emissions"], reject, conditional=True, label="[retest fail], p_retest\n(from emissions)", rad=0.15, label_pos=0.55,
        patch_a=patches["end_emissions"], patch_b=reject_p,
    )
    _edge(
        ax, nodes["end_brake_suspension"], reject, conditional=True, label="[retest fail], p_retest\n(from brake/susp.)", rad=-0.15, label_pos=0.6,
        patch_a=patches["end_brake_suspension"], patch_b=reject_p,
    )

    ax.set_xlim(-9.5, 22.5)
    ax.set_ylim(-2.0, 19.5)
    ax.set_aspect("equal", adjustable="box")
    ax.axis("off")


def build_event_graph_figure() -> plt.Figure:
    """Render the manually specified scheduling graph for the baseline model."""
    fig, ax = plt.subplots(figsize=(26, 17))
    _draw_network(ax)

    fig.suptitle(
        "Event Graph — Periodic Vehicle Inspection Station with Re-Test Loop",
        fontsize=15,
        fontweight="bold",
    )
    baseline = SimulationConfig()
    legend_text = (
        "REG = registration, EMI = emissions, BRK = brake/suspension, ADJ = adjustment. "
        "N = vehicles on site, Q = queue length, B = busy servers, c = capacity. "
        "START takes the first vehicle in the FCFS queue. Service denotes the sampled station duration.\n"
        "Solid arrows are unconditional delays. Dashed arrows are conditional delays (zero unless labeled). "
        "Each test tracks attempts per vehicle. The first failure stores failed_station(v) so ADJ returns the vehicle only to that test.\n"
        f"Baseline failure probabilities: p1 = {baseline.first_emissions_failure_probability:.2f} (EMI), "
        f"p2 = {baseline.first_brake_suspension_failure_probability:.2f} (BRK), "
        f"p_retest = {baseline.retest_failure_probability:.2f} (either test). "
        "First-pass probabilities are 1 - p1 (EMI) and 1 - p2 (BRK). A re-test passes with 1 - p_retest.\n"
        "t_candidate is the current time plus the sampled interarrival. Candidates at or after T_close are not scheduled. "
        "CLOSE ARRIVALS leaves service and routing active for admitted vehicles. "
        "Measurement ends at max(T_close, T_last_exit), or T_close if no vehicle is admitted."
    )
    fig.text(0.5, 0.028, legend_text, ha="center", va="bottom", fontsize=9, linespacing=1.5)
    fig.subplots_adjust(left=0.02, right=0.98, top=0.94, bottom=0.16)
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
