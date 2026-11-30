#!/usr/bin/env python3
"""live_view_dog.py (chạy TRÊN CHÓ, cạnh bridge chế độ chỉ đọc) — cho laptop XEM TRỰC TIẾP robot "thấy" gì.

KHÔNG gửi lệnh chuyển động: tạo đúng khâu nhận thức đóng băng (RealRobotTools: bản đồ + BlobTracker v3, như C1)
rồi chỉ PHÁT để xem, bằng kiểu tin nhắn đi được giữa Foxy (chó) và Lyrical (laptop)
(Marker/vision_msgs không đi được — memory go2-foxy-lyrical-perception-traps):
    /realprep/people_viz  PointCloud2 (frame odom, 5 Hz): vòng tròn 0,3 m quanh mỗi "người" + vạch vận tốc 1,2 s
    /realprep/map_viz     OccupancyGrid (frame odom, 2 Hz): bản đồ sống robot tự vẽ (vật cản = 100, trống = 0)
    /realprep/scan_viz    PointCloud2 (frame odom, 5 Hz): điểm vật cản của lần quét mới nhất (thưa 1/2)
Dùng (trên chó, sau `READONLY=1 bash deploy/start_stack.sh`):
    cd ~/govoice_real && python3 deploy/live_view_dog.py [--cloud /go2/lidar/merged]
"""
import argparse, array, math, os, sys, time

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, ROOT)
C1 = "p3+geo-haz+gcv~t3~nl~cs:ppl=32;ppl_len=0.5"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--cloud", default="/go2/lidar/merged", help="/go2/lidar/merged (L1+OS1) hoac /go2/lidar/points (chi L1)")
    ap.add_argument("--odom", default="/go2/odom", help="/go2/odom hoac /go2/odom/fused (start_stack FUSED=1)")
    a = ap.parse_args()
    os.environ["GOVOICE_CONTROLLER"] = C1                      # tracker v3 ngay tu dau (khong lan vet v2)
    import numpy as np
    import robot_ros
    from robot_real import RealRobotTools
    real = dict(ns="go2", odom_topic=a.odom, cloud_topic=a.cloud, imu_topic="/go2/imu/data",
                base_height=0.32)
    r = RealRobotTools(cfg_real=real, sport=None, goto_speed=0.35, goto_turn=0.8, use_depth=False, shared_map=True)
    if a.cloud.endswith("merged"):
        r._lidar_tf = (np.eye(3), np.zeros(3))                # cloud gop da o base_link (xem real_trial.py)
    node = robot_ros.RosBus.get().node
    from rclpy.qos import QoSProfile, ReliabilityPolicy
    from sensor_msgs.msg import PointCloud2, PointField
    from nav_msgs.msg import OccupancyGrid
    qos = QoSProfile(depth=1, reliability=ReliabilityPolicy.BEST_EFFORT)
    pub_p = node.create_publisher(PointCloud2, "/realprep/people_viz", qos)
    pub_m = node.create_publisher(OccupancyGrid, "/realprep/map_viz", 1)
    pub_s = node.create_publisher(PointCloud2, "/realprep/scan_viz", qos)   # diem vat can cua lan quet moi nhat (nhe)
    ring = [(0.3 * math.cos(t), 0.3 * math.sin(t)) for t in np.linspace(0, 2 * math.pi, 24, endpoint=False)]
    print(f"[live_view] dang xem {a.cloud}; phat /realprep/people_viz (5 Hz), /realprep/map_viz (2 Hz). Ctrl+C de dung.")
    k, last = 0, 0.0
    while True:
        t0 = time.monotonic()
        pts = []
        try:
            for tr in r.tracker.movers():
                x, y = float(tr["p"][0]), float(tr["p"][1])
                vx, vy = float(tr["v"][0]), float(tr["v"][1])
                pts += [(x + dx, y + dy, 1.0) for dx, dy in ring]
                pts += [(x + vx * s, y + vy * s, 1.0) for s in np.linspace(0, 1.2, 10)]
        except Exception:                                     # noqa: BLE001
            pass
        msg = PointCloud2()
        msg.header.frame_id = "odom"
        msg.header.stamp = node.get_clock().now().to_msg()
        msg.height, msg.width = 1, len(pts)
        msg.fields = [PointField(name=n, offset=4 * i, datatype=PointField.FLOAT32, count=1) for i, n in enumerate("xyz")]
        msg.is_bigendian, msg.point_step, msg.is_dense = False, 12, True
        msg.row_step = 12 * len(pts)
        msg.data = array.array("B", np.asarray(pts, np.float32).tobytes() if pts else b"")
        pub_p.publish(msg)
        try:                                                  # lan quet moi nhat: diem vat can (frame robot) -> odom
            obs, pose = r.local_obs, getattr(r, "local_pose", None)
            if pose is not None and len(obs):
                px, py, yaw = pose
                c, s_ = math.cos(yaw), math.sin(yaw)
                o = np.asarray(obs, np.float32)[::2]
                w = np.stack([px + c * o[:, 0] - s_ * o[:, 1], py + s_ * o[:, 0] + c * o[:, 1], np.full(len(o), 0.3)], 1).astype(np.float32)
                sm = PointCloud2(); sm.header = msg.header; sm.fields = msg.fields
                sm.height, sm.width, sm.is_bigendian, sm.point_step, sm.is_dense = 1, len(w), False, 12, True
                sm.row_step = 12 * len(w); sm.data = array.array("B", w.tobytes())
                pub_s.publish(sm)
        except Exception:                                     # noqa: BLE001
            pass
        if k % 3 == 0 and r.odom is not None:                 # ban do 2 Hz, cat 16 x 16 m quanh robot
            g = r.grid
            occ = g.occupied() if hasattr(g, "occupied") else (g.ev >= g.thresh)
            seen = g.seen_t > -1e8
            x, y, _ = r.map_pose()
            half = int(8.0 / g.res)
            rc, cc = g.cell(x, y)
            r0, r1 = max(0, int(rc) - half), min(g.ny, int(rc) + half)
            c0, c1 = max(0, int(cc) - half), min(g.nx, int(cc) + half)
            sub = np.full((r1 - r0, c1 - c0), -1, np.int8)
            sub[seen[r0:r1, c0:c1]] = 0
            sub[occ[r0:r1, c0:c1]] = 100
            m = OccupancyGrid()
            m.header = msg.header
            m.info.resolution = float(g.res)
            m.info.width, m.info.height = c1 - c0, r1 - r0
            m.info.origin.position.x = g.x0 + c0 * g.res
            m.info.origin.position.y = g.y0 + r0 * g.res
            m.info.origin.orientation.w = 1.0
            m.data = array.array("b", sub.ravel().tolist())
            pub_m.publish(m)
        k += 1
        time.sleep(max(0.0, 0.2 - (time.monotonic() - t0)))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\n[live_view] dung")
