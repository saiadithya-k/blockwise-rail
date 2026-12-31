"""Plan data structures shared by planners, simulator, checker and API."""
from __future__ import annotations

import math
from dataclasses import asdict, dataclass, field

from .config import ROUND, SHIFT


def ceil5(x: float) -> int:
    return int(math.ceil(x / ROUND - 1e-9) * ROUND)


def duty_windows(start: int) -> range:
    """The 24-hour duty windows (one starts every 6 hours) that contain this start time."""
    w = int(start // SHIFT)
    return range(w - 3, w + 1)


@dataclass
class Block:
    id: str
    section: int
    line: str
    start: int
    end: int                      # booked end
    jobs: list[str]
    power_off: bool
    disconnect: bool
    level: float | None = None    # booking quantile chosen by the solver
    cost: dict = field(default_factory=dict)


@dataclass
class Plan:
    planner: str
    seed: int
    status: str                   # OPTIMAL / FEASIBLE / HEURISTIC / NO_VALID_PLAN
    blocks: list[Block]
    unscheduled: dict[str, str]   # job id -> reason
    solver: dict = field(default_factory=dict)
    trains: list[dict] = field(default_factory=list)
    simulated: bool = True

    def starts(self) -> dict[str, int]:
        return {j: b.start for b in self.blocks for j in b.jobs}

    def block_of(self, jid: str) -> Block | None:
        return next((b for b in self.blocks if jid in b.jobs), None)

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, d: dict) -> Plan:
        d = dict(d)
        d["blocks"] = [Block(**b) for b in d["blocks"]]
        return cls(**d)
