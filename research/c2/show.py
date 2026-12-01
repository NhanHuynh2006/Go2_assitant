"""In dong thoi gian 4 s cuoi cua mot luot (vet C2_TRACE): robot (khung than) va nguoi gay cham."""
import json, math, sys, glob
fn = glob.glob(sys.argv[1])[0]
J = json.load(open(fn)); tr = J["trace"]; end = tr[-1]
x, y = end["x"][:2]
k = min(range(len(end["p"])), key=lambda i: math.hypot(end["p"][i][0] - x, end["p"][i][1] - y))
print(J["row"]["why"], J["row"]["info"][:200])
for e in tr:
    if end["t"] - e["t"] > float(sys.argv[2] if len(sys.argv) > 2 else 4):
        continue
    p = e["p"][k]; X, Y, th = e["x"]
    c, s = math.cos(th), math.sin(th)
    rx, ry = p[0] - X, p[1] - Y
    bx, by = c * rx + s * ry, -s * rx + c * ry          # nguoi trong khung than
    pvx, pvy = c * p[3] + s * p[4], -s * p[3] + c * p[4]
    trk = min([math.hypot(t[0] - p[0], t[1] - p[1]) for t in e["trk"]] or [9])
    print(f"t {e['t']:6.1f} u {e['u'][0]:+.2f} {e['u'][1]:+.2f} {e['u'][2]:+.2f} | v {e['v'][0]:+.2f} {e['v'][1]:+.2f} {e['v'][2]:+.2f} | "
          f"P body ({bx:+.2f},{by:+.2f}) d {math.hypot(rx, ry):.2f} pv_body ({pvx:+.2f},{pvy:+.2f}) trk_err {trk:.2f} nppl {len(e['p'])}")
