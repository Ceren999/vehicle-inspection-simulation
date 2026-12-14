"""Tekil simülasyon çalıştırmasına yönelik tanılama işlemleri: 
olay günlüğü (event-log) yeniden oluşturma, ``SimulationResult.metrics`` 
verileriyle çapraz kontroller ve B(t)/Q(t)/N(t) grafiklerini içerir.

Buradaki tüm veriler, ``SimulationResult.events`` öğesinden bağımsız olarak türetilir. 
Yeniden oluşturulan değerlerin, ``run_simulation`` işlevinin kendi içinde takip ettiği zamana ağırlıklı ortalamalarla 
karşılaştırılması, tekil çalıştırma doğrulama sürecinin temel adımıdır (Proje 17, I4). Eğer bu değerler birbiriyle örtüşüyorsa, 
hem olay günlüğü kaydı hem de modelin kendi içsel kayıt tutma mekanizması kendi içinde tutarlı demektir.
"""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence

import matplotlib.pyplot as plt
from matplotlib.gridspec import GridSpec

from .config import SimulationConfig
from .event_logging import SimulationEvent
from .model import SimulationResult

STATIONS: tuple[str, ...] = ("registration", "emissions", "brake_suspension", "adjustment")

_CAPACITY_FIELD = {
    "registration": "registration_clerks",
    "emissions": "emissions_lanes",
    "brake_suspension": "brake_suspension_lanes",
    "adjustment": "mechanics",
}


def _cumulative_series(
    events: Iterable[SimulationEvent], delta_fn: Callable[[SimulationEvent], int]
) -> tuple[list[float], list[int]]:
    """Step-function value of a counter over time, from its +1/-1 events."""
    times = [0.0]
    values = [0]
    current = 0
    for event in events:
        delta = delta_fn(event)
        if delta == 0:
            continue
        current += delta
        times.append(event.time_minutes)
        values.append(current)
    return times, values

#queue_length_series, busy_count_series, system_count_series: Olay kaydından Q(t) (kuyruk), B(t) (meşgul sunucu) ve N(t) (sistemdeki araç) basamak fonksiyonlarını sıfırdan yeniden kuruyor.
def queue_length_series(events: Sequence[SimulationEvent], station: str) -> tuple[list[float], list[int]]:
    """Q(t): number waiting (not yet in service) at ``station``."""

    def delta(event: SimulationEvent) -> int:
        if event.station != station:
            return 0
        if event.event_type == "queue_enter":
            return 1
        if event.event_type == "service_start":
            return -1
        return 0

    return _cumulative_series(events, delta)


def busy_count_series(events: Sequence[SimulationEvent], station: str) -> tuple[list[float], list[int]]:
    """B(t): number of servers in use at ``station``."""

    def delta(event: SimulationEvent) -> int:
        if event.station != station:
            return 0
        if event.event_type == "service_start":
            return 1
        if event.event_type == "service_end":
            return -1
        return 0

    return _cumulative_series(events, delta)


def system_count_series(events: Sequence[SimulationEvent]) -> tuple[list[float], list[int]]:
    """N(t): number of vehicles anywhere in the station (arrival to exit)."""

    def delta(event: SimulationEvent) -> int:
        if event.event_type == "arrival":
            return 1
        if event.event_type in ("departure", "rejected"):
            return -1
        return 0

    return _cumulative_series(events, delta)

#Bu fonksiyonlardan zaman ortalamasını hesaplıyor.
def time_average_from_series(times: Sequence[float], values: Sequence[int], end_time: float) -> float:
    """Time-weighted average of a step series over [0, end_time]."""
    if end_time <= 0:
        return 0.0
    area = 0.0
    for i in range(len(times) - 1):
        area += values[i] * (times[i + 1] - times[i])
    area += values[-1] * (end_time - times[-1])
    return area / end_time

#Her aracın sonucunu (direkt geçti, tekrar testle geçti, reddedildi) olaylardan çıkarıyor.
def reconstruct_vehicle_outcomes(events: Sequence[SimulationEvent]) -> dict[str, list[float]]:
    """Per-vehicle time-in-system, grouped by outcome, rebuilt from the log."""
    arrival_time: dict[int, float] = {}
    retested_vehicles: set[int] = set()
    outcomes: dict[str, list[float]] = {"passed_direct": [], "passed_retest": [], "rejected": []}

    for event in events:
        if event.event_type == "arrival":
            arrival_time[event.vehicle_id] = event.time_minutes
        elif event.event_type == "test_fail_first":
            retested_vehicles.add(event.vehicle_id)
        elif event.event_type == "departure":
            duration = event.time_minutes - arrival_time[event.vehicle_id]
            group = "passed_retest" if event.vehicle_id in retested_vehicles else "passed_direct"
            outcomes[group].append(duration)
        elif event.event_type == "rejected":
            duration = event.time_minutes - arrival_time[event.vehicle_id]
            outcomes["rejected"].append(duration)

    return outcomes

