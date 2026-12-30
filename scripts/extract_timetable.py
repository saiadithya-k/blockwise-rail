"""Cut the Sevagram-Ballarshah corridor out of the public datameet/railways dump.

Source (CC0): https://github.com/datameet/railways  (schedules.json, stations.json, trains.json)
Usage: python scripts/extract_timetable.py /path/to/folder/with/json
Writes data/real/stations.csv and data/real/timetable.csv. The repo already ships both.
"""
import csv
import json
import math
import sys
from collections import defaultdict
from pathlib import Path

OUT = Path(__file__).resolve().parents[1] / "data" / "real"
CODES = "SEGM BPK SNN HGT NGI CKNI WRR MJRI BUX TAE CD BPQ".split()
# Published chainages (km from Ballarshah) used as anchors; others are interpolated along the
# great-circle distance between neighbouring anchors. See docs/ASSUMPTIONS.md A2.
ANCHORS = {"BPQ": 0.0, "CD": 13.7, "BUX": 37.9, "WRR": 60.1, "NGI": 82.4, "HGT": 99.1, "SEGM": 129.6}


def hav(a, b):
    (x1, y1), (x2, y2) = a, b
    p = math.pi / 180
    h = (math.sin((y2 - y1) * p / 2) ** 2
         + math.cos(y1 * p) * math.cos(y2 * p) * math.sin((x2 - x1) * p / 2) ** 2)
    return 12742 * math.asin(math.sqrt(h))


def mins(t):
    h, m, _ = map(int, t.split(":"))
    return h * 60 + m


def main(src):
    src = Path(src)
    st = {f["properties"]["code"]: f for f in json.load(open(src / "stations.json"))["features"]}
    types = {f["properties"]["number"]: f["properties"]["type"]
             for f in json.load(open(src / "trains.json"))["features"]}
    pos = [st[c]["geometry"]["coordinates"][:2] for c in CODES]
    raw = [0.0]
    for a, b in zip(pos, pos[1:]):
        raw.append(raw[-1] + hav(a, b))
    km = []
    for i, c in enumerate(CODES):
        if c in ANCHORS:
            km.append(ANCHORS["SEGM"] - ANCHORS[c])
            continue
        lo = max(j for j in range(i) if CODES[j] in ANCHORS)
        hi = min(j for j in range(i, len(CODES)) if CODES[j] in ANCHORS)
        f = (raw[i] - raw[lo]) / (raw[hi] - raw[lo])
        k0, k1 = (ANCHORS["SEGM"] - ANCHORS[CODES[j]] for j in (lo, hi))
        km.append(k0 + f * (k1 - k0))
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "stations.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["idx", "code", "name", "km", "lon", "lat", "km_source"])
        for i, c in enumerate(CODES):
            w.writerow([i, c, st[c]["properties"]["name"].title(), round(km[i], 1), *pos[i],
                        "published" if c in ANCHORS else "interpolated"])
    by = defaultdict(dict)
    for r in json.load(open(src / "schedules.json")):
        if r["station_code"] in CODES:
            by[r["train_number"]][r["station_code"]] = r
    rows = 0
    with open(OUT / "timetable.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["train", "name", "type", "direction", "seq", "station", "arr_min", "dep_min"])
        for t, v in sorted(by.items()):
            if len(v) != len(CODES) or t.endswith("Slip"):  # slip coaches travel on the parent train
                continue
            a = {c: v[c]["arrival"] if v[c]["arrival"] != "None" else v[c]["departure"] for c in CODES}
            d = {c: v[c]["departure"] if v[c]["departure"] != "None" else v[c]["arrival"] for c in CODES}
            down = (mins(a["BPQ"]) - mins(d["SEGM"])) % 1440 < 720
            order = CODES if down else CODES[::-1]
            prev = mins(d[order[0]])
            for i, c in enumerate(order):  # unwrap past midnight so times only increase
                arr = prev + (mins(a[c]) - prev) % 1440 if i else prev
                dep = arr + (mins(d[c]) - arr) % 1440 if i else prev
                assert dep - prev < 400, (t, c)
                w.writerow([t, " ".join(v[c]["train_name"].split()), types.get(t, "Exp"),
                            "DN" if down else "UP", i, c, arr, dep])
                prev = dep
            rows += 1
    print(f"{rows} trains, {len(CODES)} stations written to {OUT}")


if __name__ == "__main__":
    main(sys.argv[1])
