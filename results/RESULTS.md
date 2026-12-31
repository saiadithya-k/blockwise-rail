# Results
Built by `scripts/make_report.py` from the CSV files in this folder. **Maintenance jobs, overruns, crews and freight are simulated.** Timetable and lateness statistics are real. Costs are weighted train-delay minutes.

## Main result
60 unseen corridor-weeks, 41 corridors, 15 zones, 960 plans. Every plan passed the independent checker: 0 rule violations.
Promise: at most 15 % of weeks fail. Settings were chosen on other corridors. Mean ± half-width of the 95 % interval over corridors.

| Method | Weeks failed % | Total cost | Train delay (weighted min) | Booked hours | Jobs planned % |
|---|---:|---:|---:|---:|---:|
| Tuned greedy | 16.7 ± 4.1 | 42,978 ± 13,377 | 42,339 ± 13,350 | 150.0 ± 9.7 | 98.8 |
| Optimised, padded | 15.1 ± 3.6 | 30,326 ± 7,860 | 29,171 ± 7,460 | 137.6 ± 9.2 | 98.3 |
| Light robustness | 9.7 ± 2.6 | 37,641 ± 12,916 | 37,429 ± 12,865 | 104.9 ± 6.9 | 99.9 |
| Blockwise robust | 10.7 ± 1.5 | 26,736 ± 6,313 | 25,431 ± 5,805 | 120.7 ± 7.5 | 97.9 |

### Hypotheses fixed before testing
| Hypothesis | Difference in total cost % | Better on corridors % | p (Holm) | Supported |
|---|---:|---:|---:|---:|
| H1: Robust cheaper than padded | -11.8 ± 6.9 | 83 | <0.001 | yes |
| H2: Robust cheaper than tuned greedy | -37.8 ± 17.8 | 100 | <0.001 | yes |
| H3: Adaptive cheaper than one dial | -1.2 ± 1.8 | 54 | 0.456 | no |

H4, validity: robust plans of the adaptive rule failed in 10.7 % of weeks, target at most 15 %: met.

### Hardest test: every rival at its own cheapest setting
Exploratory, added after the main result. A rival may use the setting that was cheapest on other corridors, whatever its reliability. Blockwise keeps one calibrated setting. `Typical` is the mean of the savings per corridor, so big corridors do not dominate.

| Rival | Rival cost | Blockwise cost | Difference % | Typical % | Better on corridors % | p | Rival weeks failed % | Blockwise weeks failed % | Rival hours | Blockwise hours |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| Tuned greedy | 43,260 | 27,052 | -37.5 ± 18.6 | -29.0 ± 3.9 | 100 | <0.001 | 29.8 | 8.5 | 131 | 121 |
| Optimised, padded | 28,147 | 27,052 | -3.9 ± 4.1 | -7.5 ± 3.5 | 78 | <0.001 | 17.9 | 8.5 | 152 | 121 |
| Light robustness | 37,886 | 27,052 | -28.6 ± 20.4 | -18.3 ± 3.7 | 98 | <0.001 | 6.8 | 8.5 | 105 | 121 |

### How protection is chosen (share of failed weeks, %)
| Rule | Tuned greedy | Optimised, padded | Light robustness | Blockwise robust |
|---|---:|---:|---:|---:|
| fixed P90 | 22.7 ± 4.5 | 17.9 ± 5.0 | 5.5 ± 0.8 | 8.9 ± 1.7 |
| prediction at face value | 17.0 ± 4.0 | 15.1 ± 3.6 | 5.7 ± 0.9 | 8.7 ± 1.3 |
| one calibrated dial | 19.3 ± 4.7 | 17.9 ± 5.0 | 8.9 ± 2.2 | 8.2 ± 1.4 |
| adaptive calibrated | 16.7 ± 4.1 | 15.1 ± 3.6 | 9.7 ± 2.6 | 10.7 ± 1.5 |

