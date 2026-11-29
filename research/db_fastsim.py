"""THAM DO (coordinator, 29/11): vung chet SportClient.Move DO TREN CHO THAT (dyn/deadband_real.py, giai doan 1)
anh huong the nao toi C1 vs B1 trong fastsim regime go2, va bu vung chet (nang lenh nho) co cuu duoc khong.
Chay fastsim tu ban chup chi-doc; thay sim.cmdq bang danh sach bien doi lenh khi append. KHONG sua fastsim.py.
  bridge: kep CAP (vx,vy,wz)  -> [LIFT: neu 0.05<n<L thi nhan L/n roi kep lai]  -> cho: VUNG CHET (DB_MODE) -> gain regime
  n = |(vx/.5, vy/.5, wz/1)|
  DB_MODE=none | gate (cong dang buoc chung: he so clip((n-n0)/(n1-n0)), n0~U(.12,.2), n1~U(.4,.6))
          | axis (rieng truc, bi quan: x d0 U(.08,.12) d1 U(.25,.32); y U(.12,.16)/U(.35,.45); w U(.18,.24)/U(.7,.9))
  DB_GOTO=vx,wz: gioi han bo dieu khien (mac dinh dong bang 0.6,1.0); vy bo dieu khien giu 0.3, bridge kep vy theo DB_CAP
Dung: DB_MODE=gate DB_CAP=0.3,0.15,0.5 DB_LIFT=0 python research/db_fastsim.py <doi so fastsim>"""
import sys, os, subprocess
import numpy as np
SNAP = "/home/nhanhuynh/Documents/Go2_assitant/results/frozen_C1/snap"
HERE = os.path.abspath(__file__)
sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != os.path.dirname(HERE)]
for _i, _a in enumerate(sys.argv[:-1]):
    if _a in ("--out", "--worker"):
        sys.argv[_i + 1] = os.path.abspath(sys.argv[_i + 1])
sys.path.insert(0, SNAP); os.chdir(SNAP)
import fastsim as F                      # noqa: E402
assert os.path.dirname(os.path.abspath(F.__file__)) == SNAP
MODE = os.environ.get("DB_MODE", "none")
CAP = np.array([float(x) for x in os.environ.get("DB_CAP", "0.3,0.15,0.5").split(",")])
LIFT = float(os.environ.get("DB_LIFT", "0"))
LEVEL = os.environ.get("DB_LEVEL", "")        # 0..7: deploy/speed_level.py (goto + truc y MPPI); bridge kep = DB_CAP
sys.path.insert(1, "/home/nhanhuynh/Documents/Go2_assitant/deploy")
import speed_level as SL                       # noqa: E402
GOTO = os.environ.get("DB_GOTO", "")          # "vx,wz": nang gioi han BO DIEU KHIEN (goto_speed = vx/1.7, goto_turn = wz/1.25), nhu nut toc do tren cho
NORM = np.array([.5, .5, 1.0])
_init = F.Sim.__init__


class Q(list):
    def __init__(self, sim):
        super().__init__(); self.s = sim

    def append(self, item):
        t, u = item
        u = np.clip(u, -CAP, CAP)
        n = float(np.linalg.norm(u / NORM))
        if LIFT > 0 and .05 < n < LIFT:
            u = np.clip(u * (LIFT / n), -CAP, CAP)
            n = float(np.linalg.norm(u / NORM))
        p = self.s._db
        if MODE == "gate":
            u = u * min(1.0, max(0.0, (n - p[0]) / (p[1] - p[0])))
        elif MODE == "axis":
            a = np.abs(u)
            u = u * np.clip((a - p[0]) / (p[1] - p[0]), 0, 1)
        super().append((t, u))


def _init2(self, W, config, trial, regime="champ", oracle=False, tmax=300.0):
    _init(self, W, config, trial, regime=regime, oracle=oracle, tmax=tmax)
    r = np.random.default_rng(np.random.SeedSequence([W["seed"], trial, 991]))   # rieng, khong dung rng cua sim
    if MODE == "gate":
        self._db = (r.uniform(.12, .2), r.uniform(.4, .6))
    else:
        self._db = (np.array([r.uniform(.08, .12), r.uniform(.12, .16), r.uniform(.18, .24)]),
                    np.array([r.uniform(.25, .32), r.uniform(.35, .45), r.uniform(.7, .9)]))
    self.cmdq = Q(self)
    if GOTO:
        vx, wz = (float(x) for x in GOTO.split(","))
        self.r.goto_speed, self.r.goto_turn = vx / 1.7, wz / 1.25
    if LEVEL:                                   # nac toc do: CUNG ham voi cho that (deploy/speed_level.py)
        SL.apply(self.r, level=int(LEVEL))


F.Sim.__init__ = _init2
_FS = os.path.abspath(F.__file__); _Popen = subprocess.Popen
subprocess.Popen = lambda cmd, *a, **k: _Popen([HERE if c == _FS else c for c in cmd] if isinstance(cmd, list) else cmd, *a, **k)
if __name__ == "__main__":
    F.main()
