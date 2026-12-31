"""Problem instances: generator, validation and JSON round trip. All maintenance data is SIMULATED."""
from __future__ import annotations

import json
from dataclasses import asdict, dataclass, field

import numpy as np

from . import corridor as C
from .config import COMPATIBLE, DAY, DEPTS, JOB_TYPES, MAX_BLOCK

LINES = C.LINES
JOBS_PER_KM = 0.31          # weekly jobs per track-km, i.e. about 80 on a 130 km double line (A21)
FEATURES = ("asset_age", "gmt", "days_since", "defects", "prev_failures", "rain",
            "crew_exp", "machine_age", "access")


@dataclass
class Job:
    id: str
    dept: str
    type: str
    section: int
    line: str
    duration: int               # minutes requested by the department (rated output, no buffer)
    release: int
    deadline: int               # latest finish, minutes from week start
    critical: bool
    priority: int               # 1 (highest) .. 4, the department's own judgement
    crew: str
    machine: str | None
    power_off: bool
    disconnect: bool
    requested_at: int           # order in which the request reached control
    consequence: int
    features: dict = field(default_factory=dict)
    carried: int = 0            # how many weekly plans have already postponed this job


@dataclass
class Freight:
    id: str
    line: str
    ready: int
    speed: int
    electric: bool


@dataclass
class Instance:
    seed: int
    jobs: list[Job]
    freight: list[Freight]           # freight known when planning
    days: int = 7
    corridor: str = C.DEFAULT
    simulated: bool = True
    note: str = "SIMULATED jobs, assets, crews, machines, freight. Real: stations, timetable, observed lateness."

    @property
    def net(self) -> C.Corridor:
        return C.get(self.corridor)

    @property
    def horizon(self) -> int:
        return self.days * DAY

    def job(self, jid: str) -> Job:
        return {j.id: j for j in self.jobs}[jid]

    def to_json(self) -> str:
        return json.dumps(asdict(self))

    @classmethod
    def from_dict(cls, d: dict) -> Instance:
        d = dict(d)
        d["jobs"] = [Job(**j) for j in d["jobs"]]
        d["freight"] = [Freight(**f) for f in d["freight"]]
        return cls(**d)

    @classmethod
    def from_json(cls, s: str) -> Instance:
        return cls.from_dict(json.loads(s))


def compatible(a: Job, b: Job) -> bool:
    """Sharing is allowed only for pairs marked compatible that also use different crews and machines."""
    return (frozenset((a.type, b.type)) in COMPATIBLE and a.crew != b.crew
            and (a.machine is None or a.machine != b.machine))


def asset_features(rng, n: int, rain) -> dict:
    return {
        "asset_age": np.round(rng.gamma(4, 4.2, n), 1),
        "gmt": np.round(rng.normal(42, 12, n).clip(8, 80), 1),        # gross million tonnes per year
        "days_since": rng.integers(10, 420, n),
        "defects": rng.poisson(1.3, n),
        "prev_failures": rng.poisson(0.5, n),
        "rain": np.broadcast_to(rain, n).copy(),
        "crew_exp": np.round(rng.beta(4, 3, n), 2),
        "machine_age": np.round(rng.uniform(1, 15, n), 1),
        "access": np.round(rng.beta(2, 4, n), 2),
    }


def _dept_view(rng, f: dict, i: int) -> float:
    """The department's rough, noisy feel for risk: it sees defects and lateness, not the full picture."""
    return 0.5 * f["defects"][i] + f["days_since"][i] / 200 + rng.normal(0, 0.8)


