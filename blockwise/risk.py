"""Risk model: probability that an asset fails within 14 days if its job is postponed."""
from __future__ import annotations

import numpy as np
from sklearn.calibration import CalibratedClassifierCV
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.frozen import FrozenEstimator
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, brier_score_loss, log_loss, roc_auc_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits

from .history import RISK_FEATURES, risk_history


def ece(y, p, bins: int = 10) -> float:
    """Expected calibration error with equal-count bins."""
    parts = np.array_split(np.argsort(p), bins)
    return float(sum(len(b) / len(p) * abs(y[b].mean() - p[b].mean()) for b in parts))


def reliability(y, p, bins: int = 10) -> list[tuple[float, float, int]]:
    parts = np.array_split(np.argsort(p), bins)
    return [(float(p[b].mean()), float(y[b].mean()), len(b)) for b in parts]


def _score(y, p, true_p):
    return {"roc_auc": roc_auc_score(y, p), "pr_auc": average_precision_score(y, p), "brier": brier_score_loss(y, p),
            "log_loss": log_loss(y, p), "ece": ece(y, p), "mae_vs_true_p": float(np.abs(p - true_p).mean())}


class RiskModel:
    def __init__(self):
        self.model = None
        self.report: dict = {}

    def fit(self, df=None) -> RiskModel:
        df = risk_history() if df is None else df
        x, y, g = df[RISK_FEATURES].to_numpy(float), df.failed.to_numpy(), df.asset_id
        # split by asset so the same asset never appears in training and test
        a, te = next(GroupShuffleSplit(1, test_size=.25, random_state=1).split(x, y, g))
        b, c = next(GroupShuffleSplit(1, test_size=.25, random_state=2).split(x[a], y[a], g.iloc[a]))
        tr, ca = a[b], a[c]
        lr = make_pipeline(StandardScaler(), LogisticRegression(max_iter=1000)).fit(x[tr], y[tr])
        gb = HistGradientBoostingClassifier(learning_rate=.04, max_iter=160, max_leaf_nodes=8, min_samples_leaf=60,
                                            l2_regularization=1.0, random_state=0).fit(x[tr], y[tr])
        cand = {"logistic": lr, "gradient_boosting": gb,
                "logistic_calibrated": CalibratedClassifierCV(FrozenEstimator(lr), method="sigmoid").fit(x[ca], y[ca]),
                "gradient_boosting_calibrated":
                    CalibratedClassifierCV(FrozenEstimator(gb), method="sigmoid").fit(x[ca], y[ca])}
        # choose on the calibration split, report on the untouched test split
        val = {k: brier_score_loss(y[ca], m.predict_proba(x[ca])[:, 1])
               for k, m in cand.items() if not k.endswith("_calibrated")}
        best = min(val, key=lambda k: val[k])
        test = {k: _score(y[te], m.predict_proba(x[te])[:, 1], df.true_p.to_numpy()[te]) for k, m in cand.items()}
        self.model = cand[best]
        self.report = {
            "simulated": True, "chosen": best, "validation_brier": val, "test": test,
            "base_rate": float(y.mean()), "rows": {"train": len(tr), "calibration": len(ca), "test": len(te)},
            "reliability": {k: reliability(y[te], m.predict_proba(x[te])[:, 1]) for k, m in cand.items()}}
        self.base_rate = float(y[tr].mean())
        return self

    def predict(self, jobs) -> np.ndarray:
        x = np.array([[j.features[k] for k in RISK_FEATURES] for j in jobs], float)
        assert self.model is not None, "train or load the model first"
        with threadpool_limits(1):
            return self.model.predict_proba(x)[:, 1]
