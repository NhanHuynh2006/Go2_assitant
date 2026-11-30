import sys, json, numpy as np
sys.path.insert(0, "deploy")
import loc_replay as LR
D = LR.load("dyn/real_20261130/loop_sdk.npz")
legs = LR.LegHistory(maxlen=200000)
for t, T, _, _ in LR.leg_msgs(D): legs.add(t, T)
t0 = D["odom"][0, 0]
print("start window", [round(x - t0, 1) for x in LR.start_window(D)])
kw = json.loads(sys.argv[1]) if len(sys.argv) > 1 else {}
R = LR.replay(D, **kw)
rows = LR.score_checkpoints(D, R, legs)
for r in rows:
    print({k: r.get(k) for k in ("t", "moved_m", "residual_m", "inliers", "rivals", "ref", "trusted", "legs", "kiss", "fused")})
tr = [r for r in rows if r.get("trusted")]
for nm in ("legs", "kiss", "fused"):
    v = [r[nm] for r in tr if nm in r]
    if v:
        v = np.array(v); print(nm, "trusted n=%d  mean %.3f m  max %.3f m  mean|yaw| %.2f  max %.2f" % (len(v), v[:,0].mean(), v[:,0].max(), np.abs(v[:,1]).mean(), np.abs(v[:,1]).max()))
s = LR.score(D, R, None)
print({k: s[k] for k in ("max_extra_step_mm", "lidar_ms_mean", "lidar_ms_p95", "lidar_results")}, "path legs/fused/kiss", s["legs"]["path_m"], s["fused"]["path_m"], s.get("kiss", {}).get("path_m"), "scale", s["status_end"]["scale"])
