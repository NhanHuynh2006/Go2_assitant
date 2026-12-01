"""nav_c2.py - bo dieu khien C2 (agent ALGO, 30/11/2026). Tep MOI; khong sua nav_prism2.py / nav_local.py / robot_ros.py.
Ten cau hinh: "c2[+co-co...]~t3~nl~cs:k=v;k=v". Khong co co moi nao thi C2 == PRISM3 voi cung co (kiem bang tung bit voi C1).

Co moi (chan doan: research/REPORT_C2.md §1):
  gm    mo hinh dap ung CO CONG DANG BUOC trong rollout: lenh hieu dung e = G_k(u) (cong chung + do lech, DANG do tren
        robot thuc, dyn/go2_params_real.yaml), RespModel (~nl) hoc phan con lai tren e. Do lon k in {0, .5, 1, 1.5}
        hoc ONLINE (hau nghiem roi rac tu sai so du doan van toc) -> k = 0 tren than khong co cong (CHAMP).
  lift  bu cong o DAU RA: lenh nam trong cong (robot se dam chan tai cho) -> nang len mep cong neu y dinh du lon
        (n_k(u) >= c2_lmin), nguoc lai dat 0. Dung k hoc duoc (can gm).
  arg   dau ra QUYET DOAN khi co nguoi gan (TTC < c2_ttc): lay trung binh co trong so CHI tren cac mau co chi phi
        trong top c2_top (thay vi moi mau) -> khong trung binh hai kieu ne nguoc nhau thanh lenh nho.
  esc   mau THOAT co phan hoi huong: 16 huong thoat trong khung the gioi; robot QUAY ve huong do (wz bao hoa) va TIEN het
        toc (than nhanh: vx_max >> vy_max, >> |vx lui|). Chan doan: truoc khi cham, C1 lui 44 % thoi gian (lui toi da 0,2 m/s).
  cal   ban kinh rui ro geo PHONG THEO TAM DU DOAN: R0(t) = R0 + c2_cb * q(t), q(t) = phan vi c2_cq cua sai so du doan
        van toc khong doi o tam t, DO ONLINE tu chinh cac nguoi dang bam (kieu conformal, khong tham so mo phong).
  mem   NHO vet nguoi vua mat (L1: vet dut moi 1-2 s): nguoi da xac nhan bien mat khoi danh sach bam duoc giu them c2_mem s,
        du doan van toc khong doi (van toc giam dan), dua vao rui ro geo voi trong so c2_gw; bo khi co vet moi khop.
  tent  vet TAM (chua xac nhan) cua tracker co chuyen dong (|v| > 0,3, hits >= 2, trong 3,5 m) dua vao rui ro geo voi trong so
        c2_gw (khong sua tracker dung chung).
  stop  lop dung an toan (deploy/stop_guard.py) BEN TRONG C2, dung danh sach nguoi cua C2 (gom nho + tam).
  vis   gioi han van toc theo TAM NHAN THUC (an toan thu dong, Fraichard 2004; LIT2 y 2): chi phi mem khi toc do mau vuot
        v_lim: v T + v^2/(2a) + v_h (T + v/a) <= c2_D - 0,54 (T 0,4 s; a 2 m/s^2; v_h 1,0 m/s).
"""
import math
import re

import numpy as np

from nav_local import RespModel
from nav_prism2 import PRISM3

FLAGS_C2 = ("gm", "lift", "arg", "esc", "cal", "mem", "tent", "stop", "vis")
CAL_H = (0.5, 1.0, 1.5, 2.0, 2.5)
# dang cong do tren robot thuc (M7 wgate_ro, diem uoc luong, dyn/results/fit2_s123.json); chi dung HINH DANG, do lon k hoc online
_T = dict(txf=0.106, txb=0.105, ty=0.113, tw=0.140, r=0.997, oxf=0.063, oxb=0.127, oy=0.119, ow=0.265)


