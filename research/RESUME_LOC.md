# RESUME_LOC — kết hợp cảm biến định vị trực tuyến (agent LOC, dừng giữa chừng 30/11/2026 ~16:45)

Trạng thái: **đang làm dở**. Chưa viết §12 trong `research/REPORT_REALPREP.md`, chưa viết sửa đổi #4 trong `audit/REAL_PREREG.md`, chưa thêm dòng `research/LOG.csv`. Mặc định của bộ điều khiển vẫn là `/go2/odom`.

## 1. Quyết định kiến trúc (tạm thời) và bằng chứng
- **Chính: (a) ghép lỏng (loosely coupled).** KISS-ICP trên L1 với tiên nghiệm là số gia odometry chân, chạy trong tiến trình riêng. Bộ lọc bù đưa hiệu chỉnh LiDAR vào từ từ (τ = 1,5 s, giới hạn tốc độ hiệu chỉnh), nên tư thế không nhảy.
- **Dự phòng:** khi LiDAR cũ hơn 1 s, hoặc phân kỳ, hoặc chưa neo, bộ lọc chỉ cộng số gia odometry chân. Tư thế vẫn liên tục và trạng thái báo `fallback_active`. Muốn bỏ hẳn kết hợp thì dùng `--odom /go2/odom`.
- **Loại (b) Point-LIO:** IMU của L1 không phát dữ liệu (coordinator, 15:55), nên sẽ phải dùng IMU thân 20 Hz cùng ngoại tham số. Phải dựng lại cho Foxy, bản cài trên robot hỏng, và không kiểm offline được.
- **Loại (c) uslam:** các chủ đề `/uslam/*` và `/lio_sam_ros2/*` không phát.
- **Phát hiện chính:**
  1. **Gom 0,25 s của L1 không dùng được.** Mỗi lần quét như vậy chỉ là một lát thưa của mẫu quét. KISS nhảy 0,1–0,36 m khi robot đứng yên (s1_test). Sửa bằng **cửa sổ trượt 1 s**, tức gói của 1 s cuối, bù chuyển động bằng chân, đăng ký mỗi 0,25 s.
  2. **Kiểm tra quan sát được (observability).** Thông tin pháp tuyến tường ngang `info_xy` ≥ 15, `info_yaw` ≥ 10. Lần quét yếu thì lấy bước từ chân. Ở vùng thoáng giả lập (chỉ giữ điểm ≤ 3 m), sai số rơi về bằng chân thay vì 0,12 m / 7,9°.
  3. **ZUPT gây hại** (mất tới 7,6° hướng). Mặc định tắt. Lực bàn chân trong mọi tệp npz đều bằng 0.
- **7 bản ghi sysid ngắn** (s1_fit, s1_test, s2_db, s2_fit, s2_test, s3_fit, s3_test). Tham chiếu khép kín độc lập, L1 10 Hz:
  - Kết hợp: 0,015 m / 0,34° (lớn nhất 0,030 m / 0,81°). Chân ×1,19: 0,040 m / 0,60° (lớn nhất 0,079 m / 0,92°).
  - Nhiễu vận tốc bằng chân (tỉ số 1,00). Bước nhảy thêm lớn nhất 0,8 mm mỗi chu kỳ 60 Hz.
  - Mất LiDAR 15 s: 0,017 m. Nhật ký: `dyn/results/loc_20261130/r4_*.log`.
- **Bản ghi vòng `loop_sdk.npz`** (473 s, ~120 m, tới 3,3 m/s và 2,5 rad/s):
  - Bộ ghi đứng ~3 s mỗi ~30 s, rồi nhận dồn một loạt. `loc_replay.load` đã sửa bằng cách lấy tem thời gian của odom.
  - Robot nằm trong các khoảng 0–77 s, 113–209 s và 322–373 s.
  - Có 8 điểm kiểm (checkpoint) tham chiếu tin cậy: robot đứng yên hoặc nằm gần mốc, đăng ký trực tiếp với bản đồ 20 s lúc đầu.
  - Chân sai trung bình 0,376 m / 6,4° (lớn nhất 0,605 m / 8,7°). **KISS thô với cửa sổ 0,5 s chỉ sai 0,016 m / 0,12°** (lớn nhất 0,038 m / 0,25°).
  - **Bộ lọc là khâu yếu:** cửa sổ 1 s cho 0,044 m / 1,9° (lớn nhất 4,6°). Cửa sổ giới hạn chuyển động 0,5 m / 0,5 rad cho 0,040 m / 0,45° (lớn nhất 1,5°).
  - Nguyên nhân: khi quay nhanh, sai số hướng của chân tăng nhanh hơn giới hạn 3°/s. Phần dư vượt cổng 12°, và việc neo lại khoá sai số đó vào.
  - Đã thử cổng đổi mới (innovation gate) cùng giới hạn hướng theo tốc độ quay. Kết quả **tệ hơn** (ngoại lai 27–46°) nên **đã hoàn nguyên**. Nhật ký: `dyn/results/loc_20261130/loop_*.log` (`f_*` = bản đã hoàn nguyên).

