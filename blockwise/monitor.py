"""Watches the forecasts after work is done. Real operation would feed it finished blocks; here the data is simulated.

A forecast quantile promises a share: about 80 % of jobs should finish within their P80. If the share seen lately lies
clearly outside that promise, the model is out of date and the reliability calibration must be repeated.
"""
from __future__ import annotations

import json
from pathlib import Path

from .config import ROOT

FILE = ROOT / "state" / "actuals.jsonl"


def wilson(k: int, n: int, z: float = 1.96) -> tuple[float, float]:
    if n == 0:
        return 0.0, 1.0
    p, d = k / n, 1 + z * z / n
    m, h = (p + z * z / (2 * n)) / d, z * ((p * (1 - p) + z * z / (4 * n)) / n) ** .5 / d
    return m - h, m + h


def record(job: str, p50: float, p80: float, actual: float, file: Path | None = None) -> None:
    file = file or FILE
    file.parent.mkdir(exist_ok=True)
    with open(file, "a", encoding="utf-8") as f:
        f.write(json.dumps({"job": job, "p50": p50, "p80": p80, "actual": actual}) + "\n")


def coverage(file: Path | None = None, last: int = 200) -> dict:
    file = file or FILE
    rows = [json.loads(x) for x in file.read_text(encoding="utf-8").splitlines()][-last:] if file.exists() else []
    out: dict = {"jobs": len(rows), "status": "waiting for at least 30 finished jobs" if len(rows) < 30 else "ok"}
    for name, promised in (("p50", .5), ("p80", .8)):
        k = sum(r["actual"] <= r[name] for r in rows)
        lo, hi = wilson(k, len(rows))
        out[name] = {"promised": promised, "seen": k / len(rows) if rows else None, "low": lo, "high": hi}
        if len(rows) >= 30 and not lo <= promised <= hi:
            out["status"] = "forecast out of date: retrain the duration model and repeat the reliability calibration"
    return out
