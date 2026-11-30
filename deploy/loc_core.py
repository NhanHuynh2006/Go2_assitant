#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""loc_core.py - online pose fusion for the real Go2 (amendment #4 of audit/REAL_PREREG.md, draft 30/11/2026).

No ROS in here: the same classes run inside the ROS nodes on the Orin (deploy/loc_lidar_node.py,
deploy/loc_fusion_node.py) and inside the replay harness on recorded data (deploy/loc_replay.py).
Python 3.8, numpy >= 1.17, scipy; kiss_icp 1.3 only for LidarFrontend.

Architecture (loosely coupled, two processes on the robot):

  process 1 (loc_lidar_node):  L1 packets (sensor frame) --ScanBuilder--> scan in base_link every 0.25 s
                               (sliding 0.75 s window, de-skewed with the leg odometry)
                               --LidarFrontend (KISS-ICP, leg-increment prior, observability check)--> T_lidar(t_scan)
  process 2 (loc_fusion_node): /go2/odom (60 Hz) [+ IMU gyro, zero command, foot contacts]
                               --FusionFilter--> /go2/odom/fused (60 Hz) + status

FusionFilter (revised 30/11 evening, see the class doc):
  * carrier = newest accepted LiDAR pose (+) leg-odometry increment since that scan's time (x online scale);
    the LiDAR is the authority for x, y and heading whenever the frontend reports 'ok';
  * output = carrier + a decaying offset that hides each carrier jump -> no pose jumps, continuous velocity for the
    controller (robot_ros.py differentiates the pose); the offset never feeds back into the carrier;
  * guards: LiDAR frame re-anchored only on a frontend epoch change (or after repeated implausible jumps);
    body tilt > 20 deg -> LiDAR not used; LiDAR stale -> fallback = leg odometry increments only (pose stays
    continuous, status says so).
"""
import math
from collections import deque

import numpy as np

# base_link <- utlidar (L1), same numbers as robot_real.R_BASE_LIDAR / dyn/fuse_pose.py
R_L1 = np.array([[0.52611, -0.81014, 0.25862], [-0.83867, -0.54464, 0.0], [0.14085, -0.21690, -0.96598]])
T_L1 = np.array([0.2822, 0.0, 0.0])
BODY = ((-0.45, 0.45), (-0.28, 0.28), (-0.50, 0.15))       # robot body + legs in base_link (robot_real.BODY_BOX)

# Frozen scan assembly (amendment #4 draft, REPORT_REALPREP §12): one scan every SCAN_ACCUM s from the packets of the
# last SCAN_WINDOW s. 0.75 s: one KISS map through the whole 473 s loop (no reset) AND enough points when standing
# (0.5 s: 0.06-0.07 m on s1_fit/s1_test; 1 s: one map reset on the loop, every reset keeps the leg drift of that moment).
SCAN_ACCUM, SCAN_WINDOW, SCAN_MAX_MOTION_M, SCAN_MAX_MOTION_RAD = 0.25, 0.75, None, None


# --------------------------------------------------------------------------- small SE(3) / SE(2) helpers
def wrap(a):
    return (a + math.pi) % (2.0 * math.pi) - math.pi


def quat_to_R(qx, qy, qz, qw):
    n = math.sqrt(qx * qx + qy * qy + qz * qz + qw * qw) or 1.0
    x, y, z, w = qx / n, qy / n, qz / n, qw / n
    return np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)],
                     [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                     [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]])


def R_to_quat(R):
    w = math.sqrt(max(0.0, 1.0 + R[0, 0] + R[1, 1] + R[2, 2])) / 2.0
    x = math.copysign(math.sqrt(max(0.0, 1.0 + R[0, 0] - R[1, 1] - R[2, 2])) / 2.0, R[2, 1] - R[1, 2])
    y = math.copysign(math.sqrt(max(0.0, 1.0 - R[0, 0] + R[1, 1] - R[2, 2])) / 2.0, R[0, 2] - R[2, 0])
    z = math.copysign(math.sqrt(max(0.0, 1.0 - R[0, 0] - R[1, 1] + R[2, 2])) / 2.0, R[1, 0] - R[0, 1])
    return x, y, z, w


def pose_T(x, y, z, qx, qy, qz, qw):
    T = np.eye(4)
    T[:3, :3] = quat_to_R(qx, qy, qz, qw)
    T[:3, 3] = (x, y, z)
    return T


def orthonormal(T):
    """Nearest proper rigid transform. kiss_icp (pybind/Sophus) ABORTS the process on a rotation that is not
    orthonormal to ~1e-10, e.g. one built from the Go2's float32 quaternion (memory go2-lidar-nav-stack)."""
    T = np.array(T, dtype=np.float64, order="C")
    u, _, vt = np.linalg.svd(T[:3, :3])
    r = u @ vt
    if np.linalg.det(r) < 0:
        u[:, -1] *= -1
        r = u @ vt
    T[:3, :3] = r
    T[3] = (0.0, 0.0, 0.0, 1.0)
    return T


