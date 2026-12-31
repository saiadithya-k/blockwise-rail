# A reliability promise for weekly railway maintenance plans: a simulation study on 41 Indian corridors

*Technical report, 31 December 2026. All maintenance data and all results on plans are simulated. Train times and lateness are real. This is not a peer-reviewed paper.*

## Abstract

Railway maintenance needs closures of the line ("blocks"). An overrunning block makes the crew late for the next one, so a weekly plan can collapse although each block had a time buffer. We plan blocks and trains together with a constraint solver, guard crews, machines and track up to a late finish, and set the guard level with conformal risk control so that at most a chosen share of weeks fails on average. On 60 unseen simulated weeks on 41 real Indian corridors, with equal work for all methods, 8.2 ± 1.4 % of weeks failed against a promise of 15 %. At the same calibrated promise, cost was 11.8 ± 6.9 % below optimised padding and 37.8 ± 17.8 % below a tuned greedy rule. When padding may choose its cheapest setting, the average saving shrinks to 3.9 ± 4.1 %, which is not certain, while its failed weeks are twice as many. An adaptive version that buys less protection in easy weeks gave no measurable benefit (1.2 ± 1.8 %) and was rejected. The promise fails when conditions change or corridors are much longer than those used for calibration.

## 1. Introduction

A report on Wardha-Ballarshah found that about a quarter of the demanded block hours were granted and that overruns were about 23 % of granted time (Shukla 2026). Planners usually book a fixed duration per job. A buffer per job does not answer the planner's question: *will this week hold?*

We ask: (Q1) at equal work and equal reliability, which way of planning costs least? (Q2) Can a planner promise a failure rate for the whole week, and does it help to adapt protection to each week?

## 2. Related work

