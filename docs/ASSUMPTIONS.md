# Assumptions, rules and data sources

Everything about maintenance in this project is **simulated**. This file lists what is real, what is assumed, and which railway
rules were confirmed.

## Real data

| Item | Source | Notes |
|---|---|---|
| Stations (7,492), trains (5,105) and stops (382,549) | [datameet/railways](https://github.com/datameet/railways), CC0 | Snapshot of about 2016. Not the current timetable |
| Running days for 1,642 trains, and how late trains ran per zone and day in September 2024 | Statistics computed from the [RSTGCN data set](https://github.com/KoyenaChowdhury) (arXiv 2510.01262), 1.28 million observations | The data set has no licence. Only totals and quantiles are stored here, never its records |
| Block time demanded, granted and overrun on Wardha-Ballarshah | [UCLA 2026 report](https://rosap.ntl.bts.gov/view/dot/92542/dot_92542_DS1.pdf), pp. 30-33 | Demanded 375:15 h, granted 95:15 h, burst 21:33 h. Used to set the scale of overruns |

A 2026 timetable (RailGrid) was found and **not used**: it was collected from a commercial site and its licence is unclear.

**Corridors.** `corridor.py` finds the route between two stations from the trains that run it. Distances come from station coordinates, times 1.055 for curves.
Stations closer than 7 km are merged. 41 corridors in 15 zones form the test catalogue.

## Rules confirmed in official documents

| ID | Rule | Source | How it is used |
|---|---|---|---|
| R1 | Work is planned as a 26-week, 4-week and weekly rolling plan; the weekly plan is approved by the DRM by Saturday | [Railway Board letter 2020/Track-III/TK/2, Dec 2024](https://indianrailways.gov.in/railwayboard/uploads/directorate/tracks/Track_2/2024/Joint%20Procedure%20Order.pdf), 1.0-2.0 | Weekly and 4-week planners; a person accepts or rejects |
| R2 | Departments' needs are planned together so one section is not blocked separately for each | [ER Operating Manual Ch. 22](https://er.indianrailways.gov.in/cris//uploads/files/1707721065395-OM%202013_%20CS_01.pdf), cl. 3-6, 8 | Block sharing |
| R3 | Traffic blocks above 4 hours are mega blocks and need Railway Board approval | same letter, 1.1 | Hard cap of 240 min |
| R4 | Block length comes from rated output of crews and machines | ER Operating Manual Ch. 22, cl. 10 | What baselines book |

The letter covers planned work and says routine daily maintenance is outside the 26-week plan; the 4-week plan includes it.

## Rules seen only in search extracts of official documents

The full pages could not be opened during development. Read the originals before relying on them.

| ID | Rule | Source |
|---|---|---|
| R5 | A power block closes a section to electric trains only; others may pass with a caution order | AC Traction Manual Vol. II Part I, Ch. 6 |
| R6 | Work on dead OHE or within 2 m of live OHE needs a permit to work | ACTM para 20334, quoted in a Central Railway safety circular (2023) |
| R7 | S&T staff hand a disconnection memo to the station master, who obtains the controller's permission | East Central Railway JPO, 2.1-2.2 |
| R8 | An integrated block is used when several agencies work in one block section | North Western Railway SR 4.65(2) |

## Assumptions

| ID | Assumption | Effect if wrong |
|---|---|---|
| A1 | Every corridor is two one-directional lines. Corridors were kept only if about 14 or more trains a day run each way. Third lines are ignored, and no train is sent over the other line | Delays are overstated: real controllers use single-line working |
| A2 | Distances are estimated from coordinates | Small for planning, wrong for exact locations |
| A3 | Trains without observed running days get a pattern: near-identical trains share the week, single trains run daily | Traffic per day is approximate |
| A4 | Trains can recover up to 7 % of planned running time; speeds stay within 38-110 km/h | Changes how fast delay disappears |
| A5 | One train per block section, plus 2 min to clear. Stations always have room for waiting trains | Queues after long blocks would be worse in reality |
| A6 | Delay weights per minute: Rajdhani/Duronto 3, superfast 2, express 1.6, passenger 1.2, freight 0.6 | Changes which slots look cheap |
| A7 | OHE is switched off in fixed zones of 2-3 block sections, and every corridor is electrified | Real elementary sections differ |
| A8 | A signal disconnection costs each train on the other line 3 min | Small |
| A9 | Each extra job sharing a block adds 10 min | Sharing looks better or worse |
| A10 | Which job types may share a block is a hand-made list | Must come from railway engineers in real use |
| A11 | Cost of a failure (1,500-7,000 weighted delay minutes by job type) and of postponing (200-600 by priority) | Drives how many jobs are worth doing |
| A12 | A crew is booked for at most 8 h in any 24 hours | Real duty rules also set rest periods |
| A13 | Crews travel at 40 km/h between section midpoints plus 20 min | |
| A14 | True durations are lognormal with rare breakdowns, scaled so total overrun is 5-23 % of booked time (from the UCLA report). A Swedish study found about 5 %, so the high end may be pessimistic elsewhere | Decides how much robustness is worth |
| A15 | Control refuses a block that would start more than 30 min late | Drives the survival metric |
| A16 | Blocks starting within 2 h of a disruption can no longer be moved | |
| A17 | The 4-week assignment plans 30 % of theoretical crew hours | |
| A18 | Trains give way to a block that has started; blocks do not wait for late trains | Real controllers may delay the block instead |
| A19 | The planner sees lateness of 1-15 September; tests use 16-30 September. It believes 4 unplanned freight trains run per line and day; the truth varies around 5. Durations and failure risk are learned from simulated history only | More honest than version 1, still kinder than reality |
| A20 | Crews and machines grow with corridor length: about one crew per department for every 45-65 km | Sets how tight the week is |
| A21 | About 0.31 jobs per km of track and week (0.62 per km of double line), equal on all corridors | Real demand depends on age and traffic |
| A22 | Lateness at a corridor is the zone's daily lateness, scaled by its stations' own average | Ignores that one late train delays the next before it arrives |
| A23 | Trains are held, never cancelled. Real notices of Southern Railway show suburban trains being cancelled or cut short during blocks | Delays on suburban lines are too high |
| A24 | Double track in the Southern Railway study follows Wikipedia tables, not an official list. Extra lines near Chennai are ignored | Delays near Chennai are too high |

## Checker rules

S1 no train in a blocked section. S2 no electric train in a dead zone. S3/S4 no crew or machine in two places, including travel.
S5 OHE work only inside a power block. S6 sharing only for compatible jobs at the same place. S7 critical deadlines met, or the plan is
declared invalid. S8 no overlapping blocks. S9 block length plausible and at most 4 h. S10 every job placed once or listed with a
reason. S11 inside release time and horizon. S12 at most 8 crew hours in any 24 hours, also across midnight. S13 signal work only under disconnection, never on both lines at once.
S14 one train per block section, complete paths.
