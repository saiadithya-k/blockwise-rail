"""A reliability promise for the whole weekly plan.

Per-job safety margins ("book the P90") say nothing about the chance that a whole week holds: a week has dozens of blocks that
push each other. Here the planner is given a target instead, for example "at most 15 % of weeks may fail", and picks how
much protection to buy.

1. Dial.       A planner makes a few plans of increasing protection (the dial) for the same work.
2. Prediction. Each plan's survival is predicted by replaying it with the learned duration ranges. Easy weeks reach a high
               predicted survival with little protection, hard weeks need more.
3. Threshold.  Take the first plan whose predicted survival reaches tau.
4. Calibration. Predictions can be wrong, so tau is not set to the target. It is chosen with conformal risk control
               (Angelopoulos et al. 2022) from past weeks, using only whether each past week held or failed.

If past and future weeks are exchangeable, the average failure rate of the chosen plans is at most the target, whatever the
errors of the duration model. The guarantee is an average over weeks, not a promise for one particular week.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .execution import execute_blocks, survives

TAUS = np.round(np.concatenate([[0], np.arange(.3, .9, .05), np.arange(.9, .996, .01), [1.01]]), 3)


def predict_survival(plan, inst, bel, n: int = 200) -> float:
    """Share of imagined weeks this plan survives, using the planner's own duration model."""
    req = np.array([j.duration for j in inst.jobs], float)
    ids = [j.id for j in inst.jobs]
    return float(np.mean([survives(execute_blocks(plan, inst, dict(zip(ids, d / req))), inst) for d in bel.dur[:n]]))


def pick(predicted, tau: float) -> int:
    """First dial position whose predicted survival reaches tau; the best predicted one if none does."""
    p = np.asarray(predicted)
    ok = np.flatnonzero(p >= tau)
    return int(ok[0]) if len(ok) else int(np.argmax(p))


@dataclass(frozen=True)
class Calibration:
    target: float               # allowed failure rate
    tau: float
    bound: float                # conformal upper bound on the average failure rate at tau
    weeks: int
    certified: bool             # False: even full protection could not be certified with this history


def calibrate(predicted: np.ndarray, failed: np.ndarray, target: float) -> Calibration:
    """predicted, failed: arrays [week, dial]. failed holds 0/1 outcomes (or failure shares) of past weeks."""
    n = len(predicted)
    loss = np.array([[failed[i, pick(predicted[i], t)] for t in TAUS] for i in range(n)], float)
    loss = np.maximum.accumulate(loss[:, ::-1], axis=1)[:, ::-1]      # upper envelope: makes each loss monotone in tau
    bound = (n * loss.mean(axis=0) + 1) / (n + 1)
    ok = np.flatnonzero(bound <= target)
    k = int(ok[0]) if len(ok) else len(TAUS) - 1
    return Calibration(target, float(TAUS[k]), float(bound[k]), n, bool(len(ok)))
