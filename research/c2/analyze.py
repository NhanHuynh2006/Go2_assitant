"""C2 (agent ALGO 30/11): tong hop ket qua DEV theo muc toc do, ghep cap theo the gioi.
Dung: python analyze.py --dirs DEV_g2rmeas DEV_c2n --pairs "C1~stop|C1" "B1~stop|B1" [--levels 1 2 3]
Ten ngan: C1, B1, them hau to ~stop / ~stopv; cau hinh c2 giu nguyen chuoi (cat phan dau).
Loai that bai: Pmov = va nguoi khi robot dang chay (v >= 0,1 m/s hoac |wz| >= 0,3); Pstop = va nguoi khi robot dung
(khong co loi: 'blame-free'); S = va vat; K = ket; T = het gio; X = khac/EXC."""
import argparse, csv, glob, json, math
from collections import defaultdict
import numpy as np
from math import comb
RES = "/home/nhanhuynh/Documents/Go2_assitant/results"


def short(cfg):
    head = cfg.split(":")[0]
    import re as _re
    m = _re.search(r"~stop[vm]?2?(?=~|$)", head)
    tags = m.group(0) if m else ""
    if head.startswith("p3+geo-haz+gcv~t3~nl~cs") and cfg.endswith(":ppl=32;ppl_len=0.5"):
        return "C1" + tags
    if head.startswith("mppi~t3~nl~cs") and cfg.endswith(":ppl=100;ppl_len=0.5"):
        return "B1" + tags
    return cfg


def cat(r):
    if r["success"] == "1":
        return "ok"
    w = r["why"]
    if w.startswith("va nguoi"):
        i = json.loads(r["info"])
        return "Pstop" if (i.get("robot_v", 1) < 0.1 and abs(i.get("wz", 0)) < 0.3) else "Pmov"
    if w.startswith("va vat"):
        return "S"
    if w == "ket":
        return "K"
    if w.startswith("het gio"):
        return "T"
    return "X"


def load(dirs, L):
    D = {}
    for d in dirs:
        for f in glob.glob(f"{RES}/{d}_L{L}/w*.csv"):
            for r in csv.DictReader(open(f)):
                D[(r["world"], short(r["config"]))] = r
    return D


def mcn(a, b):
    n, k = a + b, min(a, b)
    return 1.0 if n == 0 else min(1, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)


def perm(dif, rg, n=100000):
    pm = np.abs((rg.choice([-1, 1], (n, len(dif))) * dif).mean(1))
    return (1 + (pm >= abs(dif.mean()) - 1e-12).sum()) / (1 + n)


def holm(ps):
    o = np.argsort(ps)
    out, run = np.empty(len(ps)), 0
    for i, k in enumerate(o):
        run = max(run, min(1, (len(ps) - i) * ps[k]))
        out[k] = run
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--dirs", nargs="+")
    ap.add_argument("--pairs", nargs="*", default=[])
    ap.add_argument("--levels", nargs="+", type=int, default=[1, 2, 3])
    ap.add_argument("--only", nargs="*", default=None)
    a = ap.parse_args()
    rg = np.random.default_rng(0)
    data = {L: load(a.dirs, L) for L in a.levels}
    cfgs = sorted({c for L in a.levels for (_, c) in data[L]})
    if a.only:
        cfgs = [c for c in cfgs if c in a.only or any(c.startswith(o) for o in a.only)]
    W = {L: sorted({w for (w, c) in data[L]}, key=int) for L in a.levels}
    print("%-48s %3s %6s | %4s %5s %4s %3s %3s %3s | %6s" % ("cau hinh", "L", "TC%", "Pmov", "Pstop", "S", "K", "T", "X", "t_tb"))
    for c in cfgs:
        for L in a.levels:
            ws = [w for w in W[L] if (w, c) in data[L]]
            if not ws:
                continue
            cs = [cat(data[L][(w, c)]) for w in ws]
            t = np.mean([float(data[L][(w, c)]["time"]) for w in ws if cs[ws.index(w)] == "ok"] or [0])
            print("%-48s %3d %5.1f%% | %4d %5d %4d %3d %3d %3d | %6.1f  n=%d" % (c[:48], L, 100 * cs.count("ok") / len(ws),
                  cs.count("Pmov"), cs.count("Pstop"), cs.count("S"), cs.count("K"), cs.count("T"), cs.count("X"), t, len(ws)))
    if not a.pairs:
        return
    print("\nghep cap (A - B): tung muc McNemar; gop 3 muc: trung binh theo the gioi, hoan vi dau + KTC 95 % bootstrap; Holm tren cac p gop")
    rows, ps = [], []
    for pr in a.pairs:
        A, B = pr.split("|")
        per = []
        common = None
        for L in a.levels:
            ws = {w for w in W[L] if (w, A) in data[L] and (w, B) in data[L]}
            common = ws if common is None else common & ws
        common = sorted(common or [], key=int)
        if not common:
            print(pr, "khong co the gioi chung"); continue
        dif = []
        for L in a.levels:
            sa = np.array([data[L][(w, A)]["success"] == "1" for w in common])
            sb = np.array([data[L][(w, B)]["success"] == "1" for w in common])
            x, y = int((sa & ~sb).sum()), int((~sa & sb).sum())
            per.append("L%d %+.1f (%d/%d p=%.3f)" % (L, 100 * (sa.mean() - sb.mean()), x, y, mcn(x, y)))
            dif.append(sa.astype(float) - sb)
        d = np.mean(dif, 0)
        p = perm(d, rg)
        bs = [d[rg.integers(0, len(d), len(d))].mean() for _ in range(5000)]
        rows.append((A, B, d.mean(), np.percentile(bs, 2.5), np.percentile(bs, 97.5), p, per, len(common)))
        ps.append(p)
    hp = holm(np.array(ps)) if ps else []
    for (A, B, m, lo, hi, p, per, n), h in zip(rows, hp):
        print("%s - %s  n=%d: gop %+.1f [%+.1f, %+.1f] p=%.4f Holm=%.4f | %s" % (A[:40], B[:40], n, 100 * m, 100 * lo, 100 * hi, p, h, "; ".join(per)))


if __name__ == "__main__":
    main()
