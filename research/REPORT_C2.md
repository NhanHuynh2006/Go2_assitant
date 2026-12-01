# REPORT_C2 — bộ lập kế hoạch cục bộ C2 cho thân Go2 phản ứng nhanh (agent ALGO, 30/11–01/12/2026)

*Tệp do coordinator lưu ngày 01/12/2026 theo yêu cầu của người dùng, từ nội dung báo cáo bàn giao của agent ALGO (agent không được phép ghi tệp báo cáo). Các số liệu chính ở §0, §3 và §4 đã được coordinator tính lại độc lập từ tệp CSV thô và khớp.*

Toàn bộ số liệu là fastsim DEV: seed 0–299, `--crowd-only` (205 thế giới có người), một lượt mỗi thế giới, ghép cặp theo thế giới. Động học robot thực `go2real-meas`: phần tĩnh M7, trễ U(0,04; 0,06) s, τ U(0,02; 0,05) s (REPORT_REALPREP §11e). Mức tốc độ 1–3 theo `deploy/speed_level.py`. Phép so gộp ba mức: lấy trung bình theo thế giới, kiểm bằng hoán vị dấu (100 000 lần) và KTC 95 % bootstrap. Từng mức dùng McNemar chính xác. Holm áp dụng trong mỗi họ. Không chạy seed VAL, seed TEST hay Gazebo. Không sửa tệp đóng băng: mọi thay đổi nằm trong tệp mới và được nạp qua `research/c2/c2_fastsim.py`.

## 0. Tóm tắt
1. **Nhận thức kiểu L1 (P0) đảo ngược kết luận "lợi thế của C1 biến mất trên thân nhanh".**
   - Với nhận thức mặc định của fastsim (tầm 5,5 m), C1 − B1 = +2,4 [−0,5; +5,5], p = 0,13.
   - Với P0 (xác nhận ở khoảng 1,6 m, vết đứt quãng, mù phía sau), C1 − B1 = **+12,5 [+8,8; +16,3]**, p < 1e-4.
   - Trong P0, đi nhanh hơn vẫn cho thành công cao hơn (C1 63/72/74 %, B1 52/56/64 % ở mức 1/2/3).
2. **Bước 0.** Trong P0, phần lớn va người của C1 thuộc nhóm "không được xác nhận lúc chạm": 51/73 ở mức 1 và 36/53 ở mức 3, trong đó 26 và 15 lượt là mất vết ngay trước khi chạm. Chỉ 4 lượt mỗi mức không tránh được kể từ lúc xác nhận. Với nhận thức mặc định, gần như mọi va chạm đều "tránh được nhưng bị bỏ lỡ".
3. **Lớp dừng dùng chung `~stop` (gD).**
   - Nhận thức mặc định: thành công không đổi (C1 −0,5; B1 +0,3; không ý nghĩa). Va chạm khi robot đang chạy giảm từ 41 xuống 26 (C1) và từ 61 xuống 25 (B1). Tỉ lệ va chạm "không lỗi" (robot đứng yên lúc chạm) tăng từ 32 % lên 59 % (C1) và từ 14 % lên 64 % (B1).
   - P0: C1 giảm 3,4 điểm (p = 1e-4), B1 không đổi (+1,1).
   - Quy tắc nguyên văn "dừng khi lệnh không an toàn mà dừng thì an toàn" làm C1 giảm 10,4 điểm trong P0.
4. **Ứng viên C2.** Mười biến thể đã thử: không biến thể nào hơn C1 có ý nghĩa thống kê (−1,8 … +1,1 điểm). C2 được chọn (`mem+tent`) tương đương C1 trên DEV:
   - P0: +1,1 [−1,8; +4,1].
   - Nhận thức mặc định: +2,3 [+0,5; +4,2], p = 0,031 chưa hiệu chỉnh.
   - regime `go2`: −0,5. CHAMP: +3,4.
   - Thời gian một bước bằng C1.
   - Kết luận trung thực: **DEV không ủng hộ giả thuyết C2 hơn C1.** Đóng góp có giá trị là phép đo P0, lớp dừng và bằng chứng C1 hơn B1 khi nhận thức tầm ngắn.

