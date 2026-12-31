"""FastAPI backend. Interactive API documentation is at /docs. Simulated decision support only."""
from __future__ import annotations

import json
import os
import threading
import time
from collections import Counter, OrderedDict
from datetime import datetime, timezone
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, PlainTextResponse
from pydantic import BaseModel, Field

from . import __version__, models, monitor, service
from . import corridor as C
from .baselines import smart_greedy
from .checker import check
from .config import DAY, RESULTS, ROOT, PlannerConfig, Weights
from .instance import Instance, generate
from .log import event
from .optimise import Context, optimise
from .plan import Block, Plan
from .reliability import plan_for_target
from .replan import Disruption, apply_event, diff, keep_going, repair_greedy, replan
from .simulate import make_scenarios, sample_ratios
from .southern import IDS
from .traffic import publish

app = FastAPI(title="Blockwise", version=__version__, description=service.NOTICE)
ORIGINS = os.environ.get("BLOCKWISE_ORIGINS", "https://blockwise-rail.vercel.app").split(",")    # pages that may call this API
app.add_middleware(CORSMiddleware, allow_origins=ORIGINS, allow_methods=["GET", "POST"], allow_headers=["content-type"])
WEB = Path(__file__).parent / "web"
STATE = ROOT / "state"
SMALL = bool(os.environ.get("RENDER"))           # Render sets this itself; its free plan has 512 MB and a tenth of a CPU
HOSTED = SMALL or bool(os.environ.get("VERCEL"))
READ_ONLY = os.environ.get("BLOCKWISE_READ_ONLY", "1" if HOSTED else "0") == "1"  # public hosting stores no decisions
MAX_SOLVE = float(os.environ.get("BLOCKWISE_MAX_SECONDS", "20" if SMALL else "40"))
MAX_JOBS = int(os.environ.get("BLOCKWISE_MAX_JOBS", "110" if SMALL else "220"))      # a free host with 512 MB needs a lower limit
LOCK = threading.Lock()                          # one solve at a time on a small machine
PLANS: OrderedDict[str, tuple[Instance, Plan]] = OrderedDict()
STATS: Counter = Counter()


class PlanRequest(BaseModel):
    corridor: str = Field(C.DEFAULT, pattern="^[A-Za-z]{1,6}-[A-Za-z]{1,6}$", description="Two station codes on one route")
    seed: int = Field(42, ge=0, le=10**6, description="Number of the simulated week")
    planner: Literal["greedy", "normal", "robust"] = "robust"
    target: float = Field(.15, ge=.02, le=.5, description="Share of weeks that may fail (robust only)")
    delay: float = Field(1, ge=0, le=20)
    risk: float = Field(1, ge=0, le=20)
    burst_min: float = Field(3, ge=0, le=50)
    sharing: bool = True
    full_workload: bool = True
    unavailable: str | None = Field(None, max_length=20, description="Crew or machine missing all week")
    time_limit: float = Field(20, ge=2, le=120)


class SentBlock(BaseModel):
    id: str = Field(max_length=10)
    section: int = Field(ge=0, le=100)
    line: Literal["DN", "UP"]
    start: int = Field(ge=0, le=20000)
    end: int = Field(ge=0, le=20000)
    jobs: list[str] = Field(min_length=1, max_length=3)
    power_off: bool
    disconnect: bool


class SentPlan(BaseModel):
    """A plan that the page still has. Hosts that start fresh machines at any time may have forgotten it."""
    corridor: str = Field(pattern="^[A-Za-z]{1,6}-[A-Za-z]{1,6}$")
    seed: int = Field(ge=0, le=10**6)
    blocks: list[SentBlock] = Field(max_length=300)
    unscheduled: dict[str, str] = Field(default_factory=dict, max_length=300)


class Outage(BaseModel):
    plan_id: str
    plan: SentPlan | None = None
    resource: str = Field(max_length=20)
    day: float = Field(ge=0, le=6.5)
    hours: float = Field(gt=0, le=96)
    method: Literal["minimal", "full", "greedy", "none", "auto"] = "auto"   # auto: quick repair, then optimiser if needed


class Decision(BaseModel):
    plan_id: str
    block_id: str
    decision: Literal["approve", "reject"]
    officer: str = Field(min_length=2, max_length=60)
    note: str = Field("", max_length=300)


class Finished(BaseModel):
    plan_id: str
    job_id: str
    actual_minutes: float = Field(gt=0, le=1440)


@app.middleware("http")
async def measure(request: Request, call_next):
    t0 = time.perf_counter()
    try:
        response = await call_next(request)
    except Exception as e:
        STATS["errors"] += 1
        event("request failed", 40, path=request.url.path, error=f"{type(e).__name__}: {e}")
        return JSONResponse({"detail": "The planner hit an unexpected error. It was logged."}, 500)
    STATS["requests"] += 1
    STATS["request_ms"] += round(1000 * (time.perf_counter() - t0))
    return response


