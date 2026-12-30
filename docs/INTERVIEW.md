# 30 interview questions with answers

Practise the first five until they are automatic. All numbers come from `results/RESULTS.md` and are from simulated data. Say so every time.

## The project

**1. Describe the project in 30 seconds.**
Railway lines are closed for maintenance in time slots called blocks. I built a planner that chooses which jobs to do, when, and how much time to book, on a
real 130 km corridor with real passenger times and simulated maintenance. It uses machine learning for failure risk and job duration, and OR-Tools CP-SAT for the
schedule. On 20 unseen simulated weeks, at the same workload, the robust plan survived 89 % of disrupted weeks against 77 % for a normal optimised plan,
for 19 % more booked line time.

**2. Why this problem?**
A 2026 UCLA report shows that on this corridor only about a quarter of the block hours demanded were granted, and overruns were about 23 % of the granted time.
The official method computes block length from rated output, one fixed number. I wanted to measure what planning with a range is worth.

**3. What is real and what is simulated?**
Real: 109 passenger trains with times at 12 stations, station order, main distances. Simulated: jobs, assets, crews, machines, freight and overruns, because
railway maintenance systems are internal. So my results compare methods. They do not predict real savings.

**4. What was your main finding?**
Reliability at equal workload costs about 22 more booked hours a week, and simple P80 padding is almost as reliable as robust optimisation. The robust plan's
advantage over padding is total cost, not survival.

**5. What is new here?**
The ideas are published; I cite D'Ariano et al. (2019). My contribution is the combination: the buffer is a solver decision fed by calibrated ranges, the plan is
checked by independent tested code, and equal-workload and padding tests show where the benefit really comes from.

## Optimisation

**6. How is the problem modelled?**
As set packing. A column is a group of compatible jobs, a start time and a booked length, with its cost computed beforehand. CP-SAT picks columns so that each job
appears at most once and track, crews and machines never clash.

**7. Why precompute costs?**
Train delay is non-linear. If each option already carries its price, the solver sees only yes/no choices with constant costs, which it handles very well.

**8. How do you price a closure quickly?**
Every held train waits *u - e*, where *u* is the reopening time and *e* its due time. With prefix sums of weights and weight times entry, the total is two subtractions.
A queue term is added. Correlation with the full simulator is 0.92 for normal and 0.87 for power blocks.

**9. Why CP-SAT and not a MIP solver or a genetic algorithm?**
It is free, strong on yes/no scheduling problems and gives a bound, so I know how far from optimal I am. A genetic algorithm gives no such proof.

**10. How did you make it fast?**
Pairwise "A before B" constraints were weak: one case still had a 21 % gap after 30 seconds. I replaced them with cliques, "at most one of all options that overlap
this moment", and it solved to optimality in under 2 seconds. Travel rules are added only when a solution breaks them.

**11. Why does adding rules later keep the bound valid?**
Leaving out a rule can only make the problem easier, so its best value is at least as good as the true one. The bound of the relaxed problem is therefore a bound for the real one.

**12. What does "optimal" mean in your results?**
Within 0.25 % of the best plan that uses the generated start times. I tested twice as many start times on 8 weeks and the objective changed by less than 0.1 %.

**13. How does the robust plan differ?**
Same model, different prices. Each option is priced over 40 imagined weeks with random durations, late trains and extra freight. The price is 70 % mean and 30 % CVaR,
the average of the worst tenth.

**14. How does the solver choose a buffer?**
It is a newsvendor trade-off. With 0.6 per booked minute and 3 per overrun minute the lone optimum is the 80 % quantile. The solver departs from it when a crew or a train
path makes another length cheaper.

**15. What if a critical job cannot meet its deadline?**
The solver proves that no plan with the generated options fits. The system then relaxes that deadline, plans the rest, marks the result "no valid plan" and names the job.
It never hides it, and the API refuses to accept such a plan.

## Machine learning

**16. Which risk model won?**
Logistic regression, by Brier score on the calibration split. On the test set gradient boosting was very slightly better (0.1068 against 0.1077). I kept the choice made
before looking at the test set.

**17. Why does calibration matter here?**
The probability is multiplied by a cost. A model that ranks well but says 40 % when the truth is 20 % would distort every trade-off. My calibration error is about 1 percentage point.

**18. How do you predict a range?**
Gradient boosting with quantile loss, then conformal calibration: on held-out jobs I measure how far each quantile must shift to cover its promised share. P90 coverage went from
87.2 % to 89.7 %.

**19. What does conformal prediction assume?**
That future jobs are exchangeable with the calibration jobs. If conditions change, coverage breaks. My stress test makes all jobs 20 % longer, and every plan gets worse.

**20. Did you try deep learning?**
Yes. A network trained on one million simulated records improved the forecast loss by 1.4 % over a small model trained on 12,000. It reached the theoretical limit, because the
rest is pure randomness. I kept the small model.

**21. How did you avoid data leakage?**
Risk data is split by asset. Test weeks use separate seeds. The true world sits in its own module, and a test fails if any planner imports it.

## Evaluation

**22. How did you compare plans fairly?**
All plans meet the same random disruptions, which removes luck. The unit of analysis is the week, not the scenario, because scenarios within a week are not independent. I report
paired 95 % intervals over 20 weeks.

**23. You added the crew guard after seeing results. Is that cheating?**
It would be if I tested on the same weeks. I kept the first results, wrote down two hypotheses, and tested on 20 new seeds. Both held.

**24. What did ablation show?**
Without the duration model, overruns rise from 19 % to 34 % and cost rises clearly. Removing the risk model or sharing did not change total cost clearly, though sharing saves about
20 hours of closure a week.

**25. Which result disappointed you?**
Two. Padding matched robust optimisation on survival. And for repairs after a breakdown, a simple greedy rule was as good as CP-SAT.

## Engineering

**26. How do you know the plans are safe?**
"Safe" is too strong for a simulation. They obey 14 coded rules, checked by separate code after every solve. I break valid plans on purpose, once per rule, and the checker must raise
the right alarm. Tiny cases are also compared with brute force.

**27. Tell me about a hard bug.**
Adding one urgent job made the re-planner move 23 other jobs. The random samples were drawn as one table, so a new column shifted everyone's numbers. I gave each job its own random
stream based on its ID, and the unnecessary moves disappeared.

**28. How do you stop the language model from inventing things?**
It is optional and never plans. It may only reword numbered facts and retrieved rules. Code then checks that each sentence has a citation and that every number appears in the cited
source. Otherwise a template is shown. I tested the guard with fake bad answers.

**29. How would this go to production?**
Connect it to the real asset and block systems, get rules and compatibility from railway engineers, fit durations on real records, add single-line working and station capacity,
then run it silently beside human planners before anyone relies on it.

**30. What would you do next?**
Model the other line as a diversion, price crew lateness directly instead of a fixed P90 guard, and test on real block records. I would also ask planners which plan changes hurt them
most, because that weight is my guess.

## Be ready for

- "Draw the set-packing model." Practise with three jobs and two start times.
- "What is CVaR?" The average of the worst cases, here the worst 10 %.
- "Did you use AI tools?" Answer honestly. Then show that you can explain and change the code, for example by adding a checker rule live.
