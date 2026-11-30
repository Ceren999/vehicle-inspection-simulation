# SENG 331 Project 17

**Periodic Vehicle Inspection Station with Re-Test Loop**

Team members: Ceren and İrem

The SimPy model, C1–C7 analysis workflow, I5/I6 capacity experiments, and
the I7/I8 2D visual frontend and dashboard are available. Start with the
**[final report](docs/final-report.md)** for the joint narrative — model,
verification, and all three experiments (pre-inspection campaign, emissions
lanes, second mechanic) in one place. It links out to two detailed
sub-reports with full methodology and reproduction records: [Ceren's
methodology and results](docs/ceren-methodology-and-results.md) (C1–C8 and
the campaign experiment; CSVs/figures in
[`results/ceren_campaign/`](results/ceren_campaign/)) and [İrem's
lane/mechanic experiments](docs/irem-lane-mechanic-experiments.md) (I5/I6;
CSVs/figures in [`results/irem_experiments/`](results/irem_experiments/)).
The [provisional assignment checklist](docs/assignment-compliance-checklist.md)
lists what still needs confirmation against the original assignment.

## Local setup and Codex Cloud

From the repository root, use Python 3.12:

```bash
python -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python -c "from simulation import SimulationConfig, run_simulation; print(SimulationConfig())"
```

Run `python -m pytest` from the repository root. Use a feature branch and open a pull request for team review before merging to `main`.

## Reproduce the submitted experiments

Use Python 3.12 with the pinned requirements, complete Git history and fresh
output directories. The model revisions identify shared model and statistical
files. The runner revision identifies the helper, runner and scenario modules.
Both runners validate the relevant files and record source SHA-256 hashes.

```bash
MPLBACKEND=Agg python -m scripts.run_ceren_campaign /tmp/ceren-campaign-rerun \
  --model-commit 9f12e680a3f0056f64bd20ea7832e922299ee001 --runner-commit 9454291
MPLBACKEND=Agg python -m scripts.run_irem_experiments /tmp/irem-experiments-rerun \
  --model-commit 76f85fc17fcdee99f423c242bbdb9c9680bbcf8e --runner-commit 9454291 \
  --extend-one-lane-from results/irem_experiments/lane_experiment/replication_results.csv
```

The I5/I6 command recreates both historical experiments and separately
extends the archived one-lane sample. The historical one-lane rows and both
other lane samples are retained in the expanded dataset. See the [verified C4
record](results/ceren_campaign/verified-reproduction.json) and [verified I5/I6
record](results/irem_experiments/verified-reproduction.json) for numeric and
file-hash comparisons.

## Google Colab

1. In Colab, select **File → Open notebook → GitHub**. Select this repository and the branch containing [notebooks/project_foundation.ipynb](notebooks/project_foundation.ipynb). Use a Python 3.12 runtime. Local Python installation is unnecessary.
2. In the first cell, set `branch` to the same GitHub branch. The selected branch must be published on GitHub for Colab to clone it.
3. Run the cells in order. The setup cell clones the repository into the runtime, switches to its root, and installs the pinned requirements in the notebook kernel. If Colab prompts you to restart after installation, restart the session and run the cells again.
4. Subsequent cells run the model and C1–C7, then display the diagnostic animation as HTML. The notebook prints the paths to the analysis CSVs, vehicle-event CSV, and HTML file in a fresh runtime output directory. Download anything you want to keep before ending the session. Run the notebook from the top to create a new output directory for another export.
5. To verify live Colab manually, use a fresh runtime and select **Run all**. Confirm the setup cell prints the intended commit, all four CSVs appear under the printed output path, and the animation's play and scrub controls update the station counts.

The setup cell prints the checked-out commit. Use a fresh runtime to clone the
latest version of the selected branch.

## Baseline queue precision

The default 480-minute baseline admits arrivals before closing and measures
through the later of closing and the last exit. The team selected a common
absolute half-width target of **3.5 minutes** for the **95% Student t**
intervals. This margin is close to the four-minute mean interarrival
time and is applied consistently across stations. The cap was 800 runs.
Waiting is averaged per station visit within each run, then summarized
across independent runs.

| Queue | Pilot n | Pilot required n | Final n | Mean (min) | 95% CI lower | 95% CI upper | Half-width (min) | β (min) | Target met |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---|
| Registration | 30 | 30 | 198 | 0.369 | 0.346 | 0.392 | 0.023 | 3.5 | Yes |
| Emissions | 30 | 171 | 198 | 37.591 | 34.867 | 40.316 | 2.724 | 3.5 | Yes |
| Brake/suspension | 30 | 30 | 198 | 3.826 | 3.450 | 4.203 | 0.376 | 3.5 | Yes |
| Adjustment bay | 30 | 100 | 198 | 26.395 | 22.980 | 29.810 | 3.415 | 3.5 | Yes |

