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

Code: [`simulation/`](../simulation/). Tests: [`tests/`](../tests/) (207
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

[`simulation/event_graph.py`](../simulation/event_graph.py) renders the
model's event graph directly from its own routing logic (Schruben notation:
solid = unconditional scheduling edge, dashed = conditional, labeled with
delay and condition). Every node is a real event — no station "boxes" —
and the re-test feedback loop (adjustment back to whichever station failed)
is drawn as an explicit routed path so it can't be misread as crossing to
the wrong station. Generate it with
`simulation.event_graph.save_event_graph()`, or see it rendered in the
notebook's "Event graph" section.

## 2. Verification and validation

| Check | Evidence |
|---|---|
| Full test suite | **207 passed**, no failures, in this environment with the pinned requirements (`python -m pytest`). |
| Model-level (I1/I2) | `tests/test_model.py`: determinism under a fixed seed, vehicle-count conservation, forced-probability edge cases (certain pass, certain reject, certain-first-fail-then-pass), FCFS single-capacity ordering, arrival-window admission cutoff with correct drain. |
| Single-run self-consistency (I4) | `simulation/single_run.py`'s `validate_against_metrics` independently rebuilds every time-weighted average and vehicle-group count from the raw event log and compares it against what the model tracked internally — verified to match **exactly, across five seeds** (`tests/test_single_run.py`). |
| Event log validity (C6) | `simulation/event_logging.py`'s `validate_events` checks chronology, station-visit order, first-failure→adjustment→same-station-retest routing, and terminal events (departure/rejected). Used as a precondition by the animation controller and in the integration tests. |
| Cross-module integration | [`tests/test_project_integration.py`](../tests/test_project_integration.py): a seeded single run matches its own replication row; C3 pilot/final intervals cross-check against C2/C4/C5 Welch fields; CSV exports round-trip exactly; event/animation playback matches reconstructed queue and busy counts at every seek. |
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

All three experiments share the same caveats: fixed-size, non-sequential
95% intervals with no multiple-comparison adjustment; an interval
containing zero does not establish a clear effect at that level; and
precision for a *difference* also depends on variance in the other
scenario, not just the one being planned against.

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

**Finding:** halving first-attempt failure rates cuts mean time in system by
~21 minutes (27%) and rejection rate by roughly half — the only one of the
three experiments that moves rejection, because it is the only one that
changes a failure probability rather than a capacity.

## 5. Experiment 2 — Emissions lanes (I5)

**Factor:** `emissions_lanes` ∈ {1, 2, 3} (baseline 2). 68 replications per
scenario (C3-planned for a 10-minute target; met at 2 and 3 lanes, narrowly
missed at 1 lane — see caveat below). Full table and all 5 reported metrics
in [İrem's report](irem-lane-mechanic-experiments.md), §"I5 — emissions lanes".

| Metric | 1 lane | 2 lanes (baseline) | 3 lanes |
|---|---:|---:|---:|
| Emissions utilization (%) | **98.29** | 87.12 | 62.14 |
| Emissions queue (vehicles) | 33.08 | 7.76 | 0.65 |
| Avg. time in system (min) | 338.07 | 75.96 | 61.38 |
| Rejection rate (%) | 4.80 | 4.89 | 4.66 |

**Finding:** at the project's default failure rates, a single emissions
lane is essentially saturated (98.3% utilization, a 33-vehicle queue, a
4.5-hour mean visit wait) and overall time in system balloons to nearly
5.6 hours. Going from 2 to 3 lanes still helps (time in system −14.6 min,
[−22.80, −6.37]) but with diminishing returns. Rejection rate does not
move with lane count — every difference interval contains zero, as
expected, since rejection is decided only by the fixed failure
probabilities, independent of queueing delay.

*Caveat:* the 1-lane scenario's own interval (half-width 13.25 min) misses
its 10-minute planning target because of this scenario's high run-to-run
variance; read its point estimate alongside the wide interval, not the
half-width alone.

## 6. Experiment 3 — Second mechanic (I6)

**Factor:** `mechanics` ∈ {1, 2} (baseline 1). 60 replications per scenario
(C3-planned for a 10-minute target; met in both scenarios). Full table in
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
A ~1-point rejection-rate drop also appears, but — for the same reason as
I5's null result — a rejection decision never depends on adjustment
capacity; given independent (non-common) random streams across scenarios,
this reads as one of the roughly 1-in-20 spurious "significant" results
expected across these five metrics at 95% confidence, not a real effect.

## 7. Cross-experiment synthesis

| If the goal is… | …the experiment that addresses it is | Because |
|---|---|---|
| Reducing **rejection rate** | The pre-inspection campaign (§4) | It is the only factor tried that changes a failure probability; capacity changes (§5, §6) cannot move a decision that depends only on fixed Bernoulli draws. |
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
(I7) draws the four stations as zones with FCFS-ordered queue markers and
numbered service slots — one marker per *actual* vehicle, not aggregate
counts, with a distinct color while a vehicle is on its re-test visit — and
[`simulation/dashboard.py`](../simulation/dashboard.py) (I8) adds the clock,
pass/reject counts, per-station occupancy bars, and a drawn row of
Restart/Play-Pause/Step control buttons alongside it.
`simulation.visual_preview.vehicle_animation` combines both into one
Colab-safe HTML animation (`FuncAnimation.to_jshtml()`). The drawn buttons
are a visual design, not wired-up controls — the HTML player's own native
controls (play, pause, scrub) supply the actual interactivity, with no
custom widgets or JavaScript needed, so the same figure stays meaningful
both as a live export and as a still screenshot. See the notebook's "2D
visual frontend and dashboard" section for a live example.

## 9. Reproducing everything

```bash
python -m pytest                                                 # 207 tests
python -m scripts.run_ceren_campaign <output-dir> --model-commit <commit>      # C4
python -m scripts.run_irem_experiments <output-dir> --model-commit <commit>    # I5/I6
```

Each script checks out a new output directory and verifies the working
tree matches the named commit before running, so results are tied to a
specific, inspectable revision. Final CSVs and figures already committed:
[`results/ceren_campaign/`](../results/ceren_campaign/) and
[`results/irem_experiments/`](../results/irem_experiments/).

## 10. Limitations and remaining work

- All three experiments change exactly one factor at a time from the same
  baseline; no combined-factor scenario has been run.
- Intervals are per-metric, fixed-size, and unadjusted for multiple
  comparisons; several near-zero "significant" differences in §6 are
  flagged above as likely sampling artifacts given the model's known
  mechanics, not taken at face value.
- Every input (arrival/service distributions, failure probabilities,
  capacities) is the project's stated assumption, not fitted to or
  validated against a real inspection station — reviewing them against
  reference data, where available, remains open.
- Remaining team work: fold this report and the presentation into the
  final submission; optionally run a combined-factor scenario (§7) if the
  team wants one recommended configuration rather than separate one-factor
  effects.
