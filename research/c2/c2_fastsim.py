"""C2 (agent ALGO, 30/11/2026): bo boc fastsim de thu bo dieu khien moi C2 MA KHONG sua tep dong bang.
Nap mot trong cac bo boc tham do co san (chay fastsim tu ban chup chi-doc results/frozen_C1/snap):
  C2_BASE=g2r  (mac dinh) research/go2real_fastsim.py  (dong hoc robot thuc M7; G2R_LAG=meas|fit|go2; DB_CAP, DB_LEVEL)
  C2_BASE=db              research/db_fastsim.py       (regime go2 gia dinh + vung chet; DB_MODE, DB_CAP, DB_LEVEL)
  C2_BASE=plain           fastsim.py cua ban chup      (champ / champ2 / go2 nhu cac vong ALGO 1-3)
roi them:
  - cau hinh bat dau bang "c2" -> research/c2/nav_c2.make(robot) (lop con cua PRISM3), di qua _navigate_mpc nhu C1;
    moi cau hinh khac (C1, B1, ...) di qua ma dong bang KHONG doi.
  - C2_TRACE=<thu muc>: ghi vet tung luot (lenh, van toc, nguoi, vet bam) de chan doan (khong anh huong ket qua).
Dung: C2_BASE=g2r G2R_LAG=meas DB_CAP=0.6,0.3,1.0 DB_LEVEL=1 python research/c2/c2_fastsim.py --regime go2real <doi so fastsim>"""
import importlib.util
import json
import math
import os
import re
import subprocess
import sys

ROOT = "/home/nhanhuynh/Documents/Go2_assitant"
HERE = os.path.abspath(__file__)
C2DIR = os.path.dirname(HERE)
BASE = os.environ.get("C2_BASE", "g2r")
for _i, _a in enumerate(sys.argv[:-1]):
    if _a in ("--out", "--worker"):
        sys.argv[_i + 1] = os.path.abspath(sys.argv[_i + 1])
if BASE == "plain":
    SNAP = ROOT + "/results/frozen_C1/snap"
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != C2DIR]
    sys.path.insert(0, SNAP)
    os.chdir(SNAP)
    import fastsim as F                                    # noqa: E402
    _PROBE_FILE = None
else:
    _PROBE_FILE = ROOT + "/research/" + {"g2r": "go2real_fastsim.py", "db": "db_fastsim.py"}[BASE]
    _sp = importlib.util.spec_from_file_location("c2_probe_base", _PROBE_FILE)
    G = importlib.util.module_from_spec(_sp)
    _sp.loader.exec_module(G)                              # dat sys.path (ban chup dau tien), chdir, va va Sim
    F = G.F
assert os.path.dirname(os.path.abspath(F.__file__)) == ROOT + "/results/frozen_C1/snap"
sys.path.append(C2DIR)
sys.path.append(ROOT + "/deploy")                                     # nav_c2 (sau ban chup: khong che ten nao cua ban chup)
import numpy as np                                         # noqa: E402
import robot_ros as RR                                     # noqa: E402  (ban chup)

_mk, _nav = RR.RosRobotTools._make_ctrl, RR.RosRobotTools._navigate


def _make_ctrl(self):
    full = self.controller
    stop = re.search(r"~stop([vm]?)(2?)(?=~|:|$)", full.split(":")[0])
    if stop:                                               # lop an toan trien khai deploy/stop_guard.py, CHUNG cho moi bo dieu khien
        self.controller = full.replace(stop.group(0), "", 1)
    try:
        if self.controller.startswith("c2"):
            import nav_c2
            c = nav_c2.make(self)
        else:
            c = _mk(self)
    finally:
        self.controller = full
    if stop:
        import stop_guard
        gp = {k: float(v) for k, v in (kv.split("=") for kv in os.environ.get("C2_GUARD", "").split(",") if kv)}
        stop_guard.wrap_ctrl(c, stop_guard.StopGuard(mode={"v": "evade", "m": "min", "": "pass"}[stop.group(1)],
                                                     v2=bool(stop.group(2)) or stop.group(1) == "m", **gp))
    return c


