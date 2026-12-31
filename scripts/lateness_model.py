"""Machine learning on REAL data: how late will a train arrive? (RSTGCN observations, September 2024)

    python scripts/lateness_model.py raw/rstgcn results

Trained on September 1-15, tested on September 16-30 (time split) and on railway zones left out of training.
Predicts quantiles, because a planner needs the spread and not one number. Compared with two simple baselines.
"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingRegressor

TAUS = (.5, .8, .9)


def pinball(y, q, t):
    d = y - q
    return float(np.maximum(t * d, (t - 1) * d).mean())


def clock(s):
    h, m = s.str[:2].astype(int) % 12, s.str[3:5].astype(int)
    return (h + 12 * (s.str[6:8] == "PM")) * 60 + m


def load(raw):
    raw = Path(raw)
    df = pd.read_csv(next(raw.rglob("train_routes_delays_Sep2024.csv")), dtype={"train": str},
                     usecols=["train", "date", "station", "sch_arr", "arr_delay"])
    zones = json.load(open(next(raw.rglob("stations_zones_mapping.json"))))
    df["zone"] = df.station.map(zones)
    df = df.dropna()
    df["day"] = pd.to_datetime(df.date).dt.day
    df["weekday"] = pd.to_datetime(df.date).dt.weekday
    df["hour"] = clock(df.sch_arr) / 60
    df["late"] = df.arr_delay.clip(0, 720)
    df["stop"] = df.groupby(["train", "date"]).cumcount()
    return df


def features(df, hist):
    """History features use only earlier days (hist), so nothing leaks from the test period."""
    top = hist.late.mean()

    def smooth(keys, k=8):
        g = hist.groupby(keys).late.agg(["sum", "size"])
        m = (g["sum"] + k * top) / (g["size"] + k)
        return pd.MultiIndex.from_frame(df[keys]).map(m) if len(keys) > 1 else df[keys[0]].map(m)

    x = pd.DataFrame({"hour": df.hour, "weekday": df.weekday, "stop": df.stop, "kind": df.train.str[0].astype(int),
                      "train_mean": smooth(["train"]), "train_station": smooth(["train", "station"], 3),
                      "station_mean": smooth(["station"]), "zone_mean": smooth(["zone"])}, index=df.index)
    return x.astype(float)


def fit(x, y):
    return {t: HistGradientBoostingRegressor(loss="quantile", quantile=t, max_iter=120, learning_rate=.1, max_leaf_nodes=31,
                                             min_samples_leaf=200, random_state=0).fit(x, y) for t in TAUS}


def score(name, y, q):
    return [{"method": name, "quantile": t, "pinball": pinball(y, q[t], t), "coverage": float((y <= q[t]).mean()),
             "n": len(y)} for t in TAUS]


def compare(tr, te, hist_early, tag):
    """tr is split again: features from its first part, labels from the second, so training mimics forecasting."""
    late = tr[~tr.index.isin(hist_early.index)]
    models = fit(features(late, hist_early), late.late)
    xt, y = features(te, tr), te.late.to_numpy()
    zone_q = tr.groupby("zone").late.quantile(list(TAUS)).unstack()
    train_q = tr.groupby("train").late.quantile(list(TAUS)).unstack()
    all_q = tr.late.quantile(list(TAUS))
    rows = []
    rows += score("zone history", y, {t: te.zone.map(zone_q[t]).fillna(all_q[t]).to_numpy() for t in TAUS})
    rows += score("train history", y, {t: te.train.map(train_q[t]).fillna(te.zone.map(zone_q[t])).fillna(all_q[t]).to_numpy()
                                       for t in TAUS})
    rows += score("boosted model", y, {t: np.maximum(0, m.predict(xt)) for t, m in models.items()})
    return [{"test": tag, **r} for r in rows]


def main(raw, out):
    df = load(raw)
    a, b = df[df.day <= 15], df[df.day > 15]
    te = b.sample(min(len(b), 200_000), random_state=0)
    rows = compare(a, te, a[a.day <= 9], "later days")
    for z in ("SR", "NCR", "ECOR"):          # calm, busy and coastal zone; none of their stations seen in training
        hold, rest = b[b.zone == z], a[a.zone != z]
        rows += compare(rest, hold.sample(min(len(hold), 60_000), random_state=0), rest[rest.day <= 9], f"unseen zone {z}")
    worst = te.assign(q=te.train.map(a.groupby("train").late.quantile(.9)))
    big = worst[worst.late > 180]
    res = pd.DataFrame(rows).round(4)
    res.to_csv(Path(out) / "lateness_model.csv", index=False)
    print(res.to_string())
    print(f"arrivals over 3 h late: {100 * len(big) / len(te):.1f} %; above their train's own P90 history: "
          f"{100 * (big.late > big.q).mean():.0f} % of them")


if __name__ == "__main__":
    main(*sys.argv[1:3])
