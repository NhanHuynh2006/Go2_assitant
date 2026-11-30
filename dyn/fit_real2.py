#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
fit_real2.py - mo hinh dong hoc Go2 THAT (SportClient.Move) GOP moi giai doan 1-3 (agent DYN, 30/11/2026).
fit_real.py giu nguyen (tuong thich nguoc); tep nay dung lai Run/summ cua no.

Mo hinh (moi truc i, lenh u tre d giay):
  v_ss = smap(u)   (dang tinh, xem FORMS)
  dv/dt = clip((v_ss - v)/tau_i, +-a_i)
Dang tinh (FORMS):
  lin      v = g*u                       (g_x tien/lui rieng: gxf / gxb)
  axis     v = g*u*clip((|u_i|-t_i)/r_i, 0, 1)            vung chet RIENG tung truc (t_x tien/lui rieng)
  gate     v = g*u*clip((n-n0)/nr, 0, 1), n = |(ux/.5, uy/.5, uw/1)|   cong dang buoc chung, chuan CO DINH (deadband_real.py)
  wgate    v = g*u*clip((n-1)/r, 0, 1),  n = |(ux/t_x, uy/t_y, uw/t_w)|  cong chung, NGUONG RIENG tung truc
  wgate_ao wgate, roi tru do lech rieng truc: g*sign(u)*max(|u|-o_i, 0)
  wgate_ro wgate, roi co do lech "huong kinh": x (1 - 1/m)+, m = |(ux/o_x, uy/o_y, uw/o_w)|
           (lenh 1 truc: v = g(u - o); lenh nhieu truc: do lech teo lai -> khop "lenh ghep di qua cong")
Chon bang kiem cheo (4 khoi thoi gian moi tep fit; phu: bo tung tep), BAO so tren tap test.

  python dyn/fit_real2.py static <npz...> [--scale 1.215]
  python dyn/fit_real2.py dyn --fit A.npz B.npz --test C.npz --scale 1.215 --jobs 10 --boot 100 --out dyn/results/fit2.json
  (tep:t_cut  -> cat ban ghi o thoi diem t_cut (dong ho lenh), vd s2_db.npz:1108.0 truoc luc nguoi gianh remote)
