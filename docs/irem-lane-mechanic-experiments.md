# I5/I6 experiments: emissions lanes and adjustment-bay staffing

Author: İrem. Reproduces with `scripts/run_irem_experiments.py`, which pilots
each scenario (C3), picks one common final replication count per experiment,
then runs the final comparison (C1/C2/C5). This mirrors the methodology in
[Ceren's C4 report](ceren-methodology-and-results.md), extended from a
baseline/alternative pair to three (I5) and two (I6) scenarios.

## Design

Both experiments start from `SimulationConfig()` (the project defaults: 480
minutes of arrivals, 2 emissions lanes, 1 mechanic) and vary only the factor
under study.

| Experiment | Factor | Scenarios | Baseline |
|---|---|---|---|
| I5 ([`simulation/emissions_lane_experiment.py`](../simulation/emissions_lane_experiment.py)) | `emissions_lanes` | 1, 2, 3 | 2 lanes (project default) |
| I6 ([`simulation/mechanic_experiment.py`](../simulation/mechanic_experiment.py)) | `mechanics` | 1, 2 | 1 mechanic (project default) |

Each scenario's seed block is `base_seed + index * n`, so every sample is
independent; `run_lane_experiment`/`run_mechanic_experiment` validate this
the same way C4 does. Reported metrics default to the station directly
affected by the factor (delay, queue length, utilization) plus two
system-wide measures used to characterize the comparison (`avg_time_in_system`,
`rejection_rate`); pass `metrics=None` to summarize every model metric
instead.

### Replication planning (C3)

A 20-run pilot per scenario on the affected station's delay
(`avg_delay_emissions` for I5, `avg_delay_adjustment` for I6) projects a
required count for a 10-minute half-width target. The original common final count was
`min(150, max(60, *projections))`, run fresh (disjoint from the pilot seeds).

| Experiment | Scenario | Pilot half-width (min) | C3 projected n | Original n | Original half-width (min) | Original target met |
|---|---|---:|---:|---:|---:|---|
| I5 | 1 lane | 18.36 | 68 | 68 | 13.25 | No |
| I5 | 2 lanes | 10.57 | 23 | 68 | 5.15 | Yes |
| I5 | 3 lanes | 0.81 | 20 | 68 | 0.42 | Yes |
| I6 | 1 mechanic | 11.16 | 25 | 60 | 9.59 | Yes |
| I6 | 2 mechanics | 1.38 | 20 | 60 | 0.54 | Yes |

The 10-minute target is team-selected. The authoritative assignment
was unavailable. The original one-lane half-width of 13.25 minutes
prompted one variance-planned extension. Applying the C3 projection to
the original 68 observations projected 120 one-lane runs. We fixed one
additional batch of 52, with a cap of 150 total, using seeds 51300–51351.
The 68 original one-lane runs (51000–51067) were retained unchanged. The
two- and three-lane samples remain 68 each, with seeds 51068–51135 and
51136–51203. The expanded one-lane half-width is **8.93 minutes**, so
the target was met. Welch comparisons support unequal sample sizes.
The extension used the observed variance for planning and stopped after
one fixed batch. Nominal intervals do not imply exact coverage for an
adaptive sample size.

## Results and reproduction

The original I5 and I6 artifacts remain archived. The
[expanded I5 dataset](../results/irem_experiments/lane_experiment_expanded/)
has 256 rows and supplies the final I5 table and figures below. The I6
results are unchanged. Run from the repository root into a new directory.

```bash
MPLBACKEND=Agg python -m scripts.run_irem_experiments /tmp/irem-experiments-rerun \
  --model-commit 76f85fc17fcdee99f423c242bbdb9c9680bbcf8e --runner-commit 9454291 \
  --extend-one-lane-from results/irem_experiments/lane_experiment/replication_results.csv
```

The [verification record](../results/irem_experiments/verified-reproduction.json)
separates historical model and current runner commits, records both
environments, and compares the archived and regenerated files. The full
historical runs agreed numerically within `1e-11`; the largest observed
absolute differences were below `6e-14`. Some CSV serializations and all
eight capacity PNGs differed at the byte level between the recorded Darwin
environment and the Linux rerun, which used different package versions.
The data underlying the figures agreed. Metric and seed settings were
held fixed during the historical rerun.

### I5 — emissions lanes (1, 2, 3)

| Metric | Unit | 1 lane (120) | 2 lanes (68, baseline) | 3 lanes (68) | 1 lane − 2 lanes, 95% CI | 3 lanes − 2 lanes, 95% CI |
|---|---|---:|---:|---:|---|---|
| `avg_delay_emissions` | min | 269.32 | 34.73 | 2.76 | +234.59 [+224.33, +244.84] | −31.98 [−37.15, −26.81] |
| `avg_queue_length_emissions` | vehicles | 33.08 | 7.76 | 0.65 | +25.32 [+23.71, +26.93] | −7.11 [−8.32, −5.89] |
| `utilization_emissions` | % | 98.26 | 87.12 | 62.14 | +11.14 pp [+9.31, +12.97] | −24.98 pp [−27.21, −22.75] |
| `avg_time_in_system` | min | 337.34 | 75.96 | 61.38 | +261.37 [+249.05, +273.70] | −14.58 [−22.80, −6.37] |
| `rejection_rate` | % | 4.88 | 4.89 | 4.66 | −0.02 pp [−0.73, +0.70] | −0.23 pp [−0.91, +0.45] |

A single emissions lane remains nearly saturated and the system spends much
longer in queue. The added observations narrow the one-lane mean interval
without reversing the original engineering conclusion. Moving from two to
three lanes still reduces emissions waiting and mean time in the system.
Both rejection-rate difference intervals include zero. The capacity
comparison holds all test failure probabilities fixed.

### I6 — adjustment-bay mechanics (1, 2)

| Metric | Unit | 1 mechanic (baseline) | 2 mechanics | Difference |
|---|---|---:|---:|---:|
| `avg_delay_adjustment` | min | 34.85 | 1.82 | −33.03 [−42.64, −23.43] |
| `avg_queue_length_adjustment` | vehicles | 1.68 | 0.09 | −1.59 [−2.05, −1.13] |
| `utilization_adjustment` | % | 68.62 | 36.49 | −32.13 pp [−36.65, −27.62] |
| `avg_time_in_system` | min | 82.12 | 77.76 | −4.36 [−13.29, +4.57] |
| `rejection_rate` | % | 5.32 | 4.30 | −1.02 pp [−1.64, −0.40] |

A second mechanic cuts the adjustment bay's own queueing delay by about
95% and its utilization from 69% to 36%, confirming it comfortably
resolves local congestion at the adjustment bay. Unlike the lane
experiment, this difference is modest for `avg_time_in_system` — its
interval **contains zero**, so this sample cannot distinguish an overall
time-in-system effect from noise, since only a minority of vehicles ever
visit adjustment under the default failure probabilities (15%/10% first-try
failure) and the station is not the system's primary bottleneck at
baseline.

The observed rejection-rate difference is −1.02 percentage points, with
a nominal interval that excludes zero. This is an exploratory comparison
among several unadjusted metrics. Both scenarios use the same first-attempt
and re-test failure probabilities. Capacity changes resource availability
in the model. The observed difference alone does not justify a causal claim
about the probability of failing an inspection.

## Caveats

Intervals are per metric, with no multiplicity adjustment. Precision
targets refer to each scenario's local delay mean. They do not apply to
every outcome or guarantee a target for each difference. Internal
consistency tests establish software verification. Empirical validation
would require representative inspection-station data.
