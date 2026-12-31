# Review of existing work, and what this project adds

Last reviewed 31 December 2026. For most papers only the abstract or a preprint could be read. No code was copied from any project.

## Railway practice

- **Railway Board rolling block plan, December 2024.** Sets the 26-week, 4-week and weekly rhythm, joint planning by departments, and approval for blocks above four hours. It is a procedure, not an algorithm.
- **U. Shukla, UCLA 2026, "Track Allocation in Indian Railways".** On Wardha-Ballarshah about a quarter of the demanded block hours were granted, and overruns were about 23 % of the granted time.
- **Swedish maintenance windows** ([Trafikverket study, diva2:1998785](https://www.diva-portal.org/smash/record.jsf?pid=diva2:1998785)). Work took about 5 % longer than booked in total, while many reserved windows stayed partly unused.
- **Smart India Hackathon 2026, problem 26027** asks for automatic block planning. At least eight public repositories attempt it. Only one README could be read in full, so nothing is claimed about what the others lack.

## Planning under uncertainty

Planning trains and maintenance together under uncertainty is **not** new:

- D'Ariano, Meng, Centulio, Corman (2019), Computers & Industrial Engineering 127: stochastic planning of trains and maintenance.
- Bababeik et al. (2022), Int. J. Rail Transportation 10(5): stochastic blockage time.
- Stochastic programming for maintenance and trains, Omega 2024 ([S0305048323001639](https://www.sciencedirect.com/science/article/pii/S0305048323001639)).
- Two-stage distributionally robust optimisation of trains and maintenance, Computers & Operations Research 2025 ([S0305054825002904](https://www.sciencedirect.com/science/article/pii/S0305054825002904)).
- **Fischetti and Monaci (2009), light robustness.** Published, simple and reproducible, so it is the published baseline in the experiments here.

## Calibrated promises

- Angelopoulos, Bates, Fisch, Lei, Schuster (2022), *Conformal Risk Control* ([arXiv 2208.02814](https://arxiv.org/abs/2208.02814)): the theorem used here.
- Conformal methods inside decisions already exist: inverse conformal risk control ([2510.07750](https://arxiv.org/abs/2510.07750)), decision-calibrated sets for power systems ([2606.02081](https://arxiv.org/abs/2606.02081)), end-to-end conformal calibration for optimisation ([2409.20534](https://arxiv.org/abs/2409.20534)).

## Three possible contributions, and the choice

| Candidate | For | Against | Decision |
|---|---|---|---|
| 1. Let the solver choose each block's buffer from a calibrated range | Already built in version 1 | On six development weeks it gave no measurable benefit over one level for all, and made solving about five times slower | Built, tested, **removed** |
| 2. A reliability promise for the whole weekly plan: "at most 15 % of weeks fail", met by calibrating the planner's own prediction on past weeks | Planners think in weeks, not in P90 per job. Can be shown wrong by an experiment. Works on top of any planner | The theorem is published; needs past weeks that resemble future ones | **Chosen, tested, half confirmed** (below) |
| 3. A graph neural network that forecasts lateness across the network | Real data available | Already published by the authors of the lateness data; their raw data has no licence; does not answer the planning question | Not built |

**Outcome.** Two versions were tested on 41 corridors. *One calibrated setting* kept failures at 8.2 ± 1.4 % against a promise of 15 %. The *adaptive* version, which buys less protection in easy weeks, also kept the promise
(10.7 ± 1.5 %) but saved only 1.2 ± 1.8 % of cost, which is no measurable gain (p = 0.46). It was removed from the program; the simple version stayed. The reason is visible in the data: once crews and machines are guarded, more protection costs almost nothing, so there is little to save.

## What can be claimed

*"I applied conformal risk control to whole weekly maintenance plans and tested it on simulated work for 41 real Indian corridors. The promise held. My more ambitious adaptive version did not save anything, so I removed it. The theorem and robust maintenance planning are published. I have not found this combination for railway blocks, but my review was limited."*

Do not say "first", "novel algorithm" or "guaranteed". The promise is an average over weeks that resemble the past, inside a simulation.