"""
import os
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")
import argparse
import json
import math
import sys
import time

import numpy as np
from scipy.optimize import least_squares
from scipy.signal import sosfiltfilt

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fit_real as FR                     # noqa: E402
from deadband_real import segments        # noqa: E402
from go2_real import smap                   # noqa: E402  (dang tinh dung chung voi regime go2real)

H, SOS, W = FR.H, FR.SOS, FR.W
#            lo     x0     hi
PAR = dict(gxf=(.4, 1.0, 1.6), gxb=(.3, .85, 1.6), gy=(.3, .9, 1.6), gw=(.3, .9, 1.6),
           txf=(.02, .17, .45), txb=(.02, .15, .45), ty=(.02, .2, .45), tw=(.05, .3, .8),
           r=(.01, .4, 6.0), rx=(.01, .06, .5), ry=(.01, .1, .5), rw=(.01, .3, 1.0),
           n0=(0., .25, 1.0), nr=(.02, .3, 1.5),
           oxf=(.001, .02, .3), oxb=(.001, .08, .3), oy=(.001, .08, .3), ow=(.001, .12, .5),
           taux=(.01, .25, 1.2), tauy=(.01, .25, 1.2), tauw=(.01, .2, 1.2), d=(0., .1, .45),
           ax=(.3, 3., 12.), ay=(.3, 3., 12.), aw=(.5, 6., 30.))
DEFV = dict(gxf=1., gxb=1., gy=1., gw=1., taux=1e-3, tauy=1e-3, tauw=1e-3, d=0., ax=1e6, ay=1e6, aw=1e6)
GAIN = ["gxf", "gxb", "gy", "gw"]
FORMS = {"lin": GAIN, "axis": GAIN + ["txf", "txb", "ty", "tw", "rx", "ry", "rw"], "gate": GAIN + ["n0", "nr"],
         "wgate": GAIN + ["txf", "txb", "ty", "tw", "r"],
         "wgate_ao": GAIN + ["txf", "txb", "ty", "tw", "r", "oxf", "oxb", "oy", "ow"],
         "wgate_ro": GAIN + ["txf", "txb", "ty", "tw", "r", "oxf", "oxb", "oy", "ow"]}
LAG, DEL, ACC = ["taux", "tauy", "tauw"], ["d"], ["ax", "ay", "aw"]
LADDER = {"M0 v=lenh": ("lin", []),
          "M1 lin+bac1+tre": ("lin", GAIN + LAG + DEL),
          "M2 lin+gia toc": ("lin", GAIN + LAG + DEL + ACC),
          "M3 axis": ("axis", FORMS["axis"] + LAG + DEL + ACC),
          "M4 gate": ("gate", FORMS["gate"] + LAG + DEL + ACC),
          "M5 wgate": ("wgate", FORMS["wgate"] + LAG + DEL + ACC),
          "M6 wgate_ao": ("wgate_ao", FORMS["wgate_ao"] + LAG + DEL + ACC),
          "M7 wgate_ro": ("wgate_ro", FORMS["wgate_ro"] + LAG + DEL + ACC)}
def pdict(names, TH):
    TH = np.atleast_2d(TH)
    q = {n: TH[:, k] for k, n in enumerate(names)}
    for n, v in DEFV.items():
        q.setdefault(n, np.full(len(TH), v))
    return q


def simulate(run, form, names, TH, v0=None, idx=None):
    """TH (B,len(names)) -> (T,B,3) van toc du doan (he than)."""
    q = pdict(names, TH)
    B = len(q["d"])
    ds, inv = np.unique(q["d"], return_inverse=True)
    if idx is None:
        U = np.stack([run.ucmd(x) for x in ds], 1)[:, inv]
    else:
        U = np.stack([run.ucmd_slice(x, idx[0], idx[1]) for x in ds], 1)[:, inv]
    S = smap(U, q, form)
    tau = np.stack([q["taux"], q["tauy"], q["tauw"]], 1); lim = np.stack([q["ax"], q["ay"], q["aw"]], 1) * H
    al = 1 - np.exp(-H / tau)
    v = np.zeros((B, 3)) if v0 is None else v0.copy()
    out = np.empty_like(S)
    for k in range(len(S)):
        v = v + np.clip(al * (S[k] - v), -lim, lim)
        out[k] = v
    return out


def _ucmd_slice(self, d, i0, n):
    f = lambda x: np.stack([np.interp(x, self.tc, self.I[:, k]) for k in range(3)], 1)
    t = self.t[i0:i0 + n]
    return (f(t - d) - f(t - H - d)) / H


FR.Run.ucmd_slice = _ucmd_slice


def load_run(spec, scale):
    path, _, cut = spec.partition(":")
    r = FR.Run(path, scale)
    r.spec = spec
    if cut:
        m = r.t <= float(cut)
        r.t, r.v, r.pose, r.vraw = r.t[m], r.v[m], r.pose[m], r.vraw[m]
    return r


def rho(r):
    """phan du da bien doi: tong rho^2/2 = soft_l1 (nhu fit_real) -> least_squares 'linear' + trong so chinh xac."""
    return np.sign(r) * np.sqrt(2 * (np.sqrt(1 + r * r) - 1))


def resid(runs, form, names, TH, masks=None, wts=None, raw=False):
    """-> (N,B) phan du da trong so (hang = mau ::3 x 3 truc)."""
    out = []
    for j, r in enumerate(runs):
        e = (sosfiltfilt(SOS, simulate(r, form, names, TH), axis=0) - r.v[:, None]) * W
        e = np.transpose(e, (0, 2, 1))[::3]                              # (T',3,B)
        if masks is not None:
            e = e[masks[j]]
        e = e.reshape(-1, e.shape[-1])
        if not raw:
            e = rho(e)
        if wts is not None:
            e = e * np.sqrt(np.repeat(wts[j], 3))[:, None]
        out.append(e)
    return np.concatenate(out)


def fit(runs, form, names, masks=None, wts=None, x0=None, nfev=60):
    if not names:
        return np.zeros(0)
    lo, hi = np.array([PAR[n][0] for n in names]), np.array([PAR[n][2] for n in names])
    x0 = np.array([PAR[n][1] for n in names]) if x0 is None else np.clip(x0, lo, hi)
    hs = np.maximum(1e-3, 2e-3 * (hi - lo))
    cache = {}

    def F(x):
        k = x.tobytes()
        if k not in cache:
            s = np.where(x + hs > hi, -hs, hs)
            R = resid(runs, form, names, np.vstack([x] + [x + s[i] * np.eye(len(x))[i] for i in range(len(x))]), masks, wts)
            cache.clear(); cache[k] = (R[:, 0], (R[:, 1:] - R[:, :1]) / s)
        return cache[k]

    starts = [x0]
    if "d" in names:
        for dd in (.05, .2):
            xs = x0.copy(); xs[names.index("d")] = dd; starts.append(xs)
    best = None
    for xs in starts:
        s = least_squares(lambda x: F(x)[0], xs, jac=lambda x: F(x)[1], bounds=(lo, hi), x_scale=hi - lo, max_nfev=nfev)
        if best is None or s.cost < best.cost:
            best = s
    return best.x


# ---------------------------------------------------------------- song song (fork; RUNS la bien toan cuc)
RUNS, TESTS = [], []


def _job(a):
    kind, form, names, x0, arg = a
    t0 = time.time()
    if kind == "kfold":                                                  # arg = khoi giu lai k (0..3)
        n = [len(r.t[::3]) for r in RUNS]
        mtr = [(np.arange(m) * 4 // m) != arg for m in n]
        x = fit(RUNS, form, names, mtr, x0=x0)
        e = resid(RUNS, form, names, x[None] if len(x) else np.zeros((1, 0)), [~q for q in mtr], raw=True)
    elif kind == "lofo":                                                 # arg = chi so tep bo ra
        tr = [r for j, r in enumerate(RUNS) if j != arg]
        x = fit(tr, form, names, x0=x0)
        e = resid([RUNS[arg]], form, names, x[None] if len(x) else np.zeros((1, 0)), raw=True)
    elif kind == "full":
        x = fit(RUNS, form, names, x0=x0, nfev=100)
        e = None
    elif kind == "boot":                                                 # arg = seed; khoi 3 s trong tung tep
        rg = np.random.default_rng(arg); wts = []
        for r in RUNS:
            m = len(r.t[::3]); nb = max(1, m // 50); blk = np.arange(m) * nb // m
            c = np.bincount(rg.integers(0, nb, nb), minlength=nb)
            wts.append(c[blk].astype(float))
        x = fit(RUNS, form, names, wts=wts, x0=x0, nfev=40)
        e = None
    return kind, form, arg, x, (None if e is None else float((e[:, 0] ** 2).mean())), time.time() - t0


def openloop(run, form, names, th, horizons=(1.0, 2.0, 3.0)):
    """giong fit_real.openloop: tu v do tai t0 + lenh that -> doi vi tri sau h giay (he than tai t0), so voi odom x scale."""
    P = run.pose
    n = int(max(horizons) / H)
    E = {h: [] for h in horizons}
    u0 = run.ucmd(0.0)
    for i in range(int(1 / H), len(run.t) - n - 1, int(.5 / H)):
        if np.abs(u0[i:i + n]).sum() * H < .05:
            continue
        v = simulate(run, form, names, th[None], run.v[i][None], (i, n))[:, 0]
        x = np.zeros(3)
        for k in range(n):
            c, s = math.cos(x[2]), math.sin(x[2])
            x = x + H * np.array([c * v[k, 0] - s * v[k, 1], s * v[k, 0] + c * v[k, 1], v[k, 2]])
            for h in horizons:
                if k == int(h / H) - 1:
                    dd = P[i + k + 1] - P[i]; c0, s0 = math.cos(P[i, 2]), math.sin(P[i, 2])
                    E[h].append((x[0] - (c0 * dd[0] + s0 * dd[1]), x[1] - (-s0 * dd[0] + c0 * dd[1]), x[2] - dd[2]))
    return {h: np.array(e).reshape(-1, 3) for h, e in E.items()}


def bootci(E, nb=2000, seed=0):
    """KTC 95 % bootstrap cho RMSE vi tri (lay mau lai cua so)."""
    p2 = (E[:, 0] ** 2 + E[:, 1] ** 2)
    rg = np.random.default_rng(seed)
    b = [np.sqrt(p2[rg.integers(0, len(p2), len(p2))].mean()) for _ in range(nb)]
    return [round(float(v), 4) for v in np.percentile(b, [2.5, 97.5])]


# ---------------------------------------------------------------- phan tich doan lenh hang
def cmd_static(a):
    S, grp = [], []
    for j, f in enumerate(a.files):
        path, _, cut = f.partition(":")
        s = segments(path, a.scale)
        S += s; grp += [j] * len(s)
    U = np.array([s[0] for s in S]); V = np.array([s[1] for s in S]); grp = np.array(grp)
    w = 1 / np.array([.05, .05, .1])
    print("%d doan lenh hang tu %d tep" % (len(S), len(a.files)))

    def sfit(form, m):
        names = FORMS[form]
        lo, hi = np.array([PAR[n][0] for n in names]), np.array([PAR[n][2] for n in names])
        x0 = np.array([PAR[n][1] for n in names])
        f = lambda x: ((smap(U[m], dict(zip(names, x)), form) - V[m]) * w).ravel()
        best = None
        for k in range(4):                                               # vai diem dau (ham khong tron)
            xs = x0 if k == 0 else np.random.default_rng(k).uniform(lo, hi)
            s = least_squares(f, xs, bounds=(lo, hi), loss="soft_l1", x_scale=hi - lo)
            if best is None or s.cost < best.cost:
                best = s
        return best.x

    out = {}
    r0 = np.sqrt(((U - V) ** 2).mean(0))
    print("%-9s %-22s %-22s %-22s %s" % ("dang", "RMSE fit (x y w)", "LOO", "bo tung tep", "so tham so"))
    print("%-9s %-22s" % ("v=lenh", np.round(r0, 3)))
    for form in FORMS:
        names = FORMS[form]
        x = sfit(form, np.ones(len(U), bool))
        e_fit = smap(U, dict(zip(names, x)), form) - V
        loo = np.array([smap(U[k:k + 1], dict(zip(names, sfit(form, np.arange(len(U)) != k))), form)[0] - V[k] for k in range(len(U))])
        lofo = np.zeros_like(V)
        for j in np.unique(grp):
            m = grp == j
            lofo[m] = smap(U[m], dict(zip(names, sfit(form, ~m))), form) - V[m]
        rm = lambda e: np.sqrt((e ** 2).mean(0))
        sc = lambda e: float((((e * w) ** 2).sum(1)).mean())
        out[form] = dict(params={n: round(float(v), 4) for n, v in zip(names, x)}, rmse_fit=rm(e_fit).round(4).tolist(),
                         rmse_loo=rm(loo).round(4).tolist(), rmse_lofo=rm(lofo).round(4).tolist(), score_loo=sc(loo), score_lofo=sc(lofo))
        print("%-9s %-22s %-22s %-22s %d  | wLOO %.2f wLOFO %.2f" % (form, np.round(rm(e_fit), 3), np.round(rm(loo), 3), np.round(rm(lofo), 3),
                                                                  len(names), sc(loo), sc(lofo)))
        print("          ", {n: round(float(v), 3) for n, v in zip(names, x)})
    if a.out:
        json.dump(dict(n=len(S), files=a.files, scale=a.scale, cmd_rmse=r0.round(4).tolist(), forms=out,
                       segs=[dict(u=s[0].round(4).tolist(), v=s[1].round(4).tolist(), T=round(s[2], 2), file=a.files[g]) for s, g in zip(S, grp)]),
                  open(a.out, "w"), indent=1)


# ---------------------------------------------------------------- mo hinh dong hoc chuoi thoi gian
def cmd_dyn(a):
    global RUNS, TESTS
    import multiprocessing as mp
    if set(os.path.realpath(f.split(":")[0]) for f in a.fit) & set(os.path.realpath(f.split(":")[0]) for f in a.test):
        raise SystemExit("tap test trung tap fit")
    RUNS = [load_run(f, a.scale) for f in a.fit]
    TESTS = [load_run(f, a.scale) for f in a.test]
    lad = {k: v for k, v in LADDER.items() if not a.models or k.split()[0] in a.models.split(",")}
    print("fit: %s | test: %s | scale %.3f" % ([r.spec for r in RUNS], [r.spec for r in TESTS], a.scale), flush=True)
    main = [r for r in range(len(RUNS)) if len(RUNS[r].t) * H > 20]           # bo tung tep: chi tep >= 20 s
    jobs = []
    for name, (form, names) in lad.items():
        jobs.append(("full", form, names, None, name))
        jobs += [("kfold", form, names, None, k) for k in range(4)]
        jobs += [("lofo", form, names, None, j) for j in main]
    ctx = mp.get_context("fork")
    with ctx.Pool(a.jobs) as pool:
        R = pool.map(_job, [(k, f, n, x0, arg) for k, f, n, x0, arg in jobs], chunksize=1)
    res = {}
    for (kind, form, names, _, arg), (_, _, _, x, e, dt) in zip(jobs, R):
        name = next(k for k, v in lad.items() if v == (form, names))
        q = res.setdefault(name, dict(form=form, names=names, kfold=[], lofo={}))
        if kind == "full":
            q["x"] = x
        elif kind == "kfold":
            q["kfold"].append(e)
        else:
            q["lofo"][RUNS[arg].spec] = e
    print("%-18s %7s %7s | %-24s | %-26s | %s" % ("mo hinh", "cv4", "lofo", "v test RMSE (x y w)", "du doan ho 1/2/3 s (m)", "yaw (rad)"))
    for name, q in res.items():
        q["cv"] = float(np.mean(q["kfold"])); q["cv_lofo"] = float(np.mean(list(q["lofo"].values())))
        th = np.zeros((1, 0)) if not q["names"] else q["x"][None]
        rt = resid(TESTS, q["form"], q["names"], th, raw=True).reshape(-1, 3)
        q["test_v_rmse"] = (np.sqrt((rt ** 2).mean(0)) / W).round(4).tolist()
        thv = q["x"] if q["names"] else np.zeros(0)
        OL = [openloop(r, q["form"], q["names"], thv) for r in TESTS]
        q["open"] = {}
        for h in (1.0, 2.0, 3.0):
            E = np.concatenate([o[h] for o in OL])
            q["open"][str(h)] = dict(**FR.summ(E), pos_rmse_ci95=bootci(E))
            q["open"][str(h)]["per_test"] = {r.spec: FR.summ(o[h]) for r, o in zip(TESTS, OL)}
        print("%-18s %7.3f %7.3f | %-24s | %-26s | %s" % (name, q["cv"], q["cv_lofo"], q["test_v_rmse"],
              [q["open"][str(h)]["pos_rmse_m"] for h in (1., 2., 3.)], [q["open"][str(h)]["yaw_rmse_rad"] for h in (1., 2., 3.)]), flush=True)
    best = min(res, key=lambda k: res[k]["cv"])
    ch = next(k for k in res if res[k]["cv"] <= 1.01 * res[best]["cv"])          # don gian nhat trong 1 % cua tot nhat
    if a.choose:
        ch = next(k for k in res if k.split()[0] == a.choose)
    C = res[ch]
    print("CHON (cv4, don gian nhat trong 1 %%): %s  (tot nhat %s)" % (ch, best), flush=True)
    boot = []
    if a.boot and C["names"]:
        with ctx.Pool(a.jobs) as pool:
            B = pool.map(_job, [("boot", C["form"], C["names"], C["x"], s) for s in range(a.boot)], chunksize=1)
        boot = np.array([b[3] for b in B])
    P = {}
    for k, n in enumerate(C["names"]):
        lo, hi = PAR[n][0], PAR[n][2]
        ci = np.percentile(boot[:, k], [2.5, 97.5]) if len(boot) else [np.nan, np.nan]
        flag = []
        if min(abs(C["x"][k] - lo), abs(C["x"][k] - hi)) < 1e-2 * (hi - lo):
            flag.append("cham bien")
        if len(boot) and (ci[1] - ci[0]) > .4 * (hi - lo):
            flag.append("KTC rong")
        P[n] = dict(value=round(float(C["x"][k]), 4), ci95=[round(float(v), 4) for v in ci], flag=", ".join(flag) or "ok")
        print("  %-5s %.3f  [%.3f, %.3f]  %s" % (n, C["x"][k], ci[0], ci[1], P[n]["flag"]))
    pr = [simulate(r, C["form"], C["names"], C["x"][None])[:, 0] for r in TESTS]
    wob = np.concatenate([r.vraw - p for r, p in zip(TESTS, pr)]).std(0)
    print("du tho (gom lac than) std vx vy wz:", np.round(wob, 3))
    out = dict(date="2026-11-30", scale=a.scale, fit=[r.spec for r in RUNS], test=[r.spec for r in TESTS], chosen=ch, best_cv=best,
               form=C["form"], params=P, residual_std=wob.round(4).tolist(),
               boot=dict(names=C["names"], x=np.round(boot, 5).tolist()) if len(boot) else None,
               ladder={k: dict(form=q["form"], names=q["names"], x=(np.round(q["x"], 5).tolist() if q["names"] else []),
                               cv=round(q["cv"], 4), cv_folds=[round(v, 4) for v in q["kfold"]], cv_lofo=round(q["cv_lofo"], 4),
                               lofo={kk: round(v, 4) for kk, v in q["lofo"].items()}, test_v_rmse=q["test_v_rmse"], open=q["open"])
                       for k, q in res.items()})
    if a.out:
        json.dump(out, open(a.out, "w"), indent=1)
    return out


def main(argv=None):
    ap = argparse.ArgumentParser()
    sp = ap.add_subparsers(dest="cmd", required=True)
    s = sp.add_parser("static"); s.add_argument("files", nargs="+"); s.add_argument("--scale", type=float, default=1.215); s.add_argument("--out")
    d = sp.add_parser("dyn")
    d.add_argument("--fit", nargs="+", required=True); d.add_argument("--test", nargs="+", required=True)
    d.add_argument("--scale", type=float, default=1.215, help="m that / m odom tho (1.215 REPORT_DYN; thay bang so LiDAR khi co)")
    d.add_argument("--jobs", type=int, default=8); d.add_argument("--boot", type=int, default=0)
    d.add_argument("--models", default="", help="vd M0,M2,M5"); d.add_argument("--choose", default="", help="ep chon, vd M7")
    d.add_argument("--out", default="")
    a = ap.parse_args(argv)
    return cmd_static(a) if a.cmd == "static" else cmd_dyn(a)


if __name__ == "__main__":
    main()
