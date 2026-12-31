# Learn the project, part by part

Read one part, open its file, then explain it aloud without looking. The order follows the data. Parts marked **new** came with version 2.

## 1. The problem in one minute

Track, overhead-electric (OHE) and signal teams need a line closed to repair it. A closure is a **block**. Trains wait while it lasts. Postponed work may lead to a failure. If a block runs longer than booked (it **bursts**), more trains wait and the crew arrives late at its next job. The planner decides which jobs to do, when, together with what, and how much time to keep free.

## 2. All India (new): `corridor.py`, `scripts/build_india.py`

- Any two stations on one route become a corridor. The program looks at all real trains between them and takes the route most of them use.
- Stations closer than 7 km are merged, because a block section needs some length.
- Trains may join and leave anywhere. Version 1 dropped every train that did not run the whole corridor, so it saw too little traffic.
- `Corridor` is one object that holds everything. Version 1 used global constants, which is why it only knew one line.
- Try: `blockwise plan --corridor GHY-NBQ`

**Say it like this:** "I replaced global constants with one corridor object. That turned a demo of one line into a tool for the country."

## 3. Real lateness (new): `traffic.py`, `data/india/lateness.csv`

Version 1 guessed that trains are about 14 minutes late on average. Real records of September 2024 showed 82 minutes at five stations of that corridor. The planner now learns from days 1-15 and is tested with days 16-30, so it never sees the answers.

**Lesson:** a wrong input can make every clever part after it worthless. Check inputs against reality first.

## 4. The hidden world: `world.py`, `instance.py`

`generate(seed, corridor=...)` creates a simulated week of jobs. The true failure chances and durations live in `world.py`. Planners may not import it, and a test reads their source code to make sure.

## 5. Train movement: `traffic.py`

`dispatch()` moves trains through the sections. One train per section at a time. A train enters only if it can leave before the block starts; otherwise it waits until the block ends. Each line is one-way, so sections can be computed in order, which is fast.

## 6. Pricing a block fast: `costs.py`

For a closure from *t* to *u*, a train due at *e* waits *u - e*. The sum over trains is `u * (sum of weights) - (sum of weight * e)`. With **prefix sums** both parts are subtractions, so a price takes constant time however many trains there are. A queue term adds the wait while held trains leave one by one.

## 7. Risk and duration models: `risk.py`, `duration.py`

- The risk model gives the chance that an asset fails within 14 days. **Calibration** matters because the chance is multiplied by a cost: among assets given 20 %, about 20 % should fail.
- The duration model gives a range. "P90 = 110 min" means 9 of 10 such jobs finish within 110 minutes. It uses **quantile regression**, then **conformal calibration**: check on held-out jobs how often each range was right and shift it.
- Both learn from data I simulated. Good scores show that the method works, not that it would work on a real railway.

## 8. A model on real data (new): `scripts/lateness_model.py`

This one forecasts real train lateness. It is tested on later days and on whole zones it never saw. It beats simple history on later days, and it **fails** in North Central zone, where a train's own history is better. Showing where a model fails is worth more in an interview than one good average.

## 9. Fair baselines (new): `baselines.py`

Version 1 compared a strong optimiser with a weak simple rule. Now the greedy rule gets the same forecasts, prices and block sharing, and its protection level is tuned. The published baseline is **light robustness** (Fischetti and Monaci 2009): first find the cheapest plan, then give up a little cost to buy as much slack as possible.

**Say it like this:** "A baseline you did not tune is a straw man."

## 10. The optimiser: `optimise.py`

1. **Bundles**: every set of up to three compatible jobs at one place.
2. **Columns**: a bundle + a start time, with its price worked out beforehand.
3. **CP-SAT** chooses columns. Each is a yes/no variable. This is **set packing**.

**Cliques.** One rule "at most one of these overlapping options" is far stronger than many pairwise rules. **Lazy travel rules** are added when a solution breaks them; leaving rules out only makes the problem easier, so the bound stays valid. **Gap** = how far the plan can be from the best plan made of these columns.

**Equal workload (new).** Doing less work makes any plan look reliable. So every method must place every job, and a job left out costs extra. I first wrote this as one rule on the total number of jobs; the solver could then prove nothing. A price per job fixed it, because each column carries its own share.

## 11. The robust plan and its dial

Same model, different prices: each column is priced over 40 imagined weeks (70 % average + 30 % **CVaR**, the mean of the worst tenth). The **guard** keeps the crew, the machine and the track free until, say, the P90 finish. The guard level is the **dial**: higher means safer and more expensive.

## 12. The main contribution (new): `reliability.py`

A P90 buffer per job says nothing about the whole week, because dozens of blocks push each other. So the planner gets a target for the week: "at most 15 % of weeks may fail".

1. Take past weeks. For each one, note whether the plan failed at each dial position.
2. Choose the lowest dial with `(n * average failure + 1) / (n + 1) <= target`, where *n* is the number of past weeks. The "+1" pays for the one week we have not seen. This is **conformal risk control**.
3. Plan the new week with that dial.

**What it promises:** on average over weeks like the past ones, at most 15 % fail, even if the duration model is biased. In the test 8.2 % failed. **What it does not promise:** anything about one special week, a changed world, or corridors longer than those tested. The program then says "no promise" by itself.

**The idea that failed.** My first version predicted how safe each plan is and bought less protection in easy weeks. It kept the promise but saved nothing measurable (1.2 ± 1.8 %). I had written that question down before the test, so I had to accept the answer and removed it. Reason: with the crew guard on, extra protection is almost free, so there is nothing to save.

