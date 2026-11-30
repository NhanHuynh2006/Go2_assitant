# -*- coding: utf-8 -*-
"""go2_real.py - mo hinh dong hoc Go2 THAT do 29-30/11/2026 (dyn/fit_real2.py), KHONG phu thuoc scipy.
Dung chung cho fit_real2.py (khop) va research/go2real_fastsim.py (regime tham do "go2real").
KHONG dung trong ma dong bang: dyn/go2_params.{py,yaml} nam trong SHA256SUMS_TEST nen giu nguyen.

  P = load()                      # dyn/results/fit2_s123.json: dang tinh + diem uoc luong + mau bootstrap
  q = sample(rng, P)              # mot bo tham so (mau bootstrap ngau nhien x sai so thang odom)
  v_ss = smap(u, q, P["form"])    # van toc on dinh cho lenh u (3,)
"""
import json
import os

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
FIT = os.path.join(HERE, "results", "fit2_s123.json")
NORM = np.array([.5, .5, 1.0])
DEFV = dict(gxf=1., gxb=1., gy=1., gw=1., taux=1e-3, tauy=1e-3, tauw=1e-3, d=0., ax=1e6, ay=1e6, aw=1e6)
SCALE_RANGE = (1.19, 1.24)      # m that / m odom (go2_params.yaml odom.scale_true_over_raw); gain do o 1.215


def smap(U, p, form):
    """U (...,3) lenh; p: ten -> so/mang broadcast duoc voi U[...,0]. Tra van toc on dinh (...,3). Xem fit_real2.py."""
    U = np.asarray(U, float)
    ux, uy, uw = U[..., 0], U[..., 1], U[..., 2]
    g = lambda n: p.get(n, DEFV.get(n, 1.0))
    G = np.stack(np.broadcast_arrays(np.where(ux >= 0, g("gxf"), g("gxb")), g("gy") + 0 * uy, g("gw") + 0 * uw), -1)
    if form == "lin":
        return G * U
    if form == "axis":
        T = np.stack(np.broadcast_arrays(np.where(ux >= 0, p["txf"], p["txb"]), p["ty"] + 0 * uy, p["tw"] + 0 * uw), -1)
        R = np.stack(np.broadcast_arrays(p["rx"] + 0 * ux, p["ry"] + 0 * uy, p["rw"] + 0 * uw), -1)
        return G * U * np.clip((np.abs(U) - T) / R, 0, 1)
    if form == "gate":
        n = np.linalg.norm(U / NORM, axis=-1)
        return G * U * np.clip((n - p["n0"]) / p["nr"], 0, 1)[..., None]
    tx = np.where(ux >= 0, p["txf"], p["txb"])
    n = np.sqrt((ux / tx) ** 2 + (uy / p["ty"]) ** 2 + (uw / p["tw"]) ** 2)
    f = np.clip((n - 1) / p["r"], 0, 1)[..., None]
    if form == "wgate":
        return G * U * f
    O = np.stack(np.broadcast_arrays(np.where(ux >= 0, p["oxf"], p["oxb"]), p["oy"] + 0 * uy, p["ow"] + 0 * uw), -1)
    if form == "wgate_ao":
        return G * np.sign(U) * np.maximum(np.abs(U) - O, 0) * f
    if form == "wgate_ro":
        m = np.linalg.norm(U / O, axis=-1)
        return G * U * f * np.maximum(0, 1 - 1 / np.maximum(m, 1e-9))[..., None]
    raise KeyError(form)


def load(path=None):
    J = json.load(open(path or FIT))
    names = J["boot"]["names"] if J.get("boot") else list(J["params"])
    point = {n: J["params"][n]["value"] for n in names}
    boot = np.array(J["boot"]["x"]) if J.get("boot") else np.array([[point[n] for n in names]])
    return dict(form=J["form"], names=names, point=point, boot=boot, scale=J.get("scale", 1.215))


def sample(rng, P=None, point=False, scale_err=True):
    """Mot bo tham so cho mot luot: mau bootstrap (giu tuong quan giua tham so) va sai so thang odom (nhan vao moi gain)."""
    P = P or load()
    q = dict(P["point"]) if point else dict(zip(P["names"], P["boot"][rng.integers(0, len(P["boot"]))]))
    if scale_err:
        k = rng.uniform(*SCALE_RANGE) / P["scale"]
        for n in ("gxf", "gxb", "gy", "gw"):
            q[n] = q.get(n, 1.0) * k
    for n, v in DEFV.items():
        q.setdefault(n, v)
    return q
