"""Push the system until it breaks, and check that every hard rule still holds on the way.

Writes results/stress.csv: one row per test level, with plan quality, speed, memory and the number of rule violations.
"""
from __future__ import annotations

import time
import tracemalloc
from dataclasses import replace

import numpy as np
import pandas as pd

from . import corridor as C
from .baselines import smart_greedy
from .checker import check
from .config import RESULTS, PlannerConfig
from .instance import Instance, generate
from .optimise import optimise, robust
from .replan import Disruption, apply_event, random_disruption, replan
from .simulate import failure_rate, make_scenarios, sample_ratios, simulate, true_risk

LIMIT = 60


def _row(test: str, level: str, inst: Instance, plan, seconds: float, **more) -> dict:
    s = plan.solver
    crit = [j.id for j in inst.jobs if j.critical]
    done = plan.starts()
    r = {"test": test, "level": level, "sections": inst.net.n, "jobs": len(inst.jobs), "status": plan.status,
         "left_out": len(inst.jobs) - len(done), "critical_left_out": sum(j not in done for j in crit),
         "gap_pct": None if s.get("gap") is None else round(100 * s["gap"], 1), "seconds": round(seconds, 1),
         "fail": round(float(failure_rate(plan, inst, sample_ratios(inst, 200)).mean()), 3),
         "violations": len(check(inst, plan)), **more}
    print(r, flush=True)
    return r


def _timed(f):
    t0 = time.perf_counter()
    p = f()
    return p, time.perf_counter() - t0


def demand() -> list[dict]:
    """More and more work on the same corridor with the same crews."""
    rows = []
    for k in (1, 1.5, 2, 3, 4):
        inst = generate(61, n_jobs=round(82 * k))
        p, s = _timed(lambda i=inst: robust(i, .9, full_workload=True, time_limit=LIMIT))
        rows.append(_row("demand", f"{k:g}x normal work", inst, p, s))
    return rows


def size() -> list[dict]:
    """Longer and longer corridors, with crews that grow in proportion."""
    rows = []
    for cid in ("KIM-LKD", "SEGM-BPQ", "TVC-ERS", "NGP-ET", "BZA-VSKP", "HWH-DHN"):
        try:
            inst = generate(62, corridor=cid)
        except C.RouteError as e:
            print(cid, e)
            continue
        tracemalloc.start()
        p, s = _timed(lambda i=inst: robust(i, .9, full_workload=True, time_limit=LIMIT))
        peak = tracemalloc.get_traced_memory()[1] / 1e6
        tracemalloc.stop()
        rows.append(_row("corridor length", f"{inst.net.km[-1]:.0f} km ({cid})", inst, p, s, python_mb=round(peak)))
    return rows


def spoil(inst: Instance, share: float, how: str, seed: int = 0) -> Instance:
    """Damage a share of all sensor values the planner sees. The hidden world keeps the true values."""
    rng = np.random.default_rng([seed, int(1000 * share)])
    jobs = []
    for j in inst.jobs:
        f = dict(j.features)
        for k in f:
            if rng.random() < share:
                f[k] = {"missing": None, "stuck at zero": 0.0, "wild": float(f[k]) * rng.choice([-10, 25, 1000]) - 5}[how]
        jobs.append(replace(j, features=f))
    return replace(inst, jobs=jobs)


def sensors() -> list[dict]:
    rows = []
    for how in ("missing", "wild", "stuck at zero"):
        for share in (0.0, 0.1, 0.3, 0.6, 1.0):
            fails, costs, left, bad, secs = [], [], 0, 0, 0.0
            for seed in (63, 64, 65):
                inst = generate(seed, corridor="KIM-LKD")
                seen = spoil(inst, share, how)
                p, took = _timed(lambda i=seen: robust(i, .9, time_limit=LIMIT))         # free to postpone
                risk = true_risk(inst)
                costs += [simulate(p, inst, s, True, risk).metrics["total_cost"] for s in make_scenarios(inst, 20)]
                fails.append(failure_rate(p, inst, sample_ratios(inst, 200)).mean())     # judged on the true world
                left, bad, secs = left + len(p.unscheduled), bad + len(check(inst, p)), secs + took
            r = {"test": f"sensors {how}", "level": f"{100 * share:.0f} % of values", "sections": inst.net.n, "status": p.status,
                 "left_out": left, "seconds": round(secs / 3, 1), 
                 "total_cost": round(float(np.mean(costs))), "fail": round(float(np.mean(fails)), 3), "violations": bad}
            print(r, flush=True)
            rows.append(r)
    return rows


def failures() -> list[dict]:
    """Several crews and machines lost at the same moment, plus an urgent job."""
    inst = generate(66)
    base = optimise(inst, PlannerConfig(crew_guard=.9, full_workload=True, time_limit=LIMIT), name="robust")
    everything = [*inst.net.crews, *(m for ms in inst.net.machines.values() for m in ms)]
    urgent = next(d.new_job for k in range(60) if (d := random_disruption(inst, base, k)).new_job)
    rows = []
    for n in (1, 3, 6, 10, len(everything)):
        rng = np.random.default_rng(n)
        now = 2 * 1440
        lost = {str(r): [(now, now + 48 * 60)] for r in rng.permutation(everything)[:n]}
        job = replace(urgent, release=now, requested_at=now, deadline=now + 30 * 60)
        d = Disruption(now, "many", f"{n} losses", lost, new_job=job)
        p, s = _timed(lambda e=d: replan(inst, base, e, True, PlannerConfig(crew_guard=.9, full_workload=True, time_limit=LIMIT)))
        after = apply_event(inst, base, d)[0]
        rows.append(_row("simultaneous failures", f"{n} of {len(everything)} crews and machines for 48 h", after, p, s))
    return rows


def fuzz(n: int = 150) -> list[dict]:
    """Random corridors, sizes and settings. The only question: does any plan break a rule?"""
    ids, bad, plans, worst = list(C.catalogue().id), 0, 0, 0.0
    t0 = time.perf_counter()
    for k in range(n):
        rng = np.random.default_rng([67, k])
        inst = generate(int(rng.integers(10**5, 2 * 10**5)), n_jobs=int(rng.integers(3, 40)), corridor=str(rng.choice(ids)))
        cfg = PlannerConfig(mode=str(rng.choice(["normal", "robust"])), crew_guard=float(rng.choice([0, .7, .95])),
                            full_workload=bool(rng.integers(2)), sharing=bool(rng.integers(2)), time_limit=5)
        for p in (optimise(inst, cfg), smart_greedy(inst, float(rng.choice([.5, .9])))):
            v = check(inst, p)
            bad, plans, worst = bad + len(v), plans + 1, max(worst, p.solver["seconds"])
            for x in v[:2]:
                print(inst.corridor, inst.seed, x)
    r = {"test": "random plans", "level": f"{plans} plans on {len(ids)} corridors", "violations": bad, "status": "done",
         "seconds": round(time.perf_counter() - t0, 1)}
    print(r, flush=True)
    return [r]


def run() -> None:
    rows = [*demand(), *size(), *sensors(), *failures(), *fuzz()]
    pd.DataFrame(rows).to_csv(RESULTS / "stress.csv", index=False)
