"""BUOC 0 (agent ALGO, 30/11/2026; theo LIT2_CAITIEN): phan loai MOI lan va nguoi theo kha nang tranh, nhin lai.
Voi moi luot va nguoi (vet C2_TRACE): t_x = luc nguoi gay va duoc bo bam xac nhan (bat dau doan bam lien tuc cuoi cung,
khop vet <= 0.5 m voi vi tri that). Tu trang thai robot luc t_x (va t_x + tre phan ung), phat lai cac mau tranh va
nguyen thuy (16 huong x 3 kieu quay x {ca tam, 1.2 s roi dung}; cong them dung tai cho va mau quay-roi-tien), voi dong hoc
robot thuc M7 (diem) + tre 0.05 s, chong voi QUY DAO THAT cua moi nguoi (tu vet) va vat tinh cua the gioi.
Phan loai: never (khong bao gio duoc xac nhan truoc cham 0.1 s) / unavoid (khong mau nao thoat) / avoid (co mau thoat).
Han che: quy dao nguoi la quy dao trong luot that (nguoi chu y co the da phan ung voi robot) -> xap xi phan thuc.
Dung: python research/c2/step0.py <thu muc vet> <muc toc do> [reaction_s]"""
import glob, json, math, os, sys
from collections import defaultdict, Counter
import numpy as np
ROOT = "/home/nhanhuynh/Documents/Go2_assitant"
SNAP = ROOT + "/results/frozen_C1/snap"
sys.path.insert(0, ROOT + "/dyn"); sys.path.insert(0, ROOT + "/deploy")
import go2_real as G2R            # noqa: E402
import speed_level as SL          # noqa: E402
_cwd = os.getcwd(); sys.path.insert(0, SNAP); os.chdir(SNAP)
import fastsim as F               # noqa: E402
os.chdir(_cwd)
P7 = G2R.load(); Q7 = G2R.sample(np.random.default_rng(0), P7, point=True, scale_err=False)


def prims(level):
    vx, vy, wz = SL.LEVELS[level]
    out = [np.zeros(3)]
    for w in (0.0, 0.7, -0.7):
        for a in np.linspace(-math.pi, math.pi, 16, endpoint=False):
            c, s = math.cos(a), math.sin(a)
            f = min((vx if c > 0 else 0.2) / max(abs(c), 1e-6), vy / max(abs(s), 1e-6))
            out.append(np.array([c * f, s * f, w]))
    return out, (vx, vy, wz)


def rollout(x0, v0, cmdfn, n, h=0.05, delay=0.05, tau=0.035):
    x, v = np.array(x0, float), np.array(v0, float)
    X = []
    for k in range(n):
        t = k * h
        u = cmdfn(t - delay, x) if t >= delay else None
        tgt = G2R.smap(u, Q7, P7["form"]) if u is not None else v
        v = v + (1 - math.exp(-h / tau)) * (tgt - v)
        c, s = math.cos(x[2]), math.sin(x[2])
        x = x + h * np.array([v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2]])
        X.append(x.copy())
    return np.array(X)


def contact(x, ppl, boxes):
    fp = F.footprint(*x)
    if boxes.sd(fp).min() < 0:
        return True
    for p in ppl:
        px, py, rad = p[0], p[1], p[2]
        if rad >= .45:
            d = float(np.hypot(np.maximum(np.abs(fp[:, 0] - px) - .3, 0), np.maximum(np.abs(fp[:, 1] - py) - .45, 0)).min())
        else:
            d = float(np.hypot(fp[:, 0] - px, fp[:, 1] - py).min() - rad)
        if d < 0:
            return True
    return False


