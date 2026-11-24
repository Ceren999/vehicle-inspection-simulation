"""Public contract for one SimPy replication."""

from __future__ import annotations

import random
from dataclasses import dataclass, field

import simpy

from .config import SimulationConfig
from .event_logging import SimulationEvent

TEST_STATIONS = ("emissions", "brake_suspension")


@dataclass(frozen=True)
class SimulationResult:
    """Outputs from one completed replication.

    seed records the run's random seed. metrics maps stable metric names to
    numeric run-level observations, for example mean waiting time in minutes,
    completed vehicle counts, and utilization fractions. İrem will define
    the final metric names and measurement rules.

    events contains the run's vehicle events in nondecreasing simulation-time
    order. Ties preserve the order in which events were recorded.
    """

    seed: int
    metrics: dict[str, float | int]
    events: tuple[SimulationEvent, ...]


class _TimeAverage:
    """Time-weighted average of an integer-valued step function."""

    def __init__(self, env: simpy.Environment) -> None:
        self._env = env
        self._value = 0
        self._last_change = env.now
        self._area = 0.0

    def change(self, delta: int) -> None:
        now = self._env.now
        self._area += self._value * (now - self._last_change)
        self._value += delta
        self._last_change = now

    def mean(self) -> float:
        now = self._env.now
        if now <= 0:
            return 0.0
        area = self._area + self._value * (now - self._last_change)
        return area / now


@dataclass
class _StationStats:
    name: str
    capacity: int
    resource: simpy.Resource
    sampler: "callable[[random.Random], float]"
    queue_avg: _TimeAverage
    busy_avg: _TimeAverage
    delays: list[float] = field(default_factory=list)

    def utilization(self) -> float:
        return self.busy_avg.mean() / self.capacity


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


def _visit_station(
    env: simpy.Environment,
    stats: _StationStats,
    rng: random.Random,
    min_duration: float,
    log: "callable[[float, int, str, str | None], None]",
    vehicle_id: int,
):
    """Join the FCFS queue, get served, and record delay/queue/busy stats."""
    enter_time = env.now
    stats.queue_avg.change(1)
    log(enter_time, vehicle_id, "queue_enter", stats.name)

    with stats.resource.request() as request:
        yield request
        stats.queue_avg.change(-1)
        stats.delays.append(env.now - enter_time)
        stats.busy_avg.change(1)
        log(env.now, vehicle_id, "service_start", stats.name)

        duration = max(min_duration, stats.sampler(rng))
        yield env.timeout(duration)

        stats.busy_avg.change(-1)
        log(env.now, vehicle_id, "service_end", stats.name)