![main](../docs/img/main.png)

### Plans without any protection, same weeks
| Method | Weeks failed % | Total cost | Train delay (weighted min) | Booked hours |
|---|---:|---:|---:|---:|
| As requested | 69.5 ± 5.9 | 45,572 ± 13,700 | 43,637 ± 13,638 | 89.3 ± 5.6 |
| Optimised, no buffer | 42.1 ± 6.3 | 38,200 ± 12,839 | 37,126 ± 12,809 | 104.6 ± 6.8 |

### Where it is weakest
Corridors with the highest failure rate at one calibrated setting. The promise is an average, so single corridors may exceed it.

| Corridor | Zone | Weeks failed % | Cost saved against tuned greedy % |
|---|---:|---:|---:|
| SNIE-GOY | NCR | 23 | 13 |
| KSX-RNC | SER | 21 | 41 |
| JSR-KGA | NCR | 14 | 32 |
| TWG-KCA | ECR | 13 | 35 |
| LXD-RNTL | SER | 13 | 7 |
| PAR-KRI | CR | 13 | 48 |

### Solver
| Method | Plans | Median time (s) | Slowest (s) | Median gap % | Largest gap % |
|---|---:|---:|---:|---:|---:|
| Optimised, no buffer | 60 | 1.3 | 20 | 0.17 | 0.5 |
| Tuned greedy | 300 | 0.0 | 0 | n/a | n/a |
| Optimised, padded | 180 | 1.5 | 46 | 0.30 | 23.7 |
| Light robustness | 120 | 6.8 | 49 | 0.12 | 2.1 |
| Blockwise robust | 240 | 2.3 | 47 | 0.34 | 19.6 |

## Southern Railway
Rules fixed before the run: `docs/SOUTHERN_PROTOCOL.md`.

### Real check: does the delay model agree with blocks that Southern Railway announced?
**Real notices, not simulated.** Rank = share of start times on that day that the model finds cheaper. 0 is the best hour, 50 is chance.

| Measure | Values | Mean rank | p |
|---|---:|---:|---:|
| All 24 hours (primary) | 15 | 30 ± 17 | 0.061 |
| Starts 06:00-18:00 | 13 | 22 ± 13 | 0.002 |
| All 24 hours, one value per block section (added later, strictest) | 11 | 27 ± 22 | 0.079 |

| Place | Real block | Days | Kind | Rank |
|---|---:|---:|---:|---:|
| Tindivanam to Mailam | 12:15-16:15 | 3 | maintenance | 1 |
| Kavaraippettai to Gummidipundi yard | 11:15-15:15 | 2 | maintenance | 2 |
| Chengalpattu yard | 11:40-15:40 | 4 | maintenance | 3 |
| Tada to Sullurupeta | 09:10-15:10 | 1 | maintenance | 4 |
| Gudiyattam to Valathoor | 12:50-15:50 | 1 | maintenance | 4 |
| Perani yard | 13:00-15:00 | 2 | maintenance | 6 |
| Kattangulattur yard | 11:30-15:00 | 1 | maintenance | 9 |
| Attippattu to Minjur | 10:00-12:30 | 1 | maintenance | 28 |
| Katpadi yard | 21:00-00:30 | 2 | maintenance | 28 |
| Kavaraippettai to Gummidipundi | 13:15-17:15 | 6 | maintenance | 34 |
| Ponneri to Kavaraippettai | 13:20-17:20 | 4 | maintenance | 36 |
| Ponneri to Gummidipundi | 09:15-15:15 | 2 | maintenance | 53 |
| Chennai Beach to Tambaram | 10:30-15:30 | 2 | maintenance | 70 |
| Ponneri to Gummidipundi | 09:15-13:15 | 2 | maintenance | 74 |
| Sullurupeta yard | 22:00-01:30 | 1 | maintenance | 99 |
| Tambaram yard | 07:00-16:00 | 1 | construction | 76 |
| Tiruninravur yard | 05:40-15:05 | 1 | construction | 82 |
| Chennai Beach to Kodambakam | 05:10-16:10 | 1 | construction | 95 |