def classify(fn, level, react):
    J = json.load(open(fn))
    tr, row = J["trace"], J["row"]
    end = tr[-1]
    x, y = end["x"][:2]
    k = min(range(len(end["p"])), key=lambda i: math.hypot(end["p"][i][0] - x, end["p"][i][1] - y) - end["p"][i][2])
    tc = end["t"]
    conf, gap = None, 0.0
    for e in tr:
        if len(e["p"]) <= k:
            continue
        p = e["p"][k]
        hit = any(math.hypot(t[0] - p[0], t[1] - p[1]) < .5 for t in e["trk"])
        if hit:
            if conf is None:
                conf = e
            gap = 0.0
        else:
            gap += 0.1
            if gap > 0.35:
                conf = None
    if conf is None or tc - conf["t"] < 0.1:
        return dict(cls="never", ttc=0.0, dconf=-1.0)
    pc = conf["p"][k]
    dconf = math.hypot(pc[0] - conf["x"][0], pc[1] - conf["x"][1])
    ttc = tc - conf["t"]
    t0 = conf["t"] + react
    s = min(tr, key=lambda e: abs(e["t"] - t0))
    if s["t"] >= tc:
        return dict(cls="unavoid", ttc=ttc, dconf=dconf, nesc=0)
    W = F.gen_world(int(os.path.basename(fn).split("_")[0]))
    boxes = F.Boxes(W["boxes"])
    fut = [e for e in tr if e["t"] >= s["t"]]
    horizon = min(tc + 1.0, s["t"] + 4.0) - s["t"]
    n = int(round(horizon / 0.05))
    th = s["x"][2]
    vb = np.array(s["v"])          # sim v is body frame velocity
    P, (vx, vy, wz) = prims(level)
    fams = []
    for u in P:
        fams.append(lambda t, X, u=u: u)
        if np.abs(u).sum() > 0:
            fams.append(lambda t, X, u=u: u if t < 1.2 else np.zeros(3))
    for a in np.linspace(-math.pi, math.pi, 16, endpoint=False):     # quay ve huong thoat roi tien
        psi = th + a

        def f(t, X, psi=psi):
            err = math.atan2(math.sin(psi - X[2]), math.cos(psi - X[2]))
            ce = math.cos(err)
            return np.array([vx * ce * ce if ce > 0 else 0.0, max(-vy, min(vy, vy * math.sin(err))), max(-wz, min(wz, 2.5 * err))])
        fams.append(f)
    nesc = 0
    for f in fams:
        X = rollout(s["x"], vb, f, n)
        ok = True
        for i in range(1, n + 1):
            t = s["t"] + i * 0.05
            j = int(round((t - s["t"]) / 0.1))
            if j >= len(fut):
                break
            if i % 2 == 0 and contact(X[i - 1], fut[j]["p"], boxes):
                ok = False
                break
        nesc += ok
    return dict(cls="avoid" if nesc else "unavoid", ttc=ttc, dconf=dconf, nesc=nesc)


if __name__ == "__main__":
    d, level = sys.argv[1], int(sys.argv[2])
    react = float(sys.argv[3]) if len(sys.argv) > 3 else 0.0
    R = defaultdict(list)
    for fn in sorted(glob.glob(d + "/*.json")):
        b = os.path.basename(fn)
        J = json.load(open(fn))
        if not J["row"]["why"].startswith("va nguoi"):
            continue
        cfg = "C1" if "_p3P" in b else ("B1" if "_mppi" in b else b.split("_", 2)[2].rsplit(".", 1)[0])
        r = classify(fn, level, react)
        r["w"] = b.split("_")[0]
        R[cfg].append(r)
    for c, L in sorted(R.items()):
        cnt = Counter(r["cls"] for r in L)
        tt = [r["ttc"] for r in L if r["cls"] != "never"]
        dd = [r["dconf"] for r in L if r["cls"] != "never"]
        print(f"{c:30s} n={len(L)} {dict(cnt)}  ttc_conf med {np.median(tt) if tt else 0:.2f}s  d_conf med {np.median(dd) if dd else 0:.2f}m")
    json.dump({c: L for c, L in R.items()}, open(d.rstrip("/") + f"_step0_r{react}.json", "w"))
