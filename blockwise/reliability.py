"""A reliability promise for the whole weekly plan.

Per-job safety margins ("book the P90") say nothing about the chance that a whole week holds: a week has dozens of blocks that
push each other. Here the planner is given a target instead, for example "at most 15 % of weeks may fail".

`calibrate_dial` is what the program uses. The dial is the guard level of the robust planner. Past weeks show how often plans at
each dial position failed. Conformal risk control (Angelopoulos et al. 2022) turns that into the lowest setting whose average
failure rate on a new week is at most the target, if past and future weeks are exchangeable. The promise is an average over
weeks, not a statement about one particular week.

`calibrate` is the more ambitious version: a threshold on the predicted survival of each plan, so that easy weeks buy less
protection than hard ones. In the national experiment it kept its promise too but saved nothing measurable, and it needs up to
four solves instead of one. It is kept only so that the experiment can be repeated.
"""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass

import numpy as np

from .config import RESULTS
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


DIALS = (.6, .75, .9, .97)


@dataclass(frozen=True)
class Dial:
    target: float               # allowed failure rate
    dial: float                 # guard level of the robust planner
    bound: float                # conformal upper bound on the average failure rate
    weeks: int
    certified: bool


def calibrate_dial(failed: np.ndarray, dials, target: float) -> Dial:
    """failed: one outcome per past week and dial position, dials in rising order of protection."""
    n = len(failed)
    loss = np.maximum.accumulate(np.asarray(failed, float)[:, ::-1], axis=1)[:, ::-1]
    bound = (n * loss.mean(axis=0) + 1) / (n + 1)
    ok = np.flatnonzero(bound <= target)
    k = int(ok[0]) if len(ok) else len(dials) - 1
    return Dial(target, float(dials[k]), float(bound[k]), n, bool(len(ok)))


def saved_calibration(target: float) -> Dial:
    """Setting learned from the national test weeks (results/calibration.json): the strictest listed target that covers
    the wish. Without that file nothing is promised."""
    f = RESULTS / "calibration.json"
    rows = [Dial(**r) for r in json.loads(f.read_text())] if f.exists() else []
    ok = [r for r in rows if r.target <= target + 1e-9]
    return max(ok, key=lambda r: r.target) if ok else Dial(target, DIALS[-1], 1.0, 0, False)


def save_calibration(rows: list[Dial]) -> None:
    (RESULTS / "calibration.json").write_text(json.dumps([asdict(r) for r in rows], indent=1))


def plan_for_target(inst, target: float = .15, **kw):
    """Robust plan at the calibrated guard level. The promise was tested for full workload, standard weights
    and corridors up to the longest catalogue corridor. Outside that range the plan is made, but nothing is promised."""
    from .config import PlannerConfig, Weights
    from .instance import JOBS_PER_KM
    from .optimise import Beliefs, robust
    cal = saved_calibration(target)
    plan = robust(inst, cal.dial, **kw)
    from .corridor import catalogue
    known = inst.net.km[-1] <= catalogue().km.max() and len(inst.jobs) <= 2.5 * JOBS_PER_KM * inst.net.km[-1]
    standard = known and kw.get("full_workload", False) and kw.get("weights", Weights()) == Weights() and kw.get("sharing", True)
    plan.solver["reliability"] = {
        "dial": cal.dial, "target": cal.target, "calibration_weeks": cal.weeks, "certified": bool(cal.certified and standard),
        "predicted": round(predict_survival(plan, inst, Beliefs(inst, PlannerConfig(mode="normal"))), 3)}
    return plan, cal
