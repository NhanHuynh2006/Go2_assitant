import os
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"): os.environ.setdefault(_k, "1")
import sys, json, math, pickle
import numpy as np
sys.path.insert(0, "deploy"); sys.path.insert(0, "dyn/results/loc_20261130")
import loc_replay as LR, loc_core as LC, filtrep
D = LR.load(sys.argv[1]); cache = pickle.load(open(sys.argv[2], "rb")); V = json.loads(sys.argv[3])
for nm, kw in V.items():
    J = []
    orig = LC.FusionFilter.on_lidar
    def onl(self, r):
        X0 = None if self.X is None else self.X.copy(); s = orig(self, r)
        if s == "used": J.append(((self.X - X0)[0], (self.X - X0)[1], math.degrees(LC.wrap(self.X[2] - X0[2]))))
        return s
    LC.FusionFilter.on_lidar = onl
    R = filtrep.run(D, cache, kw)
    LC.FusionFilter.on_lidar = orig
    J = np.array(J); xy = np.hypot(J[:, 0], J[:, 1]); y = np.abs(J[:, 2])
    print(nm, "n", len(J), "xy rms %.4f p99 %.3f max %.3f | yaw rms %.2f p99 %.2f max %.2f" % (np.sqrt((xy**2).mean()), np.percentile(xy, 99), xy.max(), np.sqrt((y**2).mean()), np.percentile(y, 99), y.max()), R["states"], flush=True)
