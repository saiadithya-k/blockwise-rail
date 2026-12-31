"""Train movement model: retimes every train around line closures.

Absolute block working is assumed: one train per block section per line, plus a clearing buffer (A5).
Within a section trains cannot overtake; at stations the more important waiting train goes first.
Because each line is one-directional, sections can be processed one after another in travel order.
Trains may join and leave the corridor at any station.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

import numpy as np

from .config import CAUTION, CLASS_WEIGHT, CLEAR, DAY
from .corridor import Corridor, zone_lateness
from .instance import Freight, Instance, freight

SURPRISE_FREIGHT = 4.0                         # planner's belief: unplanned freight trains per line per day (A14)
PLAN_DAYS = (0, 15)                            # planners may learn lateness from September 1-15 only
MAX_LATE = 720.0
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
    sched: tuple | None          # scheduled departure at each station it serves, or None for freight
    run: tuple                   # minimum running minutes per section it uses, travel order
    first: int = 0               # position of its first section in travel order

    @property
    def last(self) -> int:
        return self.first + len(self.run) - 1


def passenger_trains(net: Corridor, days: int, late: dict[str, float] | None = None) -> list[Train]:
    late = late or {}
    out = []
    for p in net.paths:
        order = list(net.order(p.line))[p.first:]
        run = []
        for k in range(len(p.arr) - 1):
            km = net.section_km[order[k]]
            run.append(float(np.clip((p.arr[k + 1] - p.dep[k]) * RECOVERY, km / MAX_KMPH * 60, km / MIN_KMPH * 60)))
        for d in range(-1, days):
            if d % 7 not in p.days:
                continue
            tid = f"{p.train}/{d}"
            sched = tuple(x + d * DAY for x in p.dep)
            out.append(Train(tid, p.name, p.cls, p.line, True, CLASS_WEIGHT[p.cls],
                             sched[0] + late.get(tid, 0.0), sched, tuple(run), p.first))
    return out


def freight_trains(net: Corridor, items: list[Freight]) -> list[Train]:
    return [Train(f.id, "Freight (simulated)", "FREIGHT", f.line, f.electric, CLASS_WEIGHT["FREIGHT"], float(f.ready),
                  None, tuple(float(net.section_km[s] / f.speed * 60) for s in net.order(f.line))) for f in items]


def nominal_trains(inst: Instance) -> list[Train]:
    return passenger_trains(inst.net, inst.days) + freight_trains(inst.net, inst.freight)


def sample_lateness(rng, net: Corridor, days: int, window=PLAN_DAYS) -> dict[str, float]:
    """Lateness of every train. Each simulated day copies one real day of the zone, so bad days hit all trains."""
    q = zone_lateness(net.zone).iloc[slice(*window)]
    cols = [c for c in q.columns if c.startswith("q")]
    level = np.array([0, *(int(c[1:]) / 100 for c in cols), 1.0])
    table = q[cols].to_numpy(float)
    table = np.column_stack([np.zeros(len(table)), table, 1.6 * table[:, -1]])
    day = {d: rng.integers(len(table)) for d in range(-1, days)}
    late = {}
    for p in net.paths:
        for d in range(-1, days):
            if d % 7 in p.days:
                x = net.late_scale * np.interp(rng.random(), level, table[day[d]])
                if x > 0:
                    late[f"{p.train}/{d}"] = float(min(MAX_LATE, x))
    return late


def sample_traffic(rng, inst: Instance, window=PLAN_DAYS, surprise=(SURPRISE_FREIGHT, 0.0)) -> list[Train]:
    mean, spread = surprise
    rate = rng.gamma((mean / spread) ** 2, spread ** 2 / mean) if spread else mean
    extra = freight(rng, inst.days, rate, "X")
    return (passenger_trains(inst.net, inst.days, sample_lateness(rng, inst.net, inst.days, window))
            + freight_trains(inst.net, inst.freight + extra))


class Closures:
    """Time windows in which trains may not enter or be inside a section."""

    def __init__(self):
        self.all: dict[tuple, list] = defaultdict(list)       # (line, sec) -> [(start, end, electric_only)]
        self.caution: dict[tuple, list] = defaultdict(list)

    @classmethod
    def from_blocks(cls, blocks, power_zone) -> Closures:
        """blocks: iterable of (line, section, start, end, power_off, disconnect)."""
        c = cls()
        for line, sec, a, b, power, disc in blocks:
            c.all[line, sec].append((a, b, False))
            if power:
                for s, z in enumerate(power_zone):
                    if z == power_zone[sec] and s != sec:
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


def dispatch(net: Corridor, trains: list[Train], closures: Closures | None = None):
    """Returns (entry, exit) arrays of shape [train, section index in travel order]; NaN where a train does not run."""
    closures = closures or Closures()
    n = len(trains)
    entry, exit_ = np.full((n, net.n), np.nan), np.full((n, net.n), np.nan)
    for line in ("DN", "UP"):
        idx = [i for i, t in enumerate(trains) if t.line == line]
        ready = {i: trains[i].ready for i in idx}
        for k, sec in enumerate(net.order(line)):
            win = closures.all.get((line, sec), ())
            slow = closures.caution.get((line, sec), ())
            order = sorted((i for i in idx if trains[i].first <= k <= trains[i].last), key=ready.__getitem__)
            waiting: list[int] = []
            free, p, m = -1e9, 0, len(order)
            while p < m or waiting:
                if not waiting:
                    waiting.append(order[p])
                    p += 1
                best = None
                q = 0
                while q < len(waiting):
                    i = waiting[q]
                    r = ready[i]
                    run = trains[i].run[k - trains[i].first]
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
                assert best is not None
                (e, _, _), i, run = best
                waiting.remove(i)
                if slow and any(a <= e < b for a, b in slow):
                    run += CAUTION
                x = e + run
                entry[i, k], exit_[i, k] = e, x
                free = x + CLEAR
                s = trains[i].sched
                ready[i] = max(x, s[k + 1 - trains[i].first]) if s and k < trains[i].last else x
    return entry, exit_


def arrival(trains: list[Train], exit_) -> np.ndarray:
    """Arrival of each train at its last corridor station."""
    return exit_[np.arange(len(trains)), [t.last for t in trains]]


def paths(net: Corridor, trains: list[Train], entry, exit_) -> list[dict]:
    """Plain-data train paths for the checker and the dashboard."""
    return [{"id": t.id, "name": t.name, "cls": t.cls, "line": t.line, "electric": t.electric,
             "path": [[s, round(float(entry[i, k]), 2), round(float(exit_[i, k]), 2)]
                      for k, s in enumerate(net.order(t.line)) if t.first <= k <= t.last]}
            for i, t in enumerate(trains)]


def publish(inst: Instance, plan) -> None:
    """Attach the published train plan: every nominal train retimed around the booked blocks."""
    trains = nominal_trains(inst)
    rows = [(b.line, b.section, b.start, b.end, b.power_off, b.disconnect) for b in plan.blocks]
    cl = Closures.from_blocks(rows, inst.net.power_zone)
    plan.trains = paths(inst.net, trains, *dispatch(inst.net, trains, cl))
