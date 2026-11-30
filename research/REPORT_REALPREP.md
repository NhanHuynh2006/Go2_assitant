# REPORT_REALPREP — chuẩn bị thí nghiệm robot thực, offline (agent REALPREP, 25/11/2026)

> Coordinator lưu từ báo cáo bàn giao: harness chặn agent ghi .md, và người dùng đã cho phép lưu báo cáo của agent.
>
> **Coordinator đã kiểm lại (25/11 00:40):**
> - Gói `dist/govoice_real_20261125.tar.gz` có sha 6bf5b5ac…. Giải nén vào scratchpad rồi chạy `sha256sum -c deploy/MANIFEST.sha256` từ gốc gói: OK (32 file). MANIFEST trong repo: OK.
> - SHA256SUMS_TEST, SHA256SUMS_ISAAC và SHA256SUMS_ISAAC_TEST: OK.
> - `deploy/real_trial.py` không khởi tạo SportClient trong tiến trình. Chuyển động chỉ đi qua /go2/cmd_vel → go2_hardware_bridge, có kẹp tốc độ.
> - REAL_PREREG.md sha 6bf81188…, REAL_SCHEDULE.csv sha cea711d1….
>
> **Quyết định của coordinator:** giữ `~cs` BẬT cho cả C1 và B1 trên robot thực, như REAL_PREREG đề xuất. Lý do là an toàn phần cứng: ở Isaac, tỉ lệ ngã từ 6/200 xuống 0/200. Quyết định này có trước lượt 1.
>
> **Vi phạm nhỏ, agent tự khai:** vài lần chạy ngắn bị ghim vào nhân 10–11, trùng vùng nhân của Isaac. Isaac chỉ chiếm GPU và nhân 10–15 ở nice 19, nên kết quả từng lượt không đổi; chỉ có thông lượng bị ảnh hưởng. guard.log không có lần tạm dừng nào.

## Điều kiện
- Không chạm robot, không đụng mạng 192.168.123.x, không sudo.
- Không sửa file đóng băng; sha khớp đầu và cuối phiên.
- Tối đa 2 nhân, nice 19, OPENBLAS 1 luồng.
- File mới: `deploy/` (12 file + MANIFEST), `audit/REAL_PREREG.md`, `audit/REAL_SCHEDULE.csv`, `audit/real_power.py`, `CHECKLIST_ROBOT_THUC.md`, `results/REALPREP/`, `dist/govoice_real_20261125.tar.gz`.
- Có 7 dòng REALPREP trong LOG.csv.

## §1 Phát lại bản ghi thật qua nhận thức đóng băng (`deploy/replay_perception.py`)

**Cách chạy**
- Gọi đúng `RealRobotTools._on_imu` và `_on_cloud` đã băm, rồi đưa qua BlobTracker v3. C1 và B1 dùng chung khâu này.
- Đối tượng được tạo qua `object.__new__`, nên không cần ROS.
- Đồng hồ lấy theo thời gian của bản ghi.

**Sự thật độc lập**
- Quỹ đạo lấy từ SLAM `~/go2_maps/*.tum`, cộng một lưới "bền vững" 0,2 m.
- Phân loại vết:
  - **ma:** trung vị độ bền ≥ 0,30;
  - **thật:** đi ≥ 1 m, độ bền < 0,25, đỉnh cụm 1,2–2,1 m;
  - mọi vết khác: **không rõ**.

| bản ghi | cảm biến | số nhịp | % nhịp có vết | % nhịp có ma (chặt / tính cả không rõ) | ma nửa trước, < 4 m | số vết ma / không rõ / thật | ma > 2 s | CPU TB / p95 (ms) |
|---|---|---|---|---|---|---|---|---|
| lab2_175037 | gộp | 982 | 50,6 | 29,2 / 33,1 | 7,4 / 16,0 | 54 / 32 / 20 | 15 | 5,0 / 10,2 (Py3.8 6,8 / 13,9) |
| yard_104758 | gộp | 844 | 35,8 | 24,3 / 30,6 | 10,4 / 16,7 | 38 / 15 / 5 | 10 | 3,9 / 8,1 |
| lab_slim | chỉ L1, 10 Hz | 693 | 5,6 | 0 / 3,6 | 0 / 3,3 | 0 / 9 / 1 | 0 | 1,1 / 2,3 |

