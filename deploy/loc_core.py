#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""loc_core.py - online pose fusion for the real Go2 (amendment #4 of audit/REAL_PREREG.md, draft 30/11/2026).

No ROS in here: the same classes run inside the ROS nodes on the Orin (deploy/loc_lidar_node.py,
deploy/loc_fusion_node.py) and inside the replay harness on recorded data (deploy/loc_replay.py).
Python 3.8, numpy >= 1.17, scipy; kiss_icp 1.3 only for LidarFrontend.

Architecture (loosely coupled, two processes on the robot):

  process 1 (loc_lidar_node):  L1 packets (sensor frame) --ScanBuilder--> 0.25 s scan in base_link,
                               de-skewed with the leg odometry --LidarFrontend (KISS-ICP, leg prior)--> T_lidar(t_scan)
  process 2 (loc_fusion_node): /go2/odom (60 Hz) [+ IMU gyro, zero command, foot contacts]
                               --FusionFilter--> /go2/odom/fused (60 Hz) + status

FusionFilter:
  * propagation = leg-odometry increments (body frame) x online scale; yaw increment from the legs or from the
    bias-corrected gyro; zero-velocity update (ZUPT) when the robot provably stands still;
  * LiDAR = low-bandwidth correction: the residual at the scan time is measured against the filter's own history
    (so ICP latency does not matter), then fed in gradually (time constant tau, rate limited) -> no pose jumps,
    continuous velocity for the controller (robot_ros.py differentiates the pose);
  * guards: residual too large -> not applied; repeated -> the LiDAR frame is re-anchored (new epoch);
    LiDAR stale -> fallback = leg odometry increments only (pose stays continuous, status says so).
