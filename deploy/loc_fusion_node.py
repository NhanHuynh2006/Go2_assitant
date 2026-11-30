#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""loc_fusion_node.py - process 2 of the online pose fusion (amendment #4 draft, REAL_PREREG; 30/11/2026).
RUNS ON THE ROBOT'S ORIN (ROS 2 Foxy, Python 3.8; numpy only, no kiss_icp). Started by `FUSED=1 bash deploy/start_stack.sh`.

  /go2/odom (legs + IMU, 60 Hz)  ---------------------------+
  /go2/odom/lidar_scan (JSON from deploy/loc_lidar_node.py) +--> loc_core.FusionFilter --> /go2/odom/fused (60 Hz)
  /go2/imu/data (gyro), /go2/cmd_vel, /go2/status (feet)  --+                         --> /go2/odom/fused/status (2 Hz)

One output per /go2/odom message, same stamp, frame odom -> base_link, twist in the body frame. The pose is the
LiDAR-anchored carrier (newest accepted KISS-ICP pose + leg increment since its scan time); each correction is hidden
behind an offset that decays with tau (rate limited), because the controller (robot_ros.py) differentiates the pose.
No TF is broadcast (the bridge / twin own odom -> base_link).

Fallback: LiDAR results older than 1 s (or none yet, or the body tilted > 20 deg, or not yet anchored) ->
the output keeps moving with the leg-odometry increments only; the pose stays continuous and the status says
"fallback_active": true. To run without this node at all: real_trial.py / dog_agent.py --odom /go2/odom.
"""
from __future__ import print_function
import argparse
import json
import math
import os
import sys
import time

import rclpy
from geometry_msgs.msg import Twist
from nav_msgs.msg import Odometry
from rclpy.node import Node
from rclpy.qos import QoSProfile, ReliabilityPolicy
from sensor_msgs.msg import Imu
from std_msgs.msg import String

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from loc_core import FusionFilter, R_to_quat, pose_T  # noqa: E402


def stamp_sec(st):
    return st.sec + 1e-9 * st.nanosec


class LocFusion(Node):
    def __init__(self, a):
        super(LocFusion, self).__init__("loc_fusion")
        fk = {} if a.tau is None else dict(tau=a.tau)          # default: the frozen loc_core.TAU
        self.F = FusionFilter(yaw_source=a.yaw, zupt=a.zupt, use_scale=not a.no_scale, **fk)
        self.a = a
        self.t_last = None
        self.lidar_info = {}
        self.us = []
        be = QoSProfile(depth=20, reliability=ReliabilityPolicy.BEST_EFFORT)
        # best-effort out, like the bridge's /go2/odom (a reliable reader of a lossy link stalls; bridge comment)
        self.pub = self.create_publisher(Odometry, a.out_topic, be)
        self.pub_status = self.create_publisher(String, a.out_topic + "/status", 5)
        self.create_subscription(Odometry, a.odom_topic, self.on_odom, be)
        self.create_subscription(String, a.lidar_topic, self.on_lidar, 10)
        self.create_subscription(Imu, a.imu_topic, self.on_imu, be)
        self.create_subscription(Twist, a.cmd_topic, self.on_cmd, 10)
        self.create_subscription(String, "/go2/status", self.on_status, 5)
        self.create_timer(0.5, self.report)
        self.get_logger().info("fusing %s + %s -> %s (tau %.1f s, yaw %s, zupt %s)"
                               % (a.odom_topic, a.lidar_topic, a.out_topic, self.F.tau, a.yaw, a.zupt))

    def on_imu(self, msg):
        self.F.on_gyro(stamp_sec(msg.header.stamp), msg.angular_velocity.z)

    def on_cmd(self, msg):
        t = self.t_last if self.t_last is not None else time.time()
        self.F.on_cmd(t, msg.linear.x, msg.linear.y, msg.angular.z)

    def on_status(self, msg):
        try:
            d = json.loads(msg.data)
        except ValueError:
            return
        if "foot_contact" in d and self.t_last is not None:
            self.F.on_feet(self.t_last, d["foot_contact"])

    def on_lidar(self, msg):
        try:
            d = json.loads(msg.data)
            T = pose_T(d["xyz"][0], d["xyz"][1], d["xyz"][2], *d["quat"])
            r = dict(t=float(d["t"]), T=T, epoch=int(d["epoch"]), state=str(d["state"]))
            res = self.F.on_lidar(r)
            self.lidar_info = dict(last=res, ms=d.get("ms"), frontend=d.get("stats"),
                                   info_xy=d.get("info_xy"), info_yaw=d.get("info_yaw"))
        except Exception as e:                                 # noqa: BLE001
            self.get_logger().error("bad LiDAR result: %r" % (e,), throttle_duration_sec=5.0)

    def on_odom(self, msg):
        c0 = time.perf_counter()
        t = stamp_sec(msg.header.stamp)
        if self.t_last is not None and t <= self.t_last:
            return
        self.t_last = t
        p, q = msg.pose.pose.position, msg.pose.pose.orientation
        tw = msg.twist.twist
        x, y, z, R, vb = self.F.on_leg(t, pose_T(p.x, p.y, p.z, q.x, q.y, q.z, q.w),
                                       (tw.linear.x, tw.linear.y, tw.linear.z), tw.angular.z)
        out = Odometry()
        out.header.stamp = msg.header.stamp
        out.header.frame_id = msg.header.frame_id or "odom"
        out.child_frame_id = msg.child_frame_id or "base_link"
        out.pose.pose.position.x, out.pose.pose.position.y, out.pose.pose.position.z = float(x), float(y), float(z)
        qx, qy, qz, qw = R_to_quat(R)
        out.pose.pose.orientation.x, out.pose.pose.orientation.y = qx, qy
        out.pose.pose.orientation.z, out.pose.pose.orientation.w = qz, qw
        out.twist.twist.linear.x, out.twist.twist.linear.y = float(vb[0]), float(vb[1])
        out.twist.twist.linear.z = tw.linear.z
        out.twist.twist.angular.x, out.twist.twist.angular.y = tw.angular.x, tw.angular.y
        out.twist.twist.angular.z = float(vb[2])
        fb = self.F.fallback(t)
        sxy = 0.05 if not fb else 0.25                        # rough 1-sigma for consumers that read covariance
        cov = [0.0] * 36
        cov[0] = cov[7] = sxy ** 2
        cov[14] = 0.05 ** 2
        cov[21] = cov[28] = math.radians(2.0) ** 2
        cov[35] = math.radians(1.0 if not fb else 5.0) ** 2
        out.pose.covariance = cov
        out.twist.covariance = msg.twist.covariance
        self.pub.publish(out)
        self.us.append(1e6 * (time.perf_counter() - c0))
        if len(self.us) > 600:
            self.us = self.us[-300:]

    def report(self):
        if self.t_last is None:
            return
        st = self.F.status(self.t_last)
        st.update(lidar=self.lidar_info)
        if self.us:
            s = sorted(self.us)
            st["callback_us_p50"] = round(s[len(s) // 2], 0)
            st["callback_us_max"] = round(s[-1], 0)
        self.pub_status.publish(String(data=json.dumps(st)))


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--odom-topic", default="/go2/odom")
    ap.add_argument("--lidar-topic", default="/go2/odom/lidar_scan")
    ap.add_argument("--imu-topic", default="/go2/imu/data")
    ap.add_argument("--cmd-topic", default="/go2/cmd_vel")
    ap.add_argument("--out-topic", default="/go2/odom/fused")
    ap.add_argument("--tau", type=float, default=None, help="default loc_core.TAU (frozen)")
    ap.add_argument("--yaw", default="legs", choices=("legs", "gyro"),
                    help="legs (frozen). gyro: NOT validated (same IMU as the legs' heading, integrals agree within "
                         "1 %%; the 20 Hz replay diverged), do not use in trials")
    ap.add_argument("--zupt", action="store_true", help="OFF by default: it cost up to 7.6 deg on the 30/11 replays")
    ap.add_argument("--no-scale", action="store_true")
    a, ros_args = ap.parse_known_args()
    rclpy.init(args=ros_args)
    node = LocFusion(a)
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
