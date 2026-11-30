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

## §11 Mô hình động học robot thực (giai đoạn 1–3) (30/11, agent DYN)
**Dữ liệu.** Khớp gộp ba giai đoạn đo `SportClient.Move` trên robot thực:
- Tập khớp (fit): `s1_fit`, `tape_02_rec` (29/11, giới hạn 0,20 / 0,15 / 0,40); `s2_fit`, `s2_db` (30/11, 0,40 / 0,25 / 0,80; `s2_db` cắt tại 1108,0 s, trước thời điểm người vận hành giành quyền bằng remote); `s3_fit` (30/11, 0,60 / 0,40 / 1,00).
- Tập kiểm tra giữ riêng (test): `s1_test`, `s2_test`, `s3_test` (`s3_test` thiếu 2 đoạn do vật cản phía trước).
- Điều kiện 30/11: sân ngoài trời phẳng, pin 56 % → 52 %, robot mang Orin và L1 (không có OS1).
- Vận tốc tham chiếu = twist odom × 1,215 (REPORT_DYN). Thang đo là tham số `--scale`; mọi hệ số khuếch đại (gain) tỉ lệ thuận với thang này, còn ngưỡng và độ lệch tính theo đơn vị lệnh nên không phụ thuộc thang.
- Mã: `dyn/fit_real2.py` (mới; `dyn/fit_real.py` giữ nguyên), hàm mô hình dùng chung `dyn/go2_real.py`. Kết quả: `dyn/results/fit2_s123.json`, `dyn/results/fit2_s123.log`, `dyn/results/static_s123.json`.

**(a) Dạng tĩnh, trên 118 đoạn lệnh hằng ≥ 1 s (7 tệp, vận tốc ổn định ở nửa sau mỗi đoạn).** Sai số RMSE (vx m/s, vy m/s, wz rad/s); điểm có trọng số = tổng bình phương sai số chuẩn hoá theo (0,05; 0,05; 0,10).

| Dạng | Số tham số | RMSE khi khớp | LOO | Bỏ từng tệp | Điểm LOO / bỏ từng tệp |
|---|---|---|---|---|---|
| v = lệnh | 0 | 0,060 / 0,058 / 0,120 | — | — | — |
| tuyến tính (gain tiến/lùi riêng) | 4 | 0,042 / 0,034 / 0,084 | 0,043 / 0,035 / 0,085 | 0,047 / 0,037 / 0,087 | 1,97 / 2,20 |
| axis (vùng chết riêng từng trục) | 11 | 0,025 / 0,026 / 0,054 | 0,027 / 0,028 / 0,057 | 0,028 / 0,031 / 0,058 | 0,93 / 1,03 |
| gate (cổng chung, chuẩn cố định) | 6 | 0,025 / 0,020 / 0,036 | 0,026 / 0,020 / 0,037 | 0,027 / 0,020 / 0,037 | 0,57 / 0,59 |
| wgate (cổng chung, ngưỡng riêng từng trục) | 9 | 0,023 / 0,019 / 0,033 | 0,027 / 0,020 / 0,037 | 0,028 / 0,020 / 0,036 | 0,58 / 0,61 |
| wgate_ao (+ độ lệch riêng trục) | 13 | 0,021 / 0,019 / 0,032 | 0,023 / 0,020 / 0,034 | 0,024 / 0,019 / 0,036 | 0,49 / 0,50 |
| **wgate_ro** (+ độ lệch hướng kính) | 13 | 0,020 / 0,018 / 0,032 | 0,022 / 0,019 / 0,036 | 0,021 / 0,018 / 0,036 | **0,47 / 0,45** |

- Dạng "axis" kém rõ rệt: lệnh ghép nhiều trục đi qua cổng (wz 0,28 đơn lẻ → 0,02; kèm vx 0,16 → 0,25), điều mà vùng chết riêng từng trục không mô tả được.
- Dữ liệu giai đoạn 2–3 cho thấy thêm một **độ lệch** (offset) khi chỉ ra lệnh một trục: phía trên ngưỡng, v ≈ g(|u| − o) chứ không phải v ≈ g·u. Ví dụ wz 0,6 → 0,47–0,50; wz 1,0 → 0,85–0,91; vx lùi 0,6 → 0,53. Khi lệnh ghép nhiều trục, độ lệch gần như biến mất (vx 0,32 + wz 0,56 → wz 0,52). Dạng "wgate_ro" mô tả đúng hiện tượng này: độ lệch co lại theo chuẩn có trọng số của toàn lệnh.