def yaw_of(T):
    return math.atan2(T[1, 0], T[0, 0])


def rot_z(yaw):
    c, s = math.cos(yaw), math.sin(yaw)
    return np.array([[c, -s, 0.0], [s, c, 0.0], [0.0, 0.0, 1.0]])


def se2(T):
    return np.array([T[0, 3], T[1, 3], yaw_of(T)])


def se2_between(a, b):
    """b expressed in the frame of a (planar)."""
    c, s = math.cos(a[2]), math.sin(a[2])
    dx, dy = b[0] - a[0], b[1] - a[1]
    return np.array([c * dx + s * dy, -s * dx + c * dy, wrap(b[2] - a[2])])


def se2_compose(a, d):
    c, s = math.cos(a[2]), math.sin(a[2])
    return np.array([a[0] + c * d[0] - s * d[1], a[1] + s * d[0] + c * d[1], wrap(a[2] + d[2])])


# --------------------------------------------------------------------------- leg odometry history
class LegHistory(object):
    """(t, T_odom_base) of /go2/odom, interpolated in time (position linear, rotation nearest)."""

    def __init__(self, maxlen=1200):
        self.t = deque(maxlen=maxlen)
        self.T = deque(maxlen=maxlen)

    def add(self, t, T):
        if self.t and t <= self.t[-1]:
            return
        self.t.append(float(t))
        self.T.append(T)

    def at(self, t, max_extrap=0.15):
        if not self.t:
            return None
        if t >= self.t[-1]:
            return self.T[-1] if t - self.t[-1] <= max_extrap else None
        if t <= self.t[0]:
            return self.T[0] if self.t[0] - t <= max_extrap else None
        ts = np.fromiter(self.t, float, len(self.t))
        i = int(np.searchsorted(ts, t))
        a, b = self.T[i - 1], self.T[i]
        u = (t - ts[i - 1]) / max(ts[i] - ts[i - 1], 1e-9)
        T = (a if u < 0.5 else b).copy()
        T[:3, 3] = (1.0 - u) * a[:3, 3] + u * b[:3, 3]
        return T


# --------------------------------------------------------------------------- scan assembly
class ScanBuilder(object):
    """L1 packets (sensor frame, ~15 Hz from the robot, 10 Hz after the bridge's --lidar-rate 10) -> one scan in
    base_link at the time of its newest packet, every `accum` s. The scan holds the packets of the last `window` s
    (sliding), each moved with the leg-odometry motion between its time and the scan time (de-skew).

    Why a window longer than the step: the L1 draws a slowly precessing pattern, so 0.25 s of it is a different,
    sparse slice of the room every time. Registered alone, those slices made KISS-ICP jump 0.1-0.36 m back and forth
    while the robot stood still (s1_test.npz, 29/11); see deploy/loc_replay.py and REPORT_REALPREP section 12."""

    def __init__(self, accum=SCAN_ACCUM, window=SCAN_WINDOW, min_range=0.6, max_range=20.0,
                 max_motion_m=SCAN_MAX_MOTION_M, max_motion_rad=SCAN_MAX_MOTION_RAD):
        self.accum, self.window = accum, max(window, accum)
        # motion-limited window: older packets are left out once the legs say the robot moved more than this since
        # them (fast walking/turning: the de-skew then rests on less leg odometry). None = time window only.
        self.max_motion_m, self.max_motion_rad = max_motion_m, max_motion_rad
        self.min_range, self.max_range = min_range, max_range
        self.buf = deque()
        self.t_emit = None
        self.t_first = None

    @staticmethod
    def to_base(pts_sensor):
        p = np.asarray(pts_sensor, np.float64)[:, :3] @ R_L1.T + T_L1
        (x0, x1), (y0, y1), (z0, z1) = BODY
        m = (p[:, 0] > x0) & (p[:, 0] < x1) & (p[:, 1] > y0) & (p[:, 1] < y1) & (p[:, 2] > z0) & (p[:, 2] < z1)
        p = p[~m]
        r = np.linalg.norm(p, axis=1)
        return p[(r > 0.6) & (r < 25.0)]

    def add(self, t, pts_sensor, legs):
        """Returns (t_scan, points_base (N, 3), T_leg(t_scan)) when a scan is due, else None."""
        Tk = legs.at(t)
        if Tk is None:
            return None
        self.buf.append((t, self.to_base(pts_sensor), Tk))
        while self.buf and self.buf[0][0] < t - self.window:
            self.buf.popleft()
        if self.t_first is None:
            self.t_first = t
        if t - self.t_first < self.window - 0.05:        # first scan only with a full window (start transient)
            return None
        if self.t_emit is None:
            self.t_emit = t - self.accum
        if t - self.t_emit < self.accum - 1e-3:
            return None
        self.t_emit = t
        Te_inv = np.linalg.inv(Tk)
        parts = []
        for tq, q, Tq in reversed(self.buf):                 # newest first
            D = Te_inv @ Tq
            if t - tq > self.accum and (
                    (self.max_motion_m is not None and math.hypot(D[0, 3], D[1, 3]) > self.max_motion_m) or
                    (self.max_motion_rad is not None and abs(yaw_of(D)) > self.max_motion_rad)):
                break
            parts.append(q @ D[:3, :3].T + D[:3, 3])
        p = np.concatenate(parts)
        r = np.linalg.norm(p, axis=1)
        return t, p[(r > self.min_range) & (r < self.max_range)], Tk


