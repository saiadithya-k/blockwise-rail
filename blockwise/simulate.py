"""Disruption simulator: replays every plan through the same random scenarios (common random numbers).

A scenario fixes: how long each job really takes, how late each passenger train is and which extra freight
trains turn up. Results are SIMULATED and use the hidden world in world.py.
"""
from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from . import corridor as C
from . import world
from .config import OVERDUE, SETUP, SLIP
from .instance import FEATURES, Instance
from .traffic import Closures, Train, dispatch, sample_traffic


@dataclass
class Scenario:
    k: int
    ratio: dict[str, float]          # job id -> actual/requested duration
    trains: list[Train]
    base: tuple                      # dispatch without any block, used as the delay reference


def feature_arrays(jobs) -> dict:
    f = {k: np.array([j.features[k] for j in jobs], float) for k in FEATURES}
    f["type"] = np.array([j.type for j in jobs])
    return f


def make_scenarios(inst: Instance, n: int, stream: int = 77) -> list[Scenario]:
    out = []
    f = feature_arrays(inst.jobs)
    for k in range(n):
        rng = np.random.default_rng([inst.seed, stream, k])
        r = world.sample_ratio(rng, f) * np.exp(rng.normal(0, .04))     # small shared "bad week" factor
        trains = sample_traffic(rng, inst)
        out.append(Scenario(k, dict(zip([j.id for j in inst.jobs], map(float, r))), trains, dispatch(trains)))
    return out


@dataclass
class Execution:
    actual: dict[str, tuple[float, float]]      # block id -> actual start/end
    cancelled: list[str]                        # block ids
    done: dict[str, float]                      # job id -> finish time
    changes: int
    metrics: dict = field(default_factory=dict)


def execute_blocks(plan, inst: Instance, ratio: dict[str, float]) -> Execution:
    """Roll blocks forward in time. Late crews, machines or an overrunning neighbour push a start back;
    beyond SLIP minutes control refuses the block and its jobs are lost for this week."""
    jobs = {j.id: j for j in inst.jobs}
    res_free: dict[str, tuple[float, int]] = {}
    seg_free: dict[tuple, float] = {}
    actual, cancelled, done, changes = {}, [], {}, 0
    for b in sorted(plan.blocks, key=lambda b: (b.start, b.id)):
        members = [jobs[j] for j in b.jobs]
        resources = {r for j in members for r in (j.crew, j.machine) if r}
        start = max(b.start, seg_free.get((b.line, b.section), 0))
        for r in resources:
            if r in res_free:
                end, sec = res_free[r]
                start = max(start, end + C.travel_min(sec, b.section))
        if start - b.start > SLIP:
            cancelled.append(b.id)
            changes += len(members)
            continue
        dur = max(j.duration * ratio[j.id] for j in members) + SETUP * (len(members) - 1)
        end = start + dur
        actual[b.id] = (start, end)
        seg_free[b.line, b.section] = end
        for r in resources:
            res_free[r] = (end, b.section)
        for j in members:
            done[j.id] = end
        if start - b.start > 15:
            changes += len(members)
    return Execution(actual, cancelled, done, changes)


def true_risk(inst: Instance) -> dict[str, float]:
    """Expected failure cost of each job if left undone (hidden truth, evaluation only)."""
    p = world.failure_prob(feature_arrays(inst.jobs))
    return {j.id: float(q * j.consequence) for j, q in zip(inst.jobs, p)}


def simulate(plan, inst: Instance, sc: Scenario, early_release: bool = True, risk=None) -> Execution:
    ex = execute_blocks(plan, inst, sc.ratio)
    blocks = {b.id: b for b in plan.blocks}
    rows = []
    for bid, (a, e) in ex.actual.items():
        b = blocks[bid]
        rows.append((b.line, b.section, a, e if early_release else max(e, b.end), b.power_off, b.disconnect))
    _, x = dispatch(sc.trains, Closures.from_blocks(rows))
    diff = x[:, -1] - sc.base[1][:, -1]
    inside = np.array([0 <= t.ready < inst.horizon for t in sc.trains])
    w = np.array([t.weight for t in sc.trains])
    pax = np.array([t.cls != "FREIGHT" for t in sc.trains])
    crit = [j for j in inst.jobs if j.critical]
    crit_ok = sum(1 for j in crit if ex.done.get(j.id, 1e9) <= j.deadline)
    late = {bid: e - blocks[bid].end for bid, (_, e) in ex.actual.items()}
    risk = risk or true_risk(inst)
    left = sum(v for j, v in risk.items() if j not in ex.done)
    overdue = sum(OVERDUE[j.priority] for j in inst.jobs if j.id not in ex.done)
    planned = len(plan.starts())
    booked = sum(b.end - b.start for b in plan.blocks)
    used = sum(e - a for a, e in ex.actual.values())
    n_block = max(1, len(plan.blocks))
    survive = not ex.cancelled and crit_ok == len(crit)
    ex.metrics = {
        "delay_min": float(diff[inside].sum()),
        "passenger_delay_min": float(diff[inside & pax].sum()),
        "freight_delay_min": float(diff[inside & ~pax].sum()),
        "weighted_delay": float((diff * w)[inside].sum()),
        "jobs_done_pct": 100 * len(ex.done) / len(inst.jobs),
        "jobs_lost": planned - len(ex.done),
        "critical_done_pct": 100 * crit_ok / len(crit) if crit else 100.0,
        "survived": 100.0 * survive,
        "survived_strict": 100.0 * (survive and max(late.values(), default=0) <= 30),
        "burst_blocks_pct": 100 * sum(v > 0 for v in late.values()) / n_block,
        "burst_min": float(sum(max(0, v) for v in late.values())),
        "worst_burst_min": float(max(late.values(), default=0)),
        "changes": ex.changes,
        "booked_hours": booked / 60,
        "used_hours": used / 60,
        "risk_left": left,
        "total_cost": float((diff * w)[inside].sum()) + left + overdue,
    }
    return ex