## 1. Công cụ và kiểm tra tương thích
- `research/c2/c2_fastsim.py` bọc một trong ba bộ bọc thăm dò sẵn có: `go2real_fastsim.py`, `db_fastsim.py`, hoặc fastsim của bản chụp.
  - Cấu hình bắt đầu bằng `c2` được tạo bởi `research/c2/nav_c2.py` (lớp con của PRISM3).
  - Các thẻ `~stop`, `~stop2`, `~stopm`, `~stopv` bọc lệnh cuối của mọi bộ điều khiển bằng `deploy/stop_guard.py`. Tham số lớp dừng đặt qua biến `C2_GUARD`.
  - `C2_PERC=l1` bật P0. `C2_TRACE` ghi vết từng lượt.
- Kiểm tra từng bit:
  - C1 chạy qua bộ bọc, và `c2` không có cờ mới, trùng `results/DEV_g2rmeas_L1` (44/44 lượt).
  - `cal` với hệ số 0 trùng C1 (22/22).
  - Chạy lại có ghi vết trùng 820/820 lượt (nhận thức mặc định) và 410/410 lượt mỗi mức (P0).
  - C1 qua bộ bọc `db` trùng `results/DEV_spd_L1` (22/22).

## 2. Chẩn đoán với nhận thức mặc định (go2real-meas)
- Va người của C1, gộp ba mức (60 lượt):
  - Robot chậm lúc chạm: trung vị 0,11 m/s; 29/60 lượt dưới 0,1 m/s.
  - Không lỗi (at_fault = 0): 47 %.
  - Người không chú ý: 67 %.
- Va người của B1 (71 lượt): robot nhanh lúc chạm (trung vị 0,65 m/s), lỗi do robot 82 %.
- Vết mức 1 (`diag_trace.py`, `diag_motion.py`):
  - C1 xác nhận người gây va 3,15 s trước khi chạm (trung vị), ở khoảng cách 2,3 m.
  - Trong 3 s cuối, C1 lùi 44 % thời gian (B1 28 %). Tốc độ lùi tối đa chỉ 0,2 m/s.
  - Lệnh rơi vào cổng dáng bước gần như không xảy ra (trung vị 0 %).
- Bước 0 (`step0.py`): phát lại 113 phương án (dừng, 96 mẫu nguyên thuỷ, 16 mẫu quay rồi tiến) với động học M7 và trễ 0,05 s, từ trạng thái lúc xác nhận (+0,3 s phản ứng), so với quỹ đạo thật của mọi người.

  | Mức | Cấu hình | Tránh được nhưng bỏ lỡ | Không tránh được | Không xác nhận |
  |---|---|---|---|---|
  | 1 | C1 | 25 | 0 | 7 |
  | 1 | B1 | 30 | 2 | 2 |
  | 2 | C1 | 7 | 0 | 7 |
  | 2 | B1 | 17 | 0 | 5 |

- Hạn chế: quỹ đạo người lấy từ lượt thật (người chú ý có phản ứng với robot), nên đây chỉ là xấp xỉ phản thực.

## 3. P0: nhận thức người kiểu L1
- Cơ chế (bản sao `Sim.sense`, chỉ đổi tia trúng người):
  - Người chỉ được thấy trong tầm R(góc): 1,8 m phía trước (|góc| ≤ 120°), 0 phía sau (|góc| ≥ 150°), nội suy tuyến tính ở giữa.
  - Khả năng thấy từng người theo xích Markov bật/tắt mỗi lần quét (P_tắt 0,3; P_bật 0,5).
  - Tắt D435i (`use_depth=False`, như `real_trial --no-depth`). Vật tĩnh không đổi.
  - Tần số quét giữ 5 Hz của fastsim (chậm hơn 7,7 Hz của L1; thiên về bảo thủ).
- Hiệu chỉnh (`perc_calib.py`, C1 mức 1, seed 0–60) trên 6 bộ tham số. Bộ được chọn cho khoảng cách xác nhận trung vị 1,63 m và đoạn bám liên tục trung vị 1,4 s. Mục tiêu REPORT_REALPREP §8 là 1,6 m và 1,3 s, đo khi robot đứng yên; trong fastsim robot di chuyển.
- Kết quả (205 thế giới, mức 1/2/3):

  | Cấu hình | Mức 1 | Mức 2 | Mức 3 | Va người (chạy / đứng yên, gộp) |
  |---|---|---|---|---|
  | C1 | 63,4 % | 71,7 % | 74,1 % | 173 / 11 |
  | B1 | 52,2 % | 55,6 % | 63,9 % | 257 / 4 |

  C1 − B1: +11,2 / +16,1 / +10,2 (p = 0,001 / < 0,001 / 0,002); gộp +12,5 [+8,8; +16,3].