**(b) Mô hình động học trên chuỗi thời gian.** Mọi mô hình M1–M7 gồm thêm trễ d, bậc nhất τ theo trục và giới hạn gia tốc theo trục (trừ M1). Chọn mô hình bằng kiểm chéo 4 khối thời gian trên tập khớp (cv4); kiểm chéo phụ là bỏ từng tệp (LOFO). Số trên tập test là số báo cáo, không dùng để chọn.

| Mô hình | cv4 | LOFO | RMSE v test (x / y / w) | Sai số vị trí dự đoán hở 1 / 2 / 3 s (m), KTC 95 % | Sai số hướng 1 / 2 / 3 s (rad) |
|---|---|---|---|---|---|
| M0 v = lệnh | 1,165 | 1,150 | 0,063 / 0,045 / 0,088 | 0,059 [0,054–0,064] / 0,093 [0,085–0,100] / 0,116 [0,107–0,124] | 0,074 / 0,123 / 0,152 |
| M1 tuyến tính + τ + trễ | 0,684 | 0,731 | 0,045 / 0,031 / 0,069 | 0,040 / 0,066 / 0,082 | 0,051 / 0,082 / 0,105 |
| M2 M1 + gia tốc | 0,682 | 0,722 | 0,045 / 0,031 / 0,069 | 0,041 / 0,067 / 0,083 | 0,051 / 0,082 / 0,105 |
| M3 axis | 0,422 | 0,427 | 0,041 / 0,028 / 0,077 | 0,034 / 0,053 / 0,068 | 0,055 / 0,082 / 0,100 |
| M4 gate | 0,369 | 0,363 | 0,040 / 0,025 / 0,055 | 0,032 [0,029–0,035] / 0,048 [0,044–0,053] / 0,060 [0,055–0,065] | 0,033 / 0,049 / 0,061 |
| M5 wgate | 0,348 | 0,348 | 0,040 / 0,026 / 0,054 | 0,033 / 0,051 / 0,066 | 0,033 / 0,048 / 0,059 |
| M6 wgate_ao | 0,368 | 0,362 | 0,041 / 0,025 / 0,052 | 0,031 / 0,047 / 0,059 | 0,032 / 0,049 / 0,061 |
| **M7 wgate_ro (chọn)** | **0,341** | **0,325** | 0,040 / 0,026 / 0,052 | 0,032 [0,029–0,035] / 0,049 [0,045–0,052] / 0,062 [0,058–0,067] | 0,032 / 0,048 / 0,058 |

- 187 cửa sổ dự đoán trên 3 tập test (mỗi 0,5 s, bỏ cửa sổ không có lệnh). Theo từng tập, sai số 2 s của M7: s1 0,043; s2 0,061; s3 0,042 m.
- **Đọc:** mô hình có cổng giảm sai số vị trí 2 s khoảng 47 % so với v = lệnh (0,093 → 0,049 m) và khoảng 26 % so với mô hình tuyến tính tốt nhất (0,066 m). Giữa các dạng cổng M4–M7, chênh lệch trên tập test nhỏ hơn độ rộng KTC; M7 được chọn vì thắng ở cả hai phép kiểm chéo trên tập khớp, không phải vì tập test.
- Phần dư thô (twist thô trừ dự đoán, gồm dao động thân theo bước chân): độ lệch chuẩn 0,063 m/s / 0,039 m/s / 0,064 rad/s.

**(c) Tham số M7** (bootstrap khối 3 s trong từng tệp khớp, 100 lần khớp lại, KTC 95 % theo phân vị). Ghi trong `dyn/go2_params_real.yaml`.

| Nhóm | Tham số | Giá trị [KTC 95 %] | Ghi chú |
|---|---|---|---|
| Gain (độ dốc phía trên độ lệch) | x tiến / x lùi / y / wz | 1,23 [1,18–1,30] / 1,14 [1,06–1,19] / 1,11 [1,04–1,18] / 1,14 [1,03–1,19] | tương quan 0,88–0,94 với độ lệch cùng trục |
| Ngưỡng cổng | x tiến / x lùi / y / wz | 0,11 [0,04–0,15] / 0,10 [0,03–0,16] / 0,11 [0,06–0,19] / 0,14 [0,05–0,19] | |
| Độ rộng dốc cổng r | | 1,0 [0,28–3,26] | **KTC rộng**, tương quan −0,87 với ngưỡng x tiến |
| Độ lệch | x tiến / x lùi / y / wz | 0,063 [0,050–0,082] / 0,127 [0,102–0,138] / 0,119 [0,083–0,131] / 0,265 [0,198–0,289] | |
| Trễ d | | 0,017 s [0,012–0,020] | theo odom, xem (d) |
| τ | x / y / wz | 0,010 s (chạm biên dưới) | **không nhận dạng được** |
| Gia tốc tối đa | x / y / wz | 3,4 [2,9–4,1] m/s² / 2,7 [2,1–4,0] m/s² / 25 [13–30] rad/s² | wz: **KTC rộng, chạm biên trên** |

