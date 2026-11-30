# Project 17 · Provisional submission checklist

The team provided the following requirements from *SENG 331 – Fall
2026 Term Project Description*, pages 1–2 and 18–19. The original PDF and
the final task-distribution document were unavailable in this workspace.
Verification below applies to these quoted requirements. Other
instructor requirements remain unverified.

| Quoted mandatory requirement | Verification |
|---|---|
| Confidence intervals for average delay in each queue, based on multiple independent replications | Verified. The [four-queue interval table](../results/baseline_queue_precision/queue_confidence_intervals.csv) uses 198 shared independent baseline replications. |
| Determine the number of replications for an error margin β and adjust the intervals for each queue | Verified. The [pilot plan](../results/baseline_queue_precision/replication_planning.csv) separates per-queue pilot estimates from the final count. All observed half-widths met the team-selected 3.5-minute target. |
| A commented and explained Jupyter notebook containing the Event Graph and the actual SimPy implementation code | Verified after execution. The [notebook](../notebooks/project_foundation.ipynb) renders the Event Graph and displays syntax-highlighted source for `config.py` and `model.py` from the checkout it executes, with an explanation of the model. |

| Area | Verified repository evidence | Instructor requirement status |
|---|---|---|
| Input distributions, resources and operating hours | [Configuration](../simulation/config.py) and [model tests](../tests/test_model.py) document inputs and verify resource use and closing. | Unverified. Confirm distributions, parameter units, service-time floor and required baseline capacities. |
| Arrival, test, adjustment, re-test and rejection logic | [Model](../simulation/model.py) and [event validation tests](../tests/test_event_logging.py) cover route and exit behavior. | Unverified. Confirm admission, same-station re-test, and termination conventions. |
| Formal event graph | [Rendered graph](../event_graph.png), [source](../simulation/event_graph.py) and [semantic tests](../tests/test_event_graph.py). | Unverified. Confirm notation, required labels and figure format. |
| Replications, precision and inference | [Methods report](ceren-methodology-and-results.md), reproducible independent samples, Student t and Welch intervals. | Other experiment-level confidence levels, metrics and precision targets remain unverified. The I5/I6 and baseline queue targets are team-selected. |
| Capacity and campaign experiments | [C4](../results/ceren_campaign/), [I5 and I6](../results/irem_experiments/) contain raw results, confidence tables, figures and seed records. | Unverified. Confirm mandatory scenarios, factor levels, outputs and any other required experiments. |
| Verification and validation | [Tests](../tests/) cover implementation invariants, seeded reproducibility, event reconstruction and integration. | Unverified. Confirm whether empirical validation or additional reference comparisons are required. |
| Report, presentation and submission | [Consolidated report](final-report.md) links the methods, results and reproducibility commands. | Unverified. Confirm report format, content, citations, presentation, naming and submission channel. |
| Visual frontend and hosted runtime | Visual components exist. A live Colab or animation acceptance check is outside this non-animation follow-up. | Unverified. Confirm whether animation is mandatory or bonus and which playback features are required. |
| Ownership and handoff | Team reports document Ceren's and İrem's contributions. | Unverified against the final agreed distribution. |

When the authoritative documents become available, map each requirement
to a specific file, test, figure or submission artifact. Use the original
wording to distinguish mandatory items from optional work.
