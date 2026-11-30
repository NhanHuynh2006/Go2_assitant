import sys, json, numpy as np, time
sys.path.insert(0, "deploy")
import loc_replay as LR
from loc_core import LidarFrontend
D = LR.load("dyn/real_20261130/s2_test.npz")
legs = LR.leg_msgs(D)
# capture LiDAR results by wrapping the frontend
res = []
orig = LidarFrontend.update
def upd(self, t, p, T):
    r = orig(self, t, p, T); res.append(r); return r
LidarFrontend.update = upd
R = LR.replay(D)
np.savez(sys.argv[1], leg_t=np.array([m[0] for m in legs]), leg_T=np.array([m[1] for m in legs]), leg_v=np.array([m[2] for m in legs]), leg_w=np.array([m[3] for m in legs]),
         lid=np.array([json.dumps(dict(t=r["t"], T=r["T"].tolist(), epoch=r["epoch"], state=r["state"])) for r in res if r["T"] is not None]),
         out_t=R["t"], out_Y=R["Y"])
print(len(legs), len(res), R["Y"][-1])
