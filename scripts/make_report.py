"""Turns the result files into results/RESULTS.md and the charts in docs/img. No number is typed by hand."""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES, IMG = ROOT / "results", ROOT / "docs" / "img"
NAMES = {"requested": "As requested", "greedy": "Tuned greedy", "normal": "Optimised, no buffer", "padded": "Optimised, padded",
         "light": "Light robustness", "robust": "Blockwise robust"}
ORDER = ["greedy", "padded", "light", "robust"]
RULES = ["fixed P90", "prediction at face value", "one calibrated dial", "adaptive calibrated"]
AD, ONE = "adaptive calibrated", "one calibrated dial"
INK, GREY, RED = "#111111", "#a9a8a3", "#c8171e"


def load(n):
    f = next((f for f in (RES / f"{n}.csv", RES / f"{n}.csv.gz") if f.exists()), None)
    return pd.read_csv(f) if f else None


def half(x):
    from blockwise.experiments import ci
    return ci(x)[1]


def style(ax, grid="x"):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis=grid, color="#e6e5e0", lw=.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def title(ax, t):
    ax.set_title(t, loc="left", fontsize=11, fontweight="bold")


def save(fig, name):
    fig.savefig(IMG / f"{name}.png", dpi=140)
    plt.close(fig)


def hbar(ax, names, mean, ci, strong, mark=None, fmt="{:,.0f}"):
    y = np.arange(len(names))[::-1]
    ax.barh(y, mean, .6, color=[INK if s else GREY for s in strong])
    ax.errorbar(mean, y, xerr=ci, fmt="none", ecolor=RED, lw=1.6)
    ax.set_yticks(y, names)
    top = max(m + c for m, c in zip(mean, ci))
    for yy, m, c in zip(y, mean, ci):
        ax.text(m + c + top * .02, yy, fmt.format(m), va="center", fontsize=9, zorder=5, bbox={"fc": "white", "ec": "none", "pad": 1})
    ax.set_xlim(0, top * 1.16)
    if mark:
        ax.axvline(mark, color=RED, lw=1.2, ls="--")
    style(ax)


def md(df):
    cols = list(df.columns)
    lines = ["| " + " | ".join(cols) + " |", "|" + "|".join("---" if i == 0 else "---:"
                                                           for i, c in enumerate(cols)) + "|"]
    return "\n".join(lines + ["| " + " | ".join(str(v) for v in r) + " |" for r in df.itertuples(index=False)]) + "\n"


def pm(m, c, d=0, k=1.0):
    return f"{k * m:,.{d}f} ± {k * c:,.{d}f}"