## 2. Đã làm và đã kiểm
- `deploy/loc_core.py` (mới, không ROS): `LegHistory`, `ScanBuilder` (cửa sổ trượt, tuỳ chọn giới hạn chuyển động), `observability`, `LidarFrontend` (KISS-ICP 1.3), `ScaleEstimator`, `FusionFilter`.
- `deploy/loc_lidar_node.py` (mới, tiến trình 1): mặc định cửa sổ 1 s, giới hạn chuyển động 0,5 m / 0,5 rad. Bộ phân tích PointCloud2 đã kiểm. Node chưa chạy được trên laptop vì không dựng được kiss-icp cho Python 3.14.
- `deploy/loc_fusion_node.py` (mới, tiến trình 2): đã chạy thử khói (smoke test) trên ROS Lyrical. 100 % thông điệp tới đích, khớp bản phát lại trong 0,2 mm / 0,12°, độ trễ 1,0 ms p50.
- `deploy/loc_replay.py` (mới): phát lại npz, tham chiếu khép kín, điểm kiểm `--checkpoints`, tự kiểm `--check` (đạt).
- Đã sửa:
  - `deploy/real_trial.py`, `deploy/dog_agent.py`: thêm `--odom /go2/odom|/go2/odom/fused`, mặc định `/go2/odom`. real_trial ghi thêm các chủ đề fused vào bag và ghi `sessions.log`.
  - `deploy/live_view_dog.py`: thêm `--odom`.
  - `deploy/start_stack.sh`: thêm `FUSED=1` (kiểm kiss_icp trước, ghi PID, `stop` dừng được).
  - `deploy/make_bundle.sh`: thêm 4 tệp mới.
  - `deploy/verify_on_dog.sh`: chạy py38check và `loc_replay --check` trên `~/sysid/*.npz`.
  - Bản gốc trước khi sửa: thư mục scratchpad của phiên (có thể bị xoá); xem thay đổi bằng `git diff deploy/`.
- py38check đạt trên mọi tệp mới và tệp đã sửa.
- Venv mới (ngoài repo):
  - `~/.venvs/loc_kiss`: Python 3.10, numpy 1.24.4, scipy 1.10.1, kiss-icp 1.3.0. Dùng để phát lại.
  - `~/.venvs/loc_kiss314`: thử dựng kiss-icp thất bại, có thể xoá.
- Kịch bản và nhật ký đánh giá: `dyn/results/loc_20261130/` (`loopcp.py`, `sweep2.py`, `yawdiag.py`, `smoke_pub.py`, `export.py`, các `*.log`).

## 3. Việc tiếp theo (theo thứ tự)
1. **Sửa bộ lọc khi quay nhanh** trên `loop_sdk.npz`. Hướng đề xuất:
   - Không neo lại khi phần dư lớn mà frontend vẫn báo `ok` liên tục; chỉ neo lại khi frontend đổi epoch.
   - Hoặc tách hiệu chỉnh hướng có giới hạn riêng.
   - Chẩn đoán bằng `dyn/results/loc_20261130/yawdiag.py` (in độ lệch hướng giữa fused và chân theo thời gian, cùng trạng thái frontend).
   - Tiêu chí: trên 8 điểm kiểm, fused không kém KISS cửa sổ 0,5 s quá 0,05 m / 1°.
   - Lệnh: `cd ~/Documents/Go2_assitant && ~/.venvs/loc_kiss/bin/python dyn/results/loc_20261130/loopcp.py '{"fe_kw":{"threads":1},"max_motion_m":0.5,"max_motion_rad":0.5}'` (~2–4 phút).
2. Sau khi sửa, chạy lại 7 bản ghi ngắn bằng `dyn/results/loc_20261130/sweep2.py`, theo mẫu `run4.sh` trong REPORT (biến thể w1, mm, dropout, r3, r5) để kiểm không thụt lùi.
3. Chốt cấu hình (cửa sổ, giới hạn chuyển động, τ) và ghi vào hằng số đầu `deploy/loc_lidar_node.py` và `FusionFilter`.
4. Viết §12 trong `research/REPORT_REALPREP.md`, sửa đổi #4 (ghi "dự thảo, chờ số liệu trên robot") trong `audit/REAL_PREREG.md`, và các dòng `research/LOG.csv`.
5. Trên robot (coordinator làm): `bash deploy/verify_on_dog.sh` (bước 4b cho thời gian KISS trên Orin), rồi `FUSED=1 LEVEL=… bash deploy/start_stack.sh`, rồi `real_trial.py --odom /go2/odom/fused`.

## 4. Lưu ý
- Thời gian KISS trên laptop với cửa sổ 1 s: 2–4 ms khi máy rảnh, 20–30 ms khi có tải song song. Chỉ dùng số đo trên Orin.
- Bản phát lại hiện dùng độ trễ cố định 60 ms cho kết quả LiDAR, nên có tính tất định. KISS dùng 2 luồng có thể làm kết quả lệch nhẹ.
- Chưa cam kết hay đẩy gì lên git.
