#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""dog_agent.py - "bo nao" chay TREN CHO cho GoVoice Studio (che do Cho that).

Vi sao chay tren cho: vong dieu khien qua Wi-Fi bi giat (1 lan quet L1 = 128 kB, odom con 4 Hz khi Wi-Fi tiet kiem
dien; memory go2-run-onboard-not-over-wifi). Nen:
  * CHO (Orin, Foxy, Python 3.8): start_stack.sh (bridge kep toc do) + dog_agent.py nay. Agent tao DUNG MOT
    RealRobotTools (nhan thuc + bo dieu khien dong bang, nhu deploy/real_trial.py), tu chay go_to_pose / move,
    chuyen dong CHI qua /go2/cmd_vel -> go2_hardware_bridge (kep --max-vx/vy/wz, StopMove sau 0.5 s). Khong SDK,
    khong LowCmd trong tien trinh nay.
  * LAPTOP (Studio): giao dien + hieu lenh (Combo/Reflex/LLM). Noi voi agent bang HTTP/JSON (cong 8790, co token):
    nhe (trang thai ~1 kB, ban do ~5-15 kB nen zlib), va KHONG phai vao DDS domain 1 cua cho (Fast DDS 3 cua laptop
    lam Cyclone 0.10 tren cho abort bridge - DEPLOY.md §9).

An toan trong agent:
  * khong co --allow-motion (che do CHI DOC): tu choi moi lenh chuyen dong (bridge cung khong --allow-motion).
  * mat lien lac voi app > --link-timeout s khi dang di: huy viec, dung (nguoi van hanh mat tam nhin).
  * /go2/status bao "blocked" (gat remote, nam, nghieng) khi dang di: huy viec (remote gianh quyen).
  * SIGUSR1 (estop qua SSH tu Studio) = huy + 3 lenh 0, van song. SIGTERM/SIGINT (start_stack.sh stop) = dung + thoat.

    # tren cho (Studio lam qua SSH; token qua bien moi truong, khong qua dong lenh)
    GOVOICE_AGENT_TOKEN=... python3 deploy/dog_agent.py --port 8790 --speed-level 0 [--allow-motion]
    # tren laptop, khong co cho (Studio GOVOICE_STUDIO_FAKE_DOG=1 tu bat):
    GOVOICE_AGENT_TOKEN=x python3 deploy/dog_agent.py --fake --host 127.0.0.1 [--allow-motion]

API (JSON; moi yeu cau can header X-Token):
  GET  /state                 vi tri, dich, quy dao, nguoi, pin/nhiet, tuoi odom/LiDAR, ket qua viec cuoi
  GET  /map                   luoi LiDAR + depth (int8 nen zlib, base64) + meta
  POST /exec {tool,args}      chay 1 viec (go_to_pose, move, move_dist, stop, action); viec moi THAY viec cu
  GET  /result?id=N           {done, result}
  POST /cancel {preempt}      huy viec dang chay (preempt=True: im lang, doi sang dich moi)
  POST /stop | /estop         huy + lenh 0
  POST /origin {x,y,yaw}      "cho dang dung o (x,y,yaw) trong khung ban do" -> xoa luoi song
  POST /controller {name}     doi bo dieu khien (chi C1 / C1~cs / B1 / B1~cs)
  POST /speed {level}         nac toc do cua bo dieu khien (<= nac bridge dang kep)
  POST /map/clear             xoa luoi song

