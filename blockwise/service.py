"""Turns plans into the JSON the dashboard reads. Used by the API and by the static demo export."""
from __future__ import annotations

from dataclasses import asdict

import numpy as np
import pandas as pd

from . import corridor as C
from .checker import RULES, check
from .config import CREWS, DEPT_NAME, MACHINES, RESULTS
from .experiments import ci, hours_saved
from .explain import explain
from .instance import Instance
from .plan import Plan
from .simulate import make_scenarios, simulate, true_risk

KPIS = ("delay_min", "weighted_delay", "jobs_done_pct", "critical_done_pct", "survived", "burst_blocks_pct", "changes",
        "booked_hours", "risk_left", "total_cost")


def meta() -> dict:
    st = C.stations()
    return {"stations": [{"code": r.code, "name": r.name_, "km": r.km} for r in
                         st.rename(columns={"name": "name_"}).itertuples()],
            "sections": [C.section_name(s) for s in range(C.N_SEC)], "departments": DEPT_NAME, "rules": RULES,
            "crews": list(CREWS), "machines": [m for ms in MACHINES.values() for m in ms],
            "notice": "Simulated decision support. Not connected to any railway system. Cannot approve real blocks."}


def compact_trains(plan: Plan) -> list:
    """[id, name, class, line, [entry0, exit0, entry1, ...]] in whole minutes."""
    return [[t["id"], t["name"], t["cls"], t["line"], [round(v) for p in t["path"] for v in p[1:]]]
            for t in plan.trains]


def view(inst: Instance, plan: Plan, scenarios=None, before: Plan | None = None, event: str | None = None,
         explain_all: bool = True, show_scenario: int = 0) -> dict:
    scenarios = scenarios if scenarios is not None else make_scenarios(inst, 20)
    risk = true_risk(inst)
    runs = [simulate(plan, inst, s, True, risk) for s in scenarios]
    ex = runs[show_scenario]
    k = {m: ci([r.metrics[m] for r in runs]) for m in KPIS}
    s = {x: plan.solver.get(x) for x in ("seconds", "gap", "objective", "columns", "invalid_reason", "missed_critical")}
    return {
        "planner": plan.planner, "status": plan.status, "blocks": [asdict(b) for b in plan.blocks],
        "unscheduled": plan.unscheduled, "solver": s, "trains": compact_trains(plan),
        "violations": [str(v) for v in check(inst, plan)], "hours_saved": round(hours_saved(inst, plan), 1),
        "kpi": {m: [round(a, 2), round(b, 2)] for m, (a, b) in k.items()}, "kpi_scenarios": len(runs),
        "actual": {b: [round(a), round(e)] for b, (a, e) in ex.actual.items()}, "cancelled": ex.cancelled,
        "explanations": {j.id: explain(inst, plan, j.id, before, event) for j in inst.jobs} if explain_all else {}}


def job_rows(inst: Instance) -> list[dict]:
    return [{k: v for k, v in asdict(j).items() if k != "features"} for j in inst.jobs]


def results() -> dict:
    out = {}
    for name in ("summary_normal", "summary_stress", "summary_held_to_booked_end", "paired_normal", "summary_followup",
                 "summary_replan",
                 "summary_sweep"):
        f = RESULTS / f"{name}.csv"
        if f.exists():
            df = pd.read_csv(f).round(3)
            out[name] = df.replace({np.nan: None}).to_dict("records")
    return out