def run_simulation(config: SimulationConfig, seed: int) -> SimulationResult:
    """Run one independent replication with the given inputs and random seed.

    Vehicles flow Registration -> Emissions -> Brake/Suspension -> exit. A
    first failure at a test station sends the vehicle to the shared
    adjustment bay and back to that same station's queue. A second failure
    at the same station rejects the vehicle; it then leaves the system.
    Arrivals are admitted strictly before ``config.arrival_window_minutes``.
    The observation period ends at closing or at the final vehicle exit,
    whichever comes later.
    """
    env = simpy.Environment()
    rng = random.Random(seed)
    events: list[SimulationEvent] = []

    def log(time: float, vehicle_id: int, event_type: str, station: str | None) -> None:
        events.append(
            SimulationEvent(
                time_minutes=time,
                vehicle_id=vehicle_id,
                event_type=event_type,
                station=station,
            )
        )

    reg_min, reg_mode, reg_max = config.registration_triangular
    emissions_mean, emissions_std = config.emissions_normal
    brake_low, brake_high = config.brake_suspension_uniform

    station_specs = {
        "registration": (
            config.registration_clerks,
            lambda rng: rng.triangular(reg_min, reg_max, reg_mode),
        ),
        "emissions": (
            config.emissions_lanes,
            lambda rng: rng.gauss(emissions_mean, emissions_std),
        ),
        "brake_suspension": (
            config.brake_suspension_lanes,
            lambda rng: rng.uniform(brake_low, brake_high),
        ),
        "adjustment": (
            config.mechanics,
            lambda rng: rng.expovariate(1.0 / config.adjustment_mean),
        ),
    }

    stations: dict[str, _StationStats] = {
        name: _StationStats(
            name=name,
            capacity=capacity,
            resource=simpy.Resource(env, capacity=capacity),
            sampler=sampler,
            queue_avg=_TimeAverage(env),
            busy_avg=_TimeAverage(env),
        )
        for name, (capacity, sampler) in station_specs.items()
    }

    first_failure_probability = {
        "emissions": config.first_emissions_failure_probability,
        "brake_suspension": config.first_brake_suspension_failure_probability,
    }

    system_avg = _TimeAverage(env)
    completed: dict[str, list[float]] = {
        "passed_direct": [],
        "passed_retest": [],
        "rejected": [],
    }

    def vehicle_process(vehicle_id: int):
        arrival_time = env.now
        system_avg.change(1)
        log(arrival_time, vehicle_id, "arrival", None)

        yield from _visit_station(
            env, stations["registration"], rng, config.min_service_duration, log, vehicle_id
        )

        retested = False
        outcome: str | None = None

        for station_name in TEST_STATIONS:
            attempt = 0
            while True:
                attempt += 1
                is_retest = attempt > 1
                yield from _visit_station(
                    env, stations[station_name], rng, config.min_service_duration, log, vehicle_id
                )

                threshold = (
                    config.retest_failure_probability
                    if is_retest
                    else first_failure_probability[station_name]
                )
                if rng.random() >= threshold:
                    log(env.now, vehicle_id, "test_pass", station_name)
                    break

                if is_retest:
                    log(env.now, vehicle_id, "test_fail_retest", station_name)
                    outcome = "rejected"
                    break

                log(env.now, vehicle_id, "test_fail_first", station_name)
                retested = True
                yield from _visit_station(
                    env, stations["adjustment"], rng, config.min_service_duration, log, vehicle_id
                )
                # Loop back and re-join this station's queue for the re-test.

            if outcome == "rejected":
                break

        if outcome is None:
            outcome = "passed_retest" if retested else "passed_direct"

        departure_time = env.now
        system_avg.change(-1)
        completed[outcome].append(departure_time - arrival_time)
        log(
            departure_time,
            vehicle_id,
            "rejected" if outcome == "rejected" else "departure",
            None,
        )

    def arrival_process():
        closing_time = config.arrival_window_minutes
        vehicle_id = 0
        while True:
            interarrival = rng.expovariate(1.0 / config.interarrival_mean)
            if env.now + interarrival >= closing_time:
                yield env.timeout(closing_time - env.now)
                return
            yield env.timeout(interarrival)
            vehicle_id += 1
            env.process(vehicle_process(vehicle_id))

    env.process(arrival_process())
    env.run()

    vehicles_arrived = sum(len(times) for times in completed.values())
    all_times_in_system = [t for times in completed.values() for t in times]

    metrics: dict[str, float | int] = {
        "simulation_duration_minutes": env.now,
        "vehicles_arrived": vehicles_arrived,
        "vehicles_passed_direct": len(completed["passed_direct"]),
        "vehicles_passed_retest": len(completed["passed_retest"]),
        "vehicles_rejected": len(completed["rejected"]),
        "rejection_rate": (
            len(completed["rejected"]) / vehicles_arrived if vehicles_arrived else 0.0
        ),
        "avg_time_in_system": _mean(all_times_in_system),
        "avg_time_in_system_passed_direct": _mean(completed["passed_direct"]),
        "avg_time_in_system_passed_retest": _mean(completed["passed_retest"]),
        "avg_time_in_system_rejected": _mean(completed["rejected"]),
        "avg_number_in_system": system_avg.mean(),
    }
    for name, stats in stations.items():
        metrics[f"avg_delay_{name}"] = _mean(stats.delays)
        metrics[f"avg_queue_length_{name}"] = stats.queue_avg.mean()
        metrics[f"utilization_{name}"] = stats.utilization()

    return SimulationResult(seed=seed, metrics=metrics, events=tuple(events))