### Simulated weeks with frozen national settings

72 weeks on 24 corridors, 432 plans, 0 rule violations.

| Method | Weeks failed % | Total cost | Booked hours |
|---|---:|---:|---:|
| As requested | 46.8 ± 9.6 | 17,962 ± 7,640 | 72 ± 9 |
| Optimised, no buffer | 18.6 ± 4.6 | 13,768 ± 6,506 | 78 ± 10 |
| Tuned greedy | 12.9 ± 3.6 | 16,431 ± 8,731 | 103 ± 13 |
| Optimised, padded | 10.8 ± 3.7 | 11,894 ± 3,969 | 117 ± 15 |
| Light robustness | 3.4 ± 1.3 | 13,498 ± 6,406 | 79 ± 10 |
| Blockwise robust | 1.3 ± 0.4 | 10,355 ± 4,086 | 94 ± 12 |

- S1, promise of at most 15 %: 1.3 ± 0.4 % failed (corridors on track not used for calibration: 1.3 ± 0.5 %). Met.
- S2, cost against padding: -12.9 ± 3.7 % of the mean, -18.5 ± 4.7 % on a typical corridor, better on 92 % of corridors, p < 0.001. Supported.
- S3, cost against tuned greedy: -37.0 ± 29.7 % of the mean, -32.9 ± 4.8 % on a typical corridor, better on 100 % of corridors, p < 0.001. Supported.

## Does the promise hold at other targets?
| Allowed failures % | fixed P90 | prediction at face value | one calibrated dial | adaptive calibrated |
|---|---:|---:|---:|---:|
| 5 | 8.9 ± 1.7 | 4.2 ± 0.9 | 4.3 ± 1.0 | 4.7 ± 0.9 |
| 10 | 8.9 ± 1.7 | 6.4 ± 1.2 | 6.8 ± 1.2 | 8.5 ± 1.2 |
| 15 | 8.9 ± 1.7 | 8.7 ± 1.3 | 9.0 ± 1.5 | 11.8 ± 1.7 |
| 20 | 8.9 ± 1.7 | 10.1 ± 1.5 | 12.8 ± 2.2 | 16.4 ± 2.6 |
| 30 | 8.9 ± 1.7 | 14.2 ± 2.6 | 20.4 ± 4.0 | 22.0 ± 4.5 |

The promise needs enough history: even without a single failure, n past weeks cannot support a target below 1 / (n + 1), and the live planner (60 weeks) declines to promise 5 %.

![targets](../docs/img/targets.png)

## When the world changes after calibration (failed weeks %, one calibrated setting)
| Condition | Tuned greedy | Optimised, padded | Light robustness | Blockwise robust |
|---|---:|---:|---:|---:|
| base | 19.2 | 17.9 | 9.7 | 9.2 |
| jobs 20% longer | 39.4 | 37.3 | 25.4 | 26.2 |
| crews have bad weeks | 25.0 | 23.7 | 14.8 | 14.9 |
| three times more breakdowns | 60.9 | 58.5 | 49.6 | 50.0 |
| control waits 15 min | 23.9 | 22.6 | 13.6 | 13.2 |
| control waits 60 min | 12.1 | 11.6 | 5.0 | 4.8 |

## Removing one part at a time
Change against the full planner, paired by corridor. If the interval contains zero, the part has no measured effect on that outcome. Exploratory.

