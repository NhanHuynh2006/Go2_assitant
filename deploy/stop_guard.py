# -*- coding: utf-8 -*-
"""stop_guard.py - lop an toan TRIEN KHAI `~stop` (agent ALGO, 30/11/2026; yeu cau nguoi dung 30/11).
Dung CHUNG va GIONG HET cho moi bo dieu khien (C1, B1, C2), dat SAU bo dieu khien dong bang, TRUOC `~cs`/bridge.
Khong sua ma dong bang. Python 3.8, chi numpy.

Quy tac (moi chu ky 10 Hz):
  1. Du doan nguoi (vet da xac nhan cua tracker) theo van toc khong doi, ban kinh phong theo thoi gian
     r(t) = rad + M_PPL + SIG_V * t (sai so van toc cua tracker v3 ~0,14 m/s, REPORT_ALGO §1).
  2. Lenh da chon u "KHONG AN TOAN" neu giu u (sau tre LAT + bac 1 TAU_GO) thi than robot (2 dia, nhu MPPI) cham nguoi
     trong H_CHOSEN giay. Day la nguong "tin cay toi thieu": chi xet va chạm SAP xay ra, khong xet va chạm xa.
  3. Phuong an "dung": sau tre LAT, van toc giam mu voi TAU_STOP = 0,28 s (quang dung 0,28 s x v0, can tren, REPORT_DYN).
     Phuong an tranh va: 96 mau nguyen thuy (16 huong x 3 kieu quay x {ca tam, 1,2 s roi dung}), cung mo hinh dap ung.
     Mot phuong an "AN TOAN" neu khong cham nguoi (va khong cham vat tinh, neu co truong khoang cach) trong H_OPT giay.
  4. Che do "min" (de xuat): u khong an toan -> DUNG chi khi KHONG mau tranh va nao an toan (khong tranh duoc);
     con mau an toan -> giu u (bo dieu khien dang tranh). Che do "pass"/"evade" (ban dau, 30/11):
     u an toan -> giu u. u khong an toan -> DUNG neu "dung" an toan, hoac neu KHONG phuong an nao an toan
     (va chạm khong tranh duoc: dung de khong phai ben gay va). Neu chi co mau tranh va an toan (dung thi bi dam) -> giu u
     (bo dieu khien dang tranh) [che do "pass"] hoac thuc hien mau an toan tot nhat [che do "evade"].
  5. Tre (hysteresis): da dung thi giu dung toi khi u an toan RELEASE_N chu ky lien tiep; dung lien tuc qua MAX_HOLD giay ma
     u van khong an toan nhung "dung" cung an toan (khong ai lao toi) -> nha 1 chu ky de tranh dong cung.
Ghi lai: so chu ky dung, so lan kich hoat, ly do (state)."""
import math

import numpy as np

LAT, TAU_GO, TAU_STOP = 0.07, 0.10, 0.28        # s: tre than 0,05-0,09 (REPORT_REALPREP §11e); tau di; tau dung (REPORT_DYN)
H_CHOSEN, H_OPT, DT = 1.0, 1.5, 0.1
M_PPL, SIG_V, R_BODY, C_OFF = 0.05, 0.15, 0.20, 0.17
RELEASE_N, MAX_HOLD = 2, 3.0


def _prims(vmax, vmin):
    out = []
    for wz in (0.0, 0.7, -0.7):
        for a in np.linspace(-math.pi, math.pi, 16, endpoint=False):
            c, s = math.cos(a), math.sin(a)
            f = min((vmax[0] if c > 0 else -vmin[0]) / max(abs(c), 1e-6), vmax[1] / max(abs(s), 1e-6))
            out.append((c * f, s * f, wz))
    P = np.array(out)
    n = int(round(H_OPT / DT))
    U = np.repeat(P[:, None], n, 1)
    U2 = U.copy()
    U2[:, int(round(1.2 / DT)):] = 0.0
    return np.concatenate([U, U2], 0)                # (96, n, 3)


def rollout(x0, v0, U, tau_go=TAU_GO, stop=False):
    """U (K, n, 3) lenh than; tre LAT (giu v0), bac 1. stop=True: giam mu TAU_STOP ve 0. -> P (K,n,2), Y (K,n)."""
    K, n = U.shape[:2]
    x = np.repeat(np.asarray(x0, float)[None], K, 0)
    v = np.repeat(np.asarray(v0, float)[None], K, 0)
    P, Y = np.empty((K, n, 2)), np.empty((K, n))
    for t in range(n):
        tt = t * DT
        if tt >= LAT:
            a = 1.0 - math.exp(-DT / (TAU_STOP if stop else tau_go))
            v = v + a * ((0.0 if stop else U[:, t]) - v)
        c, s = np.cos(x[:, 2]), np.sin(x[:, 2])
        x[:, 0] += (v[:, 0] * c - v[:, 1] * s) * DT
        x[:, 1] += (v[:, 0] * s + v[:, 1] * c) * DT
        x[:, 2] += v[:, 2] * DT
        P[:, t], Y[:, t] = x[:, :2], x[:, 2]
    return P, Y


