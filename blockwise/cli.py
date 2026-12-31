"""Command line. `blockwise --help` lists everything; `blockwise reproduce` recreates every table and chart."""
from __future__ import annotations

import argparse
import json
import os
import runpy
from concurrent.futures import ProcessPoolExecutor

from .config import RESULTS, ROOT


def _bundle(cid: str) -> str:
    from .service import bundle
    f = RESULTS / "corridors" / f"{cid}.json"
    if not f.exists():
        f.write_text(json.dumps(bundle(cid)), encoding="utf-8")
        print("saved", cid, flush=True)
    return cid


def demo(procs: int) -> None:
    from . import corridor, india
    india.build()
    (RESULTS / "corridors").mkdir(parents=True, exist_ok=True)
    from .southern import IDS
    ids = [*corridor.catalogue().id, *IDS]
    with ProcessPoolExecutor(procs) as ex:
        list(ex.map(_bundle, ids))


def site(out: str) -> None:
    """Write a static copy of the dashboard that needs no server."""
    import shutil
    from pathlib import Path

    from .service import evidence
    d = Path(out)
    (d / "corridors").mkdir(parents=True, exist_ok=True)
    shutil.copy(ROOT / "blockwise" / "web" / "index.html", d / "index.html")
    shutil.copy(RESULTS / "india.json", d / "india.json")
    for f in (RESULTS / "corridors").glob("*.json"):
        shutil.copy(f, d / "corridors" / f.name)
    (d / "evidence.json").write_text(json.dumps(evidence()), encoding="utf-8")
    print("static site in", d)


def main() -> None:
    ap = argparse.ArgumentParser(prog="blockwise", description="Simulated railway block planning for any Indian corridor")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("train", help="train the risk and duration models")
    p = sub.add_parser("plan", help="plan one simulated week and check it")
    p.add_argument("--corridor", default="SEGM-BPQ", help="two station codes on one route, for example NDLS-MTJ")
    p.add_argument("--seed", type=int, default=42)
    p.add_argument("--target", type=float, default=.15, help="share of weeks that may fail")
    p.add_argument("--out", help="write the plan as JSON")
    for name, text in (("demo", "build the India map and saved weeks for the dashboard (about 25 minutes)"),
                       ("experiments", "run the national experiments (about 3 hours, resumes where it stopped)"),
                       ("southern", "run the Southern Railway study (about 25 minutes)"),
                       ("reproduce", "models, experiments, stress tests, tables and charts: everything")):
        sub.add_parser(name, help=text).add_argument("--procs", type=int, default=2)
    sub.add_parser("stress", help="push the system until it breaks")
    sub.add_parser("report", help="rebuild tables and charts from saved results")
    s = sub.add_parser("site", help="write a static copy of the dashboard")
    s.add_argument("out")
    s = sub.add_parser("serve", help="open the dashboard on http://localhost:8000")
    s.add_argument("--host", default="127.0.0.1")
    s.add_argument("--port", type=int, default=int(os.environ.get("PORT", "8000")))
    a = ap.parse_args()

    if a.cmd in ("train", "reproduce"):
        from .models import train
        train(verbose=a.cmd == "train")
    if a.cmd == "plan":
        _plan(a)
    if a.cmd in ("experiments", "reproduce"):
        from .experiments import run_all
        run_all(a.procs)
    if a.cmd in ("southern", "reproduce"):
        from .southern import run as southern
        southern(a.procs)
    if a.cmd in ("stress", "reproduce"):
        from .stress import run
        run()
    if a.cmd in ("report", "reproduce"):
        runpy.run_path(str(ROOT / "scripts" / "make_report.py"), run_name="__main__")
    if a.cmd in ("demo", "reproduce"):
        demo(a.procs)
    if a.cmd in ("report", "reproduce"):
        from .service import evidence
        (RESULTS / "evidence.json").write_text(json.dumps(evidence()), encoding="utf-8")
    if a.cmd == "site":
        site(a.out)
    if a.cmd == "serve":
        import uvicorn
        uvicorn.run("blockwise.api:app", host=a.host, port=a.port)


def _plan(a) -> None:
    from .checker import check
    from .corridor import RouteError
    from .instance import generate
    from .reliability import plan_for_target
    try:
        inst = generate(a.seed, corridor=a.corridor.upper())
    except RouteError as e:
        raise SystemExit(str(e)) from None
    plan, _ = plan_for_target(inst, a.target, full_workload=True, time_limit=30)
    bad, r = check(inst, plan), plan.solver["reliability"]
    print(f"SIMULATED week {a.seed} on {inst.net.name} ({inst.net.zone}): {plan.status}, {len(plan.blocks)} blocks, "
          f"{len(plan.starts())}/{len(inst.jobs)} jobs, checker: {len(bad)} violations")
    met = "no promise, because this corridor or target lies outside what was tested"
    if r["certified"]:
        met = (f"this setting keeps failures at or below {100 * r['target']:.0f} % on average "
               f"(calibrated on {r['calibration_weeks']} simulated weeks)")
    print(f"Predicted to survive {100 * r['predicted']:.0f} % of weeks; {met}.")
    for v in bad:
        print(" ", v)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            json.dump({"corridor": inst.corridor, **plan.to_dict()}, f)


if __name__ == "__main__":
    main()
