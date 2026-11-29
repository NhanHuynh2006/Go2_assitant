#!/usr/bin/env python3
"""lidar_noise_monitor.py (TREN CHO, chi doc) — canh "lau lau LiDAR bi nhieu": moi lan quet tinh ty le diem CO LAP
(khong co diem khac trong 0.2 m) va so diem; ghi dong canh bao kem gio khi vuot nguong (ban ghi 29/11: trung vi 3.8 %,
max 6.6 %, nguong 8.3 %). Khong sua gi, khong loc gi: de biet nhieu xay ra KHI NAO va TRONG RA SAO truoc khi chon bo loc.
  python3 deploy/lidar_noise_monitor.py [--topic /go2/lidar/points] [--thr 0.083]   -> ~/realprep/logs/lidar_noise.log"""
import argparse, os, time
import numpy as np
import rclpy
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import PointCloud2
from scipy.spatial import cKDTree


class Mon(Node):
    def __init__(self, a):
        super().__init__("lidar_noise_monitor")
        self.a, self.buf, self.t10 = a, [], time.time()
        self.log = open(os.path.expanduser("~/realprep/logs/lidar_noise.log"), "a", buffering=1)
        self.create_subscription(PointCloud2, a.topic, self.cb, QoSProfile(depth=2, reliability=ReliabilityPolicy.BEST_EFFORT))
        self.w("start topic=%s thr=%.3f" % (a.topic, a.thr))

    def w(self, s):
        line = "%s %s" % (time.strftime("%H:%M:%S"), s)
        print(line, flush=True); self.log.write(line + "\n")

    def cb(self, m):
        names = [f.name for f in m.fields]
        off = {f.name: f.offset for f in m.fields}
        dt = np.dtype({"names": ["x", "y", "z"], "formats": ["<f4"] * 3, "offsets": [off["x"], off["y"], off["z"]], "itemsize": m.point_step})
        a = np.frombuffer(bytes(m.data), dt, count=m.width * m.height)
        P = np.stack([a["x"], a["y"], a["z"]], 1).astype(np.float64)
        P = P[np.isfinite(P).all(1)]
        r = np.hypot(P[:, 0], P[:, 1])
        Q = P[(r > 0.15) & (r < 8.0)]
        iso = float(np.mean(cKDTree(Q).query_ball_point(Q, 0.2, return_length=True) <= 1)) if len(Q) > 5 else 1.0
        self.buf.append((iso, len(P)))
        if iso > self.a.thr:
            self.w("NHIEU iso=%.3f diem=%d" % (iso, len(P)))
        if time.time() - self.t10 >= 10 and self.buf:
            v = np.array(self.buf)
            self.w("10s: quet %d iso med %.3f max %.3f diem med %d min %d" % (len(v), np.median(v[:, 0]), v[:, 0].max(), np.median(v[:, 1]), v[:, 1].min()))
            self.buf, self.t10 = [], time.time()


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--topic", default="/go2/lidar/points"); ap.add_argument("--thr", type=float, default=0.083)
    a = ap.parse_args(); rclpy.init(); n = Mon(a)
    try:
        rclpy.spin(n)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
