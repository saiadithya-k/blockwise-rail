"""Build the national data files in data/india from two public sources.

1. datameet/railways (CC0): stations, and every train with a time at every station it stops at or passes. About 2016.
2. RSTGCN (Chowdhury et al., IEEE T-ITS, arXiv:2510.01262): 1.28 million observed arrivals, September 2024.
   No licence file is given, so the raw data is NOT copied. Only aggregates are kept: how late trains were per zone and
   day (quantiles), and on which weekdays a train number was seen running.

    git clone --depth 1 https://github.com/datameet/railways raw/datameet
    git clone --depth 1 https://github.com/KoyenaChowdhury/RSTGCN raw/rstgcn     # then unzip the archive inside it
    python scripts/build_india.py raw/datameet raw/rstgcn
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np
import pandas as pd

OUT = Path(__file__).resolve().parents[1] / "data" / "india"
Q = [.05, .1, .2, .3, .4, .5, .6, .7, .8, .9, .95, .98]


def mins(t):
    return None if t in (None, "None") else int(t[:2]) * 60 + int(t[3:5])


def main(dm, rs):
    OUT.mkdir(parents=True, exist_ok=True)
    dm, rs = Path(dm), Path(rs)
    zones = json.load(open(next(rs.rglob("stations_zones_mapping.json"))))
    st = {}
    for f in json.load(open(dm / "stations.json"))["features"]:
        p, g = f["properties"], f["geometry"]
        if g and g["coordinates"] and 68 < g["coordinates"][0] < 98 and 6 < g["coordinates"][1] < 37.5:
            st[p["code"]] = (p["name"].title(), round(g["coordinates"][0], 5), round(g["coordinates"][1], 5),
                             zones.get(p["code"]) or p.get("zone") or "", p.get("state") or "")
    info = {f["properties"]["number"]: f["properties"] for f in json.load(open(dm / "trains.json"))["features"]}
    by = defaultdict(list)
    for r in json.load(open(dm / "schedules.json")):
        by[r["train_number"]].append(r)
    stops, trains, bad = [], [], Counter()
    for t, rows in sorted(by.items()):
        if not t.isdigit() or len(t) != 5:
            bad["slip or odd number"] += 1
            continue
        rows.sort(key=lambda r: r["id"])
        seq, prev = [], None
        for r in rows:
            a, d = mins(r["arrival"]), mins(r["departure"])
            a, d = (d if a is None else a), (a if d is None else d)
            if a is None or r["station_code"] not in st or (seq and seq[-1][0] == r["station_code"]):
                continue
            if prev is not None:          # unwrap midnight: times only move forward
                a = prev + (a - prev) % 1440
                d = a + (d - a) % 1440
            elif d < a:
                d += 1440
            seq.append((r["station_code"], a, d))
            prev = d
        if len(seq) < 2 or seq[-1][1] - seq[0][2] > 6 * 1440:
            bad["too short or broken times"] += 1
            continue
        stops += [(t, c, a, d) for c, a, d in seq]
        trains.append(t)
    obs = pd.read_csv(next(rs.rglob("train_routes_delays_Sep2024.csv")), dtype={"train": str},
                      usecols=["train", "date", "station", "arr_delay"])
    dates = pd.to_datetime(obs.date)
    runs = obs.assign(d=dates).groupby("train").d.unique()
    rows = []
    for t in trains:
        p, mask = info.get(t, {}), ""
        if t in runs.index:               # a weekday counts if the train ran on at least half of its occurrences
            c = Counter(x.weekday() for x in pd.DatetimeIndex(runs[t]))
            mask = "".join(str(int(c[w] >= .5 * n)) for w, n in enumerate([5, 4, 4, 4, 4, 4, 5]))
            if "1" not in mask:
                mask = "none"             # ran only occasionally: treated as not running
        rows.append((t, " ".join((p.get("name") or "").split()), p.get("type") or "", mask))
    pd.DataFrame(rows, columns=["train", "name", "type", "weekdays"]).to_csv(OUT / "trains.csv", index=False)
    s = pd.DataFrame(stops, columns=["train", "station", "arr", "dep"])
    s.to_csv(OUT / "stops.csv.gz", index=False, compression={"method": "gzip", "mtime": 0})
    used = set(s.station)
    pd.DataFrame([(k, *v) for k, v in sorted(st.items()) if k in used],
                 columns=["code", "name", "lon", "lat", "zone", "state"]).to_csv(OUT / "stations.csv", index=False)
    obs["zone"] = obs.station.map(zones)
    late = obs.dropna().groupby(["zone", "date"]).arr_delay
    q = late.quantile(Q).unstack().round(1)
    q.columns = [f"q{round(100 * c):02d}" for c in q.columns]
    q["n"] = late.size()
    q["mean"] = late.mean().round(1)
    q[q.n >= 100].reset_index().to_csv(OUT / "lateness.csv", index=False)
    x = obs.dropna().groupby("station").arr_delay.agg(["size", "mean"]).round(1)
    x[x["size"] >= 60].reset_index().rename(columns={"size": "n"}).to_csv(OUT / "station_lateness.csv", index=False)
    print("stations", len(used), "trains", len(trains), "stops", len(s), "dropped", dict(bad),
          "with observed running days", sum(r[3] not in ("", "none") for r in rows), "| zone-days", (q.n >= 100).sum())
    e = pd.read_csv(next(rs.rglob("IRN_edges.csv")))
    pos = {k: v[1:3] for k, v in st.items()}
    x = [(r.distance, hav(pos[r._1], pos[r.to])) for r in e.itertuples() if r._1 in pos and r.to in pos and r.distance > 5]
    x = np.array([(a, b) for a, b in x if b > 5])
    print("rail distance / straight line, median", np.median(x[:, 0] / x[:, 1]).round(3), "n", len(x))


def hav(a, b):
    lo1, la1, lo2, la2 = map(np.radians, (*a, *b))
    return 12742 * np.arcsin(np.sqrt(np.sin((la2 - la1) / 2) ** 2 + np.cos(la1) * np.cos(la2) * np.sin((lo2 - lo1) / 2) ** 2))


if __name__ == "__main__":
    main(*sys.argv[1:3])
