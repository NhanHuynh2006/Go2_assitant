"""Lyrical smoke test: publish /go2/odom + precomputed /go2/odom/lidar_scan in real time, record /go2/odom/fused."""
import sys, json, math, time, numpy as np, rclpy
from rclpy.node import Node
from rclpy.qos import qos_profile_sensor_data as SQ
from nav_msgs.msg import Odometry
from std_msgs.msg import String
from builtin_interfaces.msg import Time
Z = np.load(sys.argv[1]); dur = float(sys.argv[2])
lid = [json.loads(s) for s in Z["lid"]]
def R2q(R):
    w = math.sqrt(max(0, 1 + R[0,0] + R[1,1] + R[2,2])) / 2
    x = math.copysign(math.sqrt(max(0, 1 + R[0,0] - R[1,1] - R[2,2])) / 2, R[2,1] - R[1,2])
    y = math.copysign(math.sqrt(max(0, 1 - R[0,0] + R[1,1] - R[2,2])) / 2, R[0,2] - R[2,0])
    z = math.copysign(math.sqrt(max(0, 1 - R[0,0] - R[1,1] + R[2,2])) / 2, R[1,0] - R[0,1])
    return x, y, z, w
def st(t):
    m = Time(); m.sec = int(t); m.nanosec = int((t - int(t)) * 1e9); return m
rclpy.init(); n = Node("smoke")
po = n.create_publisher(Odometry, "/go2/odom", SQ); pl = n.create_publisher(String, "/go2/odom/lidar_scan", 10)
got, stat = [], []
n.create_subscription(Odometry, "/go2/odom/fused", lambda m: got.append((m.header.stamp.sec + 1e-9*m.header.stamp.nanosec, m.pose.pose.position.x, m.pose.pose.position.y, 2*math.atan2(m.pose.pose.orientation.z, m.pose.pose.orientation.w), time.monotonic())), SQ)
n.create_subscription(String, "/go2/odom/fused/status", lambda m: stat.append(m.data), 10)
time.sleep(2.0)
for _ in range(20): rclpy.spin_once(n, timeout_sec=0.05)
lt, LT = Z["leg_t"], Z["leg_T"]; t0 = lt[0]; w0 = time.monotonic(); j = 0; sent = {}
for i in range(len(lt)):
    if lt[i] - t0 > dur: break
    while time.monotonic() - w0 < lt[i] - t0: rclpy.spin_once(n, timeout_sec=0.002)
    while j < len(lid) and lid[j]["t"] + 0.015 <= lt[i]:
        T = np.array(lid[j]["T"]); q = R2q(T[:3,:3])
        pl.publish(String(data=json.dumps(dict(t=lid[j]["t"], xyz=T[:3,3].tolist(), quat=list(q), epoch=lid[j]["epoch"], state=lid[j]["state"], ms=3.0)))); j += 1
    m = Odometry(); m.header.stamp = st(lt[i]); m.header.frame_id = "odom"; m.child_frame_id = "base_link"
    T = LT[i]; q = R2q(T[:3,:3])
    m.pose.pose.position.x, m.pose.pose.position.y, m.pose.pose.position.z = map(float, T[:3,3])
    m.pose.pose.orientation.x, m.pose.pose.orientation.y, m.pose.pose.orientation.z, m.pose.pose.orientation.w = q
    m.twist.twist.linear.x, m.twist.twist.linear.y = map(float, Z["leg_v"][i][:2]); m.twist.twist.angular.z = float(Z["leg_w"][i])
    po.publish(m); sent[round(lt[i], 6)] = time.monotonic()
for _ in range(40): rclpy.spin_once(n, timeout_sec=0.05)
G = np.array(got); ot, oY = Z["out_t"], Z["out_Y"]
k = np.searchsorted(ot, G[:, 0]); k = np.clip(k, 0, len(ot)-1)
d = np.hypot(G[:,1]-oY[k,0], G[:,2]-oY[k,1]); dy = np.degrees(np.abs((G[:,3]-oY[k,2]+np.pi)%(2*np.pi)-np.pi))
lat = [1e3*(g[4]-sent[round(g[0],6)]) for g in got if round(g[0],6) in sent]
print("sent %d odom, %d lidar; got %d fused (%.0f%%); |ROS - replay| max %.4f m %.3f deg; latency ms p50 %.2f p95 %.2f max %.2f" % (i, j, len(G), 100*len(G)/i, d.max(), dy.max(), np.median(lat), np.percentile(lat,95), max(lat)))
print("status:", stat[-1] if stat else None)
