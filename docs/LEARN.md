# Learn the project, part by part

Read one part, open its file, then explain it aloud without looking. Order follows how data flows through the system.

## 1. The problem in one minute

Track, overhead-electric (OHE) and signal teams need a line closed to repair it. A closure is called a **block**. Trains wait while it lasts.
If work is postponed, something may fail. If the block runs longer than booked (it **bursts**), more trains wait and the crew arrives late at
its next job. The planner decides which jobs to do, when, together with what, and how much time to book.

## 2. Data: `corridor.py`, `instance.py`, `scripts/extract_timetable.py`

- Real part: 109 trains with times at 12 stations, turned into minutes. "DN" runs from Sevagram to Ballarshah.
- Simulated part: `generate(seed)` creates 66-94 jobs. The same seed always gives the same week.
- `validate()` rejects impossible data and lists every problem at once.
- Try: `python -c "from blockwise.instance import generate; print(generate(7).jobs[0])"`

**Say it like this:** "I only had public train times, so I simulated maintenance and labelled it. Seeds make every result repeatable."

## 3. The hidden world: `world.py`

Holds the true failure probabilities and true durations. Planners may not import it, and a test reads their source code to make sure. Otherwise
the planner could cheat by knowing the answers.

## 4. Train movement: `traffic.py`

`dispatch()` moves trains through 11 sections. One train per section at a time. A train may enter only if it can leave before the block starts;
otherwise it waits until the block ends. Because each line is one-way, sections can be computed in order, so a week of about 700 trains takes
roughly 15 milliseconds. That speed is what makes thousands of simulations possible.

## 5. Pricing a block fast: `costs.py`

Simulating every possible start time would be too slow. For a closure from *t* to *u*, a train due at *e* waits *u - e*. The sum over trains is
`u * (sum of weights) - (sum of weight * e)`. With **prefix sums** both parts are subtractions, so pricing a slot takes constant time. A queue
term adds the wait while held trains leave one by one. On development data the estimate correlates 0.92 with the simulator for ordinary blocks and
0.87 for power blocks. It ran about 30 % high because trains recover some time, so it is scaled by 0.76.

## 6. Risk model: `risk.py`

Predicts the chance that an asset fails within 14 days.

- **Logistic regression** adds up weighted features and squeezes the sum into 0-1.
- **Gradient boosting** adds many small trees, each fixing earlier mistakes.
- **Calibration** asks: among assets given 20 %, do about 20 % fail? It matters because the probability is multiplied by a cost.
- Rows are split **by asset**, so the same asset never sits in both training and test data.
- The model with the lower Brier score on the calibration split is chosen. Here that is logistic regression. The simple model won, so it is used.

## 7. Duration model: `duration.py`

Gives a range, not one number. "P90 = 110 min" means 9 of 10 such jobs finish within 110 minutes.

- **Quantile regression** uses pinball loss: for P90, finishing later than predicted costs nine times more than finishing earlier.
- **Conformal calibration** then checks held-out jobs. If "P90" covered only 87 %, it is shifted until it covers 90 %. This needs no assumption
  about the shape of the errors, only that future jobs resemble past ones.

## 8. Baselines: `baselines.py`

FCFS takes requests in order and uses each section's quiet daily 3-hour window. Greedy takes urgent jobs first and joins compatible blocks.
Without baselines, "my optimiser is good" means nothing.

## 9. The optimiser: `optimise.py`

1. **Bundles**: every set of up to three compatible jobs at the same place.
2. **Columns**: a bundle + a start time + a booked length, with its price worked out beforehand.
3. **CP-SAT** chooses columns. Each is a yes/no variable. Rules: each job at most once; no overlap on a line; crews and machines in one place;
   8 hours per crew per day; critical jobs must be chosen.

All difficult train behaviour is inside the prices, so the solver sees a clean **set-packing** problem.

**Cliques.** If many options clash with each other at one moment, one rule "at most one of these" is far stronger than many pairwise rules.
Replacing pairwise ordering constraints by cliques took a test case from a 21 % gap after 30 seconds to a proven optimum in under 2 seconds.

**Lazy travel rules.** Travel-time rules are added only for crews whose travel some solution breaks. Leaving rules out can only make the problem
easier, so the lower bound stays valid.

**Optimality gap** = (best plan found - best possible bound) / best plan. "Optimal" here means optimal *among the generated columns*.

## 10. The robust plan

Same model, different prices. Each column is priced over 40 imagined weeks with random durations, late trains and extra freight. The price is
70 % average + 30 % **CVaR**, the average of the worst tenth. The solver also picks the booked length from P50, P65, P80 and P90.

**Newsvendor link.** If a booked minute costs 0.6 and an overrun minute costs 3, the best booking level alone would be 1 - 0.6/3 = 80 %. The solver
moves away from 80 % when a crew or a train path makes another length cheaper.

**Crew guard.** The first robust version forgot one thing: when a block runs long, the crew reaches its next job late. The guarded version keeps crews
and machines free until the P90 finish, although the line may be booked for less. It raised survival from 90.1 % to 93.7 % on fresh weeks, and from
71.3 % to 89.0 % when the workload is held equal.

## 11. The checker: `checker.py`

Separate code that re-tests all 14 rules on the finished plan. It shares no logic with the planners. The tests break plans on purpose (**fault
injection**) and require the right rule to fire each time.

## 12. The simulator: `simulate.py`

Every plan meets the *same* 100 random weeks. This is called **common random numbers**; it removes luck from the comparison. A late crew pushes its
next block back; beyond 30 minutes that block is refused and its jobs are lost.

## 13. Re-planner: `replan.py`

After a breakdown, blocks that started or start within two hours are frozen. Moving a published job costs 40, dropping it 150, so the solver only
changes what is worth changing. A bug worth telling in interviews: adding one urgent job once reshuffled the random samples of all jobs and caused
23 pointless moves. Giving each job its own random stream fixed it.

## 14. Four-week plan: `horizon.py`

Stage 1 gives each job a week. Stage 2 plans each week in detail. A postponed job gets more expensive to postpone again, so nothing waits for ever.

## 15. Explanations: `explain.py`

Facts from the solver get numbers (F1, F2, ...). **Retrieval** (TF-IDF) finds matching clauses of official documents. By default a template prints them.
An optional language model may reword them, but `verify()` rejects any sentence without a citation and any number that is not in the cited source.
This is RAG with a hard check at the end. The language model never plans anything.

## 16. API and dashboard: `api.py`, `web/index.html`

FastAPI serves JSON; the page draws the chart as SVG with plain JavaScript. Accept and reject write to a local log only. A plan with a rule violation
cannot be accepted.

## A 5-day study plan

Day 1: parts 1-5. Day 2: 6-8. Day 3: 9-10, the heart of the project. Day 4: 11-14 and `results/RESULTS.md`. Day 5: 15-16, the demo, then the 30 questions.
