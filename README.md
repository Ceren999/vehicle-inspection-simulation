# SENG 331 Project 17

**Periodic Vehicle Inspection Station with Re-Test Loop**

Team members: Ceren and İrem

This foundation defines the baseline inputs and the interfaces for the SimPy model, statistical analysis, and 2D animation. `run_simulation` is implemented; statistical analysis, experiments, and animation are still pending.

## Local setup and Codex Cloud

From the repository root, use Python 3.12:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -c "from simulation import SimulationConfig, run_simulation; print(SimulationConfig())"
```

Run `python -m pytest` from the repository root once tests are added. Use a feature branch and open a pull request for team review before merging to `main`.

## Google Colab

1. In Colab, select **File → Open notebook → GitHub**. Select this repository and the branch containing [notebooks/project_foundation.ipynb](notebooks/project_foundation.ipynb).
2. In the first cell, set `branch` to the same GitHub branch. The selected branch must be published on GitHub for Colab to clone it.
3. Run the cells in order. They clone the repository into the Colab runtime, install the dependencies, and show the baseline inputs and model interface. If Colab prompts you to restart after installation, restart the session and run the cells again.

## Integration

- `simulation.config.SimulationConfig` holds baseline distribution parameters in minutes, resource capacities, and failure probabilities. Use `dataclasses.replace` to derive scenario inputs from the baseline. Arrivals stop at `arrival_window_minutes` (8 hours by default); vehicles already in the system keep draining afterwards. `min_service_duration` floors every sampled service time (default 0.1 minutes).
- `run_simulation(config, seed) -> SimulationResult` is implemented in `simulation/model.py`. Stations are named `"registration"`, `"emissions"`, `"brake_suspension"`, and `"adjustment"`. `SimulationEvent.event_type` is one of: `arrival`, `queue_enter`, `service_start`, `service_end`, `test_pass`, `test_fail_first`, `test_fail_retest`, `departure`, `rejected`.
- `SimulationResult.metrics` keys: `vehicles_arrived`, `vehicles_passed_direct`, `vehicles_passed_retest`, `vehicles_rejected`, `rejection_rate`, `avg_time_in_system(_passed_direct|_passed_retest|_rejected)`, `avg_number_in_system`, `simulation_duration_minutes`, and per station (`registration`/`emissions`/`brake_suspension`/`adjustment`): `avg_delay_<station>`, `avg_queue_length_<station>`, `utilization_<station>`.
- Ceren's replication module can call the model with distinct seeds and pass these run-level metrics to the confidence interval, required replication, and campaign analysis modules.
- Ceren's event logger / animation controller can replay the `events` tuple directly (it is already in nondecreasing time order) to drive frame state for İrem's Matplotlib visual interface — no additional transformation of station/event names should be needed.
- `tests/test_model.py` covers determinism, vehicle conservation, forced pass/fail routing through the re-test loop, FCFS capacity enforcement, and the arrival-window/drain behavior. Run with `python -m pytest`.
- `simulation.event_graph.save_event_graph()` renders the event graph (Schruben notation) straight from the code's own routing logic and saves it as `event_graph.png` at the repository root; the notebook's "Event graph" section calls it and displays the result.
- `simulation.single_run` rebuilds Q(t)/B(t)/N(t) directly from `SimulationResult.events` and cross-checks them (plus per-group time-in-system and vehicle counts) against `SimulationResult.metrics`. `validate_against_metrics(config, result)` returns an empty dict when the model's internal bookkeeping and its event log agree — verified in `tests/test_single_run.py` across five seeds. `plot_overview(result)` draws the full B(t)/Q(t)/N(t) grid for one replication.

## Responsibilities

| Owner | Responsibilities |
|---|---|
| İrem | Core SimPy model, vehicle routing, resources, performance measurements, experiment factors, and visual animation interface |
| Ceren | Statistical replications, confidence intervals, required replication calculations, campaign analysis, event logging, animation backend/controller, and related tests |
| Both | Verification, validation, integration, reporting, and presentation |