def main_result(out):
    rel, hyp, raw = load("reliability"), load("hypotheses"), load("national")
    w = raw.drop_duplicates(["corridor", "seed"])
    out += ["## Main result\n", f"{len(w)} unseen corridor-weeks, {w.corridor.nunique()} corridors, {w.zone.nunique()} zones, "
            f"{len(raw):,} plans. Every plan passed the independent checker: {int(raw.violations.sum())} rule violations.\n",
            "Promise: at most 15 % of weeks fail. Settings were chosen on other corridors. Mean ± half-width of the 95 % interval over corridors.\n\n"]
    rows = []
    for m in ORDER:
        g = rel[(rel.method == m) & (rel.rule == AD)]
        rows.append({"Method": NAMES[m], "Weeks failed %": pm(g.fail.mean(), half(g.fail), 1, 100),
                     "Total cost": pm(g.total_cost.mean(), half(g.total_cost)),
                     "Train delay (weighted min)": pm(g.weighted_delay.mean(), half(g.weighted_delay)),
                     "Booked hours": pm(g.booked_hours.mean(), half(g.booked_hours), 1), "Jobs planned %": f"{100 * g.scheduled.mean():.1f}"})
    out.append(md(pd.DataFrame(rows)))
    text = {"H1": "Robust cheaper than padded", "H2": "Robust cheaper than tuned greedy", "H3": "Adaptive cheaper than one dial"}
    out += ["\n### Hypotheses fixed before testing\n", md(pd.DataFrame([{
        "Hypothesis": f"{r.id}: {text[r.id]}", "Difference in total cost %": f"{r.percent:+.1f} ± {r.percent_ci:.1f}",
        "Better on corridors %": f"{100 * r.a_better:.0f}", "p (Holm)": "<0.001" if r.p_holm < .001 else f"{r.p_holm:.3f}",
        "Supported": "yes" if r.supported else ("no, opposite direction" if r.p_holm < .05 else "no")} for r in hyp.itertuples()]))]
    ok = rel[(rel.method == "robust") & (rel.rule == AD)].fail.mean()
    out.append(f"\nH4, validity: robust plans of the adaptive rule failed in {100 * ok:.1f} % of weeks, target at most 15 %: "
               f"{'met' if ok <= .15 else 'NOT met'}.\n")
    v = load("rivals")
    out += ["\n### Hardest test: every rival at its own cheapest setting\n", "Exploratory, added after the main result. A rival may use the setting that was cheapest on other corridors, whatever its reliability. "
            "Blockwise keeps one calibrated setting. `Typical` is the mean of the savings per corridor, so big corridors do not dominate.\n\n",
            md(pd.DataFrame([{"Rival": NAMES[r.rival], "Rival cost": f"{r.rival_cost:,.0f}", "Blockwise cost": f"{r.robust_cost:,.0f}",
                              "Difference %": f"{r.percent:+.1f} ± {r.percent_ci:.1f}", "Typical %": f"{r.typical_percent:+.1f} ± {r.typical_ci:.1f}",
                              "Better on corridors %": f"{100 * r.robust_better:.0f}", "p": "<0.001" if r.p < .001 else f"{r.p:.3f}",
                              "Rival weeks failed %": f"{100 * r.rival_fail:.1f}", "Blockwise weeks failed %": f"{100 * r.robust_fail:.1f}",
                              "Rival hours": f"{r.rival_hours:.0f}", "Blockwise hours": f"{r.robust_hours:.0f}"} for r in v.itertuples()]))]
    out += ["\n### How protection is chosen (share of failed weeks, %)\n", md(pd.DataFrame([{
        "Rule": r, **{NAMES[m]: pm(*(lambda g: (g.mean(), half(g)))(rel[(rel.method == m) & (rel.rule == r)].fail), 1, 100)
                      for m in ORDER}} for r in RULES])), "\n![main](../docs/img/main.png)\n"]
    fig, axs = plt.subplots(1, 3, figsize=(15, 3), layout="constrained")
    nm = [NAMES[r] for r in v.rival] + ["Blockwise robust"]
    own = [False] * len(v) + [True]
    hbar(axs[0], nm, [*v.rival_cost, v.robust_cost[0]], [0] * 4, own)
    title(axs[0], "Total cost per week, each at its best setting (simulated)")
    hbar(axs[1], nm, [*(100 * v.rival_fail), 100 * v.robust_fail[0]], [0] * 4, own, 15, "{:.1f}")
    title(axs[1], "Weeks that failed, % (dashed: promise)")
    y = np.arange(len(v))[::-1]
    axs[2].errorbar(v.typical_percent, y, xerr=v.typical_ci, fmt="o", color=INK, ecolor=RED, lw=2, ms=7)
    axs[2].axvline(0, color=GREY, lw=1)
    axs[2].set_yticks(y, [f"against {NAMES[r].lower()}" for r in v.rival])
    axs[2].set_ylim(-.6, len(v) - .4)
    title(axs[2], "Cost difference on a typical corridor, %")
    style(axs[2])
    save(fig, "main")

    fixed = raw[raw.method.isin(["requested", "normal"])]
    base = fixed.groupby(["method", "corridor"])[["fail: base", "total_cost", "weighted_delay", "booked_hours"]].mean()
    out += ["\n### Plans without any protection, same weeks\n", md(pd.DataFrame([{
        "Method": NAMES[m], "Weeks failed %": pm(g["fail: base"].mean(), half(g["fail: base"]), 1, 100),
        "Total cost": pm(g.total_cost.mean(), half(g.total_cost)), "Train delay (weighted min)": pm(g.weighted_delay.mean(), half(g.weighted_delay)),
        "Booked hours": pm(g.booked_hours.mean(), half(g.booked_hours), 1)} for m in ("requested", "normal") for g in [base.loc[m]]]))]
    rob = rel[(rel.method == "robust") & (rel.rule == ONE)].set_index("corridor")
    zone = raw.drop_duplicates("corridor").set_index("corridor").zone
    pad = rel[(rel.method == "greedy") & (rel.rule == ONE)].set_index("corridor")
    t = pd.DataFrame({"zone": zone, "fail": rob.fail, "gain": 100 * (pad.total_cost - rob.total_cost) / pad.total_cost}).sort_values("fail")
    out += ["\n### Where it is weakest\n", "Corridors with the highest failure rate at one calibrated setting. The promise is an average, so single corridors may exceed it.\n\n",
            md(pd.DataFrame([{"Corridor": i, "Zone": r.zone, "Weeks failed %": f"{100 * r.fail:.0f}", "Cost saved against tuned greedy %": f"{r.gain:.0f}"}
                             for i, r in t.tail(6).iloc[::-1].iterrows()]))]
    s = raw[raw.method != "requested"]
    out += ["\n### Solver\n", md(pd.DataFrame([{"Method": NAMES[m], "Plans": len(x), "Median time (s)": f"{x.seconds.median():.1f}",
            "Slowest (s)": f"{x.seconds.max():.0f}", "Median gap %": "n/a" if x.gap_pct.isna().all() else f"{x.gap_pct.median():.2f}",
            "Largest gap %": "n/a" if x.gap_pct.isna().all() else f"{x.gap_pct.max():.1f}"} for m, x in s.groupby("method", sort=False)]))]