def gate_eff(U, k):
    """Lenh hieu dung (cung don vi lenh) sau cong dang buoc + do lech co lai, voi do lon k (k = 0: e = U)."""
    if k <= 0:
        return U
    ux, uy, uw = U[..., 0], U[..., 1], U[..., 2]
    tx = np.where(ux >= 0, _T["txf"], _T["txb"]) * k
    n = np.sqrt((ux / tx) ** 2 + (uy / (k * _T["ty"])) ** 2 + (uw / (k * _T["tw"])) ** 2)
    f = np.clip((n - 1) / _T["r"], 0, 1)
    ox = np.where(ux >= 0, _T["oxf"], _T["oxb"]) * k
    m = np.sqrt((ux / ox) ** 2 + (uy / (k * _T["oy"])) ** 2 + (uw / (k * _T["ow"])) ** 2)
    return U * (f * np.maximum(0, 1 - 1 / np.maximum(m, 1e-9)))[..., None]


def gate_n(u, k):
    if k <= 0:
        return 9.0
    tx = (_T["txf"] if u[0] >= 0 else _T["txb"]) * k
    return math.sqrt((u[0] / tx) ** 2 + (u[1] / (k * _T["ty"])) ** 2 + (u[2] / (k * _T["tw"])) ** 2)


class GateResp:
    """RespModel (~nl) dat SAU cong: v = resp(G_k(u)). Hau nghiem roi rac tren k tu sai so du doan van toc."""
    KS = (0.0, 0.5, 1.0, 1.5)

    def __init__(self, resp=None):
        self.resp = resp or RespModel()
        self.E = np.zeros(len(self.KS))
        self.vk = np.zeros((len(self.KS), 3))
        self.k = 0.0
        self.noise = np.array([0.08, 0.08, 0.25])

    # giao dien RespModel ma PRISM3/_cap dung
    @property
    def ug(self):
        return self.resp.ug

    @property
    def tab(self):
        return self.resp.tab

    def _tabmap(self, e):
        return np.array([np.interp(e[j], self.resp.ug[j], self.resp.tab[j]) for j in range(3)])

    def update(self, u, v_meas, dt):
        u = np.asarray(u, float)
        a = min(1.0, dt / self.resp.tau)
        for i, k in enumerate(self.KS):
            tgt = self._tabmap(gate_eff(u, k))
            self.vk[i] += a * (tgt - self.vk[i])
        if np.abs(u).sum() > 0.04:
            err = np.minimum(((np.asarray(v_meas) - self.vk) / self.noise) ** 2, 9.0).sum(1)
            self.E = 0.995 * self.E + 0.5 * err
        self.k = self.KS[int(np.argmin(self.E))]
        self.resp.update(gate_eff(u, self.k), v_meas, dt)

    def map(self, U):
        return self.resp.map(gate_eff(U, self.k))


