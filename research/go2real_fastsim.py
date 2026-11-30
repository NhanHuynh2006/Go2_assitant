"""THAM DO (agent DYN, 30/11/2026): regime "go2real" = dong hoc Go2 THAT do giai doan 1-3 (dyn/fit_real2.py,
dyn/results/fit2_s123.json) thay cho dong hoc gia dinh cua regime go2. Chay fastsim tu ban chup chi-doc nhu
research/db_fastsim.py; KHONG sua fastsim.py, KHONG sua dyn/go2_params.* (deu nam trong SHA256SUMS_TEST).
  - Sim.__init__ goc chay voi regime "go2real" (nhanh else = go2: rut so tu self.rng y het go2 -> nguoi/the gioi
    cung chuoi ngau nhien, ghep cap duoc voi results/DEV_spd_L*); lac than (wob) giu cua go2.
  - Sau do ghi de dong hoc bang mot mau bootstrap cua mo hinh da khop (rng rieng theo the gioi/luot) x sai so thang odom.
  - Sim.substep thay bang ban sao cua substep dong bang, chi doi muc tieu van toc: v_ss = smap(cmd) (cong dang buoc +
    he so + do lech) va bac 1 dung 1-exp(-h/tau) nhu luc khop; giu kep gia toc, lac than, cam bien, kiem va cham.
  - Bridge kep lenh theo DB_CAP; DB_LEVEL dat gioi han bo dieu khien qua deploy/speed_level.py (nhu db_fastsim.py).
Dung: DB_CAP=0.6,0.3,1.0 DB_LEVEL=1 [G2R_POINT=1] [G2R_LAG=go2] python research/go2real_fastsim.py --regime go2real <doi so fastsim>"""
import sys, os, math, subprocess, importlib.util
import numpy as np
ROOT = "/home/nhanhuynh/Documents/Go2_assitant"
SNAP = ROOT + "/results/frozen_C1/snap"
HERE = os.path.abspath(__file__)
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != os.path.dirname(HERE)]
for _i, _a in enumerate(sys.argv[:-1]):
    if _a in ("--out", "--worker"):
        sys.argv[_i + 1] = os.path.abspath(sys.argv[_i + 1])
_sp = importlib.util.spec_from_file_location("go2_real_live", ROOT + "/dyn/go2_real.py")   # tai theo duong dan: khong che ban chup
G2R = importlib.util.module_from_spec(_sp); _sp.loader.exec_module(G2R)
sys.path.insert(0, SNAP); os.chdir(SNAP)
import fastsim as F                      # noqa: E402
assert os.path.dirname(os.path.abspath(F.__file__)) == SNAP
CAP = np.array([float(x) for x in os.environ.get("DB_CAP", "0.3,0.15,0.5").split(",")])
LEVEL = os.environ.get("DB_LEVEL", "")
POINT = os.environ.get("G2R_POINT", "") == "1"
LAG = os.environ.get("G2R_LAG", "fit")          # fit | go2 | meas
P = G2R.load(os.environ.get("G2R_FIT") or None)
sys.path.insert(1, ROOT + "/deploy")
import speed_level as SL                       # noqa: E402
_init = F.Sim.__init__


class Q(list):
    def append(self, item):
        t, u = item
        super().append((t, np.clip(u, -CAP, CAP)))      # bridge kep; vung chet/cong nam trong substep (robot)


def _init2(self, W, config, trial, regime="go2real", oracle=False, tmax=300.0):
    _init(self, W, config, trial, regime=regime, oracle=oracle, tmax=tmax)
    r = np.random.default_rng(np.random.SeedSequence([W["seed"], trial, 1130]))   # rieng, khong dung rng cua sim
    q = G2R.sample(r, P, point=POINT)
    self._g2r = q
    if LAG != "go2":                            # mac dinh: tre/tau/gia toc da khop tu odom
        self.tau = np.array([q["taux"], q["tauy"], q["tauw"]])
        self.acc = np.array([q["ax"], q["ay"], q["aw"]])
        self.delay = float(q["d"])
    if LAG == "meas":                           # 30/11 coordinator: tre DO TU BUOC LENH (dyn/step_latency.py, 41 buoc)
        # IMU bat dau doi sau ~0,05 s; tre hieu dung theo vi tri 0,04-0,09 s (tre + tau) -> tre U(.04,.06), tau U(.02,.05)
        self.delay = float(r.uniform(.04, .06))
        self.tau = r.uniform(.02, .05, 3)
    # G2R_LAG=go2: giu tau/tre/gia toc gia dinh cua regime go2 (go2_params.yaml dong bang); chi thay phan tinh.
    # Ly do: twist odom phan ung sau ~30 ms (co the la van toc lenh cua bo dieu khien dang buoc, khong phai than that).
    self.cmdq = Q()
    if LEVEL:
        SL.apply(self.r, level=int(LEVEL))


def _substep2(self, h):
    """ban sao fastsim.Sim.substep (ban chup), chi doi dong 'tgt' va he so loc."""
    now = self.clock.t = self.clock.t + h
    while self.cmdq and self.cmdq[0][0] <= now:
        self.cmd = self.cmdq.pop(0)[1]
    a = 1 - np.exp(-h / self.tau)
    tgt = G2R.smap(self.cmd, self._g2r, P["form"])
    dv = np.clip(a * (tgt - self.v), -self.acc * h, self.acc * h)
    w = self.v + dv
    self.v = w
    moving = np.abs(self.cmd).sum() > .02
    rho = math.exp(-h / .15)
    sw = rho * self.sway + math.sqrt(1 - rho * rho) * self.rng.normal(size=3) * (self.wob if moving else 0.0)
    dsw, self.sway = sw - self.sway, sw
    c, s = math.cos(self.x[2]), math.sin(self.x[2])
    self.x = self.x + h * np.array([w[0] * c - w[1] * s, w[0] * s + w[1] * c, w[2]]) + dsw
    if self.crowd:
        self.crowd.step(h)
    for cc in self.carts:
        cc.step(h)
    self.k += 1
    if self.k % 2 == 0:
        self.sense()
        self.check()
    self.r.odom = (self.x[0], self.x[1], self.x[2], now)
    if now - self.t0 > self.tmax:
        raise F.EpisodeEnd("het gio")


F.Sim.__init__ = _init2
F.Sim.substep = _substep2
_FS = os.path.abspath(F.__file__); _Popen = subprocess.Popen
subprocess.Popen = lambda cmd, *a, **k: _Popen([HERE if c == _FS else c for c in cmd] if isinstance(cmd, list) else cmd, *a, **k)
if __name__ == "__main__":
    F.main()