- Bước 0 trong P0:

  | Mức | Cấu hình | Không xác nhận (mất vết ngay trước khi chạm) | Không tránh được | Tránh được nhưng bỏ lỡ | Thời gian / khoảng cách lúc xác nhận |
  |---|---|---|---|---|---|
  | 1 | C1 | 51 (26) | 4 | 18 | 1,05 s / 1,27 m |
  | 1 | B1 | 28 | 9 | 60 | 0,70 s / 1,47 m |
  | 3 | C1 | 36 (15) | 4 | 13 | 0,80 s / 1,10 m |
  | 3 | B1 | 28 | 11 | 35 | 0,55 s / 1,37 m |

- Đọc kết quả:
  - Trong P0, phần còn lại của C1 chủ yếu là giới hạn nhận thức.
  - Ngưỡng 30 % "tránh được nhưng bỏ lỡ" để thử tấm chắn có cam kết (LIT ý 3) không đạt với C1 (khoảng 25 %), nhưng đạt với B1.
  - Phép tính tay của LIT ("nhanh hơn thì nguy hiểm hơn với L1") không được xác nhận trong fastsim. Lý do khả dĩ: người không chú ý (30 %) đâm vào robot đứng yên hoặc đi chậm. Kết luận này không thay cho đo trên robot thực.

## 4. Lớp dừng an toàn dùng chung `~stop` (yêu cầu người dùng 30/11)
- `deploy/stop_guard.py` (Python 3.8, chỉ numpy; `py38check` đạt). Đặt sau bộ điều khiển đóng băng, trước `~cs`. Dùng giống hệt cho C1, B1 và C2.
- Dự đoán người: vận tốc không đổi. Thân robot: hai đĩa như MPPI. Mô hình đáp ứng: trễ 0,07 s, τ đi 0,10 s, τ dừng 0,28 s (quãng dừng 0,28 s × v0, cận trên theo REPORT_DYN).
- Biến thể được chọn **gD**, chế độ "min":
  - Lệnh bị coi là không an toàn khi giữ cả chuỗi kế hoạch của bộ điều khiển thì chạm người trong 0,6 s.
  - Robot dừng (lệnh 0) **chỉ khi** không mẫu nào trong 96 mẫu tránh va an toàn trong 1,0 s (va chạm được tính là không tránh được).
  - Nếu robot đã sát người thì chỉ tính là chạm khi khoảng hở còn giảm thêm. Điều này tránh khoá robot đứng cạnh người.
  - Có độ trễ (hysteresis) và cho phép đi tiếp ngay khi có phương án an toàn.
- Bảy biến thể đã thử, mỗi biến thể áp dụng cho cả C1 và B1. Bảng dưới là P0 mức 1, đổi so với cấu hình không lớp dừng:

  | Biến thể | C1 | B1 |
  |---|---|---|
  | pass bản 1 | −15,1 | −2,9 |
  | min mặc định | −14,6 | −3,4 |
  | gA (H 0,6/1,0 s) | −4,9 | +0,5 |
  | gB (H 0,5/0,8 s) | −4,4 | +0,5 |
  | gC (σ 0,05; H 0,8/1,2 s) | −6,3 | +1,0 |
  | **gD** (= gA + kiểm cả chuỗi kế hoạch) | −4,9 | 0,0 |
  | gE (tham số mặc định + kế hoạch) | −12,2 | −1,0 |

  Đọc kết quả: tầm dự đoán dài và phồng bán kính làm tăng phán đoán sai "không tránh được". Trong các thế giới có kích hoạt dừng (bản min mặc định), C1 tự đi thành công 62/110 lượt nhưng có lớp dừng chỉ còn 32/110.
- gD ở mọi mức:

  | Regime | Cấu hình | Đổi thành công | Va khi chạy | Va khi đứng yên |
  |---|---|---|---|---|
  | Nhận thức mặc định | C1 | −0,5 [−1,8; +0,8] | 41 → 26 | 19 → 38 |
  | Nhận thức mặc định | B1 | +0,3 [−0,8; +1,5] | 61 → 25 | 10 → 44 |
  | P0 | C1 | −3,4 [−5,2; −1,8], p = 1e-4 | 173 → 139 | 11 → 66 |
  | P0 | B1 | +1,1 [−0,8; +3,1] | 257 → 149 | 4 → 105 |

  Trong P0, C1~stop − B1~stop = +8,0 [+4,6; +11,5].
