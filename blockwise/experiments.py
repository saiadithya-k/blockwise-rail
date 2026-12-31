"""Experiments of protocol version 2. Every number in the report comes from the CSV files written here."""
from __future__ import annotations

import json
import time
from collections.abc import Callable
from concurrent.futures import ProcessPoolExecutor
from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from . import corridor as C
from .baselines import greedy, smart_greedy
from .checker import check
from .config import RESULTS, SETUP, PlannerConfig, Weights
from .instance import generate
from .optimise import Beliefs, light_robust, normal, optimise, padded, robust
from .reliability import calibrate, calibrate_dial, pick, predict_survival, save_calibration
from .replan import apply_event, diff, keep_going, random_disruption, repair_greedy, replan
from .simulate import SHIFTS, failure_rate, make_scenarios, sample_ratios, simulate, true_risk

TARGET, LIMIT, CACHE = .15, 45, RESULTS / "cache"
FAMILIES: dict[str, tuple[Callable, tuple[float, ...]]] = {
    "greedy": (smart_greedy, (.5, .65, .8, .9, .97)), "padded": (padded, (.7, .85, .95)),
            "light": (light_robust, (1.0, 4.0)), "robust": (robust, (.6, .75, .9, .97))}
METRICS = ("weighted_delay", "delay_min", "passenger_delay_min", "jobs_done_pct", "critical_done_pct", "booked_hours",
           "burst_blocks_pct", "changes", "risk_left", "total_cost")


def test_weeks() -> list[tuple[str, int]]:
    ids = sorted(C.catalogue().id)
    return [(c, 5001) for c in ids] + [(c, 5002) for c in ids[:19]]


def hours_saved(inst, plan) -> float:
    d = {j.id: j.duration for j in inst.jobs}
    return sum(sum(d[j] for j in b.jobs) - max(d[j] for j in b.jobs) - SETUP * (len(b.jobs) - 1)
               for b in plan.blocks) / 60


def measure(inst, plan, scenarios, risk) -> dict:
    s = plan.solver
    m = pd.DataFrame([simulate(plan, inst, sc, True, risk).metrics for sc in scenarios])[list(METRICS)].mean()
    return {"status": plan.status, "violations": len(check(inst, plan)), "seconds": round(s["seconds"], 2),
            "gap_pct": None if s.get("gap") is None else round(100 * s["gap"], 3), "jobs": len(inst.jobs),
            "scheduled": len(plan.starts()), "blocks": len(plan.blocks), "hours_saved": round(hours_saved(inst, plan), 2),
            **m.round(3).to_dict()}


def _cached(name, fn):
    CACHE.mkdir(parents=True, exist_ok=True)
    f = CACHE / f"{name}.csv"
    if f.exists():
        return pd.read_csv(f, dtype={"outcomes": str})
    t0 = time.time()
    df = pd.DataFrame(fn())
    df.to_csv(f, index=False)
    print(f"{name}: {time.time() - t0:.0f}s", flush=True)
    return df


def run_week(week: tuple[str, int]) -> pd.DataFrame:
    """Every method at every dial position on one corridor-week."""
    cid, seed = week

    def work():
        inst = generate(seed, corridor=cid)
        bel = Beliefs(inst, PlannerConfig(mode="normal"))
        risk, scs = true_risk(inst), make_scenarios(inst, 40)
        ratios = {s: sample_ratios(inst, 200, s) for s in SHIFTS[:4]}
        base = normal(inst, time_limit=LIMIT, full_workload=True)
        plans: list[tuple[str, float, Any]] = [("requested", 0, greedy(inst)), ("normal", 0, base)]
        for name, (f, dials) in FAMILIES.items():
            for d in dials:
                if name == "greedy":
                    p = f(inst, d, bel=bel)
                else:
                    p = f(inst, d, full_workload=True, time_limit=LIMIT)
                plans.append((name, d, p))
        rows = []
        for name, d, p in plans:
            out = failure_rate(p, inst, ratios["base"])
            row = {"corridor": cid, "zone": inst.net.zone, "seed": seed, "method": name, "dial": d,
                   "predicted": predict_survival(p, inst, bel), "outcomes": "x" + "".join(str(int(v)) for v in out)}
            for s in SHIFTS:
                slip = {"control waits 15 min": 15, "control waits 60 min": 60}.get(s, 30)
                row[f"fail: {s}"] = failure_rate(p, inst, ratios.get(s, ratios["base"]), slip).mean()
            rows.append({**row, **measure(inst, p, scs, risk)})
        return rows
    return _cached(f"week_{cid}_{seed}", work)


