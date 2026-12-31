"""Fast analytic estimate of the train delay one block causes, for every possible start time.

For a closure [t, u) every train that would be inside is held to u and the queue then leaves one train per
section occupancy. With prefix sums this is O(1) per (start, duration) pair, so hundreds of thousands of
options can be priced before the optimiser starts. The simulator later measures the true network delay.
"""
from __future__ import annotations

import numpy as np

from .config import CAUTION, CLEAR
from .traffic import dispatch

# Trains win back part of a hold from timetable slack, which this estimate ignores. Ratio simulated/estimated delay,
# measured on development seeds 4-6 only (scripts/calibrate_delay.py), never on test instances.
RECOVERED = 0.76


class SectionFlow:
    """Trains through one section of one line, ordered by time, as prefix sums."""

    def __init__(self, e, x, w, horizon):
        o = np.argsort(e)
        self.e, self.x, w = e[o], np.maximum.accumulate(x[o]) if len(x) else x, w[o]
        self.cw = np.concatenate([[0], np.cumsum(w)])
        self.cwe = np.concatenate([[0], np.cumsum(w * self.e)])
        self.wbar = float(w.mean()) if len(w) else 0.0
        self.occ = float((self.x - self.e).mean()) + CLEAR if len(w) else 0.0
        self.lam = len(w) / max(horizon, 1)
        self.rho = min(0.9, self.lam * self.occ)

    def waiting(self, t, u):
        lo, hi = np.searchsorted(self.x, t, "right"), np.searchsorted(self.e, u, "left")
        hi = np.maximum(lo, hi)
        w = u * (self.cw[hi] - self.cw[lo]) - (self.cwe[hi] - self.cwe[lo])
        return np.maximum(w, 0), hi - lo

    def queue(self, n):
        """Extra delay because n held trains leave one by one and later trains meet the queue."""
        backlog = n * self.occ
        return (self.wbar * self.occ * n * (n - 1) / 2
                + self.wbar * self.lam * backlog ** 2 / (2 * (1 - self.rho)))

    def count(self, t, u):
        return self.cw[np.searchsorted(self.e, u, "left")] - self.cw[np.searchsorted(self.e, t, "left")]


class ZoneFlow:
    """Electric trains through a whole feeding zone. When it is switched off at t, a train is held once, at the first
    zone section it could not clear by t. Trains keep their order inside a zone in this estimate."""

    def __init__(self, e, x, w):
        o = np.argsort(e[:, 0]) if len(w) else np.arange(0)
        w = w[o]
        self.e = np.maximum.accumulate(e[o], axis=0) if len(w) else e
        self.x = np.maximum.accumulate(x[o], axis=0) if len(w) else x
        self.cw = np.concatenate([[0], np.cumsum(w)])
        self.cwe = np.vstack([np.zeros(e.shape[1]), np.cumsum(w[:, None] * self.e, axis=0)])

    def hold(self, t, u) -> tuple[np.ndarray, np.ndarray]:
        """Returns (weighted waiting minutes, number of trains held)."""
        wait, n, prev = np.asarray(0.0), np.asarray(0), None
        for k in range(self.e.shape[1]):
            lo = np.searchsorted(self.x[:, k], t, "right")
            hi = np.searchsorted(self.e[:, k], u, "left")
            if prev is not None:
                hi = np.minimum(hi, prev)          # later trains are already held at an earlier section
            hi = np.maximum(lo, hi)
            wait = wait + np.maximum(u * (self.cw[hi] - self.cw[lo]) - (self.cwe[hi, k] - self.cwe[lo, k]), 0)
            n = n + hi - lo
            prev = lo
        return wait, n


def _fill(e, x) -> tuple[np.ndarray, np.ndarray]:
    """Trains that join or leave inside a feeding zone get zero-length visits there, so arrays stay sorted."""
    e, x = e.copy(), x.copy()
    for k in range(1, e.shape[1]):               # after leaving: no longer present
        gone = np.isnan(e[:, k])
        e[gone, k] = x[gone, k] = x[gone, k - 1]
    for k in range(e.shape[1] - 2, -1, -1):      # before joining: not present yet
        early = np.isnan(e[:, k])
        e[early, k] = x[early, k] = e[early, k + 1]
    return e, x


class DelayTable:
    """Delay cost of blocks for one traffic scenario."""

    def __init__(self, net, trains, horizon, base=None):
        entry, exit_ = base if base is not None else dispatch(net, trains)
        self.power_zone = net.power_zone
        w = np.array([t.weight for t in trains])
        el = np.array([t.electric for t in trains])
        dn = np.array([t.line == "DN" for t in trains])
        self.flow, self.diesel, self.zone = {}, {}, {}
        for line, mask in (("DN", dn), ("UP", ~dn)):
            order = list(net.order(line))
            for k, s in enumerate(order):
                here = mask & ~np.isnan(entry[:, k])
                self.flow[line, s] = SectionFlow(entry[here, k], exit_[here, k], w[here], horizon)
                m = here & ~el
                self.diesel[line, s] = SectionFlow(entry[m, k], exit_[m, k], w[m], horizon)
            for z in set(net.power_zone):
                ks = [k for k, s in enumerate(order) if net.power_zone[s] == z]
                m = mask & el & ~np.isnan(entry[:, ks]).all(axis=1)
                self.zone[line, z] = ZoneFlow(*_fill(entry[m][:, ks], exit_[m][:, ks]), w[m])

    def cost(self, line, sec, t, u, power, disc):
        """Weighted delay minutes for closure [t, u). t and u may be arrays."""
        t, u = np.asarray(t, float), np.asarray(u, float)
        f = self.flow[line, sec]
        if power:
            wait, n = self.zone[line, self.power_zone[sec]].hold(t, u)
            wait2, n2 = self.diesel[line, sec].waiting(t, u)
            c = wait + wait2 + f.queue(n + n2)
        else:
            wait, n = f.waiting(t, u)
            c = wait + f.queue(n)
        if disc:
            c = c + CAUTION * self.flow["UP" if line == "DN" else "DN", sec].count(t, u)
        return RECOVERED * c
