# RESUME_C2 — điểm tiếp tục của agent ALGO (C2), cập nhật 01/12/2026 08:25

## Đã xong
- Bộ bọc `research/c2/c2_fastsim.py` (không sửa tệp đóng băng): cấu hình `c2...` → `research/c2/nav_c2.py`; thẻ `~stop`, `~stop2`, `~stopm`, `~stopv` → `deploy/stop_guard.py`; `C2_PERC=l1` = nhận thức người kiểu L1 (P0); `C2_TRACE`, `C2_GLOG`.
- Kiểm tra từng bit: C1 qua bộ bọc và `c2` không cờ mới trùng `results/DEV_g2rmeas_L1` (44/44 lượt); `cal` với `cb=0` trùng C1.
- Hiệu chỉnh P0: `C2_PR=1.8 C2_POFF=0.3 C2_PON=0.5` → khoảng cách xác nhận trung vị 1,63 m, đoạn bám liên tục trung vị 1,4 s (mục tiêu 1,6 m / 1,3 s, REPORT_REALPREP §8).
- Chẩn đoán nhận thức bình thường (`research/c2/diag.py`, `diag_trace.py`, `diag_motion.py`, `step0.py`).
- Kết quả P0 (`results/DEV_c2p0_L{1,2,3}`): C1 − B1 gộp +12,5 [+8,8; +16,3]; `~stop` (chế độ pass) làm C1 giảm 10,4 điểm.

## Đang chạy (01/12 08:20, `research/c2/master1.sh`, nhật ký `research/c2/master1.log`)
Máy khởi động lại lúc khoảng 21:05 ngày 30/11: `DEV_c2n_L3` dừng ở 258/410 lượt (fastsim tự bỏ qua lượt đã có, chạy tiếp được); vết trong scratchpad bị xoá, nay ghi vào `results/c2_traces/` (tái lập được, tất định).
Thứ tự:
1. `research/c2/batchA.log`: `~stop` ở nhận thức bình thường → `results/DEV_c2n_L*`.
2. `research/c2/batchA2.log`: `~stopm` ở P0 → `results/DEV_c2p0m_L*`.
3. Vết P0 (thư mục scratchpad, `trace_p0.sh`) cho Bước 0 ở mức 1 và 3.
4. `research/c2/batchB.log`: ứng viên C2 (mem, tent, esc, cal, vis) và 5 biến thể B1 ở P0 → `results/DEV_c2B_L*`, `results/DEV_b1B_L*`.

## Việc còn lại
- Phân tích: `venv/bin/python research/c2/analyze.py --dirs <thư mục> --pairs "A|B"`.
- Bước 0 trên vết P0: `research/c2/step0.py <thư mục vết> <mức> 0.3`.
- Kết hợp cờ tốt nhất + lớp dừng, kiểm ở nhận thức bình thường, regime `go2` và CHAMP; đo thời gian (`research/c2/bench.py`).
- Viết `research/REPORT_C2.md`, thêm dòng vào `research/LOG.csv`.

## Cập nhật 01/12 09:10
- `~stop` (chế độ pass) và `~stopm` (chỉ dừng khi không mẫu tránh va nào an toàn), P0 mức 1–3: C1 giảm 10,4 / 9,3 điểm gộp; B1 giảm 1,1 / 0,8 (không ý nghĩa).
  Nhận thức mặc định: `~stop` C1 −4,1, B1 −2,4. Va chạm khi robot đang chạy giảm mạnh, va chạm khi robot đứng yên tăng.
- Chỉnh lớp dừng ở P0 mức 1 (C2_GUARD): gA (sig_v 0, lề 0, H 0,6/1,0 s) C1 −4,9, B1 +0,5; gB (0,5/0,8 s) C1 −4,7 (chạy dở 172 thế giới); gC C1 −6,3;
  gD = gA + kiểm tra cả chuỗi kế hoạch của bộ điều khiển (plan=1): C1 −4,9, B1 0,0. gE đang chạy.
- Hàng đợi hiện tại: `research/c2/master4.sh` (nhật ký `master4.log`): vết P0 mức 1, 3 → gD ở P0 mức 2–3 và nhận thức mặc định mức 1–3 → vòng B.

## Cập nhật 01/12 10:45
- Bước 0 trên P0 (`results/c2_traces/trp0_L{1,3}`, `research/c2/step0.py`, `never.py`): va người của C1 ở mức 1 / 3: chưa bao giờ được xác nhận
  51/73 và 36/53 (trong đó mất vết ngay trước khi chạm 26 và 15), không tránh được 4 và 4, tránh được nhưng bỏ lỡ 18 và 13. B1: 28/9/60 và 28/11/35.
- Lớp dừng gD (sig_v 0, lề 0, H 0,6/1,0 s, kiểm cả chuỗi kế hoạch): P0 C1 −3,4 (p 0,0001), B1 +1,1; nhận thức mặc định C1 −0,5, B1 +0,3 (không ý nghĩa), va khi đang chạy giảm mạnh.
- Vòng B (P0, mức 1–3): mem −0,2; tent +0,3; esc −0,3; cal −1,5; vis +0,8 so với C1 (đều không ý nghĩa). B1 5 biến thể: −0,8 … +2,6 (không ý nghĩa).
- Đang chạy `research/c2/master5.sh` (vòng C: 5 biến thể tham số của C1/nhớ mạnh, 5 biến thể B1). Kế tiếp: chọn C2, kiểm regime go2/CHAMP, đo thời gian.

## Cập nhật 01/12 12:50 — HOÀN TẤT
- Vòng C: không biến thể nào hơn C1 có ý nghĩa (−1,8 … +1,1). B1 thêm 5 biến thể (−1,5 … +2,0).
- C2 chọn: `c2+geo-haz+gcv+mem+tent~t3~nl~cs:ppl=32;ppl_len=0.5;gw=1.0;mem=2.5`; bản có lớp dừng: thêm cờ `+stop` (gD bên trong).
  Kiểm không thụt lùi: P0 +1,1 so với C1; nhận thức mặc định +2,3 (p 0,031, chưa hiệu chỉnh); go2 giả định −0,5; CHAMP +3,4. Thời gian bước bằng C1 (p95 8,9 ms).
- Lớp dừng triển khai đề xuất: `deploy/stop_guard.py`, `StopGuard(mode="min", v2=True, sig_v=0, m_ppl=0, h_chosen=0.6, h_opt=1.0, plan=1)`.
- LOG.csv: 49 dòng ALGO-C2. Báo cáo gửi coordinator (agent không được ghi tệp REPORT; coordinator lưu thành research/REPORT_C2.md).
- `results/c2_traces/` (vết, tái lập được) có thể xoá khi cần chỗ.
