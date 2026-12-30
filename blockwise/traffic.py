"""Train movement model: retimes every train around line closures.

Absolute block working is assumed: one train per block section per line, plus a clearing buffer (A5).
Within a section trains cannot overtake; at stations the more important waiting train goes first.
Because each line is one-directional, sections can be processed one after another in travel order.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from . import corridor as C
from .config import CAUTION, CLASS_WEIGHT, CLEAR, DAY, POWER_ZONE
from .instance import Freight, Instance, freight

# Public assumptions about traffic uncertainty, known to planners as well as to the simulator
LATE_SHARE = 0.51        # WR-BPQ punctuality 49 % (UCLA 2026, p. 33)
LATE_MEAN = 28.0         # minutes, assumed (A14)
SURPRISE_FREIGHT = 4.0   # unplanned freight trains per line per day, assumed (A14)

MAX_KMPH, MIN_KMPH, RECOVERY = 110, 38, 0.93   # A4


@dataclass
class Train:
    id: str
    name: str
    cls: str
    line: str
    electric: bool
    weight: float
    ready: float                 # earliest departure from its first corridor station
    sched: tuple | None          # scheduled departure at each station, or None for freight
    run: tuple                   # minimum running minutes per section, travel order


def passenger_trains(days: int, late: dict[str, float] | None = None) -> list[Train]:
    km = C.section_km()
    late = late or {}
    out = []
    for gi, group in enumerate(C.path_groups()):
        for d in range(-1, days):
            p = group[(d + 1 + gi) % len(group)]
            tid = f"{p.train}/{d}"
            run = []
            for k, s in enumerate(C.section_order(p.line)):
                planned = p.arr[k + 1] - p.dep[k]
                run.append(float(np.clip(planned * RECOVERY, km[s] / MAX_KMPH * 60, km[s] / MIN_KMPH * 60)))
            sched = tuple(x + d * DAY for x in p.dep)
            out.append(Train(tid, p.name, p.cls, p.line, True, CLASS_WEIGHT[p.cls],
                             sched[0] + late.get(tid, 0.0), sched, tuple(run)))
    return out


def freight_trains(items: list[Freight]) -> list[Train]:
    km = C.section_km()
    return [Train(f.id, "Freight (simulated)", "FREIGHT", f.line, f.electric, CLASS_WEIGHT["FREIGHT"], float(f.ready),
                  None, tuple(float(km[s] / f.speed * 60) for s in C.section_order(f.line))) for f in items]


def nominal_trains(inst: Instance) -> list[Train]:
    return passenger_trains(inst.days) + freight_trains(inst.freight)


def sample_lateness(rng, days: int) -> dict[str, float]:
    late = {}
    for t in passenger_trains(days):
        if rng.random() < LATE_SHARE:
            late[t.id] = float(min(240, rng.exponential(LATE_MEAN)))
    return late


def sample_traffic(rng, inst: Instance) -> list[Train]:
    extra = freight(rng, inst.days, SURPRISE_FREIGHT, "X")
    return passenger_trains(inst.days, sample_lateness(rng, inst.days)) + freight_trains(inst.freight + extra)


class Closures:
    """Time windows in which trains may not enter or be inside a section."""

    def __init__(self):
        self.all: dict[tuple, list] = defaultdict(list)       # (line, sec) -> [(start, end, electric_only)]
        self.caution: dict[tuple, list] = defaultdict(list)

    @classmethod
    def from_blocks(cls, blocks) -> Closures:
        """blocks: iterable of (line, section, start, end, power_off, disconnect)."""
        c = cls()
        for line, sec, a, b, power, disc in blocks:
            c.all[line, sec].append((a, b, False))
            if power:
                for s, z in enumerate(POWER_ZONE):
                    if z == POWER_ZONE[sec] and s != sec:
                        c.all[line, s].append((a, b, True))
            if disc:
                c.caution["UP" if line == "DN" else "DN", sec].append((a, b))
        for v in c.all.values():
            v.sort()
        return c


def _entry(t, run, electric, windows):
    """Earliest entry >= t such that [entry, entry+run] avoids every window that applies."""
    moved = True
    while moved:
        moved = False
        for a, b, electric_only in windows:
            if t < b and t + run > a and (electric or not electric_only):
                t, moved = b, True
    return t


def dispatch(trains: list[Train], closures: Closures | None = None):
    """Returns (entry, exit) arrays of shape [train, section index in travel order]."""
    closures = closures or Closures()
    n = len(trains)
    entry, exit_ = np.zeros((n, C.N_SEC)), np.zeros((n, C.N_SEC))
    for line in ("DN", "UP"):
        idx = [i for i, t in enumerate(trains) if t.line == line]
        ready = {i: trains[i].ready for i in idx}
        for k, sec in enumerate(C.section_order(line)):
            win = closures.all.get((line, sec), ())
            slow = closures.caution.get((line, sec), ())
            order = sorted(idx, key=ready.__getitem__)
            free, p, waiting, m = -1e9, 0, [], len(order)
            while p < m or waiting:
                if not waiting:
                    waiting.append(order[p])
                    p += 1
                best = None
                q = 0
                while q < len(waiting):
                    i = waiting[q]
                    r = ready[i]
                    run = trains[i].run[k]
                    e = r if r > free else free
                    if win:
                        e = _entry(e, run + CAUTION if slow else run, trains[i].electric, win)
                    key = (e, -trains[i].weight, r)
                    if best is None or key < best[0]:
                        best = (key, i, run)
                    q += 1
                    while p < m and ready[order[p]] <= best[0][0]:
                        waiting.append(order[p])
                        p += 1
                (e, _, _), i, run = best
                waiting.remove(i)
                if slow and any(a <= e < b for a, b in slow):
                    run += CAUTION
                x = e + run
                entry[i, k], exit_[i, k] = e, x
                free = x + CLEAR
                s = trains[i].sched
                ready[i] = max(x, s[k + 1]) if s and k + 1 < C.N_SEC else x
    return entry, exit_


def paths(trains: list[Train], entry, exit_) -> list[dict]:
    """Plain-data train paths for the checker and the dashboard."""
    return [{"id": t.id, "name": t.name, "cls": t.cls, "line": t.line, "electric": t.electric,
             "path": [[s, round(float(entry[i, k]), 2), round(float(exit_[i, k]), 2)]
                      for k, s in enumerate(C.section_order(t.line))]}
            for i, t in enumerate(trains)]


def publish(inst: Instance, plan) -> None:
    """Attach the published train plan: every nominal train retimed around the booked blocks."""
    trains = nominal_trains(inst)
    cl = Closures.from_blocks((b.line, b.section, b.start, b.end, b.power_off, b.disconnect) for b in plan.blocks)
    plan.trains = paths(trains, *dispatch(trains, cl))
