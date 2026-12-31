# 50 interview questions with answers

All numbers come from `results/RESULTS.md` and are from **simulated** maintenance on real corridors. Say so every time. Practise the first eight until they are automatic.

## The project

**1. Describe it in 30 seconds.**
Railways close lines for repairs. If one closure overruns, the crew is late for the next and the weekly plan collapses. I built a planner that schedules these closures around the real timetable on any Indian main line. On 60 unseen simulated weeks, 8.5 % of its weeks failed, against 42 % for a standard optimiser and 18 % for padding, with zero rule violations.

**2. What is real and what is simulated?**
Real: stations, train times from a public copy of about 2016, and lateness statistics of September 2024. Simulated: jobs, assets, crews, machines, freight and overruns, because railways do not publish them. So I compare methods. I do not predict savings.

**3. What is your main contribution?**
Two parts. Practical: keep crew, machine and track free until the late finish of a job; that cut failed weeks from 28 % to 10 % at no measurable cost. Scientific: I applied conformal risk control to whole weekly plans, so the plan carries a tested promise. The theorem is published; the application and test are mine.

**4. What did not work?**
My more ambitious version, which bought less protection in easy weeks. It kept its promise but saved 1.2 ± 1.8 %, which is nothing measurable. I had fixed that question before the test, so I removed the feature.

**5. Why did it fail?**
Once crews are guarded, extra protection costs almost nothing, so there is little to save. The four protection levels differ far more in failures than in cost.

**6. Who would use it?**
A divisional planning office, to prepare a weekly plan that a person then accepts or changes. It never controls trains and never approves anything.

**7. What is the weakest point?**
All maintenance data is mine. Real durations may be more correlated, with bad weather hitting many jobs. I tested bad crew weeks and longer jobs, and the promise breaks in some cases.

**8. Did you use AI to build it?**
Yes, an AI assistant wrote much of the code with me. I can explain each part, and I can change it here: ask me to add a rule to the checker.

## Data

**9. How do you build a corridor from two station codes?**
I collect all trains that visit both stations, take the route most of them follow, merge stations closer than 7 km and keep every train that uses any part of it.

**10. What was the biggest data error you found?**
Lateness. I had guessed 14 minutes on average. Real records showed 82 at five stations of my corridor. I withdrew all earlier results.

**11. How do you avoid leakage from the lateness data?**
The planner sees 1-15 September. The simulator uses 16-30 September.

**12. The lateness data has no licence. How do you handle that?**
I compute statistics and store only those. The records are not in my repository, and the script says where to get them.

**13. How did you create realistic overruns?**
Lognormal durations with rare breakdowns, scaled so that total overrun lies between 5 and 23 % of booked time. The upper value comes from a 2026 UCLA study of an Indian corridor. A Swedish study found about 5 %.

**14. What about freight trains?**
There is no public timetable for them. I simulate them, and I let the planner believe a wrong rate, four per day instead of an uneven five, so it cannot profit from perfect knowledge.

## Optimisation

**15. How is the problem modelled?**
As set packing. A column is a group of compatible jobs at one place with a start time and a price. CP-SAT picks columns so that each job appears once and track, crews and machines never clash.

**16. Why compute prices beforehand?**
Train delay is non-linear. With a price on every option the solver sees only yes/no choices with constant costs.

**17. How do you price a closure quickly?**
A held train waits *u - e*: reopening time minus its due time. With prefix sums of weights and of weight times entry, the total is two subtractions. A queue term is added.

**18. How good is that estimate?**
On development corridors its correlation with the full simulator is about 0.76 to 0.85, and its average is within 7 %. The final numbers always come from the simulator, not from the estimate.

**19. Why CP-SAT?**
It is free, strong on yes/no scheduling and gives a bound. I solved the same models with HiGHS, a MIP solver, and got the same optimum at similar speed.

**20. What made it fast?**
Cliques: "at most one of all options that overlap this moment" instead of many pairwise rules. Travel rules are added only when a solution breaks them. Median solve: 2.3 seconds.

**21. Why is the bound still valid when you add rules later?**
Leaving a rule out can only make the problem easier, so its best value is at least as good as the true one.

**22. What does "optimal" mean here?**
Best among the generated start times, about three per day and job. It is not optimal over all minutes.

**23. Tell me about a modelling mistake.**
To force equal work I first wrote one constraint on the total number of jobs. The gap stayed at 100 %, because one constraint tied everything together. Replacing it with a price per job brought the median gap to 0.34 %.

**24. How is the robust plan different?**
Each option is priced over 40 imagined weeks: 70 % average plus 30 % CVaR, the mean of the worst tenth. And resources stay reserved until a late quantile, called the guard.

**25. What is light robustness?**
A published method from 2009. Find the cheapest plan, then accept a slightly higher cost to buy as much slack as possible. It was very reliable in my test, 6.8 % failures, but 18 % dearer on a typical corridor.

**26. Why was light robustness expensive?**
It protects a plan priced for one typical week. Mine prices late trains and overruns directly. The ablation agrees: without scenario prices my own planner costs about a third more.

**27. What if a critical job cannot meet its deadline?**
The plan is marked "no valid plan" and names the job. The interface refuses to accept it. In the overload test this happened at three times normal work.

## Machine learning

**28. Which models do you use?**
Logistic regression for failure risk and gradient boosting for duration ranges. Both beat or matched heavier options on held-out data.