**Về ma**
- Tỉ lệ nhịp có ma ở thực tế gần Gazebo S4 (~30 %) và cao hơn hẳn fastsim (7–10 %).
- Ma nằm chủ yếu phía sau robot, góc trung vị 159–163°, nơi người điều khiển đi theo.
- Mỗi vết ma sống 0,9–1,2 s (trung vị), dài nhất 5,9–8,2 s.

**Về người thật**
- Người thật duy nhất trong các bản ghi là người điều khiển, ở góc 168°, cách khoảng 3 m.
- Tracker xác nhận người này sau 0,42 / 0,41 s (độ trễ bên trong tracker).
- **Không bản ghi nào có người cắt ngang hoặc đi đối đầu.**

**Chỉ dùng L1**
- 54 % điểm rơi vào thân robot, r95 chỉ 3,6 m, phía sau bị mù.
- Vì vậy đăng ký trước chọn cloud gộp.

**Bản ghi khác**
- lab2_174920 hỏng.
- lab2_174958 (16 s) có 71 % nhịp có vết, chưa giải thích được.

**Chưa chắc:** tiêu chí phân loại là heuristic, chưa kiểm bằng video; lưới bền vững bỏ qua che khuất.

**Cần làm:** ghi 10 phút có người trong ngày chạy robot (CHECKLIST bước 4–5), rồi phát lại trên Orin.

## §2 Thời gian một bước điều khiển (fastsim go2, 8 thế giới DEV)

| | Py3.14 Python | Py3.14 fast.so | Py3.8 Python |
|---|---|---|---|
| C1 p50 / p95 (ms) | 15,3 / 20,0 | 10,6 / 14,5 | 12,7 / 15,5 |
| B1 p50 / p95 (ms) | 14,8 / 17,9 | 10,9 / 14,4 | 11,7 / 13,7 |

- fast.so cho kết quả trùng bit với bản Python.
- Ước tính Orin chậm hơn 3–5 lần.
- Ngưỡng chọn đã đăng ký trước ở DEPLOY §6: 60 / 90 ms.
- fast.so phải build lại trên robot.

## §3 Gói triển khai và các lỗi tìm được offline

**Thành phần:** DEPLOY.md, make_bundle.sh, verify_on_dog.sh, start_stack.sh (có chế độ READONLY), real_trial.py, estop.sh, caminfo_relay.py, py38check.py.

**Kẹp tốc độ ở bridge**
- Chạy thử: 0,2.
- Chạy chính: 0,30 / 0,25 / 0,50.
- Từ chối giá trị lớn hơn 0,35 / 0,30 / 0,80.

**Runner tự bắt:** giành remote, nghiêng, quá tốc, ra ngoài hàng rào, mất nhận thức, hết giờ. Runner làm mù cấu hình (không lộ C1 hay B1).

**Kiểm khói với robot giả lập:** 2 lượt tới đích (lệch 0,17 / 0,14 m), bắt đúng việc giành remote.

**Lỗi tìm được**
- (a) Tracker v2→v3: bộ điều khiển mặc định "mppi" tạo vết kiểu v2. Với `~t3`, mỗi lần quét ném `KeyError('x')` và bản đồ đứng im, nhưng lượt vẫn ghi "tới đích", nên trên robot lỗi sẽ không ai thấy. Runner đã xử lý.
- (b) Cloud gộp đã ở base_link, nhưng khi không có TF thì code rơi về R_BASE_LIDAR của L1 và xoay sai. Runner đã xử lý.
- (c) `start_real.sh` / `eval_real.py` không dùng được cho thí nghiệm: không đặt ROS_DOMAIN_ID, cấu hình Cyclone nằm ở /tmp, SportClient chạy cùng tiến trình.
- (d) `~cs`: sau phanh cuối, vy còn tối đa 0,15 m/s trong 1 nhịp. File đóng băng nên không sửa.
- (e) D435i không có camera_info cho depth. Đã thêm caminfo_relay.py.
- (f) Foxy: TransformListener nghe cả /tf và chiếm GIL.

**Chưa kiểm được:** gcc aarch64, rclpy trên Foxy, Cyclone, CPU Orin, tần số /go2/status.

## §4 So Python 3.8 với 3.14
- Nhận thức trùng bit.
- Quỹ đạo khác bit: 0/43 lượt cùng thời gian.
- Tỉ lệ tới đích:
  - C1: 21 vs 20 (p 1,0);
  - B1: 19 vs 15 (p 0,29).
