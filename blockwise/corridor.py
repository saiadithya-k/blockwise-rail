"""Corridor geometry and the public passenger timetable (real data, 2016-era snapshot)."""
from __future__ import annotations

from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from .config import CLASS_WEIGHT, DATA, POWER_ZONE

TYPE_CLASS = {"Raj": "PREMIUM", "Drnt": "PREMIUM", "SKr": "SUPERFAST", "SF": "SUPERFAST", "GR": "SUPERFAST",
              "Exp": "EXPRESS", "Pass": "PASSENGER"}


@dataclass(frozen=True)
class Path:
    """One timetable train in travel order. arr/dep are minutes from its day's midnight."""
    train: str
    name: str
    cls: str
    line: str                    # 'DN' (Sevagram -> Ballarshah) or 'UP'
    arr: tuple
    dep: tuple


@lru_cache(maxsize=1)
def stations() -> pd.DataFrame:
    return pd.read_csv(DATA / "real" / "stations.csv")


@lru_cache(maxsize=1)
def section_km() -> np.ndarray:
    return np.diff(stations().km.to_numpy())


N_SEC = len(POWER_ZONE)


def section_name(s: int) -> str:
    c = stations().code
    return f"{c[s]}-{c[s + 1]}"


def section_order(line: str) -> range:
    """Block sections in the order a train on this line meets them."""
    return range(N_SEC) if line == "DN" else range(N_SEC - 1, -1, -1)


@lru_cache(maxsize=1)
def timetable() -> tuple[Path, ...]:
    df = pd.read_csv(DATA / "real" / "timetable.csv", dtype={"train": str}).sort_values(["train", "seq"])
    return tuple(Path(t, g.name.iloc[0], TYPE_CLASS.get(g.type.iloc[0], "EXPRESS"), g.direction.iloc[0],
                      tuple(int(x) for x in g.arr_min), tuple(int(x) for x in g.dep_min))
                 for t, g in df.groupby("train", sort=True))


@lru_cache(maxsize=1)
def path_groups() -> tuple[tuple[Path, ...], ...]:
    """Trains sharing (almost) one path. The source has no running days, so trains in one group are
    assumed to run on different weekdays (A3)."""
    groups: list[list[Path]] = []
    for p in sorted(timetable(), key=lambda p: (p.line, p.dep[0], p.train)):
        if groups and groups[-1][0].line == p.line and p.dep[0] - groups[-1][0].dep[0] <= 12:
            groups[-1].append(p)
        else:
            groups.append([p])
    return tuple(tuple(g) for g in groups)


def travel_min(s1: int, s2: int) -> int:
    """Road travel between work sites incl. packing up: 20 min + 40 km/h between section midpoints (A13)."""
    if s1 == s2:
        return 15
    km = stations().km.to_numpy()
    mid = (km[:-1] + km[1:]) / 2
    return int(20 + abs(mid[s1] - mid[s2]) / 40 * 60)


def weight(cls: str) -> float:
    return CLASS_WEIGHT[cls]
