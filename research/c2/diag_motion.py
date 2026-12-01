"""Kieu chuyen dong trong 3 s cuoi truoc va nguoi (vet C2_TRACE): lui, ngang chạm tran vy, quay, tien; so C1 va B1."""
import glob, json, math, sys, os
import numpy as np
from collections import defaultdict
R = defaultdict(list)
for fn in glob.glob(sys.argv[1] + "/*.json"):
    J = json.load(open(fn)); b = os.path.basename(fn)
    cfg = "C1" if "_p3P" in b else ("B1" if "_mppi" in b else b.split("_", 2)[2][:20])
    if not J["row"]["why"].startswith("va nguoi"):
        continue
    tr = J["trace"]; tc = tr[-1]["t"]
    L = [e for e in tr if tc - e["t"] <= 3.0]
    u = np.array([e["u"] for e in L]); v = np.array([e["v"] for e in L])
    vcap = float(sys.argv[2]) if len(sys.argv) > 2 else 0.3
    R[cfg].append(dict(back=np.mean(u[:, 0] < -0.05), fwd=np.mean(u[:, 0] > 0.15), latcap=np.mean(np.abs(u[:, 1]) > vcap - 0.03),
                       turn=np.mean(np.abs(u[:, 2]) > 0.3), sp=np.mean(np.hypot(v[:, 0], v[:, 1])), vx=np.mean(u[:, 0])))
for c, L in R.items():
    print(c, len(L), {k: round(float(np.mean([a[k] for a in L])), 2) for k in L[0]})
