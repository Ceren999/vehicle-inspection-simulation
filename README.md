# SENG 331 Project 17

**Periodic Vehicle Inspection Station with Re-Test Loop**

Team members: Ceren and İrem

This foundation defines the baseline inputs and the interfaces for a future SimPy model, statistical analysis, and 2D animation. The model entry point currently raises `NotImplementedError`.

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

- `simulation.config.SimulationConfig` holds baseline distribution parameters in minutes, resource capacities, and failure probabilities. Use `dataclasses.replace` to derive scenario inputs from the baseline.
- İrem implements `run_simulation(config, seed) -> SimulationResult`. Each call will return a run seed, a mapping of named numeric metrics, and a time-ordered tuple of `SimulationEvent` records. İrem defines the run duration, measurement rules, and metric names.
- Ceren's replication module will call the model with distinct seeds and pass run-level metrics to the confidence interval, required replication, and campaign analysis modules.
- Ceren's event logger will collect timestamped vehicle transitions. The animation controller will consume those records and expose frame state for İrem's Matplotlib visual interface. The team will agree on station and event names during integration.

## Responsibilities

| Owner | Responsibilities |
|---|---|
| İrem | Core SimPy model, vehicle routing, resources, performance measurements, experiment factors, and visual animation interface |
| Ceren | Statistical replications, confidence intervals, required replication calculations, campaign analysis, event logging, animation backend/controller, and related tests |
| Both | Verification, validation, integration, reporting, and presentation |