# --------------------------------------------------------------------------- LiDAR odometry (process 1)
def pose_delta(A, B):
    D = np.linalg.inv(A) @ B
    ang = math.degrees(math.acos(max(-1.0, min(1.0, (np.trace(D[:3, :3]) - 1.0) / 2.0))))
    return float(np.linalg.norm(D[:3, 3])), ang


def observability(pts_base, z_lo=-0.12, z_hi=1.2, voxel=0.15, k=8):
    """How well a scan pins x, y and yaw: structure points (above the floor: the robot stands ~0.32 m high, so
    z > -0.12 in base_link), their surface normals (PCA of k neighbours, planar ones only), and
    info_xy = smallest eigenvalue of sum(n_xy n_xy^T)   (effective count of wall points along the weakest direction)
    info_yaw = sum((p x n)_z^2) / sum(|p_xy|^2) * count  (effective count constraining rotation).
    The floor itself constrains only z, roll and pitch. ~10 ms per scan on the laptop for ~2k points."""
    from scipy.spatial import cKDTree
    p = pts_base[(pts_base[:, 2] > z_lo) & (pts_base[:, 2] < z_hi)]
    if len(p) < 30:
        return 0.0, 0.0, len(p)
    _, i = np.unique(np.floor(p / voxel).astype(np.int64), axis=0, return_index=True)
    p = p[i]
    if len(p) < 30:
        return 0.0, 0.0, len(p)
    d, j = cKDTree(p).query(p, k=min(k, len(p)))
    q = p[j] - p[j].mean(1, keepdims=True)
    w, v = np.linalg.eigh(np.einsum("nki,nkj->nij", q, q))
    ok = (w[:, 0] < 0.1 * np.maximum(w[:, 1], 1e-9)) & (d[:, -1] < 1.0)
    if not ok.any():                                       # no planar neighbourhood at all: nothing pins x, y, yaw
        return 0.0, 0.0, len(p)
    n = v[ok, :, 0]
    pp = p[ok]
    nxy = n[:, :2]
    H = nxy.T @ nxy
    info_xy = float(np.linalg.eigvalsh(H)[0])
    tq = pp[:, 0] * n[:, 1] - pp[:, 1] * n[:, 0]
    r2 = (pp[:, :2] ** 2).sum(1)
    info_yaw = float((tq ** 2).sum() / max(r2.mean(), 1e-6))
    return info_xy, info_yaw, len(p)


