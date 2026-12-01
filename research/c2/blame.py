"""Ty le 'khong loi' (robot dung luc cham: v < 0,1 m/s va |wz| < 0,3) trong cac lan va nguoi, gop muc 1-3, theo cau hinh.
Dung: python blame.py DEV_c2p0 DEV_c2p0gD ..."""
import sys
sys.path.insert(0, __file__.rsplit("/", 1)[0])
from analyze import load, cat
for grp in sys.argv[1:]:
    tot = {}
    for L in (1, 2, 3):
        for (w, c), r in load([grp], L).items():
            t = tot.setdefault(c, [0, 0, 0, 0])
            k = cat(r)
            t[0] += 1; t[1] += k == "ok"; t[2] += k == "Pmov"; t[3] += k == "Pstop"
    for c, (n, ok, pm, ps) in sorted(tot.items()):
        print(f"{grp:14s} {c[:44]:44s} n={n} TC {100*ok/n:5.1f}%  va-nguoi {pm+ps:3d} (chay {pm}, dung {ps}; khong loi {100*ps/max(1,pm+ps):4.1f}%)")