def hit_time(P, Y, people, field=None, meta=None, horizon=H_OPT, x0=None, sig_v=None, m_ppl=None):
    """(K,) thoi diem cham dau tien (s), inf neu khong cham trong horizon. x0 != None (ban 2): nguoi DA nam trong vung
    an toan luc nay chi tinh la cham neu khoang ho con giam them > 2 cm (khong khoa robot dung canh nguoi dung yen)."""
    K, n = P.shape[:2]
    n = min(n, int(round(horizon / DT)))
    tt = (np.arange(1, n + 1) * DT)
    hit = np.zeros((K, n), bool)
    c, s = np.cos(Y[:, :n]), np.sin(Y[:, :n])
    for (px, py, vx, vy, rad) in people:
        qx, qy = px + vx * tt, py + vy * tt
        sv = SIG_V if sig_v is None else sig_v
        mp = M_PPL if m_ppl is None else m_ppl
        grow = sv * tt if math.hypot(vx, vy) >= 0.2 else 0.0 * tt
        R = rad + mp + R_BODY + grow
        dd = None
        for off in (C_OFF, -C_OFF):
            d = np.hypot(P[:, :n, 0] + off * c - qx, P[:, :n, 1] + off * s - qy) - R
            dd = d if dd is None else np.minimum(dd, d)
        if x0 is None:
            hit |= dd < 0
        else:
            d0 = min(math.hypot(x0[0] + o * math.cos(x0[2]) - px, x0[1] + o * math.sin(x0[2]) - py) for o in (C_OFF, -C_OFF)) \
                - (rad + mp + R_BODY)
            hit |= (dd < 0) & (dd < min(d0, 0.0) - 0.02)
    if field is not None:
        res, gx0, gy0 = meta
        H, W = field.shape
        for off in (C_OFF, -C_OFF):
            cc = np.clip(((P[:, :n, 0] + off * c - gx0) / res).astype(int), 0, W - 1)
            rr = np.clip(((P[:, :n, 1] + off * s - gy0) / res).astype(int), 0, H - 1)
            f = field[rr, cc]
            if x0 is None:
                hit |= f < R_BODY + 0.02
            else:
                c0 = min(W - 1, max(0, int((x0[0] + off * math.cos(x0[2]) - gx0) / res)))
                r0 = min(H - 1, max(0, int((x0[1] + off * math.sin(x0[2]) - gy0) / res)))
                hit |= (f < R_BODY + 0.02) & (f < min(field[r0, c0], R_BODY + 0.02) - 0.02)
    first = np.where(hit.any(1), hit.argmax(1), -1)
    return np.where(first >= 0, (first + 1) * DT, np.inf)


