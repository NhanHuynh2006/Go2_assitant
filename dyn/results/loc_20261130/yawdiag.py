import sys, json, math, numpy as np
sys.path.insert(0, "deploy")
import loc_replay as LR
from loc_core import LidarFrontend, wrap, se2, se2_between
D = LR.load("dyn/real_20261130/loop_sdk.npz")
kw = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
rec = []
orig = LidarFrontend.update
def upd(self, t, p, T):
    r = orig(self, t, p, T); rec.append((t, r["state"], r["dev_deg"], r["dev_m"], r.get("info_xy"), r["epoch"], len(p))); return r
LidarFrontend.update = upd
R = LR.replay(D, **kw)
t, Y, L = R["t"], R["Y"], R["leg"]; t0 = D["odom"][0, 0]
off = np.degrees(np.unwrap(Y[:, 2]) - np.unwrap(L[:, 2]))
o = D["odom"]
for tb in range(60, 474, 6):
    m = (t - t0 >= tb) & (t - t0 < tb + 6)
    if not m.any(): continue
    rr = [r for r in rec if tb <= r[0] - t0 < tb + 6]
    mo = (o[:, 0] - t0 >= tb) & (o[:, 0] - t0 < tb + 6)
    st = {}
    for r in rr: st[r[1]] = st.get(r[1], 0) + 1
    print("%3d s fused-legs yaw %7.2f deg (d %+.2f) | v %.2f wz %.2f | dev_deg med %.2f max %.2f | %s ep %s" % (tb, off[m][-1], off[m][-1] - off[m][0], np.hypot(o[mo,10], o[mo,11]).max() if mo.any() else 0, np.abs(o[mo,15]).max() if mo.any() else 0, np.median([r[2] for r in rr]) if rr else 0, max([r[2] for r in rr]) if rr else 0, st, sorted(set(r[5] for r in rr))))
