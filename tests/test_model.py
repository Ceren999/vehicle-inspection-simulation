"""Verification tests for the vehicle inspection station SimPy model."""

from dataclasses import replace

from simulation import SimulationConfig, run_simulation

BASE_CONFIG = SimulationConfig()


def test_same_seed_is_reproducible():
    first = run_simulation(BASE_CONFIG, seed=7)
    second = run_simulation(BASE_CONFIG, seed=7)

    assert first.metrics == second.metrics
    assert first.events == second.events


def test_vehicle_counts_are_conserved():
    result = run_simulation(BASE_CONFIG, seed=1)

    total = (
        result.metrics["vehicles_passed_direct"]
        + result.metrics["vehicles_passed_retest"]
        + result.metrics["vehicles_rejected"]
    )
    assert total == result.metrics["vehicles_arrived"]
    assert result.metrics["vehicles_arrived"] > 0


def test_zero_failure_probability_means_no_rejection_and_no_retest():
    config = replace(
        BASE_CONFIG,
        first_emissions_failure_probability=0.0,
        first_brake_suspension_failure_probability=0.0,
        retest_failure_probability=0.0,
    )
    result = run_simulation(config, seed=3)

    assert result.metrics["vehicles_rejected"] == 0
    assert result.metrics["vehicles_passed_retest"] == 0
    assert result.metrics["vehicles_passed_direct"] == result.metrics["vehicles_arrived"]
    assert not any(e.event_type.startswith("test_fail") for e in result.events)


def test_certain_first_failure_and_certain_retest_failure_rejects_everyone():
    config = replace(
        BASE_CONFIG,
        first_emissions_failure_probability=1.0,
        retest_failure_probability=1.0,
    )
    result = run_simulation(config, seed=5)

    assert result.metrics["vehicles_rejected"] == result.metrics["vehicles_arrived"]
    assert result.metrics["rejection_rate"] == 1.0
    # Nobody should ever reach the brake/suspension station.
    assert not any(e.station == "brake_suspension" for e in result.events)
    # Every vehicle fails emissions exactly twice: once first-try, once on re-test.
    first_failures = [e for e in result.events if e.event_type == "test_fail_first"]
    retest_failures = [e for e in result.events if e.event_type == "test_fail_retest"]
    assert len(first_failures) == result.metrics["vehicles_arrived"]
    assert len(retest_failures) == result.metrics["vehicles_arrived"]


def test_first_failure_then_certain_retest_pass_routes_through_adjustment():
    config = replace(
        BASE_CONFIG,
        first_emissions_failure_probability=1.0,
        retest_failure_probability=0.0,
        first_brake_suspension_failure_probability=0.0,
    )
    result = run_simulation(config, seed=9)

    assert result.metrics["vehicles_rejected"] == 0
    assert result.metrics["vehicles_passed_retest"] == result.metrics["vehicles_arrived"]
    adjustment_visits = [e for e in result.events if e.station == "adjustment"]
    assert len(adjustment_visits) > 0


def test_arrivals_stop_at_the_configured_window():
    config = replace(BASE_CONFIG, arrival_window_minutes=60.0)
    result = run_simulation(config, seed=11)

    arrival_times = [e.time_minutes for e in result.events if e.event_type == "arrival"]
    assert arrival_times
    assert all(t < config.arrival_window_minutes for t in arrival_times)
    # The run must drain remaining vehicles, so it can finish after the window closes.
    assert result.metrics["simulation_duration_minutes"] >= max(arrival_times)


def test_single_capacity_station_never_serves_two_vehicles_at_once():
    config = replace(BASE_CONFIG, registration_clerks=1)
    result = run_simulation(config, seed=13)

    intervals = []
    starts: dict[int, float] = {}
    for event in result.events:
        if event.station != "registration":
            continue
        if event.event_type == "service_start":
            starts[event.vehicle_id] = event.time_minutes
        elif event.event_type == "service_end":
            intervals.append((starts.pop(event.vehicle_id), event.time_minutes))

    intervals.sort()
    for (start_a, end_a), (start_b, end_b) in zip(intervals, intervals[1:]):
        assert end_a <= start_b


def test_utilization_and_queue_metrics_are_in_range():
    result = run_simulation(BASE_CONFIG, seed=17)

    for station in ("registration", "emissions", "brake_suspension", "adjustment"):
        utilization = result.metrics[f"utilization_{station}"]
        assert 0.0 <= utilization <= 1.0
        assert result.metrics[f"avg_queue_length_{station}"] >= 0.0
        assert result.metrics[f"avg_delay_{station}"] >= 0.0
