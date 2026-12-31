"""Two transparent baselines that a control office could run by hand.

FCFS   - requests in arrival order, one job per block, first free slot in the section's daily 3-hour corridor window.
Greedy - most urgent first, joins a compatible block when possible, otherwise the cheapest feasible slot.
Both obey every hard rule while placing work and book exactly what departments request.
"""
from __future__ import annotations

import time

import numpy as np

from .config import CREW_DAY, DAY, GRID, MAX_BLOCK, SETUP, PlannerConfig
from .costs import DelayTable
from .instance import Instance, compatible
from .plan import Block, Plan, duty_windows
from .traffic import nominal_trains, publish

WINDOW = 180     # standard 3-hour corridor block (line-capacity guideline quoted in UCLA 2026, pp. 26-27)


class Ledger:
    """Bookkeeping that answers: can this block go here?"""

    def __init__(self, inst: Instance):
        self.inst = inst
        self.jobs = {j.id: j for j in inst.jobs}
        self.blocks: list[Block] = []

    def feasible(self, jobs, start, end, ignore: Block | None = None) -> bool:
        j0 = jobs[0]
        if end - start > MAX_BLOCK or end > self.inst.horizon or start < max(j.release for j in jobs):
            return False
        if any(j.critical and end > j.deadline for j in jobs):
            return False
        crews = {j.crew for j in jobs}
        machines = {j.machine for j in jobs if j.machine}
        disc = any(j.disconnect for j in jobs)
        load = {(c, w): end - start for c in crews for w in duty_windows(start)}
        travel = self.inst.net.travel_min
        for b in self.blocks:
            if b is ignore:
                continue
            others = [self.jobs[x] for x in b.jobs]
            overlap = start < b.end and b.start < end
            if overlap and b.section == j0.section and (b.line == j0.line or (disc and b.disconnect)):
                return False
            for o in others:
                if o.crew in crews:
                    for w in duty_windows(b.start):
                        if (o.crew, w) in load:
                            load[o.crew, w] += b.end - b.start
                if o.crew in crews or (o.machine and o.machine in machines):
                    gap = travel(b.section, j0.section)
                    if start < b.end + gap and b.start < end + gap:
                        return False
        return all(v <= CREW_DAY for v in load.values())

    def add(self, jobs, start, end):
        j = jobs[0]
        self.blocks.append(Block(f"B{len(self.blocks) + 1:03d}", j.section, j.line, int(start), int(end),
                                 [x.id for x in jobs], any(x.power_off for x in jobs),
                                 any(x.disconnect for x in jobs)))


def corridor_windows(table: DelayTable, n_sec: int) -> dict:
    """Start minute of the quietest daily 3-hour window for every line and section."""
    starts = np.arange(0, DAY, GRID)
    days = np.arange(7) * DAY
    return {(line, s): int(starts[np.argmin([table.cost(line, s, days + t, days + t + WINDOW, False, False).sum()
                                             for t in starts])])
            for line in ("DN", "UP") for s in range(n_sec)}


def _finish(name, inst, led, t0, reason) -> Plan:
    done = {j for b in led.blocks for j in b.jobs}
    un = {j.id: reason for j in inst.jobs if j.id not in done}
    status = "NO_VALID_PLAN" if any(j.critical and j.id in un for j in inst.jobs) else "HEURISTIC"
    plan = Plan(name, inst.seed, status, sorted(led.blocks, key=lambda b: b.start), un,
                {"seconds": time.perf_counter() - t0, "gap": None})
    publish(inst, plan)
    return plan


def fcfs(inst: Instance, table: DelayTable | None = None) -> Plan:
    t0 = time.perf_counter()
    table = table or DelayTable(inst.net, nominal_trains(inst), inst.horizon)
    win = corridor_windows(table, inst.net.n)
    led = Ledger(inst)
    for j in sorted(inst.jobs, key=lambda j: (j.requested_at, j.id)):
        w = win[j.line, j.section]
        slots = (d * DAY + w + o for d in range(inst.days)
                 for o in range(0, max(1, WINDOW - j.duration + 1), GRID))
        s = next((s for s in slots if led.feasible([j], s, s + j.duration)), None)
        if s is not None:
            led.add([j], s, s + j.duration)
    return _finish("fcfs", inst, led, t0, "no free slot left in the section's daily corridor window")


