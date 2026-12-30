"""Experiments. Every number in the README comes from the CSV files written here."""
from __future__ import annotations

import json
import time
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace

import numpy as np
import pandas as pd
from scipy import stats

from .baselines import fcfs, greedy
from .checker import check
from .config import RESULTS, SETUP, PlannerConfig, Weights
from .instance import generate
from .optimise import guarded, normal, optimise, padded, robust, robust_same_workload
from .replan import apply_event, diff, keep_going, random_disruption, repair_greedy, replan
from .simulate import make_scenarios, simulate, true_risk

TEST_SEEDS = tuple(range(1000, 1020))
LIMIT = 120
CACHE = RESULTS / "cache"


def hours_saved(inst, plan) -> float:
    d = {j.id: j.duration for j in inst.jobs}
    return sum(sum(d[j] for j in b.jobs) - max(d[j] for j in b.jobs) - SETUP * (len(b.jobs) - 1)
               for b in plan.blocks) / 60


def make_plans(inst) -> list:
    n = normal(inst, time_limit=LIMIT)
    plans = [fcfs(inst), greedy(inst), n, padded(inst, time_limit=LIMIT), robust(inst, time_limit=LIMIT),
             robust_same_workload(inst, n, time_limit=2 * LIMIT)]
    for name, kw in [("robust_no_risk", {"use_risk_model": False}),
                     ("robust_no_duration", {"use_duration_model": False}),
                     ("robust_no_sharing", {"sharing": False})]:
        plans.append(optimise(inst, replace(PlannerConfig(time_limit=LIMIT), **kw), name=name))
    return plans


def plan_facts(inst, p) -> dict:
    s = p.solver
    return {"status": p.status, "violations": len(check(inst, p)), "solver_seconds": s["seconds"],
            "gap_pct": None if s.get("gap") is None else 100 * s["gap"], "blocks": len(p.blocks),
            "scheduled_pct": 100 * len(p.starts()) / len(inst.jobs), "jobs": len(inst.jobs),
            "hours_saved_sharing": hours_saved(inst, p), "shared_blocks": sum(len(b.jobs) > 1 for b in p.blocks)}


def run_instance(seed: int, n_scenarios: int = 100, n_stress: int = 40) -> pd.DataFrame:
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"main_{seed}.csv"
    if f.exists():
        return pd.read_csv(f)
    t0 = time.time()
    inst = generate(seed)
    plans = make_plans(inst)
    risk = true_risk(inst)
    rows = []
    normal_set = make_scenarios(inst, n_scenarios)
    stress = make_scenarios(inst, n_stress, stream=78)
    for sc in stress:
        sc.ratio = {j: 1.2 * r for j, r in sc.ratio.items()}
    for p in plans:
        facts = {"seed": seed, "planner": p.planner, **plan_facts(inst, p)}
        for kind, scs, early in (("normal", normal_set, True), ("stress", stress, True),
                                 ("held_to_booked_end", normal_set[:40], False)):
            for sc in scs:
                rows.append({**facts, "set": kind, "k": sc.k, **simulate(p, inst, sc, early, risk).metrics})
    df = pd.DataFrame(rows)
    df.to_csv(f, index=False)
    print(f"instance {seed}: {time.time() - t0:.0f}s", flush=True)
    return df


FOLLOW_SEEDS = tuple(range(2000, 2020))


def run_followup(seed: int, n_scenarios: int = 100) -> pd.DataFrame:
    """Second experiment on fresh instances: does guarding crews close the gap to simple padding?"""
    f = CACHE / f"follow_{seed}.csv"
    if f.exists():
        return pd.read_csv(f)
    CACHE.mkdir(parents=True, exist_ok=True)
    inst = generate(seed)
    n = normal(inst, time_limit=LIMIT)
    plans = [n, padded(inst, time_limit=LIMIT), robust(inst, time_limit=LIMIT), guarded(inst, time_limit=LIMIT),
             robust_same_workload(inst, n, time_limit=2 * LIMIT), guarded(inst, n, time_limit=2 * LIMIT)]
    risk, scs = true_risk(inst), make_scenarios(inst, n_scenarios)
    rows = [{"seed": seed, "planner": p.planner, **plan_facts(inst, p), "k": sc.k,
             **simulate(p, inst, sc, True, risk).metrics} for p in plans for sc in scs]
    df = pd.DataFrame(rows)
    df.to_csv(f, index=False)
    print(f"follow-up {seed}", flush=True)
    return df


def followup_experiment(seeds=FOLLOW_SEEDS, procs: int = 2) -> None:
    df = pd.concat(_pool(run_followup, seeds, procs))
    df.to_csv(RESULTS / "followup_raw.csv.gz", index=False)
    a, b = summarise(df)
    a.to_csv(RESULTS / "summary_followup.csv", index=False)
    b.to_csv(RESULTS / "paired_followup.csv", index=False)


def _pool(fn, items, procs):
    if procs == 1:
        return [fn(i) for i in items]
    with ProcessPoolExecutor(procs) as ex:
        return list(ex.map(fn, items))


def ci(x) -> tuple[float, float]:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    if len(x) < 2:
        return (float(x.mean()) if len(x) else float("nan")), 0.0
    return float(x.mean()), float(stats.t.ppf(.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x)))


