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
| Full suite | **174 passed** in an isolated Python 3.12.14 environment using the pinned requirements. No unresolved test failures. |
| New integration tests | [Two end-to-end tests](../tests/test_project_integration.py) exercise the public C1–C7 interfaces with the real SimPy model. |
| Statistical workflow | A seeded single run matches its replication row. Tests cross-check the C3 pilot and final intervals with C2, C4 and C5 Welch fields, campaign inputs, count conservation, rate denominators and exact CSV round trips. |
| Event and animation workflow | Tests check arrivals before closing, drain after closing, time-weighted metrics against event reconstructions, queue and busy counts after seeking, event CSV round trips and HTML frames at every distinct event time. |

These checks are software verification against known invariants, seeded
reproduction and cross-module accounting. They do not establish empirical
validity for real inspection stations. The model also preserves zeros used
for empty outcome groups or stations with no visits. Interpret those metrics
along with the corresponding sample counts.

## Illustrative simulation results

The following values are reproducible demonstrations on the model from
`origin/main` at `d80bd02` with the defaults listed above, except where
specified. They are rounded for presentation. No result below is a final
project estimate.

| Demonstration | Exact run settings | Observed output |
|---|---|---|
| Single baseline run | Seed 42 | 129 vehicles admitted, 101 direct passes, 25 passes after re-test and 3 rejections. The 480-minute arrival window drained at minute 741.671. |
| C1/C2 mean time in system | Six baseline runs, seeds 1000–1005, 95% interval | Mean 70.556 min, t interval [48.751, 92.360] min |
| C3 mean time in system | Ten-run pilot, seeds 2000–2009, 3-minute half-width target, cap 12, 95% interval | Pilot estimate 393 runs. Twelve were performed, through seed 2011, with a final half-width of 16.580 min. The target was not met. |
| C4/C5 mean time in system | Six runs per scenario, baseline seeds 3000–3005, campaign seeds 4000–4005, 95% interval | Baseline 71.387 min, campaign 67.166 min, difference −4.222 min, Welch interval [−31.364, 22.921] min |
| C4/C5 mean rejection rate | Same campaign runs and confidence level | Baseline 4.108%, campaign 2.969%, difference −1.139 percentage points, Welch interval [−3.126, 0.847] percentage points |
| C6/C7 diagnostic playback | One baseline run, seed 42, arrival window reduced to 12 min | 86 events, 27 HTML frames, 5 exits and 0 rejections |

Both illustrated campaign intervals include zero. The demonstrated samples
do not establish a clear campaign effect on either metric.

## Notebook readiness

The [project notebook](../notebooks/project_foundation.ipynb) runs in order
from GitHub checkout and `%pip` installation through the single-run model,
C1–C7 analyses, event CSV, and Matplotlib HTML. Its output directory is
created outside the checkout, so the graph and exports leave tracked
repository files untouched.

A clean Python 3.12.14 Jupyter kernel in Codex Cloud executed all nine
code cells. The kernel began with Jupyter tooling and installed the
project requirements from the notebook's setup cell. The run verified
the import path, the analysis CSVs, vehicle-event CSV, and the 27-frame
HTML output. All eight Python example blocks in the README also executed
in the cloud terminal. The frontend callback example only defines a
callback for İrem's renderer. This was a headless notebook execution. A live Google Colab
session and browser rendering remain to be checked on the hosted runtime.

## Remaining project delivery

1. Agree on primary metrics, precision targets, and scenario comparisons
   before generating final samples. Save the configurations, seeds, run
   counts, raw tables and confidence intervals with the final results.
2. Integrate İrem's emissions-lane and second-mechanic experiment outputs
   with the C5 tables once available. Their final designs and results were
   outside this verification.
3. Connect İrem's visual frontend to C7 snapshots and test actual playback
   in Google Colab. The diagnostic count preview provides the integration
   reference.
4. Review model assumptions and simulated behavior together. Where
   observations or instructor reference values are available, use them to
   assess external validity before drawing real-world conclusions.
5. Complete the joint report and presentation with verified final results,
   agreed limitations and reproducible experiment settings.
