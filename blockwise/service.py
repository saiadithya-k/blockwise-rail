"""Turns plans into the JSON the dashboard reads. Used by the API and by the static export."""
from __future__ import annotations

import json
from dataclasses import asdict

import numpy as np
import pandas as pd

from . import corridor as C
from .baselines import greedy, smart_greedy
from .checker import RULES, check
from .config import DATA, DEPT_NAME, RESULTS, PlannerConfig
from .explain import explain
from .instance import Instance, generate
from .optimise import Beliefs, normal
from .plan import Plan
from .reliability import plan_for_target, predict_survival
from .simulate import failure_rate, make_scenarios, sample_ratios, simulate, true_risk

KPIS = ("weighted_delay", "delay_min", "critical_done_pct", "burst_blocks_pct", "booked_hours", "total_cost")
NOTICE = "Simulated decision support. Not connected to any railway system. Cannot approve real blocks."


def net_info(net: C.Corridor) -> dict:
    return {"id": net.id, "name": net.name, "zone": net.zone, "codes": net.codes, "names": net.names,
            "km": [float(x) for x in net.km], "sections": [net.section_name(s) for s in range(net.n)],
            "crews": list(net.crews), "machines": [m for ms in net.machines.values() for m in ms],
            "trains": len(net.paths), "observed_days": sum(p.observed for p in net.paths),
            "late_mean": round(net.late_scale * float(C.zone_lateness(net.zone)["mean"].mean()), 1)}


def meta() -> dict:
    return {"departments": DEPT_NAME, "rules": RULES, "notice": NOTICE, "stations": len(C.national()[0]),
            "corridors": C.catalogue()[["id", "name", "zone", "km"]].to_dict("records")}


def compact_trains(plan: Plan, net: C.Corridor) -> list:
    """[id, name, class, line, first section, [entry0, exit0, entry1, ...]] in whole minutes."""
    return [[t["id"], t["name"], t["cls"], t["line"], list(net.order(t["line"])).index(t["path"][0][0]),
             [round(v) for p in t["path"] for v in p[1:]]] for t in plan.trains]


def view(inst: Instance, plan: Plan, scenarios, ratios, before: Plan | None = None, event: str | None = None,
         explain_all: bool = True) -> dict:
    risk = true_risk(inst)
    runs = [simulate(plan, inst, s, True, risk) for s in scenarios]
    fail = float(failure_rate(plan, inst, ratios).mean())
    ex = max(runs, key=lambda r: (len(r.cancelled), r.metrics["burst_min"]))         # the worst week is the one to show
    s = {x: plan.solver.get(x) for x in ("seconds", "gap", "columns", "invalid_reason", "missed_critical", "reliability")}
    return {
        "planner": plan.planner, "status": plan.status, "blocks": [asdict(b) for b in plan.blocks],
        "unscheduled": plan.unscheduled, "solver": s, "trains": compact_trains(plan, inst.net),
        "violations": [str(v) for v in check(inst, plan)], "survives": round(1 - fail, 3), "duration_scenarios": len(ratios),
        "kpi": {m: round(float(np.mean([r.metrics[m] for r in runs])), 1) for m in KPIS}, "train_scenarios": len(runs),
        "actual": {b: [round(a), round(e)] for b, (a, e) in ex.actual.items()}, "cancelled": ex.cancelled,
        "explanations": {j.id: slim(explain(inst, plan, j.id, before, event)) for j in inst.jobs} if explain_all else {}}


def slim(e: dict) -> dict:
    return {"text": e["text"], "source": e["source"],
            "documents": [{k: d[k] for k in ("id", "clause", "url")} for d in e["documents"]]}


def job_rows(inst: Instance) -> list[dict]:
    return [{k: v for k, v in asdict(j).items() if k not in ("features", "requested_at", "carried")} for j in inst.jobs]


def bundle(cid: str, seed: int = 42, target: float = .15, limit: float = 40) -> dict:
    """One simulated week on one corridor, planned four ways."""
    inst = generate(seed, corridor=cid)
    bel = Beliefs(inst, PlannerConfig(mode="normal"))
    scs, ratios = make_scenarios(inst, 20), sample_ratios(inst, 200)
    kw = {"full_workload": True, "time_limit": limit}
    best, cal = plan_for_target(inst, target, **kw)
    plans = {"requested": greedy(inst), "greedy": smart_greedy(inst, .9, bel=bel), "normal": normal(inst, **kw), "robust": best}
    out = {"net": net_info(inst.net), "seed": seed, "jobs": job_rows(inst), "target": cal.target, "plans": {}}
    for k, p in plans.items():
        p.solver.setdefault("reliability", {"predicted": round(predict_survival(p, inst, bel), 3)})
        out["plans"][k] = view(inst, p, scs, ratios, explain_all=k in ("normal", "robust"))
    if (n := _notices(cid)):
        out["notices"] = n
    return out


def _notices(cid: str) -> list[dict]:
    """Real blocks announced by Southern Railway on this corridor, for display beside the simulated ones."""
    from .southern import IDS, notices
    if cid not in IDS:
        return []
    d = notices()
    return [{"place": r["place"], "kind": r["kind"], "sections": list(r["sections"]),
             "t0": int(r["t0"]), "length": int(r["length"]),
             "dates": r["dates"], "days": sorted({pd.Timestamp(x).weekday() for x in r["dates"]}), "source": r["source"]}
            for _, r in d[d.corridor == cid].iterrows()]


def evidence() -> dict:
    """Result tables for the dashboard. Missing files are skipped, so a partial run still shows something."""
    out = {}
    for name in ("hypotheses", "rivals", "targets", "shifts", "ablation_summary", "replan_summary",
                 "risk_summary", "lateness_model", "stress",
                 "southern_summary", "southern_tests", "southern_notices", "southern_notices_test"):
        f = RESULTS / f"{name}.csv"
        if f.exists():
            df = pd.read_csv(f)
            out[name] = json.loads(df.round(4).to_json(orient="records"))
    f = RESULTS / "southern_curves.json"
    if f.exists():
        out["southern_curves"] = json.loads(f.read_text())
        out["southern_sources"] = pd.read_csv(DATA / "southern" / "blocks.csv")[["id", "source"]].to_dict("records")
    f = RESULTS / "reliability.csv"
    if f.exists():
        g = pd.read_csv(f).groupby(["method", "rule"])[["fail", "total_cost", "weighted_delay", "booked_hours"]]
        m, n = g.mean(), g.count()
        half = 2.02 * g.std() / n.pow(.5)
        out["reliability"] = [{"method": a, "rule": b, **m.loc[(a, b)].round(4).to_dict(),
                               **{f"{k}_ci": round(float(v), 4) for k, v in half.loc[(a, b)].items()}} for a, b in m.index]
    return out
