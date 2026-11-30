import os
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"): os.environ.setdefault(_k, "1")
"""Filter (new, or --orig FILE) on the cached frontend results of one sysid recording, all 6 variants.
  python evalshort.py FILE.npz TAG [--orig deploy_copy/loc_core.py] [--kw '{...}']"""
import sys, json, pickle, importlib.util
sys.path.insert(0, "deploy"); sys.path.insert(0, "dyn/results/loc_20261130")
import numpy as np
import loc_replay as LR, loc_core as LC, filtrep
f, tag = sys.argv[1], sys.argv[2]
core, name = LC, "new"
if "--orig" in sys.argv:
    sp = importlib.util.spec_from_file_location("loc_core_orig", sys.argv[sys.argv.index("--orig") + 1])
    core = importlib.util.module_from_spec(sp); sp.loader.exec_module(core); name = "orig"
kw = json.loads(sys.argv[sys.argv.index("--kw") + 1]) if "--kw" in sys.argv else {}
if "--name" in sys.argv: name = sys.argv[sys.argv.index("--name") + 1]
D = LR.load(f); n = os.path.basename(f)[:-4]
hist = LR.LegHistory(maxlen=100000)
for t, T, _, _ in LR.leg_msgs(D): hist.add(t, T)
ref = LR.closure_reference(D, hist)
for vn in ("base", "drop", "r3", "r5", "r8", "hz15"):
    cf = "dyn/results/loc_20261130/cache/%s_%s_%s.pkl" % (n, tag, vn)
    if not os.path.exists(cf): continue
    cache = pickle.load(open(cf, "rb"))
    R = filtrep.run(D, cache, kw, core=core)
    s = LR.score(D, R, ref if ref[0] is not None else None)
    es = filtrep.extra_step(R); k = s.get("kiss", {})
    print(json.dumps(dict(f=n, v=vn, filt=name, tag=tag, trusted=ref[1].get("trusted"), legs=[s["legs"]["err_m"], s["legs"]["err_deg"], s["legs"]["vel_noise"]],
        fused=[s["fused"]["err_m"], s["fused"]["err_deg"], s["fused"]["vel_noise"]], kiss=[k.get("err_m"), k.get("err_deg")],
        vn_ratio=round(s["fused"]["vel_noise"] / s["legs"]["vel_noise"], 3), step=es, res=R["states"], fe=cache["fe"],
        ms=round(float(np.mean(cache["l_ms"])), 1), scale=s["status_end"]["scale"], fb=s["status_end"]["fallback_s"])), flush=True)