Vận tốc ổn định suy ra từ M7 cho lệnh một trục (giá trị [KTC 95 %]):
- vx tiến: 0,15 → 0,05 [0,01–0,09]; 0,20 → 0,15 [0,13–0,17]; 0,30 → 0,29; 0,40 → 0,42; 0,60 → 0,66 [0,65–0,68].
- vx lùi: 0,20 → 0,08; 0,30 → 0,20; 0,45 → 0,37; 0,60 → 0,54.
- vy: 0,15 → 0,01; 0,20 → 0,07 [0,03–0,10]; 0,25 → 0,15; 0,40 → 0,31.
- wz: 0,30 → 0,04; 0,40 → 0,15; 0,50 → 0,27; 0,60 → 0,38; 0,80 → 0,61; 1,00 → 0,84 [0,81–0,86].
- Ngoài dải đã đo (vx > 0,6, wz > 1,0), độ dốc > 1 được kéo dài tuyến tính (vx 1,0 → 1,16). Đây là **ngoại suy chưa kiểm**.

**Trễ (hysteresis):** không có. Sau cú hích lùi 0,35 m/s, lệnh −0,12 giữ 2,5 s cho −0,05 m/s, bằng mức khi không hích; wz ±0,2 sau cú hích ±0,6 cho 0. Cú hích tiến bị bỏ do vật cản, nên chiều tiến chưa kiểm.

**Khác biệt giữa hai ngày:** vx 0,20 cho 0,11 m/s ngày 29/11 nhưng 0,18–0,19 m/s ngày 30/11. Mô hình gộp coi đây là nhiễu; sai số dự đoán trên `s1_test` (29/11) không lớn hơn trên `s3_test`.

**(d) Giới hạn về độ trễ và hằng số thời gian.**
- Twist odom phản ứng với bước lệnh sau trung vị 30 ms (t63, 24 bước trục x); trạng thái sport sau 70 ms. Tích phân gia tốc IMU cho t63 trung vị 0,26 s, nhưng số này nhiễu do độ nghiêng thân.
- Vì vậy trễ, τ và giới hạn gia tốc khớp từ odom có thể mô tả **vận tốc mục tiêu của bộ điều khiển dáng bước**, không phải chuyển động thực của thân.
- τ và giới hạn gia tốc thay thế nhau được: bỏ giới hạn gia tốc thì τx = 0,047 s, sai số khớp không đổi (0,318 so với 0,319).
- Đã đo lại bằng các bước lệnh lớn (`dyn/step_latency.py`, coordinator): trễ + τ của thân robot khoảng 0,05–0,09 s (xem mục e, phương án go2real-meas).

**(e) THĂM DÒ fastsim với regime `go2real` (DEV, không phải TEST).**
- Script `research/go2real_fastsim.py` chạy từ bản chụp đóng băng như `research/db_fastsim.py`; không sửa `fastsim.py` và `dyn/go2_params.*`.
- Ở mỗi lượt: Sim gốc khởi tạo như regime `go2`, nên người và thế giới dùng cùng chuỗi ngẫu nhiên và ghép cặp được với `results/DEV_spd_L*`. Sau đó động học được thay bằng một mẫu bootstrap của M7, nhân với sai số thang odom U(1,19; 1,24)/1,215.
- `substep` được thay bằng bản sao, chỉ đổi vận tốc mục tiêu thành smap(lệnh) và hệ số lọc thành 1 − e^(−h/τ). Dao động thân, cảm biến và kiểm tra va chạm giữ nguyên.
- Hai phương án độ trễ: **go2real** (trễ/τ/gia tốc khớp từ odom) và **go2real-lag** (`G2R_LAG=go2`: phần tĩnh M7, còn τ/trễ/gia tốc lấy theo giả định của regime `go2`).
- C1, B1 như §10; 205 thế giới có người (DEV seed 0–299, `--crowd-only`); mức tốc độ 1–3 (`deploy/speed_level.py`); `--jobs 12`. Script chạy: `research/g2r_run.sh`, `research/g2r_lag_run.sh`; tổng hợp: `research/db_analyze.py spd_L1 g2r_L1 g2rlag_L1`. Số liệu: `results/DEV_g2r_summary.txt`.

