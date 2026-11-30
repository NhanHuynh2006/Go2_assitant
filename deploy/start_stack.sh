#!/bin/bash
# start_stack.sh (REALPREP) - CHAY TREN ORIN CUA CHO. Bat bridge (CO kep toc do) + cam bien cho deploy/real_trial.py.
#
#   VX=0.20 VY=0.15 WZ=0.40 DEPTH=0 bash deploy/start_stack.sh      # chay thu (shakedown)
#   VX=0.30 VY=0.15 WZ=0.50 DEPTH=0 bash deploy/start_stack.sh      # thi nghiem chinh (vy 0.15: sua doi #1 REAL_PREREG, 26/11)
#   LEVEL=3 DEPTH=0 bash deploy/start_stack.sh                       # nac toc do 3 (1.0 m/s; sua doi #3, 30/11)
#   FUSED=1 LEVEL=3 DEPTH=0 bash deploy/start_stack.sh               # + ket hop dinh vi LiDAR L1 + chan -> /go2/odom/fused (sua doi #4, DU THAO)
#                                                                    roi real_trial.py / dog_agent.py --odom /go2/odom/fused
#   bash deploy/start_stack.sh stop                                         # dung MOI tien trinh do script nay bat (theo PID)
#
# Gioi han CUNG: khong LEVEL thi tu choi VX > 0.35, VY > 0.30, WZ > 0.80 (REAL_PREREG §3); co LEVEL thi tran = nac (sua doi #3).
# Moi truong giong tools/scan_map_fused.sh cua repo ROS: ROS_DOMAIN_ID=1, Cyclone o ~/go2_bridge/cyclonedds_go2.xml.
set -u
# 30/11 (sua doi #3): LEVEL=0..7 dat san VX VY WZ theo nac toc do (trung bang SPEED_LEVELS trong deploy/real_trial.py)
if [ -n "${LEVEL:-}" ]; then
    case "$LEVEL" in
        0) VX=0.30; VY=0.15; WZ=0.50;; 1) VX=0.60; VY=0.30; WZ=1.00;; 2) VX=0.80; VY=0.40; WZ=1.20;;
        3) VX=1.00; VY=0.50; WZ=1.50;; 4) VX=1.50; VY=0.60; WZ=2.00;; 5) VX=2.00; VY=0.80; WZ=2.50;;
        6) VX=2.50; VY=1.00; WZ=3.00;; 7) VX=3.70; VY=1.00; WZ=4.00;;
        *) echo "LEVEL phai 0..7"; exit 2;;
    esac
    echo "nac toc do $LEVEL: VX=$VX VY=$VY WZ=$WZ  -> real_trial.py --speed-level $LEVEL"
fi
VX=${VX:-0.20}; VY=${VY:-0.15}; WZ=${WZ:-0.40}; MERGED=${MERGED:-0};   # 29/11: KHONG dung OS1 nua (nguoi dung) -> chi L1 /go2/lidar/points
 DEPTH=${DEPTH:-0}; READONLY=${READONLY:-0}; FUSED=${FUSED:-0}
