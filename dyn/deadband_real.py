"""deadband_real.py - do vung chet cua SportClient.Move tren cho that tu du lieu sysid_real.py.
Moi doan lenh hang (>=1 s): van toc on dinh = dao ham vi tri odom (x scale) tren nua sau cua doan, he than.
So 2 mo hinh: (a) vung chet RIENG tung truc  v = u*clip((|u|-d0)/(d1-d0),0,1)
              (b) CONG dang buoc chung theo chuan n = |(vx/0.5, vy/0.5, wz/1.0)|: v = g*u*clip((n-n0)/(n1-n0),0,1)
Dung: python dyn/deadband_real.py real_20261129/s1_fit.npz real_20261129/s1_test.npz [--scale 1.215] [--out f.json]"""
import argparse, json, sys
import numpy as np
from scipy.optimize import least_squares

NORM = np.array([.5, .5, 1.0])


def segments(path, scale):
    Z = np.load(path, allow_pickle=True)
    c, o = Z["cmd"], Z["odom"]
    o = o[np.argsort(o[:, 0])]
    yaw = np.unwrap(np.arctan2(2 * (o[:, 9] * o[:, 8] + o[:, 6] * o[:, 7]), 1 - 2 * (o[:, 7] ** 2 + o[:, 8] ** 2)))
    out, st = [], 0
    for i in range(1, len(c) + 1):
        if i == len(c) or np.any(np.abs(c[i, 1:] - c[st, 1:]) > 1e-3):
            t0, t1, u = c[st, 0], c[i - 1, 0], c[st, 1:]
            st = i
            if t1 - t0 < 1.0 or np.abs(u).max() < 1e-3:
                continue
            ta = t0 + .5 * (t1 - t0)
            m = (o[:, 0] > ta) & (o[:, 0] < t1)
            if m.sum() < 8:
                continue
            p, y = o[m], yaw[m]
            T = p[-1, 0] - p[0, 0]
            dx, dy, ym = (p[-1, 3] - p[0, 3]) * scale, (p[-1, 4] - p[0, 4]) * scale, y.mean()
            v = [(np.cos(ym) * dx + np.sin(ym) * dy) / T, (-np.sin(ym) * dx + np.cos(ym) * dy) / T, (y[-1] - y[0]) / T]
            out.append((u, np.array(v), t1 - t0))
    return out


def m_axis(th, U):
    d0, d1 = th[:3], th[:3] + th[3:6]
    return U * np.clip((np.abs(U) - d0) / (d1 - d0), 0, 1) * th[6:9]


def m_gate(th, U):
    n = np.linalg.norm(U / NORM, axis=1)
    return U * th[2:5] * np.clip((n - th[0]) / th[1], 0, 1)[:, None]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+")
    ap.add_argument("--scale", type=float, default=1.215)
    ap.add_argument("--out")
    a = ap.parse_args()
    S = sum((segments(f, a.scale) for f in a.files), [])
    U = np.array([s[0] for s in S]); V = np.array([s[1] for s in S])
    w = 1 / np.array([.05, .05, .1])
    print("%d doan lenh hang" % len(S))
    for u, v, T in S:
        print("  u %s  ->  v %s  (%.1f s)" % (np.round(u, 2), np.round(v, 3), T))
    fa = least_squares(lambda th: ((m_axis(th, U) - V) * w).ravel(), [.12, .15, .25, .1, .1, .2, 1, 1, 1],
                       bounds=([0] * 3 + [.02] * 3 + [.3] * 3, [.4] * 3 + [.6] * 3 + [1.6] * 3), loss="soft_l1")
    fg = least_squares(lambda th: ((m_gate(th, U) - V) * w).ravel(), [.25, .2, 1, 1, 1],
                       bounds=([0, .02, .3, .3, .3], [1, 1.5, 1.6, 1.6, 1.6]), loss="soft_l1")
    ra = np.sqrt(((m_axis(fa.x, U) - V) ** 2).mean(0)); rg = np.sqrt(((m_gate(fg.x, U) - V) ** 2).mean(0))
    r0 = np.sqrt(((U - V) ** 2).mean(0))
    print("RMSE v=lenh  :", np.round(r0, 3))
    print("RMSE tung truc:", np.round(ra, 3), " d0", np.round(fa.x[:3], 3), "d1", np.round(fa.x[:3] + fa.x[3:6], 3), "g", np.round(fa.x[6:], 2))
    print("RMSE cong buoc:", np.round(rg, 3), " n0 %.3f n1 %.3f" % (fg.x[0], fg.x[0] + fg.x[1]), "g", np.round(fg.x[2:], 2))
    # kiem cheo leave-one-out cho 2 mo hinh
    for name, f, x0, lo, hi in (("tung truc", m_axis, fa.x, [0] * 3 + [.02] * 3 + [.3] * 3, [.4] * 3 + [.6] * 3 + [1.6] * 3),
                                ("cong buoc", m_gate, fg.x, [0, .02, .3, .3, .3], [1, 1.5, 1.6, 1.6, 1.6])):
        e = []
        for k in range(len(U)):
            m = np.arange(len(U)) != k
            s = least_squares(lambda th: ((f(th, U[m]) - V[m]) * w).ravel(), x0, bounds=(lo, hi), loss="soft_l1")
            e.append(f(s.x, U[k:k + 1])[0] - V[k])
        print("LOO RMSE %-9s" % name, np.round(np.sqrt((np.array(e) ** 2).mean(0)), 3))
    if a.out:
        json.dump(dict(n=len(S), scale=a.scale, axis=dict(d0=fa.x[:3].tolist(), d1=(fa.x[:3] + fa.x[3:6]).tolist(), g=fa.x[6:].tolist(), rmse=ra.tolist()),
                       gate=dict(n0=fg.x[0], n1=fg.x[0] + fg.x[1], g=fg.x[2:].tolist(), norm=NORM.tolist(), rmse=rg.tolist()),
                       cmd_rmse=r0.tolist(), segs=[dict(u=s[0].tolist(), v=s[1].tolist(), T=s[2]) for s in S]), open(a.out, "w"), indent=1)


if __name__ == "__main__":
    main()
