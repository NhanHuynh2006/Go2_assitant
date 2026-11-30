#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""fuse_pose.py - ket hop cam bien OFFLINE tren ban ghi sysid_real.py (robot thuc, 30/11/2026).

Nguon (deu co san trong moi tep .npz cua sysid_real.py):
  * odom chan Unitree (rt/utlidar/robot_odom): vi tri + van toc than, da ket hop IMU + dong hoc chan + tiep dat;
  * IMU cua robot (sportmodestate: gyro z) -> toc do quay doc lap;
  * luc 4 ban chan (sportmodestate foot0..3) + lenh = 0 -> moc "dung yen" (ZUPT);
  * may diem LiDAR L1 -> odometry LiDAR doc lap bang so khop diem-mat phang (ICP 6 bac, quet -> ban do cuc bo).

Dau ra:
  1. HE SO THANG odom: quang duong LiDAR / quang duong odom tren cac cua so 1 s co chuyen dong (hoi quy ben vung).
     Thay cho buoc do thuoc day. Bao kem khoang tin cay bootstrap.
  2. Do lech yaw: odom vs IMU vs LiDAR.
  3. Quy dao ket hop (x, y, yaw): du doan bang van toc odom x thang + gyro IMU; hieu chinh bang tu the LiDAR khi
     so khop du rang buoc; van toc = 0 khi dung yen. Luu vao <out>.npz de khop dong hoc (fit_real.py --scale).