#Yeniden hesaplanan değerleri modelin kendi metrikleriyle karşılaştırıyor. Fark 1e-6'dan küçükse boş sözlük dönüyor.
def validate_against_metrics(
    config: SimulationConfig, result: SimulationResult, tolerance: float = 1e-6
) -> dict[str, tuple[float, float]]:
    """Cross-check event-log reconstructions against ``result.metrics``.

    Returns ``{metric_name: (reconstructed, reported)}`` for every mismatch
    beyond ``tolerance``. An empty dict means the run is internally
    consistent.
    """
    events = result.events
    end_time = result.metrics["simulation_duration_minutes"]
    mismatches: dict[str, tuple[float, float]] = {}

    def check(name: str, reconstructed: float, reported: float) -> None:
        if abs(reconstructed - reported) > tolerance:
            mismatches[name] = (reconstructed, reported)

    for station in STATIONS:
        capacity = getattr(config, _CAPACITY_FIELD[station])

        q_times, q_values = queue_length_series(events, station)
        check(
            f"avg_queue_length_{station}",
            time_average_from_series(q_times, q_values, end_time),
            result.metrics[f"avg_queue_length_{station}"],
        )

        b_times, b_values = busy_count_series(events, station)
        check(
            f"utilization_{station}",
            time_average_from_series(b_times, b_values, end_time) / capacity,
            result.metrics[f"utilization_{station}"],
        )

    n_times, n_values = system_count_series(events)
    check(
        "avg_number_in_system",
        time_average_from_series(n_times, n_values, end_time),
        result.metrics["avg_number_in_system"],
    )

    outcomes = reconstruct_vehicle_outcomes(events)
    for group, durations in outcomes.items():
        check(f"vehicles_{group}", float(len(durations)), float(result.metrics[f"vehicles_{group}"]))
        if durations:
            check(
                f"avg_time_in_system_{group}",
                sum(durations) / len(durations),
                result.metrics[f"avg_time_in_system_{group}"],
            )

    return mismatches


def _plot_step(ax: plt.Axes, times: Sequence[float], values: Sequence[int], end_time: float) -> None:
    ax.step(list(times) + [end_time], list(values) + [values[-1]], where="post")
    ax.set_xlabel("time (minutes)")
    ax.margins(x=0.01)
    ax.set_ylim(bottom=-0.3)

#Her istasyon için B(t) ve Q(t), ayrıca N(t) grafiği çiziyor.
def plot_overview(result: SimulationResult) -> plt.Figure:
    """One figure: Q(t) and B(t) for every station, plus system-wide N(t)."""
    events = result.events
    end_time = result.metrics["simulation_duration_minutes"]

    fig = plt.figure(figsize=(13, 3.1 * (len(STATIONS) + 1)))
    gs = GridSpec(len(STATIONS) + 1, 2, figure=fig, height_ratios=[1] * len(STATIONS) + [1.2])

    for row, station in enumerate(STATIONS):
        ax_q = fig.add_subplot(gs[row, 0])
        _plot_step(ax_q, *queue_length_series(events, station), end_time)
        ax_q.set_title(f"{station} — Q(t), vehicles waiting")
        ax_q.set_ylabel("waiting")

        ax_b = fig.add_subplot(gs[row, 1])
        _plot_step(ax_b, *busy_count_series(events, station), end_time)
        ax_b.set_title(f"{station} — B(t), servers busy")
        ax_b.set_ylabel("busy servers")

    ax_n = fig.add_subplot(gs[len(STATIONS), :])
    _plot_step(ax_n, *system_count_series(events), end_time)
    ax_n.set_title("System — N(t), vehicles on site")
    ax_n.set_ylabel("vehicles in system")

    fig.suptitle("Single-run time series (B(t), Q(t), N(t))", fontsize=13, fontweight="bold")
    fig.tight_layout(rect=(0, 0, 1, 0.98))
    return fig