def targets(out):
    t, s = load("targets"), load("shifts")
    r = t[t.method == "robust"]
    out += ["\n## Does the promise hold at other targets?\n", md(pd.DataFrame([{"Allowed failures %": f"{100 * a:.0f}", **{
        k: pm(*r[(r.target == a) & (r.rule == k)][["fail", "fail_ci"]].iloc[0], 1, 100) for k in RULES}} for a in sorted(r.target.unique())])),
        "\nThe promise needs enough history: even without a single failure, n past weeks cannot support a target below 1 / (n + 1), and the live planner (60 weeks) declines to promise 5 %.\n",
        "\n![targets](../docs/img/targets.png)\n",
        "\n## When the world changes after calibration (failed weeks %, one calibrated setting)\n",
        md(pd.DataFrame([{"Condition": c, **{NAMES[m]: f"{100 * s[(s.method == m) & (s.condition == c) & (s.rule == ONE)].fail.iloc[0]:.1f}"
                                              for m in ORDER}} for c in s.condition.unique()]))]
    fig, (a, b) = plt.subplots(1, 2, figsize=(13, 4.2), layout="constrained")
    for k, c, st in ((ONE, INK, "-"), (AD, "#2a6fdb", "-"), ("fixed P90", GREY, "--")):
        g = r[r.rule == k].sort_values("target")
        a.errorbar(100 * g.target, 100 * g.fail, 100 * g.fail_ci, color=c, ls=st, marker="o", lw=2, label=k, capsize=3)
    a.plot([0, 32], [0, 32], color=GREY, lw=1)
    a.text(27, 28.2, "exactly as promised", fontsize=9, ha="right")
    a.set(xlabel="Promised: weeks allowed to fail, %", ylabel="Weeks that failed on unseen corridors, %")
    title(a, "Promise against reality, robust planner (simulated)")
    a.legend(frameon=False)
    style(a, "y")
    cs = list(s.condition.unique())
    v = [100 * s[(s.method == "robust") & (s.condition == c) & (s.rule == ONE)].fail.iloc[0] for c in cs]
    hbar(b, cs, v, [0] * len(v), [c == "base" for c in cs], 15, "{:.1f}")
    title(b, "Failed weeks when conditions change, % (dashed: promise)")
    save(fig, "targets")


