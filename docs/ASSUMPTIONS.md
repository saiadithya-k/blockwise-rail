# Assumptions, rules and data sources

Everything about maintenance in this project is **simulated**. This file lists what is real, what is assumed, and which railway
rules were confirmed.

## Real data

| Item | Source | Notes |
|---|---|---|
| Passenger trains (109) with times at all 12 stations | [datameet/railways](https://github.com/datameet/railways), CC0 | Snapshot of about 2016. Not the current timetable. |
| Station order and coordinates | same | |
| Distances of 7 stations | Public station listings (Ballarshah 0, Chandrapur 13.7, Bhandak 37.9, Warora 60.1, Nagri 82.4, Hinganghat 99.1 km) | Other stations are interpolated by coordinates. Cross-checks: Warora-Majri 12.25 km and Tadali-Chandrapur 14.64 km in a [Central Railway progress report](https://cr.indianrailways.gov.in/uploads/files/1750160071689-PCDO%20May-2025.pdf); this project uses 12.5 and 14.6. |
| Block time demanded, granted and overrun on Wardha-Ballarshah | [UCLA 2026 report](https://rosap.ntl.bts.gov/view/dot/92542/dot_92542_DS1.pdf), pp. 30-33 | Demanded 375:15 h, granted 95:15 h, burst 21:33 h, punctuality 49 %. Used to set the scale of the simulation. |

**Why this corridor.** It lies on the Delhi-Chennai trunk, the timetable has a time for every train at every station, and it is one of
the few corridors with published figures for block demand and overruns.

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
| A1 | Both lines are plain one-directional lines. The third line now being built is ignored, and no train is sent over the other line | Delays are overstated: real controllers use single-line working |
| A2 | Unpublished station distances are interpolated | Small |
| A3 | The source has no running days. Trains with almost the same path are assumed to run on different days; a lone train runs daily | Traffic per day is approximate |
| A4 | Trains can recover up to 7 % of planned running time; speeds stay within 38-110 km/h | Changes how fast delay disappears |
| A5 | One train per block section, plus 2 min to clear. Stations always have room for waiting trains | Queues after long blocks would be worse in reality |
| A6 | Delay weights per minute: Rajdhani/Duronto 3, superfast 2, express 1.6, passenger 1.2, freight 0.6 | Changes which slots look cheap |
| A7 | OHE is switched off in fixed zones of 2-3 block sections | Real elementary sections differ |
| A8 | A signal disconnection costs each train on the other line 3 min | Small |
| A9 | Each extra job sharing a block adds 10 min | Sharing looks better or worse |
| A10 | Which job types may share a block is a hand-made list | Must come from railway engineers in real use |
| A11 | Cost of a failure (1,500-7,000 weighted delay minutes by job type) and of postponing (200-600 by priority) | Drives how many jobs are worth doing |
| A12 | A crew is booked for at most 8 h per day | |
| A13 | Crews travel at 40 km/h between section midpoints plus 20 min | |
| A14 | True durations are lognormal with rare breakdowns, scaled so total overrun is 5-23 % of booked time. Burst share derived from the UCLA report: about 1 % (SSM-DDU), 5 % (BOE-NJP, SEB-SSM) and 23 % (WR-BPQ, this corridor). The high end is therefore deliberate. 51 % of passenger trains are late by 28 min on average; about 4 unplanned freight trains per line per day | Decides how much robustness is worth |
| A15 | Control refuses a block that would start more than 30 min late | Drives the survival metric |
| A16 | Blocks starting within 2 h of a disruption can no longer be moved | |
| A17 | The 4-week assignment plans 30 % of theoretical crew hours | |
| A18 | Trains give way to a block that has started; blocks do not wait for late trains | Real controllers may delay the block instead |
| A19 | The planner knows the statistics of lateness and surprise freight, but not the actual events. It learns durations and failure risk only from simulated history | In reality these statistics must be estimated |

## Checker rules

S1 no train in a blocked section. S2 no electric train in a dead zone. S3/S4 no crew or machine in two places, including travel.
S5 OHE work only inside a power block. S6 sharing only for compatible jobs at the same place. S7 critical deadlines met, or the plan is
declared invalid. S8 no overlapping blocks. S9 block length plausible and at most 4 h. S10 every job placed once or listed with a
reason. S11 inside release time and horizon. S12 crew hours. S13 signal work only under disconnection, never on both lines at once.
S14 one train per block section, complete paths.
