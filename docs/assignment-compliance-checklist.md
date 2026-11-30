# Project 17 · Provisional submission checklist

The authoritative review is blocked. The original SENG 331 Project 17
assignment and the final agreed task-distribution document were unavailable
in the repository, Git history, and accessible workspace attachments and
reference files. The README and team reports describe the implementation.
They do not establish instructor requirements or optional bonus criteria.

| Area | Verified repository evidence | Instructor requirement status |
|---|---|---|
| Input distributions, resources and operating hours | [Configuration](../simulation/config.py) and [model tests](../tests/test_model.py) document inputs and verify resource use and closing. | Unverified. Confirm distributions, parameter units, service-time floor and required baseline capacities. |
| Arrival, test, adjustment, re-test and rejection logic | [Model](../simulation/model.py) and [event validation tests](../tests/test_event_logging.py) cover route and exit behavior. | Unverified. Confirm admission, same-station re-test, and termination conventions. |
| Formal event graph | [Rendered graph](../event_graph.png), [source](../simulation/event_graph.py) and [semantic tests](../tests/test_event_graph.py). | Unverified. Confirm notation, required labels and figure format. |
| Replications, precision and inference | [Methods report](ceren-methodology-and-results.md), reproducible independent samples, Student t and Welch intervals. | Unverified. Confirm required confidence levels, metrics and precision. The 10-minute I5/I6 planning criterion is team-selected. |
| Capacity and campaign experiments | [C4](../results/ceren_campaign/), [I5 and I6](../results/irem_experiments/) contain raw results, confidence tables, figures and seed records. | Unverified. Confirm mandatory scenarios, factor levels, outputs and any other required experiments. |
| Verification and validation | [Tests](../tests/) cover implementation invariants, seeded reproducibility, event reconstruction and integration. | Unverified. Confirm whether empirical validation or additional reference comparisons are required. |
| Report, presentation and submission | [Consolidated report](final-report.md) links the methods, results and reproducibility commands. | Unverified. Confirm report format, content, citations, presentation, naming and submission channel. |
| Visual frontend and hosted runtime | Visual components exist. A live Colab or animation acceptance check is outside this non-animation follow-up. | Unverified. Confirm whether animation is mandatory or bonus and which playback features are required. |
| Ownership and handoff | Team reports document Ceren's and İrem's contributions. | Unverified against the final agreed distribution. |

When the authoritative documents become available, map each requirement
to a specific file, test, figure or submission artifact. Use the original
wording to distinguish mandatory items from optional work.