- Phương án thứ ba **go2real-meas** (coordinator, `G2R_LAG=meas`, `research/g2r_meas_run.sh`): phần tĩnh M7 cùng độ trễ **đo trực tiếp** từ 41 bước lệnh lớn xuất phát từ đứng yên (`dyn/step_latency.py`). Kết quả đo: twist odom đạt 50 % sau 0,03–0,04 s; IMU bắt đầu đổi sau 0,05–0,06 s; trễ hiệu dụng theo vị trí (trễ + τ) 0,04–0,09 s. Mô phỏng dùng trễ U(0,04; 0,06) s và τ U(0,02; 0,05) s. Con số 0,26 s ở mục (d) không được xác nhận; tổng trễ cộng τ của regime `go2` giả định (khoảng 0,4 s) chậm hơn robot thực khoảng bốn lần.

**Kết quả (thành công, %; ghép cặp 205 thế giới; McNemar chính xác):**

| Regime động học | Mức | C1 | B1 | C1 − B1 (điểm) | p |
|---|---|---|---|---|---|
| `go2` giả định (§10b) | 1 / 2 / 3 | 85,9 / 93,2 / 91,2 | 78,5 / 87,8 / 84,4 | +7,3 / +5,4 / +6,8 | 0,028 / 0,035 / 0,024 |
| `go2real` (trễ khớp từ odom) | 1 / 2 / 3 | 86,3 / 94,1 / 95,1 | 82,9 / 90,2 / 92,2 | +3,4 / +3,9 / +2,9 | 0,36 / 0,17 / 0,26 |
| `go2real-lag` (trễ giả định chậm) | 1 / 2 / 3 | 84,9 / 92,7 / 88,8 | 77,6 / 83,4 / 85,4 | +7,3 / +9,3 / +3,4 | 0,036 / 0,001 / 0,27 |
| **`go2real-meas` (trễ đo trực tiếp)** | 1 / 2 / 3 | 83,4 / 92,7 / 93,2 | 81,5 / 88,3 / 92,2 | +2,0 / +4,4 / +1,0 | 0,64 / 0,11 / 0,80 |

**Gộp ba mức** (`research/g2r_pool.py`): `go2` +6,5 [+3,3; +9,8], p = 0,0002; `go2real` +3,4 [0,0; +6,7], p = 0,051; `go2real-lag` +6,7 [+3,3; +10,4], p = 0,0003; **`go2real-meas` +2,4 [−0,3; +5,2], p = 0,12**.

**Đọc kết quả:**
- Phần tĩnh đo thật (vùng chết dạng cổng, độ dốc > 1) không làm mất lợi thế của C1: với trễ giả định chậm, chênh lệch vẫn là +6,7 điểm.
- **Độ trễ quyết định độ lớn của lợi thế.** Khi robot phản ứng nhanh như Go2 thực (trễ + τ khoảng 0,05–0,09 s), B1 cải thiện nhiều hơn C1 và chênh lệch giảm còn khoảng +2 đến +3 điểm, không có ý nghĩa thống kê ở 205 thế giới. Lợi thế của C1 tập trung ở các thân robot phản ứng chậm (CHAMP/Gazebo; regime `go2` giả định).
- **Hệ quả cho thí nghiệm thực (REAL_PREREG):** chênh lệch kỳ vọng nhỏ hơn giả định khi lập kế hoạch. Thiết kế đã đăng ký được giữ nguyên (không tăng số lượt hay đổi tiêu chí sau khi biết số liệu); kết quả thực sẽ được báo cáo cùng khoảng tin cậy như một phép kiểm tra khả năng chuyển giao, và phát hiện này được nêu trong mục Limitations của bài báo.

## §12 Kết hợp cảm biến định vị trực tuyến (agent LOC, 30/11/2026; sửa đổi #4, dự thảo)

**Mục tiêu.** Người dùng quyết định (30/11): khi điều hướng trên robot thực, tư thế cho bộ điều khiển phải là kết quả kết hợp trực tuyến LiDAR L1 + IMU + odometry chân, giống nhau cho C1 và B1. Mặc định hiện hành vẫn là `/go2/odom` cho tới khi sửa đổi #4 được kích hoạt trên robot.

### 12.1 Kiến trúc (ghép lỏng, hai tiến trình trên Orin)
- **Tiến trình 1** (`deploy/loc_lidar_node.py`):
  - Gom gói L1 (hệ cảm biến) thành một lần quét trong `base_link` mỗi 0,25 s, từ các gói của 0,75 s gần nhất (cửa sổ trượt). Mỗi gói được bù chuyển động bằng odometry chân.
  - KISS-ICP 1.3 đăng ký lần quét, với tiên nghiệm là số gia odometry chân (thay cho mô hình vận tốc hằng).
  - Frontend kiểm tra: tính quan sát được (`info_xy` ≥ 15, `info_yaw` ≥ 10), loại bước lệch chân > 0,5 m / 10°, đặt lại bản đồ sau 5 lần loại liên tiếp (epoch mới). Khi thân nghiêng > 20°, frontend không đăng ký và không cập nhật bản đồ.
