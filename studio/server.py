#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
GoVoice Studio — backend.

Mot tien trinh Python nho (FastAPI + WebSocket) dung giua giao dien va GoVoice:
  - bat / tat mo phong Gazebo (ros2 launch go2_voice voice_sim.launch.py) va llama-server
  - chay CHINH pipeline GoVoice (Combo/Reflex/LLM -> SafetyGuard -> executor -> robot)
    trong tien trinh nay: go phim tu app, noi qua mic, E-STOP
  - day trang thai 5 lan/giay: vi tri robot, duong di, nguoi, he thong (CPU/GPU/RAM)
  - ban do robot tu ve (LiDAR + D435i) thanh anh PNG 1 lan/giay

Giao dien (studio/web) chi VE, khong tinh gi nang -> mo bang cua so app, trinh duyet
laptop hay dien thoai deu duoc.

    # can ROS da source (rclpy); app desktop tu lam viec nay
    python3 studio/server.py --port 8765               # mo phong tren laptop
    python3 studio/server.py --real --host 0.0.0.0     # chay TREN CHO (Jetson), app noi tu xa

Viet tuong thich Python 3.8 (Jetson Foxy).
"""

import os as _os
# Ma tran NHO (MPPI, policy RL): BLAS nhieu luong tranh CPU nhau -> cham 10-25 lan.
# Dat 1 luong TRUOC khi import numpy (do 21/11: forward MLP 37.6 ms -> 1.5 ms).
for _v in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    _os.environ.setdefault(_v, "1")

import argparse
import collections
import io
import json
import math
import os
import secrets
import signal
import subprocess
import sys
import threading
import time
import urllib.request

STUDIO = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("GOVOICE_HOME") or os.path.dirname(STUDIO)
WEB = os.path.join(STUDIO, "web")
sys.path.insert(0, ROOT)
os.chdir(ROOT)                        # config.yaml dung duong dan tuong doi (models/piper, ...)

CONF_DIR = os.path.expanduser("~/.config/govoice-studio")
VERSION = "0.3.0"


# --------------------------------------------------------------------------- nhat ky
class Feed:
    """Moi dong in ra cua GoVoice (Ban:, Go:, Nghe:, ✅ ...) -> giao dien doc theo seq."""

    def __init__(self, maxlen=3000):
        self.lines = collections.deque(maxlen=maxlen)
        self.seq = 0
        self.lock = threading.Lock()

    def add(self, src, text):
        with self.lock:
            self.seq += 1
            self.lines.append({"seq": self.seq, "t": time.time(), "src": src, "text": text})

    def since(self, seq, limit=200):
        with self.lock:
            out = [l for l in self.lines if l["seq"] > seq]
        return out[-limit:]


FEED = Feed()


class Tee(io.TextIOBase):
    def __init__(self, orig, feed, src="app"):
        self.orig, self.feed, self.src = orig, feed, src
        self.buf = ""
        self.lock = threading.Lock()

    def write(self, s):
        try:
            self.orig.write(s)
        except Exception:                                     # noqa: BLE001
            pass
        with self.lock:
            self.buf += s
            while "\n" in self.buf:
                line, self.buf = self.buf.split("\n", 1)
                if line.strip():
                    self.feed.add(self.src, line.rstrip())
        return len(s)

    def flush(self):
        try:
            self.orig.flush()
        except Exception:                                     # noqa: BLE001
            pass


# --------------------------------------------------------------------------- tien trinh con
def _pkill(patterns):
    """pkill theo mau co ngoac [] -> khong bao gio tu giet chinh lenh pkill/shell nay."""
    for p in patterns:
        subprocess.call(["pkill", "-9", "-f", p], stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL)


def _pgrep(pattern):
    try:
        return subprocess.call(["pgrep", "-f", pattern], stdout=subprocess.DEVNULL,
                               stderr=subprocess.DEVNULL) == 0
    except Exception:                                         # noqa: BLE001
        return False


SIM_LEFTOVERS = ["gz[ ]sim", "gz-sim-[m]ain", "ros_gz_[b]ridge", "parameter_[b]ridge",
                 "quadruped_[c]ontroller", "state_[e]stimation_node", "ekf_[n]ode",
                 "robot_state_[p]ublisher", "controller_[m]anager", "static_transform_[p]ublisher",
                 "ros2 launch go2_voice voice[_]sim"]


class Proc:
    def __init__(self, name, external_pattern=None):
        self.name = name
        self.p = None
        self.tail = collections.deque(maxlen=400)
        self.started_at = None
        self.args = {}
        self.external_pattern = external_pattern

    def running(self):
        return self.p is not None and self.p.poll() is None

    def external(self):
        return (not self.running() and self.external_pattern is not None
                and _pgrep(self.external_pattern))

    def start(self, cmd, args=None, env=None):
        if self.running():
            return False
        self.tail.clear()
        self.tail.append("$ " + " ".join(cmd))
        self.p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL, start_new_session=True,
                                  env=env or os.environ.copy(), cwd=ROOT)
        self.started_at = time.time()
        self.args = dict(args or {})
        threading.Thread(target=self._read, daemon=True).start()
        FEED.add("sys", f"Đã bật {self.name}")
        return True

    def _read(self):
        p = self.p
        for raw in iter(p.stdout.readline, b""):
            self.tail.append(raw.decode("utf-8", "replace").rstrip())
        code = p.wait()
        if p is self.p:
            FEED.add("sys", f"{self.name} đã dừng (mã {code})")

    def stop(self, leftovers=()):
        p = self.p
        if p is not None and p.poll() is None:
            try:
                os.killpg(p.pid, signal.SIGINT)
                p.wait(timeout=10)
            except Exception:                                 # noqa: BLE001
                try:
                    os.killpg(p.pid, signal.SIGKILL)
                except Exception:                             # noqa: BLE001
                    pass
        if leftovers:
            _pkill(leftovers)
        self.p = None
        return True

    def info(self):
        return {"running": self.running(), "external": self.external(),
                "uptime": (time.time() - self.started_at) if self.running() else 0,
                "args": self.args}


def _first(paths):
    for p in paths:
        p = os.path.expanduser(p)
        if os.path.exists(p):
            return p
    return None


def llama_bin():
    return _first([os.environ.get("GOVOICE_LLAMA", ""),
                   os.path.join(ROOT, "NhanHuynh/go2_jetson_demo/llama.cpp/build-cuda/bin/llama-server"),
                   os.path.join(ROOT, "NhanHuynh/go2_jetson_demo/llama.cpp/build/bin/llama-server"),
                   "~/llama.cpp/build-cuda/bin/llama-server", "~/llama.cpp/build/bin/llama-server"])


def list_models():
    out = []
    for d in (os.path.join(ROOT, "finetune"), os.path.join(ROOT, "NhanHuynh/go2_jetson_demo"),
              os.path.expanduser("~/models")):
        if os.path.isdir(d):
            for f in sorted(os.listdir(d)):
                if f.endswith(".gguf") and "f16" not in f:
                    p = os.path.join(d, f)
                    out.append({"path": p, "name": f, "mb": round(os.path.getsize(p) / 1e6)})
    out.sort(key=lambda m: ("v2" not in m["name"], "govoice" not in m["name"], m["name"]))
    return out


def llm_healthy(port=8080):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=0.4) as r:
            return b"ok" in r.read()
    except Exception:                                         # noqa: BLE001
        return False


# --------------------------------------------------------------------------- ban do quet
MAP_DIR = os.path.join(ROOT, "maps")


class ScanMap:
    """Ban do QUET, khong phai dan.

    Ban do song cua robot (nav_local.OccGrid) co y quen dan: vet nguoi di qua phai mat
    sau vai giay de robot khong ne bong ma. Nhung nhu vay quet xong thi tuong o xa cung mo
    mat. Lop nay gom ban do song moi giay thanh 1 ban do BEN: o thay la vat thi +1, thay
    trong thi -0.4. Tuong (thay lai lien tuc) dung mai; vet nguoi bi xoa khi robot thay
    cho do trong tro lai. Dung de VE, KIEM TRA diem cham, va LUU file (dinh dang ROS
    map_server: .pgm + .yaml, mo duoc bang RViz/Nav2)."""

    WALL = 2.0

    def __init__(self):
        self.L = None
        self.meta = None
        self.lock = threading.Lock()
        self.name = None
        self.frozen = False          # True: khong cong them (da mo ban do cu / dung quet) - ban do song van ve chong len

    def _ensure(self, g):
        import numpy as np
        meta = {"res": float(g.res), "x0": float(g.x0), "y0": float(g.y0),
                "nx": int(g.nx), "ny": int(g.ny)}
        if self.L is None or self.meta != meta:
            self.L = np.full((g.ny, g.nx), np.nan, np.float32)
            self.meta = meta

    def update(self, g, d):
        import numpy as np
        if self.frozen and self.L is not None:
            return
        with g.lock:
            ev = g.ev.copy()
        with d.lock:
            evd = d.ev.copy()
        occ = (ev >= g.thresh) | (evd >= d.thresh)
        free = ((ev < 0) | (evd < 0)) & ~occ
        with self.lock:
            self._ensure(g)
            L = self.L
            new = np.isnan(L) & (occ | free)
            L[new] = 0.0
            L[occ] += 1.0
            L[free] -= 0.4
            np.clip(L, -4.0, 8.0, out=L)

    def cell(self, x, y):
        m = self.meta
        return int((y - m["y0"]) // m["res"]), int((x - m["x0"]) // m["res"])

    def state_at(self, x, y, radius=0.0):
        """'wall' | 'free' | 'unknown' | 'outside' quanh (x, y)."""
        import numpy as np
        with self.lock:
            if self.L is None:
                return "unknown"
            r, c = self.cell(x, y)
            m = self.meta
            if not (0 <= r < m["ny"] and 0 <= c < m["nx"]):
                return "outside"
            n = int(math.ceil(radius / m["res"]))
            win = self.L[max(r - n, 0):r + n + 1, max(c - n, 0):c + n + 1]
            if np.any(win >= self.WALL):
                return "wall"
            v = self.L[r, c]
            return "unknown" if np.isnan(v) else ("free" if v < self.WALL else "wall")

    def clear(self):
        with self.lock:
            self.L = None
            self.name = None
            self.frozen = False

    def save(self, name):
        import numpy as np
        os.makedirs(MAP_DIR, exist_ok=True)
        safe = "".join(ch for ch in name if ch.isalnum() or ch in "-_ ").strip().replace(" ", "_")
        if not safe:
            raise ValueError("tên bản đồ trống")
        with self.lock:
            if self.L is None:
                raise ValueError("chưa có bản đồ (robot chưa khảo sát khu vực)")
            L, m = self.L.copy(), dict(self.meta)
        img = np.full(L.shape, 205, np.uint8)                       # chua biet
        img[~np.isnan(L) & (L < self.WALL)] = 254                    # trong
        img[~np.isnan(L) & (L >= self.WALL)] = 0                     # vat
        img = img[::-1]                                              # hang 0 = y lon nhat
        base = os.path.join(MAP_DIR, safe)
        with open(base + ".pgm", "wb") as f:
            f.write(f"P5\n# GoVoice Studio\n{img.shape[1]} {img.shape[0]}\n255\n".encode())
            f.write(img.tobytes())
        with open(base + ".yaml", "w") as f:
            f.write(f"image: {safe}.pgm\nmode: trinary\nresolution: {m['res']}\n"
                    f"origin: [{m['x0']}, {m['y0']}, 0.0]\nnegate: 0\n"
                    f"occupied_thresh: 0.65\nfree_thresh: 0.25\n")
        np.savez_compressed(base + ".npz", L=L, **{k: v for k, v in m.items()})
        self.name = safe
        return safe

    def load(self, name, g):
        """Nap ban do da luu (cung do phan giai) vao dung toa do; phan ngoai luoi bo qua."""
        import numpy as np
        z = np.load(os.path.join(MAP_DIR, name + ".npz"))
        if abs(float(z["res"]) - float(g.res)) > 1e-6:
            raise ValueError("bản đồ khác độ phân giải")
        with self.lock:
            self._ensure(g)
            L = np.full_like(self.L, np.nan)
            src = z["L"]
            dc = int(round((float(z["x0"]) - self.meta["x0"]) / g.res))
            dr = int(round((float(z["y0"]) - self.meta["y0"]) / g.res))
            r0, c0 = max(dr, 0), max(dc, 0)
            r1, c1 = min(dr + src.shape[0], L.shape[0]), min(dc + src.shape[1], L.shape[1])
            if r1 > r0 and c1 > c0:
                L[r0:r1, c0:c1] = src[r0 - dr:r1 - dr, c0 - dc:c1 - dc]
            self.L = L
            self.name = name

    @staticmethod
    def list():
        if not os.path.isdir(MAP_DIR):
            return []
        out = []
        for f in sorted(os.listdir(MAP_DIR)):
            if f.endswith(".npz"):
                p = os.path.join(MAP_DIR, f)
                out.append({"name": f[:-4], "t": os.path.getmtime(p)})
        return sorted(out, key=lambda m: -m["t"])


SCAN = ScanMap()


# --------------------------------------------------------------------------- tro ly
def _free_ahead(r, p):
    """Khoang trong phia truoc mui robot (m) - so lieu 'rada' cho the robot."""
    if p is None:
        return None
    try:
        d = float(r.free_distance(math.cos(p[2]), math.sin(p[2])))
        return round(min(d, 9.9), 2) if math.isfinite(d) else 9.9   # JSON khong co Infinity
    except Exception:                                         # noqa: BLE001
        return None


MAP_PERIOD = float(os.environ.get("GOVOICE_STUDIO_MAP_PERIOD", "0.2"))   # gui anh ban do moi 0.2 s (5 Hz = nhip robot ghi ban do); truoc: 1 s


sys.path.insert(1, os.path.join(ROOT, "deploy"))
import speed_level as SL                                      # noqa: E402  (bang nac toc do, dung chung voi cho that)

_SPEED_FILE = os.path.join(os.path.expanduser("~/.config/govoice-studio"), "speed_level")


def _load_speed():
    """Nac toc do NHO qua lan nap lai backend / mo lai app (truoc 30/11 nam trong RAM -> ve 0 sau moi lan nap lai)."""
    if os.environ.get("GOVOICE_SIM_SPEED_LEVEL"):
        return int(os.environ["GOVOICE_SIM_SPEED_LEVEL"])
    try:
        v = int(open(_SPEED_FILE).read().strip())
        return v if v in SL.LEVELS else 0
    except Exception:                                         # noqa: BLE001
        return 0


def _save_speed(v):
    try:
        os.makedirs(os.path.dirname(_SPEED_FILE), exist_ok=True)
        open(_SPEED_FILE, "w").write(str(int(v)))
    except Exception:                                         # noqa: BLE001
        pass


SPEED = {"level": _load_speed()}
_SIMBODY_FILE = os.path.join(os.path.dirname(_SPEED_FILE), "sim_speed_level")   # nac cua than CHAMP luc bat sim


def _sim_body_level(sim):
    """Nac toc do than Gazebo dang chay (giu qua lan nap lai backend, khi sim thanh 'ngoai app')."""
    if sim.running():
        return (sim.args or {}).get("speed_level", 0)
    if sim.external():
        try:
            return int(open(_SIMBODY_FILE).read().strip())
        except Exception:                                     # noqa: BLE001
            return 0
    return None


def _sim_vy_cap():
    """CHI demo trong sim (Studio): kep lenh nhu bridge cho that. Nac 0: chi kep |vy| <= GOVOICE_SIM_VY_CAP (mac dinh
    0.15, sua doi #1). Nac >= 1: kep ca vx/vy/wz theo deploy/speed_level.py. Va trong tien trinh Studio, KHONG sua
    robot_ros.py (dong bang). GOVOICE_SIM_VY_CAP=0 = tat kep o nac 0."""
    import robot_ros
    cls = robot_ros.RosRobotTools
    if getattr(cls, "_vy_capped", False):
        return
    orig = cls._twist
    vy0 = float(os.environ.get("GOVOICE_SIM_VY_CAP", "0.15"))

    def _twist(self, vx=0.0, vy=0.0, wz=0.0):
        lv = SPEED["level"]
        if lv == 0:
            if vy0 > 0:
                vy = max(-vy0, min(vy0, float(vy)))
        else:
            cx, cy, cw = SL.LEVELS[lv]
            vx, vy, wz = max(-cx, min(cx, float(vx))), max(-cy, min(cy, float(vy))), max(-cw, min(cw, float(wz)))
        return orig(self, vx, vy, wz)

    cls._twist, cls._vy_capped = _twist, True
    print(f"[studio] sim: kep lenh theo nac toc do {SPEED['level']} (nac 0: |vy| <= {vy0})")


def _apply_speed(robots, level):
    """Dat nac toc do cho moi robot (goto_speed/goto_turn + truc y MPPI), dung lai bo dieu khien o lenh sau."""
    for r in robots:
        r.__dict__.pop("_make_ctrl", None)                    # bo boc cu (nac truoc)
        SL.apply(r, level=level)
        r._ctrl = None


def gait_yaml(level):
    """File gait CHAMP voi tran toc do = nac (Gazebo). Nac 0: None (gait.yaml goc 0.3/0.25/0.5)."""
    if level == 0:
        return None
    import glob
    src = None
    for c in glob.glob(os.path.expanduser("~/ros2_ws/src/*/unitree_go2_sim/config/gait/gait.yaml")):
        src = c
    if src is None:
        return None
    vx, vy, wz = SL.LEVELS[level]
    import re
    t = open(src, encoding="utf-8").read()
    for k, v in (("max_linear_velocity_x", vx), ("max_linear_velocity_y", vy), ("max_angular_velocity_z", wz)):
        t = re.sub(r"(%s\s*:\s*)[\d.]+" % k, r"\g<1>%s" % v, t)
    d = os.path.expanduser("~/.cache/govoice"); os.makedirs(d, exist_ok=True)
    out = os.path.join(d, "gait_L%d.yaml" % level)
    open(out, "w", encoding="utf-8").write(t)
    return out


class DogScene:
    """Che do Cho that: dia diem + do vat danh dau di KEM ban do (maps/<ten>.places.yaml, .objects.yaml).
    Chua luu ban do nao: tep phien maps/_robot_thuc.*"""
    SESSION = "_robot_thuc"

    def __init__(self):
        self.name = None

    def files(self, name=None):
        base = os.path.join(MAP_DIR, name or self.name or self.SESSION)
        return base + ".places.yaml", base + ".objects.yaml"

    def ensure(self, name=None):
        os.makedirs(MAP_DIR, exist_ok=True)
        pl, ob = self.files(name)
        if not os.path.exists(pl):
            with open(pl, "w", encoding="utf-8") as f:
                f.write("# Dia diem tren ban do cho that (GoVoice Studio). ten: [x, y, huong]\n")
        if not os.path.exists(ob):
            with open(ob, "w", encoding="utf-8") as f:
                f.write("[]\n")
        return pl, ob

    def apply(self, gv):
        """Nap dia diem + do vat cua ban do hien tai vao tro ly dang chay."""
        import yaml
        from objects import ObjectCatalog
        from reflex_matcher import norm
        pl, ob = self.ensure()
        with open(pl, encoding="utf-8") as f:
            wp = yaml.safe_load(f) or {}
        gv.wp_file = pl
        gv.places = {norm(str(k)): v for k, v in wp.items()}
        gv.place_names = {norm(str(k)): str(k) for k in wp}
        for r in gv.robots.values():
            r.waypoints = dict(gv.places)
        try:
            gv.combo.locations = sorted(set(gv.combo.locations) | {str(k) for k in wp}, key=lambda w: -len(norm(w)))
        except Exception:                                     # noqa: BLE001
            pass
        gv.catalog = ObjectCatalog.from_yaml(ob)

    def save_as(self, name):
        import shutil
        src = self.ensure()
        dst = self.files(name)
        for a, b in zip(src, dst):
            if os.path.abspath(a) != os.path.abspath(b):
                shutil.copyfile(a, b)
        self.name = name

    def add_object(self, gv, label, color, x, y):
        import yaml
        _, ob = self.ensure()
        with open(ob, encoding="utf-8") as f:
            items = yaml.safe_load(f) or []
        items.append({"label": label, "aliases": [label], "color": color, "x": round(float(x), 2),
                      "y": round(float(y), 2), "sx": 0.5, "sy": 0.5})
        with open(ob, "w", encoding="utf-8") as f:
            yaml.safe_dump(items, f, allow_unicode=True, sort_keys=False)
        if gv is not None:
            self.apply(gv)


DOGSCENE = DogScene()


class Assistant:
    def __init__(self, real=False, mode="sim", dog=None):
        self.real = real
        self.mode = mode                       # "sim" | "dog" (laptop + cho that qua agent) | "real" (chay TREN cho)
        self.dog = dog
        self.gv = None
        self.status = "chưa kết nối"
        self.busy = False
        self.voice_thread = None
        self.error = ""

    def connect(self, wake=None, tts=True):
        if self.busy or self.gv is not None:
            return
        self.busy = True
        self.status = "đang tìm robot…"
        threading.Thread(target=self._connect, args=(wake, tts), daemon=True).start()

    def _connect(self, wake, tts):
        try:
            from run_sim import GoVoiceSim, load_config     # dat ROS_* truoc rclpy
            cfg = load_config(os.path.join(ROOT, "config.yaml"))
            if wake:
                cfg.setdefault("stt", {})["wake_words"] = list(wake)
            if self.mode == "dog":
                from dog_link import DogProxyTools
                if not self.dog.up():
                    self.status = "chưa kết kết nối được agent trên robot"
                    return
                pl, ob = DOGSCENE.ensure()
                cfg["dog"] = {"waypoints_file": pl, "objects_file": ob, "world_sdf": "/khong_co_sdf",
                              "viz": False, "ask_who": False, "depth": False, "avoid": True, "closed_loop": True}
                gv = GoVoiceSim(cfg, ["go2"], no_tts=not tts, section="dog", backend=DogProxyTools,
                                backend_kw={"link": self.dog})
                DOGSCENE.apply(gv)
            elif self.real:
                real = cfg.get("real", {}) or {}
                sport = None
                try:
                    from robot_tools import RobotTools
                    sport = RobotTools(dry_run=False, iface=cfg.get("robot", {}).get("iface", "eth0"))
                except Exception as e:                        # noqa: BLE001
                    print(f"[studio] khong co SportClient ({e}) -> chi di chuyen")
                from robot_real import RealRobotTools
                gv = GoVoiceSim(cfg, [real.get("ns", "go2")], no_tts=not tts, section="real",
                                backend=RealRobotTools,
                                backend_kw={"cfg_real": real, "sport": sport})
            else:
                from robot_ros import discover_robots
                _sim_vy_cap()                                  # demo sim: kep vy nhu bridge cho that
                robots = []
                for _ in range(10):
                    robots = discover_robots(wait_s=3.0)
                    if robots:
                        break
                    self.status = "chưa thấy robot — mô phỏng đã chạy chưa?"
                if not robots:
                    self.status = "không thấy robot"
                    return
                self.status = f"đang nối {len(robots)} robot…"
                gv = GoVoiceSim(cfg, robots, no_tts=not tts)
            gv.voice_enabled = False
            gv.tts_muted = not tts
            if self.mode == "sim":                         # cho that: nac toc do dat tren cho (agent + bridge)
                _apply_speed(gv.robots.values(), SPEED["level"])
            self.gv = gv
            self.status = "sẵn sàng"
            FEED.add("sys", "Trợ lý sẵn sàng: " + ", ".join(gv.labels.values()))
        except Exception as e:                                # noqa: BLE001
            import traceback
            traceback.print_exc()
            self.error = repr(e)
            self.status = "lỗi: " + repr(e)[:120]
        finally:
            self.busy = False

    def say(self, text):
        gv = self.gv
        if gv is None:
            return False
        print(f"Người dùng: {text}")
        threading.Thread(target=gv._submit, args=(text,), daemon=True).start()
        return True

    def set_voice(self, on):
        gv = self.gv
        if gv is None:
            return False
        gv.voice_enabled = bool(on)
        if on and (self.voice_thread is None or not self.voice_thread.is_alive()):
            def run():
                try:
                    gv.run_voice(banner=False)
                except Exception as e:                        # noqa: BLE001
                    gv.voice_enabled = False
                    print(f"[voice] mic/STT loi: {e!r}")
            self.voice_thread = threading.Thread(target=run, daemon=True, name="voice")
            self.voice_thread.start()
        return True

    def estop(self):
        gv = self.gv
        if gv is None:
            return False
        gv.executor.stop_all()
        print("🛑 E-STOP từ Studio: dừng tất cả robot")
        return True

    def grids(self):
        """(luoi LiDAR, luoi depth) dang song: robot dau tien (sim) hoac guong cua agent tren cho."""
        if self.mode == "dog":
            d = self.dog
            return (d.grid, d.dgrid) if d is not None and d.grid is not None else (None, None)
        gv = self.gv
        if gv is None:
            return None, None
        r0 = next(iter(gv.robots.values()))
        return r0.grid, r0.depth_grid

    def check_point(self, x, y):
        """Cho cham co di duoc khong: tuong/vat (ban do quet + ban do song), chua quet, ngoai."""
        st = SCAN.state_at(x, y, radius=0.22)
        g, dg = self.grids()
        if g is not None and st != "outside":
            try:
                occ = g.occupied() | dg.occupied()
                rr, cc = g.cell(x, y)
                n = int(math.ceil(0.22 / g.res))
                if occ[max(rr - n, 0):rr + n + 1, max(cc - n, 0):cc + n + 1].any():
                    st = "wall"
            except Exception:                                 # noqa: BLE001
                pass
        msg = {"wall": "Chỗ đó là vật cản hoặc sát tường",
               "outside": "Ngoài vùng bản đồ",
               "unknown": "Vùng này chưa được khảo sát — robot sẽ vừa di chuyển vừa xây dựng bản đồ",
               "free": "Trống, đi được"}[st]
        return {"state": st, "ok": st in ("free", "unknown"), "msg": msg}

    def _preempt(self, ns):
        """Bo viec dang lam (nhe nhang, khong phai E-STOP): xoa hang doi + huy di chuyen."""
        import queue as _q
        ex = self.gv.executor.ex.get(ns)
        if ex is not None:
            try:
                while True:
                    ex.q.get_nowait()
            except _q.Empty:
                pass
        r = self.gv.robots.get(ns)
        if r is not None and getattr(r, "goal", None) is not None:
            r.preempted = True                # robot_ros: im lang, khong bao "khong toi duoc"
            r._cancel.set()
            t0 = time.time()
            while getattr(r, "goal", None) is not None and time.time() - t0 < 1.5:
                time.sleep(0.05)

    def _target(self, ns):
        gv = self.gv
        if gv is None:
            return None
        if ns in gv.robots:
            return ns
        return next(iter(gv.robots)) if len(gv.robots) == 1 else None

    def goto_xy(self, ns, x, y, yaw=None, name=None):
        gv = self.gv
        ns = self._target(ns)
        if ns is None:
            return {"ok": False, "msg": "Chọn robot trước" if gv is not None else "Kết nối trợ lý trước"}
        if self.mode == "dog":
            ok, why = self.dog.motion_check()
            if not ok:
                return {"ok": False, "msg": why}
        chk = self.check_point(x, y)
        if not chk["ok"]:
            return {"ok": False, "msg": chk["msg"]}
        p = gv.robots[ns].map_pose() or (x, y, 0.0)
        if yaw is None:
            yaw = math.atan2(y - p[1], x - p[0])
        name = name or f"điểm ({x:.1f}, {y:.1f})"
        self._preempt(ns)                     # cham diem moi = DOI dich, khong xep hang sau
        print(f"Người dùng: [{gv.labels[ns]}] đi tới {name} (chọn trên bản đồ)")
        gv.executor.enqueue([{"tool": "go_to_pose", "args": {
            "x": float(x), "y": float(y), "yaw": float(yaw), "name": name}}], only=[ns])
        return {"ok": True, "msg": chk["msg"]}

    def route(self, ns, pts, loop=False):
        """Lo trinh nhieu diem (cham lan luot): di het theo thu tu; loop = di tuan lap lai 3 vong."""
        gv = self.gv
        ns = self._target(ns)
        if ns is None:
            return {"ok": False, "msg": "Chọn robot trước" if gv is not None else "Kết nối trợ lý trước"}
        if self.mode == "dog":
            ok, why = self.dog.motion_check()
            if not ok:
                return {"ok": False, "msg": why}
        bad = [i + 1 for i, q in enumerate(pts) if not self.check_point(q[0], q[1])["ok"]]
        if bad:
            return {"ok": False, "msg": "Điểm " + ", ".join(map(str, bad)) + " nằm trên vật cản"}
        acts = []
        for _ in range(3 if loop else 1):
            for i, q in enumerate(pts):
                nxt = pts[i + 1] if i + 1 < len(pts) else (pts[0] if loop else None)
                yaw = q[2] if len(q) > 2 and q[2] is not None else (
                    math.atan2(nxt[1] - q[1], nxt[0] - q[0]) if nxt else None)
                a = {"x": float(q[0]), "y": float(q[1]), "name": f"điểm {i + 1}/{len(pts)}"}
                if yaw is not None:
                    a["yaw"] = float(yaw)
                acts.append({"tool": "go_to_pose", "args": a})
        self._preempt(ns)
        print(f"Người dùng: [{gv.labels[ns]}] đi lộ trình {len(pts)} điểm" + (" (tuần tra 3 vòng)" if loop else ""))
        gv.executor.enqueue(acts, only=[ns])
        return {"ok": True, "msg": f"Đi {len(pts)} điểm" + (" × 3 vòng" if loop else "")}

    def add_place(self, name, x, y, yaw):
        gv = self.gv
        if not name.strip():
            return {"ok": False, "msg": "Chưa có tên"}
        if gv is None and self.mode == "dog":            # chua noi tro ly: ghi thang vao tep dia diem cua ban do
            pl, _ = DOGSCENE.ensure()
            with open(pl, "a", encoding="utf-8") as f:
                f.write(f"{name.strip()}: {[round(float(x), 2), round(float(y), 2), round(float(yaw or 0.0), 2)]}"
                        f"   # cham tren Studio {time.strftime('%Y-%m-%d %H:%M')}\n")
            return {"ok": True, "msg": f"Đã lưu “{name.strip()}”"}
        if gv is None:
            return {"ok": False, "msg": "Kết nối trợ lý trước"}
        gv.add_place(name.strip(), x, y, yaw if yaw is not None else 0.0, how="cham tren Studio")
        print(f"📍 Đã lưu điểm “{name.strip()}” tại ({x:.2f}, {y:.2f}) — nói “đi tới {name.strip()}” để tới")
        return {"ok": True, "msg": f"Đã lưu “{name.strip()}”"}

    def stop(self):
        gv = self.gv
        if gv is None:
            return
        try:
            gv.executor.stop_all()
            gv.executor.shutdown()
            if self.mode != "dog":                            # cho that qua agent: khong dung DDS tren laptop
                from robot_ros import RosBus
                RosBus.get().shutdown()
        except Exception:                                     # noqa: BLE001
            pass

    # -- trang thai cho giao dien
    def snapshot(self):
        gv = self.gv
        if gv is None:
            out = {"status": self.status, "ready": False, "robots": [], "people": [], "speed_level": SPEED["level"]}
            st = self.dog.state if self.mode == "dog" and self.dog is not None and self.dog.up() else None
            if st is not None:                                    # chua noi tro ly: van ve cho tu trang thai agent
                out["robots"] = [{"ns": "go2", "key": "go2", "label": "go2", "i": 0, "pose": st.get("pose"),
                                  "state": st.get("state", ""), "goal": st.get("goal"), "local": st.get("local") or [],
                                  "path": st.get("path") or [], "busy": bool(st.get("busy")), "free": st.get("free")}]
                out["people"] = st.get("people") or []
                out["controller"] = st.get("controller")
            return out
        robots, people = [], []
        for i, (ns, r) in enumerate(gv.robots.items()):
            p = r.map_pose()
            ex = gv.executor.ex.get(ns)
            robots.append({
                "ns": ns or "/", "key": ns, "label": gv.labels.get(ns, ns), "i": i,
                "pose": [round(p[0], 3), round(p[1], 3), round(p[2], 3)] if p else None,
                "state": getattr(r, "state", ""), "goal": list(r.goal) if r.goal else None,
                "local": [[round(a, 2), round(b, 2)] for a, b in (getattr(r, "local_traj", None) or [])]
                if r.goal else [],
                "path": [[round(a, 2), round(b, 2)] for a, b in (getattr(r, "last_path", None) or [])]
                if r.goal else [],
                "busy": bool(ex.is_busy()) if ex else False,
                "free": _free_ahead(r, p),
            })
            try:
                for tr in r.tracker.movers():
                    people.append({"x": round(float(tr["p"][0]), 2), "y": round(float(tr["p"][1]), 2),
                                   "vx": round(float(tr["v"][0]), 2), "vy": round(float(tr["v"][1]), 2)})
            except Exception:                                 # noqa: BLE001
                pass
        r0 = next(iter(gv.robots.values()))
        try:
            ctrl = getattr(r0, "controller", "pp")
        except Exception:                                     # noqa: BLE001
            ctrl = None
        return {"status": self.status, "ready": True, "robots": robots, "people": people,
                "controller": ctrl,
                "speed_level": SPEED["level"],
                "world": (gv.world or {}).get("name") if getattr(gv, "world", None) else None,
                "voice": bool(getattr(gv, "voice_enabled", False)),
                "tts": not getattr(gv, "tts_muted", False),
                "wake": list((gv.cfg.get("stt", {}) or {}).get("wake_words") or [])}

    def scene(self):
        gv = self.gv
        if gv is None and self.mode == "dog":
            import yaml
            pl, ob = DOGSCENE.ensure()
            with open(pl, encoding="utf-8") as f:
                wp = yaml.safe_load(f) or {}
            with open(ob, encoding="utf-8") as f:
                items = yaml.safe_load(f) or []
            return {"places": [{"name": str(k), "x": v[0], "y": v[1]} for k, v in wp.items() if v and len(v) >= 2],
                    "objects": [{"label": it["label"], "color": it.get("color", ""),
                                 "desc": it["label"] + (" màu " + it["color"] if it.get("color") else ""),
                                 "x": it["x"], "y": it["y"], "sx": it.get("sx", 0.5), "sy": it.get("sy", 0.5),
                                 "yaw": it.get("yaw", 0.0)} for it in items]}
        if gv is None:
            return {"places": [], "objects": []}
        places = []
        for k, v in gv.places.items():
            pose = v.get("pose") if isinstance(v, dict) else v
            if pose and len(pose) >= 2:
                places.append({"name": gv.place_names.get(k, k), "x": pose[0], "y": pose[1]})
        objects = []
        if gv.catalog:
            for it in gv.catalog.items:
                objects.append({"label": it["label"], "color": it["color"],
                                "desc": gv.catalog.describe(it) if it.get("color") else it["label"],
                                "x": it["x"], "y": it["y"], "sx": it["sx"], "sy": it["sy"],
                                "yaw": it["yaw"]})
        return {"places": places, "objects": objects}

    def map_png(self):
        """Ban do QUET (ben) lam nen + ban do SONG chong len: nghi co (cam), chi camera thay
        (xanh), vat dang thay (trang). Cap nhat ban do quet o day (1 lan/giay)."""
        g, d = self.grids()
        if g is None:
            return None, None
        import numpy as np
        from PIL import Image
        SCAN.update(g, d)
        with g.lock:
            ev = g.ev.copy()
        with d.lock:
            evd = d.ev.copy()
        with SCAN.lock:
            L = SCAN.L.copy()
        img = np.zeros(ev.shape + (4,), np.uint8)                 # trong suot = chua biet
        known = ~np.isnan(L)
        img[known & (L < SCAN.WALL)] = (40, 62, 86, 200)           # da quet, trong
        img[known & (L >= SCAN.WALL)] = (200, 210, 220, 210)       # da quet, vat/tuong
        maybe = ((ev > 0) | (evd > 0)) & ~(known & (L >= SCAN.WALL))
        occ = (ev >= g.thresh) | (evd >= d.thresh)
        img[maybe] = (240, 170, 60, 150)
        img[occ] = (245, 248, 250, 245)
        img[(evd >= d.thresh) & ~(ev >= g.thresh)] = (90, 200, 255, 235)   # chi camera thay
        im = Image.fromarray(img[::-1], "RGBA")                   # hang 0 = y lon nhat (anh)
        buf = io.BytesIO()
        im.save(buf, "PNG", optimize=False, compress_level=3)
        meta = {"res": float(g.res), "x0": float(g.x0), "y0": float(g.y0),
                "nx": int(g.nx), "ny": int(g.ny)}
        return buf.getvalue(), meta


# --------------------------------------------------------------------------- he thong
class SysStats:
    def __init__(self):
        import psutil
        self.ps = psutil
        self.nv = None
        try:
            import pynvml
            pynvml.nvmlInit()
            self.nv = (pynvml, pynvml.nvmlDeviceGetHandleByIndex(0))
        except Exception:                                     # noqa: BLE001
            self.nv = None
        self.ps.cpu_percent(None)
        self.last = {}
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while True:
            s = {"cpu": self.ps.cpu_percent(None), "ram": self.ps.virtual_memory().percent,
                 "ram_gb": round(self.ps.virtual_memory().used / 1e9, 1)}
            try:
                temps = self.ps.sensors_temperatures()
                for key in ("coretemp", "k10temp", "zenpower", "cpu_thermal", "thermal_zone0"):
                    if key in temps and temps[key]:
                        s["temp"] = round(max(t.current for t in temps[key]), 0)
                        break
            except Exception:                                 # noqa: BLE001
                pass
            if self.nv:
                nv, h = self.nv
                try:
                    u = nv.nvmlDeviceGetUtilizationRates(h)
                    m = nv.nvmlDeviceGetMemoryInfo(h)
                    s["gpu"] = u.gpu
                    s["vram"] = round(100.0 * m.used / m.total, 1)
                    s["vram_gb"] = round(m.used / 1e9, 1)
                    s["gpu_temp"] = nv.nvmlDeviceGetTemperature(h, 0)
                except Exception:                             # noqa: BLE001
                    pass
            self.last = s
            time.sleep(1.0)


# --------------------------------------------------------------------------- app
MODE_FILE = os.path.join(CONF_DIR, "mode")


def _load_mode(args):
    """'sim' (mac dinh) | 'dog' (laptop dieu khien cho that qua agent) | 'real' (backend chay TREN cho, --real cu)."""
    if args.real:
        return "real"
    if args.mode:
        return args.mode
    try:
        m = open(MODE_FILE).read().strip()
        return m if m in ("sim", "dog") else "sim"
    except Exception:                                         # noqa: BLE001
        return "sim"


def _reexec(assistant, before=None):
    """Khoi dong lai chinh backend (tien trinh moi, trang thai sach); sim/LLM la tien trinh rieng, van chay."""
    def later():
        time.sleep(0.4)
        try:
            assistant.stop()
        except Exception:                                     # noqa: BLE001
            pass
        if before:
            try:
                before()
            except Exception:                                 # noqa: BLE001
                pass
        argv, skip = [], False                                # bo --mode: lan sau doc che do tu tep (doi duoc trong app)
        for a in sys.argv:
            if skip:
                skip = False
                continue
            if a == "--mode":
                skip = True
                continue
            if a.startswith("--mode="):
                continue
            argv.append(a)
        os.execv(sys.executable, [sys.executable] + argv)
    threading.Thread(target=later, daemon=True).start()


def make_app(args):
    from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
    from fastapi.responses import FileResponse, JSONResponse, Response
    from fastapi.staticfiles import StaticFiles

    os.makedirs(CONF_DIR, exist_ok=True)
    tok_file = os.path.join(CONF_DIR, "token")
    if not os.path.exists(tok_file):
        with open(tok_file, "w") as f:
            f.write(secrets.token_urlsafe(12))
        os.chmod(tok_file, 0o600)
    TOKEN = open(tok_file).read().strip()

    MODE = _load_mode(args)
    DOG = None
    if MODE == "dog":
        sys.path.insert(0, STUDIO)
        from dog_link import DogLink
        DOG = DogLink(feed=FEED)
    assistant = Assistant(real=args.real, mode=MODE, dog=DOG)
    sim = Proc("mô phỏng", external_pattern="gz[ ]sim")
    llm = Proc("LLM", external_pattern="llama[-]server")
    movers = Proc("người & xe đẩy", external_pattern="movers[.]py")
    stats = SysStats()
    cache = {"png": None, "meta": None, "ver": 0, "t": 0.0}
    app = FastAPI(title="GoVoice Studio", version=VERSION)

    def _local(host):
        return host in ("127.0.0.1", "::1", "localhost")

    @app.middleware("http")
    async def auth(request: Request, call_next):
        host = request.client.host if request.client else ""
        if request.url.path.startswith("/api") and not _local(host):
            t = request.headers.get("x-token") or request.query_params.get("token")
            if t != TOKEN:
                return JSONResponse({"error": "sai token"}, status_code=401)
        return await call_next(request)

    def ros_env():
        env = os.environ.copy()
        env.setdefault("RMW_IMPLEMENTATION", "rmw_cyclonedds_cpp")
        env.setdefault("ROS_AUTOMATIC_DISCOVERY_RANGE", "LOCALHOST")
        env.setdefault("GZ_IP", "127.0.0.1")
        return env

    @app.get("/api/info")
    def info():
        return {"version": VERSION, "mode": MODE, "root": ROOT, "fake_dog": bool(DOG and DOG.fake),
                "models": list_models(), "llama": llama_bin(),
                "ros": os.environ.get("ROS_DISTRO", ""), "token_needed_remote": True}

    @app.post("/api/sim/start")
    async def sim_start(request: Request):
        b = await request.json()
        n = max(1, min(4, int(b.get("robots", 1))))
        gui = bool(b.get("gui", False))
        world = b.get("world") or "voice_house"
        if world not in ("voice_house", "voice_office"):
            world = "voice_house"
        cmd = ["ros2", "launch", "go2_voice", "voice_sim.launch.py", f"robots:={n}",
               f"headless:={'false' if gui else 'true'}", f"world:={world}.sdf",
               f"rviz:={'true' if b.get('rviz') else 'false'}"]
        if sim.external():
            return {"ok": False, "msg": "Mô phỏng đang chạy ngoài ứng dụng — tắt nó trước"}
        env = ros_env()
        lv = SPEED["level"]
        g = gait_yaml(lv)
        if g:
            env["GOVOICE_GAIT_YAML"] = g                       # than CHAMP trong Gazebo duoc di toi nac nay
        ok = sim.start(cmd, {"robots": n, "gui": gui, "world": world, "speed_level": lv}, env=env)
        if ok:
            try:
                open(_SIMBODY_FILE, "w").write(str(lv))
            except Exception:                                 # noqa: BLE001
                pass
        return {"ok": ok}

    @app.post("/api/sim/stop")
    def sim_stop():
        assistant.estop()
        movers.stop()
        sim.stop(leftovers=SIM_LEFTOVERS)          # ke ca sim bat tu terminal (ngoai app)
        # 30/11: tro ly dang giu danh sach robot CU (ví dụ 1 robot). Bat lai sim 2 robot thi no van chi thay 1 robot.
        # -> nap lai backend (giong khi doi ban do) de lan ket noi sau tim robot moi; nac toc do da luu file.
        reload = assistant.gv is not None
        if reload:
            _reexec(assistant)
        return {"ok": True, "reload": reload}

    @app.post("/api/movers/start")
    async def movers_start(request: Request):
        """Nguoi di bo (Social Force) + xe day hang (van phong) - vat can DONG."""
        b = await request.json()
        from run_sim import detect_world
        w = detect_world()
        n = max(0, min(12 if w == "voice_office" else 3, int(b.get("n", 6))))
        py = os.path.join(ROOT, "venv", "bin", "python")
        cmd = [py if os.path.exists(py) else sys.executable, "-u", os.path.join(ROOT, "movers.py"),
               "--world", w, "--crowd", str(n), "--seed", str(int(time.time()) % 1000)]
        if b.get("carts", True) and w == "voice_office":
            cmd.append("--carts")
        ok = movers.start(cmd, {"n": n, "world": w, "carts": "--carts" in cmd}, env=ros_env())
        return {"ok": ok, "msg": f"{n} người" + (" + 3 xe đẩy" if "--carts" in cmd else "") + " đang đi lại"}

    @app.post("/api/movers/stop")
    def movers_stop():
        movers.stop()
        return {"ok": True}

    @app.post("/api/controller")
    async def controller(request: Request):
        b = await request.json()
        name = b.get("name", "mppi")
        gv = assistant.gv
        paper = ("p3+geo-haz+gcv~t3~nl:ppl=32;ppl_len=0.5", "p3+geo-haz+gcv~t3~nl~cs:ppl=32;ppl_len=0.5", "mppi~t3~nl:ppl=100;ppl_len=0.5",
                 "dra~t3~nl:w_soft=300;w_hard=0;sig_w=1.2;sig0=0.05")      # C1, B1, DRA* (bai bao)
        if MODE == "dog":                                     # cho that: bo dieu khien chay TREN cho (agent)
            try:
                r = DOG.http("POST", "/controller", {"name": name}, timeout=2.0)
            except Exception as e:                            # noqa: BLE001
                return {"ok": False, "msg": f"Không kết kết nối được agent trên robot ({e!r})"}
            if r.get("ok"):
                print(f"[studio] cho that: bo dieu khien {name}")
            return r
        if gv is None:
            return {"ok": False, "msg": "Kết nối trợ lý trước"}
        if name not in ("mppi", "dwa", "pp", "rl", "rl_safe") + paper:
            return {"ok": False, "msg": "Bộ điều khiển này chưa có trong server — khởi động lại Studio"}
        from nav_local import BlobTracker
        for r in gv.robots.values():
            r.controller, r._ctrl = name, None
            r.tracker = BlobTracker()          # vet cu (kieu v2/v3) khong hop bo dieu khien moi -> KeyError('x')
        print(f"[studio] bo dieu khien: {name.upper()}")
        return {"ok": True}

    @app.get("/api/speed")
    def speed_get():
        return {"level": SPEED["level"], "levels": {k: list(v) for k, v in SL.LEVELS.items()},
                "sim_level": _sim_body_level(sim)}

    @app.post("/api/speed")
    async def speed_set(request: Request):
        b = await request.json()
        lv = int(b.get("level", 0))
        if lv not in SL.LEVELS:
            return {"ok": False, "msg": "Mức phải từ 0 tới 7"}
        SPEED["level"] = lv
        _save_speed(lv)
        gv = assistant.gv
        if gv is not None and MODE == "sim":
            _apply_speed(gv.robots.values(), lv)
        vx, vy, wz = SL.LEVELS[lv]
        msg = f"Tốc độ mức {lv}: vx {vx} m/s, vy {vy} m/s, quay {wz} rad/s"
        if MODE == "dog":
            st = DOG.state if DOG.up() else None
            if st is None:
                return {"ok": True, "msg": msg + " — dùng khi khởi động trên robot", "need_restart": False}
            if lv > int(st.get("speed_level", 0)) or not st.get("motion"):
                return {"ok": True, "msg": msg + f" — bridge trên robot đang kẹp mức {st.get('speed_level', 0)}: "
                                               "tắt rồi khởi động lại trên robot để dùng mức này", "need_restart": True}
            try:
                r = DOG.http("POST", "/speed", {"level": lv}, timeout=2.0)
            except Exception as e:                            # noqa: BLE001
                return {"ok": False, "msg": repr(e)}
            return {"ok": bool(r.get("ok")), "msg": msg if r.get("ok") else r.get("msg"), "need_restart": False}
        body = _sim_body_level(sim)
        body = lv if body is None else body
        if body < lv and not args.real:
            msg += f" — thân Gazebo đang chạy dáng mức {body}: tắt rồi bật lại Mô phỏng để robot đạt vận tốc của mức này"
        print(f"[studio] {msg}")
        return {"ok": True, "msg": msg, "need_restart": body < lv}

    @app.post("/api/restart")
    def restart():
        """Doi the gioi -> tro ly phai nap lai (danh muc do vat, diem den, kich thuoc ban do).
        Khoi dong lai CHINH backend nay; sim/LLM (tien trinh rieng) van chay."""
        _reexec(assistant)
        return {"ok": True}

    @app.post("/api/llm/start")
    async def llm_start(request: Request):
        b = await request.json()
        exe = llama_bin()
        models = list_models()
        model = b.get("model") or (models[0]["path"] if models else None)
        if not exe or not model:
            return {"ok": False, "msg": "Không tìm thấy llama-server hoặc file .gguf"}
        if llm_healthy():
            return {"ok": False, "msg": "LLM đã chạy sẵn (cổng 8080)"}
        ngl = str(b.get("ngl", 99))
        env = os.environ.copy()
        if ngl == "0":
            env["CUDA_VISIBLE_DEVICES"] = ""
        cmd = [exe, "-m", model, "-ngl", ngl, "-c", "2048", "--port", "8080", "-t", "8"]
        return {"ok": llm.start(cmd, {"model": os.path.basename(model), "ngl": ngl}, env=env)}

    @app.post("/api/llm/stop")
    def llm_stop():
        llm.stop()
        return {"ok": True}

    @app.post("/api/assistant/connect")
    async def a_connect(request: Request):
        b = await request.json()
        wake = [w.strip() for w in (b.get("wake") or "").split(",") if w.strip()]
        assistant.connect(wake=wake, tts=bool(b.get("tts", True)))
        return {"ok": True}

    @app.post("/api/say")
    async def say(request: Request):
        b = await request.json()
        text = (b.get("text") or "").strip()
        if not text:
            return {"ok": False}
        return {"ok": assistant.say(text)}

    @app.post("/api/estop")
    def estop():
        d = DOG.estop() if MODE == "dog" else None         # cho that: agent (HTTP) + SSH estop.sh, truoc het
        ok = assistant.estop()
        if d is not None:
            ok = ok or d["agent"]
        return {"ok": ok, "dog": d}

    @app.post("/api/voice")
    async def voice(request: Request):
        b = await request.json()
        return {"ok": assistant.set_voice(b.get("on", False))}

    @app.post("/api/tts")
    async def tts(request: Request):
        b = await request.json()
        gv = assistant.gv
        if gv is not None:
            gv.tts_muted = not bool(b.get("on", True))
        return {"ok": gv is not None}

    @app.post("/api/wake")
    async def wake(request: Request):
        b = await request.json()
        gv = assistant.gv
        if gv is None:
            return {"ok": False}
        words = [w.strip() for w in (b.get("wake") or "").split(",") if w.strip()]
        gv.cfg.setdefault("stt", {})["wake_words"] = words
        print(f"[studio] tu danh thuc: {words or 'tat'}")
        return {"ok": True}

    @app.post("/api/goto_xy")
    async def goto_xy(request: Request):
        b = await request.json()
        yaw = b.get("yaw")
        return assistant.goto_xy(b.get("ns", ""), float(b["x"]), float(b["y"]),
                                 None if yaw is None else float(yaw), b.get("name"))

    @app.get("/api/check")
    def check(x: float, y: float):
        return assistant.check_point(x, y)

    @app.post("/api/route")
    async def route(request: Request):
        b = await request.json()
        pts = [[float(q[0]), float(q[1])] + ([float(q[2])] if len(q) > 2 and q[2] is not None else [])
               for q in b.get("points", [])]
        if not pts:
            return {"ok": False, "msg": "Lộ trình trống"}
        return assistant.route(b.get("ns", ""), pts, bool(b.get("loop")))

    @app.post("/api/place")
    async def place(request: Request):
        b = await request.json()
        yaw = b.get("yaw")
        return assistant.add_place(b.get("name", ""), float(b["x"]), float(b["y"]),
                                   None if yaw is None else float(yaw))

    @app.get("/api/maps")
    def maps():
        return {"maps": ScanMap.list(), "current": SCAN.name}

    @app.post("/api/map/save")
    async def map_save(request: Request):
        b = await request.json()
        try:
            name = SCAN.save(b.get("name") or time.strftime("ban_do_%Y%m%d_%H%M"))
            if MODE == "dog":
                DOGSCENE.save_as(name)                       # dia diem + do vat di kem ban do
            print(f"💾 Đã lưu bản đồ “{name}” → maps/{name}.pgm/.yaml (mở được bằng RViz/Nav2)")
            return {"ok": True, "msg": f"Đã lưu bản đồ “{name}”", "name": name}
        except Exception as e:                                # noqa: BLE001
            return {"ok": False, "msg": str(e)}

    @app.post("/api/map/load")
    async def map_load(request: Request):
        b = await request.json()
        gv = assistant.gv
        g, _ = assistant.grids()
        if g is None:
            if MODE != "dog":
                return {"ok": False, "msg": "Kết nối trợ lý trước"}
            from nav_local import OccGrid
            g = OccGrid()                                     # luoi mac dinh cua agent (0.1 m, +-12 m)
        try:
            SCAN.load(b["name"], g)
            if MODE == "dog":
                SCAN.frozen = True                            # ban do cu: khong cong them cho toi khi bam "Quét tiếp"
                DOGSCENE.name = b["name"]
                DOGSCENE.ensure()
                if gv is not None:
                    DOGSCENE.apply(gv)
            print(f"📂 Đã mở bản đồ “{b['name']}”")
            return {"ok": True, "msg": f"Đã mở “{b['name']}”" + (" — đặt robot ở gốc ★ rồi nhấn “Căn gốc”" if MODE == "dog" else "")}
        except Exception as e:                                # noqa: BLE001
            return {"ok": False, "msg": str(e)}

    @app.post("/api/scan")
    async def scan(request: Request):
        """Phien quet: on = cong them vao ban do; off = giu nguyen (ban do song van ve chong len)."""
        b = await request.json()
        SCAN.frozen = not bool(b.get("on", True))
        msg = "Đang xây dựng bản đồ: bản đồ mở rộng theo quỹ đạo của robot" if not SCAN.frozen else "Đã dừng xây dựng bản đồ: bản đồ được giữ nguyên"
        print(f"[studio] {msg}")
        return {"ok": True, "msg": msg}

    @app.post("/api/map/clear")
    def map_clear():
        if MODE == "dog":
            DOGSCENE.name = None
            try:
                DOG.http("POST", "/map/clear", {}, timeout=1.5)
            except Exception:                                 # noqa: BLE001
                pass
            if assistant.gv is not None:
                DOGSCENE.apply(assistant.gv)
        SCAN.clear()
        print("🧹 Đã xoá bản đồ đã xây dựng — xây dựng lại từ đầu")
        return {"ok": True, "msg": "Đã xoá bản đồ, xây dựng lại từ đầu"}

    # ------------------------------------------------------------------ che do (Mo phong / Cho that)
    @app.post("/api/mode")
    async def set_mode(request: Request):
        b = await request.json()
        m = b.get("mode")
        if m not in ("sim", "dog") or MODE == "real":
            return {"ok": False, "msg": "Chế độ không hợp lệ"}
        if m == MODE:
            return {"ok": True, "reload": False}
        os.makedirs(CONF_DIR, exist_ok=True)
        with open(MODE_FILE, "w") as f:
            f.write(m)
        if m == "dog":
            movers.stop()                                     # nguoi ao chi co trong sim
        print(f"[studio] doi che do -> {'Robot thực' if m == 'dog' else 'Mô phỏng'} (nap lai backend)")
        _reexec(assistant, before=(DOG.shutdown if DOG is not None and m != "dog" else None))
        return {"ok": True, "reload": True}

    # ------------------------------------------------------------------ cho that
    def _need_dog():
        if DOG is None:
            raise ValueError("Chỉ dùng ở chế độ Robot thực")

    def _dog_call(fn):
        try:
            _need_dog()
            return fn()
        except Exception as e:                                # noqa: BLE001
            return {"ok": False, "msg": str(e) or repr(e)}

    @app.post("/api/dog/config")
    async def dog_config(request: Request):
        b = await request.json()

        def fn():
            if DOG.job["running"]:
                return {"ok": False, "msg": "Đang chạy lệnh trên robot, vui lòng chờ hoàn tất"}
            DOG.cfg.set_ip(b.get("ip", ""))
            return {"ok": True, "msg": f"Sẽ nối tới {DOG.cfg['ip']}"}
        return _dog_call(fn)

    @app.post("/api/dog/probe")
    def dog_probe():
        def fn():
            r = DOG.probe()
            return dict(r, ok=bool(r["ssh"]))
        return _dog_call(fn)

    @app.post("/api/dog/ack")
    async def dog_ack(request: Request):
        b = await request.json()

        def fn():
            DOG.ack = bool(b.get("ok"))
            if DOG.ack:
                print("🦺 Đã xác nhận an toàn: người vận hành cầm remote, L2+B là phanh")
            return {"ok": True}
        return _dog_call(fn)

    @app.post("/api/dog/start")
    async def dog_start(request: Request):
        b = await request.json()

        def fn():
            motion = b.get("mode") == "motion"
            lv = int(b.get("level", SPEED["level"]))
            if lv not in SL.LEVELS:
                return {"ok": False, "msg": "Mức phải từ 0 tới 7"}
            if motion:
                SPEED["level"] = lv
                _save_speed(lv)
            assistant.stop()                                  # tro ly cu giu proxy cu; noi lai sau khi agent len
            assistant.gv, assistant.status = None, "chờ robot khởi động…"
            ok, msg = DOG.start(motion, lv)
            if ok:
                expect_boot[0] = True
            return {"ok": ok, "msg": msg}
        return _dog_call(fn)

    @app.post("/api/dog/stop")
    def dog_stop():
        def fn():
            assistant.estop()
            ok, msg = DOG.stop()
            return {"ok": ok, "msg": msg}
        return _dog_call(fn)

    @app.post("/api/dog/deploy")
    def dog_deploy():
        def fn():
            ok, msg = DOG.deploy()
            return {"ok": ok, "msg": msg}
        return _dog_call(fn)

    @app.get("/api/dog/logs")
    def dog_logs(which: str = "job"):
        def fn():
            if which == "job":
                return {"ok": True, "lines": list(DOG.joblog)}
            return {"ok": True, "lines": DOG.remote_log(which)}
        return _dog_call(fn)

    @app.post("/api/dog/origin")
    async def dog_origin(request: Request):
        """'Cho dang dung o day': dat goc khung ban do cua agent (sau khi mo ban do cu / agent khoi dong lai)."""
        b = await request.json()

        def fn():
            x, y, yaw = float(b.get("x", 0.0)), float(b.get("y", 0.0)), float(b.get("yaw", 0.0))
            r = DOG.set_origin(x, y, yaw)
            if r.get("ok"):
                print(f"📌 Căn gốc: robot đang đứng ở ({x:.2f}, {y:.2f}), hướng {math.degrees(yaw):.0f}°")
                return {"ok": True, "msg": f"Đã căn gốc tại ({x:.1f}, {y:.1f})"}
            return r
        return _dog_call(fn)

    @app.post("/api/object")
    async def add_object(request: Request):
        """Danh dau do vat tren ban do cho that (luu kem ban do; noi 'đi tới cái ghế đỏ' de toi)."""
        b = await request.json()
        label = (b.get("label") or "").strip()
        if not label:
            return {"ok": False, "msg": "Chưa có tên đối tượng"}
        if MODE != "dog":
            return {"ok": False, "msg": "Đối tượng trong mô phỏng lấy từ thế giới Gazebo"}
        DOGSCENE.add_object(assistant.gv, label, (b.get("color") or "").strip(), float(b["x"]), float(b["y"]))
        print(f"📦 Đã gán nhãn “{label}” tại ({float(b['x']):.2f}, {float(b['y']):.2f})")
        return {"ok": True, "msg": f"Đã gán nhãn “{label}”"}

    @app.get("/api/scene")
    def scene():
        return assistant.scene()

    @app.get("/api/logs/{name}")
    def logs(name: str):
        p = {"sim": sim, "llm": llm}.get(name)
        return {"lines": list(p.tail)[-200:] if p else []}

    @app.get("/api/map.png")
    def map_png():
        if cache["png"] is None:
            return Response(status_code=204)
        return Response(cache["png"], media_type="image/png",
                        headers={"Cache-Control": "no-store"})

    expect_boot = [False]

    def map_loop():
        boot = [None]
        while True:
            if DOG is not None and DOG.boot is not None and DOG.boot != boot[0]:
                # agent moi = goc toa do moi (cho dang dung luc khoi dong). Cong them vao ban do cu se lech.
                if expect_boot[0]:                            # app vua bam "Khoi dong"
                    expect_boot[0] = False
                    if SCAN.name is None:                     # phien quet chua luu: quet lai tu dau, tu dong
                        SCAN.clear()
                    else:
                        SCAN.frozen = True
                        FEED.add("sys", f"Đang mở “{SCAN.name}”: đặt robot đúng gốc rồi nhấn Căn gốc trước khi tiếp tục xây dựng bản đồ.")
                elif boot[0] is not None and SCAN.L is not None and not SCAN.frozen:
                    SCAN.frozen = True
                    FEED.add("sys", "Agent trên robot vừa khởi động lại: đã tạm dừng xây dựng bản đồ. Căn gốc hoặc Xây dựng lại.")
                boot[0] = DOG.boot
            try:
                png, meta = assistant.map_png()
                if png is not None:
                    cache["png"], cache["meta"] = png, meta
                    cache["ver"] += 1
            except Exception as e:                            # noqa: BLE001
                print(f"[studio] map: {e!r}")
            time.sleep(MAP_PERIOD)
    threading.Thread(target=map_loop, daemon=True).start()

    wcache = {"t": 0.0, "w": None}

    def _world_cached():
        """The gioi Gazebo dang chay (hoi gz moi 5 s - lenh ~1 s, khong goi moi khung)."""
        if time.time() - wcache["t"] > 5.0:
            wcache["t"] = time.time()

            def q():
                try:
                    from run_sim import detect_world
                    wcache["w"] = detect_world(default=None) if (sim.running() or sim.external()) else None
                except Exception:                             # noqa: BLE001
                    wcache["w"] = None
            threading.Thread(target=q, daemon=True).start()
        return wcache["w"]

    def state(seq):
        s = assistant.snapshot()
        return {
            "t": time.time(), "mode": MODE, "dog": DOG.info() if DOG is not None else None,
            "scan": {"on": not SCAN.frozen},
            "procs": {"sim": sim.info(), "llm": dict(llm.info(), healthy=llm_healthy()),
                      "movers": movers.info(), "world": _world_cached()},
            "assistant": {k: s[k] for k in s if k not in ("robots", "people")},
            "robots": s["robots"], "people": s["people"],
            "sys": stats.last, "map": {"ver": cache["ver"], "meta": cache["meta"], "name": SCAN.name},
            "feed": FEED.since(seq),
        }

    @app.websocket("/ws")
    async def ws(sock: WebSocket):
        import asyncio
        host = sock.client.host if sock.client else ""
        if not _local(host) and sock.query_params.get("token") != TOKEN:
            await sock.close(code=4401)
            return
        await sock.accept()
        seq = max(0, FEED.seq - 150)
        try:
            while True:
                msg = state(seq)
                if msg["feed"]:
                    seq = msg["feed"][-1]["seq"]
                await sock.send_text(json.dumps(msg, ensure_ascii=False))
                await asyncio.sleep(0.2)
        except (WebSocketDisconnect, RuntimeError):
            return
        except Exception:                                     # noqa: BLE001
            return

    @app.post("/api/shutdown")
    def shutdown():
        """App dong cua so: tat nhung gi app da bat (khong dung toi sim bat tu ngoai)."""
        assistant.estop()
        movers.stop()
        if DOG is not None:
            DOG.shutdown()                                    # cho that: stack tren cho van chay (tat bang nut); gia: tat agent gia
        if sim.running():
            sim.stop(leftovers=SIM_LEFTOVERS)
        if llm.running():
            llm.stop()
        return {"ok": True}

    @app.get("/")
    def index():
        return FileResponse(os.path.join(WEB, "index.html"),
                            headers={"Cache-Control": "no-store"})

    app.mount("/", StaticFiles(directory=WEB), name="web")
    app.state.cleanup = lambda: (assistant.stop(), sim.running() and sim.stop(SIM_LEFTOVERS),
                                 llm.running() and llm.stop(), DOG is not None and DOG.shutdown())
    if args.autoconnect:
        assistant.connect(tts=not args.no_tts)
    return app


def main():
    ap = argparse.ArgumentParser(description="GoVoice Studio backend")
    ap.add_argument("--host", default="127.0.0.1",
                    help="0.0.0.0 de app/dien thoai noi tu may khac (can token)")
    ap.add_argument("--port", type=int, default=8765)
    ap.add_argument("--real", action="store_true", help="chay TREN Go2 that (Jetson) - cach cu")
    ap.add_argument("--mode", choices=("sim", "dog"), help="sim | dog (laptop dieu khien cho that); mac dinh: lan dung truoc")
    ap.add_argument("--autoconnect", action="store_true", help="noi tro ly ngay khi mo")
    ap.add_argument("--no-tts", action="store_true")
    args = ap.parse_args()

    sys.stdout = Tee(sys.stdout, FEED)
    import uvicorn
    app = make_app(args)
    if args.host not in ("127.0.0.1", "localhost"):
        tok = open(os.path.join(CONF_DIR, "token")).read().strip()
        print(f"[studio] mo tu may khac: http://<ip-may-nay>:{args.port}/?token={tok}")
    print(f"[studio] GoVoice Studio {VERSION} — http://{args.host}:{args.port}  goc: {ROOT}")
    try:
        uvicorn.run(app, host=args.host, port=args.port, log_level="warning")
    finally:
        try:
            app.state.cleanup()
        except Exception:                                     # noqa: BLE001
            pass


if __name__ == "__main__":
    main()
