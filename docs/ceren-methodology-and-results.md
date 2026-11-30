# SENG 331 Project 17 · Ceren's methodology and results draft

## Scope and simulation inputs

This draft documents C1–C8 for the periodic vehicle inspection station. The
shared SimPy model runs registration, emissions and brake/suspension checks.
A failed first test leads to the shared adjustment bay and then to the same
test station. A failed re-test ends the run for that vehicle as a rejection.

The baseline uses the defaults in [SimulationConfig](../simulation/config.py).
Times are in minutes.

| Input | Baseline value |
|---|---|
| Interarrival time | Exponential, mean 4 |
| Registration service | Triangular, minimum 2, mode 3, maximum 5 |
| Emissions service | Normal, mean 8, standard deviation 1.5 |
| Brake/suspension service | Uniform, minimum 6, maximum 10 |
| Adjustment service | Exponential, mean 15 |
| Registration, emissions, brake/suspension, adjustment capacity | 2, 2, 2, and 1 |
| First emissions and brake/suspension failure probabilities | 0.15 and 0.10 |
| Re-test failure probability | 0.20 |
| Arrival window and minimum service duration | 480 and 0.1 |

A run starts empty and admits arrivals strictly before the closing time.
Vehicles already admitted finish their inspections. For closing time
$T_c$ and final exit time $T_e$, the observation horizon is
$T=\max(T_c,T_e)$. An empty run ends at $T_c$.
For example, the mean queue length at station $j$ is
$T^{-1}\int_0^T Q_j(t)\,dt$. Utilization is
$T^{-1}\int_0^T B_j(t)/c_j\,dt$, where $B_j$ is the busy count and
$c_j$ is capacity. Rejection rate is the rejected count divided by admitted
vehicles within a run. The reported mean rejection rate averages those
run-level proportions.

## Statistical methodology

### C1 and C2 · Replications and mean intervals

[`replicate(config, n, base_seed)`](../simulation/replications.py) runs a fresh
environment for each replication with integer seed `base_seed + i` for
zero-based run index $i$. Its rows preserve the run number, seed and
original model metrics. A metric contributes one observation per
replication. This avoids treating observations from the same simulation run
as independent replications.

[`confidence_interval(values, conf)`](../simulation/confidence_intervals.py)
uses the sample mean $\bar x$ and sample standard deviation $s$.
For $n$ retained numeric observations and confidence level $1-\alpha$,
the two-sided mean interval is

$$
\bar x \pm t_{1-\alpha/2,\,n-1}\frac{s}{\sqrt{n}},
\qquad
s^2=\frac{\sum_{i=1}^{n}(x_i-\bar x)^2}{n-1}.
$$

C2 omits missing observations and requires at least two retained values.
It rejects non-finite values other than missing values. The interval is
exact for independent normal observations at a fixed sample size.
For nonnormal data it relies on an adequate approximation for the sampling
distribution of the mean.

### C3 · Required replications

[`required_replications()`](../simulation/required_replications.py)
starts with a pilot sample, which defaults to ten runs. If the current
half-width is $h$ and the desired absolute half-width is $\beta$, its
next total-run estimate is

$$
\max\!\left(n,\left\lceil n(h/\beta)^2\right\rceil\right).
$$

The projection holds the observed variance and t critical value fixed for
planning. C3 retains prior observations, appends additional runs with new
seeds up to a configured cap, and recomputes the actual interval. It reports
whether the target was achieved. Repeated width checks make the sample size
data-dependent, so nominal t coverage does not imply exact sequential
coverage. A constant pilot can also miss rare outcomes.

### Baseline queue precision across all four stations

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

### C4 and C5 · Campaign and shared analysis

