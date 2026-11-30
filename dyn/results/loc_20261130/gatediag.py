import os
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"): os.environ.setdefault(_k, "1")
import sys, json, math, pickle
import numpy as np
sys.path.insert(0, "deploy"); sys.path.insert(0, "dyn/results/loc_20261130")
import loc_replay as LR, loc_core as LC, filtrep
D = LR.load(sys.argv[1]); cache = pickle.load(open(sys.argv[2], "rb")); kw = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
t0 = D["odom"][0, 0]
o = D["odom"]; g = np.diff(o[:, 0]); print("odom gaps > 0.1 s:", [(round(o[i, 0] - t0, 1), round(g[i], 2)) for i in np.where(g > 0.1)[0]][:40])
log = []
orig = LC.FusionFilter.on_lidar
def onl(self, r):
    X0 = None if self.X is None else self.X.copy(); s = orig(self, r)
    if s in ("gated", "anchor") or (s == "used" and X0 is not None and abs(math.degrees(LC.wrap(self.X[2] - X0[2]))) > 3):
        log.append((round(r["t"] - t0, 2), s, r["state"], r["epoch"], None if X0 is None else [round(float(v), 3) for v in (self.X - X0)[:2]] + [round(math.degrees(LC.wrap(self.X[2] - X0[2])), 2)], self.stats["reanchors"]))
    return s
LC.FusionFilter.on_lidar = onl
R = filtrep.run(D, cache, kw)
for l in log: print(l)