@app.exception_handler(C.RouteError)
async def route_error(_: Request, e: C.RouteError):
    return JSONResponse({"detail": str(e)}, 422)


def _keep(inst: Instance, plan: Plan) -> str:
    STATS["plans"] += 1
    STATS[f"status_{plan.status}"] += 1
    STATS["solve_ms"] += round(1000 * plan.solver["seconds"])
    STATS["violations"] += len(check(inst, plan))
    pid = f"P{STATS['plans']}-{datetime.now().strftime('%H%M%S%f')}"
    PLANS[pid] = (inst, plan)
    while len(PLANS) > 20:
        PLANS.popitem(last=False)
    return pid


def _get(pid: str) -> tuple[Instance, Plan]:
    if pid not in PLANS:
        raise HTTPException(404, "Plan not found. Solve it again: only the last 20 plans are kept.")
    return PLANS[pid]


def _rebuild(s: SentPlan) -> tuple[Instance, Plan]:
    """The week follows from corridor and seed. The blocks come from outside, so they are trusted only after a full check."""
    inst = generate(s.seed, corridor=s.corridor.upper())
    if len(inst.jobs) > MAX_JOBS:
        raise HTTPException(422, "This corridor is too long for this server.")
    plan = Plan("robust", s.seed, "FEASIBLE", [Block(**b.model_dump()) for b in s.blocks],
                {k: v[:200] for k, v in s.unscheduled.items()})
    real = {j.id for j in inst.jobs}
    if all(b.section < inst.net.n and real.issuperset(b.jobs) for b in plan.blocks):
        publish(inst, plan)
        if not check(inst, plan):
            return inst, plan
    raise HTTPException(422, "The plan sent by the page breaks a rule. Solve it again.")


def _known(net: C.Corridor, res: str) -> str:
    if res not in net.crews and res not in {m for ms in net.machines.values() for m in ms}:
        raise HTTPException(422, f"{net.id} has no crew or machine called {res}.")
    return res


@app.get("/", include_in_schema=False)
def home():
    return FileResponse(WEB / "index.html")


@app.get("/api/health")
def health() -> dict:
    """Is the service ready, and which model version is it using?"""
    return {"status": "ok", "version": __version__, "model": models.info()["version"], "read_only": READ_ONLY,
            "forecast": monitor.coverage(STATE / "actuals.jsonl")["status"], "simulated": True}


@app.get("/metrics", response_class=PlainTextResponse)
def metrics() -> str:
    """Counters in Prometheus text format."""
    lines = [f"blockwise_{k.lower()}_total {v}" for k, v in sorted(STATS.items())]
    return "\n".join([*lines, f"blockwise_plans_in_memory {len(PLANS)}", ""])


@app.get("/api/meta")
def get_meta() -> dict:
    return service.meta()


@app.get("/india.json", include_in_schema=False)
def india():
    return _file("india.json")


@app.get("/evidence.json", include_in_schema=False)
def evidence():
    return service.evidence()


@app.get("/corridors/{cid}.json", include_in_schema=False)
def ready(cid: str):
    if cid not in {*C.catalogue().id, *IDS}:
        raise HTTPException(404, "No saved week for this corridor.")
    return _file(f"corridors/{cid}.json")


def _file(name: str) -> FileResponse:
    f = RESULTS / name
    if not f.exists():
        raise HTTPException(404, "Run `blockwise demo` once to build the saved weeks.")
    return FileResponse(f)


@app.get("/api/corridor/{cid}")
def corridor(cid: str) -> dict:
    """Describe any corridor in India, given as FROM-TO station codes."""
    return service.net_info(C.get(cid.upper()))


@app.post("/api/plan")
def make_plan(q: PlanRequest) -> dict:
    """Generate a simulated week on a corridor, plan it and check the plan."""
    inst = generate(q.seed, corridor=q.corridor.upper())
    if len(inst.jobs) > MAX_JOBS:
        raise HTTPException(422, f"{inst.corridor} needs {len(inst.jobs)} jobs a week. "
                                 f"Pick a corridor below about {round(MAX_JOBS / .62, -1):.0f} km here.")
    w = Weights(delay=q.delay, risk=q.risk, burst_min=q.burst_min)
    limit = min(q.time_limit, MAX_SOLVE)
    ctx = Context(unavailable={_known(inst.net, q.unavailable): [(0, 7 * DAY)]}) if q.unavailable else Context()
    if not LOCK.acquire(timeout=90):
        raise HTTPException(503, "The planner is busy with another request. Try again in a minute.")
    try:
        if q.planner == "greedy":
            if q.unavailable:
                raise HTTPException(422, "Missing crews need the normal or robust planner.")
            plan = smart_greedy(inst, .9)
        elif q.planner == "robust" and not q.unavailable:
            plan, _ = plan_for_target(inst, q.target, weights=w, sharing=q.sharing, full_workload=q.full_workload, time_limit=limit)
        else:
            cfg = PlannerConfig(mode=q.planner, crew_guard=.9 if q.planner == "robust" else 0.0, sharing=q.sharing, weights=w,
                                full_workload=q.full_workload, time_limit=limit)
            plan = optimise(inst, cfg, ctx, q.planner)
        out = service.view(inst, plan, make_scenarios(inst, 10), sample_ratios(inst, 200))
    finally:
        LOCK.release()
    return {"plan_id": _keep(inst, plan), "seed": q.seed, "net": service.net_info(inst.net), "jobs": service.job_rows(inst), **out}