def summarise(df: pd.DataFrame, by="planner") -> tuple[pd.DataFrame, pd.DataFrame]:
    """Per-planner mean and 95 % CI over instances, and paired differences against `normal`."""
    num = [c for c in df.select_dtypes("number").columns if c not in ("seed", "k")]
    inst = df.groupby([by, "seed"])[num].mean().reset_index()
    order = list(dict.fromkeys(df[by]))
    rows, pairs = [], []
    ref = inst[inst[by] == "normal"].set_index("seed")
    for p in order:
        g = inst[inst[by] == p].set_index("seed")
        for m in num:
            mean, h = ci(g[m])
            rows.append({by: p, "metric": m, "mean": mean, "ci95": h, "n": int(g[m].notna().sum())})
            if len(ref) and p != "normal":
                d, hd = ci(g[m] - ref[m].reindex(g.index))
                pairs.append({by: p, "metric": m, "diff_vs_normal": d, "ci95": hd, "clear": abs(d) > hd > 0})
    return pd.DataFrame(rows), pd.DataFrame(pairs)


def main_experiment(seeds=TEST_SEEDS, procs: int = 2) -> None:
    df = pd.concat(_pool(run_instance, seeds, procs))
    RESULTS.mkdir(exist_ok=True)
    df.to_csv(RESULTS / "main_raw.csv.gz", index=False)
    for kind, g in df.groupby("set"):
        a, b = summarise(g)
        a.to_csv(RESULTS / f"summary_{kind}.csv", index=False)
        b.to_csv(RESULTS / f"paired_{kind}.csv", index=False)


def run_replan(seed: int, events: int = 3, n_sc: int = 20) -> pd.DataFrame:
    f = CACHE / f"replan_{seed}.csv"
    if f.exists():
        return pd.read_csv(f)
    CACHE.mkdir(parents=True, exist_ok=True)
    inst = generate(seed)
    plan = robust(inst, time_limit=LIMIT)
    rows = []
    for k in range(events):
        d = random_disruption(inst, plan, k)
        new = apply_event(inst, plan, d)[0]
        scs, risk = make_scenarios(new, n_sc, stream=79), true_risk(new)
        cfg = PlannerConfig(time_limit=60)
        for p in (keep_going(inst, plan, d), repair_greedy(inst, plan, d), replan(inst, plan, d, True, cfg),
                  replan(inst, plan, d, False, cfg)):
            m = pd.DataFrame([simulate(p, new, s, True, risk).metrics for s in scs]).mean()
            dd = diff(plan, p)
            planned_critical = {j for b in p.blocks for j in b.jobs}
            rows.append({"seed": seed, "k": k, "kind": d.kind, "planner": p.planner,
                         "changes_vs_published": dd["changes"],
                         "valid": 100.0 * (p.status != "NO_VALID_PLAN"), "violations": len(check(new, p)),
                         "critical_unplanned": sum(j.critical and j.id not in planned_critical for j in new.jobs),
                         "solver_seconds": p.solver["seconds"], "total_cost": m.total_cost,
                         "weighted_delay": m.weighted_delay, "jobs_done_pct": m.jobs_done_pct,
                         "critical_done_pct": m.critical_done_pct})
    df = pd.DataFrame(rows)
    df.to_csv(f, index=False)
    print(f"replan {seed}", flush=True)
    return df


def replan_experiment(seeds=TEST_SEEDS, procs: int = 2) -> None:
    df = pd.concat(_pool(run_replan, seeds, procs))
    df.to_csv(RESULTS / "replan_raw.csv", index=False)
    summarise(df)[0].to_csv(RESULTS / "summary_replan.csv", index=False)


SWEEP = {
    "base": {}, "delay x0.5": {"delay": .5}, "delay x2": {"delay": 2.0}, "risk x0.5": {"risk": .5},
    "risk x2": {"risk": 2.0},
    "block time x3": {"block_min": 1.8}, "overrun price 0": {"burst_min": 0.0}, "overrun price 1": {"burst_min": 1.0},
    "overrun price 10": {"burst_min": 10.0},
}
SWEEP_CFG = {"CVaR 0": {"cvar": 0.0}, "CVaR 1": {"cvar": 1.0}, "10 slots per day": {"slots_per_day": 10}}


def run_sweep(seed: int, n_sc: int = 40) -> pd.DataFrame:
    f = CACHE / f"sweep_{seed}.csv"
    if f.exists():
        return pd.read_csv(f)
    CACHE.mkdir(parents=True, exist_ok=True)
    inst = generate(seed)
    scs, risk = make_scenarios(inst, n_sc), true_risk(inst)
    rows = []
    cfgs = {k: PlannerConfig(time_limit=LIMIT, weights=Weights(**v)) for k, v in SWEEP.items()}
    cfgs |= {k: PlannerConfig(time_limit=LIMIT, **v) for k, v in SWEEP_CFG.items()}
    for name, cfg in cfgs.items():
        p = optimise(inst, cfg, name=name)
        m = pd.DataFrame([simulate(p, inst, s, True, risk).metrics for s in scs]).mean().to_dict()
        rows.append({"seed": seed, "k": 0, "planner": name, **plan_facts(inst, p),
                     "objective": p.solver["objective"], **m})
    df = pd.DataFrame(rows)
    df.to_csv(f, index=False)
    print(f"sweep {seed}", flush=True)
    return df


def sweep_experiment(seeds=TEST_SEEDS[:8], procs: int = 2) -> None:
    df = pd.concat(_pool(run_sweep, seeds, procs))
    df.to_csv(RESULTS / "sweep_raw.csv", index=False)
    summarise(df)[0].to_csv(RESULTS / "summary_sweep.csv", index=False)


def run_all(procs: int = 2) -> None:
    t0 = time.time()
    main_experiment(procs=procs)
    replan_experiment(procs=procs)
    sweep_experiment(procs=procs)
    followup_experiment(procs=procs)
    (RESULTS / "meta.json").write_text(json.dumps({"simulated": True, "test_seeds": TEST_SEEDS, "scenarios": 100,
                                                   "stress_scenarios": 40, "hours": (time.time() - t0) / 3600}))
