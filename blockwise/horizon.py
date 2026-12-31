"""4-week plan. Stage 1 gives each job a week; stage 2 makes the detailed plan week by week.

Mirrors the official planning rhythm (4-week rolling plan, then a weekly plan). Week 1 is firm, later weeks are
indicative and are meant to be re-planned as the horizon rolls.
"""
from __future__ import annotations

import time
from collections import defaultdict
from dataclasses import replace

from ortools.sat.python import cp_model

from .config import CREW_DAY, WEEK, PlannerConfig
from .instance import Freight, Instance, compatible
from .models import load
from .optimise import optimise

LOAD = 0.30     # share of theoretical crew hours planned in stage 1; night access and travel use the rest (A17)


def assign_weeks(inst: Instance, seconds: float = 20, workers: int = 2) -> dict[str, int]:
    weeks = inst.days // 7
    risk, _ = load()
    p = dict(zip([j.id for j in inst.jobs], risk.predict(inst.jobs)))
    m = cp_model.CpModel()
    x, cost = {}, []
    crew, mach, seg = defaultdict(list), defaultdict(list), defaultdict(list)
    for j in inst.jobs:
        lo = j.release // WEEK
        # a critical job must fit inside a week that ends before its deadline, or start in the deadline week itself
        hi = min(weeks - 1, (j.deadline - 1) // WEEK) if j.critical else weeks - 1
        for w in range(lo, hi + 1):
            v = x[j.id, w] = m.new_bool_var("")
            cost.append(round(p[j.id] * j.consequence * w / 2 + 40 * w * (5 - j.priority)
                              + 400 * (not j.critical and (w + 1) * WEEK > j.deadline)) * v)
            crew[j.crew, w].append(j.duration * v)
            if j.machine:
                mach[j.machine, w].append(j.duration * v)
            seg[j.line, j.section, w].append((j, v))
        m.add_exactly_one([x[j.id, w] for w in range(lo, hi + 1)])
    for terms in [*crew.values(), *mach.values()]:
        over = m.new_int_var(0, 100000, "")
        m.add(sum(terms) <= int(LOAD * 7 * CREW_DAY) + over)
        cost.append(20 * over)
    for items in seg.values():       # reward putting compatible neighbours into the same week
        for i, (a, va) in enumerate(items):
            for b, vb in items[i + 1:]:
                if compatible(a, b):
                    both = m.new_bool_var("")
                    m.add_implication(both, va)
                    m.add_implication(both, vb)
                    cost.append(-60 * both)
    m.minimize(sum(cost))
    s = cp_model.CpSolver()
    s.parameters.max_time_in_seconds, s.parameters.num_workers = seconds, workers
    if s.solve(m) not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        raise RuntimeError("week assignment failed")
    return {j: w for (j, w), v in x.items() if s.boolean_value(v)}


def week_instance(inst: Instance, w: int, jobs) -> Instance:
    off = w * WEEK
    js = [replace(j, release=max(0, j.release - off), deadline=max(1, j.deadline - off)) for j in jobs]
    fr = [Freight(f.id, f.line, f.ready - off, f.speed, f.electric) for f in inst.freight
          if off - WEEK // 14 <= f.ready < off + WEEK]
    return Instance(inst.seed * 100 + w, js, fr, 7, inst.corridor)


def plan_weeks(inst: Instance, cfg: PlannerConfig | None = None) -> dict:
    """Returns {'weeks': [(week instance, plan)], 'assignment': {...}, 'never': [job ids], 'seconds': ...}"""
    t0 = time.perf_counter()
    cfg = cfg or PlannerConfig(time_limit=20)
    week = assign_weeks(inst)
    out: list[tuple] = []
    carry: list = []
    for w in range(inst.days // 7):
        todo = carry + [j for j in inst.jobs if week[j.id] == w]
        sub = week_instance(inst, w, todo)
        plan = optimise(sub, cfg, name=f"robust_week_{w + 1}")
        out.append((sub, plan))
        # ageing rule: every postponement raises the priority and the overdue cost, so nothing waits for ever
        carry = [replace(j, priority=max(1, j.priority - 1), carried=j.carried + 1) for j in todo
                 if j.id in plan.unscheduled and (not j.critical or j.deadline > (w + 1) * WEEK)]
    return {"weeks": out, "assignment": week, "never": [j.id for j in carry], "seconds": time.perf_counter() - t0}