class StopGuard:
    def __init__(self, vmax=(0.6, 0.3, 1.0), vmin=(-0.2, -0.3, -1.0), mode="pass", v2=False, sig_v=SIG_V, m_ppl=M_PPL,
                 h_chosen=H_CHOSEN, h_opt=H_OPT, plan=0):
        self.vmax, self.vmin, self.mode = np.array(vmax, float), np.array(vmin, float), mode
        self.sig_v, self.m_ppl, self.h_chosen, self.h_opt = sig_v, m_ppl, h_chosen, h_opt
        self.plan = bool(plan)                      # 1: lenh da chon = CA chuoi ke hoach cua bo dieu khien (khong giu u co dinh)
        self.v2 = v2                                # ban 2: khong khoa khi da sat nguoi (xem hit_time)
        self.U = _prims(self.vmax, self.vmin)
        self.stopped, self.ok_n, self.t_stop = False, 0, None
        self.n_cycles = self.n_stop = self.n_trig = self.n_evade = 0
        self.state = ""

    def set_limits(self, vmax, vmin):
        self.vmax, self.vmin = np.array(vmax, float), np.array(vmin, float)
        self.U = _prims(self.vmax, self.vmin)

    def __call__(self, u, x0, v0, people, now, field=None, meta=None, plan=None):
        """-> lenh cuoi (3,). people: [(x, y, vx, vy, r)] khung ban do; x0 = (x, y, yaw); v0 = van toc than do duoc."""
        self.n_cycles += 1
        u = np.asarray(u, float)
        ppl = [p for p in people if math.hypot(p[0] - x0[0], p[1] - x0[1]) < 5.0]
        if not ppl:
            self.stopped, self.state = False, ""
            return u
        n = int(round(H_OPT / DT))
        if self.plan and plan is not None and len(plan) >= 1:
            seq = np.vstack([u[None], np.asarray(plan, float)])[:n]
            if len(seq) < n:
                seq = np.vstack([seq, np.repeat(seq[-1:], n - len(seq), 0)])
            Pu, Yu = rollout(x0, v0, seq[None])
        else:
            Pu, Yu = rollout(x0, v0, np.repeat(u[None, None], n, 1))
        safe_u = hit_time(Pu, Yu, ppl, None, None, self.h_chosen, x0 if self.v2 else None, self.sig_v, self.m_ppl)[0] == np.inf      # vat tinh: bo dieu khien + phanh cuoi lo
        if safe_u:
            self.ok_n += 1
            if self.stopped and self.ok_n < RELEASE_N:
                self.n_stop += 1
                return np.zeros(3)
            self.stopped, self.state = False, ""
            return u
        self.ok_n = 0
        if self.mode == "min":                      # ban toi thieu: CHI dung khi khong mau tranh va nao an toan
            Pp, Yp = rollout(x0, v0, self.U)
            th = hit_time(Pp, Yp, ppl, field, meta, self.h_opt, x0 if self.v2 else None, self.sig_v, self.m_ppl)
            if np.isinf(th).any():
                self.state = "bo dieu khien tu ne"
                if self.stopped:                    # dang dung ma da co duong thoat: tiep tuc bo dieu khien
                    self.stopped = False
                return u
            return self._stop(now, "khong tranh duoc")
        Ps, Ys = rollout(x0, v0, np.zeros((1, n, 3)), stop=True)
        safe_stop = hit_time(Ps, Ys, ppl, field, meta, self.h_opt, x0 if self.v2 else None, self.sig_v, self.m_ppl)[0] == np.inf
        if self.stopped and safe_stop and self.t_stop is not None and now - self.t_stop > MAX_HOLD:
            self.t_stop = now                       # chong dong cung: nha 1 chu ky, khong ai lao toi
            self.state = "nha"
            return u
        if safe_stop:
            return self._stop(now, "dung an toan")
        Pp, Yp = rollout(x0, v0, self.U)
        th = hit_time(Pp, Yp, ppl, field, meta, self.h_opt, x0 if self.v2 else None, self.sig_v, self.m_ppl)
        if np.isinf(th).any():
            if self.mode == "evade":
                self.n_evade += 1
                k = int(np.flatnonzero(np.isinf(th))[0])
                self.state = "ne"
                return self.U[k, 0].copy()
            self.state = "bo dieu khien tu ne"
            return u
        return self._stop(now, "khong tranh duoc")

    def _stop(self, now, why):
        if not self.stopped:
            self.n_trig += 1
            self.t_stop = now
        self.stopped, self.state = True, why
        self.n_stop += 1
        return np.zeros(3)


# Bien the gD (REPORT_C2 §4, du kien sua doi #5): DUNG CHUNG cho fastsim, real_trial.py va dog_agent.py.
GD_PARAMS = dict(mode="min", v2=True, sig_v=0.0, m_ppl=0.0, h_chosen=0.6, h_opt=1.0, plan=1)


def make_gd(vmax=(0.6, 0.3, 1.0), vmin=(-0.2, -0.3, -1.0)):
    """Lop dung gD: robot dung khi ke hoach dang chon va ca 96 mau nguyen thuy deu cham nguoi (khong tranh duoc)."""
    return StopGuard(vmax=vmax, vmin=vmin, **GD_PARAMS)


def wrap_ctrl(ctrl, guard, clock=None):
    """Boc ctrl.step(x0, v0, field, meta, path, s_path, goal, people=..., **kw) cua bo dieu khien dong bang (robot_ros):
    lenh ra di qua guard. Dung cho fastsim (research/c2/c2_fastsim.py) va deploy/real_trial.py (chua noi; xem REPORT_C2)."""
    import time
    step0 = ctrl.step
    ctrl.stop_guard = guard
    guard.set_limits(ctrl.vmax, ctrl.vmin)

    def step(x0, v0, field, meta, path, s_path, goal, people=(), **kw):
        if not (np.array_equal(guard.vmax, ctrl.vmax) and np.array_equal(guard.vmin, ctrl.vmin)):
            guard.set_limits(ctrl.vmax, ctrl.vmin)          # muc toc do (deploy/speed_level.py) dat SAU khi tao
        u, info = step0(x0, v0, field, meta, path, s_path, goal, people=people, **kw)
        if info.get("blocked"):
            return u, info
        now = kw.get("now") or (clock() if clock else time.monotonic())
        pl = getattr(ctrl, "U", None)
        u2 = guard(u, x0, v0, list(people), now, field=field, meta=meta,
                   plan=pl if (pl is not None and np.ndim(pl) == 2) else None)
        info["stop_guard"] = guard.state
        return u2, info
    ctrl.step = step
    return ctrl
