#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""lio_eval.py - danh gia OFFLINE ket hop LiDAR L1 + odom chan (go2_localization: KISS-ICP + odom_carrier)
tren ban ghi sysid_real.py, chi voi L1 (sua doi #2). Chay tren Orin (co kiss_icp 1.3) hoac may co kiss_icp.

Tien xu ly giong node se dung truc tuyen:
  * goi L1 (he cam bien) -> he than bang ngoai tham R_L1/T_L1; bo diem than robot;
  * gom ACCUM s (mac dinh 0.25 s) thanh mot lan quet; moi goi duoc bu chuyen dong bang tang odom chan
    (dua ve he than tai thoi diem cuoi cua cua so) -> khong lam nhoe khi robot di/quay;
  * KISS-ICP (lidar_core.LidarOdometry); buoc LiDAR lech odom chan > 0.5 m / 10 do -> dung buoc cua chan (nhu node).
So sanh: do dai quang duong, dich chuyen cuoi so voi dau, va THAM CHIEU doc lap = so khop truc tiep lan quet cuoi
voi ban do cuc bo dung tu 2 s dau (robot sysid quay ve gan cho cu).
Dung: python3 lio_eval.py s2_fit.npz [...] [--accum 0.25]
"""
import argparse
import math
import os
import sys
import time

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
for p in (os.path.expanduser("~/go2_ws/src/go2_localization"), os.path.expanduser("~/ros2_ws/install/go2_localization/lib/python3.8/site-packages"),
          os.path.expanduser("~/ros2_ws/src/unitree_go2_ros2/go2_localization")):
    if os.path.isdir(p):
        sys.path.insert(0, p)
from go2_localization.lidar_core import LidarOdometry, orthonormal, pose_delta  # noqa: E402
from fuse_pose import load, vox, normals, R_L1, T_L1  # noqa: E402
from scipy.spatial import cKDTree  # noqa: E402
from scipy.spatial.transform import Rotation as Rn  # noqa: E402


def leg_T(o):
    """ham t -> T_odom_base (4x4) tu odom chan (noi suy tuyen tinh vi tri, quay gan nhat)."""
    ts = o[:, 0]

    def f(t):
        i = int(np.clip(np.searchsorted(ts, t), 1, len(ts) - 1))
        a, b = o[i - 1], o[i]
        u = 0.0 if b[0] == a[0] else float(np.clip((t - a[0]) / (b[0] - a[0]), 0, 1))
        T = np.eye(4)
        T[:3, 3] = (1 - u) * a[3:6] + u * b[3:6]
        T[:3, :3] = Rn.from_quat((a if u < .5 else b)[6:10]).as_matrix()
        return T
    return f


def frames(D, accum):
    off, cx = D["cl"]
    L = leg_T(D["odom"])
    buf, t0 = [], None
    for k, t in enumerate(D["cl_t"]):
        p = cx[off[k]:off[k + 1], :3].astype(float) @ R_L1.T + T_L1
        m = (np.abs(p[:, 0]) < .45) & (np.abs(p[:, 1]) < .28) & (p[:, 2] < .15) & (p[:, 2] > -.5)
        t0 = t if t0 is None else t0
        buf.append((t, p[~m]))
        if t - t0 >= accum:
            Te_inv = np.linalg.inv(L(t))
            pts = []
            for tk, q in buf:                                # bu chuyen dong: he than luc tk -> he than luc t
                Tk = Te_inv @ L(tk)
                pts.append(q @ Tk[:3, :3].T + Tk[:3, 3])
            yield t, np.concatenate(pts), L(t)
            buf, t0 = [], None


def p2plane_align(src, M, Mn, T0, iters=30):
    tree = cKDTree(M); G = T0.copy()
    for rad in (1.5, .8, .4):
        for _ in range(iters):
            x = src @ G[:3, :3].T + G[:3, 3]
            d, j = tree.query(x, distance_upper_bound=rad)
            ok = np.isfinite(d)
            if ok.sum() < 50:
                return None, 0
            x, m, n = x[ok], M[j[ok]], Mn[j[ok]]
            e = ((x - m) * n).sum(1); w = 1 / (1 + (e / .08) ** 2)
            J = np.hstack([n, np.cross(x - G[:3, 3], n)])
            H = (J * w[:, None]).T @ J
            dx = np.linalg.solve(H + 1e-6 * np.eye(6), -(J * w[:, None]).T @ e)
            G[:3, :3] = Rn.from_rotvec(dx[3:]).as_matrix() @ G[:3, :3]; G[:3, 3] += dx[:3]
            if np.abs(dx).max() < 1e-4:
                break
    return G, float(np.median(np.abs(e)))


def yaw(T):
    return math.atan2(T[1, 0], T[0, 0])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--accum", type=float, default=0.25)
    ap.add_argument("--voxel", type=float, default=0.4)
    ap.add_argument("--input-voxel", type=float, default=0.1)
    a = ap.parse_args()
    for f in a.files:
        D = load(f)
        lio = LidarOdometry(max_range=20.0, voxel=a.voxel, input_voxel=a.input_voxel, threads=3)
        Tl_prev = Tg_prev = None; P_lio, P_leg, F, ms, rej = [], [], [], [], 0
        for t, pts, Tg in frames(D, a.accum):
            if len(pts) < 100:
                continue
            if lio.frames == 0:
                s = Tg.copy(); y = yaw(Tg); c, s_ = math.cos(-y), math.sin(-y)
                s[:3, :3] = np.array([[c, -s_, 0], [s_, c, 0], [0, 0, 1.]]) @ Tg[:3, :3]; s[0, 3] = s[1, 3] = 0
                lio.icp.last_pose = orthonormal(s)
            t0 = time.monotonic(); Tl = lio.update(pts); ms.append(1e3 * (time.monotonic() - t0))
            if Tl_prev is not None:
                ls, gs = np.linalg.inv(Tl_prev) @ Tl, np.linalg.inv(Tg_prev) @ Tg
                dm, dd = pose_delta(ls, gs)
                if dm > .5 or dd > 10:
                    Tl = orthonormal(Tl_prev @ gs); lio.icp.last_pose = Tl.copy(); lio.icp.last_delta = gs.copy(); rej += 1
            Tl_prev, Tg_prev = Tl, Tg
            P_lio.append(Tl.copy()); P_leg.append(Tg.copy()); F.append((t, pts))
        if len(P_lio) < 20:
            print(f, "qua it khung"); continue
        path = lambda P: float(sum(np.linalg.norm(P[i][:2, 3] - P[i - 1][:2, 3]) for i in range(1, len(P))))
        rel = lambda P: np.linalg.inv(P[0]) @ P[-1]
        # tham chieu: ban do tu cac khung trong 2 s dau (he than khung 0), so khop khung cuoi
        t_first = F[0][0]
        M = np.concatenate([(np.linalg.inv(P_lio[0]) @ P_lio[i])[:3, :3].dot(F[i][1].T).T + (np.linalg.inv(P_lio[0]) @ P_lio[i])[:3, 3]
                            for i in range(len(F)) if F[i][0] - t_first < 2.0])
        M = vox(M, .1); Mn_, ok = normals(M); M, Mn_ = M[ok], Mn_[ok]
        src = vox(F[-1][1], .2)
        ref, res = p2plane_align(src, M, Mn_, rel(P_lio))
        out = dict(file=D["name"], khung=len(P_lio), icp_ms_tb=round(float(np.mean(ms)), 1), icp_ms_p95=round(float(np.percentile(ms, 95)), 1),
                   buoc_bi_loai=rej, quang_duong_chan=round(path(P_leg), 2), quang_duong_lio=round(path(P_lio), 2))
        for nm, P in (("chan", P_leg), ("lio", P_lio)):
            R = rel(P); out["cuoi_" + nm] = [round(R[0, 3], 3), round(R[1, 3], 3), round(math.degrees(yaw(R)), 1)]
        if ref is not None:
            out["tham_chieu_cuoi"] = [round(ref[0, 3], 3), round(ref[1, 3], 3), round(math.degrees(yaw(ref)), 1)]
            out["tham_chieu_sai_so_khop_m"] = round(res, 3)
            for nm, P in (("chan", P_leg), ("lio", P_lio)):
                R = rel(P); e = np.linalg.inv(ref) @ R
                out["loi_" + nm] = [round(float(np.hypot(e[0, 3], e[1, 3])), 3), round(math.degrees(yaw(e)), 2)]
        print(out, flush=True)


if __name__ == "__main__":
    main()
