"""C2 chan doan tu vet (C2_TRACE): voi moi luot va nguoi, xet 3 s cuoi: lenh, van toc, cong dang buoc (M7 diem),
nguoi gay va cham: luc bat dau duoc bam, re bao nhieu, robot dung yen bao lau. Dung: python diag_trace.py <thu muc vet> [L]"""
import glob, json, math, sys, os
from collections import defaultdict
import numpy as np
sys.path.insert(0, "/home/nhanhuynh/Documents/Go2_assitant/dyn")
import go2_real as G2R
P = G2R.load(); q = P["point"]
TX, TY, TW = q["txf"], q["ty"], q["tw"]


def gate_n(u):
    tx = TX if u[0] >= 0 else q["txb"]
    return math.sqrt((u[0] / tx) ** 2 + (u[1] / TY) ** 2 + (u[2] / TW) ** 2)


def analyse(fn):
    J = json.load(open(fn))
    row, tr = J["row"], J["trace"]
    if not tr:
        return None
    end = tr[-1]
    x, y = end["x"][0], end["x"][1]
    if not end["p"]:
        return None
    k = int(np.argmin([math.hypot(p[0] - x, p[1] - y) - p[2] for p in end["p"]]))
    tc = end["t"]
    last = [e for e in tr if tc - e["t"] <= 3.0 and len(e["p"]) > k]
    # robot
    sp = np.array([math.hypot(e["v"][0], e["v"][1]) for e in last])
    us = np.array([math.hypot(e["u"][0], e["u"][1]) for e in last])
    nz = np.array([np.abs(e["u"]).sum() > .02 for e in last])
    gc = np.array([gate_n(e["u"]) <= 1.0 for e in last])
    l2 = np.array([tc - e["t"] <= 2.0 for e in last])
    # person k: first tracked (any track within .5 m)
    first = None
    for e in tr:
        if len(e["p"]) <= k:
            continue
        p = e["p"][k]
        if any(math.hypot(t[0] - p[0], t[1] - p[1]) < .5 for t in e["trk"]):
            if first is None or e["t"] > first[0] + 0.0:
                pass
            if first is None:
                first = (e["t"], math.hypot(p[0] - e["x"][0], p[1] - e["x"][1]))
        else:
            if first is not None and tc - e["t"] > 0.3:
                first = None              # lost again -> reset: we want the LAST continuous acquisition
    # person turning in last 2 s
    hp = [math.atan2(e["p"][k][4], e["p"][k][3]) for e in last if l2[last.index(e)] and math.hypot(e["p"][k][3], e["p"][k][4]) > .2]
    turn = abs(math.atan2(math.sin(hp[-1] - hp[0]), math.cos(hp[-1] - hp[0]))) if len(hp) > 2 else float("nan")
    # was person heading to robot at -2 s
    e2 = min(last, key=lambda e: abs(tc - 2.0 - e["t"]))
    p2 = e2["p"][k]; rx, ry = e2["x"][0] - p2[0], e2["x"][1] - p2[1]; s2 = math.hypot(p2[3], p2[4])
    miss2 = abs(rx * p2[4] - ry * p2[3]) / s2 if s2 > .1 else 9
    stopped = np.mean(sp[l2] < .08)
    eaten = np.mean((nz & gc)[l2])
    info = json.loads(row.get("info") or "{}")
    return dict(why=row["why"], fault=info.get("at_fault"), rv=info.get("robot_v"), first_t=(tc - first[0]) if first else -1,
                first_d=first[1] if first else -1, turn=turn, miss2=miss2, stopped=stopped, eaten=eaten,
                ucmd=float(np.mean(us[l2])), vreal=float(np.mean(sp[l2])), psp=s2)


def main(d, tag="p3"):
    res = defaultdict(list)
    for fn in sorted(glob.glob(d + "/*.json")):
        b = os.path.basename(fn)
        cfg = "C1" if "_p3P" in b or b.split("_", 2)[2].startswith("p3") else "B1"
        J = json.load(open(fn))
        if not J["row"]["why"].startswith("va nguoi"):
            continue
        a = analyse(fn)
        if a:
            a["w"] = b.split("_")[0]
            res[cfg].append(a)
    for c, L in res.items():
        print(f"== {c}: {len(L)} va nguoi")
        for k in ("first_t", "first_d", "turn", "miss2", "stopped", "eaten", "ucmd", "vreal", "psp", "rv"):
            v = np.array([a[k] for a in L], float); v = v[np.isfinite(v) & (v >= 0) | (k == 'turn') & np.isfinite(v)]
            print(f"   {k:8s} med {np.median(v):.2f} q25 {np.percentile(v,25):.2f} q75 {np.percentile(v,75):.2f}")
        print("   stopped>50% of last 2s:", sum(a["stopped"] > .5 for a in L), "  eaten>30%:", sum(a["eaten"] > .3 for a in L),
              "  first track <1.0 s before contact:", sum(0 <= a["first_t"] < 1.0 for a in L), " never tracked:", sum(a["first_t"] < 0 for a in L),
              "  turned>45deg:", sum(a["turn"] > .78 for a in L))
    return res


if __name__ == "__main__":
    R = main(sys.argv[1])
    if len(sys.argv) > 2:
        for c in R:
            for a in R[c]:
                print(c, a["w"], {k: (round(v, 2) if isinstance(v, float) else v) for k, v in a.items() if k != "w"})
