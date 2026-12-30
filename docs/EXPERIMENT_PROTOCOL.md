# Experiment protocol

Written and frozen **before** the test instances were solved. All results are from simulated maintenance data.

**Question.** How much more reliable is a plan that accounts for uncertainty than a normal optimised plan, and what does
that reliability cost?

**Data split.** Development seeds 0-99 were used for debugging, delay-estimate calibration and solver settings.
Test instances use seeds 1000-1019 and were never opened before the final run. ML models train on separate seeds.

**Plans compared**

| Name | Durations | Traffic | Notes |
|---|---|---|---|
| `fcfs` | as requested | timetable | one job per block, daily 3-hour corridor window |
| `greedy` | as requested | timetable | most urgent first, joins compatible blocks |
| `normal` | model P50 | timetable | CP-SAT, no uncertainty |
| `padded` | model P80 | timetable | CP-SAT; cheap alternative to robust optimisation |
| `robust` | sampled, buffer chosen per block | sampled lateness and surprise freight | mean + CVaR 90 |
| `robust_same_workload` | as `robust` | as `robust` | must schedule at least as many jobs as `normal` |
| `robust_no_risk` | as `robust` | as `robust` | every job gets the average failure risk |
| `robust_no_duration` | requested + 20 % | as `robust` | no learned ranges |
| `robust_no_sharing` | as `robust` | as `robust` | one job per block |

**Disruption scenarios.** 100 per instance, identical for every plan (common random numbers): true durations from the hidden
world, late passenger trains, about 4 unplanned freight trains per line per day. A second set of 40 "stress" scenarios makes
every job 20 % longer than the history the models learned from.

**Definitions**

- *Delay*: arrival at the corridor exit minus arrival in the same scenario without any block, summed over trains.
- *Survives*: every critical job finishes by its deadline **and** no block has to be cancelled because crew, machine or
  track were still busy more than 30 minutes after the planned start.
- *Survives (strict)*: survives **and** no block runs more than 30 minutes past its booked end.
- *Plan changes*: jobs cancelled or started more than 15 minutes late during execution.
- *Hours saved by sharing*: sum of requested hours in a shared block minus the hours of the combined block.
- *Total cost*: weighted delay + true expected failure cost and overdue cost of undone jobs. The weights are assumptions.

**Statistics.** The instance is the unit of analysis (n = 20): scenarios are averaged within an instance first, then a 95 %
t-interval is taken over instances. Comparisons with `normal` are paired by instance.

---

## Follow-up experiment (added after seeing the main results)

The main experiment showed that `padded` survives more disrupted weeks than `robust`. Reading the model explains why: `robust` prices what an
overrun does to trains, but not that the crew then arrives late at its next block. The fix (`guarded`) keeps crews and machines free until the
P90 finish of their previous block, while the line is still booked for the length the solver chooses.

Testing the fix on the same instances would be unfair, so it uses **fresh seeds 2000-2019**, checked first only on development seeds.

*Written before running it.* Hypothesis 1: `guarded` survives more often than `robust`. Hypothesis 2: at equal workload, `guarded_same_workload`
survives more often than `normal`. Both are judged by the paired 95 % interval. The main results stay as they are.