- **Tiến trình 2** (`deploy/loc_fusion_node.py`, `loc_core.FusionFilter`), 60 Hz:
  - **Tư thế mang (carrier):** X(t) = L(t_s) ⊕ Δ_chân(t_s → t). L(t_s) là tư thế LiDAR mới nhất được chấp nhận tại thời điểm quét t_s, đưa về hệ hợp nhất bằng phép neo của epoch. Δ_chân là số gia odometry chân từ t_s tới t, lấy từ lịch sử nội suy của chính bộ lọc, nên độ trễ ICP không ảnh hưởng.
  - LiDAR là nguồn quyết định cho x, y và hướng mỗi khi frontend báo `ok` (hoặc `suspect`). Đây là một đồ thị tư thế hai nút, giải dạng đóng.
  - **Đầu ra:** Y = X + c. Khi X nhảy một lượng δ, c ← c − δ, nên đầu ra không nhảy. Sau đó c suy giảm với hằng số thời gian τ = 1,0 s, giới hạn tốc độ 0,10 m/s + 0,15·|v| và 10°/s + 0,15·|ω|. Thành phần c không bao giờ quay lại X, do đó độ trễ hiển thị không thể "khoá" sai số.
  - **Neo lại** chỉ khi frontend đổi epoch. Bước nhảy vượt cổng (0,30 m + 0,05 m/s × thời gian từ lần chấp nhận trước; 15° + 2°/s × thời gian đó) chỉ bị bỏ qua, không neo lại.
  - **Dự phòng:** không có kết quả LiDAR trong 1 s, hoặc chưa neo, hoặc thân nghiêng > 20° → X chỉ đi theo số gia chân. Tư thế vẫn liên tục; trạng thái báo `fallback_active`.
- Hằng số đóng băng: đầu `deploy/loc_lidar_node.py` (`WINDOW 0,75`, `ACCUM 0,25`, không giới hạn chuyển động, voxel 0,4, 2 luồng ICP) và đầu lớp `FusionFilter` trong `deploy/loc_core.py` (`TAU`, `SMOOTH_*`, `GATE_*`, `DIVERGE_AFTER = None`, `STALE_S`, `ACCEPT`, `MAX_TILT`, `LIDAR_T_OFFSET = 0`).

### 12.2 Nguyên nhân lỗi của bộ lọc cũ (bộ lọc bù, 30/11 chiều)
Bộ lọc cũ đo phần dư LiDAR so với đầu ra của chính nó, đưa hiệu chỉnh vào chậm (τ = 1,5 s, tối đa 3°/s), chặn phần dư > 12° và neo lại sau 3 lần chặn. Chẩn đoán trên `loop_sdk.npz` cho thấy ba nguyên nhân:
1. **Robot thực hiện động tác đặc biệt** trong 25 s (5 khoảng 379,7–428,3 s), thân chúc tới 80–85°. Ở góc này, hướng phẳng atan2(R₁₀, R₀₀) không xác định; chênh hướng giữa KISS và chân lên tới 50–80°, dẫn tới chặn và neo lại sai. Sửa: chốt nghiêng 20° ở cả frontend và bộ lọc.
2. **Đặt lại bản đồ KISS** (cửa sổ 1 s: một lần sau một lần treo bộ ghi; cửa sổ 1 s giới hạn chuyển động: một lần trong động tác đặc biệt). Mỗi lần đặt lại, epoch mới được neo vào tư thế lúc đó, nên giữ nguyên sai số trôi của chân. Sửa: cửa sổ 0,75 s và chốt nghiêng; trên vòng 473 s không còn lần đặt lại nào.
3. **Neo lại khi phần dư lớn** trong cùng một epoch khoá sai số vào. Sửa: bỏ cơ chế này (`DIVERGE_AFTER = None`).
- **Độ lệch thời gian LiDAR–chân:** quét lưới 0 / ±0,03 / 0,06 / 0,09 / 0,12 s. RMS bước nhảy hướng nhỏ nhất ở 0–0,03 s, nên giữ 0.
- **Con quay hồi chuyển (phương án b):** cột 16 của `rt/lf/sportmodestate` (20 Hz) tích phân trùng hướng của odometry chân trong 1–2 % (−3,27 so với −3,32 rad; 4,48 so với 4,44 rad). Hai nguồn là cùng một IMU, nên con quay không mang thông tin hướng độc lập. Phát lại với hướng từ con quay còn phân kỳ do định thời của bản ghi 20 Hz. Không dùng; tuỳ chọn `--yaw gyro` được ghi rõ là chưa kiểm chứng.

