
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
- Cần một mốc độc lập (LiDAR, `dyn/lidar_odo.py`) để đo lại. Trong lúc chờ, thăm dò fastsim chạy cả hai phương án độ trễ (mục e).

**(e) THĂM DÒ fastsim với regime `go2real` (DEV, không phải TEST).**
- Script `research/go2real_fastsim.py` chạy từ bản chụp đóng băng như `research/db_fastsim.py`; không sửa `fastsim.py` và `dyn/go2_params.*`.
- Ở mỗi lượt: Sim gốc khởi tạo như regime `go2`, nên người và thế giới dùng cùng chuỗi ngẫu nhiên và ghép cặp được với `results/DEV_spd_L*`. Sau đó động học được thay bằng một mẫu bootstrap của M7, nhân với sai số thang odom U(1,19; 1,24)/1,215.
- `substep` được thay bằng bản sao, chỉ đổi vận tốc mục tiêu thành smap(lệnh) và hệ số lọc thành 1 − e^(−h/τ). Dao động thân, cảm biến và kiểm tra va chạm giữ nguyên.
- Hai phương án độ trễ: **go2real** (trễ/τ/gia tốc khớp từ odom) và **go2real-lag** (`G2R_LAG=go2`: phần tĩnh M7, còn τ/trễ/gia tốc lấy theo giả định của regime `go2`).
- C1, B1 như §10; 205 thế giới có người (DEV seed 0–299, `--crowd-only`); mức tốc độ 1–3 (`deploy/speed_level.py`); `--jobs 12`. Script chạy: `research/g2r_run.sh`, `research/g2r_lag_run.sh`; tổng hợp: `research/db_analyze.py spd_L1 g2r_L1 g2rlag_L1`. Số liệu: `results/DEV_g2r_summary.txt`.

@@PROBE@@
