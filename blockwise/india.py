"""All-India view from the real timetable: where is it hardest to find three quiet hours for a block?

For every pair of neighbouring stations and each direction, trains are counted in 15-minute steps over an average day.
`quiet3h` is the number of passenger trains in the quietest daily 3-hour window. Freight is not in public data, so real
sections are busier than shown here.
"""
from __future__ import annotations

import json

import numpy as np
import pandas as pd

from . import corridor as C
from .config import DATA, RESULTS

STEPS, WINDOW = 96, 12      # 15-minute steps per day; 3 hours


def sections() -> pd.DataFrame:
    st, info, stops = C.national()
    count: dict[tuple, np.ndarray] = {}
    for t, (codes, arr, dep) in stops.items():
        w = info.weekdays[t]
        f = 0.0 if w == "none" else w.count("1") / 7 if w else (1.0 if info.type[t] not in C.TYPE_CLASS else .3)
        if not f:
            continue
        for i in range(len(codes) - 1):
            key = codes[i], codes[i + 1]
            if key not in count:
                count[key] = np.zeros(STEPS)
            a, b = int(dep[i] // 15), int(arr[i + 1] // 15)
            for s in range(a, min(b, a + STEPS - 1) + 1):
                count[key][s % STEPS] += f / (min(b, a + STEPS - 1) - a + 1)
    rows = []
    for (a, b), c in count.items():
        if (b, a) in count and a > b:
            continue                         # one row per pair of stations
        both = [c] + ([count[b, a]] if (b, a) in count else [])
        ring = [np.convolve(np.r_[x, x[:WINDOW - 1]], np.ones(WINDOW), "valid") for x in both]
        k = max(range(len(both)), key=lambda i: ring[i].min())       # the harder direction decides
        rows.append((a, b, st["zone"][a], round(C.DETOUR * C.straight_km(st, a, b), 1), round(max(x.sum() for x in both), 1),
                     round(float(ring[k].min()), 2), int(ring[k].argmin()) * 15))
    df = pd.DataFrame(rows, columns=["a", "b", "zone", "km", "trains", "quiet3h", "quiet_from"])
    df["zone"] = df.zone.replace({"NER": "NE", "?": "", "": "Not listed"}).fillna("Not listed")
    return df[(df.km > .3) & (df.km < 80)]


def build() -> dict:
    """results/india.json: network for the map and one summary row per catalogue corridor."""
    st, _, _ = C.national()
    df = sections()
    df.sort_values("quiet3h", ascending=False).to_csv(RESULTS / "india_sections.csv", index=False)
    near = df[df.trains >= 1]
    lon, lat = st.lon.to_dict(), st.lat.to_dict()
    links = [[round(lon[r.a], 2), round(lat[r.a], 2), round(lon[r.b], 2), round(lat[r.b], 2), r.trains, r.quiet3h]
             for r in near.itertuples()]
    cor = []
    south = pd.read_csv(DATA / "southern" / "corridors.csv")
    for cid, group in [*((c, "national") for c in C.catalogue().id), *((c, "southern") for c in south.id)]:
        net = C.get(cid)
        q: list = [x.quiet3h for x in df.itertuples() if x.a in set(net.codes) and x.b in set(net.codes)] or [0]
        cor.append({"id": net.id, "group": group, "name": net.name, "zone": net.zone,
                    "km": round(float(net.km[-1]), 1), "sections": net.n,
                    "trains": round(float(np.mean(list(net.trains_per_day.values()))), 1), "quiet3h": round(float(np.mean(q)), 2),
                    "late": round(net.late_scale * float(C.zone_lateness(net.zone)["mean"].mean()), 1),
                    "path": [[round(x, 3), round(y, 3)] for x, y in net.lonlat]})
    z = df[df.trains >= 10].groupby("zone").agg(sections=("km", "size"), quiet3h=("quiet3h", "mean"),
                                                hard=("quiet3h", lambda x: float((x >= 4).mean())))
    out = {"links": links, "corridors": cor, "zones": z.round(3).reset_index().to_dict("records"),
           "stations": int(len(st)), "source": "datameet/railways timetable (about 2016), running days and lateness September 2024"}
    RESULTS.mkdir(exist_ok=True)
    (RESULTS / "india.json").write_text(json.dumps(out), encoding="utf-8")
    return out
