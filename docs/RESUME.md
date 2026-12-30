# Resume points

Pick three. Keep the word "simulated"; it protects you in interviews.

**Blockwise: robust maintenance-block planner for an Indian Railways corridor** | Python, OR-Tools CP-SAT, scikit-learn, FastAPI, pytest

- Built a decision-support system that schedules 60-100 weekly maintenance jobs around 109 real timetabled trains on a 12-station double-line corridor, with simulated assets, crews and freight.
- Raised the share of disrupted weeks a plan survives from 77 % to 89 % at equal workload (20 unseen simulated weeks, 100 scenarios each, paired 95 % CI +11.9 ± 6.7 points) for 19 % more booked
  line time.
- Reformulated scheduling as set packing with clique constraints and lazy travel rules; plans solve to within 0.25 % of optimal in 8-33 s on average on one CPU core.
- Trained quantile models with conformal calibration for job duration (P90 coverage 89.7 % on held-out simulated jobs) and let the optimiser choose each block's time buffer.
- Wrote an independent 14-rule plan checker validated by fault injection, brute-force optimality tests and 0 violations across all experiment plans.
- Designed grounded explanations that reject any generated sentence whose citation or numbers do not match solver facts or official documents.

**One line:** Robust railway maintenance planner (CP-SAT + calibrated ML) that survives 89 % of simulated disrupted weeks against 77 % for a standard optimiser at equal workload.

**GitHub description:** Plans railway maintenance blocks that survive a bad week. Real timetable, simulated maintenance, CP-SAT, conformal ML, independent checker.

Before you publish: the project was built with an AI assistant. Study `docs/LEARN.md` until you can explain and change every part, and answer honestly if asked.