def summaries(out):
    for name, head, cols, note in (
            ("ablation", "Removing one part at a time", [("fail", "Weeks failed %", 1, 100), ("total_cost", "Total cost", 0, 1), ("weighted_delay", "Train delay", 0, 1),
             ("booked_hours", "Booked hours", 1, 1), ("critical_done_pct", "Critical jobs on time %", 1, 1)],
             "Change against the full planner, paired by corridor. If the interval contains zero, the part has no measured effect on that outcome. Exploratory."),
            ("risk", "What the risk forecast is worth", [("total_cost", "Total cost", 0, 1), ("risk_left", "Risk left", 0, 1), ("scheduled", "Jobs planned", 1, 1),
             ("weighted_delay", "Train delay", 0, 1)], "The planner may postpone work here, because only then can a risk forecast matter. Exploratory."),
            ("sweep", "Changing the weights", [("fail", "Weeks failed %", 1, 100), ("scheduled", "Jobs planned", 1, 1), ("weighted_delay", "Train delay", 0, 1),
             ("jobs_done_pct", "Jobs done %", 1, 1)], "The planner may postpone work here. Change against the base weights. Exploratory."),
            ("replan", "Repairing the plan after a mid-week event", [("changed_jobs", "Jobs changed", 1, 1), ("valid_pct", "Valid plans %", 0, 1), ("total_cost", "Total cost", 0, 1),
             ("jobs_done_pct", "Jobs done %", 1, 1), ("seconds", "Time (s)", 1, 1)], "Two simulated events per week. Mean ± 95 % interval.")):
        d = load(f"{name}_summary")
        if d is None:
            continue
        rows = []
        for m in dict.fromkeys(d.method):
            row = {"Variant": {"no_replan": "Carry on without re-planning", "repair_greedy": "Greedy repair", "replan_minimal": "Optimiser, few changes",
                               "replan_full": "Optimiser, free re-solve"}.get(m, m)}
            for c, t, dec, k in cols:
                x = d[(d.method == m) & (d.metric == c)].iloc[0]
                first = m == d.method.iloc[0] or name == "replan"
                row[t] = pm(x["mean"], x.ci95, dec, k) if first else f"{k * x['diff']:+,.{dec}f} ± {k * x.diff_ci95:,.{dec}f}"
            rows.append(row)
        out += [f"\n## {head}\n", note + "\n\n", md(pd.DataFrame(rows))]


def southern(out):
    s, t, n, q = (load(f"southern{x}") for x in ("_summary", "_tests", "_notices", "_notices_test"))
    raw, t = load("southern"), t.set_index("id")
    label = {"rank": "All 24 hours (primary)", "rank_daylight": "Starts 06:00-18:00",
             "rank_by_section": "All 24 hours, one value per block section (added later, strictest)"}
    out += ["\n## Southern Railway\n", "Rules fixed before the run: `docs/SOUTHERN_PROTOCOL.md`.\n",
            "\n### Real check: does the delay model agree with blocks that Southern Railway announced?\n",
            "**Real notices, not simulated.** Rank = share of start times on that day that the model finds cheaper. "
            "0 is the best hour, 50 is chance.\n\n",
            md(pd.DataFrame([{"Measure": label[r.measure], "Values": r.notices, "Mean rank": f"{r.mean_rank:.0f} ± {r.ci95:.0f}",
                              "p": f"{r.p:.3f}"} for r in q.itertuples()])), "\n",
            md(pd.DataFrame([{"Place": r["place"], "Real block": f"{r['start']}-{r['end']}", "Days": r["days"], "Kind": r["kind"],
                              "Rank": f"{r['rank']:.0f}"} for _, r in n.sort_values(["kind", "rank"], ascending=[False, True]).iterrows()])),
            f"\n### Simulated weeks with frozen national settings\n\n{len(raw) // 6} weeks on {raw.corridor.nunique()} corridors, "
            f"{len(raw)} plans, {int(raw.violations.sum())} rule violations.\n\n"]
    p = s.pivot(index="method", columns="metric", values=["mean", "ci95"])
    out.append(md(pd.DataFrame([{"Method": NAMES[m], "Weeks failed %": pm(p["mean", "fail: base"][m], p["ci95", "fail: base"][m], 1, 100),
                                 "Total cost": pm(p["mean", "total_cost"][m], p["ci95", "total_cost"][m]),
                                 "Booked hours": pm(p["mean", "booked_hours"][m], p["ci95", "booked_hours"][m])}
                                for m in ("requested", "normal", *ORDER)])))
    a = t.loc["S1"]
    out.append(f"\n- S1, promise of at most 15 %: {pm(a['value'], a.ci95, 1, 100)} % failed (corridors on track not used for calibration: "
               f"{pm(a.new_track, a.new_ci95, 1, 100)} %). {'Met' if a.supported else 'NOT met'}.\n")
    for i, m in (("S2", "padding"), ("S3", "tuned greedy")):
        r = t.loc[i]
        out.append(f"- {i}, cost against {m}: {r['value']:+.1f} ± {r.ci95:.1f} % of the mean, {r.typical:+.1f} ± {r.typical_ci95:.1f} % on a "
                   f"typical corridor, better on {100 * r.better:.0f} % of corridors, "
                   f"p {'< 0.001' if r.p_holm < .001 else f'= {r.p_holm:.3f}'}. {'Supported' if r.supported else 'Not supported'}.\n")


