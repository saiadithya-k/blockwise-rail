"""Compares the analytic delay estimate with the train dispatcher on development data (three corridors, real lateness)."""
import numpy as np

from blockwise.costs import DelayTable
from blockwise.instance import generate
from blockwise.traffic import Closures, arrival, dispatch, sample_traffic

for power in (False, True):
    est, sim = [], []
    for seed, cid in ((4, "SEGM-BPQ"), (5, "GHY-NBQ"), (6, "NDLS-MTJ")):
        inst = generate(seed, corridor=cid)
        net, rng = inst.net, np.random.default_rng(seed)
        trains = sample_traffic(rng, inst)
        entry, exit_ = dispatch(net, trains)
        table = DelayTable(net, trains, inst.horizon, (entry, exit_))
        w = np.array([t.weight for t in trains])
        for _ in range(100):
            start = int(rng.integers(600, 9000))
            b = ("DN" if rng.random() < .5 else "UP", int(rng.integers(net.n)), start, start + int(rng.integers(45, 200)),
                 power, False)
            est.append(float(table.cost(*b)))
            _, x = dispatch(net, trains, Closures.from_blocks([b], net.power_zone))
            sim.append(float(((arrival(trains, x) - arrival(trains, exit_)) * w).sum()))
    print(f"power off={power}: correlation {np.corrcoef(est, sim)[0, 1]:.2f}, estimate/simulated {np.sum(est) / np.sum(sim):.2f}")