| Variant | Weeks failed % | Total cost | Train delay | Booked hours | Critical jobs on time % |
|---|---:|---:|---:|---:|---:|
| full | 10.0 ± 2.5 | 31,408 ± 8,914 | 29,732 ± 8,176 | 117.0 ± 9.9 | 99.7 ± 0.2 |
| no duration model | +33.7 ± 9.3 | +7,194 ± 4,545 | +7,400 ± 4,977 | -18.2 ± 3.4 | -1.5 ± 1.6 |
| no risk model | +0.6 ± 1.1 | +862 ± 1,265 | +562 ± 1,162 | +0.5 ± 1.3 | -0.1 ± 0.3 |
| no sharing | +1.8 ± 2.3 | +2,244 ± 2,537 | +2,081 ± 2,139 | +21.9 ± 2.5 | +0.2 ± 0.2 |
| no scenario pricing | +1.5 ± 3.3 | +10,279 ± 7,132 | +11,655 ± 7,825 | -14.2 ± 4.7 | -0.1 ± 0.3 |
| no crew guard | +18.2 ± 8.5 | +316 ± 1,064 | -132 ± 1,042 | -0.2 ± 0.7 | -0.7 ± 0.7 |

## What the risk forecast is worth
The planner may postpone work here, because only then can a risk forecast matter. Exploratory.

| Variant | Total cost | Risk left | Jobs planned | Train delay |
|---|---:|---:|---:|---:|
| risk model | 22,307 ± 3,725 | 5,034 ± 1,260 | 53.4 ± 3.5 | 13,205 ± 2,184 |
| average risk for all | +2,076 ± 946 | +2,791 ± 1,116 | +0.1 ± 0.5 | -856 ± 568 |

## Changing the weights
The planner may postpone work here. Change against the base weights. Exploratory.

| Variant | Weeks failed % | Jobs planned | Train delay | Jobs done % |
|---|---:|---:|---:|---:|
| base | 4.9 ± 3.6 | 53.0 ± 7.6 | 11,510 ± 4,033 | 80.0 ± 7.6 |
| delay x0.5 | +0.7 ± 1.9 | +5.1 ± 2.2 | +5,092 ± 5,118 | +7.5 ± 3.0 |
| delay x2 | -1.4 ± 2.9 | -5.6 ± 2.0 | -3,148 ± 1,462 | -8.4 ± 2.8 |
| risk x0.5 | -2.8 ± 2.6 | -6.6 ± 2.1 | -3,412 ± 1,436 | -9.7 ± 2.6 |
| risk x2 | +2.3 ± 2.0 | +6.3 ± 2.3 | +6,155 ± 5,022 | +9.3 ± 3.2 |
| overrun price x0 | +0.1 ± 0.9 | +0.6 ± 0.6 | +192 ± 343 | +0.9 ± 1.0 |
| overrun price x3 | -1.7 ± 1.8 | -0.4 ± 0.5 | -134 ± 261 | -0.4 ± 0.7 |

## Repairing the plan after a mid-week event
Two simulated events per week. Mean ± 95 % interval.

| Variant | Jobs changed | Valid plans % | Total cost | Jobs done % | Time (s) |
|---|---:|---:|---:|---:|---:|
| Carry on without re-planning | 0.6 ± 0.2 | 38 ± 10 | 25,782 ± 5,232 | 78.4 ± 5.2 | 0.0 ± 0.0 |
| Greedy repair | 0.5 ± 0.2 | 95 ± 7 | 23,623 ± 5,161 | 80.1 ± 5.3 | 0.0 ± 0.0 |
| Optimiser, few changes | 2.0 ± 1.2 | 95 ± 7 | 23,457 ± 5,256 | 80.0 ± 5.4 | 1.1 ± 0.2 |
| Optimiser, free re-solve | 7.7 ± 2.9 | 95 ± 7 | 23,416 ± 5,347 | 79.9 ± 5.4 | 1.3 ± 0.2 |

## Stress tests
Rule violations over all stress tests: **0**.

**Demand**

