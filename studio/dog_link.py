# -*- coding: utf-8 -*-
"""dog_link.py - phan LAPTOP cua che do "Cho that" trong GoVoice Studio.

Kien truc (xem studio/HUONG_DAN_ROBOT_THUC.md, research/REPORT_STUDIO.md):
  laptop (Studio)  = giao dien + hieu lenh (Combo/Reflex/LLM, SafetyGuard, hang doi viec)
  cho (Orin)       = start_stack.sh (bridge kep toc do) + deploy/dog_agent.py (nhan thuc + bo dieu khien C1)
  noi voi nhau     = SSH (bat/tat/E-STOP, chi doc thong tin) + HTTP/JSON toi agent (cong 8790, token)

Lop o day:
  DogConfig      IP / user / khoa SSH / thu muc goi tren cho, nho trong ~/.config/govoice-studio/dog.json
  DogLink        chay lenh SSH (that hoac GIA), hoi agent 5 lan/giay, giu ban do guong (OccGrid) + chat luong lien ket
  DogProxyTools  "robot" cho GoVoiceSim: execute()/stop() chuyen sang agent tren cho; map_pose, grid... tu trang thai

GOVOICE_STUDIO_FAKE_DOG=1: KHONG dung toi cho. SSH duoc gia lap; "agent" la deploy/dog_agent.py --fake chay tren
laptop (127.0.0.1) - cung giao thuc HTTP, nen thu duoc moi buoc ma khong can cho.
"""

import base64
import collections
import json
import math
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
import urllib.request
import zlib

STUDIO = os.path.dirname(os.path.abspath(__file__))
ROOT = os.environ.get("GOVOICE_HOME") or os.path.dirname(STUDIO)
CONF_DIR = os.path.expanduser("~/.config/govoice-studio")
FAKE = os.environ.get("GOVOICE_STUDIO_FAKE_DOG") == "1"
STALE_S = 1.0                       # khong co trang thai moi > 1 s = lien ket dut -> khoa nut chuyen dong
ODOM_STALE_S = 0.5


def _now():
    return time.monotonic()


# --------------------------------------------------------------------------- cau hinh
class DogConfig:
    FILE = os.path.join(CONF_DIR, "dog.json")
    DEFAULT = {"ip": "192.168.123.18", "user": "unitree", "key": "~/.ssh/go2_key", "dir": "govoice_real",
               "port": 8790, "recent": ["10.118.143.245", "192.168.123.18"]}

    def __init__(self):
        self.d = dict(self.DEFAULT)
        try:
            with open(self.FILE, encoding="utf-8") as f:
                self.d.update(json.load(f))
        except Exception:                                     # noqa: BLE001
            pass

    def save(self):
        os.makedirs(CONF_DIR, exist_ok=True)
        with open(self.FILE, "w", encoding="utf-8") as f:
            json.dump(self.d, f, ensure_ascii=False, indent=1)

    def set_ip(self, ip):
        ip = ip.strip()
        if not re.match(r"^[A-Za-z0-9.\-]+$", ip or ""):
            raise ValueError("IP không hợp lệ")
        self.d["ip"] = ip
        rec = [ip] + [r for r in self.d.get("recent", []) if r != ip]
        self.d["recent"] = rec[:6]
        self.save()

    def __getitem__(self, k):
        return self.d[k]


# --------------------------------------------------------------------------- lenh tren cho (bash, chay qua ssh ... bash -s)
ROS_ENV = r"""set +u
source /opt/ros/foxy/setup.bash
source ~/cyclonedds_ws/install/local_setup.bash 2>/dev/null
set -u
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp ROS_DOMAIN_ID=1 PYTHONUNBUFFERED=1
export CYCLONEDDS_URI=file://$HOME/go2_bridge/cyclonedds_go2.xml
"""

PROBE = r"""set -u
D=$HOME/%(dir)s
echo "@@ok"
echo "@@host $(hostname)"
echo "@@uptime $(cut -d' ' -f1 /proc/uptime)"
echo "@@load $(cut -d' ' -f1 /proc/loadavg)"
t=0; for z in /sys/class/thermal/thermal_zone*/temp; do v=$(cat "$z" 2>/dev/null || echo 0); [ "$v" -gt "$t" ] 2>/dev/null && t=$v; done
echo "@@temp $t"
echo "@@disk $(df -BG --output=avail "$HOME" | tail -1 | tr -dc 0-9)"
[ -f "$D/deploy/start_stack.sh" ] && echo "@@bundle 1" || echo "@@bundle 0"
[ -f "$D/deploy/dog_agent.py" ] && echo "@@agentfile 1" || echo "@@agentfile 0"
ps -eo pid,args | grep -E "go2_hardware_bridge|dog_agent|live_view_dog|real_trial|go2_auto|tour_driver|viz_relay|ros2 bag record" | grep -v grep | sed 's/^ */@@proc /'
for f in $HOME/realprep/pids/*.pid; do [ -f "$f" ] && echo "@@pid $(basename "$f" .pid) $(cat "$f")"; done
if ps -eo args | grep -v grep | grep -q go2_hardware_bridge; then
""" + ROS_ENV + r"""
  echo "@@status $(timeout 6 ros2 topic echo --once /go2/status 2>/dev/null | sed -n 's/^data: //p' | head -1)"
fi
"""

