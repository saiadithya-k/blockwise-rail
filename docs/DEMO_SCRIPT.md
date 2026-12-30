# 3-minute demo script

Start `blockwise serve` before recording and open http://localhost:8000. Speak slowly; about 380 words.

**0:00-0:25, header.** "Railways close lines for repairs. If a repair runs long, trains wait and the crew is late for its next job. This is Blockwise, a planner I built for a real 130
kilometre corridor. Passenger times are real. All maintenance data is simulated, and it never controls trains."

**0:25-0:55, chart.** "Stations run down the left, time runs across. Each line is a train, each coloured box is a closed section. This box has three colours: track, overhead-electric and signal
teams share one closure. The hatched part is the buffer. The solver chose its length for this block."
*Tick "Show one disrupted week".* "Red shows where work ran past its booking in one random week."

**0:55-1:25, a job.** *Click a block.* "Why here? The panel lists facts from the solver: the failure risk, the expected and the bad-case duration, and why cheaper slots were not possible.
Each line has a source. Rules link to the official document. An officer accepts or rejects. That only writes to a local log."

**1:25-1:50, repair.** *Click "Show repaired plan on the chart".* "A tower wagon breaks down for 35 hours. The re-planner keeps 65 jobs in place and moves eight. A separate checker verifies
all 14 rules again."

**1:50-2:15, what if.** *Raise the overrun price, press Solve.* "Planners can change priorities. If overruns become more expensive, blocks get longer buffers." *(Solving can take 30
seconds: cut the video here.)*

**2:15-2:50, results.** *Scroll to the 20 weeks.* "One week proves nothing, so I tested 20 unseen weeks with 100 disruptions each. At the same workload, the robust plan survived 89 percent
of disrupted weeks against 77 for a normal optimised plan. The price is 19 percent more booked closure time. Simple padding came close, and I report that too."

**2:50-3:00, close.** "Python, OR-Tools, scikit-learn and FastAPI, with more than a hundred tests. The code and all results are in the repository."
