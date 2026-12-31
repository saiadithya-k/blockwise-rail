# Audit of version 1

Reviewed as a senior ML engineer, a railway operations expert and a strict interviewer, after running all code and reading every module.

## Scores

| Area | Score | Main reason |
|---|---:|---|
| Problem | 8 | Real, official need; clear research question |
| Data | 3 | One corridor, 2016 timetable, invented running days, lateness wrong by a factor of six |
| Models | 4 | The models learn formulas written by the same author. Good scores prove little |
| Experiments | 5 | Fair scenarios and intervals, but untuned baselines, one corridor, no multiple-testing control |
| Safety | 7 | Independent checker and fault tests; no rest rule; never tested at the limits |
| Code | 6 | Clean and tested, but corridor, crews and zones are global constants; no logging or model versions |
| Dashboard | 7 | Clear chart; one corridor only, no guided story |
| Documentation | 7 | Honest and complete; no technical report |

## Weaknesses, ranked by how much fixing them improves the project

| # | Weakness | Evidence | Fix |
|---|---|---|---|
| 1 | Train lateness was guessed and is badly wrong | Assumed mean 14 min, 30 % of trains over 15 min late. Observed at five corridor stations in September 2024 (4,352 arrivals): mean 82 min, 48 % over 15 min | Use observed lateness |
| 2 | The planner knew the true statistics of lateness and freight | `sample_traffic` was shared by planner and simulator | Planner sees one half of the observed days, evaluation uses the other half; test wrong beliefs |
| 3 | Simple methods were never tuned | Greedy and FCFS booked the department's request, which is enough for only 36 % of jobs, and placed every job at any price. The optimisers used P50-P90 forecasts | Give every method the same forecasts and tune each on development data |
| 4 | One corridor | Nothing shows that results carry over | Build corridors for the whole country; test on unseen ones |
| 5 | Every train had to run the full corridor | Local trains and trains joining at junctions were dropped (only trains with all 12 stations were kept) | Allow trains to enter and leave anywhere |
| 6 | Machine learning on self-made data | Logistic regression "won" because the hidden rule is nearly logistic | Say so plainly; learn from real data where it exists; test under changed rules |
| 7 | A crew could work 8 hours before midnight and 8 hours after | Limit was per calendar day | Limit any 24 hours |
| 8 | No promise about the whole plan | P90 per job says nothing about the chance that a week holds | Original contribution: calibrate reliability at plan level |
| 9 | Reliability compared at different workloads in places | "Robust" did 83 % of jobs, "normal" 97 % | Compare at equal workload only |
| 10 | No significance control over many comparisons | Six plans, twelve metrics | Name one primary outcome; correct for multiple tests |
| 11 | Limits unknown | No test of overload, bad inputs, simultaneous failures or size | Stress suite with a reported breaking point |
| 12 | Operations: no logs, metrics, model version or typed interfaces | Code reading | Add them |

Placeholder features found: none that pretend to work. The language-model path was never run against a live model, and Docker and CI were never executed.