### 12.3 Kết quả trên bản ghi vòng kín `loop_sdk.npz`
Bản ghi dài 473 s, quãng đường khoảng 122 m, tốc độ tới 3,3 m/s và 2,5 rad/s. Tham chiếu là 8 điểm kiểm tin cậy, đăng ký trực tiếp với bản đồ 20 s ban đầu, không qua bộ ước lượng nào. Phát lại tất định (độ trễ LiDAR cố định 60 ms, KISS 1 luồng); kết quả frontend được lưu đệm rồi phát lại bộ lọc trên cùng dữ liệu (`dyn/results/loc_20261130/fecache.py`, `filtrep.py`).

| Phương án | Sai số vị trí TB / lớn nhất (m) | Sai số hướng TB / lớn nhất (°) |
|---|---|---|
| Odometry chân (×1,19) | 0,376 / 0,605 | 6,44 / 8,67 |
| KISS thô, cửa sổ 0,5 s (tham chiếu tiêu chí) | 0,013 / 0,035 | 0,12 / 0,22 |
| KISS thô, cửa sổ 0,75 s | 0,018 / 0,034 | 0,15 / 0,45 |
| Bộ lọc cũ, cửa sổ 1 s (30/11 chiều) | 0,044 / 0,213 | 1,89 / 4,60 |
| Bộ lọc cũ, cửa sổ 1 s giới hạn 0,5 m / 0,5 rad | 0,040 / 0,135 | 0,45 / 1,49 |
| **Bộ lọc mới, cửa sổ 0,75 s (đóng băng)** | **0,014 / 0,040** | **0,18 / 0,49** |
| Bộ lọc mới, cửa sổ 0,5 s | 0,011 / 0,036 | 0,10 / 0,20 |
| Bộ lọc cũ trên cùng frontend 0,75 s có chốt nghiêng | 0,013 / 0,038 | 0,15 / 0,37 |

- **Tiêu chí đạt:** so với KISS 0,5 s, bộ lọc mới (0,75 s) kém hơn +0,001 m / +0,06° ở giá trị trung bình và +0,005 m / +0,27° ở giá trị lớn nhất trên 8 điểm kiểm; yêu cầu là ≤ 0,05 m / 1°. So với KISS cùng cửa sổ 0,75 s, chênh từng điểm kiểm lớn nhất là 0,023 m / 0,18°.
- **Độ liên tục:** tỉ số nhiễu vận tốc so với chân 1,010. Bước thêm lớn nhất mỗi chu kỳ 60 Hz là 4,95 mm (p99,9: 3,82 mm), khi robot đi tới 3,3 m/s; bước hướng thêm lớn nhất 0,10°. Các khoảng trống do bộ ghi treo (~3 s mỗi ~30 s) được loại khỏi phép đo bước.
- **Frontend:** 1506 lần quét, 0 lần đặt lại bản đồ, 3 lần loại, 18 nghi ngờ, 89 yếu, 96 nghiêng. KISS 14,1 ms/lần quét trên laptop khi có tải song song (1 luồng); chỉ số đo trên Orin mới có giá trị (§12.6).

**Hai phép thử áp lực** (cùng kết quả frontend 0,75 s):

| Phép thử | Chân | Bộ lọc cũ | Bộ lọc mới |
|---|---|---|---|
| Hướng của chân sai 5 % theo tốc độ quay (mô phỏng trượt chân; chỉ bộ lọc thấy) | 0,548 m / 25,1° (lớn nhất 0,935 m / 46,3°) | 0,395 m / 10,1° (lớn nhất 0,801 m / 23,4°) | **0,014 m / 0,16° (lớn nhất 0,041 m / 0,36°)** |
| Mất kết quả LiDAR 30 s ở đoạn nhanh nhất (230–260 s) | như trên | 0,013 m / 0,15° | 0,014 m / 0,18°; bước nhảy tư thế mang khi có lại 0,50 m, được che bởi c, bước thêm lớn nhất 4,8 mm |

**Đọc kết quả:**
- Khi LiDAR sạch, bộ lọc cũ và bộ lọc mới cho độ chính xác như nhau. Phần lớn cải thiện so với buổi chiều đến từ chốt nghiêng và việc KISS không còn đặt lại bản đồ.
- Khác biệt nằm ở tính bền vững: khi sai số hướng của chân tăng nhanh hơn tốc độ hiệu chỉnh cho phép, bộ lọc cũ bị chặn, neo lại và giữ sai số (tới 23°). Bộ lọc mới không có cơ chế nào giữ sai số, vì đầu ra bám theo tư thế LiDAR mới nhất ở mọi thời điểm.

### 12.4 Bảy bản ghi ngắn (kiểm tra không thụt lùi)
Các bản ghi: s1_fit, s1_test, s2_db, s2_fit, s2_test, s3_fit, s3_test. Tham chiếu là sai số khép kín độc lập (1 s cuối đăng ký với 2 s đầu). Giá trị là trung bình (lớn nhất) trên 7 bản ghi.

