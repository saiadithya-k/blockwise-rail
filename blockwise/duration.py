"""Duration model: a calibrated range for how long a job really takes.

Gradient-boosted quantile regression on log(actual / requested), followed by conformal calibration: on held-out
jobs each quantile is shifted until it covers the promised share, separately per job type. So "P90" means that
about 90 % of such jobs finish within it, whatever the shape of the errors (given exchangeable data).
"""
from __future__ import annotations

import numpy as np
from sklearn.ensemble import HistGradientBoostingRegressor
from threadpoolctl import threadpool_limits

from .config import JOB_TYPES
from .history import duration_history
from .instance import FEATURES

LEVELS = np.array([.05, .1, .25, .5, .6, .7, .8, .9, .95, .98])
TYPES = {t: i for i, t in enumerate(JOB_TYPES)}


def _matrix(types, requested, feats) -> np.ndarray:
    return np.column_stack([[TYPES[t] for t in types], np.log(np.asarray(requested, float)),
                            *[np.asarray(feats[k], float) for k in FEATURES]])


def pinball(y, q, tau) -> float:
    d = y - q
    return float(np.maximum(tau * d, (tau - 1) * d).mean())


class DurationModel:
    def __init__(self):
        self.models, self.shift, self.report = [], {}, {}

    def _raw(self, x):
        with threadpool_limits(1):       # tiny inputs: worker threads only spin and can stall a busy laptop
            return np.sort(np.column_stack([m.predict(x) for m in self.models]), axis=1)

    def _conformal(self, raw, types):
        s = np.array([self.shift.get(t, self.shift["*"]) for t in types])
        return np.sort(raw + s, axis=1)

    @staticmethod
    def _shift(res):
        n = len(res)
        srt = np.sort(res, axis=0)
        rank = np.minimum(np.ceil((n + 1) * LEVELS).astype(int), n) - 1
        return srt[rank, np.arange(len(LEVELS))]

    def fit(self, df=None) -> DurationModel:
        df = duration_history() if df is None else df
        n = len(df)
        x = _matrix(df.type, df.requested, df)
        y, types = np.log(df.ratio.to_numpy()), df.type.to_numpy()
        tr, ca, te = np.arange(0, int(.6 * n)), np.arange(int(.6 * n), int(.8 * n)), np.arange(int(.8 * n), n)
        self.models = [HistGradientBoostingRegressor(loss="quantile", quantile=q, learning_rate=.06, max_iter=140,
                                                     max_leaf_nodes=12, min_samples_leaf=60, l2_regularization=1.0,
                                                     categorical_features=[0], random_state=0).fit(x[tr], y[tr])
                       for q in LEVELS]
        res = y[ca][:, None] - self._raw(x[ca])
        self.shift = {"*": self._shift(res)}
        for t in TYPES:
            m = types[ca] == t
            if m.sum() >= 100:
                self.shift[t] = self._shift(res[m])
        self._evaluate(x[te], y[te], types[te], y[tr], types[tr])
        self.report["rows"] = {"train": len(tr), "calibration": len(ca), "test": len(te)}
        return self

    def _evaluate(self, x, y, types, ytr, ttr):
        raw = self._raw(x)
        preds = {"boosted": raw, "boosted_conformal": self._conformal(raw, types),
                 "one_range_for_all": np.tile(np.quantile(ytr, LEVELS), (len(y), 1)),
                 "range_per_job_type": np.array([np.quantile(ytr[ttr == t], LEVELS) for t in types])}
        self.report = {"simulated": True, "levels": LEVELS.tolist(), "test": {
            k: {"pinball": float(np.mean([pinball(y, p[:, i], q) for i, q in enumerate(LEVELS)])),
                "coverage": {f"P{round(q * 100)}": float((y <= p[:, i]).mean()) for i, q in enumerate(LEVELS)},
                "width_p10_p90": float((np.exp(p[:, 7]) - np.exp(p[:, 1])).mean())} for k, p in preds.items()}}
        p = preds["boosted_conformal"]
        self.report["request_coverage"] = float((y <= 0).mean())
        self.report["p90_coverage_by_type"] = {t: float((y[types == t] <= p[types == t][:, 7]).mean()) for t in TYPES}

    def quantiles(self, jobs) -> np.ndarray:
        """Minutes at every level in LEVELS, shape [job, level]."""
        feats = {k: [j.features[k] for j in jobs] for k in FEATURES}
        types = [j.type for j in jobs]
        q = self._conformal(self._raw(_matrix(types, [j.duration for j in jobs], feats)), types)
        return np.exp(q) * np.array([[j.duration] for j in jobs])

    def sample(self, jobs, u: np.ndarray) -> np.ndarray:
        """Inverse-CDF sampling. u: uniforms [scenario, job] -> minutes [scenario, job]."""
        q = self.quantiles(jobs)
        lv = np.concatenate([[0], LEVELS, [1]])
        ext = np.column_stack([q[:, 0] * .92, q, q[:, -1] * 1.25])
        return np.column_stack([np.interp(u[:, i], lv, ext[i]) for i in range(len(jobs))])
