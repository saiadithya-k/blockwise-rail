"""Guards against missing and impossible sensor values before they reach the models.

A bad value is replaced by a typical one and reported, never silently used. Jobs with several bad values are treated
cautiously: their duration forecast is widened (see Beliefs), because the planner knows less about them.
"""
from __future__ import annotations

import math
from dataclasses import replace

from .instance import Job

# feature -> (lowest, highest, typical) plausible value. Typical = median of the training history.
RANGES = {"asset_age": (0, 80, 15.4), "gmt": (0, 120, 42), "days_since": (0, 1500, 214), "defects": (0, 15, 1),
          "prev_failures": (0, 12, 0), "rain": (0, 1, 0), "crew_exp": (0, 1, .58), "machine_age": (0, 40, 7),
          "access": (0, 1, .31)}


def clean(jobs: list[Job]) -> tuple[list[Job], dict[str, list[str]]]:
    """Returns (repaired jobs, {job id: features that were replaced})."""
    out, bad = [], {}
    for j in jobs:
        f, issues = dict(j.features), []
        for k, (lo, hi, typical) in RANGES.items():
            v = f.get(k)
            ok = isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v) and lo <= v <= hi
            if not ok:
                f[k] = 0.0 if k == "machine_age" and j.machine is None else float(typical)
                issues.append(k)
        out.append(replace(j, features=f) if issues else j)
        if issues:
            bad[j.id] = issues
    return out, bad