def _navigate(self, gx, gy, tol=0.2, timeout=None, line=None):
    if self.controller.startswith("c2"):
        return self._navigate_mpc(gx, gy, tol=tol, timeout=timeout, line=line)
    return _nav(self, gx, gy, tol=tol, timeout=timeout, line=line)


RR.RosRobotTools._make_ctrl = _make_ctrl
RR.RosRobotTools._navigate = _navigate

# ---------------------------------------------------------------- P0: nhan thuc NGUOI kieu L1 (tuy chon, LIT2 P0)
PERC = os.environ.get("C2_PERC", "")
if PERC == "l1":
    # Chi doi cach LiDAR thay NGUOI (vat tinh giu nguyen): tia trung nguoi chi tra ve neu (a) tam <= R(goc): R = C2_PR phia
    # truoc (|goc| <= 120 do), 0 phia sau (|goc| >= 150 do), noi tuyen tinh o giua; (b) nguoi dang "thay duoc" theo xich Markov
    # bat/tat moi lan quet (C2_POFF, C2_PON) -> vet dut quang. Tat depth cho ca robot (deploy: real_trial --no-depth).
    # Hieu chinh voi REPORT_REALPREP §8 (xac nhan trung vi 1,6 m; ton tai trung vi 1,3 s): research/c2/perc_calib.py.
    PR = float(os.environ.get("C2_PR", "2.1"))
    POFF = float(os.environ.get("C2_POFF", "0.0"))
    PON = float(os.environ.get("C2_PON", "0.5"))
    _init_p = F.Sim.__init__

    def _init_l1(self, *a, **k):
        _init_p(self, *a, **k)
        self.r.use_depth = False
        self._vis = None
        self._prng = np.random.default_rng(np.random.SeedSequence([self.W["seed"], 4242]))

    def _sense_l1(self):
        """ban sao fastsim.Sim.sense (ban chup); chi doi tia trung nguoi va bo D435i (use_depth=False)."""
        r, now = self.r, self.clock.t
        x, y, yaw = self.x
        c, s = math.cos(yaw), math.sin(yaw)
        ppl = self.people()
        if self._vis is None or len(self._vis) != len(ppl):
            self._vis = np.ones(len(ppl), bool)
        flip = self._prng.random(len(ppl))
        self._vis = np.where(self._vis, flip >= POFF, flip < PON)
        rot = np.array([[c, s], [-s, c]])
        lx, ly = x + .2 * c, y + .2 * s
        th = np.linspace(-math.pi, math.pi, 360, endpoint=False)
        d = self.boxes.cast(lx, ly, th, 6.0)
        rel = np.abs(np.arctan2(np.sin(th - yaw), np.cos(th - yaw)))
        Rg = PR * np.clip((math.radians(150) - rel) / math.radians(30), 0, 1)
        for i, p in enumerate(ppl):
            if not self._vis[i]:
                continue
            dp = F.cast_circles(lx, ly, th, [(p[0], p[1], p[2])], 6.0)
            d = np.where((dp < d) & (dp <= Rg), dp, d)
        dm = d + self.rng.normal(size=len(d)) * .01
        drop = self.rng.random(len(d)) < .02
        hit = (d < 5.99) & (d > .5) & ~drop
        pts = np.stack([lx + dm[hit] * np.cos(th[hit]), ly + dm[hit] * np.sin(th[hit])], 1)
        pb = (pts - [x, y]) @ rot.T
        rr = np.hypot(pb[:, 0], pb[:, 1])
        ok = rr > .42
        r.local_obs, r.local_t = pb[ok], now
        wpts = pts[ok]
        if self.k % 4 == 0:
            fm = (d >= 5.99) & ~drop
            free = np.stack([lx + 4.2 * np.cos(th[fm]), ly + 4.2 * np.sin(th[fm])], 1)
            wpts = r.track_and_filter(wpts, (x, y), now)
            r.grid.integrate(lx, ly, wpts, free_pts=free)
            r.grid.decay(period=1.0)
            r.depth_grid.decay(period=1.0)
        r.local_depth, r.depth_t = np.empty((0, 2)), now

    F.Sim.__init__, F.Sim.sense = _init_l1, _sense_l1

