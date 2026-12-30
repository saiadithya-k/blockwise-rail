"""FastAPI backend for the dashboard. Simulated decision support only."""
from __future__ import annotations

import json
import threading
from collections import OrderedDict
from datetime import datetime, timezone
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, Field

from . import service
from .baselines import fcfs, greedy
from .config import CREWS, DAY, MACHINES, RESULTS, ROOT, PlannerConfig, Weights
from .instance import generate
from .optimise import Context, guarded, optimise
from .plan import Plan
from .replan import Disruption, apply_event, diff, keep_going, repair_greedy, replan
from .simulate import make_scenarios

app = FastAPI(title="Blockwise", description=service.meta()["notice"])
WEB = Path(__file__).parent / "web"
STATE = ROOT / "state"
LOCK = threading.Lock()                          # one solve at a time on a laptop
PLANS: OrderedDict[str, tuple] = OrderedDict()   # plan id -> (instance, plan)


class WhatIf(BaseModel):
    seed: int = Field(42, ge=0, le=10**6)
    planner: str = Field("guarded", pattern="^(fcfs|greedy|normal|robust|guarded|guarded_same_workload)$")
    delay: float = Field(1, ge=0, le=20)
    risk: float = Field(1, ge=0, le=20)
    block_min: float = Field(.6, ge=0, le=20)
    burst_min: float = Field(3, ge=0, le=50)
    cvar: float = Field(.3, ge=0, le=1)
    sharing: bool = True
    unavailable: str | None = None               # crew or machine out for the whole week
    time_limit: float = Field(30, ge=2, le=120)


class Event(BaseModel):
    plan_id: str
    resource: str
    day: float = Field(ge=0, le=6.5)
    hours: float = Field(gt=0, le=96)
    method: str = Field("minimal", pattern="^(minimal|full|greedy|none)$")


class Decision(BaseModel):
    plan_id: str
    block_id: str
    decision: str = Field(pattern="^(approve|reject)$")
    officer: str = Field(min_length=2, max_length=60)
    note: str = Field("", max_length=300)


def _keep(inst, plan) -> str:
    pid = f"P{len(PLANS) + 1}-{datetime.now().strftime('%H%M%S%f')}"
    PLANS[pid] = (inst, plan)
    while len(PLANS) > 20:
        PLANS.popitem(last=False)
    return pid


def _get(pid: str):
    if pid not in PLANS:
        raise HTTPException(404, "Plan not found. Solve it again; plans are kept in memory only.")
    return PLANS[pid]


@app.get("/")
def home():
    return FileResponse(WEB / "index.html")


@app.get("/api/meta")
def get_meta():
    return service.meta()


@app.get("/demo.json")
def demo():
    f = RESULTS / "demo.json"
    if not f.exists():
        raise HTTPException(404, "Run `blockwise demo` once to build the sample week.")
    return FileResponse(f)


@app.get("/api/results")
def get_results():
    return service.results()


@app.post("/api/plan")
def make_plan(q: WhatIf):
    inst = generate(q.seed)
    w = Weights(delay=q.delay, risk=q.risk, block_min=q.block_min, burst_min=q.burst_min)
    ctx = Context()
    if q.unavailable:
        if q.unavailable not in CREWS and q.unavailable not in {m for ms in MACHINES.values() for m in ms}:
            raise HTTPException(422, f"Unknown crew or machine {q.unavailable}")
        if q.planner in ("fcfs", "greedy", "guarded_same_workload"):
            raise HTTPException(422, "Resource outages need the normal, robust or guarded planner.")
        ctx.unavailable = {q.unavailable: [(0, 7 * DAY)]}
    with LOCK:
        if q.planner in ("fcfs", "greedy"):
            plan = {"fcfs": fcfs, "greedy": greedy}[q.planner](inst)
        else:
            mode = "normal" if q.planner == "normal" else "robust"
            cfg = PlannerConfig(mode=mode, cvar=q.cvar, sharing=q.sharing, time_limit=q.time_limit, weights=w,
                                crew_guard=.9 if q.planner == "guarded" else 0.0)
            if q.planner == "guarded_same_workload":
                ref = optimise(inst, PlannerConfig(mode="normal", time_limit=q.time_limit))
                plan = guarded(inst, ref, weights=w, time_limit=q.time_limit)
            else:
                plan = optimise(inst, cfg, ctx, q.planner)
        return {"plan_id": _keep(inst, plan), "seed": q.seed, "jobs": service.job_rows(inst),
                **service.view(inst, plan)}


@app.post("/api/replan")
def make_repair(q: Event):
    inst, plan = _get(q.plan_id)
    if q.resource not in CREWS and q.resource not in {m for ms in MACHINES.values() for m in ms}:
        raise HTTPException(422, f"Unknown crew or machine {q.resource}")
    now = int(q.day * DAY) // 15 * 15
    d = Disruption(now, "outage", f"{q.resource} unavailable for {q.hours:.0f} h",
                   {q.resource: [(now, now + int(q.hours * 60))]})
    with LOCK:
        new = {"none": keep_going, "greedy": repair_greedy}[q.method](inst, plan, d) if q.method in ("none", "greedy") \
            else replan(inst, plan, d, q.method == "minimal", PlannerConfig(time_limit=20, crew_guard=.9))
        ni = apply_event(inst, plan, d)[0]
        return {"plan_id": _keep(ni, new), "event": d.detail, "now": now, "diff": diff(plan, new),
                **service.view(ni, new, make_scenarios(ni, 20), plan, d.detail)}


@app.post("/api/decision")
def decide(q: Decision):
    """Records a human decision in a local audit log. It changes nothing outside this program."""
    inst, plan = _get(q.plan_id)
    if q.block_id not in {b.id for b in plan.blocks}:
        raise HTTPException(404, "Block not found in this plan.")
    if q.decision == "approve":
        from .checker import check
        if plan.status == "NO_VALID_PLAN" or check(inst, plan):
            raise HTTPException(409, "The plan breaks a hard rule or misses a critical deadline: not accepted.")
    STATE.mkdir(exist_ok=True)
    row = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "simulated": True, **q.model_dump()}
    with open(STATE / "decisions.jsonl", "a", encoding="utf-8") as f:
        f.write(json.dumps(row) + "\n")
    return row


@app.get("/api/decisions")
def decisions():
    f = STATE / "decisions.jsonl"
    return JSONResponse([json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() else [])


@app.post("/api/check")
def check_plan(body: dict):
    """Verify any plan JSON against the instance of its seed."""
    from .checker import check
    try:
        plan = Plan.from_dict(body)
        inst = generate(plan.seed)
    except (KeyError, TypeError, ValueError) as e:
        raise HTTPException(422, f"Not a plan: {e}") from e
    return {"violations": [str(v) for v in check(inst, plan)]}
