"""Turns the experiment CSVs into results/RESULTS.md and the charts in docs/img. No number is typed by hand."""
import json
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RES, IMG = ROOT / "results", ROOT / "docs" / "img"
NAMES = {"fcfs": "First come", "greedy": "Greedy", "normal": "Normal CP-SAT", "padded": "Padded P80", "robust": "Robust",
         "robust_same_workload": "Robust, same workload", "guarded": "Robust, crews guarded", "guarded_same_workload": "Guarded, same workload",
         "robust_no_risk": "Robust, no risk model",
         "robust_no_duration": "Robust, no duration model", "robust_no_sharing": "Robust, no sharing",
         "no_replan": "No re-planning", "repair_greedy": "Greedy repair", "replan_minimal": "CP-SAT, few changes",
         "replan_full": "CP-SAT, free re-solve"}
MAIN = ["fcfs", "greedy", "normal", "padded", "robust", "robust_same_workload"]
ABL = ["robust", "robust_no_risk", "robust_no_duration", "robust_no_sharing"]
COLS = [("delay_min", "Train delay (min)", 0), ("passenger_delay_min", "Passenger delay (min)", 0),
        ("jobs_done_pct", "Jobs done %", 1), ("critical_done_pct", "Critical done on time %", 1),
        ("booked_hours", "Booked block h", 1), ("hours_saved_sharing", "Hours saved by sharing", 1),
        ("survived", "Survives %", 1), ("survived_strict", "Survives, strict %", 1),
        ("burst_blocks_pct", "Blocks overrunning %", 1), ("changes", "Plan changes", 2),
        ("risk_left", "Risk left", 0), ("total_cost", "Total cost", 0)]
SOLVER = [("solver_seconds", "Solver time (s)", 1),
          ("gap_pct", "Optimality gap %", 2), ("violations", "Checker violations", 0)]


def load(name):
    return pd.read_csv(RES / f"{name}.csv")


def cell(df, p, m, d, col="mean"):
    r = df[(df.planner == p) & (df.metric == m)]
    if r.empty or pd.isna(r[col].iloc[0]):
        return "n/a"
    return f"{r[col].iloc[0]:,.{d}f} ± {r.ci95.iloc[0]:,.{d}f}"


def table(df, planners, cols, col="mean"):
    head = "| Plan | " + " | ".join(c[1] for c in cols) + " |\n|---|" + "---:|" * len(cols) + "\n"
    return head + "\n".join(f"| {NAMES.get(p, p)} | " + " | ".join(cell(df, p, m, d, col) for m, _, d in cols) + " |"
                            for p in planners) + "\n"


def style(ax):
    ax.spines[["top", "right"]].set_visible(False)
    ax.grid(axis="x", color="#e6e5e0", lw=.8)
    ax.set_axisbelow(True)
    ax.tick_params(length=0)