START = r"""set -u
D=$HOME/%(dir)s
cd "$D" 2>/dev/null || { echo "LOI: chua co $D tren cho (bam 'Chep phan mem len cho')"; exit 3; }
[ -f deploy/dog_agent.py ] || { echo "LOI: chua co deploy/dog_agent.py tren cho (bam 'Chep phan mem len cho')"; exit 3; }
PIDS=$HOME/realprep/pids; mkdir -p "$PIDS" "$HOME/realprep/logs"
if [ -f "$PIDS/agent.pid" ] && kill -0 "$(cat "$PIDS/agent.pid")" 2>/dev/null; then
  echo "LOI: agent dang chay (pid $(cat "$PIDS/agent.pid")). Bam 'Tat tren cho' truoc."; exit 2; fi
echo "== start_stack.sh (%(label)s)"
%(stack_env)s VIEW=0 DEPTH=0 bash deploy/start_stack.sh || { echo "LOI: start_stack.sh tu choi (ma $?)"; exit 2; }
""" + ROS_ENV + r"""
export GOVOICE_AGENT_TOKEN='%(token)s'
echo "== dog_agent.py %(agent_args)s"
setsid nohup python3 deploy/dog_agent.py %(agent_args)s > "$HOME/realprep/logs/agent.log" 2>&1 < /dev/null &
echo $! > "$PIDS/agent.pid"
echo "agent pid $(cat "$PIDS/agent.pid") -> ~/realprep/logs/agent.log"
sleep 8
tail -n 12 "$HOME/realprep/logs/agent.log"
kill -0 "$(cat "$PIDS/agent.pid")" 2>/dev/null && echo "XONG: agent dang chay" || { echo "LOI: agent da thoat (xem log)"; exit 4; }
"""

STOP = r"""set -u
cd "$HOME/%(dir)s" 2>/dev/null || cd "$HOME"
if [ -f deploy/start_stack.sh ]; then bash deploy/start_stack.sh stop; else echo "khong co start_stack.sh"; fi
"""

ESTOP = r"""set +e
f=$HOME/realprep/pids/agent.pid
[ -f "$f" ] && kill -USR1 "$(cat "$f")" 2>/dev/null && echo "USR1 -> agent $(cat "$f")"
cd "$HOME/%(dir)s" 2>/dev/null && bash deploy/estop.sh
"""

LOGS = r"""tail -n 120 "$HOME/realprep/logs/%(which)s.log" 2>/dev/null || echo "(chua co ~/realprep/logs/%(which)s.log)"
"""


class Shell:
    """ssh that: lenh bash qua stdin (khong phai lo trich dan); khoa BatchMode (khong hoi mat khau)."""

    def __init__(self, cfg):
        self.cfg = cfg

    def ssh(self, script, timeout=20.0):
        c = self.cfg
        cmd = ["ssh", "-i", os.path.expanduser(c["key"]), "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
               "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=2", "-o", "StrictHostKeyChecking=accept-new",
               "-o", "LogLevel=ERROR", "%s@%s" % (c["user"], c["ip"]), "bash", "-s"]
        try:
            p = subprocess.run(cmd, input=script.encode(), stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                               timeout=timeout)
            return p.returncode, p.stdout.decode("utf-8", "replace")
        except subprocess.TimeoutExpired:
            return 124, "hết thời gian chờ SSH (%.0f s)" % timeout
        except FileNotFoundError:
            return 127, "không có lệnh ssh trên laptop"

    def ssh_stream(self, script, on_line, timeout=180.0):
        c = self.cfg
        cmd = ["ssh", "-i", os.path.expanduser(c["key"]), "-o", "BatchMode=yes", "-o", "ConnectTimeout=5",
               "-o", "ServerAliveInterval=5", "-o", "ServerAliveCountMax=3", "-o", "StrictHostKeyChecking=accept-new",
               "-o", "LogLevel=ERROR", "%s@%s" % (c["user"], c["ip"]), "bash", "-s"]
        p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        p.stdin.write(script.encode())
        p.stdin.close()
        t_end = _now() + timeout
        for raw in iter(p.stdout.readline, b""):
            on_line(raw.decode("utf-8", "replace").rstrip())
            if _now() > t_end:
                p.kill()
                on_line("LOI: het thoi gian")
                break
        return p.wait()

    def ping(self):
        try:
            out = subprocess.run(["ping", "-c", "1", "-W", "1", self.cfg["ip"]], stdout=subprocess.PIPE,
                                 stderr=subprocess.DEVNULL, timeout=3).stdout.decode()
            m = re.search(r"time=([\d.]+)", out)
            return float(m.group(1)) if m else None
        except Exception:                                     # noqa: BLE001
            return None

    def run_local(self, cmd, on_line, timeout=300.0):
        p = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, cwd=ROOT)
        for raw in iter(p.stdout.readline, b""):
            on_line(raw.decode("utf-8", "replace").rstrip())
        return p.wait()


