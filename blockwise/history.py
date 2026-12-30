"""SIMULATED maintenance history used to train the two ML models.

Seeds here never overlap with planning instances, so the models are always tested on unseen work.
"""
from __future__ import annotations

import numpy as np
import pandas as pd

from . import world
from .config import JOB_TYPES
from .instance import asset_features

RISK_FEATURES = ["asset_age", "gmt", "days_since", "defects", "prev_failures", "rain"]


def risk_history(n_assets: int = 4000, visits: int = 5, seed: int = 90001) -> pd.DataFrame:
    """One row per asset inspection; label = failed within 14 days if left alone."""
    rng = np.random.default_rng(seed)
    n = n_assets * visits
    f = asset_features(rng, n, (rng.random(n) < 0.35).astype(float))
    df = pd.DataFrame(f)
    df["asset_id"] = np.repeat(np.arange(n_assets), visits)
    for c in ("asset_age", "gmt"):       # stable properties of the asset
        df[c] = df.groupby("asset_id")[c].transform("first")
    df["true_p"] = world.failure_prob(df)
    df["failed"] = (rng.random(n) < df.true_p).astype(int)
    return df


def duration_history(n: int = 12000, seed: int = 90002) -> pd.DataFrame:
    """One row per completed block job, oldest first."""
    rng = np.random.default_rng(seed)
    f = asset_features(rng, n, (rng.random(n) < 0.35).astype(float))
    types = list(JOB_TYPES)
    share = np.array([JOB_TYPES[t].share for t in types])
    df = pd.DataFrame(f)
    df["type"] = rng.choice(types, n, p=share / share.sum())
    df["requested"] = [5 * round(rng.integers(*JOB_TYPES[t].nominal) / 5) for t in df.type]
    df.loc[df.type.map(lambda t: JOB_TYPES[t].machine is None), "machine_age"] = 0.0
    df["ratio"] = world.sample_ratio(rng, df)
    df["order"] = np.arange(n)
    return df