- Chạy dừng giữa chừng; có thể chạy tiếp từ chỗ dừng.

## §5 Đăng ký trước cho robot thực (`audit/REAL_PREREG.md`)

**Thiết kế**
- 5 kịch bản S1–S5, mỗi kịch bản 20 cặp, tổng 200 lượt.
- Thứ tự trong mỗi cặp ngẫu nhiên, cân bằng 10/10.
- Lịch chạy: REAL_SCHEDULE.csv.

**Thành công** khi tới đích và không có: chạm, giành remote, dừng khẩn, ngã, quá 90 s.

**Kiểm định**
- Phép chính: McNemar chính xác trên S2–S4 (60 cặp).
- 3 phép phụ, hiệu chỉnh Holm.
- Quy tắc dừng: R1–R8.
- Mục §9 khoá trong ngày chạy.

**Lực thống kê**

| số cặp | hồ sơ go2_base | go2_helb | Isaac v3 |
|---|---|---|---|
| 60 | 0,13 | 0,02 | 0,49 |
| 100 | 0,25 | 0,04 | 0,75 |
| 200 | 0,51 | 0,08 | 0,98 |

Lực thấp, nên phần robot thực trong bài là **kiểm chứng khả thi** (an toàn, chạy được thời gian thực, tỉ lệ ma thật). Không được nói là "thắng có ý nghĩa thống kê". Câu chữ được phép dùng đã viết sẵn trong REAL_PREREG.

## §6 Đề nghị (chưa áp dụng vì file đã đóng băng; để cho bài sau)
- cmd_shaper: cho lệnh phanh đi qua.
- Đặt tracker.mode theo controller ngay từ đầu.
- `_lidar_to_base` nhận frame `base_link`.
- Ghi chú `start_real.sh` là bản cũ.
- Đưa tỉ lệ ma thật vào phần hạn chế của bài.

## §7 Giấy phép
Venv thử (uv, trong scratchpad): CPython 3.8.20 (PSF), numpy 1.24.4 (BSD-3), scipy 1.10.1 (BSD-3), PyYAML 6.0.3 (MIT). Không phân phối lại.

## Danh mục: CHECKLIST_ROBOT_THUC.md
1 trang, gộp phiên đo động học và bản ghi 10 phút. Ước khoảng 2 buổi:
- buổi A: bước 1–9, S1, S2;
- buổi B: S3–S5.

## §4b Python 3.8 so với 3.14: đã chạy đủ (coordinator, 25/11 16:20)

Chạy tiếp lần dở trước, đủ 101 thế giới có người (DEV seed 0–149, go2) × 2 cấu hình = 202 cặp lượt.

**Kết quả:** chạy được trên Python 3.8, và tỉ lệ thành công không khác với 3.14.
- **Quỹ đạo khác từng bit:** chỉ 3/202 lượt có cùng thời gian. Nguyên nhân là phép tính số thực khác nhau giữa numpy 1.24 và numpy 2.x. Đây là hỗn loạn số học, không có hướng lệch.
- **Tỉ lệ thành công:**

  | Cấu hình | Py3.8 | Py3.14 | Bất đồng (chỉ 3.8 / chỉ 3.14 thành công) | p |
  |---|---|---|---|---|
  | C1 | 92/101 | 94/101 | 5/7 | 0,77 |
  | B1 | 83/101 | 82/101 | 11/10 | 1,0 |

- **Chênh C1−B1:** +9 lượt trên Py3.8, +12 lượt trên Py3.14.

**Dùng trên robot thực:** chạy được trên Python 3.8 của robot. Chênh lệch từng lượt chỉ là nhiễu số học, nên không cần tái lập từng bit.

## §8 Ghi trong ngày 29/11 (bước 4 CHECKLIST): chỉ có L1, 1 người đi bộ, robot đứng yên (coordinator)

**Dữ liệu ghi:** bag `~/realprep/people10_20261129_170043`, dài 216 s.
- Topic: L1 7,7 Hz, odom, imu, khớp, camera (ảnh độ sâu + ảnh màu nén), tf.
- Không có OS1, nên phát lại chỉ bằng `/go2/lidar/points`.
- Lệnh phát lại: `replay_perception.py --tum odom`. Kết quả ở results/REALPREP/dog_20261129/replay10/.

