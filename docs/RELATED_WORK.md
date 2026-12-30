# Review of existing work, and what is new here

## What already exists

**Smart India Hackathon 2026, problem 26027.** The problem asks for automatic block planning that merges data from the track,
signal and overhead-electric systems. At least eight public repositories attempt it. One README could be read in full
([Youngmaster0304/sih26027-a-abps](https://github.com/Youngmaster0304/sih26027-a-abps)): it uses LightGBM with SHAP and OR-Tools CP-SAT on
mostly synthetic data. It does not mention uncertain durations, an independent plan checker or confidence intervals. For
[railopt-ai](https://github.com/farhanmd03/railopt-ai), [RailSetu](https://github.com/anandK-S/RailSetu),
[SIH26-RailBlock](https://github.com/Santo29SL/SIH26-RailBlock) and others only search extracts were available, so **no claim is made about
what they lack**. No code was copied from any of them.

**Railway Board rolling block plan, December 2024.** Sets the 26-week, 4-week, weekly and daily rhythm, joint planning, and Railway Board
approval for blocks above four hours. It is a procedure, not an algorithm.

**UCLA 2026, "Track Allocation in Indian Railways" (U. Shukla).** A governance study of six corridors. It shows how much block time is
refused and overrun. On Wardha-Ballarshah about a quarter of the demanded hours were granted. The part that was read contains no
optimisation model.

**Academic work.** Planning trains and maintenance together under uncertainty is *not* a new idea:

- D'Ariano, Meng, Centulio and Corman (2019), *Integrated stochastic optimization approaches for tactical scheduling of trains and
  railway infrastructure maintenance*, Computers & Industrial Engineering 127, 1315-1335.
- Bababeik et al. (2022), simultaneous scheduling of trains and track maintenance with stochastic blockage time, International Journal of
  Rail Transportation 10(5).
- Zhu and Goverde (2020), timetable rescheduling for disruptions of uncertain length, J. Rail Transport Planning & Management 15.
- Robust rescheduling of timetables and maintenance windows with distributionally robust optimisation ([TRID 2712879](https://trid.trb.org/View/2712879)).
- Conformal quantiles inside newsvendor decisions ([arXiv 2412.13159](https://arxiv.org/abs/2412.13159)).

## What this project adds

These are combinations and engineering choices, not new theory:

1. **The buffer is a decision.** The solver chooses for every block how much spare time to book, from calibrated duration ranges, instead
   of one padding rule for all.
2. **Calibrated ranges feed the optimiser.** Conformal calibration makes "P90" mean 90 % on held-out jobs before it is used for planning.
3. **Two fair counter-tests.** The robust plan is compared with simple padding, and with a version forced to do the same amount of work,
   so reliability gained by simply doing less is visible.
4. **A checker that is itself tested.** 14 rules, separate code, and one injected fault per rule.
5. **Explanations that cannot invent facts.** Every sentence must cite a solver fact or a rule, and numbers are matched to the source.

Safe wording for interviews: "I have not found a public project for this problem that combines these parts, but I only reviewed a few, and
the underlying ideas are published." Do not say "first" or "novel algorithm".
