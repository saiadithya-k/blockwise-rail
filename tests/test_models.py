import json

import numpy as np

from blockwise.config import MODELS
from blockwise.duration import LEVELS
from blockwise.instance import generate
from blockwise.models import load


def test_risk_model_ranks_and_is_calibrated():
    risk, _ = load()
    r = risk.report
    assert r["chosen"] in r["test"]
    t = r["test"][r["chosen"]]
    assert t["roc_auc"] > .72 and t["ece"] < .03
    assert t["brier"] < r["base_rate"] * (1 - r["base_rate"])         # better than always guessing the base rate


def test_duration_ranges_cover_what_they_promise():
    _, dur = load()
    cov = dur.report["test"]["boosted_conformal"]["coverage"]
    assert abs(cov["P50"] - .5) < .035 and abs(cov["P90"] - .9) < .025
    assert dur.report["test"]["boosted_conformal"]["pinball"] < dur.report["test"]["one_range_for_all"]["pinball"]


def test_quantiles_increase_and_samples_match_them():
    _, dur = load()
    jobs = generate(2).jobs
    q = dur.quantiles(jobs)
    assert (np.diff(q, axis=1) >= 0).all()
    s = dur.sample(jobs, np.random.default_rng(0).random((4000, len(jobs))))
    p90 = LEVELS.tolist().index(.9)
    assert abs((s <= q[:, p90]).mean() - .9) < .02


def test_report_says_simulated():
    load()
    path = MODELS / "report.json"
    if path.exists():
        rep = json.loads(path.read_text())
        assert rep["risk"]["simulated"] and rep["duration"]["simulated"]
