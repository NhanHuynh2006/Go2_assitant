import sys, json, numpy as np
sys.path.insert(0, "deploy")
from loc_replay import *
f = sys.argv[1]; V = json.loads(sys.argv[2])
D = load(f)
hist = LegHistory(maxlen=100000)
for t, T, _, _ in leg_msgs(D): hist.add(t, T)
ref = closure_reference(D, hist)
for nm, kw in V.items():
    R = replay(D, **kw)
    s = score(D, R, ref if ref[0] is not None else None)
    k = s.get("kiss", {})
    print(json.dumps(dict(f=D["name"], v=nm, legs=[s["legs"]["err_m"], s["legs"]["err_deg"], s["legs"]["path_m"], s["legs"]["vel_noise"]],
        fused=[s["fused"]["err_m"], s["fused"]["err_deg"], s["fused"]["path_m"], s["fused"]["vel_noise"]],
        kiss=[k.get("err_m"), k.get("err_deg"), k.get("path_m")], ms=s.get("lidar_ms_mean"), p95=s.get("lidar_ms_p95"), res=R["states"], scale=s["status_end"]["scale"], jump=s["max_extra_step_mm"])), flush=True)
