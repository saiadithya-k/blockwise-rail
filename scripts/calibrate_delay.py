import numpy as np
from blockwise.instance import generate
from blockwise.traffic import *
from blockwise.costs import DelayTable
# Compares the analytic delay estimate with the dispatcher on development seeds.
for pw in (False,True):
  est,sim=[],[]
  for seed in (4,5,6):
    inst=generate(seed);tr=nominal_trains(inst);T=DelayTable(tr,inst.horizon);base=dispatch(tr)[1][:,-1];w=np.array([t.weight for t in tr]);rng=np.random.default_rng(seed)
    for _ in range(100):
        s=int(rng.integers(600,9000));b=("DN" if rng.random()<.5 else "UP",int(rng.integers(11)),s,s+int(rng.integers(45,200)),pw,False)
        est.append(float(T.cost(*b)));sim.append(float(((dispatch(tr,Closures.from_blocks([b]))[1][:,-1]-base)*w).sum()))
  print(pw,np.corrcoef(est,sim)[0,1],np.mean(est),np.mean(sim))
