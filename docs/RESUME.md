# Resume points, LinkedIn post and GitHub text

Keep the word "simulated". It protects you in interviews. Pick three points per application.

Live: https://blockwise-rail.vercel.app | Code: https://github.com/saiadithya-k/blockwise-rail (recruiters can open it only once it is public)

**Blockwise: reliable maintenance planning for Indian Railways corridors (simulated)** | Python, OR-Tools, scikit-learn, FastAPI, Docker, pytest

## Machine learning engineer

- Built an end-to-end planner that turns two station codes into a checked weekly maintenance plan for any Indian main line, from 382,549 public timetable stops; median solve 2.3 s.
- Cut simulated failed weeks from 42 % (standard optimiser) to 8.5 % on 60 unseen weeks across 41 corridors, with 0 rule violations in 960 plans.
- Shipped it like a product: typed Python, 159 tests, FastAPI with health and metrics, model versions, forecast monitoring that raises an alarm, one command that recreates every result.

## Data scientist

- Designed a pre-registered experiment (60 corridor-weeks, paired tests, Holm correction, corridors split for calibration) and reported a rejected main hypothesis instead of hiding it.
- Found that real trains ran about six times later than my first assumption, using 1.28 million public observations, and withdrew all earlier results.
- Trained quantile models with conformal calibration (P90 covers 89.7 % of held-out simulated jobs); removing them raised failed weeks by 34 points.

- Ran an independent test with frozen settings on 72 new simulated weeks across 24 Southern Railway corridors: 1.3 % failed weeks against a promise of at most 15 %.
- Collected 15 real maintenance-block notices and tested the delay model on them; reported honestly that the 24-hour result is not significant (p = 0.06) while the daytime result is (p = 0.002).

## Research / optimisation

- Formulated trains and maintenance as set packing with precomputed delay prices, clique constraints and lazy travel rules in CP-SAT; median proven gap 0.34 %.
- Applied conformal risk control to whole weekly plans: 8.2 ± 1.4 % of unseen weeks failed against a promise of 15 %.
- Compared with a published method (light robustness, Fischetti and Monaci 2009): 18 ± 4 % lower cost on a typical corridor at similar reliability.

## One line

Planner for railway repairs on any Indian main line: 8.5 % of simulated weeks fail instead of 42 % with a standard optimiser, tested on 41 corridors.

## LinkedIn post

> Railway lines must be closed for repairs. If one repair runs late, the crew reaches the next one late, and the whole week can fall apart.
>
> I spent this project asking: can a weekly plan come with an honest promise?
>
> Blockwise plans repair closures around the real timetable on any main line in India. The repairs themselves are simulated, because railways do not publish them.
>
> Tested on 60 unseen simulated weeks across 41 corridors:
> - 8.5 % of weeks failed, against 42 % for a standard optimiser and 18 % for simple padding
> - zero safety-rule violations in 960 plans, checked by separate code
>
> What I am proudest of is what did not work. My main research idea made no measurable difference, so I removed it. A simpler one did most of the work: keep the crew free until the late finish, not the planned one.
>
> I would love to hear from anyone who plans maintenance for a living: what did I get wrong?
>
> #MachineLearning #Optimization #Railways #Python

## GitHub description

Plans railway repairs on any Indian main line so the week holds. Real timetable, simulated maintenance, CP-SAT, conformal calibration, independent checker.

## Before you use this

The project was built with an AI assistant. Say so if asked. Study `LEARN.md` until you can explain and change every part, and use only the points you can defend.