def bars(df, planners, metrics, path, ncol=3):
    nrow = -(-len(metrics) // ncol)
    fig, axs = plt.subplots(nrow, ncol, figsize=(13, 2.7 * nrow), sharey=True, layout="constrained")
    y = np.arange(len(planners))[::-1]
    for ax, (m, t) in zip(np.ravel(axs), metrics):
        d = df[df.metric == m].set_index("planner").reindex(planners)
        ax.barh(y, d["mean"], .62, color=["#111" if p.startswith(("robust", "guarded")) else "#a9a8a3" for p in planners])
        ax.errorbar(d["mean"], y, xerr=d.ci95, fmt="none", ecolor="#c8171e", lw=2)
        ax.set_yticks(y, [NAMES[p] for p in planners])
        ax.set_title(t, loc="left", fontsize=11, fontweight="bold")
        ax.set_xlim(0)
        style(ax)
    fig.savefig(path, dpi=140)
    plt.close(fig)


def model_charts():
    rep = json.loads((ROOT / "models" / "report.json").read_text())
    fig, (a, b) = plt.subplots(1, 2, figsize=(12, 4.2), layout="constrained")
    for k, c in (("logistic", "#111"), ("gradient_boosting", "#2a6fdb")):
        pts = np.array(rep["risk"]["reliability"][k])
        a.plot(pts[:, 0], pts[:, 1], "o-", color=c, label=k.replace("_", " "), lw=2)
    top = pts[:, :2].max() * 1.1
    a.plot([0, top], [0, top], color="#a9a8a3", lw=1, ls="--")
    a.set(xlabel="Predicted failure probability", ylabel="Observed failure rate")
    a.set_title("Risk model calibration, simulated test assets", loc="left", fontsize=11, fontweight="bold")
    a.legend(frameon=False)
    lv = np.array(rep["duration"]["levels"]) * 100
    for k, c, n in (("boosted", "#a9a8a3", "before calibration"), ("boosted_conformal", "#111", "after conformal calibration")):
        cov = 100 * np.array(list(rep["duration"]["test"][k]["coverage"].values()))
        b.plot(lv, cov - lv, "o-", color=c, label=n, lw=2)
    b.axhline(0, color="#c8171e", lw=1)
    b.set(xlabel="Promised level of the duration range (%)", ylabel="Real minus promised coverage (points)")
    b.set_title("Duration ranges, simulated test jobs", loc="left", fontsize=11, fontweight="bold")
    b.legend(frameon=False)
    for ax in (a, b):
        style(ax)
    fig.savefig(IMG / "models.png", dpi=140)
    plt.close(fig)
    return rep


def main():
    IMG.mkdir(parents=True, exist_ok=True)
    rep = model_charts()
    s, st, held, pr = map(load, ("summary_normal", "summary_stress", "summary_held_to_booked_end", "paired_normal"))
    raw = pd.read_csv(RES / "main_raw.csv.gz")
    bars(s, MAIN, [("delay_min", "Train delay, minutes per week"), ("jobs_done_pct", "Jobs done, %"),
                   ("survived", "Plans that survive a disrupted week, %"), ("burst_blocks_pct", "Blocks that overrun, %"),
                   ("booked_hours", "Booked block hours"), ("total_cost", "Total cost, weighted minutes")], IMG / "plans.png")
    bars(s, ABL, [("total_cost", "Total cost, weighted minutes"), ("jobs_done_pct", "Jobs done, %"),
                  ("survived", "Plans that survive, %")], IMG / "ablation.png")
    out = ["# Results (simulated maintenance data)\n",
           "Generated by `scripts/make_report.py`. Mean ± half-width of the 95 % confidence interval over "
           f"{raw.seed.nunique()} unseen instances, {raw[raw.set == 'normal'].k.nunique()} disruption scenarios each.\n",
           "## Main comparison\n", table(s, MAIN, COLS), "\n## Difference from the normal optimised plan, paired by instance\n",
           table(pr, [p for p in MAIN if p != "normal"], COLS, "diff_vs_normal"),
           "\n## Removing one part at a time\n", table(s, ABL, COLS), "\n![ablation](../docs/img/ablation.png)\n",
           "\n## Solver and checker\n", table(s, MAIN + ABL[1:], SOLVER)]
    one = raw[(raw.set == "normal") & (raw.k == 0)]
    out += ["\nSolver status by instance: " + "; ".join(
        f"{NAMES[p]}: " + ", ".join(f"{n} {k}" for k, n in g.status.value_counts().items())
        for p, g in one.groupby("planner", sort=False)) + "\n",
        "\n## Stress test: every job takes 20 % longer than the models learned\n", table(st, MAIN, COLS),
        "\n## If the line is only reopened at the booked end\n",
        "Here an early finish does not help trains, so long bookings cost real delay (first 40 scenarios).\n\n",
        table(held, MAIN, [c for c in COLS if c[0] in ("delay_min", "total_cost", "jobs_done_pct", "survived")])]
    if (RES / "summary_replan.csv").exists():
        out += ["\n## Re-planning after a mid-week event\n", "Three simulated events per instance, 20 scenarios each.\n\n",
                table(load("summary_replan"), ["no_replan", "repair_greedy", "replan_minimal", "replan_full"],
                      [("changes_vs_published", "Changed jobs", 2), ("valid", "Valid plan %", 1),
                       ("critical_unplanned", "Critical jobs left out", 2), ("total_cost", "Total cost", 0),
                       ("jobs_done_pct", "Jobs done %", 1), ("violations", "Checker violations", 0),
                       ("solver_seconds", "Time (s)", 1)])]
    if (RES / "summary_sweep.csv").exists():
        w = load("summary_sweep")
        ks = list(dict.fromkeys(w.planner))
        out += ["\n## Changing the weights (first 8 test instances)\n",
                table(w, ks, [c for c in COLS if c[0] not in ("survived_strict", "passenger_delay_min", "total_cost")])]
        frontier(w)
        out += ["\n![frontier](../docs/img/frontier.png)\n"]
    if (RES / "summary_followup.csv").exists():
        f, fp = load("summary_followup"), load("paired_followup")
        order = ["normal", "padded", "robust", "guarded", "robust_same_workload", "guarded_same_workload"]
        bars(f, order, [("survived", "Plans that survive a disrupted week, %"), ("delay_min", "Train delay, minutes per week"),
                        ("jobs_done_pct", "Jobs done, %"), ("burst_blocks_pct", "Blocks that overrun, %"),
                        ("booked_hours", "Booked block hours"), ("total_cost", "Total cost, weighted minutes")],
             IMG / "followup.png")
        out += ["\n## Follow-up: guarding crews, 20 fresh instances\n",
                "Planned after the main result, tested on new seeds (see `docs/EXPERIMENT_PROTOCOL.md`).\n\n",
                table(f, order, COLS), "\nDifference from the normal plan, paired by instance:\n\n",
                table(fp, order[1:], COLS, "diff_vs_normal"), "\n![follow-up](../docs/img/followup.png)\n"]
    r, d = rep["risk"], rep["duration"]
    out += ["\n## Models\n", f"Chosen risk model: **{r['chosen']}** (lowest Brier score on the calibration split).\n\n",
            "| Risk model | ROC AUC | PR AUC | Brier | Calibration error |\n|---|---:|---:|---:|---:|\n" + "\n".join(
                f"| {k.replace('_', ' ')} | {v['roc_auc']:.3f} | {v['pr_auc']:.3f} | {v['brier']:.4f} | {v['ece']:.4f} |"
                for k, v in r["test"].items()) + "\n\n",
            "| Duration range | Pinball loss | P50 covers | P90 covers |\n|---|---:|---:|---:|\n" + "\n".join(
                f"| {k.replace('_', ' ')} | {v['pinball']:.4f} | {100 * v['coverage']['P50']:.1f} % | "
                f"{100 * v['coverage']['P90']:.1f} % |" for k, v in d["test"].items()) + "\n",
            f"\nJobs that finish within the time the department asked for: {100 * d['request_coverage']:.0f} %.\n",
            "\n![models](../docs/img/models.png)\n"]
    (RES / "RESULTS.md").write_text("\n".join(out), encoding="utf-8")
    print("wrote", RES / "RESULTS.md")


def frontier(w):
    """Price of reliability: how the overrun price moves the robust plan."""
    ks = ["overrun price 0", "overrun price 1", "base", "overrun price 10"]
    get = lambda m: w[w.metric == m].set_index("planner")["mean"].reindex(ks).to_numpy()  # noqa: E731
    x, y = get("booked_hours"), get("burst_blocks_pct")
    fig, ax = plt.subplots(figsize=(7, 4.2), layout="constrained")
    ax.plot(x, y, "o-", color="#111", lw=2, ms=8)
    for a, b, k in zip(x, y, ("0", "1", "3 (base)", "10")):
        ax.annotate(f"price {k}", (a, b), xytext=(8, 6), textcoords="offset points", fontsize=10)
    ax.set(xlabel="Booked block hours per week", ylabel="Blocks that overrun (%)")
    ax.set_title("What fewer overruns cost in line closure", loc="left", fontsize=11, fontweight="bold")
    ax.margins(x=.15)
    ax.set_ylim(0)
    style(ax)
    fig.savefig(IMG / "frontier.png", dpi=140)
    plt.close(fig)


if __name__ == "__main__":
    main()