Joint planning of trains and maintenance under uncertainty is established (D'Ariano et al. 2019; Bababeik et al. 2022; stochastic programming in Omega 2024; two-stage distributionally robust optimisation in Computers & Operations Research 2025). Light robustness (Fischetti and Monaci 2009) is our published baseline. Conformal risk control (Angelopoulos et al. 2022) bounds an expected loss without a model of the errors, and has been used inside optimisation for other fields. We add no theorem. We have not found conformal risk control applied to whole railway block plans, but our review was limited. See `RELATED_WORK.md`.

## 3. Data

**Real.** 7,492 stations, 5,105 trains and 382,549 stops (datameet, CC0, about 2016). Lateness statistics per zone and day from 1.28 million observations of September 2024 (RSTGCN data; only statistics kept). A corridor is any pair of stations served by a common train. The test catalogue has 41 corridors of 71 to 136 km in 15 zones, each with about 14 or more passenger trains a day and direction.

**Simulated.** About 0.6 jobs per km and week from three departments, with asset features, crews, machines, freight and durations. Durations are lognormal with rare breakdowns; total overrun lies between 5 and 23 % of booked time.

**Separation.** Planners learn lateness from days 1-15; tests use days 16-30. Planners believe in a wrong freight rate. The module with the true world cannot be imported by planners, which a test enforces.

## 4. Method

**Columns.** A column is a set of up to three compatible jobs at one place with a start time. Its price is the weighted train delay, booked time and expected overrun. With prefix sums *W* of weights and *V* of weight times entry time, trains entering between the start and the reopening time *u* cost *u·ΔW − ΔV*, plus a queue term.

**Selection.** Choose columns *x* to minimise total price plus the price of jobs left out, subject to: each job at most once; at most one active block per line and section; power and disconnection rules; crews and machines in one place with travel time; at most 8 crew hours in any 24; critical jobs before their deadline. Conflicts are cliques; travel rules are added when violated. The solver is OR-Tools CP-SAT.

**Scenario prices and guard.** Prices average 40 sampled weeks (70 % mean, 30 % CVaR at 90 %). Lines are booked to the P80 duration. Crews, machines, track and critical deadlines are kept free up to a *guard* quantile *g*.

**Promise.** Let *L(g)* be 1 if a past week fails at guard *g*, made monotone in *g*. With *n* past weeks we take the smallest *g* with *(n·mean L(g) + 1)/(n + 1) ≤ α*. If weeks are exchangeable, the expected failure rate of the next week is at most *α*. The adaptive variant applies the same rule to a threshold on the predicted survival of each plan.

**A week fails** if a block is lost (a resource is busy more than 30 minutes after the planned start) or a critical job misses its deadline.

## 5. Experiment

The protocol, the main outcome (total cost) and four hypotheses were fixed before the test weeks were solved. Every method is told to place every job. Greedy uses the same forecasts, prices and sharing as the optimiser. Each method has two to five protection levels. Levels are chosen on half of the corridors and judged on the other half, 500 times. The corridor is the statistical unit: paired t intervals, Wilcoxon tests, Holm correction. Deviations are listed at the end of `EXPERIMENT_PROTOCOL.md`.

## 6. Results

![Main results](img/main.png)

**Main comparison.** H1 (cheaper than padding) and H2 (cheaper than greedy) are supported at the same promise (both p < 0.001). H4 is met. All 960 plans passed the checker.

**Hardest test (exploratory).** If each rival takes its own cheapest setting, the difference against padding is −3.9 ± 4.1 % of mean cost and −7.5 ± 3.5 % on a typical corridor; Blockwise is cheaper on 78 % of corridors, and 8.5 % against 17.9 % of weeks fail. Light robustness fails even less often (6.8 %), but Blockwise costs 18.3 ± 3.7 % less on a typical corridor.

**Adaptive protection (H3).** Not supported: −1.2 ± 1.8 %, p = 0.46. Total cost of the robust planner varies by only about 2 % between its weakest and strongest guard, while failed weeks fall from 23 % to 4 %. When protection is nearly free there is nothing for adaptation to save.

**Which part matters.** Without the crew guard failures rise by 18.2 ± 8.5 points with no measurable change in cost. Without duration ranges they rise by 33.7 ± 9.3 points. Without scenario prices cost rises by about a third. Sharing saves 21.9 ± 2.5 closure hours. The risk forecast changes nothing measurable when all work must be done, but lowers cost by 2,076 ± 946 (about 9 %) when work may be postponed.

![Promise against reality](img/targets.png)

**Limits of the promise.** It holds for targets from 5 to 30 % on unseen corridors. With jobs 20 % longer 26 % of weeks fail; with three times more breakdowns, 50 %.

**Stress.** Work of 1.5 times the normal amount removes the proof of optimality; from twice the amount on, a fifth or more of the jobs are left out, and at three times one critical job could not be placed and the plan was declared invalid. On corridors above about 200 km 24-44 % of weeks failed. No hard rule was broken in any test. On one corridor and three weeks, cost rose by 6 % when every sensor value was missing and by 19 % when every value was wrongly zero, because a plausible zero cannot be recognised as an error. Losing a single machine for 48 hours can already make a critical job impossible; the plan is then declared invalid.

**Repair.** After a mid-week event a greedy repair (0.02 s) was as good as re-optimisation within the measured uncertainty.

**Independent test on Southern Railway.** With all settings frozen, 72 new simulated weeks on 24 corridors gave 1.3 ± 0.4 % failed weeks (promise: 15 %), 12.9 ± 3.7 % lower mean cost than padding and 37.0 ± 29.7 % lower than greedy, both p < 0.001 after Holm correction. The setting is more careful than this zone needs.

**Real block notices.** For 15 maintenance blocks announced by Southern Railway, the delay model ranks the real start at 30 ± 17 % of all start times (50 % = chance, p = 0.061, not significant) and at 22 ± 13 % of daytime starts (p = 0.002). With one value per block section the 24-hour rank is 27 ± 22 % (p = 0.079). The largest misses are places where the railway cancels suburban trains, which the model does not do.

**Real lateness.** A boosted quantile model improves P90 loss by 9 % over each train's own history on later days, and is worse in two of three unseen zones.

## 7. Threats to validity

1. Durations, crews, freight and costs are invented; another world could change the ranking.
2. The author wrote both the simulator and the planner. Wrong beliefs were built in on purpose, but the same view of the problem shapes both.
3. The timetable is about ten years old. There are no diversions and no station limits.
4. Weeks of one simulation are more alike than real weeks, so exchangeability is easier here than in reality.
5. Intervals over corridors treat overlapping random splits as fixed and do not include uncertainty in the simulator itself.
6. The final setting is calibrated on all 60 national weeks. Its only independent test is in one zone, inside the same simulator.
7. The real notices are few, come from one division and exist only where passenger trains were changed.

## 8. Conclusion

In this simulation, protecting the *next* use of a crew matters more than padding each job, and one calibrated setting gives a weekly plan an honest average promise. A cleverer adaptive rule was not worth its complexity. Real block records are needed before anything can be said about real railways.

## Reproduce

`pip install -e ".[dev]"`, then `blockwise reproduce`. Seeds are fixed. Solver time limits can cause small differences on slower machines.

## References

Angelopoulos, Bates, Fisch, Lei, Schuster (2022), Conformal Risk Control, arXiv 2208.02814. · Bababeik et al. (2022), Int. J. Rail Transportation 10(5). · D'Ariano, Meng, Centulio, Corman (2019), Computers & Industrial Engineering 127, 1315-1335. · Fischetti, Monaci (2009), Light Robustness, in Robust and Online Large-Scale Optimization, Springer. · Shukla (2026), Track Allocation in Indian Railways, UCLA. · Computers & Operations Research (2025), S0305054825002904. · Omega (2024), S0305048323001639. · RSTGCN (2025), arXiv 2510.01262.
