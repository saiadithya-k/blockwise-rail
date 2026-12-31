# Experiment protocol, version 2

Frozen before any test week was solved. Version 1 results are withdrawn: they used wrong lateness, untuned baselines and one corridor (see
`docs/AUDIT.md`). All maintenance data is simulated. Timetable and lateness are real observations (2016 timetable, September 2024 lateness).

## Question

At equal workload and equal reliability, which way of planning blocks costs least? Can a planner promise a failure rate for the whole week?

## Test set

60 corridor-weeks: every catalogue corridor (41 corridors, 15 zones) with seed 5001, and the first 19 in alphabetical order also with seed 5002.
Development used seeds below 100 on SEGM-BPQ, GHY-NBQ, NDLS-MTJ, KRO-PRKD and KIM-LKD. Hidden durations, lateness (days 16-30 of the month) and
surprise freight are never shown to a planner. Planners learn lateness from days 1-15 and believe in a wrong freight rate (4 instead of an uneven 5 per day).

## Methods and their protection dials

| Method | Dial | Note |
|---|---|---|
| `requested` | none | greedy with the department's requested times, as version 1 |
| `greedy` | booked quantile 0.5, 0.65, 0.8, 0.9, 0.97 | tuned: same forecasts, prices and sharing as the optimiser |
| `normal` | none | CP-SAT, P50 |
| `padded` | booked quantile 0.7, 0.85, 0.95 | CP-SAT |
| `light` | weight 1, 4 | light robustness, Fischetti and Monaci 2009, weighted form |
| `robust` | guard quantile 0.6, 0.75, 0.9, 0.97 | CP-SAT over sampled weeks |

Every method is told to schedule every job. A job that no method can fit is left out and charged at its postponement cost, so nobody gains by doing
less work. (Changed after a development run, before any test week: "at least as many jobs as `normal`" had let workloads differ.)

## Reliability

A week fails if a block is lost (crew, machine or track still busy more than 30 minutes after its planned start) or a critical job misses its deadline.
Failure rates use 200 duration scenarios per plan; train delay uses 40 full train simulations.

Target: at most 15 % of weeks fail. Four selection rules per method: fixed dial ("P90"), the planner's own prediction taken at face value, conformal
calibration of one dial for all weeks, and conformal calibration of the prediction threshold (this project's method). Each history week contributes a
single 0/1 outcome, as real history would. Corridors used for calibration are never used for testing: 500 random splits by corridor, half and half.

## Hypotheses

Primary outcome: total cost per week = weighted train delay + true failure risk and overdue cost of jobs not done. Unit of analysis: corridor (weeks of one corridor are averaged). Tests: Wilcoxon signed-rank, two-sided,
Holm correction over H1-H3, with paired 95 % t-intervals.

- **H1** `robust` costs less than `padded` when both are set to the same target by the same calibration.
- **H2** `robust` costs less than tuned `greedy`, same condition.
- **H3** For `robust`, adaptive calibration costs less than one calibrated dial for all weeks.
- **H4** (validity, not a significance test) Average failure of the adaptive rule on unseen corridors is at most 15 %.

Secondary: booked hours, survival under changed conditions, ablations, re-planning, weight sweep. These are exploratory and labelled so.

## What happened (added after the run)

- **Machine.** The run was started on a cloud machine that other work was slowing down. It was stopped after 17 weeks and all 60 weeks were run again on one laptop (Core i7-14700HX, 4 processes). This was decided before any result was read.
- **H1 supported, H2 supported, H3 not supported, H4 met.** Numbers: `results/RESULTS.md`.
- **Analysis changes made before results were read.** The table of changed conditions first calibrated on the same weeks it judged. It now calibrates on other corridors only.
- **Added after results were read, so exploratory.** (1) The test of rivals at their own cheapest setting, because the calibrated rule had given padding a setting that made it dearer. (2) The test of the risk forecast when work may be postponed.
- **Consequence.** The adaptive rule was removed from the program. The live setting is calibrated on all 60 weeks, so it has no independent test of its own; its evidence is the half-and-half test above.