| Biến thể | Chân | KISS 0,75 s | Bộ lọc cũ (0,75 s) | Bộ lọc mới (0,75 s) |
|---|---|---|---|---|
| Cơ sở (L1 10 Hz) | 0,041 m / 0,53° (0,079 / 0,91) | 0,025 / 0,43 | 0,017 / 0,33 (0,027 / 0,87) | **0,017 / 0,33 (0,026 / 0,85)** |
| Mất gói L1 15 s (10–25 s) | như trên | 0,021 / 0,45 | 0,022 / 0,35 | 0,022 / 0,35 (0,039 / 0,72) |
| Chỉ điểm ≤ 3 m (vùng thoáng) | như trên | 0,039 / 0,89 | 0,038 / 0,65 | 0,038 / 0,64 (0,075 / 1,69) |
| Chỉ điểm ≤ 5 m | như trên | 0,048 / 0,89 | 0,048 / 0,71 | 0,048 / 0,66 (0,087 / 1,13) |
| Chỉ điểm ≤ 8 m | như trên | 0,020 / 0,51 | 0,015 / 0,26 | 0,015 / 0,23 (0,035 / 0,56) |
| Mọi gói L1 (~15 Hz) | như trên | 0,022 / 0,35 | 0,016 / 0,42 | 0,017 / 0,43 (0,031 / 1,11) |

- Tỉ số nhiễu vận tốc của bộ lọc mới: 0,96–1,03. Bước thêm lớn nhất 1,4 mm mỗi chu kỳ 60 Hz.
- Ở vùng thoáng (≤ 3 m và ≤ 5 m), phần lớn lần quét bị xếp "yếu", nên kết quả gần bằng chân. Sai số hướng lớn nhất 1,69° đến từ KISS (KISS thô 0,89° trung bình), không phải từ bộ lọc; bộ lọc cũ cho 1,74°.
- So với buổi chiều 30/11 (bộ lọc cũ, cửa sổ 1 s: 0,015 m / 0,34°, lớn nhất 0,030 m / 0,81°), kết quả tương đương.
- **Chọn cửa sổ** (bộ lọc mới, biến thể cơ sở): 0,5 s cho 0,036 m / 0,54° (s1_fit 0,060 m, s1_test 0,068 m: lần quét quá thưa khi robot gần như đứng yên); 0,75 s cho 0,017 m / 0,33°; 1 s cho 0,021 m / 0,46°. Trên vòng kín, cửa sổ 1 s làm KISS đặt lại bản đồ một lần (sau lần treo bộ ghi ở 294 s), dẫn tới 0,029 m / 2,76° (lớn nhất 4,8°; chạy trước khi có chốt nghiêng ở frontend). Vì vậy chọn 0,75 s.

### 12.5 Kiểm tra phần mềm
- `deploy/loc_replay.py dyn/real_20261130/s2_test.npz --check`: **CHECK OK** (bộ lọc 19,8 µs mỗi thông điệp, p99 40 µs).
- `deploy/py38check.py` đạt trên `loc_core.py`, `loc_lidar_node.py`, `loc_fusion_node.py`, `loc_replay.py`, `real_trial.py`, `dog_agent.py`, `live_view_dog.py`.
- **Thử khói ROS 2 Lyrical** (`loc_fusion_node.py` thật, s2_test phát theo thời gian thực 35 s, `ROS_DOMAIN_ID` riêng): nhận 1754/1754 thông điệp `/go2/odom/fused`; chênh so với phát lại tối đa 3,5 mm / 0,11°; độ trễ p50 0,81 ms, p95 0,97 ms; callback p50 209 µs.
- Lỗi đã sửa thêm: `observability()` trả về NaN khi không có lân cận phẳng nào (lần quét đó không bị xếp "yếu"); nay trả về 0.

### 12.6 Quy trình kiểm tra trên robot (coordinator thực hiện)
Chạy trên Orin, trong môi trường mà `deploy/start_stack.sh` thiết lập (ROS 2 Foxy, `ROS_DOMAIN_ID=1`, Cyclone DDS). Trước đó phải tạo lại gói bằng `bash deploy/make_bundle.sh`, vì bốn tệp `loc_*` đã thay đổi và `MANIFEST.sha256` phải khớp.

1. **Bước 4b của `verify_on_dog.sh`** (không gửi lệnh chuyển động):
   ```
   cd ~/govoice_real && bash deploy/verify_on_dog.sh --skip-bench
   ```
   Đọc dòng 4b: `kiss_icp 1.3.0`, `CHECK OK`, và `lidar_ms_mean` / `lidar_ms_p95` (thời gian KISS trên Orin, 2 luồng). Ngưỡng của `--check` là p95 < 150 ms. Đề xuất ngưỡng chấp nhận cho thí nghiệm: trung bình < 60 ms và p95 < 150 ms, vì mỗi 250 ms có một lần quét. Nếu không đạt, sửa đổi #4 không được kích hoạt.