**Kết quả phát lại** (183 vết được xác nhận):

| Nhóm vết | Số vết | Đặc điểm |
|---|---|---|
| Đi được ≥ 1 m (người thật đang đi) | 34 | v trung vị 1,04 m/s; xác nhận sau 0,26 s kể từ lúc tracker thấy lần đầu; khoảng cách lúc xác nhận trung vị **1,6 m**; tồn tại trung vị **1,3 s** (dài nhất 4,7 s) |
| Đi < 0,3 m | 68 | độ bền tĩnh trung vị 0,01, nghĩa là KHÔNG nằm trên vật tĩnh; tồn tại 0,3 s; cách 1–2 m; góc −80…−20° |
| Đi 0,3–1 m | 81 | — |

**Đọc kết quả:**
- **Không có ma trên vật tĩnh.** Bộ phân loại tìm thấy 0 vết ma; vết ngắn có độ bền tĩnh ≈ 0. Gần như mọi vết ngắn là mảnh vỡ của chính người đi bộ: vết bị đứt rồi sinh lại mỗi 1–2 s.
- **Người được thấy muộn và vết bị đứt quãng.** L1 gắn thấp chỉ quét trúng chân (đỉnh cụm điểm khoảng 0,3 m), và tầm nhìn ngắn: xác nhận ở khoảng 1,6 m. Với robot 0,3 m/s và người 1 m/s đi đối đầu, từ lúc xác nhận tới lúc chạm chỉ còn khoảng 1,2 s.
- **Cột "người thật" trong summary.json bằng 0 là do bộ phân loại**, không phải do không thấy người. Tiêu chí người thật đòi đỉnh cụm 1,2–2,1 m, điều kiện chỉ đạt được khi có OS1. Với chỉ L1, mọi vết đều bị xếp "unsure".
- **CPU trên Orin đủ dư:** mỗi lần quét trung bình 3,3 ms (p95 8,7 ms); tracker trung bình 5,8 ms (p95 9,3 ms).

**Đề xuất cho thí nghiệm chính (§9: cloud):**
- **Dùng OS1 với lidar_merge** nếu có thể. Cần nguồn riêng cho OS1 và hiệu chỉnh `~/go2_maps/ouster_extrinsic.txt`.
- Nếu chỉ có L1: ghi rõ trong bài là người được thấy ở khoảng 1,6 m. Hệ quả dự kiến là cả C1 lẫn B1 đều có tỉ lệ thành công thấp hơn fastsim, nhưng so sánh giữa hai cấu hình vẫn công bằng vì dùng chung nhận thức.

## §9 Đo động học giai đoạn 1 trên robot thực (29/11, người dùng cầm remote; coordinator)
- **Dữ liệu:** `dyn/real_20261129/` (gitignore, 100 + 93 + 94 MB).
  - A = `s1_fit.npz`: 53 đoạn, không bỏ đoạn nào, trôi 0,44 m.
  - B = `s1_test.npz`: 31 đoạn ngẫu nhiên.
  - C = `tape_02.npz`: 0,2 m/s trong 3 s. File bị cắt khi chép vì robot tắt sớm; `tape_02_rec.npz` khôi phục đủ lệnh/odom/sport, chỉ mất mây L1.
- **Giới hạn giai đoạn 1:** 0,20 / 0,15 / 0,40 (vx / vy / wz). Thang odom 1,215 (REPORT_DYN), người dùng chưa đo thước.
- **Mô hình tuyến tính (`dyn/fit_real.py`) chọn M1:** gain x 0,42 [0,33–0,51], y 0,20 (chạm biên), wz 0,38. Test RMSE 0,030 / 0,015 / 0,038. Con số này **không phải gain thật**: nó trộn một vùng chết lớn với gain gần 1.
- **Vận tốc ổn định theo từng đoạn lệnh hằng** (`dyn/deadband_real.py`, 35 đoạn ≥ 1 s, nửa sau mỗi đoạn):

  | Lệnh | Đo được |
  |---|---|
  | vx +0,10 / +0,12 / +0,15 / +0,20 | 0,00 / 0,00 / 0,02 / 0,10–0,11 |
  | vx −0,10 / −0,12 / −0,15 / −0,20 | −0,01 / −0,035 / −0,06 / −0,07 |
  | vy ±0,09, ±0,15 (đơn lẻ) | ≈ 0 |
  | wz ±0,16 / ±0,28 / ±0,34 / ±0,40 | 0 / ±0,02 / ±0,10 / ±0,14 |
  | (0,16, 0, 0,28) | (0,10, −0,01, **0,25**) |
  | (0,14, 0,10, 0) | (0,09, **0,04**, −0,02) |

