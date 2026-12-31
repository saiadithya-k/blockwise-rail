# Audit: version 1, version 2 and what remains

## Part 1: version 1

Reviewed as a senior ML engineer, a railway operations expert and a strict interviewer, after running all code and reading every module.

### Scores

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

### Weaknesses, ranked by how much fixing them improves the project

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

## Part 2: version 2

### Before and after each upgrade

| Upgrade | Before | After | Kept? |
|---|---|---|---|
| Real lateness | Assumed, 14 min on average | Observed daily zone statistics; 82 min at the same five stations | Yes. All version 1 results withdrawn |
| All India | 1 corridor | Any timetabled route; 41 corridors in 15 zones tested | Yes |
| Trains that join and leave | Only trains running the full corridor | All trains on any part | Yes |
| Tuned baselines, equal work | Weak greedy rule, unequal work | Same forecasts and prices, five settings, same jobs | Yes. It makes winning harder |
| Published baseline | None | Light robustness (2009) | Yes |
| Crew guard | 28 % of weeks fail without it | 10 % with it, no measurable cost change | Yes |
| Buffer chosen per block | In the solver | No measurable benefit on development weeks, solver about 5 times slower | **Removed** |
| Promise for the week, one calibrated setting | No promise | 8.2 ± 1.4 % fail, promised at most 15 % | Yes |
| Promise adapted to each week | - | Cost -1.2 ± 1.8 % against one setting | **Removed** |
| Optimiser for every repair | Always used | Not measurably better than the greedy repair | **Now only a fallback** |
| Risk model | Unclear benefit | About 9 % lower cost when work may be postponed; none otherwise | Yes, with that limit stated |
| 24-hour crew rule | Calendar day, could be cheated over midnight | Any 24 hours, tested | Yes |
| Bad inputs | Crash or silent nonsense | Impossible values replaced, logged and shown | Yes |
| Type checking | None | 31 modules clean; it caught a crash in the calibration export before release | Yes |
| Tests | 117 | 148 | Yes |

### Scores

These are my own scores, not an outside review.

| Area | v1 | v2 | Evidence | Why not higher |
|---|---:|---:|---|---|
| Problem | 8 | 8 | Official need, clear question | No user has confirmed it |
| Data | 3 | **6** | National real timetable and lateness; since 2.1 also 15 real maintenance-block notices | Every repair job and duration is still simulated; the real notices are too few to calibrate anything; timetable of about 2016 |
| Models | 4 | **7** | Calibrated ranges with a measured effect; a real-data model with its failures shown | The planning models learn data I made |
| Experiments | 5 | 9 | Fixed hypotheses, unseen corridors, Holm, ablation, a rejected idea reported | One author wrote simulator and planner |
| Safety | 7 | 8 | 0 violations in 960 test and 300 random plans; fault tests; refuses promises outside the tested range | No railway engineer has checked the rules |
| Code | 6 | 8 | Typed, logged, versioned, monitored, one command | No outside code review. Docker and CI first ran on 31 December 2026 and passed on Linux and Windows |
| Dashboard | 7 | 8 | India map, guided demo, evidence, phone layout | Not tested with users |
| Documentation | 7 | 8 | Report, learning guide, 50 questions, limits | No outside reader yet |

### Why the work stops here

Six areas reach 8. Data and Models do not, and more programming cannot fix that: both need real block records or a railway partner. Further tuning inside my own simulator would only improve results in a world I invented.

### Remaining weaknesses, ranked

1. No real maintenance records.
2. No expert has checked the rules, weights and compatibility list.
3. The promise is an average and breaks when durations shift (26 % of weeks fail with 20 % longer jobs).
4. Corridors above about 200 km: many failed weeks and no proof of optimality.
5. No single-line working, diversions or station limits, so delays are too high.
6. Lateness forecasts fail in some unseen zones.
7. The live language model has not been run.

### What real use would need

1. An agreement with a railway division and access to block, asset and crew records.
2. Rules, weights and compatible jobs set and signed by railway engineers.
3. New training and calibration on those records, then a silent trial of several months beside human planners.
4. Single-line working and station capacity in the train model.
5. Security, access control, integration, and a formal safety case approved by the railway. Until then no output may be used for a real block.

## Part 3: version 2.1, Southern Railway

| Upgrade | Before | After | Kept? |
|---|---|---|---|
| Coverage of the zone | 3 corridors, chosen by a train-count guess | 24 corridors on all main double lines, by published track lists | Yes |
| Independent test of the live setting | None | 1.3 ± 0.4 % failed weeks, promise 15 % | Yes |
| Real maintenance decisions | None | 15 notices; daytime rank 22 % (p = 0.002), 24-hour rank 30 % (p = 0.06) | Yes, as a first check |

The scores do not change. The Data score stays at 6: a handful of notices is a check, not a data set.
**Most useful next step:** let the planner cancel or shorten suburban trains, and add single-line working.
