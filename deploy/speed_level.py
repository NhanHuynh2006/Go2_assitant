"""speed_level.py - nac toc do (sua doi #3, 30/11). DUNG CHUNG cho fastsim (research/db_fastsim.py) va cho that
(deploy/real_trial.py) de hai ben giong het nhau. Bo dieu khien dong bang KHONG doi gi khac ngoai gioi han:
  goto_speed = vx/1.7 (vmax x cua MPPI = 1.7*goto_speed), goto_turn = wz/1.25, vmax/vmin truc y = +-vy.
vx lui giu -0.2 (L1 gan nhu mu phia sau)."""

# (vx, vy, wz) toi da cua nac; bridge kep dung cac so nay. Nac 7 ~ toi da SDK Move o dang di thuong (vx<=3.8, vy<=1.0).
LEVELS = {0: (0.30, 0.15, 0.50), 1: (0.60, 0.30, 1.00), 2: (0.80, 0.40, 1.20), 3: (1.00, 0.50, 1.50),
          4: (1.50, 0.60, 2.00), 5: (2.00, 0.80, 2.50), 6: (2.50, 1.00, 3.00), 7: (3.70, 1.00, 4.00)}


def goto_for(level):
    """(goto_speed, goto_turn). Nac 0 = gia tri dong bang 0.35 / 0.8."""
    if level == 0:
        return 0.35, 0.8
    vx, _, wz = LEVELS[level]
    return vx / 1.7, wz / 1.25


def apply(robot, level=None, vy=None):
    """Dat goto_speed/goto_turn va boc robot._make_ctrl de truc y cua MPPI la +-vy. Nac 0: khong boc (vy 0.3 dong bang)."""
    if level is not None:
        robot.goto_speed, robot.goto_turn = goto_for(level)
        if level == 0:
            return
        vy = LEVELS[level][1]
    if vy is None:
        return
    orig = robot._make_ctrl

    def make():
        c = orig()
        for m in (c, getattr(c, "shield", None)):
            for a in ("vmax", "vmax0"):
                if m is not None and getattr(m, a, None) is not None:
                    getattr(m, a)[1] = vy
            for a in ("vmin", "vmin0"):
                if m is not None and getattr(m, a, None) is not None:
                    getattr(m, a)[1] = -vy
        return c
    robot._make_ctrl = make