[`run_campaign_analysis()`](../simulation/campaign_analysis.py) compares the
baseline with a scenario that lowers first-attempt failure to 0.075 at
emissions and 0.05 at brake/suspension. Re-test failure remains 0.20, and all
other inputs are shared. The scenario seed ranges are disjoint. The model
uses one RNG stream for arrivals, service and test outcomes within a run, so
matching scenario seeds would not guarantee matching inputs.

[`summarize_scenarios()` and `compare_scenarios()`](../simulation/analysis.py)
report scenario means and independent baseline–alternative contrasts.
For alternative $a$ and baseline $b$, the effect estimate and Welch
variance terms are

$$
\widehat{\Delta}=\bar x_a-\bar x_b,\qquad
v_j=s_j^2/n_j,\qquad
\mathrm{SE}(\widehat{\Delta})=\sqrt{v_a+v_b}.
$$

The difference interval is
$\widehat{\Delta}\pm t_{1-\alpha/2,\,\nu}\mathrm{SE}(\widehat{\Delta})$,
where $\nu=(v_a+v_b)^2/[v_a^2/(n_a-1)+v_b^2/(n_b-1)]$.
When both samples have zero variance, the implementation returns a
zero-width interval. Relative percent change is undefined when the baseline
mean is zero. Raw rejection and utilization metrics are fractions. A
difference of 0.01 is one percentage point. CSV exports preserve the raw
numeric rows used to generate the tables and optional plots.

These are per-metric intervals without a multiple-comparison adjustment.
An interval crossing zero does not establish a clear difference at its
stated level. The 30-run campaign default is for demonstration. Final
replication counts should reflect selected metrics and a justified
precision target. C3 assesses precision for a scenario mean. Precision for
a difference also depends on the variance in the other scenario.

## Event logging and controller

[C6](../simulation/event_logging.py) validates the model's existing records.
It checks chronology, station visits, first-failure adjustment, return to the
same test, and the terminal event. Sorting preserves recorded order at tied
times. Event CSV rows include run ID and chronological order, and vehicle IDs
are scoped to their run.

[C7](../simulation/animation_controller.py) replays those records into
read-only snapshots of vehicle state and station queue and busy counts.
A snapshot at $t$ incorporates every event at or before $t$, and backward
seeks reconstruct state from the beginning. The Matplotlib diagnostic draws
counts at each distinct timestamp. The model records station categories but
no physical lane IDs, mechanic IDs or coordinates. The preview therefore
describes station activity. İrem owns the presentation of the final visual
frontend.

## Verification evidence and test summary

| Check | Evidence |
|---|---|
| Full suite | **219 passed** in Python 3.12.14 using the pinned requirements. Two new semantic Event Graph tests, two provenance and extension tests, and a registration FCFS regression test passed. |
| New integration tests | [Two end-to-end tests](../tests/test_project_integration.py) exercise the public C1–C7 interfaces with the real SimPy model. |
| Statistical workflow | A seeded single run matches its replication row. Tests cross-check the C3 pilot and final intervals with C2, C4 and C5 Welch fields, campaign inputs, count conservation, rate denominators and exact CSV round trips. |
| Event and animation workflow | Tests check arrivals before closing, drain after closing, time-weighted metrics against event reconstructions, queue and busy counts after seeking, event CSV round trips and HTML frames at every distinct event time. |

These checks are software verification against known invariants, seeded
reproduction and cross-module accounting. They do not establish empirical
validity for real inspection stations. The model also preserves zeros used
for empty outcome groups or stations with no visits. Interpret those metrics
along with the corresponding sample counts.

## Final C4 pre-inspection campaign experiment

### Design and precision plan

Both scenarios use the baseline service distributions, capacities,
480-minute arrival window and 0.1-minute service floor listed above. Only
the first-attempt failure probabilities differ.

| SimulationConfig field | Baseline | Campaign |
|---|---:|---:|
| `first_emissions_failure_probability` | 0.150 | 0.075 |
| `first_brake_suspension_failure_probability` | 0.100 | 0.050 |
| `retest_failure_probability` | 0.200 | 0.200 |

