"""Tong hop tham do vung chet (research/db_run.sh): thanh cong theo cau hinh x bien the, ghep cap theo the gioi."""
import csv, glob, sys
from math import comb
V = sys.argv[1:] or ["none", "gate", "axis", "axisL", "axisH", "axisHL"]
def load(v):
    R = {}
    for f in glob.glob(f"results/DEV_{v}/w*.csv" if v.startswith(("spd", "g2r")) else f"results/DEV_db_{v}/w*.csv"):   # g2r*: go2real (30/11)
        for r in csv.DictReader(open(f)):
            R[(r["world"], "C1" if r["config"].startswith("p3") else "B1")] = r
    return R
def mcn(a, b):  # hai phia, nhi thuc chinh xac
    n = a + b; k = min(a, b)
    return 1.0 if n == 0 else min(1, 2 * sum(comb(n, i) for i in range(k + 1)) / 2 ** n)
D = {v: load(v) for v in V}
D = {v: d for v, d in D.items() if d}
W = sorted(set.intersection(*[{w for w, c in d} for d in D.values()]), key=int)
print("the gioi chung:", len(W))
base = D[list(D)[0]]   # bien the dau tien = moc
print("%-7s %-3s %7s %6s %7s %7s %9s" % ("bien", "cfg", "TC%", "va", "t_tb", "kt_tb", "vs none p"))
for v, d in D.items():
    for c in ("C1", "B1"):
        s = [int(d[(w, c)]["success"]) for w in W]
        col = sum(d[(w, c)]["why"].startswith("va") for w in W)
        ok = [w for w in W if d[(w, c)]["success"] == "1" and base[(w, c)]["success"] == "1"]
        t = sum(float(d[(w, c)]["time"]) for w in ok) / max(1, len(ok)); t0 = sum(float(base[(w, c)]["time"]) for w in ok) / max(1, len(ok))
        a = sum(1 for w in W if d[(w, c)]["success"] == "1" and base[(w, c)]["success"] == "0")
        b = sum(1 for w in W if d[(w, c)]["success"] == "0" and base[(w, c)]["success"] == "1")
        print("%-7s %-3s %6.1f%% %6d %7.1f %7.1f   %d/%d p=%.3f" % (v, c, 100 * sum(s) / len(W), col, t, t0, a, b, mcn(a, b)))
    a = sum(1 for w in W if d[(w, "C1")]["success"] == "1" and d[(w, "B1")]["success"] == "0")
    b = sum(1 for w in W if d[(w, "C1")]["success"] == "0" and d[(w, "B1")]["success"] == "1")
    print("        C1-B1: %+.1f diem, cap bat dong %d/%d, p=%.3f" % (100 * (a - b) / len(W), a, b, mcn(a, b)))
    from collections import Counter
    for c in ("C1", "B1"):
        print("        ly do that bai %s:" % c, dict(Counter(d[(w, c)]["why"] for w in W if d[(w, c)]["success"] == "0")))
