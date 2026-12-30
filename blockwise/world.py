"""The hidden simulated world. Planners and ML models must never import this module; only the data
generator, the simulator's scenario sampler and the evaluation do. A test enforces that.
"""
from __future__ import annotations

import numpy as np

# type -> (median ratio of actual to requested minutes, log-sd). Tuned so total overrun lands between
# 5 and 23 % of booked time; WR-BPQ, this corridor, had about 23 % in the UCLA 2026 study, others 1-5 % (A14).
DURATION = {
    "TAMPING": (1.02, .15), "RAIL_RENEWAL": (1.10, .20), "BALLAST_CLEANING": (1.14, .24),
    "WELD_REPAIR": (1.00, .18), "TURNOUT_REPAIR": (1.08, .24), "OHE_INSPECTION": (0.98, .12),
    "INSULATOR_CHANGE": (1.02, .16), "CONTACT_WIRE": (1.10, .22), "POINT_MACHINE": (1.02, .22),
    "TRACK_CIRCUIT": (1.04, .28), "SIGNAL_CABLE": (1.10, .27),
}


def duration_params(f):
    """f: dict of arrays/scalars with the job's observable features. Returns (mu, sigma) of log ratio."""
    med = np.vectorize(lambda t: DURATION[t][0])(f["type"])
    sd = np.vectorize(lambda t: DURATION[t][1])(f["type"])
    exp, age, acc, rain = (np.asarray(f[k], float) for k in ("crew_exp", "machine_age", "access", "rain"))
    mu = np.log(med) - 0.10 * (exp - 0.5) + 0.010 * (age - 6) + 0.10 * acc + 0.14 * rain * (0.4 + acc)
    sigma = sd * (0.8 + 0.5 * (1 - exp) + 0.35 * rain)
    return mu, sigma


def sample_ratio(rng, f, size=None):
    """Actual/requested duration. Lognormal body plus rare breakdowns that add 25-80 %."""
    mu, sigma = duration_params(f)
    shape = np.shape(mu) if size is None else (size, *np.shape(mu))
    r = np.exp(mu + sigma * rng.standard_normal(shape))
    p = 0.02 + 0.004 * np.asarray(f["machine_age"], float)
    return np.where(rng.random(shape) < p, r * rng.uniform(1.25, 1.8, shape), r)


def failure_prob(f):
    """True probability that the asset fails within 14 days if the job is not done (non-linear on purpose)."""
    age, gmt, dsm, defects, prev, rain = (np.asarray(f[k], float) for k in
                                          ("asset_age", "gmt", "days_since", "defects", "prev_failures", "rain"))
    z = (-5.2 + 0.035 * age + 0.012 * gmt + 0.0045 * dsm + 0.42 * defects + 0.35 * prev
         + 1.1 * ((defects >= 3) & (dsm > 180)) + 0.9 * ((age > 25) & (gmt > 45)) + 0.5 * rain)
    return 1 / (1 + np.exp(-z))
