"""Two transparent baselines that a control office could run by hand.

FCFS   - requests in arrival order, one job per block, first free slot in the section's daily 3-hour corridor window.
Greedy - most urgent first, joins a compatible block when possible, otherwise the cheapest feasible slot.
Both obey every hard rule while placing work and book exactly what departments request.
"""
from __future__ import annotations

import time

import numpy as np

from . import corridor as C
from .config import CREW_DAY, DAY, GRID, MAX_BLOCK, SETUP
from .costs import DelayTable
from .instance import Instance, compatible
from .plan import Block, Plan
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
        load = dict.fromkeys(crews, end - start)
        for b in self.blocks:
            if b is ignore:
                continue
            others = [self.jobs[x] for x in b.jobs]
            overlap = start < b.end and b.start < end
            if overlap and b.section == j0.section and (b.line == j0.line or (disc and b.disconnect)):
                return False
            for o in others:
                if o.crew in crews and b.start // DAY == start // DAY:
                    load[o.crew] += b.end - b.start
                if o.crew in crews or (o.machine and o.machine in machines):
                    gap = C.travel_min(b.section, j0.section)
                    if start < b.end + gap and b.start < end + gap:
                        return False
        return all(v <= CREW_DAY for v in load.values())

    def add(self, jobs, start, end):
        j = jobs[0]
        self.blocks.append(Block(f"B{len(self.blocks) + 1:03d}", j.section, j.line, int(start), int(end),
                                 [x.id for x in jobs], any(x.power_off for x in jobs),
                                 any(x.disconnect for x in jobs)))


def corridor_windows(table: DelayTable) -> dict:
    """Start minute of the quietest daily 3-hour window for every line and section."""
    starts = np.arange(0, DAY, GRID)
    days = np.arange(7) * DAY
    return {(line, s): int(starts[np.argmin([table.cost(line, s, days + t, days + t + WINDOW, False, False).sum()
                                             for t in starts])])
            for line in ("DN", "UP") for s in range(C.N_SEC)}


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
    table = table or DelayTable(nominal_trains(inst), inst.horizon)
    win = corridor_windows(table)
    led = Ledger(inst)
    for j in sorted(inst.jobs, key=lambda j: (j.requested_at, j.id)):
        w = win[j.line, j.section]
        slots = (d * DAY + w + o for d in range(inst.days)
                 for o in range(0, max(1, WINDOW - j.duration + 1), GRID))
        s = next((s for s in slots if led.feasible([j], s, s + j.duration)), None)
        if s is not None:
            led.add([j], s, s + j.duration)
    return _finish("fcfs", inst, led, t0, "no free slot left in the section's daily corridor window")


def greedy(inst: Instance, table: DelayTable | None = None) -> Plan:
    t0 = time.perf_counter()
    table = table or DelayTable(nominal_trains(inst), inst.horizon)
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