- Thời gian lớp dừng: nhánh nặng nhất 0,5 ms mỗi chu kỳ. Lớp dừng kích hoạt khoảng 0,2–0,8 lần mỗi lượt.
- Hạn chế: trong fastsim, cả người không chú ý lẫn người chú ý vẫn va vào robot đứng yên. Ngoài đời, người thường tránh robot đã dừng, nên con số thành công có thể đánh giá thấp lợi ích của lớp dừng.
- **Đã áp dụng** thành sửa đổi #5 trong `audit/REAL_PREREG.md` (coordinator, 01/12): `GD_PARAMS` trong `deploy/stop_guard.py`; `real_trial.py --stop`, `dog_agent.py --stop`, chế độ robot thực của Studio bật mặc định khi cho phép chuyển động.

## 5. Ứng viên C2 (P0, mức 1–3, so với C1 ghép cặp)
- Cờ mới trong `research/c2/nav_c2.py`:

  | Cờ | Mô tả |
  |---|---|
  | `mem` | Giữ vết người vừa mất (c2_mem s), dự đoán vận tốc không đổi, đưa vào rủi ro geo với trọng số c2_gw. |
  | `tent` | Đưa vết tạm có chuyển động của tracker (chưa xác nhận) vào rủi ro geo; không sửa tracker dùng chung. |
  | `esc` | 16 mẫu "quay về hướng thoát rồi tiến hết tốc". |
  | `cal` | Phồng bán kính rủi ro theo phân vị 80 % của sai số dự đoán vận tốc không đổi, đo trực tuyến. |
  | `vis` | Chi phí mềm khi tốc độ vượt giới hạn an toàn thụ động ứng với tầm xác nhận 1,6 m (khoảng 0,62 m/s). |
  | `stop` | Lớp dừng gD bên trong C2, dùng danh sách người của C2 gồm cả vết nhớ và vết tạm. |
  | `gm`, `lift`, `arg` | Đã cài nhưng không chạy trên toàn bộ DEV, vì chẩn đoán cho thấy cổng dáng bước không phải nguyên nhân. |

- Vòng B, gộp ba mức: mem −0,2; tent +0,3; esc −0,3; cal −1,5; vis +0,8.
- Vòng C: ppl_len 0,8: −1,0; g_len 0,25: −1,8; w_geo 80: +0,8; g_tau 2,0: −0,2; mem+tent (gw 1,0; mem 2,5 s): **+1,1** [−1,8; +4,1].
- Holm trong họ 10 biến thể: không biến thể nào có ý nghĩa.
- **C2 chọn** (cơ chế nhắm đúng nhóm "mất vết ngay trước khi chạm", và có số DEV cao nhất):
  `c2+geo-haz+gcv+mem+tent~t3~nl~cs:ppl=32;ppl_len=0.5;gw=1.0;mem=2.5`. Bản triển khai thêm `+stop`.

  | So sánh | Chênh (điểm) |
  |---|---|
  | P0: C2 − C1 | +1,1 [−1,8; +4,1] |
  | P0: C2 − B1 | +13,7 [+10,1; +17,2] |
  | P0: C2 − B1 chỉnh tốt nhất (ppl_len 0,3) | +11,1 [+7,2; +15,1] |
  | P0: C2+stop − C1~stop | +1,0 [−2,0; +3,9] |
  | P0: C2+stop − B1~stop | +8,9 [+5,5; +12,5] |
  | P0: C2+stop − C2 | −3,6 [−5,7; −1,6] |
  | Nhận thức mặc định: C2 − C1 | +2,3 [+0,5; +4,2], p = 0,031 (Holm 0,13) |
  | Nhận thức mặc định: C2 − B1 | +4,7 [+2,0; +7,5] |
  | Nhận thức mặc định: C2+stop − C1~stop | +0,2 |
  | regime `go2` giả định (vùng chết cổng): C2 − C1 | −0,5 [−2,8; +1,6] |
  | CHAMP (giới hạn mức 0): C2 − C1 | +3,4 [−2,0; +8,8] |

  Không có regime nào cho thấy C2 kém C1 quá 1 điểm.
- Chỉnh B1 với cùng ngân sách (10 biến thể, P0, gộp ba mức):
  - Vòng B: ppl 32: 0,0; ppl 150: +0,7; ppl_len 0,8: −0,8; ppl_len 0,3: +2,6; sig ×1,5: +1,3.
  - Vòng C: (ppl 200; ppl_len 0,8): −0,3; ppl_len 1,0: −1,5; T 36: −0,2; K 1200: +2,0; (ppl 150; ppl_len 0,8; sig ×1,5): −0,5.
  - Không biến thể nào có ý nghĩa.