class LidarFrontend(object):
    """KISS-ICP (Vizzo et al., RA-L 2023) on the L1 scan, with the LEG ODOMETRY increment as the prior instead of
    KISS's constant-velocity model. Each result is checked against that prior:
      * hard reject (> hard_m or hard_deg between two scans: a step the legs cannot be wrong by) -> the step is taken
        from the legs and KISS is put back on it (as go2_localization/lidar_odometry.py);
      * 'suspect' (> soft gate): kept in KISS, but not offered to the filter as a correction;
      * 'reset' after `reset_after` hard rejects in a row: new local map, new epoch (the filter re-anchors).
    """

    def __init__(self, voxel=0.4, input_voxel=0.1, max_range=20.0, min_range=0.6, threads=2, max_iterations=60,
                 hard_m=0.5, hard_deg=10.0, soft_m=0.08, soft_frac=0.3, soft_deg=2.0, soft_frac_deg=0.3,
                 min_points=300, reset_after=5, min_info_xy=15.0, min_info_yaw=10.0, max_tilt=math.radians(20.0)):
        from kiss_icp.config import load_config
        from kiss_icp.kiss_icp import KissICP
        from kiss_icp.voxelization import voxel_down_sample
        self._vds = voxel_down_sample
        cfg = load_config(None)
        cfg.data.max_range, cfg.data.min_range, cfg.data.deskew = max_range, min_range, False
        cfg.mapping.voxel_size = voxel
        cfg.registration.max_num_threads = threads
        cfg.registration.max_num_iterations = max_iterations      # bounded (lidar_core: 500 took seconds on the Orin)
        self._cfg, self._KissICP = cfg, KissICP
        self.input_voxel, self.min_points, self.reset_after = input_voxel, min_points, reset_after
        self.cos_tilt = math.cos(max_tilt)
        self.min_info = (min_info_xy, min_info_yaw)
        self.hard = (hard_m, hard_deg)
        self.soft = (soft_m, soft_frac, soft_deg, soft_frac_deg)
        self.epoch = 0
        self.stats = dict(scans=0, rejected=0, suspect=0, weak=0, resets=0, tilted=0)
        self._new_map()

    def _new_map(self):
        self.icp = self._KissICP(config=self._cfg)
        self.T_prev = self.leg_prev = None
        self.bad_run = 0

    def update(self, t, pts_base, T_leg):
        """-> dict(t, T (4x4, LiDAR odom frame of this epoch), epoch, state, dev_m, dev_deg, n)."""
        pts = np.ascontiguousarray(pts_base, dtype=np.float64)
        if self.input_voxel:
            pts = self._vds(pts, self.input_voxel)
        if len(pts) < self.min_points:
            return dict(t=t, T=None, epoch=self.epoch, state="few_points", n=len(pts), dev_m=0.0, dev_deg=0.0)
        T_leg = orthonormal(T_leg)
        if self.T_prev is not None and T_leg[2, 2] < self.cos_tilt:
            # body tilted beyond max_tilt (tricks: loop_sdk.npz pitches 80-85 deg for 25 s): neither register nor
            # touch the map; carry the pose with the legs, as for a weak scan. Hard rejects there reset the map.
            leg_step = orthonormal(np.linalg.inv(self.leg_prev) @ T_leg)
            T = orthonormal(self.T_prev @ leg_step)
            self.T_prev, self.leg_prev = T, T_leg
            self.stats["tilted"] += 1
            return dict(t=t, T=T, epoch=self.epoch, state="tilted", n=len(pts), dev_m=0.0, dev_deg=0.0,
                        info_xy=-1.0, info_yaw=-1.0)
        if self.T_prev is None:
            # start level with gravity at the leg pose -> LiDAR frame == /go2/odom frame of this epoch
            self.icp.last_pose = T_leg.copy()
            self.icp.last_delta = np.eye(4)
            leg_step = np.eye(4)
        else:
            leg_step = orthonormal(np.linalg.inv(self.leg_prev) @ T_leg)
            self.icp.last_pose = orthonormal(self.T_prev)
            self.icp.last_delta = leg_step                         # prior = leg increment, not constant velocity
        info = observability(pts) if (self.min_info[0] > 0 or self.min_info[1] > 0) else (-1.0, -1.0, 0)
        self.icp.register_frame(pts, np.zeros(len(pts)))
        T = orthonormal(self.icp.last_pose)
        self.stats["scans"] += 1
        state, dm, dd = "ok", 0.0, 0.0
        if self.T_prev is None:
            state = "init"
        else:
            lid_step = np.linalg.inv(self.T_prev) @ T
            dm, dd = pose_delta(lid_step, leg_step)
            step_m = float(np.linalg.norm(leg_step[:3, 3]))
            step_deg = abs(math.degrees(yaw_of(leg_step)))
            weak = 0 <= info[0] < self.min_info[0] or 0 <= info[1] < self.min_info[1]
            if weak:
                # too little structure (open space, feature-poor): ICP may slide along the free direction without
                # any visible disagreement. Take this step from the legs and keep KISS on it.
                T = orthonormal(self.T_prev @ leg_step)
                self.icp.last_pose, self.icp.last_delta = T.copy(), leg_step.copy()
                state = "weak"
                self.stats["weak"] += 1
            elif dm > self.hard[0] or dd > self.hard[1]:
                T = orthonormal(self.T_prev @ leg_step)
                self.icp.last_pose, self.icp.last_delta = T.copy(), leg_step.copy()
                state = "rejected"
                self.stats["rejected"] += 1
                self.bad_run += 1
            else:
                self.bad_run = 0
                sm, sf, sd, sfd = self.soft
                if dm > sm + sf * step_m or dd > sd + sfd * step_deg:
                    state = "suspect"
                    self.stats["suspect"] += 1
        self.T_prev, self.leg_prev = T, T_leg
        out = dict(t=t, T=T, epoch=self.epoch, state=state, n=len(pts), dev_m=dm, dev_deg=dd,
                   info_xy=round(info[0], 1), info_yaw=round(info[1], 1))
        if self.bad_run >= self.reset_after:
            self.epoch += 1
            self.stats["resets"] += 1
            self._new_map()
            out["state"] = "reset"
        return out


