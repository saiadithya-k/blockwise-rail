"""Choose ready-made corridors in every zone: the busiest stretch, then the next ones that do not overlap it.

A corridor grows from its busiest station pair towards the busiest neighbour until it is 70-110 km long.
Stretches with fewer than 14 passenger trains a day per direction are skipped, because many of those are single line and
this planner assumes a double line (A1).
"""
from collections import Counter, defaultdict
from pathlib import Path

import pandas as pd

from blockwise import corridor as C

PER_ZONE, LOW, HIGH, MIN_TRAINS = 3, 70, 110, 14


def main():
    st, info, stops = C.national()
    flow, nxt = Counter(), defaultdict(Counter)
    for t, (codes, _, _) in stops.items():
        w = info.weekdays[t]
        f = 0 if w == "none" else w.count("1") / 7 if w else (1.0 if info.type[t] not in C.TYPE_CLASS else .3)
        for a, b in zip(codes, codes[1:]):
            flow[a, b] += f
        for a, b, c in zip(codes, codes[1:], codes[2:]):
            nxt[a, b][c] += f
    both = {e: min(n, flow[e[1], e[0]]) for e, n in flow.items()}
    used, rows, count = set(), [], Counter()
    for (a, b), n in sorted(both.items(), key=lambda x: (-x[1], x[0])):
        zone = {"NER": "NE"}.get(st.zone[a], st.zone[a])
        if n < MIN_TRAINS or not zone or count[zone] >= PER_ZONE or a in used or b in used:
            continue
        path, km = [a, b], C.DETOUR * C.straight_km(st, a, b)
        while km < HIGH:
            ends = []
            for x, y, front in ((path[1], path[0], True), (path[-2], path[-1], False)):
                for c, f in nxt[x, y].most_common(3):
                    if c not in used and c not in path and st.zone[c] == st.zone[a]:
                        ends.append((min(f, nxt[c, y][x]), c, y, front))
                        break
            if not ends or max(ends)[0] < MIN_TRAINS:
                break
            _, c, y, front = max(ends)
            path.insert(0, c) if front else path.append(c)
            km += C.DETOUR * C.straight_km(st, c, y)
        if km < LOW:
            continue
        try:
            net = C.get(f"{path[0]}-{path[-1]}")
        except C.RouteError:
            continue
        low = min(net.trains_per_day.get((ln, s), 0) for ln in C.LINES for s in range(net.n))
        if not LOW - 10 <= net.km[-1] <= HIGH + 25 or low < MIN_TRAINS * .7:
            continue
        used |= set(path)
        count[zone] += 1
        rows.append((net.id, f"{net.names[0]} to {net.names[-1]}", zone, net.km[-1], net.n, round(low, 1),
                     round(max(net.trains_per_day.values()), 1), net.late_scale))
    df = pd.DataFrame(rows, columns=["id", "name", "zone", "km", "sections", "min_trains", "max_trains", "late_scale"])
    df = pd.concat([pd.DataFrame([_default()], columns=df.columns), df[df.id != C.DEFAULT]])
    out = Path(C.INDIA) / "corridors.csv"
    df.sort_values(["zone", "id"]).to_csv(out, index=False)
    print(df.sort_values("zone").to_string(), "\n", len(df), "corridors,", df.zone.nunique(), "zones")


def _default():
    net = C.get(C.DEFAULT)
    v = net.trains_per_day.values()
    return (net.id, f"{net.names[0]} to {net.names[-1]}", net.zone, net.km[-1], net.n, round(min(v), 1), round(max(v), 1),
            net.late_scale)


if __name__ == "__main__":
    main()
