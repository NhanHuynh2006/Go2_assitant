#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""loc_lidar_node.py - process 1 of the online pose fusion (amendment #4 draft, REAL_PREREG; 30/11/2026).
RUNS ON THE ROBOT'S ORIN (ROS 2 Foxy, Python 3.8, kiss_icp 1.3). Started by `FUSED=1 bash deploy/start_stack.sh`.

  /go2/lidar/points (L1 in its SENSOR frame 'utlidar', 10 Hz; NOT /go2/lidar/merged) + /go2/odom (60 Hz)
     -> loc_core.ScanBuilder (0.75 s sliding window every 0.25 s, de-skewed with the legs)
     -> loc_core.LidarFrontend (KISS-ICP, leg-increment prior, gates)
     -> /go2/odom/lidar_scan   std_msgs/String JSON {t, xyz, quat, epoch, state, dev_m, dev_deg, n, ms}
        /go2/odom/lidar        nav_msgs/Odometry (same pose, for RViz / bags)

Own process on purpose: KISS-ICP's Python binding holds the GIL for the whole registration
(go2_localization/lidar_odometry.py measured 26 Hz out of 47 Hz when one process did both), so the 60 Hz fused
output lives in deploy/loc_fusion_node.py and only receives these small results.
"""
from __future__ import print_function
import os
for _k in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS", "MKL_NUM_THREADS"):
    os.environ.setdefault(_k, "1")
import argparse
import json
import sys
import time

import numpy as np
import rclpy
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import PointCloud2
from std_msgs.msg import String

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from loc_core import LegHistory, LidarFrontend, R_to_quat, ScanBuilder, pose_T  # noqa: E402


# FROZEN (amendment #4 draft, REPORT_REALPREP §12; same values as loc_core.SCAN_*): chosen on loop_sdk.npz (473 s,
# 8 checkpoints) and the 7 sysid recordings. 0.75 s window, no motion limit (0 = off): one KISS map for the whole loop.
WINDOW, ACCUM, MAX_MOTION_M, MAX_MOTION_RAD = 0.75, 0.25, 0.0, 0.0
VOXEL, MAX_RANGE, ICP_THREADS = 0.4, 20.0, 2


def stamp_sec(st):
    return st.sec + 1e-9 * st.nanosec


def cloud_xyz(msg):
    raw = np.frombuffer(bytes(msg.data), dtype=np.uint8)
    rows = raw[:(len(raw) // msg.point_step) * msg.point_step].reshape(-1, msg.point_step)
    off = {f.name: f.offset for f in msg.fields}
    pts = np.stack([rows[:, off[a]:off[a] + 4].copy().view(np.float32).ravel() for a in "xyz"], 1)
    pts = pts[np.isfinite(pts).all(1) & (np.abs(pts).sum(1) > 0.05)]
    return pts.astype(np.float64)


def odom_T(msg):
    p, q = msg.pose.pose.position, msg.pose.pose.orientation
    return pose_T(p.x, p.y, p.z, q.x, q.y, q.z, q.w)


class LocLidar(Node):
    def __init__(self, a):
        super(LocLidar, self).__init__("loc_lidar")
        self.a = a
        self.legs = LegHistory(maxlen=900)
        self.builder = ScanBuilder(accum=a.accum, window=a.window, max_range=a.max_range,
                                   max_motion_m=a.max_motion_m or None, max_motion_rad=a.max_motion_rad or None)
        self.fe = LidarFrontend(voxel=a.voxel, threads=a.threads, max_range=a.max_range)
        be = QoSProfile(depth=50, reliability=ReliabilityPolicy.BEST_EFFORT)
        self.pub = self.create_publisher(String, a.out_topic, 10)
        self.pub_odom = self.create_publisher(Odometry, a.out_topic.replace("lidar_scan", "lidar"), 5)
        self.create_subscription(Odometry, a.odom_topic, self.on_odom, be)
        self.create_subscription(PointCloud2, a.cloud_topic, self.on_cloud,
                                 QoSProfile(depth=5, reliability=ReliabilityPolicy.BEST_EFFORT))
        self.ms = []
        self.create_timer(5.0, self.report)
        self.get_logger().info("KISS-ICP on %s (window %.1f s every %.2f s), legs %s -> %s"
                               % (a.cloud_topic, a.window, a.accum, a.odom_topic, a.out_topic))

    def on_odom(self, msg):
        self.legs.add(stamp_sec(msg.header.stamp), odom_T(msg))

    def on_cloud(self, msg):
        try:
            t = stamp_sec(msg.header.stamp)
            pts = cloud_xyz(msg)
            sc = self.builder.add(t, pts, self.legs)
            if sc is None:
                return
            c0 = time.monotonic()
            r = self.fe.update(sc[0], sc[1], sc[2])
            ms = 1e3 * (time.monotonic() - c0)
            self.ms.append(ms)
            if r["T"] is None:
                return
            T = r["T"]
            q = R_to_quat(T[:3, :3])
            self.pub.publish(String(data=json.dumps(dict(
                t=r["t"], xyz=[float(v) for v in T[:3, 3]], quat=[float(v) for v in q], epoch=r["epoch"],
                state=r["state"], dev_m=round(r["dev_m"], 4), dev_deg=round(r["dev_deg"], 3), n=int(r["n"]),
                ms=round(ms, 1), info_xy=r.get("info_xy"), info_yaw=r.get("info_yaw"), stats=self.fe.stats))))
            od = Odometry()
            od.header.stamp = msg.header.stamp
            od.header.frame_id, od.child_frame_id = "odom", "base_link"
            od.pose.pose.position.x, od.pose.pose.position.y, od.pose.pose.position.z = [float(v) for v in T[:3, 3]]
            (od.pose.pose.orientation.x, od.pose.pose.orientation.y, od.pose.pose.orientation.z,
             od.pose.pose.orientation.w) = q
            self.pub_odom.publish(od)
        except Exception as e:                                 # noqa: BLE001 - never die silently in a callback
            self.get_logger().error("scan failed: %r" % (e,), throttle_duration_sec=5.0)

    def report(self):
        if self.ms:
            m = np.array(self.ms[-200:])
            self.get_logger().info("scans %d, ms mean %.1f p95 %.1f, %s"
                                   % (len(self.ms), m.mean(), np.percentile(m, 95), self.fe.stats))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--cloud-topic", default="/go2/lidar/points")
    ap.add_argument("--odom-topic", default="/go2/odom")
    ap.add_argument("--out-topic", default="/go2/odom/lidar_scan")
    ap.add_argument("--window", type=float, default=WINDOW)
    ap.add_argument("--accum", type=float, default=ACCUM)
    ap.add_argument("--voxel", type=float, default=VOXEL)
    ap.add_argument("--max-range", type=float, default=MAX_RANGE)
    ap.add_argument("--max-motion-m", type=float, default=MAX_MOTION_M, help="0 = time window only")
    ap.add_argument("--max-motion-rad", type=float, default=MAX_MOTION_RAD, help="0 = time window only")
    ap.add_argument("--threads", type=int, default=ICP_THREADS)
    a, ros_args = ap.parse_known_args()
    rclpy.init(args=ros_args)
    node = LocLidar(a)
    try:
        rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    except Exception as e:                                     # noqa: BLE001 - e.g. ExternalShutdownException on TERM
        if "Shutdown" not in type(e).__name__:
            raise
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == "__main__":
    main()