def smart_greedy(inst: Instance, level: float = .8, by_value: bool = True, skip: bool = False, bel=None) -> Plan:
    """Greedy with everything the optimiser knows: the same duration, risk and delay forecasts, padding and sharing.

    level     duration quantile that is booked
    by_value  order by the price of postponing instead of the department's priority
    skip      leave out jobs whose cheapest slot costs more than postponing them
    """
    from .optimise import Beliefs, postpone_cost
    t0 = time.perf_counter()
    cfg = PlannerConfig(mode="normal")
    bel = bel or Beliefs(inst, cfg)
    post = postpone_cost(inst, bel, cfg)
    table, led = bel.tables[0], Ledger(inst)
    grid = np.arange(0, inst.horizon, GRID)
    price = cfg.weights.block_min

    def key(j):
        return (not j.critical, j.deadline if j.critical else 0, -post[j.id] if by_value else j.priority, j.id)

    for j in sorted(inst.jobs, key=key):
        n = min(MAX_BLOCK, bel.booked(bel.bundle_minutes([j]), level))
        alone = table.cost(j.line, j.section, grid, grid + n, j.power_off, j.disconnect) + price * n
        if not j.critical:
            alone = alone + .5 * post[j.id] * (grid + n > j.deadline)
        slot = next((int(grid[i]) for i in np.argsort(alone, kind="stable") if led.feasible([j], grid[i], grid[i] + n)),
                    None)
        best: tuple = (float(alone[slot // GRID]), None, slot, n) if slot is not None else (np.inf, None, None, 0)
        for b in led.blocks:                                    # or extend a compatible block, if cheaper
            members = [led.jobs[x] for x in b.jobs]
            if (b.section, b.line) != (j.section, j.line) or len(members) >= 3 \
                    or not all(compatible(j, m) for m in members):
                continue
            both = [*members, j]
            end = b.start + max(b.end - b.start, bel.booked(bel.bundle_minutes(both), level))
            if not led.feasible(both, b.start, end, ignore=b):
                continue
            now = table.cost(b.line, b.section, b.start, b.end, b.power_off, b.disconnect)
            then = table.cost(b.line, b.section, b.start, end, b.power_off or j.power_off, b.disconnect or j.disconnect)
            extra = float(then - now) + price * (end - b.end)
            if extra < best[0]:
                best = (extra, b, b.start, end)
        cost, b, start, n = best
        if start is None or (skip and not j.critical and cost > post[j.id]):
            continue
        if b is None:
            led.add([j], start, start + n)
        else:
            b.end, b.jobs = n, [*b.jobs, j.id]
            b.power_off |= j.power_off
            b.disconnect |= j.disconnect
    return _finish("smart_greedy", inst, led, t0, "no feasible slot, or its cheapest slot costs more than postponing")


def greedy(inst: Instance, table: DelayTable | None = None) -> Plan:
    t0 = time.perf_counter()
    table = table or DelayTable(inst.net, nominal_trains(inst), inst.horizon)
    led = Ledger(inst)
    grid = np.arange(0, inst.horizon, GRID)
    for j in sorted(inst.jobs, key=lambda j: (not j.critical, j.priority, j.deadline, j.id)):
        placed = False
        for b in led.blocks:
            members = [led.jobs[x] for x in b.jobs]
            if (b.section, b.line) != (j.section, j.line) or len(members) >= 3 \
                    or not all(compatible(j, m) for m in members):
                continue
            end = b.start + max(m.duration for m in [*members, j]) + SETUP * len(members)
            if led.feasible([*members, j], b.start, end, ignore=b):
                b.end, b.jobs = end, [*b.jobs, j.id]
                b.power_off |= j.power_off
                b.disconnect |= j.disconnect
                placed = True
                break
        if placed:
            continue
        cost = table.cost(j.line, j.section, grid, grid + j.duration, j.power_off, j.disconnect)
        if not j.critical:
            cost = cost + 1e4 * (grid + j.duration > j.deadline)
        for i in np.argsort(cost, kind="stable"):
            s = int(grid[i])
            if led.feasible([j], s, s + j.duration):
                led.add([j], s, s + j.duration)
                break
    return _finish("greedy", inst, led, t0, "no feasible slot left after more urgent jobs were placed")
