"""C2 buoc 1 (agent ALGO, 30/11): chan doan that bai C1 / B1 tren go2real-meas (DEV). Chi doc ket qua co san.
Dung: python research/c2/diag.py [g2rmeas] [spd]"""
import csv, glob, json, sys
from collections import Counter, defaultdict
import numpy as np
ROOT = "/home/nhanhuynh/Documents/Go2_assitant/results"


def load(d):
    R = {}
    for f in glob.glob(f"{ROOT}/DEV_{d}/w*.csv"):
        for r in csv.DictReader(open(f)):
            R[(r["world"], "C1" if r["config"].startswith("p3") else "B1")] = r
    return R


def cat(r):
    if r["success"] == "1":
        return "ok"
    w = r["why"]
    if w.startswith("va nguoi"):
        info = json.loads(r["info"])
        return "P-fault" if info.get("at_fault") else "P-hit"
    if w.startswith("va vat"):
        return "static"
    if w == "ket":
        return "stuck"
    if w.startswith("het gio"):
        return "timeout"
    return w[:20]


def feats(r):
    info = json.loads(r["info"] or "{}")
    L = info.get("lead", {})
    g = lambda k, f: (L.get(k) or {}).get(f, np.nan)
    return dict(rv=info.get("robot_v", np.nan), rin=info.get("robot_in", np.nan), pin=info.get("person_in", np.nan),
                wz=info.get("wz", np.nan), bear=info.get("bearing", np.nan), fault=info.get("at_fault", np.nan),
                d15=g("1.5", "d"), d10=g("1.0", "d"), trk15=g("1.5", "trk"), trk10=g("1.0", "trk"), trk20=g("2.0", "trk"),
                miss15=g("1.5", "miss"), ahead15=g("1.5", "ahead"), sp=g("1.0", "sp"), rv15=g("1.5", "rv"), wall=g("1.0", "wall"),
                dis=info.get("distracted", np.nan), t=float(r["time"]))


for reg in sys.argv[1:] or ["g2rmeas"]:
    print("=" * 30, reg)
    allf = defaultdict(list)
    for L in (1, 2, 3):
        D = load(f"{reg}_L{L}")
        W = sorted({w for w, _ in D}, key=int)
        tab = Counter((cat(D[(w, "C1")]), cat(D[(w, "B1")])) for w in W)
        print(f"-- L{L} n={len(W)} C1 {np.mean([D[(w,'C1')]['success']=='1' for w in W])*100:.1f} B1 {np.mean([D[(w,'B1')]['success']=='1' for w in W])*100:.1f}")
        print("   C1 fail:", dict(Counter(cat(D[(w, 'C1')]) for w in W if D[(w, 'C1')]['success'] != '1')))
        print("   B1 fail:", dict(Counter(cat(D[(w, 'B1')]) for w in W if D[(w, 'B1')]['success'] != '1')))
        print("   C1 fails & B1 ok:", dict(Counter(a for (a, b), n in tab.items() for _ in range(n) if a != "ok" and b == "ok")),
              " B1 fails & C1 ok:", dict(Counter(b for (a, b), n in tab.items() for _ in range(n) if b != "ok" and a == "ok")))
        print("   both fail:", sum(n for (a, b), n in tab.items() if a != "ok" and b != "ok"))
        for w in W:
            for c in ("C1", "B1"):
                r = D[(w, c)]
                if r["why"].startswith("va nguoi"):
                    f = feats(r); f["L"] = L; f["w"] = w
                    f["other_ok"] = D[(w, "B1" if c == "C1" else "C1")]["success"] == "1"
                    allf[c].append(f)
        # time on joint successes
        ok = [w for w in W if D[(w, "C1")]["success"] == "1" and D[(w, "B1")]["success"] == "1"]
        print("   time both ok C1 %.1f B1 %.1f  (n=%d)" % (np.mean([float(D[(w, 'C1')]['time']) for w in ok]),
                                                         np.mean([float(D[(w, 'B1')]['time']) for w in ok]), len(ok)))
    print("person-contact features (median over contacts; levels 1-3 pooled):")
    keys = ["rv", "rin", "pin", "wz", "fault", "d15", "d10", "trk20", "trk15", "trk10", "miss15", "sp", "rv15", "wall", "dis", "bear"]
    for c in ("C1", "B1"):
        F = allf[c]
        print(f"  {c} n={len(F)} (other config ok: {sum(f['other_ok'] for f in F)})")
        for k in keys:
            v = np.array([f[k] for f in F], float)
            v = v[np.isfinite(v)]
            if k in ("trk20", "trk15", "trk10", "fault", "dis"):
                print(f"    {k:7s} mean {v.mean():.2f}")
            else:
                print(f"    {k:7s} med {np.median(v):+.2f}  q25 {np.percentile(v,25):+.2f} q75 {np.percentile(v,75):+.2f}")
        ab = np.array([abs(f["bear"]) for f in F], float)
        print("    |bearing| bins <30/30-90/90-150/>150:", np.histogram(ab, [0, 30, 90, 150, 181])[0])
        rvb = np.array([f["rv"] for f in F], float)
        print("    robot_v bins <0.1/0.1-0.3/0.3-0.6/>0.6:", np.histogram(rvb, [-1, .1, .3, .6, 9])[0])