- **Đọc:** SportClient.Move có **vùng chết lớn**: lệnh nhỏ thì robot dậm tại chỗ (đúng như người dùng thấy, "đứng yên nhấp nhấp"). Lệnh vượt ngưỡng ở một trục làm trục khác chạy gần đủ: wz 0,28 một mình gần như 0, nhưng đi kèm vx 0,16 thì đạt 0,25. Vậy ngưỡng là ngưỡng **bật dáng bước**, chung cho cả lệnh, không riêng từng trục.
  - Mô hình "cổng dáng bước" theo n = |(vx/0,5, vy/0,5, wz/1)|: hệ số tuyến tính từ n0 = 0,15. Mô hình riêng từng trục: x d0 0,03 → d1 0,30. LOO RMSE hai mô hình gần nhau (x 0,018–0,020, y 0,012–0,013, wz 0,033–0,041). Dữ liệu chỉ tới 0,2 m/s nên **n1 và gain phía trên chưa nhận dạng được**: cần giai đoạn 2–3.
  - **Robot không đi nhanh hơn lệnh** ở bất cứ đoạn nào → điều kiện dừng trong HUONG_DAN_DO không bị chạm; lên giai đoạn 2 (0,4 m/s) được.
- **Hệ quả cho thí nghiệm chính** (kẹp 0,30 / 0,15 / 0,50, sửa đổi #1):
  - vy kẹp 0,15 nằm **trong** vùng chết khi đi ngang một mình → thực tế robot gần như không đi ngang thuần.
  - Lệnh chậm lúc nhường/áp sát của cả hai bộ điều khiển sẽ thành đứng tại chỗ. Fastsim regime go2 (gain 0,95, không vùng chết) **lạc quan** so với robot thực ở dải tốc độ thấp.
  - Thăm dò fastsim (§10) đo ảnh hưởng và thử bù vùng chết trước khi đề nghị sửa đổi #3.

## §10 Thăm dò fastsim: vùng chết thật và mức tốc độ (29–30/11, DEV, coordinator)
**Thiết lập chung:**
- 205 thế giới có người: DEV seed 0–299, `--crowd-only`, regime `go2`, ghép cặp theo thế giới.
- C1 = `p3+geo-haz+gcv~t3~nl~cs`, B1 = `mppi~t3~nl~cs` (cấu hình chạy robot thực).
- Script: `research/db_fastsim.py` chạy từ bản chụp đóng băng và bọc `sim.cmdq`; không sửa `fastsim.py`. Cách chạy ở `research/db_run.sh` và `research/spd_run.sh`; tổng hợp bằng `research/db_analyze.py`. Số liệu: `results/DEV_db_summary.txt`, `results/DEV_spd_summary.txt`.
- **Thăm dò, không phải TEST:** không dùng để chọn thiết kế bộ điều khiển. Chỉ dùng để chọn giới hạn tốc độ (sửa đổi #3).

**(a) Vùng chết, ở giới hạn 0,30 / 0,15 / 0,50 của đăng ký trước:**

| Biến thể | C1 | B1 | C1 − B1 (p) |
|---|---|---|---|
| Không vùng chết | 73,2 % | 63,9 % | +9,3 (0,018) |
| Cổng dáng bước (khớp dữ liệu §9 tốt nhất) | 74,6 % | 66,8 % | +7,8 (0,026) |
| Riêng từng trục (bi quan) | 48,8 % | 45,9 % | +2,9 (0,50) |
| Riêng từng trục + nâng lệnh nhỏ (L = 0,4) | 53,2 % | 49,3 % | +3,9 (0,36) |
| Riêng từng trục + kẹp 0,5 / 0,15 / 0,8 | 62,4 % | 62,0 % | +0,5 (1,0) |
| Riêng từng trục + kẹp 0,5 / 0,15 / 0,8 + nâng lệnh nhỏ | 64,9 % | 63,4 % | +1,5 (0,79) |

- Mô hình cổng dáng bước gần như không gây hại.
- Mô hình bi quan làm mất khoảng 20–25 điểm của cả hai cấu hình và xoá chênh lệch C1 − B1.
- Nâng lệnh nhỏ giúp ít (+4 điểm). Nâng mức kẹp giúp nhiều hơn.
- Phải đo giai đoạn 2 (`--set db`) mới biết mô hình nào đúng.

**(b) Mức tốc độ** (`deploy/speed_level.py`, **dùng chung với robot thực**; vùng chết dạng cổng):
- Ở mỗi mức chỉ đổi giới hạn: `goto_speed` = vx / 1,7, `goto_turn` = wz / 1,25, và trục y của MPPI = ±vy. Bridge kẹp đúng các số đó.
- Thời gian là trung bình trên các lượt mà cả mức đó lẫn mức 0 đều thành công.

| Mức (vx / vy / wz) | C1 | B1 | C1 − B1 (p) | Va chạm C1 / B1 (người + vật) | Thời gian C1 so với mức 0 |
|---|---|---|---|---|---|
| 0 (0,3 / 0,15 / 0,5) | 74,6 % | 66,8 % | +7,8 (0,026) | 49 / 67 | 100 % |
| 1 (0,6 / 0,3 / 1,0) | 85,9 % | 78,5 % | +7,3 (0,028) | 28 / 43 | 74 % |
| 2 (0,8 / 0,4 / 1,2) | **93,2 %** | **87,8 %** | +5,4 (0,035) | 14 / 22 | 56 % |
| 3 (1,0 / 0,5 / 1,5) | 91,2 % | 84,4 % | +6,8 (0,024) | 18 / 31 | 45 % |
| 4 (1,5 / 0,6 / 2,0) | 89,3 % | 82,9 % | +6,3 (0,060) | 22 / 35 | 39 % |
| 5 (2,0 / 0,8 / 2,5) | 92,7 % | 81,5 % | +11,2 (<0,001) | 15 / 38 | 40 % |
| 6 (2,5 / 1,0 / 3,0) | 92,2 % | 84,9 % | +7,3 (0,020) | 14 / 31 | 40 % |
| 7 (3,7 / 1,0 / 4,0) | 88,3 % | 76,1 % | +12,2 (<0,001) | 17 / 41 | 42 % |

**Đọc:**
- **Nhanh hơn thì an toàn hơn, tới một mức.** Từ mức 0 lên mức 2, va chạm người của C1 giảm từ 49 xuống 14: robot ít thời gian đứng giữa đám đông hơn và thoát vùng chết.
- **Từ mức 4 trở lên thời gian không giảm nữa** (khoảng 40 % so với mức 0). Giới hạn đổi lệnh của C1 (0,08 mỗi 0,1 s) và các khúc rẽ không cho robot tăng tốc thêm.
- **B1 đụng vật tĩnh nhiều dần theo mức:** 1, 6, 9, 17, 11, 16 lần ở mức 2–7.
- **C1 hơn B1 ở mọi mức.**
- **Giới hạn của fastsim ở tốc độ cao:**
  - Cảm biến trong mô phỏng thấy người xa hơn L1 thật (L1 chỉ xác nhận người ở khoảng 1,6 m, §8).
  - Động học trên 0,6 m/s của regime `go2` là giả định.
  - Vì vậy mức ≥ 3 lạc quan hơn trên robot thực.
- **Đề nghị** (đưa vào sửa đổi #3): ngoài sân bắt đầu ở mức 1, tăng dần tới mức 2–3 theo cảm nhận của người cầm remote. Trong nhà không có lý do lên quá mức 3: mô phỏng không còn nhanh hơn, còn rủi ro cảm biến thì tăng.

**Studio:** từ 30/11 có hàng "Tốc độ" (mức 0–7) dùng đúng `deploy/speed_level.py`. Thân CHAMP trong Gazebo nhận mức khi bật mô phỏng qua `GOVOICE_GAIT_YAML`; đã kiểm `gait.max_linear_velocity_x` = 1,0 ở mức 3. Đo lại lúc máy rảnh (30/11 01:30, văn phòng, đích cách 5 m): mức 3 đạt tối đa 1,06 m/s, tới đích lệch 0,16 m sau 16 s; mức 5 chỉ đạt khoảng 1,1 m/s, CHAMP lệch hướng 90° rồi kẹt. Vậy trong Gazebo dùng tối đa mức 3.
