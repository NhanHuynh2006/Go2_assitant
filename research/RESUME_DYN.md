# Ghi chú tiếp tục công việc DYN (30/11/2026, dừng lúc khoảng 16:40 do tắt máy)

## 1. Đã hoàn thành
- **Mô hình động học gộp giai đoạn 1–3** (`dyn/fit_real2.py`, hàm dùng chung `dyn/go2_real.py`; `dyn/fit_real.py` giữ nguyên).
  - Tập khớp: s1_fit, s2_fit, s2_db (cắt tại 1108,0 s, trước lúc người vận hành giành remote), s3_fit, tape_02_rec. Tập test: s1_test, s2_test, s3_test.
  - Kết quả: `dyn/results/fit2_s123.json` (thang mô hình, tham số, 100 mẫu bootstrap), `dyn/results/fit2_s123.log`, `dyn/results/static_s123.json` (118 đoạn lệnh hằng).
  - Mô hình được chọn: **M7 wgate_ro**, gồm cổng dáng bước chung với ngưỡng riêng từng trục và độ lệch hướng kính. Kiểm chéo 4 khối: 0,341. Bỏ từng tệp: 0,325. Các mô hình khác: M5 wgate 0,348; M4 gate 0,369; M3 axis 0,422; tuyến tính 0,68; v = lệnh 1,165.
  - Sai số vị trí dự đoán hở trên test (187 cửa sổ), so với v = lệnh:

    | Chân trời | M7 | v = lệnh |
    |---|---|---|
    | 1 s | 0,032 m | 0,059 m |
    | 2 s | 0,049 m | 0,093 m |
    | 3 s | 0,062 m | 0,116 m |

  - Tham số M7 [KTC 95 %]:
    - Gain: x tiến 1,23; x lùi 1,14; y 1,11; wz 1,14.
    - Ngưỡng cổng: 0,10–0,14.
    - Độ lệch: x tiến 0,063; x lùi 0,127; y 0,119; wz 0,265.
    - Trễ: 0,017 s. Gia tốc: x 3,4 m/s²; y 2,7 m/s².
    - **Không nhận dạng được:** τ (chạm biên dưới), gia tốc wz, độ rộng dốc cổng r (KTC rộng).
  - **Lưu ý:** twist odom phản ứng với lệnh sau khoảng 30 ms, còn tích phân IMU cho khoảng 0,26 s. Trễ và τ đo theo odom có thể lạc quan.
- **`dyn/go2_params_real.yaml`** (mới): ghi số đo, cờ `do_that` / `gia_dinh`, ngày 30/11/2026, điều kiện sân ngoài trời phẳng, pin 56 → 52 %.
  - **`dyn/go2_params.yaml` và `dyn/go2_params.py` KHÔNG sửa**, vì cả hai nằm trong `results/frozen_C1/SHA256SUMS_TEST`. Các file này được kiểm sha256 trong REPRODUCE.md, `deploy/verify_on_dog.sh` và `deploy/make_bundle.sh`.
  - Hàm lấy mẫu thay thế: `dyn/go2_real.py: sample()`.
- **Regime thăm dò `go2real`:** `research/go2real_fastsim.py`. Script chạy từ bản chụp đóng băng và thay `Sim.substep`; tuỳ chọn `G2R_LAG=go2` giữ τ/trễ giả định. Không sửa file đóng băng.
- **THĂM DÒ DEV** (205 thế giới, C1/B1), regime go2real: `results/DEV_g2r_L{1,2,3}` **đầy đủ**. Tổng hợp ở `results/DEV_g2r_summary.txt`.

  | Mức | C1 | B1 | C1 − B1 (p) | Regime go2 giả định (§10) |
  |---|---|---|---|---|
  | 1 | 86,3 % | 82,9 % | +3,4 (0,36) | +7,3 |
  | 2 | 94,1 % | 90,2 % | +3,9 (0,17) | +5,4 |
  | 3 | 95,1 % | 92,2 % | +2,9 (0,26) | +6,8 |

  - Gộp 3 mức theo thế giới: +3,4 điểm [0,0; 6,7], p = 0,051. Regime go2 giả định: +6,5 [3,3; 9,8], p = 0,0002.
  - Phương án `go2real-lag` (τ/trễ giả định), **chỉ mức 1 đầy đủ**: C1 84,9 %, B1 77,6 %, +7,3 (p = 0,036).
  - **Đọc sơ bộ:** chênh lệch C1 − B1 phụ thuộc chủ yếu vào giả định độ trễ, ít phụ thuộc vào phần tĩnh.

