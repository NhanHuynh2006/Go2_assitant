"""THAM DO 30/11 (agent DYN): chenh C1 - B1 GOP 3 muc toc do theo the gioi (trung binh thanh cong tren cac muc),
hoan vi dau theo the gioi (2 phia, 100 000 lan) + KTC 95 % bootstrap; nhu phep so chinh cua FROZEN.md nhung tren DEV.
Dung: python research/g2r_pool.py spd g2r g2rlag   (doc results/DEV_<ten>_L{1,2,3}/w*.csv)"""
import csv, glob, sys
import numpy as np


def load(d):
    R = {}
    for f in glob.glob(f"results/DEV_{d}/w*.csv"):
        for r in csv.DictReader(open(f)):
            R[(r["world"], "C1" if r["config"].startswith("p3") else "B1")] = int(r["success"])
    return R


for v in sys.argv[1:] or ["spd", "g2r", "g2rlag"]:
    L = [load(f"{v}_L{k}") for k in (1, 2, 3)]
    if not all(L):
        print(v, "thieu du lieu"); continue
    W = sorted(set.intersection(*[{w for w, _ in d} for d in L]), key=int)
    dif = np.array([np.mean([d[(w, "C1")] - d[(w, "B1")] for d in L]) for w in W])
    rg = np.random.default_rng(0)
    perm = np.abs((rg.choice([-1, 1], (100000, len(dif))) * dif).mean(1))
    p = (1 + (perm >= abs(dif.mean()) - 1e-12).sum()) / (1 + len(perm))
    bs = [dif[rg.integers(0, len(dif), len(dif))].mean() for _ in range(5000)]
    c1 = np.mean([[d[(w, "C1")] for w in W] for d in L]); b1 = np.mean([[d[(w, "B1")] for w in W] for d in L])
    print("%-7s the gioi %d | C1 %.1f%% B1 %.1f%% | C1-B1 %+.1f diem [%+.1f, %+.1f] p=%.4f" % (
        v, len(W), 100 * c1, 100 * b1, 100 * dif.mean(), 100 * np.percentile(bs, 2.5), 100 * np.percentile(bs, 97.5), p))
