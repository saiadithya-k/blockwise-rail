"""Southern Railway study: 24 double-line corridors with frozen national settings, and a check against real block notices.

The rules were fixed before the run: docs/SOUTHERN_PROTOCOL.md.
"""
from __future__ import annotations

import json
from dataclasses import replace
from typing import Any

import numpy as np
import pandas as pd
from scipy import stats

from . import corridor as C
from .baselines import greedy, smart_greedy
from .config import DATA, DAY, RESULTS, PlannerConfig
from .costs import DelayTable
from .experiments import LIMIT, _cached, ci, holm, measure, pool
from .instance import generate
from .optimise import Beliefs, light_robust, normal, padded, robust
from .reliability import predict_survival, saved_calibration
from .simulate import SHIFTS, failure_rate, make_scenarios, sample_ratios, true_risk
from .traffic import nominal_trains

FOLDER = DATA / "southern"
IDS = ("MAS-GDR", "MAS-AJJ", "AJJ-KPD", "KPD-JTJ", "JTJ-SA", "SA-ED", "ED-CBE", "CBE-SRR", "SRR-ERS", "ERS-KTYM", "KTYM-QLN",
       "QLN-TVC", "SRR-CLT", "CLT-CAN", "CAN-MAQ", "MS-CGL", "CGL-VM", "VM-ALU", "ALU-TPJ", "TPJ-DG", "DG-VPT", "VPT-TEN",
       "TEN-NCJ", "TPJ-TJ")
SEEN = ("SRR-CLT", "CLT-CAN", "CAN-MAQ", "KTYM-QLN")        # share track with corridors used for calibration
SEEDS = (6001, 6002, 6003)
FROZEN = {"greedy": .8, "padded": .95, "light": 1.0}         # cheapest national setting of each rival
STEP = 15


def run_week(week: tuple[str, int]) -> pd.DataFrame:
    cid, seed = week

    def work():
        inst = generate(seed, corridor=cid)
        bel = Beliefs(inst, PlannerConfig(mode="normal"))
        risk, scs = true_risk(inst), make_scenarios(inst, 40)
        ratios = {s: sample_ratios(inst, 200, s) for s in SHIFTS[:4]}
        kw: dict[str, Any] = {"full_workload": True, "time_limit": LIMIT}
        plans = {"requested": greedy(inst), "greedy": smart_greedy(inst, FROZEN["greedy"], bel=bel), "normal": normal(inst, **kw),
                 "padded": padded(inst, FROZEN["padded"], **kw), "light": light_robust(inst, FROZEN["light"], **kw),
                 "robust": robust(inst, saved_calibration(.15).dial, **kw)}
        rows = []
        for name, p in plans.items():
            row = {"corridor": cid, "seed": seed, "method": name, "predicted": predict_survival(p, inst, bel)}
            for s, r in ratios.items():
                row[f"fail: {s}"] = failure_rate(p, inst, r).mean()
            rows.append({**row, **measure(inst, p, scs, risk)})
        return rows
    return _cached(f"southern_{cid}_{seed}", work)


