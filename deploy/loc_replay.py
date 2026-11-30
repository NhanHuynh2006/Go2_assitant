#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""loc_replay.py - replay recorded real-robot data through the SAME core as the online nodes (deploy/loc_core.py),
without ROS, and score it (amendment #4 draft, 30/11/2026).

Input: .npz from dyn/sysid_real.py (odom = rt/utlidar/robot_odom ~150 Hz, sport = IMU gyro 20 Hz, cmd, L1 packets in
the SENSOR frame). The replay reproduces what the nodes receive on the robot:
  * /go2/odom: bridge restamp, x1.19 position/velocity scale (--odom-scale default), decimated to 60 Hz;
  * /go2/lidar/points: L1 packets, decimated to --lidar-hz (bridge --lidar-rate 10; 0 = every packet, ~15 Hz);
  * LiDAR results reach the filter after the measured registration time + --lidar-latency (transport).

Scores (all against an INDEPENDENT closure reference: the final 1 s of L1 points registered point-to-plane to a map
of the first 2 s; both while the robot stands, both assembled with the legs only, so no estimator enters it):
  closure error of legs / KISS-ICP / fused (m, deg); path length at 10 Hz; velocity noise = RMS of the 10 Hz
  finite-difference velocity minus its 0.5 s moving average (what robot_ros.py differentiates); largest 60 Hz pose
  step beyond the legs' own step; filter time per odom message; LiDAR time per scan.

  python3 deploy/loc_replay.py dyn/real_20261130/s2_fit.npz [...] [--lidar-hz 10] [--yaw legs|gyro] [--json out.json]
  python3 deploy/loc_replay.py FILE --check        # short self-test for verify_on_dog.sh (first 40 s, exit 1 on failure)
"""
from __future__ import print_function
import os
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")
import argparse
import heapq
import json
import math
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from loc_core import (SCAN_ACCUM, SCAN_MAX_MOTION_M, SCAN_MAX_MOTION_RAD, SCAN_WINDOW, FusionFilter,  # noqa: E402
                      LegHistory, LidarFrontend, ScanBuilder, pose_T, se2, se2_between, wrap, yaw_of)

ODOM_SCALE = 1.19          # go2_hardware_bridge.py --odom-scale default


def load(path, t_max=None):
    Z = np.load(path, allow_pickle=True)
    o = Z["odom"]
    o = o[np.argsort(o[:, 0])]
    o = o[np.concatenate([[True], np.diff(o[:, 0]) > 1e-6])]
    s = Z["sport"]
    s = s[np.argsort(s[:, 0])] if len(s) else s
    c = Z["cmd"]
    ct, cn, cx = Z["cloud_t"][:, 0], Z["cloud_n"], Z["cloud_xyzt"]
    off = np.concatenate([[0], np.cumsum(cn)])
    # Reception times are wrong after a logger stall: sysid_real.py --check stalled ~3 s every ~30 s
    # (loop_sdk.npz, 30/11) and the DDS queue (depth 10) then arrived in one burst. Odometry: use the robot's
    # header stamp, mapped onto the receiving clock by the median offset. L1 packets carry no stamp: drop the
    # ones that arrive < 10 ms after the previous packet (normal spacing 65 ms) - those are a burst.
    off_s = float(np.median(o[:, 0] - o[:, 2]))
    if np.all(np.diff(o[:, 2]) > -1e-6) and np.isfinite(off_s):
        ts_ = o[:, 2] + off_s
        stall = int((np.diff(o[:, 0]) > 0.5).sum())
        o = o.copy()
        o[:, 0] = ts_
        o = o[np.concatenate([[True], np.diff(o[:, 0]) > 1e-6])]
    else:
        stall = -1
    burst = np.concatenate([[False], np.diff(ct) < 0.010])
    t0 = max(o[0, 0], ct[0])
    if t_max:
        o = o[o[:, 0] < t0 + t_max]
        s = s[s[:, 0] < t0 + t_max] if len(s) else s
        c = c[c[:, 0] < t0 + t_max]
    sh = s[:, 20] if len(s) else np.zeros(0)
    return dict(name=os.path.basename(path), odom=o, sport=s, cmd=c, cl_t=ct, cl_off=off, cl_xyz=cx,
                t_end=o[-1, 0], cl_burst=burst, stalls=stall, body_h=(s[:, 0], sh) if len(s) else None)


def leg_msgs(D, hz=60.0, scale=ODOM_SCALE):
    o = D["odom"]
    keep, last = [], -1e9
    for i, t in enumerate(o[:, 0]):
        if t - last >= 1.0 / hz - 1e-4:
            keep.append(i)
            last = t
    out = []
    for i in keep:
        r = o[i]
        T = pose_T(scale * r[3], scale * r[4], r[5], r[6], r[7], r[8], r[9])
        out.append((r[0], T, (scale * r[10], scale * r[11], r[12]), r[15]))
    return out


def lidar_packets(D, hz):
    ts = D["cl_t"]
    keep, last = [], -1e9
    for k, t in enumerate(ts):
        if t > D["t_end"]:
            break
        if D["cl_burst"][k]:
            continue
        if hz <= 0 or t - last >= 1.0 / hz - 1e-3:
            keep.append(k)
            last = t
    return keep


# --------------------------------------------------------------------------- independent closure reference
def _vox(p, s):
    _, i = np.unique(np.floor(p / s).astype(np.int64), axis=0, return_index=True)
    return p[i]


def _normals(p, k=10):
    from scipy.spatial import cKDTree
    d, j = cKDTree(p).query(p, k=min(k, len(p)))
    q = p[j] - p[j].mean(1, keepdims=True)
    w, v = np.linalg.eigh(np.einsum("nki,nkj->nij", q, q))
    ok = (w[:, 0] < 0.05 * np.maximum(w[:, 1], 1e-9)) & (d[:, -1] < 2.0)
    return v[:, :, 0], ok


def _p2plane(src, M, Mn, T0, iters=30):
    from scipy.spatial import cKDTree
    from scipy.spatial.transform import Rotation as Rn
    tree = cKDTree(M)
    G = T0.copy()
    e = np.zeros(1)
    for rad in (1.5, .8, .4, .25):
        for _ in range(iters):
            x = src @ G[:3, :3].T + G[:3, 3]
            d, j = tree.query(x, distance_upper_bound=rad)
            ok = np.isfinite(d)
            if ok.sum() < 50:
                return None, 0.0, 0
            x, m, n = x[ok], M[j[ok]], Mn[j[ok]]
            e = ((x - m) * n).sum(1)
            w = 1 / (1 + (e / .05) ** 2)
            J = np.hstack([n, np.cross(x - G[:3, 3], n)])
            H = (J * w[:, None]).T @ J
            dx = np.linalg.solve(H + 1e-6 * np.eye(6), -(J * w[:, None]).T @ e)
            G[:3, :3] = Rn.from_rotvec(dx[3:]).as_matrix() @ G[:3, :3]
            G[:3, 3] += dx[:3]
            if np.abs(dx).max() < 1e-5:
                break
    ev = np.linalg.eigvalsh((n * w[:, None]).T @ n / max(w.sum(), 1e-9))
    x = src @ G[:3, :3].T + G[:3, 3]
    d, _ = tree.query(x, distance_upper_bound=0.15)
    _p2plane.inliers = float(np.isfinite(d).mean())
    return G, float(np.median(np.abs(e))), float(ev[0])


def closure_reference(D, legs, first=2.0, last=1.0):
    """T_start_end from L1 alone. Map = packets of the first `first` s, query = packets of the last `last` s; within
    each group the packets are put together with the legs (the robot stands at both ends of a sysid recording;
    checked: leg motion inside each group is printed). Returns (T_rel (4x4), info) or (None, info)."""
    ts = D["cl_t"]
    t_a = max(ts[0], D["odom"][0, 0])
    t_b = min(ts[-1], D["t_end"])
    A = [k for k in range(len(ts)) if t_a <= ts[k] < t_a + first]
    B = [k for k in range(len(ts)) if t_b - last < ts[k] <= t_b]

    def group(ks):
        T_ref = legs.at(ts[ks[-1]])
        Ti = np.linalg.inv(T_ref)
        P, moved = [], 0.0
        for k in ks:
            Tk = legs.at(ts[k])
            if Tk is None:
                continue
            Dk = Ti @ Tk
            moved = max(moved, float(np.linalg.norm(Dk[:2, 3])))
            p = ScanBuilder.to_base(D["cl_xyz"][D["cl_off"][k]:D["cl_off"][k + 1], :3])
            r = np.linalg.norm(p, axis=1)
            p = p[(r > .6) & (r < 20)]
            P.append(p @ Dk[:3, :3].T + Dk[:3, 3])
        return np.concatenate(P), T_ref, moved

    M, Ta, ma = group(A)
    S, Tb, mb = group(B)
    M = _vox(M, .08)
    Mn, ok = _normals(M)
    M, Mn = M[ok], Mn[ok]
    S = _vox(S, .15)
    guesses = []
    T_leg_rel = np.linalg.inv(Ta) @ Tb
    for dyaw in (0.0, math.radians(8), -math.radians(8)):
        G = T_leg_rel.copy()
        c, s_ = math.cos(dyaw), math.sin(dyaw)
        G[:3, :3] = np.array([[c, -s_, 0], [s_, c, 0], [0, 0, 1]]) @ G[:3, :3]
        G[:2, 3] *= (1.0, 1.0)
        R, res, ev = _p2plane(S, M, Mn, G)[:3]
        if R is not None:
            guesses.append((res, R, ev))
    info = dict(moved_first_m=round(ma, 3), moved_last_m=round(mb, 3), t_first=float(ts[A[-1]]), t_last=float(ts[B[-1]]))
    if not guesses:
        return None, info
    # the three starts must agree (same basin) or the reference is not trusted
    spread = max(np.linalg.norm(g[1][:2, 3] - guesses[0][1][:2, 3]) for g in guesses)
    res, R, ev = min(guesses, key=lambda g: g[0])
    info.update(residual_m=round(res, 4), min_eig=round(ev, 3), start_spread_m=round(float(spread), 4),
                trusted=bool(spread < 0.02 and res < 0.05))
    return R, info


# --------------------------------------------------------------------------- mid-run checkpoints (loop recordings)
def _still_windows(D, min_s, v_max=0.03, w_max=0.05, standing=0.25):
    o = D["odom"]
    still = (np.hypot(o[:, 10], o[:, 11]) < v_max) & (np.abs(o[:, 15]) < w_max)
    bh = D.get("body_h")
    out, i = [], 0
    while i < len(o):
        if not still[i]:
            i += 1
            continue
        j = i
        while j + 1 < len(o) and still[j + 1] and o[j + 1, 0] - o[j, 0] < 0.5:
            j += 1
        ta, tb = o[i, 0], o[j, 0]
        i = j + 1
        if tb - ta < min_s:
            continue
        if bh is not None and standing:
            m = (bh[0] >= ta) & (bh[0] <= tb)
            if not m.any() or np.median(bh[1][m]) < standing:      # lying down: not a return to the mark
                continue
        out.append((ta, tb))
    return out


def start_window(D, max_s=20.0):
    """Map window for the closure reference: the end of the first still interval (standing or lying: the loop
    recording of 30/11 starts with 77 s lying at the floor mark), up to max_s long. Fallback: the first 2 s."""
    w = _still_windows(D, 1.0, standing=None)
    if w:
        ta, tb = w[0]
        return (max(ta + 0.3, tb - 0.2 - max_s), tb - 0.2)
    t_a = max(D["cl_t"][0], D["odom"][0, 0])
    return (t_a, t_a + 2.0)


def find_pauses(D, legs, min_s=2.0, near_m=6.0, max_win=3.0, standing=None):
    """Standing, still pauses after the start window whose leg position is within near_m of the start: candidate
    returns to the floor mark. The reference registration decides which are real."""
    sw = start_window(D)
    T0 = legs.at(sw[1])
    out = []
    for ta, tb in _still_windows(D, min_s, standing=standing):
        if ta < sw[1] + 5.0:
            continue
        Tm = legs.at(tb - 0.2)
        if Tm is not None and T0 is not None and np.linalg.norm(Tm[:2, 3] - T0[:2, 3]) * ODOM_SCALE < near_m:
            out.append((max(ta + 0.3, tb - 0.2 - max_win), tb - 0.2))
    return out


def checkpoint_reference(D, legs, win, guesses):
    """T_start_checkpoint from L1 alone: points of the pause window (put together with the legs; the robot stands
    still) registered point-to-plane to the map of the start window, from several starts (legs, estimators,
    identity = the floor mark, each +-15/30 deg). Best = most inliers (15 cm); trusted if residual < 3 cm,
    inliers >= 30 % (views from > 1 m away share ~45 % with a 20 s map) and no rival (another start converging >= 10 cm / 3 deg away with nearly as many inliers)."""
    ts = D["cl_t"]
    sw = start_window(D)
    A = [k for k in range(len(ts)) if sw[0] <= ts[k] <= sw[1] and not D["cl_burst"][k]]
    B = [k for k in range(len(ts)) if win[0] <= ts[k] <= win[1] and not D["cl_burst"][k]]
    if len(B) < 5 or len(A) < 5:
        return None, dict(window=win, why="no packets", trusted=False)
    key = (D["name"], round(sw[0], 3))
    if getattr(checkpoint_reference, "key", None) != key:
        M, Ta, _ = _group(D, legs, A)
        M = _vox(M, .08)
        Mn, ok = _normals(M)
        checkpoint_reference.key = key
        checkpoint_reference.map = (M[ok], Mn[ok], Ta)
    M, Mn, Ta = checkpoint_reference.map
    S, Tb, moved = _group(D, legs, B)
    S = _vox(S, .15)
    sols = []
    for g in guesses:
        for dyaw in (0.0, 15.0, -15.0, 30.0, -30.0):
            G = pose_T(g[0], g[1], 0.0, 0.0, 0.0, math.sin(math.radians(g[2] + dyaw) / 2), math.cos(math.radians(g[2] + dyaw) / 2))
            G[2, 3] = (np.linalg.inv(Ta) @ Tb)[2, 3]
            R, res, ev = _p2plane(S, M, Mn, G)
            if R is not None:
                sols.append((_p2plane.inliers, res, R, ev))
    info = dict(window=[round(win[0], 2), round(win[1], 2)], moved_m=round(moved, 3), t_last=float(ts[B[-1]]),
                t_first=float(ts[A[-1]]))
    if not sols:
        info["trusted"] = False
        return None, info
    inl, res, R, ev = max(sols, key=lambda q: (round(q[0], 2), -q[1]))
    rb = se2(R)
    rivals = [q for q in sols if q[0] >= inl - 0.03 and
              (np.linalg.norm(q[2][:2, 3] - R[:2, 3]) > 0.10 or abs(math.degrees(wrap(se2(q[2])[2] - rb[2]))) > 3.0)]
    info.update(residual_m=round(res, 4), inliers=round(inl, 3), min_eig=round(ev, 3), rivals=len(rivals),
                ref=[round(float(v), 3) for v in rb[:2]] + [round(math.degrees(rb[2]), 2)],
                trusted=bool(res < 0.03 and inl >= 0.3 and not rivals))
    return R, info


def _group(D, legs, ks):
    ts = D["cl_t"]
    T_ref = legs.at(ts[ks[-1]])
    Ti = np.linalg.inv(T_ref)
    P, moved = [], 0.0
    for k in ks:
        Tk = legs.at(ts[k])
        if Tk is None:
            continue
        Dk = Ti @ Tk
        moved = max(moved, float(np.linalg.norm(Dk[:2, 3])))
        p = ScanBuilder.to_base(D["cl_xyz"][D["cl_off"][k]:D["cl_off"][k + 1], :3])
        r = np.linalg.norm(p, axis=1)
        p = p[(r > .6) & (r < 20)]
        P.append(p @ Dk[:3, :3].T + Dk[:3, 3])
    return np.concatenate(P), T_ref, moved


def score_checkpoints(D, R, legs_hist):
    """Errors of legs / KISS / fused at every trusted return to the start (see find_pauses)."""
    t, Y, L = R["t"], R["Y"], R["leg"]
    series = {"legs": (t, L), "fused": (t, Y)}
    if R["lid"]:
        ep = np.array([q[3] for q in R["lid"]])
        if (ep == ep[0]).all():
            series["kiss"] = (np.array([q[0] for q in R["lid"]]), np.array([q[1] for q in R["lid"]]))

    def rel(nm, t1, t2):
        tt, P = series[nm]
        i1 = int(np.clip(np.searchsorted(tt, t1), 0, len(tt) - 1))
        i2 = int(np.clip(np.searchsorted(tt, t2) - 1, 0, len(tt) - 1))
        return se2_between(P[i1], P[i2])
    rows = []
    for win in find_pauses(D, legs_hist):
        ts = D["cl_t"]
        sw = start_window(D)
        A = [k for k in range(len(ts)) if sw[0] <= ts[k] <= sw[1] and not D["cl_burst"][k]]
        if not A:
            continue
        t_first = float(ts[A[-1]])
        t_a = t_first
        B = [k for k in range(len(ts)) if win[0] <= ts[k] <= win[1] and not D["cl_burst"][k]]
        if not B:
            continue
        t_last = float(ts[B[-1]])
        guesses = [rel(nm, t_first, t_last) * np.array([1, 1, 180 / math.pi]) for nm in series] + [np.zeros(3)]
        Tref, info = checkpoint_reference(D, legs_hist, win, guesses)
        row = dict(t=round(t_last - t_a, 1), **info)
        if Tref is not None:
            rr = se2(Tref)
            for nm in series:
                e = se2_between(rr, rel(nm, t_first, t_last))
                row[nm] = [round(float(math.hypot(e[0], e[1])), 3), round(math.degrees(e[2]), 2)]
        rows.append(row)
    return rows


# --------------------------------------------------------------------------- replay
def replay(D, lidar_hz=10.0, yaw="legs", lidar_latency=0.06, use_lidar=True, filt_kw=None, fe_kw=None, accum=SCAN_ACCUM,
           window=SCAN_WINDOW, dropout=None, max_range=20.0, max_motion_m=SCAN_MAX_MOTION_M,
           max_motion_rad=SCAN_MAX_MOTION_RAD):
    """dropout=(t_from_start, seconds): no L1 packets in that span (LiDAR stale -> fallback test).
    max_range < 20: only near points (emulates an open, feature-poor area)."""
    legs_in = leg_msgs(D)
    hist = LegHistory(maxlen=3000)
    for t, T, _, _ in legs_in:
        hist.add(t, T)
    ev = []                                              # (t, order, kind, payload)
    for i, m in enumerate(legs_in):
        ev.append((m[0], 1, i, "leg"))
    if len(D["sport"]):
        for i, r in enumerate(D["sport"]):
            if r[0] <= D["t_end"]:
                ev.append((r[0], 0, i, "gyro"))
    for i, r in enumerate(D["cmd"]):
        ev.append((r[0], 0, i, "cmd"))
    if use_lidar:
        t00 = legs_in[0][0]
        for k in lidar_packets(D, lidar_hz):
            tk = D["cl_t"][k]
            if dropout and dropout[0] <= tk - t00 < dropout[0] + dropout[1]:
                continue
            ev.append((tk, 2, k, "pkt"))
    ev.sort()
    heap = []                                            # delayed LiDAR results (t_arrive, seq, result)
    F = FusionFilter(yaw_source=yaw, **(filt_kw or {}))
    builder = ScanBuilder(accum=accum, window=window, max_range=max_range, max_motion_m=max_motion_m,
                          max_motion_rad=max_motion_rad)
    fe = LidarFrontend(**(fe_kw or {})) if use_lidar else None
    live = LegHistory(maxlen=600)                        # what the LiDAR process has seen so far
    out_t, out_Y, out_leg, lid, fms, lms, seq = [], [], [], [], [], [], 0
    states = {}
    for t, _, i, kind in ev:
        while heap and heap[0][0] <= t:
            _, _, r = heapq.heappop(heap)
            s = F.on_lidar(r)
            states[s] = states.get(s, 0) + 1
        if kind == "leg":
            tt, T, v, wz = legs_in[i]
            live.add(tt, T)
            c0 = time.perf_counter()
            x, y, z, R, vb = F.on_leg(tt, T, v, wz)
            fms.append(1e3 * (time.perf_counter() - c0))
            out_t.append(tt)
            out_Y.append((x, y, math.atan2(R[1, 0], R[0, 0])))
            out_leg.append(se2(T))
        elif kind == "gyro":
            F.on_gyro(t, D["sport"][i, 16])
        elif kind == "cmd":
            r = D["cmd"][i]
            F.on_cmd(t, r[1], r[2], r[3])
        elif kind == "pkt":
            sc = builder.add(t, D["cl_xyz"][D["cl_off"][i]:D["cl_off"][i + 1], :3], live)
            if sc is None:
                continue
            c0 = time.perf_counter()
            r = fe.update(sc[0], sc[1], sc[2])
            dt = time.perf_counter() - c0
            lms.append(1e3 * dt)
            if r["T"] is not None:
                lid.append((r["t"], se2(r["T"]), r["state"], r["epoch"]))
            seq += 1
            # deterministic arrival: fixed latency (default 60 ms ~ Orin p95 incl. transport), not the measured time
            # of this machine, so results do not depend on the laptop's load
            heapq.heappush(heap, (t + lidar_latency, seq, r))
    return dict(t=np.array(out_t), Y=np.array(out_Y), leg=np.array(out_leg), lid=lid, f_ms=np.array(fms),
                l_ms=np.array(lms), hist=hist, filt=F, fe=fe, states=states)


def path_len(t, P, hz=10.0):
    if len(t) < 2:
        return 0.0
    g = np.arange(t[0], t[-1], 1.0 / hz)
    x, y = np.interp(g, t, P[:, 0]), np.interp(g, t, P[:, 1])
    return float(np.hypot(np.diff(x), np.diff(y)).sum())


def vel_noise(t, P, hz=10.0, win=0.5):
    """RMS (m/s) of the 10 Hz finite-difference speed vector minus its `win` s centred moving average."""
    g = np.arange(t[0], t[-1], 1.0 / hz)
    x, y = np.interp(g, t, P[:, 0]), np.interp(g, t, P[:, 1])
    v = np.stack([np.diff(x), np.diff(y)], 1) * hz
    n = max(1, int(round(win * hz)))
    ker = np.ones(n) / n
    sm = np.stack([np.convolve(v[:, j], ker, mode="same") for j in range(2)], 1)
    e = (v - sm)[n:-n]
    return float(np.sqrt((e ** 2).sum(1).mean())) if len(e) else float("nan")


def score(D, R, ref):
    t, Y, L = R["t"], R["Y"], R["leg"]
    t1, t2 = (ref[1]["t_first"], ref[1]["t_last"]) if ref is not None else (t[0], t[-1])

    def at(t_, P):
        i = int(np.clip(np.searchsorted(t, t_), 0, len(t) - 1))
        return P[i]
    out = {}
    series = {"legs": (t, L), "fused": (t, Y)}
    if R["lid"]:
        lt = np.array([q[0] for q in R["lid"]])
        lp = np.array([q[1] for q in R["lid"]])
        ep = np.array([q[3] for q in R["lid"]])
        if (ep == ep[0]).all():
            series["kiss"] = (lt, lp)
    Tref = ref[0] if ref is not None else None
    for nm, (tt, P) in series.items():
        i1 = int(np.clip(np.searchsorted(tt, t1), 0, len(tt) - 1))
        i2 = int(np.clip(np.searchsorted(tt, t2), 0, len(tt) - 1))
        rel = se2_between(P[i1], P[i2])
        d = dict(rel=[round(float(rel[0]), 3), round(float(rel[1]), 3), round(math.degrees(rel[2]), 2)],
                 path_m=round(path_len(tt, P), 2), vel_noise=round(vel_noise(tt, P), 4) if len(tt) > 40 else None)
        if Tref is not None:
            rr = se2(Tref)
            e = se2_between(rr, rel)
            d["err_m"] = round(float(math.hypot(e[0], e[1])), 3)
            d["err_deg"] = round(math.degrees(e[2]), 2)
        out[nm] = d
    # largest 60 Hz step of the fused pose beyond the legs' own step (pose jump)
    dY = np.hypot(np.diff(Y[:, 0]), np.diff(Y[:, 1]))
    dL = np.hypot(np.diff(L[:, 0]), np.diff(L[:, 1])) * R["filt"].scale.k
    out["max_extra_step_mm"] = round(1e3 * float(np.max(np.abs(dY - dL))) if len(dY) else 0.0, 2)
    out["filter_us_mean"] = round(1e3 * float(R["f_ms"].mean()), 1)
    out["filter_us_p99"] = round(1e3 * float(np.percentile(R["f_ms"], 99)), 1)
    if len(R["l_ms"]):
        out["lidar_ms_mean"] = round(float(R["l_ms"].mean()), 1)
        out["lidar_ms_p95"] = round(float(np.percentile(R["l_ms"], 95)), 1)
        out["scans"] = int(len(R["l_ms"]))
    out["lidar_results"] = R["states"]
    out["frontend"] = R["fe"].stats if R["fe"] is not None else None
    out["status_end"] = R["filt"].status(t[-1])
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("files", nargs="+")
    ap.add_argument("--lidar-hz", type=float, default=10.0, help="10 = bridge --lidar-rate 10; 0 = every L1 packet")
    ap.add_argument("--yaw", default="legs", choices=("legs", "gyro"))
    ap.add_argument("--tau", type=float, default=None)
    ap.add_argument("--no-scale", action="store_true")
    ap.add_argument("--voxel", type=float, default=None)
    ap.add_argument("--accum", type=float, default=None)
    ap.add_argument("--json", default="")
    ap.add_argument("--checkpoints", action="store_true", help="loop recordings: score every standing return to the start")
    ap.add_argument("--window", type=float, default=SCAN_WINDOW)
    ap.add_argument("--zupt", action="store_true")
    ap.add_argument("--check", action="store_true", help="self-test: first 40 s, exit 1 if the core misbehaves")
    a = ap.parse_args()
    fk, ek = {}, {}
    if a.tau:
        fk["tau"] = a.tau
    if a.zupt:
        fk["zupt"] = True
    if a.no_scale:
        fk["use_scale"] = False
    if a.voxel:
        ek["voxel"] = a.voxel
    rep, ok = {}, True
    for f in a.files:
        D = load(f, t_max=40.0 if a.check else None)
        hist = LegHistory(maxlen=100000)
        for t, T, _, _ in leg_msgs(D):
            hist.add(t, T)
        ref = None if a.check else closure_reference(D, hist)
        R = replay(D, lidar_hz=a.lidar_hz, yaw=a.yaw, filt_kw=fk, fe_kw=ek, accum=a.accum or SCAN_ACCUM, window=a.window)
        s = score(D, R, ref if (ref is not None and ref[0] is not None) else None)
        if ref is not None:
            s["reference"] = ref[1]
        if a.checkpoints:
            s["checkpoints"] = score_checkpoints(D, R, hist)
        rep[D["name"]] = s
        print(json.dumps({D["name"]: s}), flush=True)
        if a.check:
            st = s["status_end"]
            good = (st["lidar_used"] > 20 and not st["fallback_active"] and s["max_extra_step_mm"] < 20
                    and s["filter_us_p99"] < 2000 and s["lidar_ms_p95"] < 150
                    and s["fused"]["vel_noise"] <= 1.5 * s["legs"]["vel_noise"] + 0.01)
            print("CHECK", "OK" if good else "FAIL", flush=True)
            ok = ok and good
    if a.json:
        json.dump(rep, open(a.json, "w"), indent=1)
    sys.exit(0 if ok else 1)


if __name__ == "__main__":
    main()