**What worked best was simpler.** Guarding crews, machines and track until the late finish cut failed weeks from 28 % to 10 % without measurable cost. The cause of a failed week is mostly the *next* block, not the late one.

## 13. The checker: `checker.py`

Separate code that tests 14 rules on the finished plan. It shares no logic with the planners. Tests break plans on purpose (**fault injection**) and require the right rule to fire. New: 8 crew hours in *any* 24 hours. Version 1 counted per calendar day, so a crew could work 8 hours before midnight and 8 after.

## 14. Simulator: `simulate.py`, `execution.py`

All plans meet the *same* random weeks (**common random numbers**), which removes luck from the comparison. A late crew pushes its next block; beyond 30 minutes control refuses it and the job is lost.

## 15. Repair and four-week plan: `replan.py`, `horizon.py`

After a breakdown, blocks that start within two hours are frozen. The quick greedy repair runs first (0.02 s). The optimiser is used only if that plan is not valid, because on 42 simulated events it was not measurably better. The four-week plan first gives each job a week and then plans each week.

## 16. Scientific proof (new): `experiments.py`, `docs/EXPERIMENT_PROTOCOL.md`

- Hypotheses and the main outcome were written down **before** the test weeks were solved.
- The **unit is the corridor**, because two weeks on one line are not independent.
- **Paired** tests compare methods on the same corridor. **Wilcoxon** needs no bell curve. **Holm** makes the test stricter, because three questions give three chances to be lucky.
- Settings are chosen on half of the corridors and judged on the others.

## 17. Breaking it on purpose (new): `stress.py`, `inputs.py`

More work, longer lines, missing or wild sensor values, many failures at once, random plans. `inputs.py` replaces impossible values and says so. A value that is wrong but plausible, such as a sensor stuck at zero, cannot be detected this way: with every value stuck at zero, cost rose 19 %, against 6 % when every value was missing.

**Breaking points:** from about 1.5 times normal work the solver can no longer prove its plan is good; above about 200 km, 24-44 % of weeks fail; losing one machine for two days can make a critical job impossible. Even then no hard rule was broken: the plan is declared invalid instead.

## 18. Running it like a product (new): `api.py`, `log.py`, `monitor.py`, `models.py`

FastAPI with typed requests, a health page and counters; structured logs; every trained model gets a version from its data. `monitor.py` compares finished jobs with their forecasts and raises an alarm when the ranges stop being right. That alarm matters because the promise in part 12 depends on it.

## 19. Explanations: `explain.py`

Solver facts get numbers (F1, F2). **Retrieval** (TF-IDF) finds matching clauses of official documents. A template prints them. An optional language model may reword them, but code rejects any sentence without a source and any number that is not in the source. The language model never plans.

## Ideas that were tested and removed

- **Protection that adapts to each week**: kept its promise, saved nothing measurable, needed up to four solves.
- **A buffer chosen per block**: no measurable benefit over one level on six development weeks, and about five times slower.
- **A neural duration model** trained on a million simulated rows: 1.4 % better than a small model trained on 12,000. Not worth it.

Being able to explain why something was removed shows more judgement than another feature.

## Study plan

Day 1: parts 1-6. Day 2: 7-9. Day 3: 10-12, the heart. Day 4: 13-16 and `results/RESULTS.md`. Day 5: 17-19. Day 6: the 50 questions. Day 7: the mock interview.

## 21. How it runs online: `api/index.py`, `vercel.json`

**Frontend** is the page (`index.html` and saved results): plain files, no computing. **Backend** is the FastAPI program that solves. Both sit at one address; everything under `/api/` goes to the backend.

**Serverless** means no computer waits for you all day. Vercel starts the program when a request comes and stops it later. The first request after a pause is slower. This is a **cold start**.

**Stateless** is the rule that follows. Two requests can reach two different copies, so a copy may never have seen your plan. The page therefore sends the plan with the repair request. The server does not trust it: it rebuilds the same week from the corridor and week number, then runs the full safety check, and refuses a plan that breaks a rule.

**A real bug to talk about.** The host first installed a newer scikit-learn than the one that saved the models. The program noticed and retrained at every start. Pinning the exact versions fixed it.

## 20. Southern Railway (version 2.1): `southern.py`, `docs/SOUTHERN_PROTOCOL.md`

**Why a second study?** In the national study the final setting was calibrated on all 60 weeks, so nothing was left to test it on. Southern Railway gave new corridors. The settings were **frozen** first, then 72 new weeks were planned. This is called **external validation**.

**What came out.** 1.3 % failed weeks instead of the promised 15 % or less. That sounds perfect, but it also says that the setting is too careful for this zone. I did not lower it afterwards, because then the test would no longer be independent.

**Real blocks.** Southern Railway publishes notices such as "Tindivanam to Mailam, 12:15 to 16:15". For each one the program prices the same closure at all 96 quarter-hours of that day and asks: how many start times would have been cheaper? If the model knew nothing, the answer would be 50 % on average.

- All 24 hours: 30 %, p = 0.06. **Not significant.**
- Daytime only: 22 %, p = 0.002.
- Strictest version, one value per block section: 27 %, p = 0.08.

**Say it like this:** "The first real check points in the right direction, but 15 notices from one division are not proof." Never say "validated on real data".

**Two lessons from the misses.** Real controllers cancel suburban trains; my model only delays them. And some real blocks last six hours; my planner stops at four.