The prespecified primary outcome was mean time in the system
(`avg_time_in_system`). The metrics in the remaining results rows were
secondary. The analysis used 95% two-sided intervals. Before running the
pilot, we chose a practical half-width target of **5 minutes** for the
primary difference. Five minutes is close to one baseline mean interarrival
interval and provides a practical scale for interpreting waiting-time
effects. The project materials give no instructor-mandated precision
target. For planning, the target for each scenario mean was 3.5 minutes.
Combining two half-widths of approximately 3.5 minutes in quadrature
gives about 5 minutes when the critical values are similar.

C3 ran a fixed 30-replication pilot for each scenario. Baseline pilot
seeds were 1000–1029 and campaign pilot seeds were 2000–2029. The larger
C3 projection determined the common final sample size, subject to a floor
of 100 and a computational cap of 800 per scenario. The final sample used
fresh seeds and excluded the pilot, with no additional stopping checks.

| Estimand | Pilot runs | Pilot half-width (min) | C3 projected runs | Final runs per scenario | Target half-width (min) | Observed half-width (min) |
|---|---:|---:|---:|---:|---:|---:|
| Baseline mean | 30 | 10.630 | 277 | 277 | 3.500 | 2.917 |
| Campaign mean | 30 | 8.781 | 189 | 277 | 3.500 | 2.143 |
| Campaign minus baseline | — | — | — | 277 | 5.000 | 3.613 |

Final seeds were 10000–10276 for baseline and 20000–20276 for campaign.
All three precision targets were met. The fixed final sample was chosen
from pilot variance and prespecified precision. Final effect estimates
and interval signs played no role in that choice.

### Results

Each row averages the metric across 277 independent replications per
scenario. Differences are campaign minus baseline, and intervals are
pointwise 95% Welch intervals for that difference. The rate and
utilization means are displayed in percent, with their differences and
bounds in percentage points. Other differences retain the listed units.

| Metric | Unit of mean | Baseline | Campaign | Difference | 95% interval for difference |
|---|---|---:|---:|---:|---:|
| `avg_time_in_system` | min | 78.441 | 57.517 | −20.924 | [−24.537, −17.312] |
| `avg_delay_emissions` | min | 36.693 | 27.495 | −9.198 | [−12.239, −6.157] |
| `avg_delay_brake_suspension` | min | 3.698 | 4.301 | +0.602 | [+0.155, +1.050] |
| `avg_delay_adjustment` | min | 27.387 | 7.698 | −19.689 | [−22.480, −16.898] |
| `avg_queue_length_adjustment` | vehicles | 1.297 | 0.213 | −1.084 | [−1.213, −0.955] |
| `utilization_adjustment` | % | 68.642 | 37.895 | −30.747 | [−32.992, −28.503] |
| `rejection_rate` | % | 4.820 | 2.466 | −2.354 | [−2.641, −2.066] |
| `vehicles_arrived` | vehicles per run | 119.083 | 119.336 | +0.253 | [−1.633, +2.139] |
| `vehicles_passed_direct` | vehicles per run | 91.119 | 104.765 | +13.646 | [+11.964, +15.329] |
| `vehicles_passed_retest` | vehicles per run | 22.213 | 11.617 | −10.596 | [−11.253, −9.938] |
| `vehicles_rejected` | vehicles per run | 5.751 | 2.953 | −2.798 | [−3.152, −2.444] |

The primary result estimates a **20.924-minute reduction** in mean time
in the system under the modeled campaign. The individual Student t
intervals are [75.524, 81.358] minutes for baseline and [55.374, 59.661]
minutes for campaign. The difference interval remains entirely below
zero and is narrow enough to satisfy the specified precision target.