Dung:  python fuse_pose.py s2_fit.npz [s3_fit.npz ...] --out fuse.json
"""
import os
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")
import argparse
import json
import math

import numpy as np
from scipy.spatial import cKDTree
from scipy.spatial.transform import Rotation as Rn, Slerp

R_L1 = np.array([[0.52611, -0.81014, 0.25862], [-0.83867, -0.54464, 0.0], [0.14085, -0.21690, -0.96598]])
T_L1 = np.array([0.2822, 0.0, 0.0])


def vox(p, s):
    if not len(p):
        return p
    _, i = np.unique(np.floor(p / s).astype(np.int64), axis=0, return_index=True)
    return p[i]


def normals(p, k=10):
    d, j = cKDTree(p).query(p, k=min(k, len(p)))
    q = p[j] - p[j].mean(1, keepdims=True)
    w, v = np.linalg.eigh(np.einsum("nki,nkj->nij", q, q))
    ok = (w[:, 0] < 0.05 * np.maximum(w[:, 1], 1e-9)) & (d[:, -1] < 2.0)
    return v[:, :, 0], ok


def load(path):
    Z = np.load(path, allow_pickle=True)
    o = Z["odom"]; o = o[np.argsort(o[:, 0])]
    o = o[np.concatenate([[True], np.diff(o[:, 0]) > 1e-6])]
    s = Z["sport"]; s = s[np.argsort(s[:, 0])] if len(s) else s
    c = Z["cmd"]
    ct, cn, cx = Z["cloud_t"], Z["cloud_n"], Z["cloud_xyzt"]
    off = np.concatenate([[0], np.cumsum(cn)])
    return dict(name=os.path.basename(path), odom=o, sport=s, cmd=c, cl_t=ct[:, 0], cl=(off, cx))


def l1_frames(D, win=0.25):
    """gom cac goi L1 trong ~0.25 s (mot vong thua) -> diem he than, bo than robot."""
    off, cx = D["cl"]
    buf, t0 = [], None
    for k, t in enumerate(D["cl_t"]):
        p = cx[off[k]:off[k + 1], :3].astype(float)
        p = p @ R_L1.T + T_L1
        m = (np.abs(p[:, 0]) < .45) & (np.abs(p[:, 1]) < .28) & (p[:, 2] < .15) & (p[:, 2] > -.5)
        t0 = t0 if t0 is not None else t
        buf.append(p[~m])
        if t - t0 >= win:
            yield 0.5 * (t0 + t), np.concatenate(buf)
            buf, t0 = [], None


def lidar_odometry(D, vmap=.2, vsrc=.35, rmax=20.0):
    """ICP diem-mat phang quet -> ban do cuc bo (30 khung khoa). Diem dau quay = quay tuong doi cua odom,
    tinh tien = van toc khong doi (KHONG dung tinh tien cua odom -> doc lap ve thang do)."""
    o = D["odom"]
    sl = Slerp(o[:, 0], Rn.from_quat(o[:, 6:10]))
    T = np.eye(4); ts, Ts, Q = [], [], []
    vel = np.zeros(3); tree = None; tprev = None; KF = []; last_kf = None; Mp = Mn = None
    for st, p in l1_frames(D):
        if st < o[0, 0] or st > o[-1, 0]:
            continue
        r = np.linalg.norm(p, axis=1)
        p = p[(r > .6) & (r < rmax)]
        if len(p) < 50:
            continue
        dense = vox(p, vmap); src = vox(dense, vsrc)
        q = (0.0, 0.0, 0.0)
        if tprev is None:
            T = np.eye(4); T[:3, :3] = sl(st).as_matrix()
        else:
            dt = st - tprev
            dR = (sl(tprev).inv() * sl(st)).as_matrix()
            G = T.copy(); G[:3, 3] = T[:3, 3] + T[:3, :3] @ (vel * dt); G[:3, :3] = T[:3, :3] @ dR
            H = np.eye(6); w = np.ones(1); e = np.zeros(1); n = np.zeros((1, 3))
            for rad, it in ((1.2, 4), (.6, 4), (.35, 5)):
                for _ in range(it):
                    x = src @ G[:3, :3].T + G[:3, 3]
                    d, j = tree.query(x, distance_upper_bound=rad)
                    ok = np.isfinite(d)
                    if ok.sum() < 30:
                        break
                    x, m, n = x[ok], Mp[j[ok]], Mn[j[ok]]
                    e = ((x - m) * n).sum(1)
                    w = 1.0 / (1.0 + (e / .08) ** 2)
                    J = np.hstack([n, np.cross(x - G[:3, 3], n)])
                    H = (J * w[:, None]).T @ J
                    dx = np.linalg.solve(H + 1e-6 * np.eye(6), -(J * w[:, None]).T @ e)
                    G[:3, :3] = Rn.from_rotvec(dx[3:]).as_matrix() @ G[:3, :3]; G[:3, 3] += dx[:3]
                    if np.abs(dx).max() < 2e-4:
                        break
            Ht = (n * w[:, None]).T @ n
            ev = np.linalg.eigvalsh(Ht / max(w.sum(), 1e-9))
            q = (float(ev[0]), float(np.sqrt((w * e * e).sum() / max(w.sum(), 1e-9))), float(len(e)))
            j0 = max(0, len(ts) - 6)
            vel = G[:3, :3].T @ (G[:3, 3] - Ts[j0][:3, 3]) / max(st - ts[j0], .08)
            T = G
        U, _, Vt = np.linalg.svd(T[:3, :3]); T[:3, :3] = U @ Vt
        tprev = st; ts.append(st); Ts.append(T.copy()); Q.append(q)
        if last_kf is None or np.linalg.norm(T[:3, 3] - last_kf[0]) > .4 or \
           Rn.from_matrix(last_kf[1].T @ T[:3, :3]).magnitude() > .2:
            nn, ok = normals(dense)
            KF.append((dense[ok] @ T[:3, :3].T + T[:3, 3], nn[ok] @ T[:3, :3].T))
            KF = KF[-30:]; last_kf = (T[:3, 3].copy(), T[:3, :3].copy())
            Mp = np.concatenate([k[0] for k in KF]); Mn = np.concatenate([k[1] for k in KF])
            _, i = np.unique(np.floor(Mp / vmap).astype(np.int64), axis=0, return_index=True)
            Mp, Mn = Mp[i], Mn[i]; tree = cKDTree(Mp)
    return np.array(ts), np.array(Ts), np.array(Q)


def yaw_of(R):
    return math.atan2(R[1, 0], R[0, 0])


def scale_windows(D, ts, Ts, Q, win=1.0, qmin=0.02):
    """cua so 1 s co chuyen dong: (quang duong odom, quang duong LiDAR), chi khi ICP du rang buoc (eig_min)."""
    o = D["odom"]
    px = lambda t: np.array([np.interp(t, o[:, 0], o[:, 3]), np.interp(t, o[:, 0], o[:, 4])])
    rows = []
    t = ts[0] + 1.0
    while t + win < ts[-1]:
        i0, i1 = np.searchsorted(ts, t), np.searchsorted(ts, t + win)
        if i1 - i0 >= 3 and min(q[0] for q in Q[i0:i1 + 1] if q[2] > 0) >= qmin:
            dl = np.linalg.norm(Ts[min(i1, len(Ts) - 1)][:2, 3] - Ts[i0][:2, 3])
            do = np.linalg.norm(px(ts[min(i1, len(ts) - 1)]) - px(ts[i0]))
            if do > 0.08:                                    # co chuyen dong tinh tien
                rows.append((do, dl))
        t += win / 2
    return np.array(rows)


def zupt_mask(D, fmin=15.0):
    """dung yen: lenh = 0 (giu bac 0) va ca 4 chan co tai (luc > fmin)."""
    s, c = D["sport"], D["cmd"]
    if not len(s):
        return lambda t: np.zeros_like(t, bool)
    feet = s[:, 23:27]
    st = s[:, 0]
    allf = (feet > fmin).all(1).astype(float)
    cz = (np.abs(c[:, 1:]).sum(1) < 1e-3).astype(float)

    def f(t):
        a = np.interp(t, st, allf) > .5
        k = np.clip(np.searchsorted(c[:, 0], t) - 1, 0, len(c) - 1)
        return a & (cz[k] > .5)
    return f


def fuse(D, ts, Ts, Q, k, qmin=0.02, H=0.02, gain=0.15):
    """loc bu: du doan = van toc odom (he than) x k, quay = gyro IMU; hieu chinh ve tu the LiDAR (khi tin)."""
    o, s = D["odom"], D["sport"]
    t = np.arange(max(o[0, 0], ts[0]), min(o[-1, 0], ts[-1]), H)
    vb = np.stack([np.interp(t, o[:, 0], o[:, 10]), np.interp(t, o[:, 0], o[:, 11])], 1) * k
    gz = np.interp(t, s[:, 0], s[:, 16]) if len(s) else np.interp(t, o[:, 0], o[:, 15])
    zu = zupt_mask(D)(t)
    lyaw = np.unwrap([yaw_of(T[:3, :3]) for T in Ts])
    good = np.array([q[2] > 0 and q[0] >= qmin for q in Q])
    x = np.array([Ts[0][0, 3], Ts[0][1, 3], lyaw[0]]); out = np.zeros((len(t), 3)); j = 0
    for i, ti in enumerate(t):
        v = np.zeros(2) if zu[i] else vb[i]
        c_, s_ = math.cos(x[2]), math.sin(x[2])
        x = x + H * np.array([c_ * v[0] - s_ * v[1], s_ * v[0] + c_ * v[1], gz[i]])
        while j < len(ts) and ts[j] <= ti:
            if good[j]:
                z = np.array([Ts[j][0, 3], Ts[j][1, 3], lyaw[j]])
                dz = z - x; dz[2] = (dz[2] + math.pi) % (2 * math.pi) - math.pi
                x = x + gain * dz
            j += 1
        out[i] = x
    return t, out, zu


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    allrows, rep = [], {}
    for f in a.files:
        D = load(f)
        ts, Ts, Q = lidar_odometry(D)
        rows = scale_windows(D, ts, Ts, Q)
        o, s = D["odom"], D["sport"]
        # yaw: tong quay theo odom, IMU, LiDAR
        oy = np.unwrap(np.arctan2(2 * (o[:, 9] * o[:, 8] + o[:, 6] * o[:, 7]), 1 - 2 * (o[:, 7] ** 2 + o[:, 8] ** 2)))
        imu_turn = float(np.trapz(s[:, 16], s[:, 0])) if len(s) else float("nan")
        lid_turn = float(np.unwrap([yaw_of(T[:3, :3]) for T in Ts])[-1] - yaw_of(Ts[0][:3, :3]))
        odo_turn = float(np.interp(ts[-1], o[:, 0], oy) - np.interp(ts[0], o[:, 0], oy))
        gyro_abs = float(np.trapz(np.abs(s[:, 16]), s[:, 0])) if len(s) else float("nan")
        k_f = float(np.median(rows[:, 1] / rows[:, 0])) if len(rows) else float("nan")
        rep[D["name"]] = dict(khung_lidar=len(ts), cua_so=len(rows), thang_trung_vi=round(k_f, 3),
                              quay_odom_rad=round(odo_turn, 3), quay_imu_rad=round(imu_turn, 3), quay_lidar_rad=round(lid_turn, 3),
                              tong_quay_tuyet_doi_imu_rad=round(gyro_abs, 2))
        print(D["name"], rep[D["name"]], flush=True)
        allrows.append(rows)
        if a.out:
            t, xf, zu = fuse(D, ts, Ts, Q, k_f if np.isfinite(k_f) else 1.215)
            np.savez(a.out.replace(".json", "") + "_" + D["name"].replace(".npz", "") + "_fused.npz",
                     t=t, pose=xf, zupt=zu, lidar_t=ts, lidar_T=Ts, lidar_q=Q)
    R = np.concatenate([r for r in allrows if len(r)]) if any(len(r) for r in allrows) else np.zeros((0, 2))
    if len(R):
        # hoi quy qua goc ben vung: k = sum(do*dl)/sum(do^2) voi trong so Huber, bootstrap 1000
        def kfit(r):
            k = np.median(r[:, 1] / r[:, 0])
            for _ in range(10):
                e = r[:, 1] - k * r[:, 0]
                s_ = 1.4826 * np.median(np.abs(e)) + 1e-6
                w = np.minimum(1, 1.5 * s_ / np.maximum(np.abs(e), 1e-9))
                k = (w * r[:, 0] * r[:, 1]).sum() / (w * r[:, 0] ** 2).sum()
            return k
        k = kfit(R)
        rng = np.random.default_rng(0)
        bs = [kfit(R[rng.integers(0, len(R), len(R))]) for _ in range(1000)]
        rep["TONG"] = dict(cua_so=len(R), thang_odom=round(float(k), 4),
                           ci95=[round(float(np.percentile(bs, 2.5)), 4), round(float(np.percentile(bs, 97.5)), 4)],
                           so_sanh_REPORT_DYN=1.215)
        print("TONG", rep["TONG"])
    if a.out:
        json.dump(rep, open(a.out, "w"), indent=1, ensure_ascii=False)


if __name__ == "__main__":
    main()
