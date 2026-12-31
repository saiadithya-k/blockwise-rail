"""What happens to a plan's blocks once real durations are known. Shared by the simulator and by planners that
want to predict their own reliability. Knows nothing about the hidden world."""
from __future__ import annotations

from dataclasses import dataclass, field

from .config import MOVED, SETUP, SLIP
from .instance import Instance


@dataclass
class Execution:
    actual: dict[str, tuple[float, float]]      # block id -> actual start/end
    cancelled: list[str]                        # block ids
    done: dict[str, float]                      # job id -> finish time
    changes: int
    metrics: dict = field(default_factory=dict)


def execute_blocks(plan, inst: Instance, ratio: dict[str, float], slip: float = SLIP) -> Execution:
    """Roll blocks forward in time. Late crews, machines or an overrunning neighbour push a start back;
    beyond `slip` minutes control refuses the block and its jobs are lost for this week."""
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
                start = max(start, end + inst.net.travel_min(sec, b.section))
        if start - b.start > slip:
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
        if start - b.start > MOVED:
            changes += len(members)
    return Execution(actual, cancelled, done, changes)


def survives(ex: Execution, inst: Instance) -> bool:
    """A week survives when no block is lost and every critical job finishes by its deadline."""
    return not ex.cancelled and all(ex.done.get(j.id, 1e9) <= j.deadline for j in inst.jobs if j.critical)
