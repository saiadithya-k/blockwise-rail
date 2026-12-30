"""Compares the analytic delay estimate with the train dispatcher on development seeds 4-6."""
import numpy as np

from blockwise.costs import DelayTable
from blockwise.instance import generate
from blockwise.traffic import Closures, dispatch, nominal_trains

for power in (False, True):
    est, sim = [], []
    for seed in (4, 5, 6):
        inst = generate(seed)
        trains = nominal_trains(inst)
        table = DelayTable(trains, inst.horizon)
        base = dispatch(trains)[1][:, -1]
        w = np.array([t.weight for t in trains])
        rng = np.random.default_rng(seed)
        for _ in range(100):
            start = int(rng.integers(600, 9000))
            line = "DN" if rng.random() < .5 else "UP"
            b = (line, int(rng.integers(11)), start, start + int(rng.integers(45, 200)), power, False)
            est.append(float(table.cost(*b)))
            sim.append(float(((dispatch(trains, Closures.from_blocks([b]))[1][:, -1] - base) * w).sum()))
    print(f"power off={power}: correlation {np.corrcoef(est, sim)[0, 1]:.2f}, "
          f"estimate/simulated {np.sum(est) / np.sum(sim):.2f}")