def stress(out):
    s = load("stress")
    if s is None:
        return
    out += ["\n## Stress tests\n", f"Rule violations over all stress tests: **{int(s.violations.sum())}**.\n"]
    show = {"level": "Level", "sections": "Sections", "jobs": "Jobs", "status": "Status", "left_out": "Jobs left out", "critical_left_out": "Critical left out",
            "gap_pct": "Gap %", "seconds": "Seconds", "fail": "Weeks failed %", "total_cost": "Total cost", "python_mb": "Python memory (MB)", "violations": "Violations"}
    for t, g in s.groupby("test", sort=False):
        g = g[[c for c in show if c in g and g[c].notna().any()]].copy()
        if "fail" in g:
            g["fail"] = [f"{100 * v:.0f}" for v in g.fail]
        for c in ("sections", "jobs", "left_out", "critical_left_out", "python_mb", "total_cost"):
            if c in g:
                g[c] = ["n/a" if pd.isna(v) else int(v) for v in g[c]]
        out += [f"\n**{t[0].upper() + t[1:]}**\n\n", md(g.fillna("n/a").rename(columns=show))]


def lateness(out):
    d = load("lateness_model")
    if d is None:
        return
    out += ["\n## Lateness model on real observations\n", "Real, not simulated: 1.28 million station arrivals of September 2024. Pinball loss, lower is better; coverage should equal the level.\n\n",
            md(pd.DataFrame([{"Test": t, "Method": m, **{f"P{100 * r['quantile']:.0f} loss": f"{r.pinball:.2f}" for _, r in g.iterrows()},
                              **{f"P{100 * r['quantile']:.0f} coverage %": f"{100 * r.coverage:.0f}" for _, r in g.iterrows()}}
                             for (t, m), g in d.groupby(["test", "method"], sort=False)]))]
    fig, ax = plt.subplots(figsize=(8, 3.6), layout="constrained")
    g = d[d["quantile"] == .9].pivot(index="test", columns="method", values="pinball").loc[list(dict.fromkeys(d.test))]
    for i, (m, c) in enumerate((("zone history", "#d5d4cf"), ("train history", "#8d8c88"), ("boosted model", INK))):
        ax.barh(np.arange(len(g))[::-1] + .26 - .26 * i, g[m], .23, color=c, label=m)
    ax.set_yticks(np.arange(len(g))[::-1], g.index)
    ax.set_xlabel("P90 pinball loss, minutes (lower is better)")
    ax.legend(frameon=False)
    title(ax, "Forecasting real train lateness, September 2024")
    style(ax)
    save(fig, "lateness")
    out.append("\n![lateness](../docs/img/lateness.png)\n")


