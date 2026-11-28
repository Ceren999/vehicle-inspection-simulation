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
affected by the factor (delay, queue length, utilization) plus the two
system-wide outcomes it can plausibly move (`avg_time_in_system`,
`rejection_rate`); pass `metrics=None` to summarize every model metric
instead.

### Replication planning (C3)

A 20-run pilot on the most-loaded scenario's own station delay
(`avg_delay_emissions` for I5, `avg_delay_adjustment` for I6) projects a
required count for a 10-minute half-width target. The common final count is
`min(150, max(60, *projections))`, run fresh (disjoint from the pilot seeds).

| Experiment | Scenario | Pilot half-width (min) | C3 projected n | Final n | Final half-width (min) | Target met |
|---|---|---:|---:|---:|---:|---|
| I5 | 1 lane | 18.36 | 68 | 68 | 13.25 | No |
| I5 | 2 lanes | 10.57 | 23 | 68 | 5.15 | Yes |
| I5 | 3 lanes | 0.81 | 20 | 68 | 0.42 | Yes |
| I6 | 1 mechanic | 11.16 | 25 | 60 | 9.59 | Yes |
| I6 | 2 mechanics | 1.38 | 20 | 60 | 0.54 | Yes |

The saturated 1-lane scenario (see below) has high run-to-run variance in
its own queueing delay and does not quite reach the 10-minute target at the
shared final n of 68; its own projection alone would need a much larger
sample. Raising the shared n to clear every scenario was judged not worth
the added runtime given how large the effects already are relative to this
half-width — see Results.

## Results

Full tables and figures: [`results/irem_experiments/`](../results/irem_experiments/)
(`lane_experiment/`, `mechanic_experiment/`, each with `scenario_summary.csv`,
`scenario_comparison.csv`, `replication_results.csv`, `replication_planning.csv`
and PNG figures). Reproduce with:

```bash
python -m scripts.run_irem_experiments /tmp/irem-experiments-rerun --model-commit <commit>
```

### I5 — emissions lanes (1, 2, 3)

| Metric | Unit | 1 lane | 2 lanes (baseline) | 3 lanes | 1 lane − 2 lanes | 3 lanes − 2 lanes |
|---|---|---:|---:|---:|---:|---:|
| `avg_delay_emissions` | min | 269.62 | 34.73 | 2.76 | +234.88 [+220.73, +249.04] | −31.98 [−37.15, −26.81] |
| `avg_queue_length_emissions` | vehicles | 33.08 | 7.76 | 0.65 | +25.32 [+23.34, +27.31] | −7.11 [−8.32, −5.89] |
| `utilization_emissions` | % | 98.29 | 87.12 | 62.14 | +11.17 pp [+9.33, +13.00] | −25.0 pp [−27.21, −22.75] |
| `avg_time_in_system` | min | 338.07 | 75.96 | 61.38 | +262.10 [+245.32, +278.88] | −14.58 [−22.80, −6.37] |
| `rejection_rate` | % | 4.80 | 4.89 | 4.66 | −0.09 pp [−0.91, +0.73] | −0.23 pp [−0.91, +0.45] |

At 1 lane, emissions is essentially saturated (**98.3% utilization**, a
queue averaging **33 vehicles**, and a mean visit wait of **4.5 hours**) —
the station cannot keep up with arrivals at this service rate, and overall
time in system balloons to nearly 5.6 hours. Going from 2 to 3 lanes still
cuts the emissions delay by a further 92% and shaves 14.6 minutes off
overall time in system, though with diminishing returns compared to the
1-to-2-lane jump. **Rejection rate does not move with lane count** — every
difference interval contains zero. This matches the model: rejection comes
only from failing the same test twice (`p1`/`p_retest`), which are fixed
probabilities independent of how long a vehicle waits in queue; adding
lanes relieves congestion, not test outcomes.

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

`rejection_rate` falls by about 1 percentage point with a second mechanic,
and this interval happens to exclude zero. Take that at face value with
caution: in the model, a rejection is decided purely by the fixed
`p1`/`p_retest` draws at test time — adjustment capacity changes how long a
vehicle *waits*, never whether it ultimately fails its re-test. The two
scenarios also use independent (not common) random streams, so a
same-sized true-null metric has roughly a 1-in-20 chance of showing a
95%-interval that excludes zero by chance alone across these five reported
metrics. Given the known independence of rejection from mechanic count,
this result reads as that kind of sampling artifact rather than a real
capacity effect, and the emissions-lane comparison above is the more
reliable read on what actually moves `rejection_rate` in this model (which
is: nothing tried in either experiment, since both only change capacity,
not failure probabilities).

## Caveats

These findings carry the same caveats as C4: fixed-size, non-sequential 95%
Student t and Welch intervals, no multiple-comparison adjustment, and
software-verification rather than real-world validation (see
[Ceren's report](ceren-methodology-and-results.md#verification-evidence-and-test-summary)
for the underlying model checks). The 1-lane scenario's own interval misses
its 10-minute planning target — read its point estimate alongside the wide
interval rather than the half-width alone. `vehicles_arrived` is not
reported here because the model admits before closing regardless of
downstream congestion, so lane and mechanic counts are not expected to move
admission counts.