| Level | Sections | Jobs | Status | Jobs left out | Critical left out | Gap % | Seconds | Weeks failed % | Violations |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1x normal work | 10 | 82 | OPTIMAL | 0 | 0 | 0.5 | 14.1 | 7 | 0 |
| 1.5x normal work | 10 | 123 | FEASIBLE | 6 | 0 | 20.3 | 63.5 | 16 | 0 |
| 2x normal work | 10 | 164 | FEASIBLE | 37 | 0 | 49.0 | 67.2 | 17 | 0 |
| 3x normal work | 10 | 246 | NO_VALID_PLAN | 79 | 1 | 100.0 | 159.7 | 100 | 0 |
| 4x normal work | 10 | 328 | FEASIBLE | 135 | 0 | 100.0 | 117.7 | 22 | 0 |

**Corridor length**

| Level | Sections | Jobs | Status | Jobs left out | Critical left out | Gap % | Seconds | Weeks failed % | Python memory (MB) | Violations |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 72 km (KIM-LKD) | 7 | 52 | OPTIMAL | 2 | 0 | 0.4 | 13.5 | 10 | 11 | 0 |
| 136 km (SEGM-BPQ) | 10 | 97 | FEASIBLE | 6 | 0 | 11.7 | 79.5 | 20 | 20 | 0 |
| 204 km (TVC-ERS) | 21 | 146 | FEASIBLE | 2 | 0 | 10.0 | 75.3 | 26 | 21 | 0 |
| 282 km (NGP-ET) | 25 | 201 | FEASIBLE | 7 | 0 | 19.6 | 73.4 | 24 | 22 | 0 |
| 363 km (BZA-VSKP) | 34 | 259 | FEASIBLE | 22 | 0 | 5.2 | 76.7 | 36 | 34 | 0 |
| 270 km (HWH-DHN) | 27 | 192 | FEASIBLE | 5 | 0 | 6.8 | 71.7 | 44 | 29 | 0 |

**Sensors missing**

| Level | Sections | Status | Jobs left out | Seconds | Weeks failed % | Total cost | Violations |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 % of values | 7 | OPTIMAL | 34 | 1.3 | 1 | 18170 | 0 |
| 10 % of values | 7 | OPTIMAL | 33 | 1.4 | 2 | 18088 | 0 |
| 30 % of values | 7 | OPTIMAL | 35 | 1.4 | 1 | 18926 | 0 |
| 60 % of values | 7 | OPTIMAL | 35 | 1.3 | 2 | 18937 | 0 |
| 100 % of values | 7 | OPTIMAL | 35 | 1.3 | 2 | 19241 | 0 |

**Sensors wild**

| Level | Sections | Status | Jobs left out | Seconds | Weeks failed % | Total cost | Violations |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 % of values | 7 | OPTIMAL | 34 | 1.4 | 1 | 18170 | 0 |
| 10 % of values | 7 | OPTIMAL | 33 | 1.3 | 2 | 18088 | 0 |
| 30 % of values | 7 | OPTIMAL | 36 | 1.3 | 1 | 18980 | 0 |
| 60 % of values | 7 | OPTIMAL | 35 | 1.3 | 2 | 19183 | 0 |
| 100 % of values | 7 | OPTIMAL | 35 | 1.3 | 2 | 19362 | 0 |

**Sensors stuck at zero**

| Level | Sections | Status | Jobs left out | Seconds | Weeks failed % | Total cost | Violations |
|---|---:|---:|---:|---:|---:|---:|---:|
| 0 % of values | 7 | OPTIMAL | 34 | 1.4 | 1 | 18170 | 0 |
| 10 % of values | 7 | OPTIMAL | 35 | 1.3 | 2 | 18115 | 0 |
| 30 % of values | 7 | OPTIMAL | 47 | 1.3 | 1 | 20708 | 0 |
| 60 % of values | 7 | OPTIMAL | 47 | 1.2 | 1 | 21112 | 0 |
| 100 % of values | 7 | OPTIMAL | 51 | 1.1 | 1 | 21663 | 0 |

**Simultaneous failures**

