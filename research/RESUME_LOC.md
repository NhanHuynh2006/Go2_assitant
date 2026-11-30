# RESUME_LOC — kết hợp cảm biến định vị trực tuyến (agent LOC, cập nhật 30/11/2026 ~19:50)

Trạng thái: **phần offline đã xong.** Còn lại là kiểm tra trên robot (coordinator thực hiện, REPORT_REALPREP §12.6). Mặc định của bộ điều khiển vẫn là `/go2/odom` cho tới khi sửa đổi #4 được kích hoạt.

## 1. Đã làm
- **Bộ lọc viết lại** (`deploy/loc_core.py`, lớp `FusionFilter`):
  - Tư thế mang = tư thế LiDAR mới nhất được chấp nhận ⊕ số gia chân từ thời điểm quét đó. Đầu ra = tư thế mang + độ lệch c; c suy giảm với τ = 1,0 s, có giới hạn tốc độ.
  - Chỉ neo lại khi frontend đổi epoch (`DIVERGE_AFTER = None`). Cổng bước nhảy nới theo thời gian, chỉ bỏ qua lần quét.
  - Chốt nghiêng 20° ở bộ lọc và ở `LidarFrontend`.
  - Sửa `observability()`: trả về 0 thay cho NaN khi không có lân cận phẳng.
- **Cửa sổ quét đóng băng 0,75 s**, không giới hạn chuyển động: `SCAN_*` trong `loc_core.py`, `WINDOW` ở đầu `loc_lidar_node.py`.
- **Nguyên nhân lỗi cũ:**
  - Robot thực hiện động tác đặc biệt, thân chúc 80–85° trong 25 s; hướng phẳng không xác định ở góc đó.
  - KISS đặt lại bản đồ khi dùng cửa sổ 1 s.
  - Neo lại khi phần dư lớn trong cùng một epoch.
- **Kết quả:**
  - Vòng kín, 8 điểm kiểm: 0,014 m / 0,18° (lớn nhất 0,040 m / 0,49°). KISS 0,5 s cho 0,013 m / 0,12°; chân 0,376 m / 6,44°.
  - Bảy bản ghi ngắn: 0,017 m / 0,33°, không thụt lùi.
  - Phép thử áp lực (hướng chân sai 5 %): bộ lọc mới 0,014 m / 0,16°, bộ lọc cũ 0,395 m / 10,1°.
  - Thử khói ROS Lyrical đạt. `loc_replay --check` đạt. py38check đạt.
- **Văn bản:**
  - REPORT_REALPREP §12.
  - Sửa đổi #4 (dự thảo) ở cuối `audit/REAL_PREREG.md`.
  - 3 dòng LOC trong `research/LOG.csv`.

## 2. Việc còn lại
1. Coordinator chạy `bash deploy/make_bundle.sh` (các tệp `loc_*` đã đổi), rồi làm theo quy trình REPORT_REALPREP §12.6 trên robot. Quy trình gồm bước 4b, `READONLY=1 FUSED=1`, vòng kín bằng remote, và thử dừng tiến trình LiDAR.
2. Điền số liệu trên robot vào sửa đổi #4. Ghi "kích hoạt" hoặc "không kích hoạt" vào §9 trước lượt 1.
3. (Tuỳ chọn) Phát lại offline bản ghi vòng mới: `python3 deploy/loc_replay.py ~/sysid/loop_fused_*.npz --checkpoints`.

## 3. Cách đánh giá nhanh (laptop)
- **Venv:** `~/.venvs/loc_kiss` (Python 3.10, kiss-icp 1.3.0).
- **Lưu đệm frontend cho một cấu hình:** `dyn/results/loc_20261130/fecache.py FILE.npz OUT.pkl '{"window":0.75,"fe_kw":{"threads":1}}'`. Bộ đệm nằm trong `cache/`, không vào git. Mất khoảng 3–4 phút cho vòng kín, khoảng 3 phút cho 7 bản ghi × 6 biến thể (`cache_short.py`).
- **Phát lại riêng bộ lọc:**
  - Vòng kín: `filtrep.py loop_sdk.npz cache/loop_w075f.pkl '{"ten":{kwargs}}' --cp [--drop a,b] [--legyaw 1.05] [--orig file]`, mất khoảng 2,5 phút.
  - Bản ghi ngắn: `evalshort.py FILE w075t`, sau đó tóm tắt bằng `sumshort.py`.
- **Đặt biến môi trường OPENBLAS/OMP = 1 trước khi import numpy.** Nếu không, mỗi tiến trình chiếm 16 luồng.
- **Con quay:** cột 16 của sport là cùng một IMU với hướng của chân. Phát lại với `--yaw gyro` phân kỳ; không dùng.