## 2. Đang dở / đã dừng
- `results/DEV_g2rlag_L2`: **chưa đủ** (dừng giữa chừng, đã kill theo PID). `results/DEV_g2rlag_L3`: chưa chạy.
- Chưa viết §11 vào `research/REPORT_REALPREP.md`. Bản nháp gần đủ nằm ở `research/RESUME_DYN_s11_draft.md`; phần (e) còn chỗ trống `@@PROBE@@` để điền bảng ở mục 1.
- Chưa thêm dòng vào `research/LOG.csv`. Chưa sửa mục 10 phần Limitations của `results/paper_package/MANUSCRIPT.md`.

## 3. Bước tiếp theo (lệnh)
1. Chạy tiếp phương án lag. Có thể chạy lại cả mức 1, vì fastsim bỏ qua các lượt đã có trong csv:
   ```
   cd ~/Documents/Go2_assitant
   nohup bash research/g2r_lag_run.sh > results/DEV_g2rlag_run.log 2>&1 &
   ```
2. Tổng hợp:
   ```
   for L in 1 2 3; do venv/bin/python research/db_analyze.py spd_L$L g2r_L$L g2rlag_L$L; done
   venv/bin/python research/g2r_pool.py spd g2r g2rlag
   ```
3. Điền phần (e) vào bản nháp, rồi chép vào cuối `research/REPORT_REALPREP.md` thành §11.
4. Thêm 3 dòng vào `research/LOG.csv`: (i) khớp mô hình; (ii) thăm dò go2real; (iii) thăm dò go2real-lag.
5. Viết lại mục 10 phần Limitations trong MANUSCRIPT.md bằng tiếng Anh, ngắn gọn, với các số sau:
   - Độ lệch và ngưỡng ở mục 1.
   - Sai số 2 s: 0,049 so với 0,093 m.
   - Trễ/τ chưa tách được khỏi odom; trên 0,6 m/s là ngoại suy.
   - Kết quả thăm dò go2real so với go2real-lag.
6. Khi có thang odom từ LiDAR: chạy lại `dyn/fit_real2.py dyn ... --scale <mới> --boot 100` (lệnh đầy đủ ở đầu `dyn/results/fit2_s123.log`; có thêm `--jobs 12`).

## 4. Tệp đã thay đổi
- **Mới:**
  - `dyn/fit_real2.py`, `dyn/go2_real.py`, `dyn/go2_params_real.yaml`
  - `dyn/results/fit2_s123.json`, `dyn/results/fit2_s123.log`, `dyn/results/static_s123.json`
  - `research/go2real_fastsim.py`, `research/g2r_run.sh`, `research/g2r_lag_run.sh`, `research/g2r_pool.py`
  - `research/RESUME_DYN.md`, `research/RESUME_DYN_s11_draft.md`
  - `results/DEV_g2r_L{1,2,3}` (+ .log), `results/DEV_g2r_run.log`, `results/DEV_g2rlag_L{1,2}` (+ .log, L2 dở), `results/DEV_g2rlag_run.log`, `results/DEV_g2r_summary.txt`
- **Sửa:** `research/db_analyze.py`, chỉ một dòng: đọc thêm thư mục `results/DEV_g2r*`, tương thích ngược.
- **Không sửa:** file đóng băng, dữ liệu .npz thô, `dyn/fit_real.py`, `dyn/go2_params.*`.
