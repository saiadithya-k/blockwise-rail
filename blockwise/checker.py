"""Independent safety checker.

Runs after every planner. It does not import any planner, cost or dispatch code and works from plain plan
data with its own interval arithmetic, so a bug in the solver cannot hide itself here. Rule IDs are explained in
docs/ASSUMPTIONS.md.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass

from .config import (
    CLEAR,
    COMPATIBLE,
    CREW_DAY,
    JOB_TYPES,
    MAX_BLOCK,
    SETUP,
    SHIFT,
)

EPS = 0.05
RULES = {
    "S1": "No train on a line while it is blocked",
    "S2": "No electric train in a de-energised section",
    "S3": "No crew in two places at once, including travel time",
    "S4": "No machine in two places at once, including travel time",
    "S5": "Work needing power-off happens only inside a power block",
    "S6": "Jobs share a block only if marked compatible",
    "S7": "Safety-critical jobs finish by their deadline, or no valid plan is declared",
    "S8": "Two blocks never overlap on the same line and section",
    "S9": "Block length is plausible and at most 4 hours",
    "S10": "Every job is scheduled exactly once or listed with a reason",
    "S11": "Work stays inside its release time and the planning horizon",
    "S12": "No crew is booked for more than 8 hours in any 24 hours",
    "S13": "Signal work happens only under a disconnection, never on both lines of a section at once",
    "S14": "One train per block section and every train path is complete",
}


@dataclass(frozen=True)
class Violation:
    rule: str
    detail: str

    def __str__(self):
        return f"[{self.rule}] {RULES[self.rule]}: {self.detail}"


def check(inst, plan, trains: bool = True) -> list[Violation]:
    out: list[Violation] = []

    def bad(rule, detail):
        out.append(Violation(rule, detail))

    net = inst.net
    jobs = {j.id: j for j in inst.jobs}
    seen: dict[str, str] = {}
    for b in plan.blocks:
        for jid in b.jobs:
            if jid not in jobs:
                bad("S10", f"{b.id} contains unknown job {jid}")
            elif jid in seen:
                bad("S10", f"{jid} is in both {seen[jid]} and {b.id}")
            seen[jid] = b.id
        if not b.jobs:
            bad("S10", f"{b.id} has no job")
    for jid in jobs:
        if jid not in seen and not plan.unscheduled.get(jid):
            bad("S10", f"{jid} is missing without a reason")
        if jid in seen and jid in plan.unscheduled:
            bad("S10", f"{jid} is both scheduled and unscheduled")
    blocks = [b for b in plan.blocks if b.jobs and all(j in jobs for j in b.jobs)]

    use: dict[tuple[str, str], list] = defaultdict(list)
    for b in blocks:
        js = [jobs[j] for j in b.jobs]
        length = b.end - b.start
        need = 0.7 * max(j.duration for j in js) + SETUP * (len(js) - 1)
        if not 0 < length <= MAX_BLOCK:
            bad("S9", f"{b.id} lasts {length} min")
        elif length < need:
            bad("S9", f"{b.id} lasts {length} min, below the plausible minimum {need:.0f}")
        if b.start < max(0, *(j.release for j in js)) or b.end > inst.horizon:
            bad("S11", f"{b.id} runs {b.start}-{b.end}")
        for j in js:
            if (j.section, j.line) != (b.section, b.line):
                bad("S6", f"{j.id} is at {j.line}/{j.section}, block {b.id} at {b.line}/{b.section}")
            if (j.power_off or JOB_TYPES[j.type].power or j.dept == "TRD") and not b.power_off:
                bad("S5", f"{j.id} in {b.id}")
            if j.disconnect and not b.disconnect:
                bad("S13", f"{j.id} in {b.id} has no disconnection")
            use["S3", j.crew].append((b.start, b.end, b.section, b.id))
            if j.machine:
                use["S4", j.machine].append((b.start, b.end, b.section, b.id))
        for i, a in enumerate(js):
            for c in js[i + 1:]:
                if frozenset((a.type, c.type)) not in COMPATIBLE:
                    bad("S6", f"{a.id} ({a.type}) with {c.id} ({c.type}) in {b.id}")

    for (rule, res), items in use.items():
        items.sort()
        for (_, e1, k1, b1), (s2, _, k2, b2) in zip(items, items[1:]):
            gap = 0 if b1 == b2 else net.travel_min(k1, k2)
            if b1 == b2 or s2 < e1 + gap:
                bad(rule, f"{res}: {b1} ends {e1}, needs {gap} min travel, {b2} starts {s2}")
        if rule == "S3":
            per_day: dict[int, int] = defaultdict(int)
            for s, e, _, _ in items:
                for d in range(-3, s // SHIFT + 1):
                    if d * SHIFT <= s < d * SHIFT + 1440:
                        per_day[d] += e - s
            for d, m in per_day.items():
                if m > CREW_DAY:
                    bad("S12", f"{res} booked {m} min in the 24 h from minute {d * SHIFT}")

    for i, a in enumerate(blocks):
        for b in blocks[i + 1:]:
            if a.section == b.section and a.start < b.end and b.start < a.end:
                if a.line == b.line:
                    bad("S8", f"{a.id} and {b.id}")
                elif a.disconnect and b.disconnect:
                    bad("S13", f"{a.id} and {b.id} disconnect both lines of section {a.section}")

    if plan.status != "NO_VALID_PLAN":
        end = {j: b.end for b in blocks for j in b.jobs}
        for j in inst.jobs:
            if j.critical and end.get(j.id, 1 << 30) > j.deadline:
                bad("S7", f"{j.id} due {j.deadline}, " + (f"ends {end[j.id]}" if j.id in end else "not scheduled"))

    if trains:
        out += _check_trains(plan, blocks, net)
    return out


def _check_trains(plan, blocks, net) -> list[Violation]:
    out = []
    by_seg = defaultdict(list)
    if not plan.trains:
        return [Violation("S14", "plan has no published train paths")]
    for t in plan.trains:
        order = list(net.order(t["line"]))
        used = [p[0] for p in t["path"]]
        if not used or used[0] not in order or used != order[order.index(used[0]):][:len(used)]:
            out.append(Violation("S14", f"{t['id']} jumps between sections"))
        for (_, _, x), (s, e, _) in zip(t["path"], t["path"][1:]):
            if e < x - EPS:
                out.append(Violation("S14", f"{t['id']} enters section {s} before leaving the previous one"))
        for s, e, x in t["path"]:
            by_seg[t["line"], s].append((e, x, t["id"], t["electric"]))
    for (line, s), occ in by_seg.items():
        occ.sort()
        for (_, x1, a, _), (e2, _, b, _) in zip(occ, occ[1:]):
            if e2 < x1 + CLEAR - EPS:
                out.append(Violation("S14", f"{a} and {b} are both in {line}/{s}"))
        for b in blocks:
            if b.line != line or net.power_zone[b.section] != net.power_zone[s]:
                continue
            if b.section != s and not b.power_off:
                continue
            for e, x, tid, electric in occ:
                if e < b.end - EPS and x > b.start + EPS:
                    if b.section == s:
                        out.append(Violation("S1", f"{tid} is in {line}/{s} during {b.id}"))
                    elif electric:
                        out.append(Violation("S2", f"{tid} is in {line}/{s} during power block {b.id}"))
    return out