"""
import math
from collections import deque

import numpy as np

# base_link <- utlidar (L1), same numbers as robot_real.R_BASE_LIDAR / dyn/fuse_pose.py
R_L1 = np.array([[0.52611, -0.81014, 0.25862], [-0.83867, -0.54464, 0.0], [0.14085, -0.21690, -0.96598]])
T_L1 = np.array([0.2822, 0.0, 0.0])
BODY = ((-0.45, 0.45), (-0.28, 0.28), (-0.50, 0.15))       # robot body + legs in base_link (robot_real.BODY_BOX)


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

    def __init__(self, accum=0.25, window=1.0, min_range=0.6, max_range=20.0, max_motion_m=None, max_motion_rad=None):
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
                 min_points=300, reset_after=5, min_info_xy=15.0, min_info_yaw=10.0):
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
        self.min_info = (min_info_xy, min_info_yaw)
        self.hard = (hard_m, hard_deg)
        self.soft = (soft_m, soft_frac, soft_deg, soft_frac_deg)
        self.epoch = 0
        self.stats = dict(scans=0, rejected=0, suspect=0, weak=0, resets=0)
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


class FusionFilter(object):
    """See module doc. Units: s, m, rad. All inputs carry the receiving process's clock (the bridge restamps)."""

    def __init__(self, tau=1.5, max_corr_v=0.06, max_corr_v_rel=0.15, max_corr_w=math.radians(3.0),
                 gate_m=0.6, gate_rad=math.radians(12.0), diverge_after=3, stale_s=1.0,
                 yaw_source="legs", zupt=False, zupt_v=0.04, zupt_w=0.05, zupt_cmd_hold=0.6, foot_load=None,
                 use_scale=True, hist=600):
        self.tau, self.max_corr_v, self.max_corr_v_rel, self.max_corr_w = tau, max_corr_v, max_corr_v_rel, max_corr_w
        # KNOWN WEAKNESS (loop_sdk.npz, 30/11): in 2.5 rad/s spins the legs' heading error grows faster than 3 deg/s,
        # the residual passes the 12 deg gate, and the re-anchor locks that error in. A first fix (innovation gate +
        # turn-rate yaw limit) was WORSE (27-46 deg outliers) and was reverted; see research/RESUME_LOC.md.
        self.gate_m, self.gate_rad, self.diverge_after, self.stale_s = gate_m, gate_rad, diverge_after, stale_s
        self.yaw_source = yaw_source
        self.zupt_on, self.zupt_v, self.zupt_w, self.zupt_cmd_hold = zupt, zupt_v, zupt_w, zupt_cmd_hold
        self.foot_load = foot_load
        self.use_scale = use_scale
        self.scale = ScaleEstimator()
        self.Y = None                       # fused (x, y, yaw)
        self.z = 0.0
        self.R_leg = np.eye(3)              # roll/pitch from the legs (IMU attitude), yaw replaced by Y
        self.leg_prev = None                # previous leg pose (x, y, yaw), input frame
        self.leg_acc = np.zeros(2)          # leg translation accumulated in the fused frame, UNscaled (scale estimator)
        self.t_prev = None
        self.hist = deque(maxlen=hist)      # (t, Y, applied_correction_cum (3,), leg_acc(2,))
        self.applied = np.zeros(3)          # cumulative correction applied so far
        self.pending = np.zeros(3)          # correction still to feed in
        self.v_body = np.zeros(3)
        self.gyro = None                    # (t, wz_world)
        self.gyro_bias = 0.0
        self.cmd_zero_since = None
        self.cmd_seen = False
        self.feet = None
        self.lidar_t = None
        self.lidar_epoch = None
        self.offset = None                  # LiDAR frame -> fused frame (SE2), captured at epoch start
        self.bad_run = 0
        self.stationary = False
        self.stats = dict(lidar_used=0, lidar_rejected=0, lidar_suspect=0, reanchors=0, zupt_s=0.0, fallback_s=0.0,
                          leg_msgs=0)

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
        """One /go2/odom message. Returns the fused pose as (x, y, z, R (3x3), v_body (3,), wz)."""
        self.stats["leg_msgs"] += 1
        g = se2(T_leg)
        if self.Y is None:
            self.Y = g.copy()
            self.leg_prev, self.t_prev = g, t
            self.z, self.R_leg = T_leg[2, 3], T_leg[:3, :3]
            self.hist.append((t, self.Y.copy(), self.applied.copy(), self.leg_acc.copy()))
            return self.output()
        dt = max(t - self.t_prev, 1e-4)
        d = se2_between(self.leg_prev, g)                       # leg increment, body frame of the previous pose
        v_leg = np.array(v_body[:2]) if v_body is not None else d[:2] / dt
        w_leg = float(w_body) if w_body is not None else d[2] / dt
        # yaw increment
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
        c, s = math.cos(self.Y[2]), math.sin(self.Y[2])
        dx, dy = d[0], d[1]
        self.leg_acc += (c * dx - s * dy, s * dx + c * dy)
        self.Y = np.array([self.Y[0] + k * (c * dx - s * dy), self.Y[1] + k * (s * dx + c * dy), wrap(self.Y[2] + dyaw)])
        # feed in the pending correction: first order (tau) and rate limited
        speed = k * math.hypot(dx, dy) / dt
        step = self.pending * min(1.0, dt / self.tau)
        lim = (self.max_corr_v + self.max_corr_v_rel * speed) * dt
        n = math.hypot(step[0], step[1])
        if n > lim:
            step[:2] *= lim / n
        step[2] = float(np.clip(step[2], -self.max_corr_w * dt, self.max_corr_w * dt))
        self.Y = self.Y + step
        self.Y[2] = wrap(self.Y[2])
        self.pending -= step
        self.applied += step
        self.v_body = np.zeros(3) if st else np.array([k * v_leg[0], k * v_leg[1], dyaw / dt])
        if self.fallback(t):
            self.stats["fallback_s"] += dt
        self.leg_prev, self.t_prev = g, t
        self.z, self.R_leg = T_leg[2, 3], T_leg[:3, :3]
        self.hist.append((t, self.Y.copy(), self.applied.copy(), self.leg_acc.copy()))
        return self.output()

    def _hist_at(self, t):
        if not self.hist or t < self.hist[0][0] - 0.05 or t > self.hist[-1][0] + 0.2:
            return None
        ts = np.fromiter((h[0] for h in self.hist), float, len(self.hist))
        i = int(np.clip(np.searchsorted(ts, t), 0, len(ts) - 1))
        if i > 0 and abs(ts[i - 1] - t) < abs(ts[i] - t):
            i -= 1
        return self.hist[i]

    def on_lidar(self, r):
        """One LidarFrontend result (dict). The residual is measured at the scan's time against the filter's history."""
        if r.get("T") is None or self.Y is None:
            return "skip"
        h = self._hist_at(r["t"])
        if h is None:
            return "no_history"
        _, Y_t, applied_t, leg_t = h
        z = se2(r["T"])
        if r["epoch"] != self.lidar_epoch or self.offset is None or r["state"] in ("init", "reset"):
            # (re)anchor: the LiDAR frame of this epoch is placed so that it agrees with the filter now
            self.lidar_epoch = r["epoch"]
            self.offset = (Y_t, z)
            self.pending[:] = 0.0
            self.scale.reset_anchor()
            self.lidar_t = r["t"]
            self.stats["reanchors"] += 1
            return "anchor"
        Ya, za = self.offset
        zf = se2_compose(Ya, se2_between(za, z))                  # LiDAR pose in the fused frame
        self.lidar_t = r["t"]
        if r["state"] != "ok":
            key = {"suspect": "lidar_suspect", "weak": "lidar_weak"}.get(r["state"], "lidar_rejected")
            self.stats[key] = self.stats.get(key, 0) + 1
            return r["state"]
        e = np.array([zf[0] - Y_t[0], zf[1] - Y_t[1], wrap(zf[2] - Y_t[2])])
        e -= (self.applied - applied_t)                            # what has been fed in since the scan time
        e[2] = wrap(e[2])
        if math.hypot(e[0], e[1]) > self.gate_m or abs(e[2]) > self.gate_rad:
            self.bad_run += 1
            self.stats["lidar_rejected"] += 1
            if self.bad_run >= self.diverge_after:               # LiDAR frame diverged: re-anchor, keep the pose
                self.offset = None
                self.bad_run = 0
            return "gated"
        self.bad_run = 0
        self.pending = e                                           # newest residual supersedes the older one
        self.stats["lidar_used"] += 1
        if self.use_scale:
            self.scale.add(r["t"], zf[:2], leg_t)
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
                    pending_m=round(math.hypot(self.pending[0], self.pending[1]), 3),
                    pending_deg=round(math.degrees(self.pending[2]), 2),
                    applied_m=round(math.hypot(self.applied[0], self.applied[1]), 3),
                    applied_deg=round(math.degrees(self.applied[2]), 2),
                    stationary=bool(self.stationary), gyro_bias=round(self.gyro_bias, 5),
                    **{k: (round(v, 1) if isinstance(v, float) else v) for k, v in self.stats.items()})
