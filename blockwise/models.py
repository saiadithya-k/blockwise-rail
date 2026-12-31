"""Train, save, version and load the two models.

models/models.joblib   the fitted models (retrained if missing or saved by another scikit-learn)
models/report.json     test scores
models/registry.json   one entry per training run: version, data fingerprint, library versions, main scores
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from functools import lru_cache

import joblib
import numpy
import sklearn

from .config import MODELS
from .duration import DurationModel
from .history import duration_history, risk_history
from .log import event
from .risk import RiskModel

FORMAT = 2
LAST: dict = {}                       # description of the models trained in this process


def fingerprint(*frames) -> str:
    """Short hash of the training data, so that a model can be traced to exactly what it learned from."""
    import pandas as pd
    h = hashlib.sha256()
    for f in frames:
        h.update(pd.util.hash_pandas_object(f, index=False).to_numpy().tobytes())
    return h.hexdigest()[:12]


def train(verbose: bool = True) -> tuple[RiskModel, DurationModel]:
    a, b = risk_history(), duration_history()
    risk, dur = RiskModel().fit(a), DurationModel().fit(b)
    data = fingerprint(a, b)
    info = {"version": f"{FORMAT}.{data}", "data": data, "simulated": True,
            "trained_at": datetime.now(timezone.utc).isoformat(timespec="seconds"),
            "libraries": {"scikit-learn": sklearn.__version__, "numpy": numpy.__version__},
            "scores": {"risk": risk.report["chosen"], "risk_brier": risk.report["test"][risk.report["chosen"]]["brier"],
                       "duration_p90_coverage": dur.report["test"]["boosted_conformal"]["coverage"]["P90"]}}
    LAST.clear()
    LAST.update(info)
    try:
        _save(info, risk, dur)
    except OSError as e:                # some hosts have a read-only disk: the models then live in memory only
        event("models not saved", 30, reason=str(e))
    if verbose:
        print(json.dumps({"info": info, "risk": risk.report["test"], "duration": dur.report["test"]}, indent=1))
    _bundle.cache_clear()
    return risk, dur


def _save(info: dict, risk: RiskModel, dur: DurationModel) -> None:
    MODELS.mkdir(exist_ok=True)
    joblib.dump({"format": FORMAT, "info": info, "risk": risk, "duration": dur}, MODELS / "models.joblib", compress=3)
    (MODELS / "report.json").write_text(json.dumps({"risk": risk.report, "duration": dur.report}, indent=1))
    reg = MODELS / "registry.json"
    runs = json.loads(reg.read_text()) if reg.exists() else []
    same = {"version", "libraries"}
    runs = [r for r in runs if {k: r[k] for k in same} != {k: info[k] for k in same}] + [info]
    reg.write_text(json.dumps(runs, indent=1))
    event("models trained", version=info["version"], scores=info["scores"])


@lru_cache(maxsize=1)
def _bundle() -> dict:
    path = MODELS / "models.joblib"
    try:
        d = joblib.load(path)
        if d.get("format") == FORMAT and d["info"]["libraries"]["scikit-learn"] == sklearn.__version__:
            return d
        reason = "saved by another version"
    except FileNotFoundError:
        reason = "no saved models"
    except Exception as e:  # noqa: BLE001  a damaged file must not stop planning: say so and retrain
        reason = f"unreadable model file ({type(e).__name__})"
    event("retraining models", 30, reason=reason)
    risk, dur = train(verbose=False)
    return {"format": FORMAT, "info": dict(LAST), "risk": risk, "duration": dur}


def load() -> tuple[RiskModel, DurationModel]:
    d = _bundle()
    return d["risk"], d["duration"]


def info() -> dict:
    return _bundle()["info"]