The four metrics share one 30-run pilot (seeds 70000–70029). C3 estimates
`max(n, ceil(n × (h / β)²))` from sample size `n` and t half-width `h`.
The largest pilot projection first took the shared sample to 171 runs.
Adjustment still exceeded the target, so an additional batch took it to
198. Final seeds were 70000–70197, including the original pilot once.
All four observed half-widths met the target. C2 requires at least two
finite observations for this analysis, and a constant sample has zero
observed half-width. The model's zero-delay convention when a station
has no visits is retained. These are per-queue nominal intervals.
Adaptive stopping does not guarantee exact coverage, and the four
intervals have no simultaneous-coverage adjustment.

From the repository root with pinned dependencies installed, choose a
fresh output directory.

```bash
MPLBACKEND=Agg python -m scripts.run_baseline_queue_precision /tmp/project17-queue-rerun \
  --model-commit b6d4fd0 --runner-commit 77258e3 \
  --beta 3.5 --pilot-n 30 --max-n 800 --base-seed 70000
```

The [saved results](results/baseline_queue_precision/) include the
raw replications, pilot plan, interval CSV, figure and exact configuration
and seed record. The [notebook](notebooks/project_foundation.ipynb)
displays the same values and the full checked-out SimPy source.

## Integration

- `simulation.config.SimulationConfig` holds baseline distribution parameters in minutes, resource capacities, and failure probabilities. Use `dataclasses.replace` to derive scenario inputs from the baseline. Arrivals stop at `arrival_window_minutes` (8 hours by default); vehicles already in the system keep draining afterwards. `min_service_duration` floors every sampled service time (default 0.1 minutes).
- `run_simulation(config, seed) -> SimulationResult` is implemented in `simulation/model.py`. Stations are named `"registration"`, `"emissions"`, `"brake_suspension"`, and `"adjustment"`. `SimulationEvent.event_type` is one of: `arrival`, `queue_enter`, `service_start`, `service_end`, `test_pass`, `test_fail_first`, `test_fail_retest`, `departure`, `rejected`.
- `SimulationResult.metrics` keys: `vehicles_arrived`, `vehicles_passed_direct`, `vehicles_passed_retest`, `vehicles_rejected`, `rejection_rate`, `avg_time_in_system(_passed_direct|_passed_retest|_rejected)`, `avg_number_in_system`, `simulation_duration_minutes`, and per station (`registration`/`emissions`/`brake_suspension`/`adjustment`): `avg_delay_<station>`, `avg_queue_length_<station>`, `utilization_<station>`.
- Ceren's replication module can call the model with distinct seeds and pass these run-level metrics to the confidence interval, required replication, and campaign analysis modules.
- Ceren's event logger / animation controller can replay the `events` tuple directly (it is already in nondecreasing time order) to drive frame state for İrem's Matplotlib visual interface — no additional transformation of station/event names should be needed.
- `tests/test_model.py` covers determinism, vehicle conservation, forced pass/fail routing through the re-test loop, registration FCFS order and capacity enforcement, and the arrival-window/drain behavior. Run with `python -m pytest`.
- `simulation.event_graph.save_event_graph()` renders a manually specified Event Graph in Schruben notation. Arrival guards reject candidate times at or after closing, and the measurement ends at the later of closing and the final exit. The notebook's "Event graph" section passes an output path in the runtime's generated-output directory and displays the result.
- `simulation.single_run` rebuilds Q(t)/B(t)/N(t) directly from `SimulationResult.events` and cross-checks them (plus per-group time-in-system and vehicle counts) against `SimulationResult.metrics`. `validate_against_metrics(config, result)` returns an empty dict when the model's internal bookkeeping and its event log agree within the default absolute tolerance of `1e-6` — verified in `tests/test_single_run.py` across five seeds. `plot_overview(result)` draws the full B(t)/Q(t)/N(t) grid for one replication.
- `simulation.emissions_lane_experiment` (I5) and `simulation.mechanic_experiment` (I6) run the project's two capacity factors through C1 and compare scenarios with C5 — see [Emissions-lane and second-mechanic experiments](#emissions-lane-and-second-mechanic-experiments-i5i6) below.
- `simulation.animation_renderer` (I7) and `simulation.dashboard` (I8) render one `AnimationSnapshot` as a 2D station view and an info panel; `simulation.visual_preview` wires them into a Colab-safe `FuncAnimation` — see [2D visual frontend and dashboard](#2d-visual-frontend-and-dashboard-i7i8) below.

## Responsibilities

| Owner | Responsibilities |
|---|---|
| İrem | Core SimPy model, vehicle routing, resources, performance measurements, experiment factors, and visual animation interface |
| Ceren | Statistical replications, confidence intervals, required replication calculations, campaign analysis, event logging, animation backend/controller, and related tests |
| Both | Verification, validation, integration, reporting, and presentation |

## Replications and confidence intervals (C1/C2)

- `replicate(config, n, base_seed=1000) -> pandas.DataFrame` runs the model
  `n` times. Its columns are `replication` (starting at 1), `seed` (starting
  at `base_seed`), and all metrics returned by the model under their original
  names. Use a positive integer for `n` and a nonnegative integer for `base_seed`.
- `confidence_interval(values, conf=0.95) -> ConfidenceInterval` accepts a
  one-dimensional Pandas Series or numeric array of independent run-level
  observations. The named tuple contains `mean`, `lower`, `upper`,
  `half_width`, and `n` (the sample count after omitting missing values).
  The two-sided interval uses Student's t with `n - 1` degrees of freedom
  and standard error `sample_std / sqrt(n)`. It requires at least two finite
  observations after dropping missing values. Constant samples yield equal
  bounds. Exact t coverage assumes independent normal observations. With
  nonnormal observations, coverage depends on how well the sample mean is
  approximated by a normal distribution.

### I5 integration example

The full I5 module — `simulation.emissions_lane_experiment` — wraps this same
pattern in a tested, reusable function with scenario comparisons and plots;
see [I5/I6 experiments](#emissions-lane-and-second-mechanic-experiments-i5i6)
below. This minimal snippet shows the underlying C1/C2 calls directly.

Run the example from the repository root or in a Colab cell after installing
the dependencies. It produces one interval per scenario for the selected metric.

```python
from dataclasses import replace

import pandas as pd

from simulation import SimulationConfig
from simulation.confidence_intervals import confidence_interval
from simulation.replications import replicate

baseline = SimulationConfig()
rows = []
for lanes in (1, 2, 3):
    config = replace(baseline, emissions_lanes=lanes)
    runs = replicate(config, n=30, base_seed=1000 + 30 * (lanes - 1))
    interval = confidence_interval(runs["avg_delay_emissions"], conf=0.95)
    rows.append({"emissions_lanes": lanes, **interval._asdict()})

comparison = pd.DataFrame(rows)
print(comparison)
```

To summarize another metric, select `avg_queue_length_emissions`,
`utilization_emissions`, `avg_time_in_system`, or `rejection_rate`
from the replication table. The example uses disjoint seed ranges across
scenarios and reports intervals for individual scenario means.

The model measures time-weighted queue lengths, utilization, and average
system occupancy from opening to the later of closing and the final vehicle
exit. Previous versions could extend that period to a scheduled arrival
after closing. Rerun historical analysis that used those time-weighted
metrics to apply the corrected observation period.

## Required replications (C3)

`required_replications(config, metric_name, beta, *, conf=0.95,
pilot_replications=10, max_replications=1000, base_seed=1000)` estimates the
number of independent simulation runs needed to reach an absolute confidence
interval half-width of at most `beta`. Choose `beta` in the units of the
metric. Different metrics and scenarios can require different run counts.
Every run must provide a finite observation for the selected metric.

For a sample of size *n* with sample standard deviation *s*, C2 gives a
half-width *h* = *t* × *s* / √*n*, where *t* is the two-sided critical value
with *n* − 1 degrees of freedom at the chosen confidence level. Holding
the pilot variance and critical value fixed gives the planning estimate
max(*n*, ⌈*n* × (*h* / *beta*)²⌉). The critical value generally decreases
as sample size increases, but the observed variance can change in either
direction. C3 runs only the additional replications needed for the estimate,
up to the limit, then recalculates the interval from all completed runs.
If necessary, it projects again using the updated interval. A zero-variance
pilot has an observed half-width of zero and stops at the pilot count.

The result includes the original pilot interval and estimate, the final
sample count, mean, sample standard deviation, interval bounds and half-width,
and `precision_target_met`. If the limit is reached without meeting the
target, the flag is false. The `replication_results` DataFrame retains all
original C1 metrics and metadata. Its first `pilot_replications` rows are
the pilot runs, and subsequent rows continue the replication numbers and
seeds without overlap. The initial estimate can exceed the execution limit.

### Colab example

Run this in a new cell after the notebook's repository and dependency setup
cells. The half-width of **3 minutes** and the **30-run cap** are illustrative
settings for a quick demonstration.

```python
from simulation import SimulationConfig
from simulation.required_replications import required_replications

config = SimulationConfig()
for metric in ("avg_delay_emissions", "avg_time_in_system"):
    result = required_replications(config, metric, beta=3.0, max_replications=30)
    print(metric)
    print(result.replication_results.loc[: result.pilot_replications - 1, [
        "replication", "seed", metric
    ]].to_string(index=False))
    print(f"Pilot half-width: {result.pilot_interval.half_width:.3f} min")
    print(f"Estimated runs: {result.estimated_required_replications}")
    print(f"Actual runs: {result.actual_replications}")
    print(f"95% CI: [{result.confidence_interval_lower:.3f}, "
          f"{result.confidence_interval_upper:.3f}] min")
    print(f"Final half-width: {result.achieved_half_width:.3f} min")
    print(f"Target met: {result.precision_target_met}")
```

The two metric summaries use the same seed range on purpose for this example.
Within each summary, individual runs use distinct seeds. The t interval
estimates the mean of independent observations, with exact fixed-sample
coverage under normality and approximate coverage when a normal
approximation is adequate. Repeated width checks make the stopping count
data-dependent, so the nominal 95% interval does not guarantee exact 95%
coverage for this sequential procedure. A zero-variance pilot can also miss
rare variation.

## Pre-inspection campaign (C4)

`run_campaign_analysis(config, n=30, *, baseline_seed=1000,
campaign_seed=None, conf=0.95)` compares two configurations built from the
same supplied `SimulationConfig`. The baseline uses first-attempt failure
probabilities of 0.15 for emissions and 0.10 for brake/suspension. The campaign
uses 0.075 and 0.05, respectively. Re-test failure remains 0.20 for both.

- `replications` has one row per run, with `scenario`, `replication`, `seed`
  and the original model metrics.
- `summary` has one row per scenario and metric with the sample mean, sample
  count, and Student's t interval (`lower`, `upper`, `half_width`).
- `comparison` has one row per metric with both means, `absolute_change`
  (campaign minus baseline, in the metric's original units),
  `percentage_change` (100 × change / baseline mean, missing for a zero
  baseline), and the independent-sample Welch interval for the difference
  (`difference_ci_lower`, `difference_ci_upper`). For proportions, a change
  of −0.02 is −2 percentage points. The relative percentage change is separate.

Wait metrics average station visits, including re-tests where applicable.
Queue lengths, utilization and occupancy are time-weighted through closing
or the final exit, whichever is later. Vehicle counts are per run.
`vehicles_arrived` counts admitted vehicles and, because admitted vehicles
finish, also gives total processed vehicles. Direct passes, re-test passes
and rejections are reported separately. The model does not report vehicles
turned away before admission or first-attempt failure counts as replication
metrics. Outcome-specific duration averages and station waits use the
model's zero when the corresponding group or station has no observations.
The corresponding C4 means therefore include those zeros.

Each scenario uses its root seed plus the run offset. By default the
campaign root is `baseline_seed + n`. Explicit seed ranges must be disjoint.
The model draws arrivals, service times and test outcomes from a shared RNG
stream within a run. Using the same seed for two scenarios would not
guarantee matched random inputs, so C4 uses independent samples.

Welch's standard error is √(s²_baseline/n_baseline + s²_campaign/n_campaign)
with Welch–Satterthwaite degrees of freedom. If both sample variances are
zero, the estimated interval has zero width. Small samples can miss rare
variation, and an interval containing zero does not establish a statistically
clear difference at the stated level. The intervals are per metric, without
a multiple-comparison adjustment. The 30-run default demonstrates the
workflow. Use C3 with a justified half-width target in the metric's units
to assess scenario-mean precision. The precision of the difference also
depends on variance in both scenarios.

### Colab campaign example

Run this after the repository and dependency setup cells. The result is
illustrative. Each plot has one metric and shows scenario-mean intervals.

```python
from IPython.display import display

from simulation import SimulationConfig
from simulation.campaign_analysis import plot_campaign_metric, run_campaign_analysis

result = run_campaign_analysis(SimulationConfig(), n=30, conf=0.95)
display(result.summary.round(3))
display(result.comparison.round(3))

for metric in ("avg_time_in_system", "avg_delay_emissions"):
    display(plot_campaign_metric(result, metric))

# Optional CSV export in the notebook's working directory.
# result.comparison.to_csv("campaign_comparison.csv", index=False)
```

## Shared statistical analysis (C5)

`simulation.analysis` turns existing C1 replication results into numeric
tables for reporting, plotting, and CSV export. C4 uses the same Welch
calculation and scenario-mean plot.

| Function | Result |
|---|---|
| `replication_table(data)` | Copy of a labeled DataFrame, or a combined table from a mapping of scenario names to unlabeled C1 DataFrames |
| `summarize_scenarios(data, *, metrics=None, conf=0.95)` | One row per scenario and metric with `n`, `mean`, `sample_std`, `ci_lower`, `ci_upper`, `ci_half_width`, `confidence_level` and `unit` |
| `compare_scenarios(data, baseline, *, metrics=None, conf=0.95)` | One row per alternative and metric with `baseline_scenario`, `alternative_scenario`, `baseline_mean`, `alternative_mean`, `difference`, `percent_change`, `difference_ci_lower`, `difference_ci_upper`, `confidence_level` and `unit` |
| `format_table(table, decimals=3)` | Display copy with readable column headers, rounded cells and rate formatting |
| `prepare_plot_data(table, metric)` | Rows for one metric with a shared unit and confidence level |
| `plot_scenario_means(summary, metric, *, colors=None)` | Matplotlib figure with scenario means and their t intervals |
| `plot_scenario_differences(comparison, metric)` | Matplotlib figure with zero reference and Welch difference intervals |
| `export_analysis_csv(output_dir, replications, summary, comparison)` | Paths to `replication_results.csv`, `scenario_summary.csv` and `scenario_comparison.csv` |

Replication tables begin with `scenario`, `replication` and `seed`, followed
by original metric columns. Summary and comparison tables use `metric` for
the original name. Time and delay are minutes. Queue lengths and occupancy
are time-weighted numbers of vehicles. Outcome counts are vehicles per run.
Rejection rate and resource utilization are proportions. Unknown metrics
keep a missing unit and relative percentage change.

Differences are **alternative minus baseline**. Raw proportions remain on
the 0–1 scale. A difference of 0.02 corresponds to 2 percentage points.
Relative percent change is 100 × difference / baseline mean and is undefined
when the baseline is zero. Use `format_table` for display and the numeric
tables for analysis and export. CSV export uses UTF-8, creates the output
directory and refuses to overwrite existing files. Use a fresh directory
for each export. With Pandas, use `float_precision="round_trip"` when reading
CSV to preserve floating-point precision.

### Colab analysis examples

Run these cells after the repository and dependency setup. The small runs
demonstrate the workflow.

```python
from IPython.display import display

from simulation import SimulationConfig
from simulation.analysis import (
    compare_scenarios,
    export_analysis_csv,
    format_table,
    plot_scenario_differences,
    plot_scenario_means,
    replication_table,
    summarize_scenarios,
)
from simulation.campaign_analysis import run_campaign_analysis

config = SimulationConfig()
campaign = run_campaign_analysis(config, n=6)
runs = replication_table(campaign.replications)
summary = summarize_scenarios(runs)
comparison = compare_scenarios(runs, baseline="baseline")

for table in (runs, summary, comparison):
    print(table.columns.tolist())

metric = "avg_time_in_system"
display(format_table(summary.query("metric == @metric")))
display(format_table(comparison.query("metric == @metric")))
display(plot_scenario_means(summary, metric))
display(plot_scenario_differences(comparison, metric))

# Optional export. Choose a fresh directory for each result set.
# export_analysis_csv("outputs/c5-campaign-demo", runs, summary, comparison)
```

For I5 or the second-mechanic experiment, pass İrem's existing C1 tables
with a label for each configuration. This generic example labels three
independent batches from the same configuration to demonstrate the interface.

```python
from simulation.replications import replicate

labeled_runs = replication_table({
    "reference": replicate(config, n=4, base_seed=2000),
    "batch_a": replicate(config, n=4, base_seed=2010),
    "batch_b": replicate(config, n=4, base_seed=2020),
})
selected = ["avg_delay_emissions", "rejection_rate"]
batch_summary = summarize_scenarios(labeled_runs, metrics=selected)
batch_comparison = compare_scenarios(labeled_runs, "reference", metrics=selected)
display(format_table(batch_summary))
display(format_table(batch_comparison))
```

Each scenario and selected metric needs at least two finite numeric values.
Missing or invalid observations raise an error naming the scenario and metric.
Select a common subset with `metrics` when inputs report different columns.
Model-reported zeros are preserved, including zeros used when a subgroup
has no observations. Constant samples yield zero-width mean intervals.

Within each scenario, replication IDs and seeds must be unique. Welch
comparisons require disjoint seeds for each baseline–alternative pair. The
caller is responsible for independent sampling. Matching seeds do not
establish pairing. Student t intervals assume independent observations and
depend on normality or an adequate approximation for the mean. A difference
interval containing zero does not establish a clear difference at the stated
level. Intervals have no multiple-comparison adjustment. Small examples do
not establish adequate precision for final conclusions.

## Emissions-lane and second-mechanic experiments (I5/I6)

Project 17 lists the number of emissions lanes and adding a second mechanic
to the adjustment bay as factors to experiment with. `simulation.emissions_lane_experiment`
and `simulation.mechanic_experiment` run each configuration through C1,
then compare scenarios with C5's `summarize_scenarios`/`compare_scenarios`
exactly as the C1–C5 example above does for a hand-labeled batch.

| Function | Scenarios | Baseline | Default metrics |
|---|---|---|---|
| `run_lane_experiment(config, n, *, base_seed=1000, conf=0.95, metrics=DEFAULT_METRICS)` | `emissions_lanes` 1, 2, 3 | 2 lanes (project default) | `avg_delay_emissions`, `avg_queue_length_emissions`, `utilization_emissions`, `avg_time_in_system`, `rejection_rate` |
| `run_mechanic_experiment(config, n, *, base_seed=1000, conf=0.95, metrics=DEFAULT_METRICS)` | `mechanics` 1, 2 | 1 mechanic (project default) | `avg_delay_adjustment`, `avg_queue_length_adjustment`, `utilization_adjustment`, `avg_time_in_system`, `rejection_rate` |

Each returns a `LaneExperimentResult`/`MechanicExperimentResult` with
`replications`, `summary`, and `comparison` DataFrames — the same schema C4
and C5 use, so `format_table`, `export_analysis_csv`, and the C5 plot
functions all work on them directly. `plot_lane_metric`/`plot_mechanic_metric`
and `plot_lane_difference`/`plot_mechanic_difference` wrap `plot_scenario_means`/
`plot_scenario_differences` with the scenarios ordered by capacity (not
alphabetically). Pass `metrics=None` for every model metric instead of the
capacity-focused default.

Every scenario's seed block is `base_seed + index * n` (index following
`LANE_COUNTS`/`MECHANIC_COUNTS` order), so samples are independent the same
way C4's baseline and campaign are. The reproduction command above recreates
the original equal-sized experiments. Its one-lane extension adds 52
independent runs to the historical 68, reaching a half-width of 8.93 minutes
against the team-selected 10-minute target. The 2- and 3-lane scenarios each
retain 68 runs. The comparison uses Welch intervals for unequal sample sizes.
See the [I5/I6 report](docs/irem-lane-mechanic-experiments.md) and
[expanded I5 artifacts](results/irem_experiments/lane_experiment_expanded/).

The capacity scenarios hold failure probabilities fixed. Observed changes in
rejection rate are exploratory and do not establish that capacity changes
test outcomes. The campaign varies the first-attempt failure probabilities.

## Vehicle event logs and C7 interface (C6)

C6 consumes the events already emitted by the SimPy model. Each
`SimulationEvent` contains `time_minutes`, `vehicle_id`, `event_type` and
an optional `station`. The four station values are `registration`,
`emissions`, `brake_suspension` and `adjustment`.

| Event | Meaning |
|---|---|
| `arrival` | A vehicle enters the system |
| `queue_enter` | It joins the named station's queue |
| `service_start` | Service begins at that station |
| `service_end` | Service finishes at that station |
| `test_pass` | The emissions or brake/suspension test passed |
| `test_fail_first` | Its first attempt failed and it proceeds to adjustment |
| `test_fail_retest` | Its second attempt at the same test failed |
| `departure` | The vehicle exits after passing both tests |
| `rejected` | The vehicle exits after a failed re-test |

| Function | Output or behavior |
|---|---|
| `validate_events(events, *, complete=True)` | An `EventValidation` with `valid`, `errors` and `warnings` for one run in its supplied order |
| `chronological_events(events)` | Tuple of original events for one run, with ties in input order. Rejects invalid record fields. |
| `group_events_by_vehicle(events)` | Single-run mapping from vehicle ID to chronological event tuple |
| `vehicle_timeline(events, vehicle_id)` | One vehicle's chronological tuple, empty when absent |
| `events_to_frame(events, *, run_id=None)` | One run's table with `run_id`, `event_order`, `time_minutes`, `vehicle_id`, `event_type`, and `station` |
| `combine_event_runs(runs)` | Stacks a mapping of nonempty string run IDs to event streams in mapping order |
| `filter_vehicle_events(frame, vehicle_id, *, run_id=None)` | Matching rows in table order. Supply a run ID for a multi-run table. |
| `export_events_csv(frame, path)` | UTF-8 CSV at the given path. Raises `FileExistsError` if the file already exists. |

For C7, validate the original single-run stream, then consume
`chronological_events(result.events)`. Apply tied events in their order of
appearance. DataFrames encode this as one-based, run-local `event_order`.
Vehicle IDs start again in each run, so use `(run_id, vehicle_id)` across
combined data. Validation checks field values, input chronology, entry and
exit, service order, re-test routing and rejection. A missing station on a
station event is a warning, and the station stays missing. A valid prefix
with no exit gives a warning if you request `complete=False`. Route
contradictions and missing exits in complete runs are errors.

The stream identifies station types but contains no physical server IDs
or coordinates. C7 can replay station-level queues and service transitions.
Use `result.metrics["simulation_duration_minutes"]` when playback should
include the idle period up to closing. If the visual interface later needs
actual lane or mechanic assignments, the smallest model extension would
be an optional server ID on `service_start` and `service_end`, populated
from the specific assignment made by the model.

### Colab event log example

Run this after the repository and dependency setup cells.

```python
from IPython.display import display

from simulation import SimulationConfig, run_simulation
from simulation.event_logging import (
    chronological_events,
    events_to_frame,
    export_events_csv,
    filter_vehicle_events,
    validate_events,
    vehicle_timeline,
)

result = run_simulation(SimulationConfig(), seed=42)
report = validate_events(result.events)
if not report.valid:
    raise ValueError(report.errors)
if report.warnings:
    print(report.warnings)

ordered = chronological_events(result.events)  # C7's single-run input
frame = events_to_frame(ordered, run_id="colab-demo")
display(frame.head())
if ordered:
    vehicle_id = ordered[0].vehicle_id
    history = vehicle_timeline(ordered, vehicle_id)
    display(filter_vehicle_events(frame, vehicle_id))
    print(f"Vehicle {vehicle_id}: {len(history)} events")

# Optional CSV export. Choose a fresh filename in an existing directory.
# export_events_csv(frame, "vehicle_events.csv")
```

When reloading CSV with Pandas, set `float_precision="round_trip"` and set
`run_id`, `station` and `event_type` to string dtype. Use
`keep_default_na=False` with `na_values={"run_id": [""], "station": [""]}`
to recover missing fields while preserving IDs such as `001` and `NA`.

## Animation controller and renderer handoff (C7)

`simulation.animation_controller` replays one run's C6 event records as
immutable snapshots. It has no renderer or wall-clock timer. İrem's visual
frontend can call it from a Matplotlib frame callback and use the snapshot
to update its artists.

| Operation | Behavior |
|---|---|
| `AnimationController(source, *, end_time=None, speed=1.0)` | Accepts a `SimulationResult` or a complete single-run event iterable. Orders and validates records through C6. |
| `controller.events`, `controller.end_time` | Ordered records and observation horizon in minutes. A result supplies the full run duration. An event iterable defaults to its last timestamp, or zero when empty. |
| `controller.snapshot()` | Returns the current immutable `AnimationSnapshot`. |
| `controller.seek(simulation_time)` | Returns state at any time from zero through the horizon. Backward seeks rebuild state from the start. |
| `controller.advance_to_next_event()` | Applies the next group of events at a distinct timestamp. Returns `None` after the last event. |
| `controller.reset()` | Reconstructs the time-zero snapshot and retains the playback speed. |
| `controller.speed` | Positive playback multiplier. At 1×, one playback second represents one simulation minute. |
| `controller.time_for_frame(frame_index, fps)` | Returns `frame_index / fps × speed` in simulation minutes, clamped to the horizon. Frame indices start at zero. |
| `controller.playback_seconds_for_time(simulation_time)` | Returns the elapsed playback seconds for a simulation time at the current speed. |

A snapshot at time `t` includes **all** events with timestamps at or before
`t`. Tied events run in recorded order and are shown as one combined state.
`event_index` is the number of events already applied. A time-zero snapshot
includes events logged at zero.

- `snapshot.simulation_time` is the requested time in minutes.
- `snapshot.vehicles[vehicle_id]` contains `status`, `station`,
  `pending_retest_station`, `failed_stations` and the derived
  `is_retesting` flag. Vehicles remain listed after exiting so a renderer
  can choose how to show outcomes. Use `status` to identify exited vehicles.
- `snapshot.stations[station]` contains `queued` and `busy` counts for
  each of the four station types.
- `vehicles_in_system` counts admitted vehicles that have yet to exit.
  `completed_count` counts all exits. `rejected_count` is its rejected
  subset, so the pass count is their difference.

`arrival` sets the vehicle to `arrived`. Queue entry sets `queued` and
increments the queue. Service start decrements the queue, increments
busy, and sets `in_service`. Service end decrements busy and sets
`service_ended`. A first failure sets `adjustment_required` and stores
the pending test until it passes (`test_passed`) or fails its re-test
(`retest_failed`). A vehicle queued or in service back at that pending
station has `is_retesting=True`. A final `departure` or `rejected`
event sets `departed` or `rejected` and updates exit counts. If several
of these transitions share a timestamp, the vehicle's snapshot shows
the last state at that timestamp.

Counts reflect logged station-level service and waiting. Events do not
contain individual lane or mechanic IDs, coordinates, or motion paths.
The controller rejects station-scoped events with missing stations because
it cannot reliably attribute their state. See the C6 section for the
optional model extension that would support actual server assignments.

### Colab animation preview

Run after the repository and dependency setup cells. The count preview
uses a short real run and covers time zero, **every distinct event
timestamp**, and the run horizon. Each frame stays on screen for the same
interval regardless of the simulated gap. This event-stepped diagnostic
does not use the playback speed setting. For long runs, HTML size grows
with the number of distinct event times. Matplotlib warns and drops frames
if its `animation.embed_limit` is exceeded. Use a short run for this HTML
preview or adjust that limit explicitly.

```python
from IPython.display import HTML, display
from matplotlib import pyplot as plt

from simulation import SimulationConfig, run_simulation
from simulation.animation_controller import AnimationController
from simulation.animation_preview import diagnostic_animation
from simulation.event_logging import chronological_events, validate_events

result = run_simulation(SimulationConfig(arrival_window_minutes=12), seed=42)
report = validate_events(result.events)
if report.errors or report.warnings:
    raise ValueError((report.errors, report.warnings))

events = chronological_events(result.events)
controller = AnimationController(
    events, end_time=result.metrics["simulation_duration_minutes"]
)
for time in (0, controller.end_time / 2, controller.end_time):
    state = controller.seek(time)
    print(state.simulation_time, state.vehicles_in_system, state.completed_count)

preview = diagnostic_animation(controller)
html = preview.to_jshtml()
plt.close(plt.gcf())
display(HTML(html))
```

İrem can connect the frontend by creating one controller per run and
replacing the preview's count renderer. A fixed-rate Matplotlib callback
can use the frame mapping below. Fixed-rate sampling shows the state
through the frame's target time. Use distinct event timestamps as in the
diagnostic preview if every logged time must get a frame.

```python
# Define render_snapshot(state) in the visual frontend to update its artists.
# Return the modified artists from render_snapshot when using blitting.
controller = AnimationController(result, speed=2.0)

def update_frame(frame_index):
    state = controller.seek(controller.time_for_frame(frame_index, fps=12))
    return render_snapshot(state)
```

## 2D visual frontend and dashboard (I7/I8)

`simulation.animation_renderer` and `simulation.dashboard` are İrem's
`render_snapshot(state)` for the handoff above: a full 2D station view and
an information panel, both driven by the same C7 `AnimationSnapshot`.
`simulation.visual_preview.vehicle_animation` wires them into one
`FuncAnimation` the same way `animation_preview.diagnostic_animation` does,
so it is a drop-in replacement with a richer picture instead of text counts.

| Function | Behavior |
|---|---|
| `animation_renderer.build_layout(config) -> RenderLayout` | Captures each station's capacity (from `config`) once; reuse the same `RenderLayout` across every frame of one run. |
| `animation_renderer.render_snapshot(ax, snapshot, layout)` | Clears `ax` and redraws all four station zones (dashed box, capacity label, one outlined slot per server) plus one marker per vehicle, placed by its *actual* logged `station`/`status` — not aggregate counts. Queued markers fill a FCFS-ordered strip (vehicle IDs ascending, which is arrival order); past 10 shown, the rest collapse to a "+N more" label. Service markers fill one numbered slot each. A vehicle with `is_retesting=True` is drawn in orange instead of blue, so the re-test loop through adjustment is visibly distinguishable from a first attempt. |
| `dashboard.render_dashboard(ax, snapshot, layout)` | Clears its own `ax` and redraws the clock, `On site`/`Passed`/`Rejected` counts, one queue-length + occupancy bar per station (`busy/capacity`, as a percentage), and a drawn row of Restart/Play-Pause/Step control buttons (plain ASCII labels — a visual design only; see below). |
| `visual_preview.vehicle_animation(controller, config, *, interval_ms=200) -> FuncAnimation` | Builds a two-panel figure (station view + dashboard) and returns an animation over the same frame policy as the C7 diagnostic: time zero, every distinct event timestamp, and `end_time`. |

Layout positions mirror `simulation/event_graph.py`'s station placement
(registration top, emissions upper-middle, brake_suspension lower-middle,
adjustment off to the side) so the static event graph and this animation
read as the same mental model of the facility. A vehicle with status
`service_ended` is never actually observable in a snapshot — the model
always logs the next event (a routing decision or the next station's
`queue_enter`) at the identical timestamp — so the renderer does not need
a case for it.

The dashboard's control buttons are drawn, not wired up — in the HTML
export the player's own native controls (play, pause, scrub) supply the
actual interactivity, so no custom widgets or JavaScript are needed and the
figure stays Colab-safe. Button labels are plain ASCII (`|< Restart`,
`> Play / Pause`, `>| Step`) specifically so they never render as
missing-glyph boxes — Matplotlib's default font has no icon glyphs for
play/pause/restart symbols, which is why a first draft using them (⏮⏯⏭)
had to be replaced.

### Colab visual frontend example

Run after the repository, dependency, and baseline-config setup cells.
`emissions_lanes=1` makes the station visibly congested for the demo; pass
the *same* config object to both `run_simulation` and `vehicle_animation`
so the layout's capacity labels match what actually ran.

```python
from dataclasses import replace

from IPython.display import HTML
from matplotlib import pyplot as plt

from simulation.animation_controller import AnimationController
from simulation.visual_preview import vehicle_animation

visual_config = replace(config, arrival_window_minutes=60, emissions_lanes=1)
visual_run = run_simulation(visual_config, seed=42)
controller = AnimationController(visual_run)

animation = vehicle_animation(controller, visual_config, interval_ms=250)
html = animation.to_jshtml()
plt.close(plt.gcf())
display(HTML(html))
```

For long runs, HTML size grows with the number of distinct event times, the
same `animation.embed_limit` caveat as the C7 diagnostic applies, and a
shorter `arrival_window_minutes` keeps the export small for a quick demo.
