"""Verification tests for the vehicle inspection station SimPy model."""

from dataclasses import replace
from unittest.mock import patch

import pytest

from simulation import SimulationConfig, run_simulation

BASE_CONFIG = SimulationConfig()

#Aynı seed (7) ile iki kez çalıştırınca metrikler ve olaylar birebir aynı olmalı. Deneylerin tekrar üretilebilir olduğunun kanıtı.
def test_same_seed_is_reproducible():
    first = run_simulation(BASE_CONFIG, seed=7)
    second = run_simulation(BASE_CONFIG, seed=7)

    assert first.metrics == second.metrics
    assert first.events == second.events

#Direkt geçen + tekrarla geçen + reddedilen = gelen araç. Hiçbir araç sistemde "kaybolmuyor".
def test_vehicle_counts_are_conserved():
    result = run_simulation(BASE_CONFIG, seed=1)

    total = (
        result.metrics["vehicles_passed_direct"]
        + result.metrics["vehicles_passed_retest"]
        + result.metrics["vehicles_rejected"]
    )
    assert total == result.metrics["vehicles_arrived"]
    assert result.metrics["vehicles_arrived"] > 0

#Bütün olasılıklar 0: Kimse kalmıyor, ret ve tekrar test yok, herkes direkt geçiyor, hiç test_fail olayı yok.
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

#Emisyon ilk kalma 1, tekrar kalma 1: Herkes reddediliyor (ret oranı 1,0). Kimse fren istasyonuna ulaşmıyor. Her araç tam iki kez kalıyor (ilk + tekrar).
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

#İlk kalma 1, tekrar kalma 0: Kimse reddedilmiyor, herkes tekrar testle geçiyor, ayar atölyesi gerçekten kullanılıyor.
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
#İki testte de ilk kalma 1.Her araç hem emisyondan hem frenden ilk seferde kalıyor ve tam 2 kez atölyeye gidiyor. Bu, tekrar test döngüsünün her istasyon için bağımsız olduğunu kanıtlıyor (tek bir ortak bayrak değil).
def test_first_failure_at_both_different_test_stations_then_passes():
    # O3: a single vehicle fails its first attempt at emissions, is sent to
    # adjustment and passes the emissions re-test, then separately fails
    # its first attempt at brake_suspension too, is sent to adjustment
    # again, and passes that re-test as well. Confirms the re-test loop is
    # independent per station, not a one-shot flag shared across stations.
    config = replace(
        BASE_CONFIG,
        first_emissions_failure_probability=1.0,
        first_brake_suspension_failure_probability=1.0,
        retest_failure_probability=0.0,
    )
    result = run_simulation(config, seed=9)

    assert result.metrics["vehicles_rejected"] == 0
    assert result.metrics["vehicles_passed_retest"] == result.metrics["vehicles_arrived"]

    for vehicle_id in range(1, int(result.metrics["vehicles_arrived"]) + 1):
        vehicle_events = [e for e in result.events if e.vehicle_id == vehicle_id]
        first_failures = {e.station for e in vehicle_events if e.event_type == "test_fail_first"}
        adjustment_visits = [e for e in vehicle_events if e.station == "adjustment" and e.event_type == "queue_enter"]
        assert first_failures == {"emissions", "brake_suspension"}
        assert len(adjustment_visits) == 2


@pytest.mark.parametrize("first_interarrival", [20.0, 100.0])
def test_empty_system_ends_at_closing(first_interarrival):
    config = replace(BASE_CONFIG, arrival_window_minutes=20.0)
    with patch("simulation.model.random.Random.expovariate", return_value=first_interarrival):
        result = run_simulation(config, seed=7)

    assert result.events == ()
    assert result.metrics["vehicles_arrived"] == 0
    assert result.metrics["simulation_duration_minutes"] == config.arrival_window_minutes


def test_admitted_vehicle_finishes_adjustment_and_retest_after_closing():
    config = replace(
        BASE_CONFIG,
        arrival_window_minutes=2.0,
        registration_triangular=(3.0, 3.0, 3.0),
        emissions_normal=(2.0, 0.0),
        brake_suspension_uniform=(1.0, 1.0),
        first_emissions_failure_probability=1.0,
        first_brake_suspension_failure_probability=0.0,
        retest_failure_probability=0.0,
    )
   #Boş sistem (parametrize ile 20 ve 100 dakika): İlk varış kapanışa denk geliyor ya da sonrasında. Hiç araç girmiyor ve simülasyon tam kapanışta (20. dk) bitiyor. 20.0 değeri ayrıca "tam kapanış anında gelen araç kabul edilmiyor" kuralını (>=) test ediyor.
   #Kapanıştan sonra bitirme: Kapanış 2. dk. Araç 1. dakikada geliyor: kayıt 3 dk (1→4), emisyon 2 dk (4→6, kalıyor), ayar 4 dk (6→10), tekrar emisyon (10→12), fren 1 dk (12→13). Çıkış tam 13. dakikada ve simülasyon da orada bitiyor. "Kapanıştan sonra içerideki araç bitirilir" kuralının elle hesaplanmış kanıtı.
    with patch("simulation.model.random.Random.expovariate", side_effect=(1.0, 1.0, 4.0)):
        result = run_simulation(config, seed=7)

    arrivals = [event.time_minutes for event in result.events if event.event_type == "arrival"]
    assert arrivals == [1.0]
    assert result.metrics["vehicles_passed_retest"] == 1
    assert result.events[-1].event_type == "departure"
    assert result.events[-1].time_minutes == 13.0
    assert result.metrics["simulation_duration_minutes"] == 13.0


def test_time_weighted_metrics_count_idle_time_through_closing():
    config = replace(
        BASE_CONFIG,
        arrival_window_minutes=20.0,
        registration_clerks=1,
        registration_triangular=(3.0, 3.0, 3.0),
        emissions_normal=(2.0, 0.0),
        brake_suspension_uniform=(1.0, 1.0),
        first_emissions_failure_probability=0.0,
        first_brake_suspension_failure_probability=0.0,
    )
    # Two admitted vehicles and the next arrival candidate well after closing.
    with patch("simulation.model.random.Random.expovariate", side_effect=(1.0, 1.0, 100.0)):
        result = run_simulation(config, seed=7)

    assert [event.time_minutes for event in result.events if event.event_type == "arrival"] == [1, 2]
    assert [event.time_minutes for event in result.events if event.event_type == "departure"] == [7, 10]
    metrics = result.metrics
    assert metrics["simulation_duration_minutes"] == 20
    assert metrics["avg_queue_length_registration"] == pytest.approx(2 / 20)
    assert metrics["utilization_registration"] == pytest.approx(6 / 20)
    assert metrics["avg_number_in_system"] == pytest.approx(14 / 20)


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


def test_registration_starts_service_in_fcfs_order():
    config = replace(BASE_CONFIG, registration_clerks=1, interarrival_mean=1.0, arrival_window_minutes=30.0)
    result = run_simulation(config, seed=13)
    registration = [event for event in result.events if event.station == "registration"]
    queued = [event.vehicle_id for event in registration if event.event_type == "queue_enter"]
    started = [event.vehicle_id for event in registration if event.event_type == "service_start"]
    assert len(queued) > 2
    assert result.metrics["avg_delay_registration"] > 0
    assert started == queued