# --------------------------------------------------------------------------- fusion filter (process 2)
class ScaleEstimator(object):
    """Online leg-odometry distance scale: LiDAR displacement vs leg displacement over >= win s windows with real
    translation, Huber-weighted least squares through the origin with exponential forgetting. Relative to the INPUT
    odometry (/go2/odom already carries the bridge's x1.19), so ~1.0 is expected."""

    def __init__(self, win=1.0, min_move=0.20, lam=0.97, huber=0.03, lo=0.90, hi=1.15, min_windows=6):
        self.win, self.min_move, self.lam, self.huber = win, min_move, lam, huber
        self.lo, self.hi, self.min_windows = lo, hi, min_windows
        self.sxy = self.sxx = 0.0
        self.n = 0
        self.k = 1.0
        self.anchor = None                                         # (t, lidar_xy, leg_xy)

    def add(self, t, lidar_xy, leg_xy):
        if self.anchor is None:
            self.anchor = (t, np.array(lidar_xy), np.array(leg_xy))
            return
        t0, l0, g0 = self.anchor
        if t - t0 < self.win:
            return
        dl = float(np.linalg.norm(np.asarray(lidar_xy) - l0))
        dg = float(np.linalg.norm(np.asarray(leg_xy) - g0))
        self.anchor = (t, np.array(lidar_xy), np.array(leg_xy))
        if t - t0 > 3.0 * self.win or dg < self.min_move:
            return
        e = dl - self.k * dg
        w = 1.0 if abs(e) <= self.huber else self.huber / abs(e)
        self.sxy = self.lam * self.sxy + w * dg * dl
        self.sxx = self.lam * self.sxx + w * dg * dg
        self.n += 1
        if self.n >= self.min_windows and self.sxx > 0:
            self.k = float(np.clip(self.sxy / self.sxx, self.lo, self.hi))

    def reset_anchor(self):
        self.anchor = None


# Frozen filter constants (amendment #4 draft; chosen on loop_sdk.npz + the 7 sysid recordings, REPORT_REALPREP §12)
TAU = 1.0                     # s, decay of the visible part of a carrier jump (0.5 s: velocity noise x1.04)
SMOOTH_V, SMOOTH_V_REL = 0.10, 0.15                  # m/s + x speed: largest extra output speed while it decays
SMOOTH_W, SMOOTH_W_REL = math.radians(10.0), 0.15    # rad/s + x |yaw rate|
GATE_M, GATE_M_PER_S = 0.30, 0.05                    # m + m per s since the last accepted scan (carrier jump gate)
GATE_RAD, GATE_RAD_PER_S = math.radians(15.0), math.radians(2.0)
DIVERGE_AFTER = None          # None: a gated scan is only skipped, never re-anchored within an epoch (the gate widens
                              # with time, so a lasting LiDAR correction is taken later). Re-anchoring on gates locked
                              # 0.4 m of leg drift in (1 s motion-limited window, loop_sdk.npz)
STALE_S = 1.0                 # no LiDAR result for this long -> fallback (legs only), status says so
ACCEPT = ("ok", "suspect")    # frontend states whose pose becomes the carrier's base
MAX_TILT = math.radians(20.0)  # body tilt (legs' IMU attitude or the LiDAR pose) beyond which a planar heading is
                              # ill-defined: loop_sdk.npz has 25 s of tricks at 80-85 deg pitch -> LiDAR not used
LIDAR_T_OFFSET = 0.0          # s, the LiDAR pose belongs to (scan stamp - this): reception latency of the L1 packets


