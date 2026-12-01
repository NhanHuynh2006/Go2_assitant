"""Do thoi gian ctrl.step (ms) cua cac cau hinh tren MAY NAY, cung the gioi, tuan tu, 1 tien trinh (nhu deploy/bench_steps.py
nhung qua bo boc C2 de dung duoc cau hinh c2 va ~stop). Ket qua dieu huong khong dung de chon gi.
Dung: C2_BASE=g2r G2R_LAG=meas DB_CAP=1.0,0.5,1.5 DB_LEVEL=3 [C2_PERC=l1 ...] python bench.py <seed_lo-seed_hi> <cau hinh...>"""
import os
import sys
import time
HERE = os.path.dirname(os.path.abspath(__file__))
seeds, cfgs = sys.argv[1], sys.argv[2:]
sys.argv = [sys.argv[0], "--worker", "/dev/null"]
import importlib.util                                   # noqa: E402
sp = importlib.util.spec_from_file_location("c2fs", HERE + "/c2_fastsim.py")
M = importlib.util.module_from_spec(sp)
sp.loader.exec_module(M)
F, RR = M.F, M.RR
import numpy as np                                       # noqa: E402
REC = {}
_mk = RR.RosRobotTools._make_ctrl


def mk(self):
    c = _mk(self)
    s0 = c.step
    key = self.controller

    def step(*a, **k):
        t = time.perf_counter()
        o = s0(*a, **k)
        REC.setdefault(key, []).append((time.perf_counter() - t) * 1000)
        return o
    c.step = step
    return c


RR.RosRobotTools._make_ctrl = mk
lo, hi = (int(v) for v in seeds.split("-"))
worlds = [s for s in range(lo, hi + 1) if F.gen_world(s)["crowd"]]
for s in worlds:
    W = F.gen_world(s)
    for c in cfgs:
        F.run_episode(W, c, 0, "go2real" if os.environ.get("C2_BASE", "g2r") == "g2r" else "go2")
for c in cfgs:
    v = np.array(REC.get(c, [0]))
    print("%-60s n=%5d mean %.1f p50 %.1f p95 %.1f p99 %.1f ms" % (c[:60], len(v), v.mean(), np.median(v), np.percentile(v, 95), np.percentile(v, 99)))