class FakeShell(Shell):
    """Gia lap SSH cho thu nghiem (GOVOICE_STUDIO_FAKE_DOG=1). 'Agent' = dog_agent.py --fake tren 127.0.0.1."""

    PIDF = os.path.join(CONF_DIR, "fake_agent.pid")      # nhu ~/realprep/pids tren cho: song qua lan nap lai backend

    def __init__(self, cfg):
        super().__init__(cfg)
        self.log = os.path.join(CONF_DIR, "fake_agent.log")
        self.bridge, self.level = None, 0                     # "view" | "motion"
        try:
            pid, self.bridge, lv = open(self.PIDF).read().split()
            self.level = int(lv)
        except Exception:                                     # noqa: BLE001
            pass

    def _pid(self):
        try:
            return int(open(self.PIDF).read().split()[0])
        except Exception:                                     # noqa: BLE001
            return None

    def _agent_alive(self):
        pid = self._pid()
        if pid is None:
            return False
        try:
            os.kill(pid, 0)
            with open("/proc/%d/cmdline" % pid, "rb") as f:   # dung PID (khong pkill theo mau)
                return b"dog_agent.py" in f.read()
        except Exception:                                     # noqa: BLE001
            return False

    def _kill(self):
        pid = self._pid()
        if pid is not None and self._agent_alive():
            os.kill(pid, signal.SIGTERM)
            for _ in range(30):
                time.sleep(0.1)
                if not self._agent_alive():
                    break
            else:
                os.kill(pid, signal.SIGKILL)
        try:
            os.remove(self.PIDF)
        except OSError:
            pass
        self.bridge = None

    def ping(self):
        return 2.0 + (time.time() * 7 % 3)

    def ssh(self, script, timeout=20.0):
        time.sleep(0.3)
        if script.startswith(PROBE[:20]) or "@@ok" in script:
            procs = []
            if self.bridge:
                procs.append("@@proc 4101 python3 /home/unitree/go2_bridge/go2_hardware_bridge.py %s--lidar-rate 10"
                             % ("--allow-motion --max-vx %.2f " % 0.3 if self.bridge == "motion" else ""))
            if self._agent_alive():
                procs.append("@@proc %d python3 deploy/dog_agent.py (gia)" % self._pid())
            st = '{"battery_pct": 86, "motor_temp_max": 38, "body_height": 0.32, "blocked": ""}' if self.bridge else ""
            return 0, "\n".join(["@@ok", "@@host go2-orin-GIA", "@@uptime 5321.4", "@@load 0.42", "@@temp 47500",
                                 "@@disk 61", "@@bundle 1", "@@agentfile 1"] + procs
                                + (["@@status '%s'" % st] if st else [])) + "\n"
        if "estop.sh" in script:
            if self._agent_alive():
                os.kill(self._pid(), signal.SIGUSR1)
            return 0, "USR1 -> agent (gia)\n[estop.sh gia] 5 lenh 0 len /go2/cmd_vel\nkhong con real_trial / bridge\n"
        if "tail -n 120" in script:
            m = re.search(r"logs/(\w+)\.log", script)
            which = m.group(1) if m else "agent"
            if which == "agent" and os.path.exists(self.log):
                with open(self.log, encoding="utf-8", errors="replace") as f:
                    return 0, "".join(f.readlines()[-120:])
            return 0, "[%s.log gia] bridge %s, L1 10 Hz\n" % (which, self.bridge or "tat")
        return 0, "(gia) ok\n"

    def ssh_stream(self, script, on_line, timeout=180.0):
        if "start_stack.sh stop" in script:
            if self.bridge:
                on_line("TERM bridge (pgid 4101)")
            if self._agent_alive():
                on_line("TERM agent (pgid %s)" % self._pid())
            self._kill()
            time.sleep(1.0)
            on_line("khong con tien trinh nao")
            return 0
        if "dog_agent.py" in script and "setsid" in script:
            if self._agent_alive():
                on_line("LOI: agent dang chay (gia). Bam 'Tat tren cho' truoc.")
                return 2
            motion = "--allow-motion" in script
            lv = int(re.search(r"--speed-level (\d)", script).group(1))
            tok = re.search(r"GOVOICE_AGENT_TOKEN='([^']+)'", script).group(1)
            port = int(re.search(r"--port (\d+)", script).group(1))
            for ln, dt in (("== start_stack.sh (gia)", 0.2),
                           ("nac toc do %d -> real_trial.py --speed-level %d" % (lv, lv) if motion else "", 0.1),
                           ("[1] bridge %s, L1 10 Hz" % ("--allow-motion, kep theo nac %d" % lv if motion
                                                          else "CHI DOC (khong --allow-motion)"), 1.0),
                           ("--- kiem tan so (moi cai ~5 s)", 0.5), ("/go2/odom                   average rate: 44.1", 0.3),
                           ("/go2/imu/data               average rate: 200.3", 0.3),
                           ("/go2/lidar/points           average rate: 10.0", 0.3), ("Xong. Dung: bash deploy/start_stack.sh stop", 0.2)):
                if ln:
                    on_line(ln)
                time.sleep(dt)
            self.bridge, self.level = ("motion" if motion else "view"), lv
            py = os.path.join(ROOT, "venv", "bin", "python")
            cmd = [py if os.path.exists(py) else sys.executable, "-u", os.path.join(ROOT, "deploy", "dog_agent.py"),
                   "--fake", "--host", "127.0.0.1", "--port", str(port), "--speed-level", str(lv)]
            if motion:
                cmd.append("--allow-motion")
            env = dict(os.environ, GOVOICE_AGENT_TOKEN=tok)
            os.makedirs(CONF_DIR, exist_ok=True)
            on_line("== dog_agent.py --fake (gia, tren laptop 127.0.0.1:%d)" % port)
            p = subprocess.Popen(cmd, stdout=open(self.log, "w"), stderr=subprocess.STDOUT,
                                 stdin=subprocess.DEVNULL, env=env, cwd=ROOT, start_new_session=True)
            with open(self.PIDF, "w") as f:
                f.write("%d %s %d" % (p.pid, self.bridge, lv))
            on_line("agent pid %d" % p.pid)
            time.sleep(2.5)
            if self._agent_alive():
                on_line("XONG: agent dang chay")
                return 0
            on_line("LOI: agent da thoat (xem %s)" % self.log)
            return 4
        on_line("(gia) bo qua lenh")
        return 0

    def run_local(self, cmd, on_line, timeout=300.0):
        for ln in ("[gia] bash deploy/make_bundle.sh", "[1] kiem sha256 dong bang ... OK",
                   "[2] dist/govoice_real_GIA.tar.gz", "[gia] scp -> unitree@%s:~/" % self.cfg["ip"],
                   "[gia] tar xzf -> ~/%s" % self.cfg["dir"]):
            on_line(ln)
            time.sleep(0.3)
        return 0

    def kill_all(self):
        self._kill()