@app.post("/api/replan")
def make_repair(q: Outage) -> dict:
    """Repair a plan after a crew or machine becomes unavailable."""
    inst, plan = _rebuild(q.plan) if q.plan and q.plan_id not in PLANS else _get(q.plan_id)
    _known(inst.net, q.resource)
    now = int(q.day * DAY) // 15 * 15
    d = Disruption(now, "outage", f"{q.resource} unavailable for {q.hours:.0f} h", {q.resource: [(now, now + int(q.hours * 60))]})
    with LOCK:
        if q.method in ("none", "greedy"):
            new = {"none": keep_going, "greedy": repair_greedy}[q.method](inst, plan, d)
        else:
            new = repair_greedy(inst, plan, d)
            if q.method != "auto" or new.status == "NO_VALID_PLAN":
                new = replan(inst, plan, d, q.method != "full", PlannerConfig(time_limit=min(20, MAX_SOLVE), crew_guard=.9))
        ni = apply_event(inst, plan, d)[0]
        out = service.view(ni, new, make_scenarios(ni, 10), sample_ratios(ni, 200), plan, d.detail)
    return {"plan_id": _keep(ni, new), "event": d.detail, "now": now, "diff": diff(plan, new), "jobs": service.job_rows(ni), **out}


@app.post("/api/decision")
def decide(q: Decision) -> dict:
    """Record a human decision in a local audit log. It changes nothing outside this program."""
    inst, plan = _get(q.plan_id)
    if q.block_id not in {b.id for b in plan.blocks}:
        raise HTTPException(404, "Block not found in this plan.")
    if q.decision == "approve" and (plan.status == "NO_VALID_PLAN" or check(inst, plan)):
        raise HTTPException(409, "The plan breaks a hard rule or misses a critical deadline: not accepted.")
    row = {"time": datetime.now(timezone.utc).isoformat(timespec="seconds"), "simulated": True, "stored": not READ_ONLY,
           "corridor": inst.corridor, **q.model_dump()}
    if not READ_ONLY:
        STATE.mkdir(exist_ok=True)
        with open(STATE / "decisions.jsonl", "a", encoding="utf-8") as f:
            f.write(json.dumps(row) + "\n")
    event("decision", decision=q.decision, block=q.block_id)
    return row


@app.get("/api/decisions")
def decisions() -> list[dict]:
    f = STATE / "decisions.jsonl"
    return [json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()] if f.exists() and not READ_ONLY else []


@app.post("/api/finished")
def finished(q: Finished) -> dict:
    """Report how long a job really took. Used to watch whether the duration forecast is still trustworthy."""
    if READ_ONLY:
        raise HTTPException(403, "This public copy does not store data.")
    inst, plan = _get(q.plan_id)
    e = plan.solver.get("evidence", {}).get(q.job_id)
    if not e or not e.get("p80_min"):
        raise HTTPException(404, "This plan has no duration forecast for that job.")
    monitor.record(q.job_id, e["p50_min"], e["p80_min"], q.actual_minutes, STATE / "actuals.jsonl")
    return monitor.coverage(STATE / "actuals.jsonl")


@app.post("/api/check")
def check_plan(body: dict) -> dict:
    """Verify any plan against the simulated week it belongs to."""
    try:
        if len(body["blocks"]) > 300 or len(body.get("unscheduled", {})) > 300 or not 0 <= int(body["seed"]) <= 10**6:
            raise HTTPException(422, "This plan is larger than any real week.")
        if any(not isinstance(b["jobs"], list) or len(b["jobs"]) > 10 for b in body["blocks"]):
            raise HTTPException(422, "A block has too many jobs.")
        plan = Plan.from_dict({k: v for k, v in body.items() if k != "corridor"})
        inst = generate(plan.seed, corridor=str(body.get("corridor", C.DEFAULT))[:15])
    except (KeyError, TypeError, AttributeError, ValueError) as e:
        raise HTTPException(422, f"Not a plan: {e}") from e
    return {"violations": [str(v) for v in check(inst, plan)]}
