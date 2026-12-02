# SENG 331 Project 17 · Final report

**Periodic Vehicle Inspection Station with Re-Test Loop**
Team: Ceren and İrem.

This report synthesizes both teammates' work into one narrative: the model,
its verification, and all three experiments. It summarizes and links out to
two detailed sub-reports that retain full methodology, derivations, and
reproduction records:

- [Ceren's methodology and results](ceren-methodology-and-results.md) — C1–C8
  (statistics, event logging, animation backend) and the pre-inspection
  campaign experiment.
- [İrem's lane/mechanic experiments](irem-lane-mechanic-experiments.md) — I5/I6
  (emissions-lane and second-mechanic capacity experiments).

Code: [`simulation/`](../simulation/). Tests: [`tests/`](../tests/) (219
passing). Notebook: [`notebooks/project_foundation.ipynb`](../notebooks/project_foundation.ipynb).

## 1. Problem and model

Vehicles arrive for inspection, pass through registration, then two tests
(emissions, brake/suspension) in sequence. A first failure at either test
sends the vehicle to a shared adjustment bay and back to the *same* test's
queue. A second failure at the same test (after adjustment) rejects the
vehicle. [`simulation/model.py`](../simulation/model.py) implements this in
SimPy; [`simulation/config.py`](../simulation/config.py) holds every input.

| Input | Baseline value |
|---|---|
| Interarrival time | Exponential, mean 4 min |
| Registration service | Triangular, min 2, mode 3, max 5 min |
| Emissions service | Normal, mean 8, sd 1.5 min |
| Brake/suspension service | Uniform, 6–10 min |
| Adjustment service | Exponential, mean 15 min |
| Capacities (registration, emissions, brake/suspension, adjustment) | 2, 2, 2, 1 |
| First-attempt failure probability (emissions, brake/suspension) | 0.15, 0.10 |
| Re-test failure probability (either station) | 0.20 |
| Arrival window / minimum service duration | 480 min / 0.1 min |

Arrivals are admitted strictly before the 480-minute closing time; vehicles
already admitted keep draining until they exit. The observation horizon is
the later of closing and the final exit — `T = max(T_close, T_last_exit)` —
so an empty run still ends at `T_close` and no scheduled-but-unused arrival
stretches the measurement period. Every time-weighted metric (queue
lengths, utilization, average occupancy) integrates over this same `T`.

### Event graph (I3)

[`simulation/event_graph.py`](../simulation/event_graph.py) draws the
manually specified [Event Graph](../event_graph.png) in Schruben notation.
Solid arrows schedule unconditionally. Dashed arrows state their conditions
and nonzero delays. A service start takes the first vehicle in the FCFS
queue. Both initial and subsequent arrivals are scheduled only if their
candidate time is strictly before closing. The close-arrivals event leaves
the inspection and re-test paths active for admitted vehicles. The
observation period ends at the later of closing and the last exit. The
legend distinguishes the emissions and brake first-pass probabilities and
states the 0.20 re-test failure probability.

## 2. Verification and validation

| Check | Evidence |
|---|---|
| Full test suite | **219 passed**, no failures, in this environment with the pinned requirements (`python -m pytest`). |
| Model-level (I1/I2) | `tests/test_model.py`: determinism under a fixed seed, vehicle-count conservation, forced-probability edge cases (certain pass, certain reject, certain-first-fail-then-pass), registration FCFS ordering and single-capacity nonoverlap, arrival-window admission cutoff with correct drain. |
| Single-run self-consistency (I4) | `simulation/single_run.py`'s `validate_against_metrics` independently rebuilds every time-weighted average and vehicle-group count from the raw event log and compares it against what the model tracked internally — verified within the default absolute tolerance of **1e-6 across five seeds** (`tests/test_single_run.py`). |
| Event log validity (C6) | `simulation/event_logging.py`'s `validate_events` checks chronology, station-visit order, first-failure→adjustment→same-station-retest routing, and terminal events (departure/rejected). Used as a precondition by the animation controller and in the integration tests. |
| Cross-module integration | [`tests/test_project_integration.py`](../tests/test_project_integration.py): a seeded single run matches its own replication row; C3 pilot/final intervals cross-check against C2/C4/C5 Welch fields; CSV exports round-trip exactly; event/animation playback matches reconstructed queue and busy counts at the times queried by the integration test. |
| Capacity-experiment correctness (I5/I6) | `tests/test_emissions_lane_experiment.py` and `tests/test_mechanic_experiment.py`: only the intended config field changes per scenario, seed blocks are disjoint, the correct baseline is used, and — with a congested configuration — more capacity measurably lowers delay and utilization in the expected direction. |
| Visual frontend (I7/I8) | `tests/test_animation_renderer.py` and `tests/test_dashboard.py`: station capacities match `SimulationConfig`, vehicles render at their actual logged station/status, a re-testing vehicle is visually distinguished, queue overflow collapses to a count instead of unbounded markers, and every frame fully replaces the previous one (no stale artists). |

These are software-verification checks — internal consistency, invariants,
and seeded reproducibility — not empirical validation against a real
inspection station. No real-world data was available to calibrate or
validate the input distributions and failure probabilities; they are the
project's stated assumptions.

## 3. Statistical methodology (C1–C5)

- **C1 — Replication** (`simulation/replications.py`): `replicate(config, n,
  base_seed)` runs `n` independent replications with seeds `base_seed + i`,
  returning one row per run with every model metric.
- **C2 — Confidence intervals** (`simulation/confidence_intervals.py`):
  two-sided Student t intervals, $\bar x \pm t_{1-\alpha/2,\,n-1}\, s/\sqrt n$,
  for independent run-level observations.
- **C3 — Required replications** (`simulation/required_replications.py`):
  projects the run count needed for a target half-width $\beta$ from a
  pilot sample, holding observed variance and the t critical value fixed:
  $\max(n, \lceil n(h/\beta)^2\rceil)$.
- **C4/C5 — Scenario comparison** (`simulation/analysis.py`,
  `simulation/campaign_analysis.py`): independent-sample Welch intervals
  for an alternative-minus-baseline difference, with Welch–Satterthwaite
  degrees of freedom. Differences are **alternative minus baseline**; a
  change of 0.01 in a rate/utilization metric is one percentage point.

Every experiment below reuses these same five tools — the campaign (C4),
the lane experiment (I5), and the mechanic experiment (I6) only differ in
*which* `SimulationConfig` field defines their scenarios.

All intervals are pointwise at 95%, without multiple-comparison
adjustment. An interval containing zero leaves the difference inconclusive
at that level. Precision for a difference depends on both scenarios.
The historical designs fixed their final sample sizes after separate
pilots. The expanded one-lane estimate has the adaptive-sampling
qualification in §10.

### Baseline queue confidence intervals and required replications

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

The [saved results](../results/baseline_queue_precision/) include the
raw replications, pilot plan, interval CSV, figure and exact configuration
and seed record. The [notebook](../notebooks/project_foundation.ipynb)
displays the same values and the full checked-out SimPy source.

## 4. Experiment 1 — Pre-inspection campaign (C4)

**Factor:** lowering first-attempt failure probability (emissions 0.15→0.075,
brake/suspension 0.10→0.05; re-test failure unchanged at 0.20) — representing
a hypothetical pre-inspection quality program. 277 replications per scenario
(C3-planned for a 3.5-minute per-scenario / 5-minute difference target, all
met). Full methodology and all 11 reported metrics:
[Ceren's report, §"Final C4 pre-inspection campaign experiment"](ceren-methodology-and-results.md#final-c4-pre-inspection-campaign-experiment).

| Metric | Baseline | Campaign | Difference (95% CI) |
|---|---:|---:|---:|
| Avg. time in system (min) | 78.44 | 57.52 | **−20.92** [−24.54, −17.31] |
| Rejection rate (%) | 4.82 | 2.47 | −2.35 pp [−2.64, −2.07] |
| Adjustment utilization (%) | 68.64 | 37.90 | −30.75 pp [−32.99, −28.50] |

**Finding:** under the specified model assumptions, lower first-attempt
failure probabilities correspond to about 21 minutes less mean time in
the system and a 2.35 percentage-point reduction in rejection rate. The
campaign comparison changes failure probabilities, and neither capacity
comparison does.

## 5. Experiment 2 — Emissions lanes (I5)

**Factor:** `emissions_lanes` ∈ {1, 2, 3} (baseline 2). The one-lane
sample was extended from 68 to 120 runs with 52 disjoint seeds after C3
variance planning. The two- and three-lane samples remain at 68. The
respective emissions-delay half-widths are 8.93, 5.15 and 0.42 minutes,
within the team-selected 10-minute target. The [I5/I6 report](irem-lane-mechanic-experiments.md)
documents the extension and the unequal-sample Welch comparisons.

| Metric | 1 lane | 2 lanes (baseline) | 3 lanes |
|---|---:|---:|---:|
| Emissions delay (min) | 269.32 | 34.73 | 2.76 |
| Emissions utilization (%) | 98.26 | 87.12 | 62.14 |
| Emissions queue (vehicles) | 33.08 | 7.76 | 0.65 |
| Avg. time in system (min) | 337.34 | 75.96 | 61.38 |
| Rejection rate (%) | 4.88 | 4.89 | 4.66 |

**Finding:** at one lane the station remains nearly saturated. The
expanded sample puts overall time in the system at about 5.6 hours.
Moving from two to three lanes reduces time in the system by 14.58 minutes
(95% Welch interval [−22.80, −6.37]). Both rejection-rate difference
intervals include zero. See the [expanded CSVs and plots](../results/irem_experiments/lane_experiment_expanded/).

## 6. Experiment 3 — Second mechanic (I6)

**Factor:** `mechanics` ∈ {1, 2} (baseline 1). 60 replications per scenario
(C3-planned for a 10-minute target; met in both scenarios, with achieved half-widths of 9.59 and 0.54 minutes). Full table in
[İrem's report](irem-lane-mechanic-experiments.md), §"I6 — adjustment-bay mechanics".

| Metric | 1 mechanic (baseline) | 2 mechanics | Difference (95% CI) |
|---|---:|---:|---:|
| Adjustment utilization (%) | 68.62 | 36.49 | −32.13 pp [−36.65, −27.62] |
| Adjustment delay (min) | 34.85 | 1.82 | −33.03 [−42.64, −23.43] |
| Avg. time in system (min) | 82.12 | 77.76 | −4.36 [−13.29, +4.57] |

**Finding:** a second mechanic resolves the adjustment bay's own congestion
decisively (−95% delay, utilization 69%→36%), but its effect on overall
time in system is statistically inconclusive at this sample size (interval
contains zero) — only a minority of vehicles ever visit adjustment at the
default failure rates, so it is not the system's primary bottleneck there.
The exploratory rejection-rate difference was −1.02 percentage points
(95% Welch interval [−1.64, −0.40]). The comparisons are unadjusted for
multiplicity, and the two scenarios hold all failure probabilities
constant. The nonzero sample contrast does not establish a causal effect
of mechanic capacity on test outcomes.

## 7. Cross-experiment synthesis

| If the goal is… | …the experiment that addresses it is | Because |
|---|---|---|
| Reducing **rejection rate** | The pre-inspection campaign (§4) | It is the only tested factor that changes failure probabilities. Capacity contrasts for rejection are exploratory. |
| Reducing **emissions queueing/delay** specifically | More emissions lanes (§5) | Direct capacity relief at the station that is the model's primary bottleneck under baseline inputs. |
| Reducing **adjustment queueing/delay** specifically | A second mechanic (§6) | Direct capacity relief there, though with limited system-wide payoff since adjustment isn't the dominant bottleneck at baseline. |
| Reducing **overall time in system** | Either the campaign or more emissions lanes | Both show a clear (non-zero-crossing), large effect; the second mechanic's system-wide effect is not distinguishable from noise at this sample size. |

None of these experiments combine factors (e.g., campaign *and* 3 lanes
together) — each holds every other input at baseline. A combined scenario
is a natural next step if the team wants a single recommended configuration
rather than one-factor-at-a-time effects.

## 8. Visual frontend (C7 + I7/I8)

[`simulation/animation_controller.py`](../simulation/animation_controller.py)
(C7, backend) replays a run's validated event log into immutable snapshots
(per-vehicle status/station, per-station queue/busy counts). On top of it,
[`simulation/animation_renderer.py`](../simulation/animation_renderer.py)
(I7) draws the four stations with FCFS-ordered queue markers and outlined
service slots. Markers show vehicle IDs and use a distinct color during a
re-test visit. [`simulation/dashboard.py`](../simulation/dashboard.py) (I8)
adds the clock, pass/reject counts, per-station occupancy bars, and the
guidance label “Use the HTML player controls below the animation.”
`simulation.visual_preview.vehicle_animation` combines both into one
HTML animation using `FuncAnimation.to_jshtml()`. Matplotlib's native HTML
player controls below the animation handle play, pause, frame stepping,
and seeking. See the notebook's “2D visual frontend and dashboard” section
for the 60-minute, single-emissions-lane demonstration.

## 9. Reproducing the experiments

From a complete Git checkout with the pinned requirements installed, run
the following commands with fresh output paths.

```bash
python -m pytest
MPLBACKEND=Agg python -m scripts.run_ceren_campaign /tmp/ceren-campaign-rerun \
  --model-commit 9f12e680a3f0056f64bd20ea7832e922299ee001 --runner-commit 9454291
MPLBACKEND=Agg python -m scripts.run_irem_experiments /tmp/irem-experiments-rerun \
  --model-commit 76f85fc17fcdee99f423c242bbdb9c9680bbcf8e --runner-commit 9454291 \
  --extend-one-lane-from results/irem_experiments/lane_experiment/replication_results.csv
```

The scripts validate shared model and statistical files against the
historical source commits and validate runner and scenario files against
a separate commit. The [C4 verification record](../results/ceren_campaign/verified-reproduction.json)
and [I5/I6 verification record](../results/irem_experiments/verified-reproduction.json)
record the checked files, hashes, seed ranges and environments. The C4
tables and PNGs reproduced byte for byte. Historical I5 and I6 tables
reproduced to within `6e-14` in absolute numeric difference. Their platform
and package versions differ from the original rendering environment.

## 10. Limitations and remaining work

- Each experiment changes one factor from baseline. Results describe this
  simulation and its input assumptions. Sufficient observation and cost
  data would be needed for empirical validation and economic claims.
- Intervals are pointwise and unadjusted for multiple comparisons. The
  one-lane extension followed a single variance-based sample-size decision.
  Its nominal intervals do not guarantee exact adaptive coverage.
- A clean Jupyter run executed 12 non-frontend notebook code cells.
  It rendered the Event Graph, both SimPy source files, the saved queue
  table and figure, and the C7 diagnostic HTML.
- In the subsequent frontend acceptance check, all 224 pytest tests
  passed. The check covered 8 deterministic scenarios and 1,102 animation
  frames. The displayed FCFS queue order at all four stations matched the
  actual SimPy events. The notebook demonstration played from start to
  finish in local Chromium. The user independently confirmed playback of
  the updated animation in their Google Colab session. The evidence is
  limited to those tested environments.
- The [provisional submission checklist](assignment-compliance-checklist.md)
  records the two quoted requirements verified here. Other instructor
  requirements and the submission format remain unverified.