class FusionFilter(object):
    """Odometry carrier anchored on the LiDAR (a two-node pose graph solved in closed form).

      carrier  X(t) = Lf(t_s) (+) inc(t_s -> t)
        Lf(t_s) = newest accepted LiDAR pose (scan time t_s), mapped into the fused frame by the epoch anchor;
        inc     = leg-odometry increment from t_s to t (body frame, x online scale; yaw from the legs or the gyro),
                  taken from the filter's own dead-reckoning history, so ICP latency does not matter.
      output   Y = X + c ; at every accepted scan the carrier jumps by delta and c -= delta (the output does not
                  move), then c decays with TAU, rate limited (SMOOTH_*): velocity stays continuous.

    The LiDAR is the authority for x, y and heading whenever the frontend reports 'ok' (observability checked there);
    c is only the visible remainder and never feeds back into X. The complementary filter of 30/11 (tau 1.5 s,
    3 deg/s correction limit, residual measured against its own output) let the leg heading error outrun the
    correction in 2.5 rad/s spins, gated the residual at 12 deg and re-anchored, locking up to 4.6 deg in.

    Re-anchoring happens only on a frontend epoch change (new KISS map). A carrier jump beyond the gate (which widens
    with the time since the last accepted scan, e.g. after a dropout) skips that scan. Body tilt > MAX_TILT: the
    LiDAR is not used (planar heading ill-defined).
    Fallback: no LiDAR result for STALE_S, or not anchored -> X moves with the leg increments only (continuous).
    Units: s, m, rad. All inputs carry the receiving process's clock (the bridge restamps)."""

    def __init__(self, tau=TAU, smooth_v=SMOOTH_V, smooth_v_rel=SMOOTH_V_REL, smooth_w=SMOOTH_W,
                 smooth_w_rel=SMOOTH_W_REL, gate_m=GATE_M, gate_m_per_s=GATE_M_PER_S, gate_rad=GATE_RAD,
                 gate_rad_per_s=GATE_RAD_PER_S, diverge_after=DIVERGE_AFTER, stale_s=STALE_S, accept=ACCEPT,
                 t_offset=LIDAR_T_OFFSET, max_tilt=MAX_TILT,
                 yaw_source="legs", zupt=False, zupt_v=0.04, zupt_w=0.05, zupt_cmd_hold=0.6, foot_load=None,
                 use_scale=True, hist=600):
        self.tau, self.t_offset, self.cos_tilt = tau, t_offset, math.cos(max_tilt)
        self.smooth = (smooth_v, smooth_v_rel, smooth_w, smooth_w_rel)
        self.gate = (gate_m, gate_m_per_s, gate_rad, gate_rad_per_s)
        self.diverge_after, self.stale_s, self.accept = diverge_after, stale_s, tuple(accept)
        self.yaw_source = yaw_source
        self.zupt_on, self.zupt_v, self.zupt_w, self.zupt_cmd_hold = zupt, zupt_v, zupt_w, zupt_cmd_hold
        self.foot_load = foot_load
        self.use_scale = use_scale
        self.scale = ScaleEstimator()
        self.X = None                       # carrier (x, y, yaw), fused frame
        self.P = None                       # pure dead reckoning (same increments, never corrected)
        self.c = np.zeros(3)                # output offset still to decay: Y = X + c
        self.z = 0.0
        self.R_leg = np.eye(3)              # roll/pitch from the legs (IMU attitude), yaw replaced by Y
        self.leg_prev = None                # previous leg pose (x, y, yaw), input frame
        self.leg_acc = np.zeros(2)          # leg translation accumulated in the fused frame, UNscaled (scale estimator)
        self.t_prev = None
        self.hist = deque(maxlen=hist)      # (t, P, X, leg_acc)
        self.applied = np.zeros(3)          # sum of accepted carrier jumps (diagnostic)
        self.v_body = np.zeros(3)
        self.gyro = None                    # (t, wz)
        self.gyro_bias = 0.0
        self.cmd_zero_since = None
        self.cmd_seen = False
        self.feet = None
        self.lidar_t = None                 # scan time of the newest LiDAR result (any state)
        self.acc_t = None                   # scan time of the newest accepted one
        self.lidar_epoch = None
        self.offset = None                  # (X at anchor scan time, LiDAR pose then): LiDAR frame -> fused frame
        self.bad_run = 0
        self.stationary = False
        self.stats = dict(lidar_used=0, lidar_rejected=0, lidar_suspect=0, reanchors=0, zupt_s=0.0, fallback_s=0.0,
                          leg_msgs=0, max_jump_m=0.0, max_jump_deg=0.0)

    # -- auxiliary inputs
    def on_gyro(self, t, wz):
        self.gyro = (t, float(wz))

    def on_cmd(self, t, vx, vy, wz):
        self.cmd_seen = True
        if abs(vx) + abs(vy) + abs(wz) < 1e-3:
            if self.cmd_zero_since is None:
                self.cmd_zero_since = t
        else:
            self.cmd_zero_since = None

    def on_feet(self, t, loaded):
        self.feet = (t, list(loaded))

    # -- state
    @property
    def Y(self):
        if self.X is None:
            return None
        Y = self.X + self.c
        Y[2] = wrap(Y[2])
        return Y

    def fallback(self, t):
        return self.lidar_t is None or t - self.lidar_t > self.stale_s or self.offset is None

    def _is_stationary(self, t, v_leg, w):
        if not self.zupt_on:
            return False
        if math.hypot(v_leg[0], v_leg[1]) > self.zupt_v or abs(w) > self.zupt_w:
            return False
        if self.cmd_seen and (self.cmd_zero_since is None or t - self.cmd_zero_since < self.zupt_cmd_hold):
            return False
        if self.feet is not None and t - self.feet[0] < 1.0 and not all(self.feet[1]):
            return False
        if self.gyro is not None and t - self.gyro[0] < 0.2 and abs(self.gyro[1] - self.gyro_bias) > self.zupt_w:
            return False
        return True

    def on_leg(self, t, T_leg, v_body=None, w_body=None):
        """One /go2/odom message. Returns the fused pose as (x, y, z, R (3x3), v_body (3,))."""
        self.stats["leg_msgs"] += 1
        g = se2(T_leg)
        if self.X is None:
            self.X, self.P = g.copy(), g.copy()
            self.leg_prev, self.t_prev = g, t
            self.z, self.R_leg = T_leg[2, 3], T_leg[:3, :3]
            self.hist.append((t, self.P.copy(), self.X.copy(), self.leg_acc.copy()))
            return self.output()
        dt = max(t - self.t_prev, 1e-4)
        d = se2_between(self.leg_prev, g)                       # leg increment, body frame of the previous pose
        v_leg = np.array(v_body[:2]) if v_body is not None else d[:2] / dt
        w_leg = float(w_body) if w_body is not None else d[2] / dt
        dyaw = d[2]
        if self.yaw_source == "gyro" and self.gyro is not None and t - self.gyro[0] < 0.2:
            dyaw = (self.gyro[1] - self.gyro_bias) * dt
        st = self._is_stationary(t, v_leg, w_leg)
        if st:
            if self.gyro is not None and t - self.gyro[0] < 0.2:
                self.gyro_bias += 0.01 * (self.gyro[1] - self.gyro_bias)
            d = np.zeros(3)
            dyaw = 0.0
            self.stats["zupt_s"] += dt
        self.stationary = st
        k = self.scale.k if self.use_scale else 1.0
        c, s = math.cos(self.X[2]), math.sin(self.X[2])
        self.leg_acc += (c * d[0] - s * d[1], s * d[0] + c * d[1])
        inc = np.array([k * d[0], k * d[1], dyaw])
        self.X = se2_compose(self.X, inc)
        self.P = se2_compose(self.P, inc)
        # let the visible offset decay: first order (tau), rate limited
        speed, w = math.hypot(inc[0], inc[1]) / dt, abs(dyaw) / dt
        sv, svr, sw, swr = self.smooth
        step = -self.c * min(1.0, dt / self.tau)
        lim = (sv + svr * speed) * dt
        n = math.hypot(step[0], step[1])
        if n > lim:
            step[:2] *= lim / n
        lw = (sw + swr * w) * dt
        step[2] = min(max(step[2], -lw), lw)
        self.c += step
        self.v_body = np.zeros(3) if st else np.array([k * v_leg[0], k * v_leg[1], dyaw / dt])
        if self.fallback(t):
            self.stats["fallback_s"] += dt
        self.leg_prev, self.t_prev = g, t
        self.z, self.R_leg = T_leg[2, 3], T_leg[:3, :3]
        self.hist.append((t, self.P.copy(), self.X.copy(), self.leg_acc.copy()))
        return self.output()

    def _hist_at(self, t):
        """(P, X, leg_acc) at time t, linearly interpolated between the two neighbouring odometry messages."""
        if not self.hist or t < self.hist[0][0] - 0.05 or t > self.hist[-1][0] + 0.2:
            return None
        ts = np.fromiter((h[0] for h in self.hist), float, len(self.hist))
        i = int(np.searchsorted(ts, t))
        if i <= 0:
            return self.hist[0][1:]
        if i >= len(ts):
            return self.hist[-1][1:]
        a, b = self.hist[i - 1], self.hist[i]
        u = (t - a[0]) / max(b[0] - a[0], 1e-9)

        def lerp(p, q):
            r = p + u * (q - p)
            r[2] = wrap(p[2] + u * wrap(q[2] - p[2]))
            return r
        return lerp(a[1], b[1]), lerp(a[2], b[2]), a[3] + u * (b[3] - a[3])

    def on_lidar(self, r):
        """One LidarFrontend result (dict t, T, epoch, state). Returns what was done with it."""
        if r.get("T") is None or self.X is None:
            return "skip"
        if r["T"][2, 2] < self.cos_tilt or self.R_leg[2, 2] < self.cos_tilt:
            self.stats["lidar_tilted"] = self.stats.get("lidar_tilted", 0) + 1
            return "tilted"
        h = self._hist_at(r["t"] - self.t_offset)
        if h is None:
            return "no_history"
        P_s, X_s, leg_s = h
        z = se2(r["T"])
        if r["epoch"] != self.lidar_epoch or self.offset is None or r["state"] in ("init", "reset"):
            # (re)anchor: this epoch's LiDAR frame is placed so that it agrees with the carrier at the scan time
            self.lidar_epoch = r["epoch"]
            self.offset = (X_s, z)
            self.scale.reset_anchor()
            self.lidar_t = self.acc_t = r["t"]
            self.bad_run = 0
            self.stats["reanchors"] += 1
            return "anchor"
        Xa, za = self.offset
        zf = se2_compose(Xa, se2_between(za, z))                  # LiDAR pose in the fused frame, at t_s
        self.lidar_t = r["t"]
        if r["state"] not in self.accept:
            key = {"suspect": "lidar_suspect", "weak": "lidar_weak"}.get(r["state"], "lidar_rejected")
            self.stats[key] = self.stats.get(key, 0) + 1
            return r["state"]
        Xn = se2_compose(zf, se2_between(P_s, self.P))           # carrier = LiDAR pose (+) legs since the scan
        dl = np.array([Xn[0] - self.X[0], Xn[1] - self.X[1], wrap(Xn[2] - self.X[2])])
        self.last_dl = dl
        age = max(0.0, r["t"] - (self.acc_t if self.acc_t is not None else r["t"]))
        gm, gms, gr, grs = self.gate
        if math.hypot(dl[0], dl[1]) > gm + gms * age or abs(dl[2]) > gr + grs * age:
            self.bad_run += 1
            self.stats["lidar_rejected"] += 1
            if self.diverge_after and self.bad_run >= self.diverge_after:   # optional: re-anchor, keep the pose
                self.offset = (X_s, z)
                self.bad_run = 0
                self.stats["reanchors"] += 1
            return "gated"
        self.bad_run = 0
        self.X = Xn
        self.c -= dl
        self.c[2] = wrap(self.c[2])
        self.applied += dl
        self.acc_t = r["t"]
        self.stats["lidar_used"] += 1
        self.stats["max_jump_m"] = max(self.stats["max_jump_m"], round(float(math.hypot(dl[0], dl[1])), 3))
        self.stats["max_jump_deg"] = max(self.stats["max_jump_deg"], round(math.degrees(abs(dl[2])), 2))
        if r["state"] == "suspect":
            self.stats["lidar_suspect"] += 1
        if self.use_scale:
            self.scale.add(r["t"], zf[:2], leg_s)
        return "used"

    def output(self):
        Y = self.Y
        # attitude: the legs' roll/pitch, the fused yaw
        R = rot_z(Y[2] - math.atan2(self.R_leg[1, 0], self.R_leg[0, 0])) @ self.R_leg
        return Y[0], Y[1], self.z, R, self.v_body.copy()

    def status(self, t):
        return dict(lidar_ok=not self.fallback(t), fallback_active=self.fallback(t),
                    lidar_age_s=None if self.lidar_t is None else round(t - self.lidar_t, 2),
                    scale=round(self.scale.k, 4), scale_windows=self.scale.n,
                    pending_m=round(math.hypot(self.c[0], self.c[1]), 3),
                    pending_deg=round(math.degrees(self.c[2]), 2),
                    applied_m=round(math.hypot(self.applied[0], self.applied[1]), 3),
                    applied_deg=round(math.degrees(self.applied[2]), 2),
                    stationary=bool(self.stationary), gyro_bias=round(self.gyro_bias, 5),
                    **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in self.stats.items()})
