#!/bin/bash
# live_view_laptop.sh — CHẠY TRÊN LAPTOP: xem trực tiếp chó thật trong RViz (digital twin + người robot đang theo dõi
# + bản đồ sống + lần quét LiDAR). Chỉ XEM, không gửi lệnh nào cho chó.
# Trên chó phải đang chạy: bash deploy/start_stack.sh (READONLY=1 hoặc thật) — nó bật luôn live_view_dog.py.
#   bash deploy/live_view_laptop.sh [ip_cho]        (mặc định 10.118.143.245, Wi-Fi NhanHuynh)
IP=${1:-10.118.143.245}
source /opt/ros/lyrical/setup.bash
source ~/ros2_ws/install/setup.bash
unset RMW_IMPLEMENTATION ROS_AUTOMATIC_DISCOVERY_RANGE ROS_LOCALHOST_ONLY   # Fast DDS + profile cua twin (Cyclone 0.10 tren chó chet vi XTypes)
export ROS_DOMAIN_ID=1
export FASTDDS_DEFAULT_PROFILES_FILE=$(ros2 pkg prefix go2_bringup)/share/go2_bringup/config/fastdds_go2.xml
[ "$(iw dev wlo1 get power_save 2>/dev/null | awk '{print $NF}')" = "on" ] && \
    echo "CANH BAO: Wi-Fi laptop dang tiet kiem dien -> giat/tre. Tat: sudo iw dev wlo1 set power_save off"
ping -c1 -W2 "$IP" >/dev/null || { echo "Khong ping duoc chó $IP (cung Wi-Fi NhanHuynh chua?)"; exit 1; }
HERE=$(cd "$(dirname "$0")" && pwd)
ros2 launch go2_bringup twin.launch.py odom_topic:=/go2/odom robot_ip:="$IP" rviz:=false scene_graph:=false &
L=$!
trap 'kill $L 2>/dev/null' EXIT
sleep 3
rviz2 -d "$HERE/twin_realprep.rviz"
