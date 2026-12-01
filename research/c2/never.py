"""Tach nhom 'never' cua Buoc 0: (a) da bam trong 3 s cuoi nhung mat (vet dut), (b) khong bam trong 3 s cuoi;
huong nguoi luc cham (khung than) va khoang cach luc mat vet."""
import glob, json, math, os, sys
from collections import Counter
import numpy as np
d = sys.argv[1]
S = json.load(open(d.rstrip("/") + "_step0_r0.3.json"))
out = Counter(); bears = {}
for cfg, L in S.items():
    for r in L:
        if r["cls"] != "never":
            continue
        fn = glob.glob(f"{d}/{r['w']}_0_{'p3P' if cfg == 'C1' else 'mppi'}*.json")[0]
        tr = json.load(open(fn))["trace"]
        end = tr[-1]; x, y, th = end["x"]
        k = min(range(len(end["p"])), key=lambda i: math.hypot(end["p"][i][0] - x, end["p"][i][1] - y) - end["p"][i][2])
        seen = any(len(e["p"]) > k and any(math.hypot(t[0] - e["p"][k][0], t[1] - e["p"][k][1]) < .5 for t in e["trk"])
                   for e in tr if end["t"] - e["t"] <= 3.0)
        p = end["p"][k]
        b = abs(math.degrees(math.atan2(math.sin(math.atan2(p[1] - y, p[0] - x) - th), math.cos(math.atan2(p[1] - y, p[0] - x) - th))))
        sec = "front<60" if b < 60 else ("side60-120" if b < 120 else "rear>120")
        out[(cfg, "lost" if seen else "unseen", sec)] += 1
for k in sorted(out):
    print(k, out[k])
