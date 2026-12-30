"""All tunable constants in one place. IDs like A7 refer to docs/ASSUMPTIONS.md."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
MODELS = ROOT / "models"
RESULTS = ROOT / "results"

DAY = 1440
WEEK = 7 * DAY
GRID = 15            # block start grid, minutes
ROUND = 5            # booked durations are rounded up to this
MAX_BLOCK = 240      # blocks above 4 h are "mega blocks" needing Railway Board approval (official, R3)
SETUP = 10           # extra minutes per additional job sharing a block (A9)
CLEAR = 2            # clearing buffer between trains in one block section (A5)
CAUTION = 3          # minutes lost per train on the other line during a signal disconnection (A8)
CREW_DAY = 480       # max booked minutes per crew per calendar day (A12)
SLIP = 30            # a block more than this late is refused by control and its jobs are lost (A15)
MOVED = 15           # a start shift larger than this counts as a plan change

DEPTS = ("ENG", "TRD", "SNT")
DEPT_NAME = {"ENG": "Engineering (track)", "TRD": "TRD (overhead electric)", "SNT": "S&T (signals)"}

# delay weight per minute, by train class (A6)
CLASS_WEIGHT = {"PREMIUM": 3.0, "SUPERFAST": 2.0, "EXPRESS": 1.6, "PASSENGER": 1.2, "FREIGHT": 0.6}


@dataclass(frozen=True)
class JobType:
    code: str
    dept: str
    nominal: tuple[int, int]      # range of department-requested minutes
    machine: str | None
    power: bool                   # needs OHE switched off
    disconnect: bool              # needs signal disconnection
    consequence: int              # weighted delay minutes if the asset fails (A11)
    asset: str
    share: float                  # share of the department's jobs


JOB_TYPES = {t.code: t for t in [
    JobType("TAMPING", "ENG", (90, 180), "TAMPER", False, False, 1750, "track", .28),
    JobType("RAIL_RENEWAL", "ENG", (120, 200), "RAIL_CRANE", True, False, 6500, "track", .14),
    JobType("BALLAST_CLEANING", "ENG", (120, 200), "BCM", False, False, 1500, "track", .12),
    JobType("WELD_REPAIR", "ENG", (45, 100), None, False, False, 6000, "track", .30),
    JobType("TURNOUT_REPAIR", "ENG", (60, 140), None, False, True, 3750, "point", .16),
    JobType("OHE_INSPECTION", "TRD", (60, 120), "TOWER_WAGON", True, False, 3250, "ohe", .45),
    JobType("INSULATOR_CHANGE", "TRD", (45, 90), "TOWER_WAGON", True, False, 4750, "ohe", .35),
    JobType("CONTACT_WIRE", "TRD", (90, 160), "TOWER_WAGON", True, False, 7000, "ohe", .20),
    JobType("POINT_MACHINE", "SNT", (40, 90), None, False, True, 2750, "point", .40),
    JobType("TRACK_CIRCUIT", "SNT", (30, 80), None, False, True, 2250, "signal", .35),
    JobType("SIGNAL_CABLE", "SNT", (50, 110), None, False, True, 2500, "signal", .25),
]}

# Cost of postponing a request at all, by department priority, on top of its failure risk (A11)
OVERDUE = {1: 600, 2: 400, 3: 300, 4: 200}

# Pairs of job types explicitly marked compatible for sharing one block (A10). Everything else is not.
COMPATIBLE = {frozenset(p) for p in [
    ("TAMPING", "OHE_INSPECTION"), ("TAMPING", "INSULATOR_CHANGE"), ("TAMPING", "SIGNAL_CABLE"),
    ("BALLAST_CLEANING", "SIGNAL_CABLE"), ("BALLAST_CLEANING", "INSULATOR_CHANGE"),
    ("WELD_REPAIR", "OHE_INSPECTION"), ("WELD_REPAIR", "INSULATOR_CHANGE"),
    ("WELD_REPAIR", "POINT_MACHINE"), ("WELD_REPAIR", "SIGNAL_CABLE"), ("WELD_REPAIR", "CONTACT_WIRE"),
    ("TURNOUT_REPAIR", "POINT_MACHINE"), ("TURNOUT_REPAIR", "OHE_INSPECTION"),
    ("OHE_INSPECTION", "POINT_MACHINE"), ("OHE_INSPECTION", "TRACK_CIRCUIT"),
    ("OHE_INSPECTION", "SIGNAL_CABLE"), ("INSULATOR_CHANGE", "POINT_MACHINE"),
    ("INSULATOR_CHANGE", "TRACK_CIRCUIT"), ("INSULATOR_CHANGE", "SIGNAL_CABLE"),
    ("CONTACT_WIRE", "SIGNAL_CABLE"), ("CONTACT_WIRE", "POINT_MACHINE"),
    ("RAIL_RENEWAL", "SIGNAL_CABLE"), ("WELD_REPAIR", "WELD_REPAIR"),
]}

# OHE is switched off in feeding zones covering several block sections (A7)
POWER_ZONE = (0, 0, 1, 1, 2, 2, 3, 3, 4, 4, 4)

CREWS = {  # crew id -> (department, home section range)
    "ENG-1": ("ENG", 0, 3), "ENG-2": ("ENG", 2, 6), "ENG-3": ("ENG", 5, 8), "ENG-4": ("ENG", 7, 10),
    "TRD-1": ("TRD", 0, 5), "TRD-2": ("TRD", 5, 10),
    "SNT-1": ("SNT", 0, 3), "SNT-2": ("SNT", 3, 7), "SNT-3": ("SNT", 7, 10),
}
MACHINES = {"TAMPER": ("TAMPER-1", "TAMPER-2"), "RAIL_CRANE": ("RAIL_CRANE-1",), "BCM": ("BCM-1",),
            "TOWER_WAGON": ("TOWER_WAGON-1", "TOWER_WAGON-2")}


@dataclass
class Weights:
    """Objective weights. Common unit: one weighted train-delay minute."""
    delay: float = 1.0
    risk: float = 1.0
    block_min: float = 0.6       # price of one booked block minute
    burst_min: float = 3.0       # price of one expected minute beyond the booked end
    change: float = 40.0         # price of moving a published job
    drop: float = 150.0          # extra price of dropping a published job

    def dict(self):
        return asdict(self)


@dataclass
class PlannerConfig:
    mode: str = "robust"                  # "normal" or "robust"
    levels: tuple = (0.5, 0.65, 0.8, 0.9)       # booking quantiles the solver may choose per block
    point_level: float = 0.5               # duration quantile used by the normal planner
    critical_level: float = 0.9           # critical jobs are never booked below this
    crew_guard: float = 0.0                # if set, crews and machines are kept free until this duration quantile
    cvar: float = 0.3                     # share of the tail (CVaR 90) in the delay cost
    scenarios: int = 40
    use_risk_model: bool = True
    use_duration_model: bool = True
    sharing: bool = True
    min_jobs: int = 0                     # force at least this many jobs (used for equal-workload comparison)
    slots_per_day: int = 5
    time_limit: float = 45.0
    workers: int = 1                      # one worker keeps results repeatable; raise it for speed
    seed: int = 7
    weights: Weights = field(default_factory=Weights)