class C2(PRISM3):
    FLAGS3 = PRISM3.FLAGS3 + FLAGS_C2

    def __init__(self, flags=None, **kw):
        fl = {k: False for k in FLAGS_C2}
        fl.update(flags or {})
        super().__init__(flags=fl, **kw)
        self.c2_lmin = 0.5          # lift: nang neu n_k(u) >= lmin (don vi: nguong cong), nguoc lai 0
        self.c2_ledge = 1.35        # lift: dat n_k = ledge (qua mep cong)
        self.c2_ttc = 2.5           # arg: bat khi co nguoi TTC < c2_ttc
        self.c2_top = 0.1           # arg: phan mau tot nhat duoc lay trung binh
        self.c2_edur = 0.0          # esc: 0 = ca tam; > 0: thoat trong edur giay roi theo chuoi cu
        self.c2_ewz = 2.5           # esc: he so phan hoi huong (rad/s moi rad)
        self.c2_cb = 1.0            # cal: he so phong
        self.c2_cq = 0.8            # cal: phan vi
        self.c2_cmax = 0.6          # cal: tran phong (m)
        self._snap, self._cerr = [], {h: [] for h in CAL_H}
        self.c2_mem = 1.5           # mem: giu vet mat (s)
        self.c2_gw = 0.6            # mem/tent: trong so rui ro
        self.c2_D = 1.6             # vis: tam xac nhan (m)
        self.c2_wv = 20.0           # vis: trong so
        self.c2_gm = 1              # stop: 1 = che do 'min' (chi dung khi khong tranh duoc)
        self.c2_gv = 2              # stop: phien ban lop dung (2 = khong khoa khi da sat nguoi)
        self._ghosts, self._prev, self._prev_t = [], [], 0.0
        self.robot, self.guard = None, None

    def set_param(self, k, v):
        if hasattr(self, "c2_" + k):
            setattr(self, "c2_" + k, type(getattr(self, "c2_" + k))(v))
            return
        super().set_param(k, v)

    def _danger(self, x0, ppl):
        for (px, py, vx, vy, rad) in ppl:
            d = math.hypot(px - x0[0], py - x0[1]) - rad - 0.4
            rel = ((x0[0] - px) * vx + (x0[1] - py) * vy) / max(math.hypot(px - x0[0], py - x0[1]), 1e-3)
            if d < 0.6 or (rel > 0.1 and d / rel < self.c2_ttc):
                return True
        return False

    def step(self, x0, v0, field, meta, path, s_path, goal, people=(), gain=0.5, u_prev=None,
             seen=None, tentative=(), gains=None, obs_fn=None, now=None, scan=None):
        """Ban sao PRISM3.step (ban chup dong bang) + moc C2 (arg, lift). Khong co co C2 -> giong tung bit PRISM3."""
        K, T = self.K, self.T
        u_prev = np.zeros(3) if u_prev is None else np.asarray(u_prev, float)
        g = np.asarray(gains if (gains is not None and self.flags["adapt"]) else [gain] * 3, float)
        ppl = list(people)
        if now is not None:
            self.observe_people(ppl, now)
        self.people_cap = True
        eps = self.rng.normal(size=(K, T, 3)) * self.sigma
        for t in range(1, T):
            eps[:, t] = 0.7 * eps[:, t - 1] + 0.45 * eps[:, t]
        U = np.clip(self.U[None] + eps, self.vmin, self.vmax)
        j = K
        near = any(math.hypot(p[0] - x0[0], p[1] - x0[1]) < 4.0 for p in ppl)
        if self.flags["prim"] and near:
            n = len(self._prim)
            U[j - n:j] = self._prim[:, None]
            U[j - 2 * n:j - n, :12] = self._prim[:, None]
            U[j - 2 * n:j - n, 12:] = self.U[None, 12:]
            j -= 2 * n
        if self.flags["esc"] and near:
            E = self.esc_samples(x0)
            U[j - len(E):j] = E
        if self.flags["cal"] and now is not None:
            self.calibrate(ppl, now)
        U[0] = self.U
        U[1] = 0.0
        i0 = 0
        if path is not None and len(path) > 1:
            i0 = self._nearest(path, x0)
            a = path[min(i0 + 6, len(path) - 1)]
            hd = math.atan2(a[1] - x0[1], a[0] - x0[0]) - x0[2]
            hd = math.atan2(math.sin(hd), math.cos(hd))
            U[2] = np.clip([0.45 * math.cos(hd), 0.0, 1.2 * hd], self.vmin, self.vmax)
        P, Y, V = self.rollout(U, x0, v0, g)
        S, coll, dmin = self.cost(U, P, Y, field, meta, path, s_path, i0, [], goal, u_prev)
        S = S + self.people_cost(P, Y, ppl)
        if self.flags["haz"]:
            S = S + self.hazard_cost(P, Y, ppl, field, meta, g)
        if self.flags["geo"] and ppl:
            S = S + self.geo_cost(P, Y, ppl, field, meta, x0, 0.0 if now is None else now)
        extra = self.extra_people(ppl, now)
        if extra and self.flags["geo"]:
            S = S + self.c2_gw * self._geo_cv(P, Y, extra, x0, self.cal_q if self.flags["cal"] else None)
        S = S + self.extra_cost(U, P, Y, V, ppl, x0, field, meta)
        smin = S.min()
        lam = self.temperature(S, smin)
        wgt = np.exp(-(S - smin) / lam)
        danger = self.flags["arg"] and self._danger(x0, ppl)
        if danger:                                                   # chi trung binh trong top c2_top
            wgt = wgt * (S <= np.quantile(S, self.c2_top))
        wgt /= wgt.sum()
        newU = (wgt[:, None, None] * U).sum(0)
        newU[1:-1] = (newU[:-2] + 2 * newU[1:-1] + newU[2:]) / 4.0
        self.U = newU
        best = int(S.argmin())
        u = self.U[0].copy()
        blocked = bool(coll.all())
        if coll[best] and not blocked:
            u = U[best, 0].copy()
        Pm, Ym, _ = self.rollout(self.U[None], x0, v0, g)
        self.U = np.roll(self.U, -1, 0)
        self.U[-1] = self.U[-2]
        self.last = dict(best_cost=float(smin), blocked=blocked, traj=Pm[0], clear=float(dmin[best]), i0=i0,
                         ess=float(1.0 / (wgt ** 2).sum()), danger=danger)
        if blocked:
            return np.zeros(3), self.last
        if self.flags["stop"] and self.guard is not None:
            if not (np.array_equal(self.guard.vmax, self.vmax) and np.array_equal(self.guard.vmin, self.vmin)):
                self.guard.set_limits(self.vmax, self.vmin)
            import time as _t
            u = self.guard(u, x0, v0, ppl + extra, now if now is not None else _t.monotonic(), field=field, meta=meta, plan=self.U)
            self.last["stop_guard"] = self.guard.state
        if self.flags["lift"] and isinstance(self.resp, GateResp) and self.resp.k > 0:
            n = gate_n(u, self.resp.k)
            if 1e-6 < n < self.c2_ledge:
                u = u * (self.c2_ledge / n) if n >= self.c2_lmin else np.zeros(3)
                u = np.clip(u, self.vmin, self.vmax)
        return u, self.last

    def extra_cost(self, U, P, Y, V, ppl, x0, field, meta):
        if not self.flags["vis"]:
            return 0.0
        T_, a_, vh = 0.4, 2.0, 1.0
        # v^2/(2a) + v (T + vh/a) + vh T - (D - .54) = 0
        A, B, C = 1 / (2 * a_), T_ + vh / a_, vh * T_ - (self.c2_D - 0.54)
        vlim = max(0.15, (-B + math.sqrt(B * B - 4 * A * C)) / (2 * A))
        sp = np.hypot(V[..., 0], V[..., 1])
        return self.c2_wv * (np.maximum(sp - vlim, 0.0) ** 2).mean(1)

    # ------------------------------------------------------------ mem / tent: nguoi them (khong vao people_cost)
    def extra_people(self, ppl, now):
        out = []
        if now is None:
            return out
        if self.flags["mem"]:
            keep = []
            for g in self._ghosts + [dict(p=p, t=self._prev_t, new=True) for p in self._prev]:
                dt = now - g["t"]
                px, py, vx, vy, rad = g["p"]
                gx, gy = px + vx * dt, py + vy * dt
                if any(math.hypot(q[0] - gx, q[1] - gy) < 0.6 + 0.3 * dt for q in ppl):
                    continue                                        # van dang bam / da bam lai
                if g.get("new"):
                    g = dict(p=g["p"], t=g["t"])
                if dt <= self.c2_mem and math.hypot(vx, vy) > 0.2:
                    keep.append(g)
                    f = max(0.0, 1.0 - 0.3 * dt)
                    out.append((gx, gy, vx * f, vy * f, rad))
            self._ghosts = keep
            self._prev, self._prev_t = [p for p in ppl if math.hypot(p[2], p[3]) > 0.2], now
        if self.flags["tent"] and self.robot is not None:
            x, y = self.robot.odom[0], self.robot.odom[1]
            for tr in getattr(self.robot.tracker, "tracks", []):
                if tr.get("person") or tr.get("hits", 0) < 2:
                    continue
                v = tr["x"][2:]
                if math.hypot(v[0], v[1]) > 0.3 and math.hypot(tr["x"][0] - x, tr["x"][1] - y) < 3.5 and tr.get("dyn", 0) >= 1.0:
                    out.append((float(tr["x"][0]), float(tr["x"][1]), float(v[0]), float(v[1]), 0.25))
        return out

    # ------------------------------------------------------------ esc: mau thoat co phan hoi huong
    def esc_samples(self, x0):
        T, dt = self.T, self.dt
        psi = x0[2] + np.linspace(-math.pi, math.pi, 16, endpoint=False)          # 16 huong (khung the gioi)
        th = np.full(16, float(x0[2]))
        E = np.zeros((16, T, 3))
        nT = T if self.c2_edur <= 0 else max(1, int(round(self.c2_edur / dt)))
        for t in range(T):
            if t >= nT:
                E[:, t] = self.U[t]
                continue
            err = np.arctan2(np.sin(psi - th), np.cos(psi - th))
            wz = np.clip(self.c2_ewz * err, self.vmin[2], self.vmax[2])
            ce = np.cos(err)
            vx = np.where(ce > 0, self.vmax[0] * ce ** 2, 0.0)
            vy = np.clip(self.vmax[1] * np.sin(err), self.vmin[1], self.vmax[1])
            E[:, t] = np.stack([vx, vy, wz], 1)
            th = th + wz * dt
        return E

    # ------------------------------------------------------------ cal: sai so du doan CV do online
    def calibrate(self, ppl, now):
        cur = np.array([[p[0], p[1]] for p in ppl]) if ppl else np.zeros((0, 2))
        self._snap.append((now, np.array([[p[0], p[1], p[2], p[3]] for p in ppl]) if ppl else np.zeros((0, 4))))
        while self._snap and now - self._snap[0][0] > CAL_H[-1] + 0.15:
            self._snap.pop(0)
        if not len(cur):
            return
        for h in CAL_H:
            best = min(self._snap, key=lambda q: abs(now - h - q[0]))
            if abs(now - h - best[0]) > 0.06 or not len(best[1]):
                continue
            for px, py, vx, vy in best[1]:
                if math.hypot(vx, vy) < 0.2:
                    continue
                e = np.hypot(cur[:, 0] - (px + vx * h), cur[:, 1] - (py + vy * h)).min()
                if e < 0.5 + 0.5 * h:                                   # lien ket gan nhat (bo neu qua xa: nguoi khac / mat vet)
                    L = self._cerr[h]
                    L.append(float(e))
                    if len(L) > 400:
                        L.pop(0)

    def cal_q(self, tt):
        """phong (m) theo tam du doan tt; tien nghiem 0.12 m/s * t khi chua du mau."""
        qs = []
        for h in CAL_H:
            L = self._cerr[h]
            prior = 0.12 * h
            qs.append(float(np.quantile(L, self.c2_cq)) if len(L) >= 30 else prior)
        q = np.interp(tt, (0.0,) + CAL_H, [0.0] + qs)
        return np.minimum(self.c2_cb * q, self.c2_cmax)

    def geo_cost(self, P, Y, people, field, meta, x0, t):
        if not self.flags["cal"]:
            return super().geo_cost(P, Y, people, field, meta, x0, t)
        assert self.flags["gcv"], "cal chi cai cho gcv"
        return self._geo_cv(P, Y, people, x0, self.cal_q)

    def _geo_cv(self, P, Y, people, x0, qfn=None):
        """rui ro geo, chi gia thuyet van toc khong doi (nhu gcv cua C1); qfn(tt) -> phong ban kinh (cal)."""
        K, T = P.shape[:2]
        idx = np.arange(1, T, 3)
        tt = (idx + 1) * self.dt
        S = np.zeros(K)
        c, s = np.cos(Y[:, idx]), np.sin(Y[:, idx])
        Fx = np.stack([P[:, idx, 0] + o * c for o in (self.c_off, -self.c_off)], 0).astype(np.float32)
        Fy = np.stack([P[:, idx, 1] + o * s for o in (self.c_off, -self.c_off)], 0).astype(np.float32)
        gam = np.exp(-tt / self.g_tau).astype(np.float32)
        infl = qfn(tt).astype(np.float32) if qfn is not None else np.zeros(len(tt), np.float32)
        near = sorted((math.hypot(p[0] - x0[0], p[1] - x0[1]), p) for p in people)[:3]
        for dist, (px, py, vx, vy, rad) in near:
            if dist > 4.5:
                continue
            moving = math.hypot(vx, vy) >= 0.2
            R0 = rad + self.r_body + 0.03 + (infl if moving else 0.0)
            qx, qy = (px + vx * tt).astype(np.float32), (py + vy * tt).astype(np.float32)
            lo = np.minimum((Fx[0] - qx) ** 2 + (Fy[0] - qy) ** 2, (Fx[1] - qx) ** 2 + (Fy[1] - qy) ** 2)
            d = np.sqrt(lo) - R0
            r = np.where(d > 0, np.exp(-np.maximum(d, 0) / self.g_len), 1.0 - d) * gam[None]
            S += r.max(1)
        return self.w_geo * S