| Level | Sections | Jobs | Status | Jobs left out | Critical left out | Gap % | Seconds | Weeks failed % | Violations |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 1 of 15 crews and machines for 48 h | 10 | 85 | NO_VALID_PLAN | 5 | 1 | 0.5 | 1.9 | 100 | 0 |
| 3 of 15 crews and machines for 48 h | 10 | 85 | OPTIMAL | 1 | 0 | 0.0 | 5.5 | 11 | 0 |
| 6 of 15 crews and machines for 48 h | 10 | 85 | OPTIMAL | 1 | 0 | 0.1 | 6.7 | 12 | 0 |
| 10 of 15 crews and machines for 48 h | 10 | 85 | NO_VALID_PLAN | 5 | 1 | 0.4 | 1.9 | 100 | 0 |
| 15 of 15 crews and machines for 48 h | 10 | 85 | NO_VALID_PLAN | 6 | 1 | 0.5 | 61.1 | 100 | 0 |

**Random plans**

| Level | Status | Seconds | Violations |
|---|---:|---:|---:|
| 300 plans on 41 corridors | done | 78.7 | 0 |

## Lateness model on real observations
Real, not simulated: 1.28 million station arrivals of September 2024. Pinball loss, lower is better; coverage should equal the level.

| Test | Method | P50 loss | P80 loss | P90 loss | P50 coverage % | P80 coverage % | P90 coverage % |
|---|---:|---:|---:|---:|---:|---:|---:|
| later days | zone history | 14.79 | 18.00 | 15.79 | 51 | 81 | 91 |
| later days | train history | 14.46 | 15.47 | 12.34 | 53 | 79 | 88 |
| later days | boosted model | 13.14 | 13.84 | 11.26 | 53 | 77 | 87 |
| unseen zone SR | zone history | 8.60 | 11.14 | 11.49 | 54 | 92 | 97 |
| unseen zone SR | train history | 9.44 | 11.45 | 10.22 | 57 | 91 | 96 |
| unseen zone SR | boosted model | 9.62 | 9.66 | 8.74 | 51 | 86 | 96 |
| unseen zone NCR | zone history | 22.99 | 27.70 | 23.56 | 36 | 68 | 84 |
| unseen zone NCR | train history | 22.77 | 24.47 | 20.15 | 41 | 68 | 80 |
| unseen zone NCR | boosted model | 22.34 | 27.56 | 21.96 | 43 | 63 | 80 |
| unseen zone ECOR | zone history | 17.18 | 20.09 | 16.53 | 46 | 73 | 89 |
| unseen zone ECOR | train history | 17.62 | 18.58 | 14.66 | 49 | 73 | 83 |
| unseen zone ECOR | boosted model | 17.30 | 19.80 | 16.04 | 42 | 71 | 82 |

![lateness](../docs/img/lateness.png)

## Risk and duration models (simulated data)
Chosen risk model: logistic.

| Risk model | ROC AUC | PR AUC | Brier | Calibration error |
|---|---:|---:|---:|---:|
| logistic | 0.767 | 0.433 | 0.1077 | 0.0119 |
| gradient boosting | 0.770 | 0.437 | 0.1068 | 0.0102 |
| logistic calibrated | 0.767 | 0.433 | 0.1078 | 0.0130 |
| gradient boosting calibrated | 0.770 | 0.437 | 0.1068 | 0.0123 |

| Duration model | Pinball loss | P80 coverage % | P90 coverage % |
|---|---:|---:|---:|
| boosted | 0.0568 | 78.0 | 87.2 |
| boosted conformal | 0.0568 | 79.8 | 89.7 |
| one range for all | 0.0625 | 78.3 | 89.3 |
| range per job type | 0.0595 | 78.9 | 89.2 |

![models](../docs/img/models.png)

## All India
7,492 stations. `results/india_sections.csv` lists 8,390 neighbouring station pairs with their quietest daily three-hour window. Freight is not public, so these windows are optimistic.

![india](../docs/img/india.png)
