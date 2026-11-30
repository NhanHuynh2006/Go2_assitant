"""Cache LidarFrontend results of one replay (they do not depend on the filter), so filter variants can be
replayed in seconds:  python fecache.py FILE.npz OUT.pkl '{"window":0.5,"fe_kw":{"threads":1}}'"""
import sys, json, pickle
sys.path.insert(0, "deploy")
import loc_replay as LR
from loc_core import LidarFrontend
f, out = sys.argv[1], sys.argv[2]
kw = json.loads(sys.argv[3]) if len(sys.argv) > 3 else {}
res = []
orig = LidarFrontend.update
def upd(self, t, p, T):
    r = orig(self, t, p, T); res.append(r); return r
LidarFrontend.update = upd
D = LR.load(f)
R = LR.replay(D, **kw)
pickle.dump(dict(kw=kw, res=res, l_ms=R["l_ms"], fe=R["fe"].stats), open(out, "wb"))
print(out, len(res), R["fe"].stats, "lidar ms mean %.1f" % R["l_ms"].mean())
