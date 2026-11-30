import os
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"): os.environ.setdefault(_k, "1")
import sys, json, math, pickle
import numpy as np
sys.path.insert(0, "deploy"); sys.path.insert(0, "dyn/results/loc_20261130")
import loc_replay as LR, loc_core as LC, filtrep
D = LR.load(sys.argv[1]); cache = pickle.load(open(sys.argv[2], "rb")); kw = json.loads(sys.argv[3]); thr = float(sys.argv[4])
t0 = D["odom"][0, 0]; o = D["odom"]
res = cache["res"]; idx = {id(r): i for i, r in enumerate(res)}
orig = LC.FusionFilter.on_lidar
def onl(self, r):
    X0 = None if self.X is None else self.X.copy(); acc0 = self.acc_t; s = orig(self, r)
    if s in ("used", "gated"):
        d = math.degrees(self.last_dl[2])
        if s == "gated" or abs(d) > thr or float(np.hypot(*self.last_dl[:2])) > float(sys.argv[5]):
            i = idx[id(r)]
            prev = [res[j]["state"][0] for j in range(max(0, i - 8), i)]
            m = (o[:, 0] - t0 > r["t"] - t0 - 0.5) & (o[:, 0] - t0 < r["t"] - t0)
            print("%s %7.2f %-6s %-8s dyaw %6.2f dxy %.3f age %.2f dev_deg %.2f info %s/%s prev %s wz %.2f..%.2f v %.2f" % (r["epoch"], r["t"] - t0, s, r["state"], d, float(np.hypot(*self.last_dl[:2])), r["t"] - (acc0 or r["t"]), r["dev_deg"], r.get("info_xy"), r.get("info_yaw"), "".join(prev), o[m, 15].min() if m.any() else 0, o[m, 15].max() if m.any() else 0, np.hypot(o[m, 10], o[m, 11]).max() if m.any() else 0))
    return s
LC.FusionFilter.on_lidar = onl
filtrep.run(D, cache, kw)
