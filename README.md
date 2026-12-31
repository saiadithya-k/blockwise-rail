# Blockwise: planning railway repairs so the week does not fall apart

Track must be closed to be repaired. If one closure overruns, the crew reaches the next one late, and the weekly plan collapses. Blockwise plans these closures ("blocks") around the trains on **any main line in India** and tells you how likely the plan is to hold.

> **Simulated decision support.** Train times and train lateness are real. Every repair job, crew, machine, freight train and overrun is simulated. The program is not connected to any railway and cannot approve a real block.

![Dashboard](docs/img/dashboard.png)

**Live demo:** https://blockwise-rail.vercel.app (saved weeks, plus a live planner that solves and repairs new corridors; no login). Page and planner both run on Vercel: the page as static files, the FastAPI app as a Python function (`api/index.py`).

## Result in 30 seconds

60 unseen simulated weeks, 41 real corridors, 15 railway zones, the same work for every method:

| Way of planning | Weeks that fail | Cost per week* | Line closure booked |
|---|---:|---:|---:|
| Book what departments ask for | 69.5 % | 45,572 | 89 h |
| Optimised, no buffer | 42.1 % | 38,200 | 105 h |
| Best tuned simple rule | 29.8 % | 43,260 | 131 h |
| Optimised with padding | 17.9 % | 28,147 | 152 h |
| **Blockwise** | **8.5 %** | **27,052** | **121 h** |

<sub>*Weighted train-delay minutes plus the price of work left out. A week fails if a block is lost or a safety-critical job misses its deadline. Each rival uses the setting that made it cheapest on other corridors.</sub>

- **0 rule violations** in 960 test plans and 300 random plans, tested by a separate checker.
- **What makes the difference:** keeping crews, machines and track free until the *late* finish of each job. That alone cut failed weeks from 28 % to 10 % with no measurable extra cost.

![Results](docs/img/main.png)

### Southern Railway in depth

- **Independent test.** 72 simulated weeks on all 24 main double-line corridors of the zone, with every setting frozen from the national study: 1.3 % of weeks failed (promise: at most 15 %), at 12.9 ± 3.7 % lower cost than padding.
- **First check against real blocks.** Southern Railway announced 15 maintenance blocks with place and time in 2025-26. Among daytime starts, my delay model finds only 22 % of the alternatives cheaper than the hour really chosen (chance: 50 %, p = 0.002). Over all 24 hours it is 30 % and not significant (p = 0.06). Encouraging, not proof: few notices, all from the Chennai division.

### What did not work

- **My main research idea.** Buying less protection in easy weeks kept its promise but saved nothing measurable (1.2 ± 1.8 %, p = 0.46). It was removed.
- **The lead over padding is not certain on average**: 3.9 ± 4.1 %. It is clear on a typical corridor (7.5 ± 3.5 %) and in failed weeks (8.5 % against 17.9 %).
- **The promise breaks when the world changes.** Planned for at most 15 % failed weeks, 26 % fail if every job takes 20 % longer, and 50 % with three times more breakdowns.
- **Long lines are not solved.** Above about 200 km, 24-44 % of test weeks failed. The program then refuses to promise anything.
- **An optimiser for repairs after a breakdown** was not measurably better than a simple rule, so the simple rule runs first.
- **Forecasting real lateness** beats simple history on later days (P90 loss 9 % lower) but loses to it in two of three unseen zones.

Everything: [results](results/RESULTS.md), [technical report](docs/REPORT.md), [rules fixed before testing](docs/EXPERIMENT_PROTOCOL.md), [audit with scores](docs/AUDIT.md).

## Run it

Python 3.10 or newer. In PowerShell, inside this folder:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
blockwise train        # about 10 seconds
blockwise serve        # open http://localhost:8000 and press "Watch the 2-minute demo"
```

On Linux or macOS use `source .venv/bin/activate`. With Docker: `docker build -t blockwise .` then `docker run -p 8000:8000 blockwise`.

| Command | What it does |
|---|---|
| `blockwise plan --corridor GHY-NBQ` | plans one simulated week on any corridor and checks it |
| `blockwise southern` | runs the Southern Railway study (about 30 minutes) |
| `blockwise reproduce` | recreates every model, experiment, table and chart (two to three hours on 2 cores) |
| `blockwise experiments`, `stress`, `report`, `demo` | the single steps of `reproduce` |
| `blockwise site public` | writes a static dashboard that any free host can serve |
| `pytest` | runs the tests |

## How it works

```mermaid
flowchart LR
  T[Real timetable and lateness<br/>all India] --> C[Any corridor<br/>FROM-TO]
  C --> I[Week of jobs<br/>simulated]
  H[Simulated history] --> M[Risk model<br/>duration ranges]
  I --> P[Price every slot<br/>delay, overrun, risk]
  M --> P
  P --> S[Optimiser CP-SAT<br/>guards crews and machines]
  W[60 past weeks] --> D[Calibrated setting<br/>at most 15 % fail]
  D --> S
  S --> K{Separate checker<br/>14 rules}
  K --> U[Dashboard<br/>a person accepts or rejects]
  U -->|breakdown| R[Repair] --> K
  K --> X[Simulator<br/>measures the result]
```

1. **Any corridor.** Two station codes are enough. The route, the trains and their usual lateness come from public data.
2. **Price first, choose later.** Every possible block is priced with prefix sums over the train paths. The optimiser then picks the best set, so it sees a clean yes/no problem. Median solving time was 2.3 seconds.
3. **Ranges, not single numbers.** A calibrated model gives each job a duration range. "P90" covers 89.7 % of held-out simulated jobs.
4. **A promise for the week.** Conformal risk control picks the protection level from past weeks.
5. **Nothing is trusted.** A checker with its own code tests 14 rules. Tests break plans on purpose and demand the right alarm.
6. **Reasons.** Every planned or postponed job has reasons with numbered facts and links to official rules. An optional language model may only reword them.

## Limits

- Costs, weights, crew numbers and the list of jobs that may share a block are assumptions, all listed in [ASSUMPTIONS.md](docs/ASSUMPTIONS.md). A railway engineer would have to set them.
- The timetable is a copy from about 2016. All lines are treated as double track without diversions, and stations always have waiting room.
- The models learn from data that I simulated. Their scores show the method works, not that it would work on real records.
- No railway expert has reviewed the project yet. [Questions for one are ready](docs/EXPERT_REVIEW.md).
- The optional language model was tested with stand-ins only.

## Data and licences

Real block notices: facts from public notices of Southern Railway and press reports, each with its link in `data/southern/blocks.csv`.
Timetable: [datameet/railways](https://github.com/datameet/railways), CC0. Lateness: statistics computed from the public data of the RSTGCN paper ([arXiv 2510.01262](https://arxiv.org/abs/2510.01262)); its records are not included because they carry no licence. Code: MIT.