Viet tuong thich Python 3.8 (Jetson Foxy): kiem bang deploy/py38check.py.
"""
from __future__ import print_function

import os as _os
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    _os.environ.setdefault(_v, "1")

import argparse
import base64
import json
import math
import os
import signal
import sys
import threading
import time
import zlib

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)
sys.path.insert(0, HERE)

from speed_level import LEVELS as SPEED_LEVELS, apply as apply_speed_level  # noqa: E402

C1 = "p3+geo-haz+gcv~t3~nl:ppl=32;ppl_len=0.5"
CONTROLLERS = {                       # chi cac cau hinh da kiem cho cho that (DEPLOY.md, REAL_PREREG)
    "C1": C1, "C1~cs": "p3+geo-haz+gcv~t3~nl~cs:ppl=32;ppl_len=0.5",
    "B1": "mppi~t3~nl:ppl=100;ppl_len=0.5", "B1~cs": "mppi~t3~nl~cs:ppl=100;ppl_len=0.5",
}
MOTION_TOOLS = ("go_to_pose", "go_to", "move", "move_dist", "follow", "action")


def _wrap(a):
    return (a + math.pi) % (2 * math.pi) - math.pi


def _r(v, n=3):
    return round(float(v), n)


# --------------------------------------------------------------------------- cho THAT
class RealBackend(object):
    """Mot RealRobotTools giong deploy/real_trial.py (tracker v3 tu dau, khung map = tu the luc bat agent)."""
    fake = False

    def __init__(self, a):
        import numpy as np
        os.environ["GOVOICE_CONTROLLER"] = CONTROLLERS[a.controller]   # tracker v3 tu dau (khong lan vet v2)
        import robot_ros
        from robot_real import RealRobotTools
        self.np, self.rr = np, robot_ros
        real = dict(ns="go2", odom_topic=a.odom, cloud_topic=a.cloud, imu_topic="/go2/imu/data",
                    depth_topic=a.depth_topic, base_height=0.32)
        self.r = RealRobotTools(cfg_real=real, sport=None, goto_speed=0.35, goto_turn=0.8,
                                use_depth=a.depth, shared_map=True)
        apply_speed_level(self.r, level=a.speed_level)
        self.use_stop = bool(getattr(a, "stop", False))
        self._install_stop()
        if a.cloud.endswith("merged"):
            self.r._lidar_tf = (np.eye(3), np.zeros(3))          # lidar_merge da o base_link (xem real_trial.py)
        self.status, self.status_t = {}, 0.0
        from std_msgs.msg import String
        robot_ros.RosBus.get().node.create_subscription(String, "/go2/status", self._on_status, 10)

    def _on_status(self, msg):
        try:
            self.status = json.loads(msg.data)
            self.status_t = time.monotonic()
        except ValueError:
            pass

    @property
    def grids(self):
        return self.rr.SHARED_GRID, self.rr.SHARED_DEPTH

    def odom_age(self):
        o = self.r.odom
        return None if o is None else time.monotonic() - o[3]

    def lidar_age(self):
        return time.monotonic() - self.r.local_t if self.r.local_t else None

    def status_age(self):
        return time.monotonic() - self.status_t if self.status_t else None

    def set_origin(self, x, y, yaw):
        """Dat khung ban do sao cho tu the HIEN TAI = (x, y, yaw); xoa luoi song (nhu real_trial.reset)."""
        r = self.r
        if r.odom is None:
            raise ValueError("chưa có odom")
        ox, oy, oyaw, _ = r.odom
        th = _wrap(yaw - oyaw)
        c, s = math.cos(th), math.sin(th)
        r.origin = (x - (c * ox - s * oy), y - (s * ox + c * oy), th)
        self.clear_map()

    def clear_map(self):
        for g in self.grids:
            with g.lock:
                g.ev[:] = 0

    def set_controller(self, name):
        from nav_local import BlobTracker
        cfg = CONTROLLERS[name]
        r = self.r
        r._halt()
        r.controller = cfg
        nt = BlobTracker()                       # vet cu (v2/v3) khong hop bo dieu khien moi -> KeyError('x')
        nt.mode = "v3" if "~t3" in cfg else "v2"
        r.tracker = nt
        r._ctrl, r._ctrl_goal = None, None
        r._shaper = None

    def set_speed(self, level):
        r = self.r
        r.__dict__.pop("_make_ctrl", None)
        apply_speed_level(r, level=level)
        self._install_stop()
        r._ctrl = None

    def _install_stop(self):
        """~stop (gD, deploy/stop_guard.py; du kien sua doi #5): boc ctrl khi tao; robot dung khi va cham khong tranh duoc."""
        if not getattr(self, "use_stop", False):
            return
        r = self.r
        base = r._make_ctrl

        def make():
            import stop_guard
            c = base()
            return stop_guard.wrap_ctrl(c, stop_guard.make_gd(tuple(c.vmax), tuple(c.vmin)))
        r._make_ctrl = make


# --------------------------------------------------------------------------- cho GIA (thu tren laptop)
class _Stats(object):
    pass


class FakeRobot(object):
    """Go2 gia: can ho 10 x 8 m, LiDAR 360 do (tia - doan thang), 1 nguoi di lai, dong hoc kep theo nac toc do.
    Cung giao dien voi RealRobotTools ma agent dung: map_pose, odom, grid, tracker.movers, execute, stop, ..."""

    WALLS = [  # (x0, y0, x1, y1) m
        (-2, -3, 8, -3), (8, -3, 8, 5), (8, 5, -2, 5), (-2, 5, -2, -3),          # vo nha
        (3, -3, 3, 0.2), (3, 1.4, 3, 5),                                          # vach giua, cua 1.2 m
        (3, 1.0, 5.2, 1.0), (6.4, 1.0, 8, 1.0),                                   # phong ngu
        (-2, 2.2, -0.6, 2.2),                                                     # goc bep
    ]
    BOXES = [(-1.6, 3.0, 0.9, 1.4), (0.6, -2.6, 1.6, 0.5), (5.6, 3.2, 1.8, 1.2), (4.2, -2.4, 0.8, 0.8),
             (6.8, -1.6, 0.6, 1.6), (0.2, 0.8, 1.0, 0.6)]                            # (cx, cy, sx, sy) do dac

    def __init__(self, a):
        import numpy as np
        from nav_local import OccGrid
        self.np = np
        self.label = "go2"
        self.grid = OccGrid()
        self.depth_grid = OccGrid(hit=1, miss=1, occ_thresh=3)
        self.pose = [0.0, 0.0, 0.0]
        self.cmd = (0.0, 0.0, 0.0)
        self.cmd_t = 0.0
        self.allow_motion = a.allow_motion
        self.walk = a.fake_walk and not a.allow_motion       # che do chi doc: gia lap "nguoi dat cho bang remote"
        self.level = a.speed_level
        self.controller = CONTROLLERS[a.controller]
        self.origin = (0.0, 0.0, 0.0)
        self.state = "chờ lệnh"
        self.goal = None
        self.last_path, self.local_traj = [], []
        self.preempted = False
        self._cancel = threading.Event()
        self._motion = threading.Lock()
        self.local_t = 0.0
        self.odom = None
        self.person = [5.0, -1.0, 0.0, 0.45]                  # x, y, pha, toc do
        self.tracker = self
        self.battery = 87.0
        self.temp = 38.0
        self.last_stats = {}
        segs = list(self.WALLS)
        for cx, cy, sx, sy in self.BOXES:
            x0, x1, y0, y1 = cx - sx / 2, cx + sx / 2, cy - sy / 2, cy + sy / 2
            segs += [(x0, y0, x1, y0), (x1, y0, x1, y1), (x1, y1, x0, y1), (x0, y1, x0, y0)]
        self.segs = np.array(segs, float)
        n = 360
        ang = np.linspace(-math.pi, math.pi, n, endpoint=False)
        self.ray_dirs = np.stack([np.cos(ang), np.sin(ang)], 1)
        self.walk_pts = [(1.5, -1.5), (1.5, 3.8), (-1.0, 4.4), (-0.2, 1.8), (-1.2, 1.4), (-1.2, -1.5), (0.0, -1.8),
                         (2.3, 0.8), (3.6, 0.6), (5.8, 0.4), (5.8, 2.0), (7.3, 2.0), (7.3, 4.3), (4.0, 4.3), (3.6, 1.8),
                         (5.8, 2.0), (5.8, 0.4), (5.0, -1.0), (6.0, -2.6), (4.2, -1.4), (3.6, 0.6), (2.3, 0.8),
                         (0.0, 0.0)]                          # vong "dat bang remote" quanh nha, cach tuong >= 0.25 m
        self.walk_i = 0
        threading.Thread(target=self._loop, daemon=True).start()

    # -- the gioi
    def _cast(self, ox, oy):
        """Khoang cach toi vat gan nhat theo moi tia (tuong + do dac + nguoi)."""
        np = self.np
        d = self.ray_dirs
        s = self.segs
        ax, ay = s[:, 0] - ox, s[:, 1] - oy
        ex, ey = s[:, 2] - s[:, 0], s[:, 3] - s[:, 1]
        den = d[:, 0:1] * ey[None] - d[:, 1:2] * ex[None]
        with np.errstate(divide="ignore", invalid="ignore"):
            t = (ax[None] * ey[None] - ay[None] * ex[None]) / den
            u = (ax[None] * d[:, 1:2] - ay[None] * d[:, 0:1]) / den
        ok = (np.abs(den) > 1e-9) & (t > 0) & (u >= 0) & (u <= 1)
        t = np.where(ok, t, np.inf).min(1)
        px, py = self.person[0] - ox, self.person[1] - oy             # nguoi: hinh tron 0.25 m
        b = d[:, 0] * px + d[:, 1] * py
        c = px * px + py * py - 0.25 ** 2
        disc = b * b - c
        tp = np.where((disc > 0) & (b > 0), b - np.sqrt(np.maximum(disc, 0)), np.inf)
        return np.minimum(t, tp)

    def _blocked(self, x, y):
        np = self.np
        s = self.segs
        ex, ey = s[:, 2] - s[:, 0], s[:, 3] - s[:, 1]
        L2 = np.maximum(ex * ex + ey * ey, 1e-9)
        t = np.clip(((x - s[:, 0]) * ex + (y - s[:, 1]) * ey) / L2, 0, 1)
        dx, dy = s[:, 0] + t * ex - x, s[:, 1] + t * ey - y
        return float(np.sqrt(dx * dx + dy * dy).min()) < 0.22

    def _loop(self):
        np = self.np
        dt, k = 0.05, 0
        while True:
            t0 = time.monotonic()
            vx, vy, wz = self.cmd if t0 - self.cmd_t < 0.5 else (0.0, 0.0, 0.0)   # bridge: dung sau 0.5 s
            if self.walk:
                vx, vy, wz = self._walk_cmd()
            cx, cy, cw = SPEED_LEVELS[self.level]
            vx, vy, wz = max(-0.2, min(cx, vx)), max(-cy, min(cy, vy)), max(-cw, min(cw, wz))
            x, y, th = self.pose
            nx = x + (vx * math.cos(th) - vy * math.sin(th)) * dt
            ny = y + (vx * math.sin(th) + vy * math.cos(th)) * dt
            if not self._blocked(nx, ny):
                self.pose[0], self.pose[1] = nx, ny
            self.pose[2] = _wrap(th + wz * dt)
            p = self.person                                         # nguoi di lai giua (5, -1) va (5, 4)... cua phong
            p[2] += dt * p[3] / 5.0
            p[0], p[1] = 5.0 + 1.6 * math.sin(p[2] * 0.7), 1.5 + 2.2 * math.sin(p[2])
            self.odom = (self.pose[0], self.pose[1], self.pose[2], t0)
            moving = abs(vx) + abs(vy) + abs(wz) > 0.02
            self.battery = max(5.0, self.battery - dt * (0.004 if moving else 0.001))
            self.temp += dt * ((0.02 if moving else -0.01) if 36 < self.temp < 62 else 0.0)
            if k % 2 == 0:                                          # LiDAR 10 Hz
                rng = self._cast(self.pose[0], self.pose[1])
                hit = rng < 6.0
                mx, my, _ = self.map_pose()
                ang = np.arctan2(self.ray_dirs[:, 1], self.ray_dirs[:, 0]) + self.origin[2]
                pts = np.stack([mx + rng[hit] * np.cos(ang[hit]), my + rng[hit] * np.sin(ang[hit])], 1)
                self.grid.integrate(mx, my, pts, max_range=5.0, clear_range=4.0)
                self.grid.decay(period=1.0)
                self.local_t = time.monotonic()
            k += 1
            time.sleep(max(0.0, dt - (time.monotonic() - t0)))

    def _walk_cmd(self):
        tx, ty = self.walk_pts[self.walk_i]
        x, y, th = self.pose
        if math.hypot(tx - x, ty - y) < 0.3:
            self.walk_i = (self.walk_i + 1) % len(self.walk_pts)
            return 0.0, 0.0, 0.0
        err = _wrap(math.atan2(ty - y, tx - x) - th)
        return (0.0 if abs(err) > 0.6 else 0.35), 0.0, max(-0.8, min(0.8, 2.0 * err))

    # -- giao dien giong RealRobotTools
    def map_pose(self):
        if self.odom is None:
            return None
        x, y, yaw, _ = self.odom
        ox, oy, oyaw = self.origin
        c, s = math.cos(oyaw), math.sin(oyaw)
        return ox + c * x - s * y, oy + s * x + c * y, _wrap(oyaw + yaw)

    def movers(self):
        pr = self.person
        ox, oy, oyaw = self.origin
        c, s = math.cos(oyaw), math.sin(oyaw)
        return [{"p": (ox + c * pr[0] - s * pr[1], oy + s * pr[0] + c * pr[1]), "v": (0.3, 0.2)}]

    def free_distance(self, ux, uy, margin=0.08):
        x, y, _ = self.pose
        best = 9.9
        for d in [i * 0.05 for i in range(1, 120)]:
            if self._blocked(x + ux * d, y + uy * d):
                best = d
                break
        return max(0.0, best - 0.3)

    def _twist(self, vx=0.0, vy=0.0, wz=0.0):
        if self.allow_motion:                 # bridge che do chi doc bo qua /go2/cmd_vel
            self.cmd, self.cmd_t = (float(vx), float(vy), float(wz)), time.monotonic()

    def _halt(self):
        self._twist(0.0, 0.0, 0.0)

    def stop(self):
        self._cancel.set()
        self._halt()
        return "[go2] Da dung."

    def execute(self, act):
        tool = (act.get("tool") or "").lower()
        a = act.get("args") or {}
        if tool == "go_to_pose":
            return self.go_to_pose(float(a["x"]), float(a["y"]), a.get("yaw"), a.get("name", "diem do"),
                                   float(a.get("tol", 0.2)))
        if tool in ("move", "move_dist"):
            return self.move(float(a.get("vx", 0)), float(a.get("vy", 0)), float(a.get("vyaw", 0)),
                             float(a.get("duration", 2.0)))
        if tool == "stop":
            return self.stop()
        if tool == "action":
            return "[go2] (khong co SportClient) bo qua dong tac '%s'" % a.get("name", "")
        return "[go2] tool la: %s (bo qua)" % tool

    def move(self, vx, vy, vyaw, duration):
        self._cancel.clear()
        with self._motion:
            self.state = "đi theo lệnh"
            t_end = time.monotonic() + max(0.1, min(60.0, duration))
            while time.monotonic() < t_end and not self._cancel.is_set():
                self._twist(vx, vy, vyaw)
                time.sleep(0.05)
            self._halt()
            self.state = "chờ lệnh"
        return "[go2] Da di theo thoi gian (%.1fs)" % duration

    def go_to_pose(self, gx, gy, gyaw=None, name="diem do", tol=0.2):
        from nav_local import lookahead, plan
        if self.odom is None:
            return "[go2] chua nhan odom"
        self._cancel.clear()
        t0 = time.monotonic()
        x, y, _ = self.map_pose()
        deadline = t0 + 40.0 + 4.0 * math.hypot(gx - x, gy - y) / 0.3
        cx, _, cw = SPEED_LEVELS[self.level]
        with self._motion:
            self.goal, self.state = (gx, gy), "đi tới %s" % name
            path, t_plan, why = None, 0.0, "bi dung"
            try:
                while not self._cancel.is_set():
                    now = time.monotonic()
                    if now > deadline:
                        why = "het gio"
                        break
                    x, y, th = self.map_pose()
                    if math.hypot(gx - x, gy - y) < tol:
                        why = "ok"
                        break
                    if path is None or now - t_plan > 1.0:
                        path, _w = plan(self.grid, (x, y), (gx, gy), lethal=0.30, soft=0.7)
                        t_plan = now
                        if path:
                            self.last_path = [(float(a), float(b)) for a, b in path]
                    tx, ty = gx, gy
                    if path:
                        (tx, ty), _k = lookahead(path, x, y, 0.5)
                    err = _wrap(math.atan2(ty - y, tx - x) - th)
                    wz = max(-cw, min(cw, 2.0 * err))
                    vx = 0.0 if abs(err) > 0.8 else min(cx, 0.6) * math.cos(err)
                    self.local_traj = [(x + i * 0.12 * math.cos(th + err * i / 8), y + i * 0.12 * math.sin(th + err * i / 8))
                                       for i in range(9)]
                    self._twist(vx, 0.0, wz)
                    time.sleep(0.1)
                if why == "ok" and gyaw is not None:
                    while not self._cancel.is_set():
                        e = _wrap(float(gyaw) - self.map_pose()[2])
                        if abs(e) < 0.08:
                            break
                        self._twist(0.0, 0.0, max(-cw, min(cw, 1.5 * e)))
                        time.sleep(0.1)
            finally:
                self._halt()
                self.goal, self.state, self.local_traj = None, "chờ lệnh", []
        if why != "ok":
            if self.preempted:
                self.preempted = False
                return "[go2] bo '%s', doi sang dich moi" % name
            return "[go2] go_to '%s' THAT BAI: %s" % (name, why)
        x, y, _ = self.map_pose()
        return "[go2] Da toi '%s' (lech %.2f m, %.0f s)" % (name, math.hypot(x - gx, y - gy), time.monotonic() - t0)


class FakeBackend(object):
    fake = True

    def __init__(self, a):
        self.r = FakeRobot(a)
        self.a = a

    @property
    def grids(self):
        return self.r.grid, self.r.depth_grid

    @property
    def status(self):
        r = self.r
        return {"battery_pct": int(r.battery), "motor_temp_max": int(r.temp), "body_height": 0.32,
                "blocked": "", "mode": "fake"}

    def odom_age(self):
        return 0.02

    def lidar_age(self):
        return time.monotonic() - self.r.local_t if self.r.local_t else None

    def status_age(self):
        return 0.1

    def set_origin(self, x, y, yaw):
        r = self.r
        ox, oy, oyaw, _ = r.odom
        th = _wrap(yaw - oyaw)
        c, s = math.cos(th), math.sin(th)
        r.origin = (x - (c * ox - s * oy), y - (s * ox + c * oy), th)
        self.clear_map()

    def clear_map(self):
        for g in self.grids:
            with g.lock:
                g.ev[:] = 0

    def set_controller(self, name):
        self.r.controller = CONTROLLERS[name]

    def set_speed(self, level):
        self.r.level = level


# --------------------------------------------------------------------------- agent
class Agent(object):
    def __init__(self, a, backend):
        self.a = a
        self.b = backend
        self.r = backend.r
        self.boot = "%x" % int(time.time() * 1000)
        self.started = time.time()
        self.level = a.speed_level
        self.controller = a.controller
        self.job = None                      # (id, thread)
        self.jid = 0
        self.results = {}
        self.last_result = ""
        self.last_seen = time.monotonic()
        self.lock = threading.Lock()
        self.note = ""                       # ly do dung gan nhat (watchdog, remote, estop)
        self.estopped = False
        threading.Thread(target=self._watchdog, daemon=True).start()

    # -- viec
    def busy(self):
        j = self.job
        return j is not None and j[1].is_alive()

    def _cancel(self, preempt=False, wait=2.0):
        j = self.job
        if j is None or not j[1].is_alive():
            return
        if preempt and getattr(self.r, "goal", None) is not None:
            self.r.preempted = True
        self.r._cancel.set()
        j[1].join(wait)

    def exec_(self, act):
        tool = (act.get("tool") or "").lower()
        if tool in MOTION_TOOLS and not self.a.allow_motion:
            return {"ok": False, "msg": "Chó đang ở chế độ chỉ đọc: khởi động lại ở chế độ chuyển động"}
        if tool in MOTION_TOOLS:
            st = self.b.status if isinstance(self.b.status, dict) else {}
            if st.get("blocked"):
                return {"ok": False, "msg": "Bridge đang chặn: %s" % st.get("blocked")}
            age = self.b.odom_age()
            if age is None or age > 0.5:
                return {"ok": False, "msg": "Odom cũ hoặc chưa có: không cho chạy"}
        with self.lock:
            self._cancel(preempt=True)
            self.jid += 1
            jid = self.jid
            self.estopped = False
            self.note = ""

            def run():
                try:
                    res = self.r.execute(act)
                except Exception as e:                       # noqa: BLE001
                    self.r._halt()
                    res = "[go2] LOI khi chay %s: %r" % (tool, e)
                self.results[jid] = res
                self.last_result = res
                print("[agent] #%d %s -> %s" % (jid, tool, res))
                for k in list(self.results):
                    if k < jid - 20:
                        self.results.pop(k, None)
            t = threading.Thread(target=run, daemon=True)
            self.job = (jid, t)
            t.start()
        print("[agent] #%d %s %s" % (jid, tool, json.dumps(act.get("args") or {}, ensure_ascii=False)))
        return {"ok": True, "id": jid}

    def stop(self, why="", estop=False):
        self.r.stop()                                  # huy + 3 lenh 0 (RealRobotTools._halt)
        if why:
            self.note = why
            print("[agent] DUNG: %s" % why)
        if estop:
            self.estopped = True
            threading.Thread(target=lambda: [self.r._halt() or time.sleep(0.1) for _ in range(5)], daemon=True).start()

    def _watchdog(self):
        while True:
            time.sleep(0.2)
            if not self.busy():
                continue
            if time.monotonic() - self.last_seen > self.a.link_timeout:
                self.stop("mất liên lạc với app %.0f s" % self.a.link_timeout)
                continue
            st = self.b.status if isinstance(self.b.status, dict) else {}
            if st.get("blocked") and getattr(self.r, "goal", None) is not None:
                self.stop("bridge chặn: %s (remote giành quyền?)" % st.get("blocked"))

    # -- trang thai
    def state(self):
        r = self.r
        p = r.map_pose()
        free = None
        if p is not None:
            try:
                d = float(r.free_distance(math.cos(p[2]), math.sin(p[2])))
                free = round(min(d, 9.9), 2) if math.isfinite(d) else 9.9
            except Exception:                              # noqa: BLE001
                free = None
        people = []
        try:
            for tr in r.tracker.movers():
                people.append({"x": _r(tr["p"][0], 2), "y": _r(tr["p"][1], 2),
                               "vx": _r(tr["v"][0], 2), "vy": _r(tr["v"][1], 2)})
        except Exception:                                  # noqa: BLE001
            pass
        goal = getattr(r, "goal", None)
        g = self.b.grids[0]
        st = self.b.status if isinstance(self.b.status, dict) else {}
        try:
            load = os.getloadavg()[0]
        except OSError:
            load = None
        return {
            "ok": True, "t": time.time(), "boot": self.boot, "uptime": time.time() - self.started,
            "fake": self.b.fake, "motion": bool(self.a.allow_motion), "speed_level": self.level,
            "controller": self.controller,
            "pose": [_r(p[0]), _r(p[1]), _r(p[2])] if p else None,
            "odom_age": self.b.odom_age(), "lidar_age": self.b.lidar_age(), "status_age": self.b.status_age(),
            "state": getattr(r, "state", ""), "goal": [_r(goal[0], 2), _r(goal[1], 2)] if goal else None,
            "path": [[_r(a, 2), _r(b, 2)] for a, b in (getattr(r, "last_path", None) or [])] if goal else [],
            "local": [[_r(a, 2), _r(b, 2)] for a, b in (getattr(r, "local_traj", None) or [])] if goal else [],
            "busy": self.busy(), "job": self.job[0] if self.job else 0, "last_result": self.last_result,
            "free": free, "people": people, "status": st, "note": self.note, "estopped": self.estopped,
            "map_ver": int(getattr(g, "_last_decay", 0.0) * 10), "load": load,
        }

    def map_payload(self):
        np = __import__("numpy")
        g, d = self.b.grids
        out = {"res": float(g.res), "x0": float(g.x0), "y0": float(g.y0), "nx": int(g.nx), "ny": int(g.ny)}
        for key, grid in (("ev", g), ("dev", d)):
            with grid.lock:
                a = np.clip(grid.ev, -127, 127).astype(np.int8)
            out[key] = base64.b64encode(zlib.compress(a.tobytes(), 1)).decode("ascii")
        out["thresh"], out["dthresh"] = int(g.thresh), int(d.thresh)
        return out


def make_handler(agent, token):
    try:
        from http.server import BaseHTTPRequestHandler
    except ImportError:                                    # pragma: no cover
        raise

    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *aa):                        # im lang (5 yeu cau/giay)
            pass

        def _send(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def _auth(self):
            from urllib.parse import parse_qs, urlparse
            q = parse_qs(urlparse(self.path).query)
            t = self.headers.get("X-Token") or (q.get("token") or [""])[0]
            if not token or t != token:
                self._send(401, {"ok": False, "msg": "sai token"})
                return None
            agent.last_seen = time.monotonic()
            return q

        def _body(self):
            n = int(self.headers.get("Content-Length") or 0)
            if not n:
                return {}
            try:
                return json.loads(self.rfile.read(n).decode("utf-8"))
            except ValueError:
                return {}

        def do_GET(self):
            q = self._auth()
            if q is None:
                return
            path = self.path.split("?")[0]
            try:
                if path == "/state":
                    return self._send(200, agent.state())
                if path == "/map":
                    return self._send(200, agent.map_payload())
                if path == "/result":
                    jid = int((q.get("id") or ["0"])[0])
                    if jid in agent.results:
                        return self._send(200, {"done": True, "result": agent.results[jid]})
                    running = agent.job is not None and agent.job[0] == jid and agent.busy()
                    return self._send(200, {"done": not running,
                                            "result": "" if running else "[go2] (việc bị thay bằng việc khác)"})
                return self._send(404, {"ok": False})
            except Exception as e:                         # noqa: BLE001
                return self._send(500, {"ok": False, "msg": repr(e)})

        def do_POST(self):
            q = self._auth()
            if q is None:
                return
            path = self.path.split("?")[0]
            b = self._body()
            try:
                if path == "/exec":
                    return self._send(200, agent.exec_(b))
                if path == "/cancel":
                    agent._cancel(preempt=bool(b.get("preempt")), wait=0.0)
                    return self._send(200, {"ok": True})
                if path in ("/stop", "/estop"):
                    agent.stop(b.get("why") or ("E-STOP từ Studio" if path == "/estop" else ""), estop=path == "/estop")
                    return self._send(200, {"ok": True})
                if path == "/origin":
                    if agent.busy():
                        return self._send(200, {"ok": False, "msg": "Chó đang chạy: dừng trước"})
                    agent.b.set_origin(float(b["x"]), float(b["y"]), float(b.get("yaw", 0.0)))
                    print("[agent] goc ban do: cho dang o (%.2f, %.2f, %.2f)" % (b["x"], b["y"], b.get("yaw", 0.0)))
                    return self._send(200, {"ok": True})
                if path == "/map/clear":
                    agent.b.clear_map()
                    return self._send(200, {"ok": True})
                if path == "/controller":
                    name = b.get("name")
                    if name not in CONTROLLERS:
                        return self._send(200, {"ok": False, "msg": "Chó thật chỉ dùng C1, C1~cs, B1, B1~cs"})
                    if agent.busy():
                        return self._send(200, {"ok": False, "msg": "Chó đang chạy: dừng trước"})
                    agent.b.set_controller(name)
                    agent.controller = name
                    return self._send(200, {"ok": True})
                if path == "/speed":
                    lv = int(b.get("level", 0))
                    if lv not in SPEED_LEVELS or lv > agent.a.speed_level:
                        return self._send(200, {"ok": False, "msg": "Bridge đang kẹp nấc %d: muốn nhanh hơn phải "
                                                                    "khởi động lại trên chó" % agent.a.speed_level})
                    agent.b.set_speed(lv)
                    agent.level = lv
                    return self._send(200, {"ok": True})
                return self._send(404, {"ok": False})
            except Exception as e:                         # noqa: BLE001
                return self._send(500, {"ok": False, "msg": repr(e)})

    return H


def main():
    ap = argparse.ArgumentParser(description="GoVoice Studio - agent tren cho")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8790)
    ap.add_argument("--allow-motion", action="store_true", help="cho phep lenh chuyen dong (bridge phai --allow-motion)")
    ap.add_argument("--speed-level", type=int, default=0, choices=sorted(SPEED_LEVELS),
                    help="PHAI trung LEVEL cua start_stack.sh")
    ap.add_argument("--controller", default="C1~cs", choices=sorted(CONTROLLERS))
    ap.add_argument("--stop", action="store_true", help="lop dung gD: robot dung khi tinh ra va cham khong tranh duoc (du kien sua doi #5)")
    ap.add_argument("--cloud", default="/go2/lidar/points")
    ap.add_argument("--odom", default="/go2/odom", choices=("/go2/odom", "/go2/odom/fused"),
                    help="vi tri cho bo dieu khien: /go2/odom (chan+IMU Unitree, mac dinh) hoac /go2/odom/fused "
                         "(LiDAR L1 + chan, deploy/loc_*; start_stack FUSED=1; sua doi #4 REAL_PREREG, du thao)")
    ap.add_argument("--depth", action="store_true", help="dung D435i (start_stack DEPTH=1)")
    ap.add_argument("--depth-topic", default="/camera/camera/depth/image_rect_raw")
    ap.add_argument("--link-timeout", type=float, default=3.0, help="s khong nghe app khi dang di -> dung")
    ap.add_argument("--fake", action="store_true", help="cho GIA (thu tren laptop, khong ROS)")
    ap.add_argument("--fake-walk", type=int, default=1, help="cho gia o che do chi doc: tu di vong (gia lap remote)")
    a = ap.parse_args()
    token = os.environ.get("GOVOICE_AGENT_TOKEN", "")
    if not token:
        sys.exit("thieu GOVOICE_AGENT_TOKEN (Studio dat khi khoi dong)")
    backend = FakeBackend(a) if a.fake else RealBackend(a)
    agent = Agent(a, backend)

    def on_usr1(*_):
        agent.stop("E-STOP qua SSH", estop=True)

    def on_term(*_):
        agent.stop("tắt agent")
        time.sleep(0.2)
        os._exit(0)
    signal.signal(signal.SIGUSR1, on_usr1)
    signal.signal(signal.SIGTERM, on_term)
    signal.signal(signal.SIGINT, on_term)
    try:
        from http.server import ThreadingHTTPServer
    except ImportError:                                     # Python < 3.7
        from http.server import HTTPServer
        from socketserver import ThreadingMixIn

        class ThreadingHTTPServer(ThreadingMixIn, HTTPServer):
            daemon_threads = True
    srv = ThreadingHTTPServer((a.host, a.port), make_handler(agent, token))
    srv.daemon_threads = True
    print("[agent] %s, cong %d, %s, nac %d, %s" % ("CHO GIA" if a.fake else "cho that", a.port,
                                                  "CHUYEN DONG" if a.allow_motion else "CHI DOC", a.speed_level,
                                                  a.controller))
    srv.serve_forever()


if __name__ == "__main__":
    main()