The exploratory station metrics show less waiting at emissions and
adjustment but slightly longer waiting at brake/suspension. This suggests
that operational planning should examine downstream queues as first-pass
rates rise. The rejection-rate change is −2.354 percentage points, about a
49% relative reduction from baseline. The admitted-vehicle difference is
inconclusive because its interval includes zero. The model keeps arrivals
open for the same period in both scenarios and completes all admitted
vehicles, so the analysis does not establish increased admission capacity.

These conclusions apply to the modeled inputs, including the assumed
halving of first-attempt failure probabilities. There are no cost inputs
for implementation, staffing or customer time, so this study does not
estimate net savings or economic feasibility. Secondary intervals are
exploratory and unadjusted for multiplicity. Empirical validation and
sensitivity to assumptions remain important before a real deployment.

### Reproduction record and artifacts

The simulation and analysis source is Git commit
`9f12e680a3f0056f64bd20ea7832e922299ee001`. The experiment ran on Linux
x86-64 with Python 3.12.14 and the pinned project packages.
[The machine-readable record](../results/ceren_campaign/reproducibility.json)
lists both full configurations, seed ranges, selected metrics, methods,
package versions and precision settings.

From the repository root with dependencies installed, use a new output
directory. The runner checks the relevant model and statistical files against the
historical revision. It checks the scenario module and runner separately
and records hashes for all verified files.

```bash
MPLBACKEND=Agg python -m scripts.run_ceren_campaign /tmp/ceren-campaign-rerun \
  --model-commit 9f12e680a3f0056f64bd20ea7832e922299ee001 --runner-commit 9454291
```

- [Final replications](../results/ceren_campaign/replication_results.csv), [scenario summary](../results/ceren_campaign/scenario_summary.csv), [scenario comparison](../results/ceren_campaign/scenario_comparison.csv) and [precision plan](../results/ceren_campaign/replication_planning.csv)
- [Primary means](../results/ceren_campaign/primary_means.png), [primary difference](../results/ceren_campaign/primary_difference.png), [adjustment wait difference](../results/ceren_campaign/adjustment_wait_difference.png) and [rejection rate difference](../results/ceren_campaign/rejection_rate_difference.png)

The full rerun from the current main-based branch reproduced all four
CSV files and four PNGs byte for byte. The original metadata is preserved.
The [verification record](../results/ceren_campaign/verified-reproduction.json)
adds the runner revision, source hashes, environment and artifact comparisons. Recalculation from the 554 raw runs checked all 46 scenario
mean intervals and 23 Welch difference intervals. The figures are
generated directly from these final tables. Values shown in the report
are rounded, and the CSVs retain the numeric source values.

## Notebook readiness

The [project notebook](../notebooks/project_foundation.ipynb) runs in order
from GitHub checkout and `%pip` installation through the single-run model,
C1–C7 analyses, event CSV, and Matplotlib HTML. Its output directory is
created outside the checkout, so the graph and exports leave tracked
repository files untouched.

A fresh Python 3.12.14 Jupyter kernel installed the pinned requirements
and executed the 12 in-scope code cells using a local clone of the
submission branch. The syntax-highlighted outputs matched the full checked-out
`config.py` and `model.py` source. The rendered queue table matched the saved
CSV to the displayed precision. The Event Graph, queue figure, four sample
CSV exports and 27-frame C7 diagnostic HTML also rendered or were written
successfully. The existing final 2D animation cell was excluded from
execution. The queue study was reproduced separately, and all five saved
artifacts matched byte for byte.

The hosted Colab URL returned HTTP 403 through the environment proxy.
Hosted execution and browser playback remain unverified. The README
provides the steps for checking them in Colab.

## Remaining project delivery

1. Integrate İrem's emissions-lane and second-mechanic findings with the
   final scenario tables once available.
2. Connect İrem's visual frontend to C7 snapshots and check hosted Colab
   playback. Station counts are supported by the current event data.
3. Review external model assumptions against observed or reference data
   where available, then incorporate the final C4 results, qualifications
   and İrem's findings into the joint report and presentation.
