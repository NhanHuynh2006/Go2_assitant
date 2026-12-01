"""In cac dong LOG.csv cho moi cau hinh DEV cua C2 (moi cau hinh x tap thu muc = 1 dong; n = so luot, success = so thanh cong).
Dung: python log_rows.py "<nhom thu muc>|<ghi chu>" ...   (nhom: ten thu muc results/DEV_<ten>, muc 1-3 gop)"""
import csv, glob, sys
from collections import defaultdict
RES = "/home/nhanhuynh/Documents/Go2_assitant/results"
w = csv.writer(sys.stdout)
for arg in sys.argv[1:]:
    grp, note, when = (arg.split("|") + ["", ""])[:3]
    agg = defaultdict(lambda: [0, 0, defaultdict(lambda: [0, 0])])
    for L in (1, 2, 3):
        for f in glob.glob(f"{RES}/DEV_{grp}_L{L}/w*.csv"):
            for r in csv.DictReader(open(f)):
                a = agg[r["config"]]
                a[0] += 1
                a[1] += r["success"] == "1"
                a[2][L][0] += 1
                a[2][L][1] += r["success"] == "1"
    for cfg, (n, s, per) in agg.items():
        lv = "; ".join(f"L{L} {100 * v[1] / v[0]:.1f}" for L, v in sorted(per.items()))
        w.writerow([when or "2026-12-01", "ALGO-C2", cfg, f"DEV seed 0-299 crowd-only go2real-meas {grp} muc {'/'.join(str(L) for L in sorted(per))}",
                    n, s, f"{lv}; {note}"])