ABLATIONS: dict[str, dict[str, Any]] = {"full": {}, "no duration model": {"use_duration_model": False},
             "no risk model": {"use_risk_model": False},
             "no sharing": {"sharing": False}, "no scenario pricing": {"mode": "normal"}, "no crew guard": {"crew_guard": 0.0}}


def run_ablation(week) -> pd.DataFrame:
    cid, seed = week

    def work():
        inst = generate(seed, corridor=cid)
        risk, scs, ratios = true_risk(inst), make_scenarios(inst, 40), sample_ratios(inst, 200)
        rows = []
        for name, kw in ABLATIONS.items():
            p = optimise(inst, replace(PlannerConfig(crew_guard=.9, time_limit=LIMIT, full_workload=True), **kw), name=name)
            rows.append({"corridor": cid, "seed": seed, "method": name, "fail": failure_rate(p, inst, ratios).mean(),
                         **measure(inst, p, scs, risk)})
        return rows
    return _cached(f"ablation_{cid}_{seed}", work)


def run_risk(week) -> pd.DataFrame:
    """Risk forecasts can only matter when the planner may postpone work, so that is where they are tested."""
    cid, seed = week

    def work():
        inst = generate(seed, corridor=cid)
        risk, scs = true_risk(inst), make_scenarios(inst, 40)
        rows = []
        for name, use in (("risk model", True), ("average risk for all", False)):
            p = optimise(inst, PlannerConfig(crew_guard=.9, time_limit=LIMIT, use_risk_model=use), name=name)
            rows.append({"corridor": cid, "seed": seed, "method": name, **measure(inst, p, scs, risk)})
        return rows
    return _cached(f"risk_{cid}_{seed}", work)


SWEEP: dict[str, dict[str, float]] = {"base": {}, "delay x0.5": {"delay": .5}, "delay x2": {"delay": 2.0},
         "risk x0.5": {"risk": .5},
         "risk x2": {"risk": 2.0}, "overrun price x0": {"burst_min": 0.0}, "overrun price x3": {"burst_min": 9.0}}


def run_sweep(week) -> pd.DataFrame:
    """Here the solver may postpone work freely, so the trade-off between delay and work becomes visible."""
    cid, seed = week

    def work():
        inst = generate(seed, corridor=cid)
        risk, scs, ratios = true_risk(inst), make_scenarios(inst, 40), sample_ratios(inst, 200)
        rows = []
        for name, kw in SWEEP.items():
            p = optimise(inst, PlannerConfig(crew_guard=.9, time_limit=LIMIT, weights=Weights(**kw)), name=name)
            rows.append({"corridor": cid, "seed": seed, "method": name, "fail": failure_rate(p, inst, ratios).mean(),
                         **measure(inst, p, scs, risk)})
        return rows
    return _cached(f"sweep_{cid}_{seed}", work)


def run_replan(week, events: int = 2) -> pd.DataFrame:
    cid, seed = week

    def work():
        inst = generate(seed, corridor=cid)
        cfg = PlannerConfig(crew_guard=.9, time_limit=LIMIT)
        plan = optimise(inst, cfg, name="robust")
        rows = []
        for k in range(events):
            d = random_disruption(inst, plan, k)
            new = apply_event(inst, plan, d)[0]
            scs, risk = make_scenarios(new, 20, stream=79), true_risk(new)
            for p in (keep_going(inst, plan, d), repair_greedy(inst, plan, d), replan(inst, plan, d, True, cfg),
                      replan(inst, plan, d, False, cfg)):
                rows.append({"corridor": cid, "seed": seed, "event": d.kind, "method": p.planner,
                             "changed_jobs": diff(plan, p)["changes"], "valid_pct": 100.0 * (p.status != "NO_VALID_PLAN"),
                             **measure(new, p, scs, risk)})
        return rows
    return _cached(f"replan_{cid}_{seed}", work)