def summary(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """(mean per method with intervals, the three questions of the protocol). The corridor is the unit."""
    g = df.groupby(["method", "corridor"], sort=False)[["fail: base", "total_cost", "weighted_delay", "booked_hours"]].mean()
    rows = []
    for m in dict.fromkeys(df.method):
        for x in g.columns:
            a, h = ci(g.loc[m][x])
            rows.append({"method": m, "metric": x, "mean": a, "ci95": h})
    rob = g.loc["robust"]
    new = rob[~rob.index.isin(SEEN)]["fail: base"]
    a, h = ci(rob["fail: base"])
    b, bh = ci(new)
    tests: list[dict] = [{"id": "S1", "value": a, "ci95": h, "new_track": b, "new_ci95": bh, "supported": bool(a <= .15)}]
    ps = []
    for i, m in (("S2", "padded"), ("S3", "greedy")):
        d = rob.total_cost - g.loc[m].total_cost
        t, th = ci(100 * d / g.loc[m].total_cost)
        base = g.loc[m].total_cost.mean()
        ps.append(float(stats.wilcoxon(d).pvalue))
        tests.append({"id": i, "value": 100 * d.mean() / base, "ci95": 100 * ci(d)[1] / base, "typical": t, "typical_ci95": th,
                      "better": float((d < 0).mean())})
    for row, p in zip(tests[1:], holm(ps)):
        row["p_holm"], row["supported"] = p, bool(p < .05 and row["value"] < 0)
    return pd.DataFrame(rows), pd.DataFrame(tests)


def minutes(hhmm: str) -> int:
    h, m = hhmm.split(":")
    return 60 * int(h) + int(m)


def notices() -> pd.DataFrame:
    """Real block notices with the block sections of our corridor that they touch."""
    b = pd.read_csv(FOLDER / "blocks.csv")
    b["dates"] = b.dates.str.split()
    b["t0"] = b.start.map(minutes)
    b["length"] = (b.end.map(minutes) - b.t0) % DAY
    b["sections"] = [_touch(r.corridor, r["from"], r.to) for _, r in b.iterrows()]
    return b


def _touch(cid: str, a: str, z: str) -> tuple[int, ...]:
    """Block sections between two stations. Stations merged into a section are placed by distance; a yard counts as the
    section it lies in."""
    st, _, _ = C.national()
    net, route = C.get(cid), C.find_route(*cid.split("-"))
    pos = np.r_[0, np.cumsum([C.DETOUR * C.straight_km(st, x, y) for x, y in zip(route, route[1:])])]
    x, y = sorted(float(pos[route.index(c)]) if c in route else _nearest(st, route, pos, c) for c in (a, z))
    s = [k for k in range(net.n) if net.km[k] < y - .3 and net.km[k + 1] > x + .3]
    return tuple(s) or (int(np.clip(np.searchsorted(net.km, x + .1) - 1, 0, net.n - 1)),)


def _nearest(st, route, pos, c) -> float:
    return float(pos[min(range(len(route)), key=lambda i: C.straight_km(st, route[i], c))])


def rank_notices(curves: dict | None = None) -> pd.DataFrame:
    """Where does the real start stand among all starts of that day, by our price of train delay?"""
    rows: list[dict] = []
    starts = np.arange(0, DAY, STEP)
    r: Any
    for r in notices().itertuples():
        inst = replace(generate(1, n_jobs=3, days=8, corridor=r.corridor), freight=[])
        table = DelayTable(inst.net, nominal_trains(inst), inst.horizon)
        ranks, light, best, shape = [], [], [], []
        for date in r.dates:
            day = pd.Timestamp(date).weekday()
            t = day * DAY + starts
            cost = np.sum([np.asarray(table.cost(ln, s, t, t + r.length, True, False), float)
                           for ln in C.LINES for s in r.sections], axis=0)
            k = r.t0 // STEP
            shape.append(cost / max(1e-9, float(np.median(cost))))
            own = float(np.interp(r.t0, starts, cost))
            ranks.append(100 * ((cost < own - 1e-9).mean() + .5 * (np.abs(cost - own) <= 1e-9).mean()))
            sun = (starts >= 360) & (starts <= 1080)
            light.append(100 * (cost[sun] < own - 1e-9).mean() if sun[k] else np.nan)
            best.append(own / max(1e-9, float(np.median(cost))))
        if curves is not None:
            curves[int(r.id)] = [round(float(v), 2) for v in np.mean(shape, axis=0)]
        rows.append({"id": r.id, "corridor": r.corridor, "place": r.place, "kind": r.kind, "start": r.start, "end": r.end,
                     "hours": r.length / 60, "days": len(r.dates), "sections": len(r.sections), "first_section": r.sections[0],
                     "rank": np.mean(ranks),
                     "rank_daylight": np.mean(light), "cost_vs_median": np.mean(best)})
    return pd.DataFrame(rows)


def test_notices(df: pd.DataFrame) -> pd.DataFrame:
    d, rows = df[df.kind == "maintenance"], []
    spot = d.corridor + d.first_section.astype(str)        # notices on the same block section are not independent
    d = d.assign(rank_by_section=d.groupby(spot)["rank"].transform("mean").where(~spot.duplicated()))
    for name in ("rank", "rank_daylight", "rank_by_section"):
        x = d[name].dropna()
        a, h = ci(x)
        rows.append({"measure": name, "notices": len(x), "mean_rank": a, "ci95": h, "p": float(stats.wilcoxon(x - 50).pvalue)})
    return pd.DataFrame(rows)


def build_catalogue() -> pd.DataFrame:
    rows = []
    for cid in IDS:
        net = C.get(cid)
        v = [net.trains_per_day.get((ln, s), 0) for ln in C.LINES for s in range(net.n)]
        rows.append({"id": cid, "name": net.name, "zone": "SR", "km": net.km[-1], "sections": net.n, "min_trains": round(min(v), 1),
                     "max_trains": round(max(v), 1), "late_scale": net.late_scale, "shares_calibration_track": cid in SEEN})
    df = pd.DataFrame(rows)
    df.to_csv(FOLDER / "corridors.csv", index=False)
    return df


def run(procs: int = 2) -> None:
    build_catalogue()
    curves: dict = {}
    r = rank_notices(curves)
    (RESULTS / "southern_curves.json").write_text(json.dumps(curves), encoding="utf-8")
    r.round(3).to_csv(RESULTS / "southern_notices.csv", index=False)
    test_notices(r).to_csv(RESULTS / "southern_notices_test.csv", index=False)
    df = pool(run_week, [(c, s) for s in SEEDS for c in IDS], procs)
    df.to_csv(RESULTS / "southern.csv", index=False)
    a, b = summary(df)
    a.to_csv(RESULTS / "southern_summary.csv", index=False)
    b.to_csv(RESULTS / "southern_tests.csv", index=False)