def generate(seed: int, n_jobs: int | None = None, days: int = 7, freight_per_day: float = 16,
             corridor: str = C.DEFAULT) -> Instance:
    """One simulated planning problem. By default the workload scales with track length."""
    net = C.get(corridor)
    jobs_per_week = 2 * float(net.km[-1]) * JOBS_PER_KM
    rng = np.random.default_rng([seed, 11])
    n = n_jobs or max(6, round(jobs_per_week * rng.uniform(.8, 1.2) * days / 7))
    horizon = days * DAY
    rain = float(rng.random() < 0.35)
    dept = rng.choice(DEPTS, n, p=[.46, .25, .29])
    f = asset_features(rng, n, rain)
    # crews and machines have one experience/age value each, not one per job
    crew_exp = {c: round(float(rng.beta(4, 3)), 2) for c in net.crews}
    mach_age = {m: round(float(rng.uniform(1, 15)), 1) for ms in net.machines.values() for m in ms}
    jobs = []
    # departments raise work around the same trouble spots, which is what makes sharing possible
    hot = rng.dirichlet(np.full(net.n * 2, 1.2))
    for i in range(n):
        types = [t for t in JOB_TYPES.values() if t.dept == dept[i]]
        t = types[rng.choice(len(types), p=[x.share for x in types])]
        loc = int(rng.choice(net.n * 2, p=hot))
        sec, line = loc // 2, LINES[loc % 2]
        crews = [c for c, (d, lo, hi) in net.crews.items() if d == t.dept and lo <= sec <= hi]
        crew = str(rng.choice(crews))
        machine = str(rng.choice(net.machines[t.machine])) if t.machine else None
        critical = bool(rng.random() < 0.12)
        view = _dept_view(rng, f, i)
        prio = 1 if critical else int(np.clip(4 - view, 1.6, 4.4).round())
        release = int(rng.integers(0, max(1, days - 5) * 2)) * DAY // 2 if rng.random() < .25 else 0
        if critical:
            deadline = min(horizon, release + int(rng.integers(3, 7)) * DAY)
        else:
            deadline = release + int(rng.integers(5, 22)) * DAY
        feats = {k: (float(v[i]) if k not in ("days_since", "defects", "prev_failures") else int(v[i]))
                 for k, v in f.items()}
        feats["crew_exp"] = crew_exp[crew]
        feats["machine_age"] = mach_age[machine] if machine else 0.0
        jobs.append(Job(f"{t.dept}{i:03d}", t.dept, t.code, sec, line, int(5 * round(rng.integers(*t.nominal) / 5)),
                        release, deadline, critical, prio, crew, machine, t.power, t.disconnect,
                        int(rng.integers(0, 5 * DAY)), t.consequence, feats))
    inst = Instance(seed, jobs, freight(np.random.default_rng([seed, 12]), days, freight_per_day), days, corridor)
    validate(inst)
    return inst


def freight(rng, days: int, per_day: float, tag: str = "F", t0: int = -DAY // 2) -> list[Freight]:
    out = []
    for line in LINES:
        for k, t in enumerate(sorted(rng.uniform(t0, days * DAY, rng.poisson(per_day * (days - t0 / DAY))))):
            out.append(Freight(f"{tag}{line[0]}{k:03d}", line, int(t), int(rng.integers(42, 62)),
                               bool(rng.random() < 0.85)))
    return out


def validate(inst: Instance) -> None:
    """Raise ValueError listing every problem found in an instance."""
    net = inst.net
    err = []
    ids = [j.id for j in inst.jobs]
    if len(set(ids)) != len(ids):
        err.append("duplicate job ids")
    for j in inst.jobs:
        t = JOB_TYPES.get(j.type)
        if t is None:
            err.append(f"{j.id}: unknown type {j.type}")
            continue
        checks = [
            (j.dept == t.dept, "department does not match job type"),
            (0 <= j.section < net.n, "section outside corridor"),
            (j.line in LINES, "unknown line"),
            (0 < j.duration <= MAX_BLOCK, "duration must be 1..240 min"),
            (0 <= j.release < j.deadline, "release must be before deadline"),
            (1 <= j.priority <= 4, "priority must be 1..4"),
            (j.crew in net.crews and net.crews[j.crew][0] == j.dept, "crew unknown or from another department"),
            ((j.machine is None) == (t.machine is None)
             and (j.machine is None or j.machine in net.machines[t.machine]), "wrong machine"),
            (j.power_off or j.dept != "TRD", "OHE work must request power-off"),
            (j.disconnect == t.disconnect, "signal disconnection flag wrong"),
            (set(FEATURES) <= set(j.features), "missing features"),
        ]
        err += [f"{j.id}: {msg}" for ok, msg in checks if not ok]
    if not inst.simulated:
        err.append("instances must be labelled simulated")
    if err:
        raise ValueError("; ".join(err))