**29. Your models learn data you generated. Is that not circular?**
Yes, and I say so. It shows that the pipeline recovers a known truth, not that it works on a railway. That is why I also trained a model on real lateness and showed where it fails.

**30. How did the real-data model do?**
On later days its P90 loss was 9 % lower than each train's own history. In zones it had never seen it won in one and lost in two.

**31. Why not use that model in the planner?**
It forecasts single trains shortly before they run. A weekly plan needs the usual pattern of a zone, and the simple statistics give that.

**32. What does calibration mean?**
Among assets given 20 % risk, about 20 % should fail. It matters because the probability is multiplied by a cost.

**33. How do you get a range?**
Quantile loss, then conformal calibration: measure on held-out jobs how far each quantile is off and shift it. P90 coverage went from 87.2 to 89.7 %.

**34. Is the risk model useful?**
Only when the planner may postpone work. There it lowers total cost by 2,076 ± 946, about 9 %. When all work must be done it changes nothing measurable.

**35. Did you try deep learning?**
Yes, on a million simulated rows. It improved the loss by 1.4 % and was already at the limit set by pure randomness. I kept the small model.

## The promise

**36. Explain conformal risk control.**
Take *n* past weeks and a dial that makes failures rarer. Choose the lowest setting where *(n × average failure + 1) / (n + 1)* is at most the target. Then the expected failure rate on a new week is at most the target, if weeks are exchangeable.

**37. Why the +1?**
It assumes the worst for the week we have not seen yet. It also shows how much history you need: with 60 weeks and a few failures, 5 % cannot be promised, and my program says so.

**38. What exactly is promised?**
An average over weeks. Not every corridor: two of 41 were above 15 %, the worst at 23 %. And not after the world changes.

**39. Is that promise not too weak?**
It is weaker than people would like, and I state that. A promise for each corridor would need many past weeks from each corridor.

**40. When does it break?**
If jobs take 20 % longer, 26 % of weeks fail; with three times more breakdowns, 50 %. So a monitor compares finished jobs with their forecast and raises an alarm.

**41. And on longer corridors?**
Above about 200 km, 24-44 % of my test weeks failed, because calibration used corridors up to 136 km. The program makes the plan but gives no promise there.

## Experiments

**42. How did you keep the comparison fair?**
Same work for every method, same random weeks, tuned baselines, settings chosen on other corridors, hypotheses and main outcome written down first.

**43. Why is the corridor the unit, not the week or the scenario?**
Weeks on one corridor share trains and geography. Counting them as independent would make intervals too narrow.

**44. Which statistics did you use?**
Paired t intervals and the Wilcoxon signed-rank test, with Holm correction because I asked three questions.

**45. Is your lead over padding real?**
At the same calibrated promise it is 11.8 ± 6.9 %. If padding may use its own cheapest setting, the average lead is 3.9 ± 4.1 %, not certain; on a typical corridor it is 7.5 ± 3.5 %. The clear difference is failed weeks: 8.5 against 17.9 %.

**46. You added that last test after seeing results. Is that allowed?**
Yes, if labelled. It is marked exploratory. I added it because the planned rule had given padding a dearer setting, and it makes my result look worse, not better.

**47. What did the ablation show?**
Duration ranges and the crew guard prevent failures. Scenario pricing saves cost. Sharing blocks saves about 22 hours of closure a week but no clear cost.

## Engineering

**48. How do you know no rule is broken?**
A checker with its own code tests 14 rules after every plan. For each rule I break a plan on purpose and the right alarm must sound. 960 test plans and 300 random plans had zero violations. That is evidence inside my simulation, not a safety approval.

**49. Tell me about a bug you found.**
Crew hours were counted per calendar day, so a crew could work eight hours before midnight and eight after. Now any 24-hour window counts, with a test for exactly that case. Another: adding one urgent job reshuffled all random numbers and moved 23 other jobs. Now each job has its own random stream.

**50. What would real use need?**
Real job and duration records, rules and compatibility set by railway engineers, single-line working and station capacity, security and integration work, months of silent trial beside human planners, and formal safety approval by the railway.

## Practise by hand

- Draw the set-packing model with three jobs and two start times.
- Compute the conformal rule for 20 past weeks, 1 failure, target 10 %: (1 + 1) / 21 = 9.5 %, so it is allowed.
- Add a rule to `checker.py` and a test that breaks it.

Then ask for the mock interview.

## Extra: five questions about Southern Railway

**S1. Why did you do a second study there?**
My final setting had been calibrated on all national weeks, so it had no independent test. I froze every setting, wrote the rules down, and planned 72 new weeks on 24 corridors. 1.3 % failed; the promise was at most 15 %.

**S2. Is 1.3 % not suspiciously good?**
It shows the setting is more careful than this zone needs. The corridors are shorter and trains are less late than in many zones. It still cost less than padding, so the extra care was cheap. All of it is simulated.

**S3. Do you have any real maintenance data?**
A little. 15 maintenance blocks that Southern Railway announced, with place and time. I checked whether my delay model finds those hours cheap. In daytime yes: 22 % of alternatives are cheaper, chance is 50 %. Over 24 hours the result is not significant, p = 0.06.

**S4. Where did the model disagree with the railway?**
At Chennai Beach-Tambaram and Sullurupeta yard. The railway cancels suburban trains during blocks; my model only holds them. That is the first thing I would add next.

**S5. Which lines are missing?**
Single lines, such as Rameswaram, Karur and the Alappuzha coast, together more than half of the zone's route length. Trains in both directions share one track there, which my train model cannot represent.
