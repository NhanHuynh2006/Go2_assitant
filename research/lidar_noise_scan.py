"""Do nhieu LiDAR tren ban ghi that (chi doc .db3). Moi lan quet: so diem, ty le diem CO LAP (khong co diem nao khac
trong 0.2 m), so diem rat gan (< 0.5 m). In phan phoi va cac lan quet te nhat de tim "lau lau bi nhieu".
  python3 research/lidar_noise_scan.py BAG.db3 [/go2/lidar/points]"""
import sys, numpy as np
from scipy.spatial import cKDTree
sys.path.insert(0, __import__("os").path.dirname(__import__("os").path.dirname(__import__("os").path.abspath(__file__))))
from dyn import bagio
bag, topic = sys.argv[1], (sys.argv[2] if len(sys.argv) > 2 else "/go2/lidar/points")
rows = []
t0 = None
for t, (st, fr, a) in bagio.read(bag, topic):
    t0 = t if t0 is None else t0
    P = np.stack([a["x"], a["y"], a["z"]], 1).astype(np.float64)
    P = P[np.isfinite(P).all(1)]
    r = np.linalg.norm(P[:, :2], axis=1)
    m = (r > 0.15) & (r < 8.0)
    Q = P[m]
    if len(Q) < 5:
        rows.append((t - t0, len(P), 0, 1.0, 0)); continue
    tr = cKDTree(Q)
    cnt = tr.query_ball_point(Q, 0.2, return_length=True)
    iso = float(np.mean(cnt <= 1))
    near = int(np.sum((r > 0.15) & (r < 0.5)))
    rows.append((t - t0, len(P), len(Q), iso, near))
R = np.array(rows)
print("frame", fr, "scans", len(R), "duration %.0f s" % R[-1, 0])
for k, name in ((1, "points/scan"), (3, "isolated frac"), (4, "points < 0.5 m")):
    v = R[:, k]
    print("%-15s med %.3g  p95 %.3g  p99 %.3g  max %.3g" % (name, np.median(v), np.percentile(v, 95), np.percentile(v, 99), v.max()))
iso = R[:, 3]; thr = np.median(iso) + 4 * (np.percentile(iso, 75) - np.percentile(iso, 25) + 1e-6)
bad = np.where(iso > thr)[0]
print("scans with isolated frac > %.3f: %d (%.1f %%)" % (thr, len(bad), 100 * len(bad) / len(R)))
for i in bad[np.argsort(-iso[bad])][:12]:
    print("  t=%6.1f s  pts %5d  iso %.3f  near %d" % (R[i, 0], R[i, 1], R[i, 3], R[i, 4]))
# bursts: consecutive bad scans
if len(bad):
    groups, s = [], bad[0]
    for a_, b_ in zip(bad, bad[1:]):
        if b_ != a_ + 1: groups.append((s, a_)); s = b_
    groups.append((s, bad[-1]))
    print("bursts:", ", ".join("%.1f-%.1f s" % (R[a_, 0], R[b_, 0]) for a_, b_ in groups[:15]))
