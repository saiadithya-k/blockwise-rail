"""Train, save and load the two models. Retrains when files are missing or from another version."""
from __future__ import annotations

import json
from functools import lru_cache

import joblib
import sklearn

from .config import MODELS
from .duration import DurationModel
from .risk import RiskModel

FORMAT = 1


def train(verbose: bool = True) -> tuple[RiskModel, DurationModel]:
    risk, dur = RiskModel().fit(), DurationModel().fit()
    MODELS.mkdir(exist_ok=True)
    bundle = {"v": (FORMAT, sklearn.__version__), "risk": risk, "duration": dur}
    joblib.dump(bundle, MODELS / "models.joblib", compress=3)
    (MODELS / "report.json").write_text(json.dumps({"risk": risk.report, "duration": dur.report}, indent=1))
    if verbose:
        print(json.dumps({"risk": risk.report["test"], "chosen": risk.report["chosen"],
                          "duration": dur.report["test"]}, indent=1))
    load.cache_clear()
    return risk, dur


@lru_cache(maxsize=1)
def load() -> tuple[RiskModel, DurationModel]:
    try:
        d = joblib.load(MODELS / "models.joblib")
        if d["v"] == (FORMAT, sklearn.__version__):
            return d["risk"], d["duration"]
    except Exception:  # missing or written by another version: retrain, it takes under a minute
        pass
    return train(verbose=False)