# ---------------------------------------------------------------- vet chan doan (tuy chon)
TRACE = os.environ.get("C2_TRACE", "")
if TRACE:
    _init_prev, _check_prev, _run_prev = F.Sim.__init__, F.Sim.check, F.run_episode

    def _init_t(self, *a, **k):
        _init_prev(self, *a, **k)
        F._c2_sim = self
        self._trace = []

    def _check_t(self, *a, **k):
        try:
            tr = [(round(float(t["p"][0]), 2), round(float(t["p"][1]), 2), round(float(t["v"][0]), 2), round(float(t["v"][1]), 2))
                  for t in self.r.tracker.movers()]
            self._trace.append(dict(t=round(self.clock.t - self.t0, 2), x=[round(float(v), 3) for v in self.x],
                                    v=[round(float(v), 3) for v in self.v], u=[round(float(v), 3) for v in self.cmd],
                                    p=[[round(float(q), 2) for q in p] for p in self.people()], trk=tr))
        except Exception:                                  # noqa: BLE001
            pass
        return _check_prev(self, *a, **k)

    def _run_t(W, config, trial, regime="champ", oracle=False):
        row = _run_prev(W, config, trial, regime, oracle)
        s = getattr(F, "_c2_sim", None)
        if s is not None:
            os.makedirs(TRACE, exist_ok=True)
            fn = os.path.join(TRACE, f"{W['seed']}_{trial}_{config.split(':')[0].replace('~', '_').replace('+', 'P')}.json")
            json.dump(dict(row={k: v for k, v in row.items() if k != "traj"}, goal=W["goal"], trace=s._trace), open(fn, "w"))
        return row

    F.Sim.__init__, F.Sim.check, F.run_episode = _init_t, _check_t, _run_t

# ---------------------------------------------------------------- thong ke lop ~stop (tuy chon)
GLOG = os.environ.get("C2_GLOG", "")
if GLOG:
    _init_g, _run_g = F.Sim.__init__, F.run_episode

    def _init_gl(self, *a, **k):
        _init_g(self, *a, **k)
        F._c2_simg = self

    def _run_gl(W, config, trial, regime="champ", oracle=False):
        row = _run_g(W, config, trial, regime, oracle)
        g = getattr(getattr(getattr(F, "_c2_simg", None), "r", None), "_ctrl", None)
        g = getattr(g, "stop_guard", None)
        if g is not None:
          try:
            with open(GLOG, "a") as fo:
                fo.write(json.dumps(dict(world=W["seed"], config=config, cycles=g.n_cycles, stop=g.n_stop, trig=g.n_trig,
                                         evade=g.n_evade, success=row.get("success"), why=row.get("why"))) + "\n")
          except OSError as e:                             # khong de loi ghi thong ke lam hong ket qua luot
            print("GLOG loi", e, file=sys.stderr)
        return row

    F.Sim.__init__, F.run_episode = _init_gl, _run_gl

# ---------------------------------------------------------------- tien trinh con chay lai CHINH tep nay
_FS = os.path.abspath(F.__file__)
_PROBE = os.path.abspath(_PROBE_FILE) if _PROBE_FILE else None
_Popen0 = G._Popen if BASE != "plain" else subprocess.Popen
subprocess.Popen = lambda cmd, *a, **k: _Popen0([HERE if c in (_FS, _PROBE) else c for c in cmd] if isinstance(cmd, list) else cmd, *a, **k)
if __name__ == "__main__":
    F.main()