# FUSED=1 (30/11, sua doi #4 du thao): deploy/loc_lidar_node.py (KISS-ICP, tien trinh rieng) + deploy/loc_fusion_node.py
#   -> /go2/odom/fused (60 Hz) + /go2/odom/fused/status. Mac dinh 0: bo dieu khien van dung /go2/odom.
# READONLY=1: bridge KHONG --allow-motion (ghi bag 10 phut, phien do dong hoc dyn/sysid_real.py)
PIDS=$HOME/realprep/pids; mkdir -p "$PIDS" "$HOME/realprep/logs"; LOG=$HOME/realprep/logs
set +u                                   # setup.bash cua ROS dung bien chua dat (29/11: set -u lam script chet ngay dong nay)
source /opt/ros/foxy/setup.bash
source ~/cyclonedds_ws/install/local_setup.bash 2>/dev/null || echo "CANH BAO: khong co cyclonedds_ws (Cyclone cua Foxy khong doc <Interfaces>)"
source ~/go2_ws/install/setup.bash 2>/dev/null || echo "CANH BAO: khong co ~/go2_ws (ouster_node / lidar_merge)"
set -u
export RMW_IMPLEMENTATION=rmw_cyclonedds_cpp ROS_DOMAIN_ID=${ROS_DOMAIN_ID:-1} PYTHONUNBUFFERED=1   # unbuffered cho ros2 topic hz | grep (29/11)
export CYCLONEDDS_URI=${CYCLONEDDS_URI:-file://$HOME/go2_bridge/cyclonedds_go2.xml}

stop_all() {
    for f in "$PIDS"/*.pid; do
        [ -f "$f" ] || continue
        p=$(cat "$f")
        # nhom tien trinh (setsid) -> TERM ca vo ros2 lan tien trinh con (memory: SIGINT khong dung ouster_node/lidar_merge)
        kill -TERM -- "-$p" 2>/dev/null || kill -TERM "$p" 2>/dev/null
        echo "TERM $(basename "$f" .pid) (pgid $p)"
        rm -f "$f"
    done
    sleep 2
    ps -o pid,args -C python3 | grep -E "go2_hardware_bridge|ouster_node|lidar_merge|realsense_node|caminfo_relay|loc_lidar_node|loc_fusion_node" || echo "khong con tien trinh nao"
}
if [ "${1:-}" == "stop" ]; then stop_all; exit 0; fi

# khong co LEVEL: tran cu 0.35/0.30/0.80; co LEVEL: tran = dung nac do (da thu trong fastsim, sua doi #3)
if [ -n "${LEVEL:-}" ]; then HX=$VX; HY=$VY; HW=$WZ; else HX=0.35; HY=0.30; HW=0.80; fi
awk -v a="$VX" -v b="$VY" -v c="$WZ" -v hx="$HX" -v hy="$HY" -v hw="$HW" 'BEGIN{exit !(a<=hx+1e-6 && b<=hy+1e-6 && c<=hw+1e-6 && a>0 && b>0 && c>0)}' \
    || { echo "TU CHOI: cap ($VX, $VY, $WZ) vuot ($HX, $HY, $HW)"; exit 2; }
if [ "$FUSED" == "1" ]; then     # kiem truoc khi bat bat cu thu gi
    python3 -c "import kiss_icp" 2>/dev/null || { echo "TU CHOI FUSED=1: khong co kiss_icp (pip3 install --user kiss-icp==1.3.0)"; exit 2; }
fi
n=$(ps -o args -C python3 | grep -c go2_hardware_bridge)
[ "$n" = 0 ] || { echo "DA CO $n bridge dang chay (ps -o pid,args -C python3 | grep bridge). Tat bang PID truoc."; exit 2; }
for x in go2_auto tour_driver; do pgrep -f "$x" >/dev/null && { echo "DANG CHAY $x: tat truoc (2 nguon lenh)"; exit 2; }; done

start() {   # ten lenh...
    local name=$1; shift
    setsid nohup "$@" > "$LOG/$name.log" 2>&1 < /dev/null &
    echo $! > "$PIDS/$name.pid"
    echo "  $name pid $(cat "$PIDS/$name.pid") -> $LOG/$name.log"
}
if [ "$READONLY" == "1" ]; then
    echo "[1] bridge CHI DOC (khong --allow-motion), L1 10 Hz"
    start bridge bash "$HOME/go2_bridge/start_hardware_bridge.sh" --lidar-rate 10
else
    echo "[1] bridge --allow-motion, kep |vx|<=$VX |vy|<=$VY |wz|<=$WZ, L1 10 Hz, StopMove sau 0.5 s khong lenh"
    start bridge bash "$HOME/go2_bridge/start_hardware_bridge.sh" --allow-motion --lidar-rate 10 \
          --max-vx "$VX" --max-vy "$VY" --max-wz "$WZ" --cmd-timeout 0.5 --min-battery 25 --max-tilt 20
fi
sleep 8
if [ "$MERGED" == "1" ]; then
    echo "[2] OS1 + lidar_merge -> /go2/lidar/merged (OS1 PHAI dung nguon rieng: memory go2-orin-freeze-and-ouster)"
    [ -f ~/go2_maps/ouster_extrinsic.txt ] || echo "  CANH BAO: chua hieu chinh gia OS1 (~/go2_maps/ouster_extrinsic.txt) -> lidar_merge chi gop L1"
    start ouster_node ros2 run go2_perception ouster_node
    start lidar_merge ros2 run go2_perception lidar_merge
    sleep 6
fi
if [ "$DEPTH" == "1" ]; then
    if ros2 pkg prefix realsense2_camera >/dev/null 2>&1; then
        echo "[3] realsense2_camera depth 640x480@15 -> /camera/camera/depth/image_rect_raw (+camera_info)  (29/11: cam cam qua USB 2.0, 424x240 khong co)"
        start realsense ros2 launch realsense2_camera rs_launch.py camera_namespace:=camera camera_name:=camera \
            depth_module.profile:=640x480x15 enable_color:=false enable_gyro:=false enable_accel:=false
    else
        echo "[3] khong co realsense2_camera -> go2_perception realsense_node + caminfo_relay"
        echo "    (real_trial.py --depth-topic /go2/camera/aligned_depth/image_raw)"
        start realsense_node ros2 run go2_perception realsense_node
        start caminfo_relay python3 "$(dirname "$0")/caminfo_relay.py"
    fi
    sleep 6
fi
if [ "$FUSED" == "1" ]; then
    [ "$MERGED" == "1" ] && echo "  CANH BAO: loc_lidar_node dung /go2/lidar/points (L1 he cam bien), khong dung /go2/lidar/merged"
    echo "[2b] ket hop dinh vi: loc_lidar_node (KISS-ICP, OPENBLAS 1 luong, 2 luong ICP) + loc_fusion_node -> /go2/odom/fused"
    start loc_lidar env OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1 python3 "$(dirname "$0")/loc_lidar_node.py" --cloud-topic /go2/lidar/points --threads 2
    start loc_fusion env OPENBLAS_NUM_THREADS=1 python3 "$(dirname "$0")/loc_fusion_node.py"
    sleep 4
fi
if [ "${VIEW:-1}" == "1" ]; then
    echo "[4] xem tren laptop: viz_relay (cloud nhe 2 Hz) + live_view_dog (nguoi + ban do, KHONG chuyen dong)"
    start viz_relay ros2 run go2_perception viz_relay
    start live_view python3 "$(dirname "$0")/live_view_dog.py" --odom "$( [ "$FUSED" == "1" ] && echo /go2/odom/fused || echo /go2/odom )" --cloud "$( [ "$MERGED" == "1" ] && echo /go2/lidar/merged || echo /go2/lidar/points )"
    sleep 3
fi
echo "--- kiem tan so (moi cai ~5 s)"
for t in /go2/odom /go2/imu/data /go2/lidar/points $( [ "$MERGED" == "1" ] && echo /go2/lidar/merged ) $( [ "$FUSED" == "1" ] && echo /go2/odom/fused /go2/odom/lidar_scan ); do
    printf "%-28s" "$t"; timeout 6 ros2 topic hz "$t" 2>/dev/null | grep -m1 "average rate" || echo "KHONG CO DU LIEU"
done
timeout 4 ros2 topic echo --once /go2/status 2>/dev/null | head -3
if [ "$FUSED" == "1" ]; then
    echo "--- trang thai ket hop (lidar_ok phai true, fallback_active false sau ~3 s):"
    timeout 4 ros2 topic echo --once /go2/odom/fused/status 2>/dev/null | head -2
    echo "    bo dieu khien: real_trial.py / dog_agent.py --odom /go2/odom/fused"
fi
echo "Xong. Dung: bash deploy/start_stack.sh stop"
