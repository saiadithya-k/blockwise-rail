"""Disruption simulator: replays every plan through the same random scenarios (common random numbers).

A scenario fixes: how long each job really takes, how late each passenger train is and which extra freight
trains turn up. Results are SIMULATED and use the hidden world in world.py.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from . import world
from .config import OVERDUE, SLIP
from .execution import Execution, execute_blocks, survives
from .instance import FEATURES, Instance
from .traffic import Closures, Train, arrival, dispatch, sample_traffic

TEST_DAYS = (15, 30)       # lateness is drawn from observed days 16-30; planners only see days 1-15
TRUE_SURPRISE = (5.0, 3.0)  # unplanned freight per line per day: gamma mean and spread. Planners believe exactly 4.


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


SHIFTS = ("base", "jobs 20% longer", "crews have bad weeks", "three times more breakdowns", "control waits 15 min",
          "control waits 60 min")


def sample_ratios(inst: Instance, n: int, shift: str = "base", stream: int = 78) -> list[dict[str, float]]:
    """Durations only (no trains). `shift` changes the hidden world in ways the planners were never told about."""
    f, ids, out = feature_arrays(inst.jobs), [j.id for j in inst.jobs], []
    f["machine_age"] = f["machine_age"] + (2 * (5 + f["machine_age"]) if shift == "three times more breakdowns" else 0)
    crews = sorted(inst.net.crews)
    for k in range(n):
        rng = np.random.default_rng([inst.seed, stream, k])
        r = world.sample_ratio(rng, f) * np.exp(rng.normal(0, .04))
        if shift == "jobs 20% longer":
            r = 1.2 * r
        elif shift == "crews have bad weeks":
            bad = dict(zip(crews, np.exp(rng.normal(0, .18, len(crews)))))
            r = r * np.array([bad[j.crew] for j in inst.jobs])
        out.append(dict(zip(ids, map(float, r))))
    return out


def failure_rate(plan, inst: Instance, ratios, slip: float = SLIP) -> np.ndarray:
    """0/1 per scenario: 1 if the week does not survive."""
    return np.array([not survives(execute_blocks(plan, inst, r, slip), inst) for r in ratios], float)


def make_scenarios(inst: Instance, n: int, stream: int = 77) -> list[Scenario]:
    out = []
    f = feature_arrays(inst.jobs)
    for k in range(n):
        rng = np.random.default_rng([inst.seed, stream, k])
        r = world.sample_ratio(rng, f) * np.exp(rng.normal(0, .04))     # small shared "bad week" factor
        trains = sample_traffic(rng, inst, TEST_DAYS, TRUE_SURPRISE)
        base = dispatch(inst.net, trains)
        out.append(Scenario(k, dict(zip([j.id for j in inst.jobs], map(float, r))), trains, base))
    return out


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
    _, x = dispatch(inst.net, sc.trains, Closures.from_blocks(rows, inst.net.power_zone))
    diff = arrival(sc.trains, x) - arrival(sc.trains, sc.base[1])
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