2. **Bật ở chế độ chỉ đọc cùng kết hợp định vị** (bridge không có `--allow-motion`; robot chỉ đi bằng remote):
   ```
   READONLY=1 FUSED=1 DEPTH=0 bash deploy/start_stack.sh
   ros2 topic hz /go2/odom/fused            # khoảng 60 Hz
   ros2 topic hz /go2/odom/lidar_scan       # khoảng 4 Hz
   ros2 topic echo --once /go2/odom/fused/status
   ```
   Yêu cầu sau khoảng 3 s: `lidar_ok` true, `fallback_active` false, `reanchors` = 1, `lidar.ms` phù hợp với bước 1.
3. **Ghi dữ liệu** (hai cửa sổ dòng lệnh, trước khi đi):
   ```
   ros2 bag record -o ~/realprep/loc_loop_$(date +%m%d_%H%M) /go2/odom /go2/odom/fused /go2/odom/fused/status \
       /go2/odom/lidar /go2/odom/lidar_scan /go2/lidar/points /go2/imu/data
   SYSID_CHECK_S=420 python3 dyn/sysid_real.py --check --out ~/sysid/loop_fused_$(date +%m%d_%H%M).npz
   ```
   Bộ ghi SDK chỉ đọc; tệp npz dùng cho phép phát lại offline và các điểm kiểm.
4. **Vòng kín ngắn bằng remote** (khoảng 5–7 phút, tối đa mức tốc độ 3, không dùng động tác đặc biệt):
   - Dán một dấu chữ thập trên sàn. Robot đứng trên dấu 20 s lúc bắt đầu.
   - Đi qua khu vực thí nghiệm (hành lang 6 m), có 2–3 lần quay tại chỗ ≥ 1 rad/s và một vòng quay 360°.
   - Quay về dấu 4–6 lần, cùng hướng ban đầu, đứng yên ≥ 5 s mỗi lần. Ở mỗi lần về, ghi `x, y, yaw` của `ros2 topic echo --once /go2/odom/fused` và `/go2/odom`.
   - Trong một lần đứng yên: `kill -STOP $(cat ~/realprep/pids/loc_lidar.pid)`, chờ 10 s, rồi `kill -CONT` cùng PID. Trạng thái phải chuyển sang `fallback_active` true rồi trở lại false; `/go2/odom/fused` không nhảy.
5. **Đánh giá:**
   - Trực tuyến: tư thế kết hợp ở các lần về dấu phải trùng lần đầu trong 0,05 m / 1° (sai số đặt robot lên dấu bằng mắt khoảng 3 cm); odometry chân được phép trôi.
   - Offline: `python3 deploy/loc_replay.py ~/sysid/loop_fused_*.npz --checkpoints --json ~/realprep/loc_loop.json` cho sai số tại các điểm kiểm của chân, KISS và kết quả kết hợp.
   - Tỉ lệ thời gian `fallback_active` khi robot đang đi phải < 5 %.
   - Nếu đạt cả ba, coordinator điền số liệu vào sửa đổi #4 và ghi "kích hoạt" vào §9 trước lượt 1. Nếu không đạt, giữ `/go2/odom` cho cả C1 lẫn B1.
- **Lực bàn chân:** trong mọi bản ghi `rt/lf/sportmodestate`, `foot_force` bằng 0. Bộ lọc đóng băng không cần tiếp xúc chân (ZUPT tắt). Nếu sau này cần tiếp xúc chân, phải lấy `foot_force` từ `rt/lowstate`; bộ ghi lowstate chưa được viết.

### 12.7 Tệp
- Sửa: `deploy/loc_core.py` (lớp `FusionFilter` viết lại; chốt nghiêng ở `LidarFrontend`; sửa `observability`; hằng số `SCAN_*`), `deploy/loc_lidar_node.py` (hằng số đóng băng), `deploy/loc_fusion_node.py` (τ mặc định từ lõi, mô tả), `deploy/loc_replay.py` (mặc định cửa sổ từ lõi).
- Đánh giá: `dyn/results/loc_20261130/` gồm `fecache.py`, `filtrep.py`, `evalshort.py`, `cache_short.py`, `sumshort.py`, `jumpstat.py`, `jumpdiag.py`, `gatediag.py`; nhật ký `cf_loop_*.log` (vòng kín) và `es_*.log` (bản ghi ngắn). Bộ đệm `cache/*.pkl` không vào git.
