"""Re-planner: repairs a published plan after a disruption while moving as little as possible."""
from __future__ import annotations

import copy
import time
from dataclasses import asdict, dataclass, field, replace

import numpy as np

from .baselines import Ledger
from .config import DAY, GRID, JOB_TYPES, MOVED, PlannerConfig
from .costs import DelayTable
from .instance import Instance, Job
from .optimise import Context, optimise
from .plan import Block, Plan
from .traffic import nominal_trains, publish

FREEZE = 120     # blocks starting within two hours can no longer be moved (A16)


@dataclass
class Disruption:
    now: int
    kind: str
    detail: str
    unavailable: dict = field(default_factory=dict)      # crew/machine -> [(from, to)]
    overrun: dict = field(default_factory=dict)          # block id -> new end
    new_job: Job | None = None

    def to_dict(self):
        return asdict(self)


def random_disruption(inst: Instance, plan: Plan, seed: int) -> Disruption:
    """SIMULATED event in mid-week, chosen among things that touch the remaining plan."""
    rng = np.random.default_rng([inst.seed, seed, 31])
    now = int(rng.integers(1 * DAY, 4 * DAY)) // GRID * GRID
    future = [b for b in plan.blocks if b.start >= now + FREEZE]
    kind = ["crew_out", "machine_out", "urgent_job"][int(rng.integers(3))]
    if kind == "machine_out":
        machines = sorted({m for b in future for j in b.jobs if (m := inst.job(j).machine)})
        if machines:
            m = str(rng.choice(machines))
            hours = int(rng.integers(24, 49))
            return Disruption(now, kind, f"{m} broken down for {hours} h", {m: [(now, now + hours * 60)]})
        kind = "crew_out"
    if kind == "crew_out" and future:
        c = str(rng.choice(sorted({inst.job(j).crew for b in future for j in b.jobs})))
        hours = int(rng.integers(18, 37))
        return Disruption(now, kind, f"{c} unavailable for {hours} h", {c: [(now, now + hours * 60)]})
    src = inst.jobs[int(rng.integers(len(inst.jobs)))]
    crew = str(rng.choice([c for c, (d, lo, hi) in inst.net.crews.items() if d == "ENG" and lo <= src.section <= hi]))
    t = JOB_TYPES["WELD_REPAIR"]
    job = Job("URGENT1", "ENG", t.code, src.section, src.line, 60, now, min(inst.horizon, now + 30 * 60), True, 1,
              crew, None, t.power, t.disconnect, now, t.consequence, {**src.features, "defects": 5})
    place = f"{inst.net.section_name(src.section)} {src.line}"
    return Disruption(now, "urgent_job", f"urgent weld defect, {place}, due in 30 h", new_job=job)


def apply_event(inst: Instance, plan: Plan, d: Disruption) -> tuple[Instance, list[Block], list[Block]]:
    """Returns (updated instance, frozen blocks, blocks still open to change)."""
    inst = replace(inst, jobs=[*inst.jobs, d.new_job] if d.new_job else inst.jobs)
    frozen, open_ = [], []
    for b in plan.blocks:
        b = copy.deepcopy(b)
        if b.id in d.overrun:
            b.end = int(d.overrun[b.id])
        if b.start < d.now + FREEZE and not _hit(inst, b, d):
            frozen.append(b)
        else:
            open_.append(b)
    return inst, frozen, open_


def _hit(inst, b, d) -> bool:
    res = {r for j in b.jobs for r in (inst.job(j).crew, inst.job(j).machine) if r}
    return b.start >= d.now and any(b.start < y and x < b.end for r in res for x, y in d.unavailable.get(r, ()))


def replan(inst: Instance, plan: Plan, d: Disruption, minimal: bool = True, cfg: PlannerConfig | None = None) -> Plan:
    """CP-SAT repair. minimal=False re-optimises freely, ignoring what was already published."""
    cfg = cfg or PlannerConfig(time_limit=20)
    if not minimal:
        cfg = replace(cfg, weights=replace(cfg.weights, change=0.0, drop=0.0))
    new, frozen, open_ = apply_event(inst, plan, d)
    ctx = Context(d.now, frozen, {j: b.start for b in open_ for j in b.jobs}, d.unavailable,
                  keep_columns=[b for b in open_ if b.start >= d.now])
    return optimise(new, cfg, ctx, name="replan_minimal" if minimal else "replan_full")


def repair_greedy(inst: Instance, plan: Plan, d: Disruption) -> Plan:
    """Hand-style repair: keep everything untouched by the event, re-place the rest at the cheapest free slot."""
    t0 = time.perf_counter()
    new, frozen, open_ = apply_event(inst, plan, d)
    led = Ledger(new)
    led.blocks = [*frozen, *(b for b in open_ if not _hit(new, b, d))]
    lost = [new.job(j) for b in open_ if _hit(new, b, d) for j in b.jobs]
    todo = ([d.new_job] if d.new_job else []) + sorted(lost, key=lambda j: (not j.critical, j.priority, j.id))
    table = DelayTable(new.net, nominal_trains(new), new.horizon)
    grid = np.arange((d.now + FREEZE + GRID - 1) // GRID * GRID, new.horizon, GRID)
    for j in todo:
        cost = table.cost(j.line, j.section, grid, grid + j.duration, j.power_off, j.disconnect)
        for i in np.argsort(cost, kind="stable"):
            s, e = int(grid[i]), int(grid[i]) + j.duration
            if any(s < y and x < e for r in (j.crew, j.machine) if r for x, y in d.unavailable.get(r, ())):
                continue
            if led.feasible([j], s, e):
                n = f"G{len(led.blocks)}"
                led.blocks.append(Block(n, j.section, j.line, s, e, [j.id], j.power_off, j.disconnect))
                break
    return _wrap("repair_greedy", new, plan, led.blocks, t0)


def keep_going(inst: Instance, plan: Plan, d: Disruption) -> Plan:
    """No re-planning: blocks hit by the event are simply lost and new work waits."""
    t0 = time.perf_counter()
    new, frozen, open_ = apply_event(inst, plan, d)
    return _wrap("no_replan", new, plan, [*frozen, *(b for b in open_ if not _hit(new, b, d))], t0)


def _wrap(name, inst, old, blocks, t0) -> Plan:
    done = {j for b in blocks for j in b.jobs}
    un = {j.id: old.unscheduled.get(j.id, "lost to the disruption") for j in inst.jobs if j.id not in done}
    bad = any(j.critical and j.id in un for j in inst.jobs)
    p = Plan(name, inst.seed, "NO_VALID_PLAN" if bad else "HEURISTIC", sorted(blocks, key=lambda b: b.start), un,
             {"seconds": time.perf_counter() - t0, "gap": None})
    publish(inst, p)
    return p


def diff(old: Plan, new: Plan) -> dict:
    a, b = old.starts(), new.starts()
    moved = sorted(j for j in a if j in b and abs(a[j] - b[j]) > MOVED)
    return {"moved": moved, "dropped": sorted(set(a) - set(b)), "added": sorted(set(b) - set(a)),
            "changes": len(moved) + len(set(a) - set(b)), "kept": len(a) - len(moved) - len(set(a) - set(b))}