def make(robot):
    """Thay robot_ros._make_ctrl cho ten 'c2...': cung gioi han, cung xu ly tag/tham so nhu p3."""
    full = robot.controller
    head = full.split(":")[0]
    name = re.sub(r"~[a-z0-9]+", "", head)
    bad = [t for t in re.findall(r"~([a-z0-9]+)", head) if t not in ("t3", "nl", "cs")]
    if bad:
        raise ValueError(f"tag la: {bad}")
    lim = dict(vmax=(robot.goto_speed * 1.7, 0.3, robot.goto_turn * 1.25),
               vmin=(-0.2, -0.3, -robot.goto_turn * 1.25))
    fl = {m.group(2): m.group(1) == "+" for m in re.finditer(r"([-+])([a-z0-9]+)", name[2:])}
    c = C2(priors=[], flags=fl, **lim)
    robot._shaper = None
    if "~cs" in head:
        from isaac_val.cmd_shaper import CmdShaper
        robot._shaper = CmdShaper()
    c.people_cap = True
    for kv in (full.split(":", 1)[1].split(";") if ":" in full else []):
        k, v = kv.split("=")
        c.set_param(k, float(v))
    if "~nl" in head:
        c.resp = RespModel()
    c.robot = robot
    if c.flags["stop"]:
        import sys as _s
        _s.path.append("/home/nhanhuynh/Documents/Go2_assitant/deploy")
        import stop_guard
        # tham so chon tren DEV (REPORT_C2 §4, bien the gD): khong phong, khong le, H 0,6 / 1,0 s, kiem ca chuoi ke hoach
        c.guard = stop_guard.StopGuard(v2=c.c2_gv >= 2, mode="min" if c.c2_gm >= 1 else "pass", sig_v=0.0, m_ppl=0.0,
                                       h_chosen=0.6, h_opt=1.0, plan=1)
    if c.flags["gm"]:
        c.resp = GateResp(c.resp if c.resp is not None else RespModel())
    return c
