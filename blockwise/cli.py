"""Command line: blockwise train | plan | demo | experiments | serve"""
from __future__ import annotations

import argparse
import json

from .config import RESULTS


def build_demo(seed: int = 42, limit: float = 60) -> dict:
    """The sample week shown by the dashboard before anything is solved live."""
    from . import service
    from .baselines import fcfs, greedy
    from .config import PlannerConfig
    from .horizon import plan_weeks
    from .instance import generate
    from .optimise import guarded, normal, padded
    from .replan import apply_event, diff, random_disruption, replan
    from .simulate import make_scenarios

    inst = generate(seed)
    sc = make_scenarios(inst, 40)
    n = normal(inst, time_limit=limit)
    r = guarded(inst, time_limit=limit)
    same = guarded(inst, n, time_limit=3 * limit)
    plans = {p.planner: p for p in (fcfs(inst), greedy(inst), n, padded(inst, time_limit=limit), r, same)}
    out = {"meta": service.meta(), "seed": seed, "jobs": service.job_rows(inst),
           "plans": {k: service.view(inst, p, sc) for k, p in plans.items()}}
    k = next(k for k in range(50) if random_disruption(inst, r, k).kind == "machine_out")
    d = random_disruption(inst, r, k)
    ni = apply_event(inst, r, d)[0]
    q = replan(inst, r, d, True, PlannerConfig(time_limit=limit, crew_guard=.9))
    out["repair"] = {"event": d.detail, "now": d.now, "diff": diff(r, q), "resource": next(iter(d.unavailable)),
                     **service.view(ni, q, make_scenarios(ni, 40), r, d.detail)}
    month = generate(seed, n_jobs=300, days=28)
    mw = plan_weeks(month, PlannerConfig(time_limit=limit, crew_guard=.9))
    out["month"] = {"jobs": len(month.jobs), "never": len(mw["never"]), "seconds": round(mw["seconds"], 1), "weeks": [
        {"status": p.status, "candidates": len(i.jobs), "planned": len(p.starts()), "carried": len(p.unscheduled),
         "critical": sum(j.critical for j in i.jobs), "violations": len(service.check(i, p)),
         "blocks": [[b.section, b.line, b.start, b.end, sorted({i.job(j).dept for j in b.jobs})] for b in p.blocks]}
        for i, p in mw["weeks"]]}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(prog="blockwise", description="Simulated railway block planning")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("train", help="train the risk and duration models")
    p = sub.add_parser("plan", help="plan one simulated week and check it")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--planner", choices=["fcfs", "greedy", "normal", "padded", "robust", "guarded"], default="guarded")
    p.add_argument("--out")
    sub.add_parser("demo", help="rebuild the sample week used by the dashboard")
    e = sub.add_parser("experiments", help="run every experiment (about 2-3 hours)")
    e.add_argument("--procs", type=int, default=2)
    s = sub.add_parser("serve", help="open the dashboard on http://localhost:8000")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=8000)
    a = ap.parse_args()

    if a.cmd == "train":
        from .models import train
        train()
    elif a.cmd == "plan":
        from .baselines import fcfs, greedy
        from .checker import check
        from .instance import generate
        from .optimise import guarded, normal, padded, robust
        inst = generate(a.seed)
        plan = {"fcfs": fcfs, "greedy": greedy, "normal": normal, "padded": padded, "robust": robust,
                "guarded": guarded}[a.planner](inst)
        bad = check(inst, plan)
        print(f"SIMULATED week {a.seed}: {plan.planner}, {plan.status}, {len(plan.blocks)} blocks, "
              f"{len(plan.starts())}/{len(inst.jobs)} jobs, checker: {len(bad)} violations")
        for v in bad:
            print(" ", v)
        if a.out:
            with open(a.out, "w", encoding="utf-8") as f:
                json.dump(plan.to_dict(), f)
    elif a.cmd == "demo":
        RESULTS.mkdir(exist_ok=True)
        (RESULTS / "demo.json").write_text(json.dumps({**build_demo(), "results": _results()}), encoding="utf-8")
        print("wrote", RESULTS / "demo.json")
    elif a.cmd == "experiments":
        from .experiments import run_all
        run_all(a.procs)
    elif a.cmd == "serve":
        import uvicorn
        uvicorn.run("blockwise.api:app", host=a.host, port=a.port)


def _results():
    from .service import results
    return results()


if __name__ == "__main__":
    main()