# --------------------------------------------------------------------------- lien ket
class DogLink:
    def __init__(self, feed=None):
        self.cfg = DogConfig()
        self.fake = FAKE
        self.sh = FakeShell(self.cfg) if FAKE else Shell(self.cfg)
        self.feed = feed
        self.lock = threading.Lock()
        self.job = {"name": "", "running": False, "code": None, "t": 0.0}
        self.joblog = collections.deque(maxlen=400)
        self.probe_res = None
        self.ack = False                 # xac nhan an toan (moi phien backend)
        self.token = self._load_token()
        self.state, self.state_t, self.rtt = None, 0.0, None
        self.err = ""
        self.boot = None
        self.grid = self.dgrid = None
        self.map_ver, self.map_t, self.map_seq = None, 0.0, 0
        self.fails = 0
        self.wifi_ps = self._wifi_powersave()
        threading.Thread(target=self._poll, daemon=True).start()

    # -- tien ich
    def log(self, text):
        self.joblog.append(text)

    def say(self, text):
        if self.feed is not None:
            self.feed.add("sys", text)

    def _load_token(self):
        try:
            return open(os.path.join(CONF_DIR, "dog_agent_token")).read().strip()
        except Exception:                                     # noqa: BLE001
            return ""

    def _new_token(self):
        self.token = secrets.token_urlsafe(16)
        p = os.path.join(CONF_DIR, "dog_agent_token")
        os.makedirs(CONF_DIR, exist_ok=True)
        with open(p, "w") as f:
            f.write(self.token)
        os.chmod(p, 0o600)
        return self.token

    @staticmethod
    def _wifi_powersave():
        """Wi-Fi laptop tiet kiem dien = nguyen nhan lon nhat lam giat (memory go2-run-onboard-not-over-wifi)."""
        try:
            for dev in os.listdir("/sys/class/net"):
                if os.path.isdir("/sys/class/net/%s/wireless" % dev) and shutil.which("iw"):
                    out = subprocess.run(["iw", "dev", dev, "get", "power_save"], stdout=subprocess.PIPE,
                                         stderr=subprocess.DEVNULL, timeout=2).stdout.decode()
                    if out.strip().endswith("on"):
                        return dev
        except Exception:                                     # noqa: BLE001
            pass
        return None

    @property
    def agent_url(self):
        host = "127.0.0.1" if self.fake else self.cfg["ip"]
        return "http://%s:%d" % (host, int(self.cfg["port"]))

    def http(self, method, path, body=None, timeout=1.5):
        req = urllib.request.Request(self.agent_url + path, method=method,
                                     data=None if body is None else json.dumps(body).encode(),
                                     headers={"X-Token": self.token, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.loads(r.read().decode("utf-8"))

    # -- hoi agent 5 lan/giay
    def _poll(self):
        while True:
            t0 = _now()
            if self.token:
                try:
                    st = self.http("GET", "/state", timeout=1.0)
                    self.rtt = (_now() - t0) * 1000.0
                    self.state, self.state_t, self.err, self.fails = st, _now(), "", 0
                    if st.get("boot") != self.boot:
                        if self.boot is not None:
                            self.say("Agent trên robot vừa khởi động lại: gốc toạ độ là vị trí của robot tại thời điểm đó")
                        self.boot = st.get("boot")
                        self.map_ver = None
                    if st.get("map_ver") != self.map_ver or _now() - self.map_t > 1.0:
                        self._fetch_map()
                except Exception as e:                        # noqa: BLE001
                    self.fails += 1
                    self.err = repr(e)[:120]
            time.sleep(max(0.05, 0.2 - (_now() - t0)))

    def _fetch_map(self):
        import numpy as np
        from nav_local import OccGrid
        m = self.http("GET", "/map", timeout=2.0)
        meta = (m["res"], m["x0"], m["y0"], m["nx"], m["ny"])
        if self.grid is None or (self.grid.res, self.grid.x0, self.grid.y0, self.grid.nx, self.grid.ny) != meta:
            kw = dict(res=m["res"], xmin=m["x0"], ymin=m["y0"], width=m["nx"] * m["res"], height=m["ny"] * m["res"])
            self.grid = OccGrid(**kw)
            self.dgrid = OccGrid(hit=1, miss=1, occ_thresh=3, **kw)
        for key, g, th in (("ev", self.grid, "thresh"), ("dev", self.dgrid, "dthresh")):
            a = np.frombuffer(zlib.decompress(base64.b64decode(m[key])), np.int8).reshape(m["ny"], m["nx"])
            with g.lock:
                g.ev = a.astype(np.int16)
            g.thresh = int(m.get(th, g.thresh))
        self.map_ver, self.map_t = (self.state or {}).get("map_ver"), _now()
        self.map_seq += 1

    # -- tinh trang lien ket
    def up(self):
        return self.state is not None and _now() - self.state_t < STALE_S

    def info(self):
        st = self.state if self.up() else None
        age = (_now() - self.state_t) if self.state_t else None
        q = "down"
        if st is not None:
            q = "good" if (self.rtt or 999) < 150 else "fair" if (self.rtt or 999) < 500 else "bad"
        odom_ok = bool(st and st.get("odom_age") is not None and st["odom_age"] < ODOM_STALE_S)
        status = (st or {}).get("status") or {}
        why = []
        if st is None:
            why.append("mất liên kết với agent trên robot (%.0f s)" % age if age is not None and self.token
                       else "chưa có liên kết tới agent trên robot")
        else:
            if not st.get("motion"):
                why.append("robot đang ở chế độ chỉ đọc")
            if not odom_ok:
                why.append("odom cũ")
            if status.get("blocked"):
                why.append("bridge chặn: %s" % status["blocked"])
        if not self.ack:
            why.append("chưa xác nhận an toàn")
        return {
            "fake": self.fake, "ip": self.cfg["ip"], "recent": self.cfg.d.get("recent", []), "user": self.cfg["user"],
            "port": self.cfg["port"], "dir": self.cfg["dir"], "ack": self.ack, "wifi_powersave": self.wifi_ps,
            "link": {"up": st is not None, "rtt_ms": None if self.rtt is None else round(self.rtt),
                     "age_s": None if age is None else round(age, 2), "quality": q, "err": self.err if st is None else "",
                     "has_token": bool(self.token)},
            "agent": st, "odom_ok": odom_ok, "motion_ok": not why, "why_not": why,
            "job": dict(self.job), "probe": self.probe_res,
        }

    def motion_check(self):
        i = self.info()
        return (True, "") if i["motion_ok"] else (False, "Không cho chạy: " + "; ".join(i["why_not"]))

    # -- viec SSH (1 viec 1 luc, chay nen, nhat ky xem duoc)
    def _run_job(self, name, fn):
        with self.lock:
            if self.job["running"]:
                return False, "Đang làm: " + self.job["name"]
            self.job = {"name": name, "running": True, "code": None, "t": time.time()}
        self.joblog.clear()

        def run():
            code = 1
            try:
                code = fn()
            except Exception as e:                            # noqa: BLE001
                self.log("LOI: %r" % e)
            self.job.update(running=False, code=code)
            self.say("%s: %s" % (name, "hoàn tất" if code == 0 else "lỗi (mã %s) — xem nhật ký robot" % code))
        threading.Thread(target=run, daemon=True).start()
        return True, name

    def probe(self):
        """Kiem tra ket noi CHI DOC: ping, SSH, uptime, nhiet, dia, tien trinh, pin (/go2/status neu bridge chay)."""
        t0 = time.time()
        ping = self.sh.ping()
        code, out = self.sh.ssh(PROBE % {"dir": self.cfg["dir"]}, timeout=15.0)
        res = {"t": t0, "ping_ms": None if ping is None else round(ping, 1), "ssh": code == 0 and "@@ok" in out,
               "procs": [], "pids": {}, "status": None, "msg": ""}
        for ln in out.splitlines():
            if not ln.startswith("@@"):
                continue
            k, _, v = ln[2:].partition(" ")
            v = v.strip()
            if k == "proc":
                res["procs"].append(v)
            elif k == "pid":
                n, _, p = v.partition(" ")
                res["pids"][n] = p
            elif k == "status":
                v = v.strip("'\"")
                try:
                    res["status"] = json.loads(v.replace("\\\"", "\""))
                except ValueError:
                    res["status"] = None
            elif k in ("uptime", "load", "temp", "disk"):
                try:
                    res[k] = float(v)
                except ValueError:
                    res[k] = None
            elif k in ("bundle", "agentfile"):
                res[k] = v == "1"
            elif k == "host":
                res[k] = v
        if res.get("temp"):
            res["temp_c"] = round(res["temp"] / 1000.0, 1)
        if not res["ssh"]:
            res["msg"] = (out.strip().splitlines() or ["không SSH được"])[-1][:200]
        res["bridge"] = any("go2_hardware_bridge" in p for p in res["procs"])
        res["bridge_motion"] = any("go2_hardware_bridge" in p and "--allow-motion" in p for p in res["procs"])
        res["agent"] = any("dog_agent" in p for p in res["procs"])
        dup = sum("go2_hardware_bridge.py" in p for p in res["procs"])
        res["dup_bridge"] = dup > 1
        self.probe_res = res
        return res

    def start(self, motion, level):
        if motion and not self.ack:
            return False, "Chưa xác nhận an toàn (cầm remote, L2+B là phanh)"
        tok = self._new_token()
        args = "--port %d --speed-level %d --controller C1~cs%s" % (int(self.cfg["port"]), level,
                                                                    " --allow-motion --stop" if motion else "")
        # --stop: lop dung gD (robot dung khi tinh ra va cham khong tranh duoc; yeu cau nguoi dung 30/11)
        script = START % {"dir": self.cfg["dir"], "token": tok, "agent_args": args,
                          "stack_env": ("LEVEL=%d" % level) if motion else "READONLY=1",
                          "label": ("chuyen dong, nac %d" % level) if motion else "chi doc"}
        name = ("Khởi động chuyển động (mức %d)" % level) if motion else "Khởi động chỉ đọc"
        self.boot = None
        return self._run_job(name, lambda: self.sh.ssh_stream(script, self.log, timeout=150.0))

    def stop(self):
        def fn():
            try:
                self.http("POST", "/stop", {"why": "tắt từ Studio"}, timeout=1.0)
            except Exception:                                 # noqa: BLE001
                pass
            code = self.sh.ssh_stream(STOP % {"dir": self.cfg["dir"]}, self.log, timeout=40.0)
            self.state = None
            return code
        return self._run_job("Dừng phần mềm trên robot", fn)

    def deploy(self):
        """make_bundle.sh (kiem sha dong bang) -> scp -> giai nen vao ~/<dir>. Khong chay gi khac tren cho."""
        c = self.cfg

        def fn():
            code = self.sh.run_local(["bash", os.path.join(ROOT, "deploy", "make_bundle.sh")], self.log)
            if code != 0:
                return code
            if self.fake:
                return 0
            import glob
            tars = sorted(glob.glob(os.path.join(ROOT, "dist", "govoice_real_*.tar.gz")), key=os.path.getmtime)
            if not tars:
                self.log("LOI: khong thay dist/govoice_real_*.tar.gz")
                return 2
            tar = tars[-1]
            dst = "%s@%s:" % (c["user"], c["ip"])
            code = self.sh.run_local(["scp", "-i", os.path.expanduser(c["key"]), "-o", "BatchMode=yes",
                                      "-o", "ConnectTimeout=5", tar, dst], self.log)
            if code != 0:
                return code
            return self.sh.ssh_stream("set -e; mkdir -p ~/%s && tar xzf ~/%s -C ~/%s && echo 'XONG: da giai nen'\n"
                                      % (c["dir"], os.path.basename(tar), c["dir"]), self.log, timeout=60.0)
        return self._run_job("Triển khai phần mềm lên robot", fn)

    def estop(self):
        """E-STOP: (1) HTTP /estop toi agent (huy + lenh 0) NGAY; (2) song song qua SSH: USR1 agent + deploy/estop.sh."""
        out = {"agent": False, "ssh": "đang gửi"}

        def ssh():
            code, txt = self.sh.ssh(ESTOP % {"dir": self.cfg["dir"]}, timeout=15.0)
            for ln in txt.splitlines():
                self.log("[estop] " + ln)
            self.say("E-STOP qua SSH: " + ("hoàn tất" if code == 0 else "lỗi (mã %s) — dùng remote L2+B" % code))
        threading.Thread(target=ssh, daemon=True).start()        # SSH truoc: khong doi HTTP (lien ket co the dut)
        try:
            out["agent"] = bool(self.http("POST", "/estop", {}, timeout=0.8).get("ok"))
        except Exception:                                     # noqa: BLE001
            out["agent"] = False
        return out

    def remote_log(self, which):
        if which not in ("agent", "bridge", "live_view", "viz_relay"):
            which = "agent"
        code, out = self.sh.ssh(LOGS % {"which": which}, timeout=10.0)
        return out.splitlines()[-120:]

    def set_origin(self, x, y, yaw):
        return self.http("POST", "/origin", {"x": x, "y": y, "yaw": yaw}, timeout=2.0)

    def shutdown(self):
        if self.fake:
            self.sh.kill_all()


# --------------------------------------------------------------------------- "robot" cho GoVoiceSim
class _CancelEvent(threading.Event):
    """r._cancel.set() (Studio doi dich / E-STOP) -> bao agent huy viec dang chay tren cho."""

    def __init__(self, proxy):
        super().__init__()
        self.proxy = proxy

    def set(self):
        super().set()
        try:
            self.proxy.link.http("POST", "/cancel", {"preempt": bool(self.proxy.preempted)}, timeout=1.0)
        except Exception:                                     # noqa: BLE001
            pass
        self.proxy.preempted = False


class _Movers:
    def __init__(self, proxy):
        self.proxy = proxy

    def movers(self):
        st = self.proxy.link.state if self.proxy.link.up() else None
        return [{"p": (p["x"], p["y"]), "v": (p["vx"], p["vy"])} for p in ((st or {}).get("people") or [])]


class DogProxyTools:
    """Giao dien robot ma GoVoiceSim/AsyncExecutor/Studio dung, nhung viec CHAY tren cho (deploy/dog_agent.py)."""

    def __init__(self, link=None, ns="go2", label=None, waypoints=None, **_kw):
        from reflex_matcher import norm
        self.link = link
        self.ns = ns
        self.label = label or "go2"
        self.waypoints = {norm(str(k)): v for k, v in (waypoints or {}).items()}
        self.resolver = None
        self.preempted = False
        self._cancel = _CancelEvent(self)
        self.tracker = _Movers(self)
        self.last_place = None
        self._ctrl = None
        self.use_depth = False
        self.goto_speed, self.goto_turn = 0.35, 0.8

    # -- trang thai doc tu agent
    def _st(self):
        return self.link.state if self.link.up() else None

    def map_pose(self):
        st = self._st()
        p = st and st.get("pose")
        return tuple(p) if p else None

    @property
    def state(self):
        st = self._st()
        if st is None:
            return "mất liên kết"
        return st.get("state") or "chờ lệnh"

    @state.setter
    def state(self, v):
        pass

    @property
    def goal(self):
        st = self._st()
        g = st and st.get("goal")
        return tuple(g) if g else None

    @goal.setter
    def goal(self, v):
        pass

    @property
    def local_traj(self):
        st = self._st()
        return [tuple(q) for q in (st or {}).get("local") or []]

    @property
    def last_path(self):
        st = self._st()
        return [tuple(q) for q in (st or {}).get("path") or []]

    @property
    def grid(self):
        return self.link.grid

    @property
    def depth_grid(self):
        return self.link.dgrid

    @property
    def controller(self):
        st = self._st()
        return (st or {}).get("controller", "C1~cs")

    @controller.setter
    def controller(self, name):
        r = self.link.http("POST", "/controller", {"name": name}, timeout=2.0)
        if not r.get("ok"):
            raise ValueError(r.get("msg", "agent từ chối"))

    def free_distance(self, ux, uy, margin=0.08):
        st = self._st()
        f = (st or {}).get("free")
        return float("inf") if f is None else float(f)

    def odom_fresh(self, max_age=1.0):
        st = self._st()
        return bool(st and st.get("odom_age") is not None and st["odom_age"] < max_age)

    def wait_ready(self, timeout=5.0):
        t_end = _now() + timeout
        while _now() < t_end and not self.odom_fresh():
            time.sleep(0.1)
        return self.odom_fresh()

    def wait_sensors(self, timeout=10.0):
        t_end = _now() + timeout
        while _now() < t_end:
            st = self._st()
            if st and st.get("lidar_age") is not None and st["lidar_age"] < 1.0:
                return True
            time.sleep(0.1)
        return False

    def nearest_place(self):
        here = self.map_pose() or (0.0, 0.0, 0.0)
        best = (None, float("inf"))
        for name, wp in self.waypoints.items():
            p = wp.get("pose") if isinstance(wp, dict) else wp
            d = math.hypot(here[0] - float(p[0]), here[1] - float(p[1]))
            if d < best[1]:
                best = (name, d)
        return best

    # -- viec: chuyen sang agent, cho xong
    def execute(self, act):
        tool = (act.get("tool") or "").lower()
        if tool == "stop":
            return self.stop()
        if tool == "go_to":                                   # ten diem -> toa do o LAPTOP (agent khong biet ten)
            return self._go_to(str((act.get("args") or {}).get("location", "")))
        ok, why = self.link.motion_check()
        if not ok:
            return "[%s] %s" % (self.label, why)
        threading.Event.clear(self._cancel)
        try:
            r = self.link.http("POST", "/exec", act, timeout=2.0)
        except Exception as e:                                # noqa: BLE001
            return "[%s] không gửi được tới robot: %r" % (self.label, e)
        if not r.get("ok"):
            return "[%s] robot từ chối: %s" % (self.label, r.get("msg", ""))
        jid = r["id"]
        miss = 0
        while True:
            if threading.Event.is_set(self._cancel):
                return "[%s] bỏ việc (đổi lệnh)" % self.label
            time.sleep(0.25)
            try:
                res = self.link.http("GET", "/result?id=%d" % jid, timeout=1.5)
                miss = 0
                if res.get("done"):
                    return res.get("result") or "[%s] xong" % self.label
            except Exception:                                 # noqa: BLE001
                miss += 1
                if miss * 0.25 > 4.0:                         # agent tu dung sau 3 s mat lien lac
                    return "[%s] mất liên kết với robot: agent tự dừng" % self.label

    def _go_to(self, location):
        from reflex_matcher import norm
        key = norm(location)
        if key == "cho cu" and self.last_place:
            x, y, yaw = self.last_place
            return self.execute({"tool": "go_to_pose", "args": {"x": x, "y": y, "yaw": yaw, "name": "chỗ cũ"}})
        wp = self.waypoints.get(key)
        if wp is None and self.resolver is not None:
            got = self.resolver(location, self.map_pose())
            if got is not None:
                gx, gy, gyaw, label = got
                return self.execute({"tool": "go_to_pose", "args": {"x": gx, "y": gy, "yaw": gyaw, "name": label}})
        if wp is None:
            return "[%s] khong tim thay diem '%s'. Cac diem: %s" % (self.label, location,
                                                                 ", ".join(self.waypoints) or "(chua co)")
        goal = wp.get("pose") if isinstance(wp, dict) else wp
        self.last_place = self.map_pose()
        a = {"x": float(goal[0]), "y": float(goal[1]), "name": location}
        if len(goal) > 2:
            a["yaw"] = float(goal[2])
        return self.execute({"tool": "go_to_pose", "args": a})

    def stop(self):
        threading.Event.set(self._cancel)
        try:
            self.link.http("POST", "/stop", {}, timeout=1.0)
            return "[%s] Da dung." % self.label
        except Exception as e:                                # noqa: BLE001
            return "[%s] gửi lệnh dừng lỗi: %r (dùng remote L2+B)" % (self.label, e)