def pool(fn, items, procs: int) -> pd.DataFrame:
    if procs == 1:
        return pd.concat([fn(i) for i in items])
    with ProcessPoolExecutor(procs) as ex:
        return pd.concat(ex.map(fn, items))


# ---------------------------------------------------------------- analysis

def ci(x) -> tuple[float, float]:
    x = np.asarray(x, float)
    x = x[~np.isnan(x)]
    if len(x) < 2:
        return (float(x.mean()) if len(x) else float("nan")), 0.0
    return float(x.mean()), float(stats.t.ppf(.975, len(x) - 1) * x.std(ddof=1) / np.sqrt(len(x)))


def holm(p: list[float]) -> list[float]:
    order, out, top = np.argsort(p), [0.0] * len(p), 0.0
    for r, i in enumerate(order):
        top = max(top, min(1.0, (len(p) - r) * p[i]))
        out[i] = top
    return out


def cube(df: pd.DataFrame, method: str):
    """Arrays for one method: predicted [week, dial], outcomes [week, dial, scenario], metrics [week, dial]."""
    g = df[df.method == method].sort_values(["corridor", "seed", "dial"])
    n = g.dial.nunique()
    g = g.assign(week=np.repeat(np.arange(len(g) // n), n))
    out = np.array([[int(v) for v in s[1:]] for s in g.outcomes]).reshape(-1, n, len(g.outcomes.iloc[0]) - 1)
    cols = {c: g[c].to_numpy(float).reshape(-1, n) for c in (*METRICS, "scheduled", "jobs",
                                                            *[f"fail: {s}" for s in SHIFTS])}
    return g.predicted.to_numpy().reshape(-1, n), out, cols, g.corridor.to_numpy()[::n], np.sort(g.dial.unique())


RULES = ("fixed P90", "prediction at face value", "one calibrated dial", "adaptive calibrated")


def choose(rule, pred, fail, target, dials, test_pred, method):
    """Returns the chosen dial index for every test week. fail: one 0/1 outcome per history week and dial."""
    if rule == "fixed P90":
        want = {"light": 4.0}.get(method, .9)
        return np.full(len(test_pred), int(np.argmin(np.abs(dials - want))))
    if rule == "prediction at face value":
        return np.array([pick(p, 1 - target) for p in test_pred])
    if rule == "one calibrated dial":
        return np.full(len(test_pred), list(dials).index(calibrate_dial(fail, dials, target).dial))
    c = calibrate(pred, fail, target)
    return np.array([pick(p, c.tau) for p in test_pred])


def reliability_table(df, target=TARGET, splits=500, seed=0) -> pd.DataFrame:
    """Failure and delay of every method and rule on corridors that were not used for calibration.
    Returns one row per (method, rule, corridor), averaged over splits."""
    rng = np.random.default_rng(seed)
    rows = []
    for method in FAMILIES:
        pred, out, cols, where, dials = cube(df, method)
        ids = np.unique(where)
        acc: dict[str, Any] = {r: {c: [[], [], [], [], [], []] for c in ids} for r in RULES}
        for _ in range(splits):
            hist = np.isin(where, rng.permutation(ids)[:len(ids) // 2 + 1])
            hp = pred[hist]
            draw = rng.integers(out.shape[2], size=hist.sum())
            hf = np.take_along_axis(out[hist], draw[:, None, None], axis=2)[:, :, 0].astype(float)
            test = np.flatnonzero(~hist)
            for r in RULES:
                k = choose(r, hp, hf, target, dials, pred[test], method).astype(int)
                vals = (out[test, k].mean(axis=1), cols["weighted_delay"][test, k], cols["booked_hours"][test, k],
                        cols["total_cost"][test, k], cols["scheduled"][test, k] / cols["jobs"][test, k], dials[k])
                for i, t in enumerate(test):
                    for a, v in zip(acc[r][where[t]], vals):
                        a.append(v[i])
        for r in RULES:
            for c in ids:
                f, w, b, tc, sch, d = (float(np.mean(a)) for a in acc[r][c])
                rows.append({"method": method, "rule": r, "corridor": c, "fail": f, "weighted_delay": w, "booked_hours": b,
                             "total_cost": tc, "scheduled": sch, "dial": d})
    return pd.DataFrame(rows)


def compare(rel, a, b, metric="total_cost") -> dict:
    """Paired comparison over corridors. a, b = (method, rule)."""
    x, y = (rel[(rel.method == m) & (rel.rule == r)].set_index("corridor")[metric] for m, r in (a, b))
    d = (x - y).dropna()
    mean, half = ci(d)
    base = float(y.mean())
    p = float(stats.wilcoxon(d).pvalue) if (d != 0).any() else 1.0
    return {"a": " / ".join(a), "b": " / ".join(b), "metric": metric, "mean_a": float(x.mean()), "mean_b": base,
            "difference": mean, "ci95": half, "percent": 100 * mean / base, "percent_ci": 100 * half / base,
            "corridors": len(d), "a_better": float((d < 0).mean()), "p": p}


def hypotheses(rel) -> pd.DataFrame:
    ad, one = "adaptive calibrated", "one calibrated dial"
    rows = [{"id": "H1", **compare(rel, ("robust", ad), ("padded", ad))},
            {"id": "H2", **compare(rel, ("robust", ad), ("greedy", ad))},
            {"id": "H3", **compare(rel, ("robust", ad), ("robust", one))}]
    for r, q in zip(rows, holm([r["p"] for r in rows])):
        r["p_holm"] = q
        r["supported"] = q < .05 and r["difference"] < 0
    return pd.DataFrame(rows)


def rival_check(df, splits: int = 300, seed: int = 5) -> pd.DataFrame:
    """Exploratory, added after the main result: give every rival its own cheapest dial, chosen on other corridors by cost
    alone. The robust planner keeps one calibrated dial. If it still wins, the choice of rule did not decide the result."""
    rng, rows = np.random.default_rng(seed), []
    keep: dict[str, dict[str, list]] = {}
    data = {m: cube(df, m) for m in FAMILIES}
    where = data["robust"][3]
    ids = np.unique(where)
    for m in FAMILIES:
        keep[m] = {c: [] for c in ids}
    for _ in range(splits):
        hist = np.isin(where, rng.permutation(ids)[:len(ids) // 2 + 1])
        for m, (pred, out, cols, _, dials) in data.items():
            if m == "robust":
                d = rng.integers(out.shape[2], size=hist.sum())
                hf = np.take_along_axis(out[hist], d[:, None, None], axis=2)[:, :, 0].astype(float)
                k = choose("one calibrated dial", pred[hist], hf, TARGET, dials, pred[~hist], m)
            else:
                k = np.full((~hist).sum(), int(cols["total_cost"][hist].mean(axis=0).argmin()))
            for i, t in zip(k, np.flatnonzero(~hist)):
                keep[m][where[t]].append((cols["total_cost"][t, i], cols["fail: base"][t, i], cols["booked_hours"][t, i]))
    mean = {m: np.array([np.mean(keep[m][c], axis=0) for c in ids]) for m in FAMILIES}
    for m in ("greedy", "padded", "light"):
        d = mean["robust"][:, 0] - mean[m][:, 0]
        a, h = ci(d)
        ratio, rh = ci(100 * d / mean[m][:, 0])
        rows.append({"rival": m, "rival_cost": mean[m][:, 0].mean(), "robust_cost": mean["robust"][:, 0].mean(),
                     "rival_fail": mean[m][:, 1].mean(), "robust_fail": mean["robust"][:, 1].mean(),
                     "rival_hours": mean[m][:, 2].mean(), "robust_hours": mean["robust"][:, 2].mean(),
                     "percent": 100 * a / mean[m][:, 0].mean(), "percent_ci": 100 * h / mean[m][:, 0].mean(),
                     "typical_percent": ratio, "typical_ci": rh, "robust_better": float((d < 0).mean()),
                     "p": float(stats.wilcoxon(d).pvalue)})
    return pd.DataFrame(rows)


def analyse() -> None:
    """All tables from the raw files. Fast; run it after any change to the analysis."""
    df = pd.read_csv(RESULTS / "national.csv.gz", dtype={"outcomes": str})
    rel = reliability_table(df)
    rel.to_csv(RESULTS / "reliability.csv", index=False)
    hypotheses(rel).to_csv(RESULTS / "hypotheses.csv", index=False)
    rows = []
    for t in TARGETS:
        r = reliability_table(df, t, 200)
        for (m, rule), g in r.groupby(["method", "rule"]):
            rows.append({"target": t, "method": m, "rule": rule, "fail": g.fail.mean(), "fail_ci": ci(g.fail)[1],
                         "weighted_delay": g.weighted_delay.mean(), "booked_hours": g.booked_hours.mean(),
                         "total_cost": g.total_cost.mean()})
    pd.DataFrame(rows).to_csv(RESULTS / "targets.csv", index=False)
    shift_table(df).to_csv(RESULTS / "shifts.csv", index=False)
    rival_check(df).to_csv(RESULTS / "rivals.csv", index=False)
    _, out, _, _, dials = cube(df, "robust")      # what the live planner uses: all test weeks, one observed outcome each
    draw = np.random.default_rng(11).integers(out.shape[2], size=len(out))
    seen = np.take_along_axis(out, draw[:, None, None], axis=2)[:, :, 0].astype(float)
    save_calibration([calibrate_dial(seen, dials, t) for t in TARGETS])


TARGETS = (.05, .1, .15, .2, .3)


def shift_table(df, draws: int = 40, seed: int = 3) -> pd.DataFrame:
    """Calibrated under the old conditions on all other corridors, then the conditions change."""
    rng, rows = np.random.default_rng(seed), []
    for m in FAMILIES:
        pred, out, cols, where, dials = cube(df, m)
        for rule in RULES:
            got: dict[str, list[float]] = {s: [] for s in SHIFTS}
            for c in np.unique(where):
                hist, test = where != c, np.flatnonzero(where == c)
                for _ in range(draws):
                    d = rng.integers(out.shape[2], size=hist.sum())
                    hf = np.take_along_axis(out[hist], d[:, None, None], axis=2)[:, :, 0].astype(float)
                    k = choose(rule, pred[hist], hf, TARGET, dials, pred[test], m)
                    for s in SHIFTS:
                        got[s].append(cols[f"fail: {s}"][test, k].mean())
            rows += [{"method": m, "rule": rule, "condition": s, "fail": float(np.mean(v))} for s, v in got.items()]
    return pd.DataFrame(rows)


def summarise(name: str, metrics: list[str]) -> None:
    """Mean per method, and the paired difference from the first method, with 95 % intervals over corridors."""
    d = pd.read_csv(RESULTS / f"{name}.csv")
    first, rows = d.method.iloc[0], []
    g = d.groupby(["method", "corridor"], sort=False)[metrics].mean()
    for m in dict.fromkeys(d.method):
        for x in metrics:
            a, half = ci(g.loc[m][x])
            diff, dh = ci(g.loc[m][x] - g.loc[first][x])
            rows.append({"method": m, "metric": x, "mean": a, "ci95": half, "diff": diff, "diff_ci95": dh,
                         "corridors": len(g.loc[m])})
    pd.DataFrame(rows).to_csv(RESULTS / f"{name}_summary.csv", index=False)


def summaries() -> None:
    common = ["total_cost", "weighted_delay", "booked_hours", "jobs_done_pct", "critical_done_pct", "violations", "seconds"]
    summarise("ablation", ["fail", *common])
    summarise("sweep", ["fail", "scheduled", *common])
    summarise("risk", ["scheduled", "risk_left", *common])
    summarise("replan", ["changed_jobs", "valid_pct", *common])


def run_all(procs: int = 2) -> None:
    """Recreates every result file. Finished weeks are cached in results/cache; delete it to start again."""
    t0 = time.time()
    weeks = test_weeks()
    RESULTS.mkdir(exist_ok=True)
    pool(run_week, weeks, procs).to_csv(RESULTS / "national.csv.gz", index=False)
    analyse()
    some = weeks[:41:2]
    pool(run_ablation, some, procs).to_csv(RESULTS / "ablation.csv", index=False)
    pool(run_replan, some, procs).to_csv(RESULTS / "replan.csv", index=False)
    pool(run_sweep, weeks[1:41:4], procs).to_csv(RESULTS / "sweep.csv", index=False)
    pool(run_risk, weeks[:41], procs).to_csv(RESULTS / "risk.csv", index=False)
    summaries()
    (RESULTS / "meta.json").write_text(json.dumps({"protocol": 2, "simulated": True, "weeks": len(weeks), "target": TARGET,
                                                   "hours": round((time.time() - t0) / 3600, 2)}))
