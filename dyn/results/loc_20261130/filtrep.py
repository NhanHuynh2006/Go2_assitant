import os
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"): os.environ.setdefault(_k, "1")
"""Filter-only replay on cached LidarFrontend results (fecache.py): identical event order to loc_replay.replay.
  python filtrep.py FILE.npz CACHE.pkl '{"variant": {filter kwargs}, ...}' [--cp] [--yaw gyro] [--drop a,b]
Prints closure (short recordings) or checkpoint (loop) errors, velocity noise, extra 60 Hz step (gaps excluded)."""
import sys, json, math, pickle, heapq, time
import numpy as np
sys.path.insert(0, "deploy")
import loc_replay as LR
import loc_core as LC

def perturb_yaw(legs_in, k):
    """Stress test: the legs' yaw increments x k (e.g. 1.05 = 5 % heading-rate error, slipping feet); positions are
    re-integrated with the perturbed heading. Only the filter sees this (the cached frontend used the true legs)."""
    out, g_prev, h = [], None, None
    for t, T, v, wz in legs_in:
        g = LC.se2(T)
        if g_prev is None:
            h = g.copy()
        else:
            d = LC.se2_between(g_prev, g); d[2] *= k
            h = LC.se2_compose(h, d)
        g_prev = g
        T2 = T.copy(); T2[:3, :3] = LC.rot_z(h[2] - g[2]) @ T[:3, :3]; T2[0, 3], T2[1, 3] = h[0], h[1]
        out.append((t, T2, v, wz * k))
    return out

def run(D, cache, filt_kw, lat=0.06, drop=None, core=LC, legyaw=None):
    legs_in = LR.leg_msgs(D)
    if legyaw:
        legs_in = perturb_yaw(legs_in, legyaw)
    ev = [(m[0], 1, i, "leg") for i, m in enumerate(legs_in)]
    ev += [(r[0], 0, i, "gyro") for i, r in enumerate(D["sport"]) if r[0] <= D["t_end"]]
    ev += [(r[0], 0, i, "cmd") for i, r in enumerate(D["cmd"])]
    t00 = legs_in[0][0]
    for i, r in enumerate(cache["res"]):
        if drop and drop[0] <= r["t"] - t00 < drop[0] + drop[1]:
            continue
        ev.append((r["t"] + lat, 0.5, i, "lid"))
    ev.sort(key=lambda e: (e[0], e[1], e[2]))
    F = core.FusionFilter(**filt_kw)
    out_t, out_Y, out_leg, fms, states, X = [], [], [], [], {}, []
    for t, _, i, kind in ev:
        if kind == "leg":
            tt, T, v, wz = legs_in[i]
            c0 = time.perf_counter()
            x, y, z, R, vb = F.on_leg(tt, T, v, wz)
            fms.append(1e3 * (time.perf_counter() - c0))
            out_t.append(tt); out_Y.append((x, y, math.atan2(R[1, 0], R[0, 0]))); out_leg.append(LC.se2(T))
        elif kind == "gyro":
            F.on_gyro(t, D["sport"][i, 16])
        elif kind == "cmd":
            r = D["cmd"][i]; F.on_cmd(t, r[1], r[2], r[3])
        else:
            s = F.on_lidar(cache["res"][i]); states[s] = states.get(s, 0) + 1
    lid = [(r["t"], LC.se2(r["T"]), r["state"], r["epoch"]) for r in cache["res"] if r["T"] is not None]
    return dict(t=np.array(out_t), Y=np.array(out_Y), leg=np.array(out_leg), lid=lid, f_ms=np.array(fms),
                l_ms=cache["l_ms"], filt=F, fe=None, states=states)

def extra_step(R):
    t, Y, L = R["t"], R["Y"], R["leg"]
    dt = np.diff(t)
    dY = np.hypot(np.diff(Y[:, 0]), np.diff(Y[:, 1])); dL = np.hypot(np.diff(L[:, 0]), np.diff(L[:, 1])) * R["filt"].scale.k
    m = dt < 0.05
    e = np.abs(dY - dL)[m]
    dyaw = np.degrees(np.abs(np.abs(LC.np.vectorize(LC.wrap)(np.diff(Y[:, 2]))) - np.abs(np.vectorize(LC.wrap)(np.diff(L[:, 2])))))[m]
    return round(1e3 * e.max(), 2), round(1e3 * np.percentile(e, 99.9), 2), round(dyaw.max(), 2)

if __name__ == "__main__":
    f, cf, V = sys.argv[1], sys.argv[2], json.loads(sys.argv[3])
    cp = "--cp" in sys.argv
    drop = None
    if "--drop" in sys.argv:
        drop = [float(x) for x in sys.argv[sys.argv.index("--drop") + 1].split(",")]
    core = LC
    if "--orig" in sys.argv:
        import importlib.util
        sp = importlib.util.spec_from_file_location("loc_core_orig", sys.argv[sys.argv.index("--orig") + 1])
        core = importlib.util.module_from_spec(sp); sp.loader.exec_module(core)
    D = LR.load(f); cache = pickle.load(open(cf, "rb"))
    hist = LR.LegHistory(maxlen=200000)
    for t, T, _, _ in LR.leg_msgs(D): hist.add(t, T)
    ref = None if cp else LR.closure_reference(D, hist)
    for nm, kw in V.items():
        R = run(D, cache, kw, drop=drop, core=core, legyaw=float(sys.argv[sys.argv.index("--legyaw") + 1]) if "--legyaw" in sys.argv else None)
        s = LR.score(D, R, None if cp or ref[0] is None else ref)
        es = extra_step(R)
        row = dict(f=D["name"], v=nm, legs_vn=s["legs"]["vel_noise"], fused_vn=s["fused"]["vel_noise"], vn_ratio=round(s["fused"]["vel_noise"] / s["legs"]["vel_noise"], 3),
                   step_max_mm=es[0], step_p999_mm=es[1], yawstep_max_deg=es[2], res=R["states"],
                   st={k: R["filt"].status(R["t"][-1]).get(k) for k in ("scale", "reanchors", "max_jump_m", "max_jump_deg", "fallback_s", "lidar_used")})
        if cp:
            rows = LR.score_checkpoints(D, R, hist)
            tr = [r for r in rows if r.get("trusted")]
            for k in ("legs", "kiss", "fused"):
                v = np.array([r[k] for r in tr if r.get(k) is not None])
                if len(v):
                    row[k] = [len(v), round(v[:, 0].mean(), 3), round(v[:, 0].max(), 3), round(np.abs(v[:, 1]).mean(), 2), round(np.abs(v[:, 1]).max(), 2)]
            fk = [(r["fused"][0] - r["kiss"][0], abs(r["fused"][1]) - abs(r["kiss"][1])) for r in tr if r.get("kiss") is not None]
            if fk:
                row["fused_minus_kiss_max"] = [round(max(abs(a) for a, _ in fk), 3), round(max(b for _, b in fk), 2)]
            row["cp"] = [(r["t"], r.get("fused")) for r in tr]
        else:
            for k in ("legs", "kiss", "fused"):
                if k in s and "err_m" in s[k]:
                    row[k] = [s[k]["err_m"], s[k]["err_deg"], s[k]["path_m"]]
        print(json.dumps(row), flush=True)
