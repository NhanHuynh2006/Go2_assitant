"""Hieu chinh P0 (nhan thuc kieu L1): tu vet C2_TRACE, khoang cach luc NGUOI DANG DI duoc bam lai (sau >= 1 s khong bam)
va do dai doan bam lien tuc. Muc tieu (REPORT_REALPREP §8, robot dung yen, 1 nguoi): xac nhan trung vi 1,6 m; ton tai 1,3 s.
Dung: python perc_calib.py <thu muc vet>"""
import glob, json, math, sys
import numpy as np
acq, life, tconf = [], [], []
for fn in glob.glob(sys.argv[1] + "/*.json"):
    tr = json.load(open(fn))["trace"]
    if not tr:
        continue
    n = min(len(e["p"]) for e in tr)
    for k in range(n):
        off_since, start, run = tr[0]["t"], None, False
        for e in tr:
            p = e["p"][k]
            if p[2] >= .45:
                break
            hit = any(math.hypot(t[0] - p[0], t[1] - p[1]) < .5 for t in e["trk"])
            if hit and not run:
                run, start = True, e["t"]
                sp = math.hypot(p[3], p[4])
                d = math.hypot(p[0] - e["x"][0], p[1] - e["x"][1])
                if sp > .5 and e["t"] - off_since >= 1.0 and e["t"] > 3:
                    acq.append(d)
            elif not hit and run:
                run, off_since = False, e["t"]
                life.append(e["t"] - start)
acq, life = np.array(acq), np.array(life)
print(f"acquisitions {len(acq)}: dist med {np.median(acq):.2f} q25 {np.percentile(acq,25):.2f} q75 {np.percentile(acq,75):.2f} | "
      f"stretches {len(life)}: len med {np.median(life):.2f} q25 {np.percentile(life,25):.2f} q75 {np.percentile(life,75):.2f}")