- **Quyết định của coordinator (01/12):** không dùng dải seed mới cho C2, vì DEV không ủng hộ C2 hơn C1. Thí nghiệm tiếp tục với C1 đã đóng băng.

## 6. Ngân sách chỉnh và thời gian tính
- Số cấu hình đã thử:

  | Nhóm | Số cấu hình |
  |---|---|
  | Biến thể bộ lập kế hoạch C2 | 10 (+1 bản có lớp dừng, +2 lượt kiểm khói) |
  | Biến thể B1 | 10 |
  | Lớp dừng (áp dụng cho cả C1 và B1) | 7 |
  | Hiệu chỉnh P0 | 6 |

  Ghi tại `research/LOG.csv`, agent ALGO-C2, 49 dòng.
- Thời gian `ctrl.step` trên laptop (P0 mức 3, 9 thế giới, một tiến trình): C1 p95 8,9 ms, C2 8,8 ms, C1~stop 9,1 ms, C2+stop 8,9 ms, B1 8,6 ms. Tỉ số C2/C1 bằng 1,0.

## 7. Dự thảo đăng ký trước cho phép kiểm khẳng định của C2 (chưa chạy, không khuyến nghị chạy)
- **Khuyến nghị:** DEV không ủng hộ "C2 hơn C1", nên không nên dùng dải seed mới cho phép kiểm C2 > C1. Nếu vẫn kiểm:
- **Seed:** 1000 thế giới có người đầu tiên tính từ seed 3000 (khoảng 3000–4450). Chưa thư mục kết quả nào dùng dải 2400–99999.
- **Cấu hình:** C2+stop (mã đóng băng bằng sha256), C1~stop và B1~stop (cùng `stop_guard.py` gD), C1, B1.
- **Regime chính:** go2real-meas + P0 (C2_PR 1,8; C2_POFF 0,3; C2_PON 0,5), mức 1–3, `--crowd-only`, một lượt.
- **Chỉ số chính:** thành công, gộp ba mức theo thế giới.
- **Phép so** (Holm trong họ 2):
  - H1: C2+stop − B1~stop > 0. Hoán vị dấu hai phía, 200 000 lần. Độ lệch chuẩn theo thế giới trên DEV là 0,26, nên cỡ mẫu cho sức mạnh 80 % ở chênh +5 điểm là 209 thế giới.
  - H2: không kém, C2+stop − C1~stop > −2 điểm (cận dưới KTC 95 % một phía). Độ lệch chuẩn là 0,21; cỡ mẫu cho sức mạnh 80 % là 689 thế giới nếu chênh thật bằng 0, và 306 nếu chênh thật bằng +1.
- **Phụ:** nhận thức mặc định; tỉ lệ va không lỗi; thời gian đi.
- **Quy tắc dừng:** cỡ mẫu cố định, không phân tích giữa chừng. Quy tắc EXC như PREREG_TEST §5.
- **Kiểm tra trước khi chạy:** sha256 của `research/c2/{c2_fastsim.py, nav_c2.py}`, `deploy/stop_guard.py`, `research/go2real_fastsim.py`, `dyn/go2_real.py`, `dyn/results/fit2_s123.json`. Thư mục đầu ra phải rỗng.

## 8. Hạn chế
- Mọi kết quả là fastsim DEV; P0 là xấp xỉ.
  - Tần số quét 5 Hz, Markov theo người, tham số hiệu chỉnh khi robot di chuyển.
  - Robot thực có thể có bóng ma vết khác mô phỏng.
- Mô hình người trong fastsim (30 % người không chú ý, người chú ý vẫn va vào robot đứng yên) làm lớp dừng bất lợi hơn có lẽ so với ngoài đời.
- Bước 0 dùng quỹ đạo người thật của lượt đó, chưa phải phản thực đầy đủ.
- Chưa có vết của C2 để báo khoảng cách xác nhận và thời gian tới khi chạm.
- Giấy phép: chỉ dùng numpy và mã tự viết.

## 9. Tệp
- Mã: `research/c2/` (bộ bọc, C2, chẩn đoán, phân tích, kịch bản chạy), `deploy/stop_guard.py`.
- Kết quả: `results/DEV_{c2p0,c2n,c2p0m,c2p0gA..gE,c2ngD,c2B,b1B,c2C,b1C,c2Fp,c2Fn,c2Fg,c2Fc}*`; vết: `results/c2_traces/` (tái lập được, không đưa vào git).
- Điểm tiếp tục: `research/RESUME_C2.md`.
