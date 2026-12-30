# Blockwise: planning railway maintenance blocks that survive a bad week

Railway lines must be closed for repairs. Close them badly and trains wait; postpone the work and something breaks; book too little time and
the whole week's plan falls over. Blockwise plans maintenance blocks and trains together for one Indian Railways corridor, and measures how
much more reliable a plan becomes when it takes uncertainty into account.

> **Simulated decision support.** Passenger times, station order and main distances are real. Every job, defect, crew, machine, freight train
> and overrun is simulated. The program is not connected to any railway system and cannot approve a real block.

![Dashboard](docs/img/dashboard.png)

## The answer

*How much more reliable is a plan that accounts for uncertainty, and what does it cost?*

On 20 unseen simulated weeks with 100 random disruptions each, doing **the same amount of work**:

| | Normal optimised plan | Robust plan, crews guarded | Difference (95 % CI) |
|---|---:|---:|---:|
| Disrupted weeks survived | 77.0 % | **89.0 %** | +11.9 ± 6.7 points |
| Blocks that overrun | 46.3 % | **20.3 %** | -26.0 ± 0.9 points |
| Train delay per week | 18,067 min | **15,908 min** | -2,159 ± 1,230 min |
| Booked block hours per week | **116.9 h** | 139.0 h | +22.1 ± 1.5 h |

So reliability costs about **19 % more booked line closure**. A week "survives" when no block is lost to a late crew, machine or line and every
critical job finishes on time.

If the planner may also postpone low-value work, delay halves (9,008 min) and 93.7 % of weeks survive, but only 83 % of jobs get done instead of 98 %.

![Comparison](docs/img/followup.png)

### What did not work, or worked less than hoped

- **Simple padding is a strong rival.** The normal planner with every duration padded to P80 survives 91.1 % of weeks. Statistically that equals the
  robust plans. The robust plan wins on total cost (-1,604 ± 731 against padding), not on survival.
- **The first robust version had a blind spot.** At equal workload it was not clearly more reliable than the normal plan (+5.1 ± 6.2 points). It
  protected trains but not crews. The crew guard was added afterwards and tested on *new* weeks, with the hypotheses written down first.
- **The risk model did not lower total cost clearly** (-342 ± 1,085 against giving every job the average risk).
- **Block sharing** saves about 20 h of closure a week but does not change total cost clearly.
- **For repairs after a breakdown, a simple greedy rule is as good as CP-SAT** in cost and speed. Minimal-change CP-SAT needs a third of the changes of
  a free re-solve (1.3 against 4.1 jobs) at the same cost.
- **A neural network trained on one million records** improved duration forecasts by 1.4 % over a small boosted model trained on 12,000.

All tables: [results/RESULTS.md](results/RESULTS.md). Rules fixed before testing: [docs/EXPERIMENT_PROTOCOL.md](docs/EXPERIMENT_PROTOCOL.md).

## Run it

Needs Python 3.10 or newer. In PowerShell, inside this folder:

```powershell
python -m venv .venv
.venv\Scripts\activate
pip install -e ".[dev]"
blockwise train        # about 10 seconds
blockwise serve        # then open http://localhost:8000
```

On Linux or macOS use `source .venv/bin/activate`. With Docker: `docker build -t blockwise .` then `docker run -p 8000:8000 blockwise`.

| Command | What it does |
|---|---|
| `blockwise plan --seed 7` | plans one simulated week and runs the checker |
| `blockwise demo` | rebuilds the sample week on the dashboard (about 5 minutes) |
| `blockwise experiments` | repeats every experiment (about 2 hours on 2 cores) |
| `python scripts/make_report.py` | rebuilds all tables and charts from the result files |
| `python scripts/train_gpu.py` | optional neural duration model on an NVIDIA GPU |
| `pytest` | runs the tests |

**Optional language model.** Explanations work without one. To let a local model reword them, start Ollama and set
`$env:BLOCKWISE_LLM="ollama:llama3.1"` before `blockwise serve`. Text that fails the fact check is replaced by the template. This path was tested
with fake models only, not with a live one.

**GPU.** Install PyTorch from [pytorch.org](https://pytorch.org/get-started/locally/), choosing a CUDA version that supports your card. The script was
tested on CPU; it switches to CUDA by itself.

## How it works

```mermaid
flowchart LR
  T[Public timetable<br/>109 real trains] --> G[Instance generator<br/>+ validation]
  H[Simulated history] --> R[Risk model<br/>chance of failure]
  H --> D[Duration model<br/>calibrated P10-P98]
  G --> P[Column pricing<br/>delay, buffer, risk]
  R --> P
  D --> P
  P --> S[CP-SAT<br/>normal / robust]
  G --> B[Baselines<br/>FCFS, greedy]
  S --> K{Independent checker<br/>14 rules}
  B --> K
  K --> M[Simulator<br/>100 disruptions]
  K --> U[Dashboard<br/>officer accepts or rejects]
  U -->|breakdown| RP[Re-planner]
  RP --> K
  K --> E[Explanations<br/>solver facts + official rules]
  E --> U
```

1. **Bundles.** Up to three compatible jobs at one place form a possible block.
2. **Columns.** Each bundle gets start times and booked lengths, priced in advance with prefix sums over real train paths.
3. **CP-SAT** picks the best set. Track, crew, machine and travel conflicts are written as "at most one" cliques, with travel rules added only when needed.
   All plans in the headline experiment were solved to within 0.25 % of the best possible for the generated options, in 8-33 seconds on average.
4. **Robust pricing** averages 40 imagined weeks and adds weight to the worst tenth. The solver chooses each block's buffer from calibrated ranges.
5. **The checker** shares no logic with the planners. Tests inject one fault per rule and require the right alarm. It found 0 violations in every plan
   of the experiments.

## Hard rules

No train in a blocked section. No crew or machine in two places, including travel time. OHE work only under a power block, which stops electric trains in the
whole feeding zone. Sharing only for jobs marked compatible. Critical deadlines met, or the plan is reported as invalid. Rules confirmed from official
documents and all assumptions are listed in [docs/ASSUMPTIONS.md](docs/ASSUMPTIONS.md).

## Limitations

- Results show how the methods compare **inside this simulation**. They are not forecasts for the real corridor.
- The timetable is a copy from about 2016 without running days. The third line now being built is ignored.
- Trains never use the other line, and stations always have room for waiting trains. Real delays would differ in both directions.
- Weights, failure costs and the compatibility list are assumptions. A railway engineer would have to set them.
- "Optimal" means optimal among the generated start times. Doubling them changed the objective by less than 0.1 %.
- The planner knows the true statistics of lateness and freight. In the stress test, with all jobs 20 % longer than expected, survival drops for every plan.
- The Docker image and GitHub Actions workflow are written but were not run during development.

## Project layout

```
blockwise/   planner, models, simulator, checker, API and web page
data/        real timetable extract, notes on official documents
docs/        assumptions, related work, protocol, learning guide, interview pack
results/     every result file, tables and the sample week
scripts/     data extraction, reports, GPU training
tests/       unit, brute-force, fault-injection and API tests
```

Timetable data: [datameet/railways](https://github.com/datameet/railways), CC0. Code: MIT.