def models(out):
    rep = json.loads((ROOT / "models" / "report.json").read_text())
    r, d = rep["risk"], rep["duration"]
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4), layout="constrained")
    top = 0
    for k, c in (("logistic", INK), ("gradient_boosting", GREY)):
        p = np.array(r["reliability"][k])
        a.plot(p[:, 0], p[:, 1], "o-", color=c, label=k.replace("_", " "), lw=2)
        top = max(top, p[:, :2].max() * 1.1)
    a.plot([0, top], [0, top], color=GREY, lw=1, ls="--")
    a.set(xlabel="Predicted failure probability", ylabel="Observed failure rate")
    title(a, "Risk model calibration (simulated assets)")
    a.legend(frameon=False)
    lv = np.array(d["levels"]) * 100
    for k, c, n in (("boosted", GREY, "before calibration"), ("boosted_conformal", INK, "after conformal calibration")):
        cov = 100 * np.array(list(d["test"][k]["coverage"].values()))
        b.plot(lv, cov - lv, "o-", color=c, label=n, lw=2)
    b.axhline(0, color=RED, lw=1)
    b.set(xlabel="Promised level, %", ylabel="Real minus promised coverage, points")
    title(b, "Duration ranges (simulated jobs)")
    b.legend(frameon=False)
    for ax in (a, b):
        style(ax, "y")
    save(fig, "models")
    out += ["\n## Risk and duration models (simulated data)\n", f"Chosen risk model: {r['chosen'].replace('_', ' ')}.\n",
            "\n", md(pd.DataFrame([{"Risk model": k.replace("_", " "), "ROC AUC": f"{v['roc_auc']:.3f}", "PR AUC": f"{v['pr_auc']:.3f}",
                                  "Brier": f"{v['brier']:.4f}", "Calibration error": f"{v['ece']:.4f}"} for k, v in r["test"].items()])),
            "\n", md(pd.DataFrame([{"Duration model": k.replace("_", " "), "Pinball loss": f"{v['pinball']:.4f}", "P80 coverage %": f"{100 * v['coverage']['P80']:.1f}",
                                  "P90 coverage %": f"{100 * v['coverage']['P90']:.1f}"} for k, v in d["test"].items()])), "\n![models](../docs/img/models.png)\n"]


def india(out):
    j = json.loads((RES / "india.json").read_text())
    s = load("india_sections")
    fig, ax = plt.subplots(figsize=(7.4, 7.6), layout="constrained")
    for a, b, x, y, n, _ in j["links"]:
        ax.plot([a, x], [b, y], color="#7c93b8", lw=.3 + min(1.8, n / 35), alpha=min(1, .25 + n / 60))
    for c in j["corridors"]:
        p = np.array(c["path"])
        ax.plot(p[:, 0], p[:, 1], color=RED, lw=3.5, solid_capstyle="round")
    ax.set_aspect(1.08)
    ax.axis("off")
    title(ax, f"{len(j['corridors'])} tested corridors on the network of the public timetable")
    save(fig, "india")
    out += ["\n## All India\n", f"{j['stations']:,} stations. `results/india_sections.csv` lists {len(s):,} neighbouring station pairs with their quietest daily three-hour window. "
            "Freight is not public, so these windows are optimistic.\n", "\n![india](../docs/img/india.png)\n"]


def main():
    IMG.mkdir(parents=True, exist_ok=True)
    out = ["# Results\n", "Built by `scripts/make_report.py` from the CSV files in this folder. **Maintenance jobs, overruns, crews and freight are simulated.** "
           "Timetable and lateness statistics are real. Costs are weighted train-delay minutes.\n\n"]
    for f in (main_result, southern, targets, summaries, stress, lateness, models, india):
        f(out)
    (RES / "RESULTS.md").write_text("".join(x if x.startswith("\n") or not i else x for i, x in enumerate(out)), encoding="utf-8")
    print("wrote results/RESULTS.md and docs/img")


if __name__ == "__main__":
    main()
