# LIT2 — Khảo sát tài liệu cho biến thể C2: MPPI an toàn hơn trên thân robot phản ứng nhanh, nhận thức tầm ngắn (30/11/2026)

Agent LIT. Tài liệu này bổ sung cho `research/LIT.md`, `research/REPORT_OSS.md`, `research/REPORT_ALGO.md` và `refs.bib`.
Các bài đã có trong những tệp đó chỉ được nhắc lại khi cần so sánh. **Không chạy mô phỏng nào, không sửa mã, không dùng seed DEV/VAL/TEST.**
Có một phép tính tay (mục 1.2) bằng các số đo đã có trong `REPORT_REALPREP.md` §8 và §11.
Tài liệu tham khảo mới nằm trong `results/paper_package/refs_lit2.bib` (43 mục, mọi DOI được phân giải qua doi.org/Crossref, mọi mã arXiv được kiểm qua arXiv API ngày 30/11/2026).

Ký hiệu mức đọc (giống LIT): **[KQ]** đã đọc phương pháp và bảng kết quả (bản HTML); **[PP]** đã đọc phần phương pháp; **[TT]** chỉ đọc tóm tắt hoặc siêu dữ liệu.
Bài năm 2026 phần lớn là preprint chưa phản biện. Mọi "tác động kỳ vọng" dưới đây là **ước đoán** cho tới khi có thí nghiệm DEV.

---
## 0. Kết luận ngắn

1. **Cơ chế khiến lợi thế của C1 giảm trên thân nhanh.** Khi trễ + hằng số thời gian còn 0,05–0,09 s, B1 phản ứng muộn nhưng vẫn kịp.
   Các thành phần "nhìn trước" của C1 (rủi ro có chiết khấu, mẫu tránh va nguyên thuỷ (evasive primitives)) có giá trị lớn nhất khi thân robot cần 1,8–2,6 s để thoát hành lang va chạm (LIT §1.3).
   Trên thân nhanh, ràng buộc chủ đạo chuyển từ **động học** sang **nhận thức**: người được xác nhận muộn, vết bị đứt quãng, phía sau bị mù.
2. **Với L1, va chạm đối đầu với người không chú ý gần như không tránh được bằng bất kỳ bộ lập kế hoạch nào** (mục 1.2, phép tính tay, chưa kiểm bằng mô phỏng).
   Xác nhận ở 1,6 m với trễ tổng 0,4 s chỉ để lại 0,13–0,66 s để lách ngang 0,54 m. Tầm xác nhận 2,5 m đủ để lách khi robot đi ≤ 0,6 m/s.
   Hệ quả: cải tiến C2 có giá trị nhất là các cải tiến **rút ngắn trễ nhận thức hiệu dụng** và **điều chỉnh vận tốc theo tầm nhìn**, không phải hàm chi phí phức tạp hơn.
3. **fastsim hiện lạc quan về nhận thức** (tracker thấy tới 5,5 m, 360°). Mọi ý tưởng ở mục 2 liên quan đến nhận thức sẽ cho tác động gần bằng 0 trong fastsim hiện tại.
   **Điều kiện tiên quyết P0:** thêm một chế độ nhận thức kiểu L1 vào fastsim (qua lớp bọc, không sửa tệp đóng băng) trước khi thử C2.
4. **Danh sách ưu tiên (mục 2):** (1) vết tạm có xác suất tồn tại và nối vết đứt; (2) giới hạn vận tốc theo tầm nhận thức theo từng hướng;
   (3) tấm chắn dự phòng có cam kết dùng chính các mẫu tránh va nguyên thuỷ; (4) bán kính bất định hiệu chỉnh trực tuyến theo tuổi vết (conformal thích nghi);
   (5) điều chỉnh trọng số rủi ro trực tuyến bằng bộ điều khiển conformal; (6) cải tiến lấy mẫu và giảm trễ chu kỳ cho tình huống kẹt; (7, ưu tiên thấp) dự đoán đa mô hình IMM.
5. **Bước 0 rẻ nhất, bắt buộc:** phân tích nhìn lại trên log DEV `go2real-meas` để tách va chạm thành "không tránh được kể từ lúc xác nhận" và "tránh được nhưng bị bỏ lỡ".
   Tỉ lệ này quyết định ý (1)–(2) (nhận thức) hay ý (3) (ra quyết định) có dư địa.

---
## 1. Chẩn đoán: vì sao C1 mất lợi thế trên thân nhanh

### 1.1 Số liệu đầu vào (REPORT_REALPREP)
- `go2real-meas` (trễ đo trực tiếp 0,04–0,09 s): C1 − B1 = +2,4 điểm [−0,3; +5,2], p = 0,12 (gộp ba mức tốc độ, 205 thế giới DEV).
  Với trễ giả định chậm (`go2real-lag`) chênh lệch vẫn là +6,7 điểm. Phần tĩnh đo thật (cổng dáng bước, độ dốc > 1) không làm mất lợi thế.
- Thất bại còn lại chủ yếu là va chạm với người, một phần là kẹt trong vật cản tĩnh dày.
- Robot thực với L1: người đang đi được xác nhận ở trung vị 1,6 m; vết tồn tại trung vị 1,3 s và bị đứt, sinh lại mỗi 1–2 s; phía sau bị mù; L1 7,7 Hz.

### 1.2 Ngân sách thời gian tránh va với L1 (phép tính tay, không phải mô phỏng)
Giả thiết: người tiến thẳng vào robot với 1,0 m/s (trung vị đo 1,04 m/s), không chú ý và không tránh robot. Khoảng cách tiếp xúc 0,54 m (nửa thân dài 0,32 m + bán kính người 0,22 m).
Trễ tổng T = 0,26 s (xác nhận) + ≤ 0,10 s (chu kỳ lập kế hoạch) + 0,05–0,09 s (thân) ≈ 0,40 s.
Thời gian còn lại sau trễ: t = (D − 0,54)/(v_r + v_h) − T. Độ dịch ngang cần thiết khoảng 0,54 m.

| Tầm xác nhận D | v_r = 0 | v_r = 0,3 | v_r = 0,6 | v_r = 1,0 m/s |
|---|---|---|---|---|
| 1,6 m (L1, §8) | 0,66 s → 0,30 / 0,53 m | 0,42 s → 0,19 / 0,33 m | 0,26 s → 0,12 / 0,21 m | 0,13 s → 0,06 / 0,10 m |
| 2,5 m | 1,56 s → 0,70 / 1,25 m | 1,11 s → 0,50 / 0,89 m | 0,82 s → 0,37 / 0,66 m | 0,58 s → 0,26 / 0,46 m |
| 4,0 m (gần fastsim) | 3,06 s → 1,38 / 2,45 m | 2,26 s → 1,02 / 1,81 m | 1,76 s → 0,79 / 1,41 m | 1,33 s → 0,60 / 1,06 m |

Mỗi ô ghi: thời gian còn lại → độ dịch ngang đạt được với vận tốc ngang hiệu dụng 0,45 m/s (vy thực ở lệnh 0,5, §11c) / 0,8 m/s (đi chéo với vx lớn, giả định lạc quan).
Bỏ qua gia tốc hữu hạn, nên các số là cận trên.

Điều kiện "an toàn thụ động" (robot đã dừng trước khi chạm; Fraichard và Asama 2004, Bouraine 2012 trong LIT): v_r·T + v_r²/(2a) + v_h·(T + v_r/a) ≤ D − 0,54.
Với D = 1,6 m, giới hạn là v_r ≤ 0,62 m/s (a = 2 m/s²) hoặc 0,81 m/s (a = 3,4 m/s², giá trị khớp từ odom và có thể lạc quan). Với D = 2,5 m, giới hạn là 1,3–1,7 m/s.

**Đọc kết quả:**
- Ở D = 1,6 m, lách khỏi người đối đầu chỉ khả thi khi robot gần như đứng yên và đi chéo nhanh. Ở mọi tốc độ ≥ 0,3 m/s là không khả thi.
- Mỗi 0,1 s trễ được rút ngắn tương đương khoảng 0,1–0,2 m tầm xác nhận (vận tốc tiếp cận 1–2 m/s).
- Mức tốc độ 3 (vx 1,0) trên robot thực với chỉ L1 **vi phạm** điều kiện an toàn thụ động ở hướng phía trước. Kết luận "nhanh hơn thì an toàn hơn" ở REPORT_REALPREP §10b dựa trên tầm nhìn 5,5 m của fastsim và không chuyển được sang L1.
- Giới hạn của phép tính: chỉ xét đối đầu, một người, người không phản ứng. Người chú ý tự tránh (70 % trong mô hình `base`), nên tỉ lệ va thực tế thấp hơn nhiều.

---
## 2. Danh sách ưu tiên cho C2

### P0 (điều kiện tiên quyết, không phải đóng góp): chế độ nhận thức kiểu L1 trong fastsim
- **Cơ chế.** Lớp bọc kiểu `research/go2real_fastsim.py`, không sửa `fastsim.py`. Giới hạn tầm của tracker theo hướng, thêm trễ xác nhận, xác suất đứt vết theo khoảng cách,
  và vùng mù phía sau. Hiệu chỉnh tham số bằng bản ghi `people10_20261129_170043` (xác nhận trung vị 1,6 m, tồn tại 1,3 s, 7,7 Hz).
- **Căn cứ.** Francis et al. 2025 (đã có trong `refs.bib`) yêu cầu kiểm định với trường hợp biên. Aslam et al. 2025 cho thấy chỉ số vòng hở và vòng kín không khớp trên robot thực.
  REPORT_ALGO §2 cho thấy trong fastsim, "tầm và trễ xác nhận gần như không ảnh hưởng". Kết luận này đúng với tầm 4–5,5 m, nhưng chưa được kiểm ở 1,6 m.
- **Thí nghiệm DEV tối thiểu.** C1 và B1, `go2real-meas`, mức 1–3, 205 thế giới DEV. So tỉ lệ thành công, tỉ lệ va người và phân bố khoảng cách lúc xác nhận với bản ghi thực.
  Nếu C1 − B1 đổi dấu hoặc tỉ lệ va tăng mạnh, câu hỏi C2 phải đặt lại trên chế độ này.

### Bước 0 (bắt buộc, ~0,5 ngày): phân loại va chạm theo khả năng tránh
- Trên log DEV `go2real-meas` (và chế độ P0 khi có), với mỗi lượt va người: (a) thời điểm vết người gây va được xác nhận lần đầu; (b) phát lại 96 mẫu tránh va nguyên thuỷ
  từ trạng thái robot tại thời điểm đó, với quỹ đạo **thật** của người (nhìn lại, oracle).
- Phân loại: "không tránh được kể từ xác nhận" (không mẫu nào thoát) / "tránh được nhưng bỏ lỡ" / "không bao giờ được xác nhận".
- Cách dùng: nhóm thứ nhất và thứ ba lớn → ưu tiên ý (1)–(2). Nhóm thứ hai lớn → ưu tiên ý (3)–(5).
- Căn cứ: khái niệm trạng thái va chạm không tránh được (Fraichard và Asama 2004). LIT §4 đã đề xuất at-fault phản thực; bước này là phiên bản rẻ hơn.

### Ý 1 — Vết tạm có xác suất tồn tại và nối vết đứt (xếp hạng 1)
- **Cơ chế.** Thay ngưỡng xác nhận cứng (2 lần quét) bằng xác suất tồn tại p_e của từng vết, cập nhật Bayes theo số lần thấy, kích thước cụm và bằng chứng "điểm rơi vào ô trống" (kiểu IPDA).
  Đưa mọi vết có p_e > p_min vào rủi ro geo với trọng số p_e và phân bố vận tốc rộng (trước khi ước lượng được vận tốc).
  Đồng thời nối vết bị đứt trong 1–2 s (cổng liên kết theo dự đoán CV và vận tốc tối đa của người) để vận tốc không bị khởi tạo lại.
- **Tài liệu.** Musicki, Evans, Stankovic, IEEE TAC 1994 (IPDA: xác suất tồn tại vết) [TT]; Plozza et al., IEEE SAS 2024 (tracker LiDAR 2D nhúng trên robot bốn chân, 20 Hz trên Xavier NX, MOTA 85,45 %) [TT];
  Mun et al., ICRA 2023 (suy luận người bị che từ hành vi người khác; trong mô phỏng đạt mức tránh va gần bằng quan sát đầy đủ) [TT]. Ý D của LIT (vết chưa xác nhận) là cùng hướng.
- **Tác động kỳ vọng.** Rút ngắn trễ hiệu dụng khoảng 0,13–0,26 s (một đến hai chu kỳ L1). Theo bảng 1.2, ở v_r = 0 thời gian lách tăng từ 0,66 lên 0,8–0,9 s; ngưỡng 0,54 m trở nên khả thi khi đi chéo.
  Giảm va người: ước đoán vài điểm phần trăm trong chế độ P0; **gần bằng 0 trong fastsim hiện tại**. Thời gian đi tăng nhẹ.
- **Chi phí tính.** Thuộc tracker (dùng chung), ~0 ms cho bộ lập kế hoạch; tracker thêm < 1 ms.
- **Rủi ro.** Bóng ma (đã gặp ở Gazebo và slalom) gây dừng/kẹt, tức đúng loại thất bại còn lại thứ hai. **Bắt buộc chạy cùng nhánh tĩnh.**
  Nếu thay đổi nằm trong tracker dùng chung thì B1 cũng hưởng lợi; để là đóng góp của C2, cần áp dụng p_e trong **hàm rủi ro** (C2) và giữ tracker chung không đổi, hoặc báo cáo cả hai.
- **DEV tối thiểu.** Chế độ P0, C1 so với C1 + p_e (3 mức p_min), 205 thế giới crowd + nhánh tĩnh 100 thế giới; tiêu chí: va người giảm, kẹt tĩnh không tăng quá 1 điểm.
- **Mức bằng chứng.** Trung bình: cơ chế rõ, nhưng không có bài nào đo tác dụng này trong bộ lập kế hoạch đám đông với LiDAR tầm ngắn.

### Ý 2 — Giới hạn vận tốc theo tầm nhận thức, theo từng hướng (xếp hạng 2)
- **Cơ chế.** Ước lượng tầm xác nhận hiệu dụng D(θ) theo hướng (phía trước ~1,6 m với L1, phía sau ≈ 0, bị che bởi vật tĩnh thì bằng khoảng cách tới mép che).
  Giả định một "người ảo" ở biên D(θ), đi về phía robot với v_h. Ràng buộc: thành phần vận tốc của mẫu theo hướng θ phải thoả điều kiện an toàn thụ động ở mục 1.2.
  Cài dưới dạng chi phí mềm trên mọi bước rollout (hoặc kẹp vmax theo cung hướng), không thêm mẫu.
- **Tài liệu.** Taş và Stiller, IEEE IV 2018 [PP]: giả định vật dừng ảo ở cuối tầm nhìn, ràng buộc cơ hội lên vị trí dừng μ + kσ ≤ s_vis − s_min (Eq. 9) và kiểm tầm nhìn đủ ở giao lộ (Eq. 16);
  Firoozi et al., IEEE TCST 2025 (OA-MPC) [KQ]: tập tới được xấu nhất từ mép che + ràng buộc dừng cuối; TurtleBot, 0,037 s/bước, chỉ có kết quả định tính;
  Park et al., RA-L 2023 [TT]: giới hạn tốc độ theo rủi ro của tác nhân ảo, báo cáo giảm va chạm và khó chịu; Marvel và Norcross 2017 [TT]: giám sát tốc độ và khoảng cách (SSM) trong cobot.
- **Khác lần thử `occ` trước.** `occ` (REPORT_ALGO R2.2) đặt người ảo ở mép che trong fastsim và thua C1 (84–90 % so với 93 %), vì fastsim gần như không có khoảng trống che khuất ở go2.
  Ý 2 khác ở chỗ dùng **tầm xác nhận của cảm biến**, kể cả khi không có vật che, và chỉ giới hạn vận tốc chứ không đặt chi phí khoảng cách quanh người ảo.
- **Tác động kỳ vọng.** Trên robot thực với L1: giảm va chạm do robot gây ra (at-fault) ở mức tốc độ 2–3; tăng thời gian đi ở hành lang hẹp. Trong fastsim hiện tại: gần bằng 0 hoặc âm (chỉ làm chậm).
- **Chi phí tính.** < 0,2 ms (một phép so sánh cho mỗi bước của 600 × 24 mẫu).
- **Rủi ro.** Đông cứng ở chỗ có nhiều mép che; chồng chéo với cơ chế "mức tốc độ" của người vận hành; dễ bị reviewer coi là kỹ thuật triển khai. Cần nêu rõ là ràng buộc trong MPPI.
- **DEV tối thiểu.** Chế độ P0, mức 2–3, C1 so với C1 + giới hạn; báo cáo va người, va at-fault, thời gian, kẹt. Thêm B1 + giới hạn để tách phần đóng góp.
- **Mức bằng chứng.** Mạnh về lý thuyết (ô tô, cobot), chưa có bài nào áp dụng cho robot bốn chân giữa người đi bộ với LiDAR tầm ngắn.

### Ý 3 — Tấm chắn dự phòng có cam kết, dùng chính các mẫu tránh va nguyên thuỷ (xếp hạng 3)
- **Cơ chế.** Sau bước MPPI, kiểm tra quỹ đạo cam kết = [lệnh MPPI trong t_s] + [mẫu tránh va nguyên thuỷ tốt nhất sau đó] trên dự đoán người có bất định phồng theo thời gian.
  Nếu không còn quỹ đạo cam kết nào an toàn, thực hiện mẫu tránh va dự phòng của chu kỳ trước (kiểu gatekeeper). Trên thân chậm, chuyển đổi muộn không thực hiện kịp; trên thân 0,05–0,09 s thì thực hiện được.
- **Tài liệu.** Yin et al., RA-L 2023 (Shield-MPPI) [TT]: hàm rào rời rạc làm lá chắn cho MPPI, giảm vi phạm ràng buộc, ít mẫu hơn, chạy trên CPU;
  Agrawal, Chen, Panagou, T-RO 2024 (gatekeeper) [TT]: quỹ đạo cam kết = danh nghĩa tới thời điểm chuyển + bộ điều khiển dự phòng, nhanh hơn MPC 3–10 lần;
  Kim et al. 2026 (PL-CBF) và Guo et al. 2026 (CoCoNav) trong `refs.bib`; Wang et al., IROS 2025 (DBaS-Log-MPPI) [TT]; Xu et al. 2025 (REBot, phản xạ tránh va trên robot bốn chân, preprint) [TT].
- **Khác C1.** C1 đã có mẫu tránh va nguyên thuỷ trong trung bình có trọng số. Tấm chắn thêm (a) quyết định cứng thay vì trung bình, (b) tính nhất quán giữa các chu kỳ (cam kết), (c) kiểm với bất định phồng.
  Phần chồng lấn lớn, nên tác dụng có thể nhỏ.
- **Tác động kỳ vọng.** Chỉ có ý nghĩa với nhóm "tránh được nhưng bỏ lỡ" của Bước 0. Ước đoán: giảm va người vài điểm nếu nhóm này ≥ 30 % số va; ngược lại ≈ 0.
- **Chi phí tính.** Mẫu nguyên thuỷ đã được rollout (96 × 24); kiểm thêm với 3 người ≈ 7 000 khoảng cách, < 0,5 ms.
- **Rủi ro.** Dao động giữa các chế độ; tăng dừng/lùi, có thể tăng kẹt; at-fault nhiễu hơn. Bước lùi chậm từng gây ngã ở Isaac (REPORT_ISAAC), cần giữ bộ định hình lệnh `~cs`.
- **DEV tối thiểu.** Chỉ chạy nếu Bước 0 cho nhóm "tránh được nhưng bỏ lỡ" ≥ 30 %. C1 so với C1 + tấm chắn, `go2real-meas` mức 1–3, 205 thế giới + nhánh tĩnh.

### Ý 4 — Bán kính bất định hiệu chỉnh trực tuyến theo tuổi vết (conformal thích nghi) (xếp hạng 4)
- **Cơ chế.** Lưu sai số dự đoán k bước của chính tracker (vị trí dự đoán CV so với vị trí đo sau k·0,1 s), tách theo tuổi vết (< 0,5 s, 0,5–1,5 s, > 1,5 s) và theo trục (dọc/ngang vận tốc).
  Tính phân vị (1 − α) trực tuyến (ACI) thành bán kính r(k, tuổi). Thay lề cố định 0,03 m trong rủi ro geo bằng r(k, tuổi), vẫn giữ max theo thời gian và chiết khấu.
- **Tài liệu.** Lindemann et al., RA-L 2023 [TT]: vùng dự đoán conformal từ dữ liệu ngoại tuyến cho MPC, đảm bảo xác suất; Dixit et al., L4DC 2023 [TT]: conformal thích nghi trực tuyến, nhiều bước, với quan sát trễ;
  Huang et al., WAFR 2024 (ICP) [KQ]: hiệu chỉnh theo kế hoạch của robot; 10 người, thành công 0,98, xâm phạm 0,15, độ phủ 0,93 so với 0,85 khi hiệu chỉnh ngoại tuyến; chỉ có mô phỏng, phủ cao gây MPC bất khả thi;
  Serfling et al. 2026 (DUCCT-MPPI, preprint) [TT]: hiệu chỉnh rủi ro va chạm vòng kín, quá tự tin gây vi phạm an toàn, thiếu tự tin gây đông cứng; Yao et al. 2024 (SoNIC) [TT]; Guo et al. 2026 (CoCoNav, `refs.bib`).
- **Tác động kỳ vọng.** Nhỏ về va chạm trong fastsim. Giá trị chính là **chuyển giao**: sai số tracker trên robot thực khác mô phỏng (vết ngắn, chỉ thấy chân), và bán kính tự thích nghi thay vì phải chỉnh tay lại.
- **Chi phí tính.** < 0,2 ms.
- **Rủi ro.** LIT đã loại "conformal thuần" vì phồng đẳng hướng dễ gây đông cứng. Giảm rủi ro bằng tách trục và chiết khấu. Bảo đảm độ phủ không còn đúng khi robot ảnh hưởng tới người (ICP nêu rõ).
- **DEV tối thiểu.** Ngoại tuyến trước: trên log DEV, độ phủ thực tế của r(k, tuổi) so với lề hiện tại. Sau đó C1 so với C1 + r, `go2real-meas` và P0.

### Ý 5 — Điều chỉnh trọng số rủi ro trực tuyến bằng bộ điều khiển conformal (xếp hạng 5, suy đoán)
- **Cơ chế.** λ_{t+1} = λ_t + η(ℓ_t − ε), với ℓ_t là chỉ báo "suýt va" (khoảng hở nhỏ nhất < d_an toàn trong cửa sổ gần nhất), λ nhân vào w_geo hoặc lề.
  Môi trường thưa người và nhiều vật tĩnh → λ giảm → ít kẹt; gần người → λ tăng.
- **Tài liệu.** Lekeufack et al., ICRA 2024 (Conformal Decision Theory) [KQ]: robot trên tập SDD, η ≥ 100 an toàn và tới đích trong 16–17 s, so với 25–27 s của ACI (ACI vẫn va);
  bảo đảm rủi ro trung bình dài hạn ≤ ε + O(1/t) mà không cần giả thiết phân bố. CoCoNav 2026 dùng cùng cơ chế.
- **Tác động kỳ vọng.** Giảm kẹt trong vật cản tĩnh dày (thất bại thứ hai); tác động lên va người không rõ dấu.
- **Chi phí tính.** O(1).
- **Rủi ro.** Bảo đảm là trung bình dài hạn, không theo từng lượt; lượt 60 s có thể quá ngắn để hội tụ; tương tác với quy tắc nhiệt độ của C1. Bằng chứng yếu, chỉ có một thí nghiệm định tính trên SDD.
- **DEV tối thiểu.** C1 so với C1 + λ thích nghi (2 giá trị η), nhánh tĩnh + crowd, `go2real-meas`.

### Ý 6 — Lấy mẫu tần số thấp, tìm mode có dẫn hướng và giảm trễ chu kỳ (xếp hạng 6)
- **Cơ chế.** (a) Nhiễu màu tần số thấp thay cho nhiễu trắng + bộ lọc (a + 2b + c)/4 hiện tại; (b) một hạt dẫn hướng cập nhật bằng gradient ngẫu nhiên vài vòng để chọn phía lách (SVG-MPPI);
  (c) chạy vòng lập kế hoạch 20 Hz (dt 0,05 cho 10 bước đầu) để giảm trễ chu kỳ 0,05 s, chỉ khi thời gian trên Orin cho phép.
- **Tài liệu.** Vlahov et al., RA-L 2024 [TT]: nhiễu tần số thấp cho MPPI, "tốt hơn hoặc bằng" trên phần cứng với các hệ có tốc độ đáp ứng khác nhau;
  Honda et al., ICRA 2024 (SVG-MPPI) [KQ]: tránh vật cản trong mô phỏng, va 4,0 % so với 13,6–24,4 % của MPPI và 12,4 % của SV-MPC, 11,0 ms; xe 1/10 thực: va 15,4 % so với 55,6 %;
  Kim et al., RA-L 2022 (SMPPI) [TT]; Yi et al., L4DC 2024 (CoVO-MPC) [TT]: hiệp phương sai tối ưu, tốt hơn MPPI 43–54 % (quadrotor); Asmar et al., ICRA 2023 (MPOPI, lấy mẫu quan trọng thích nghi) [TT];
  Poyrazoglu et al., ICRA 2025 (C-Uniform) [TT]; Miura et al., ICRA 2024 (spline + Stein) [TT].
- **Tác động kỳ vọng.** Chủ yếu lên kẹt và thời gian trong vật cản tĩnh dày. Tác động lên va người nhỏ: đa mode trái/phải đã được mẫu tránh va nguyên thuỷ bao phủ một phần.
- **Chi phí tính.** (a) ~0,3 ms; (b) 5 vòng × 100 rollout ≈ +80 % chi phí rollout, ước +5–10 ms trên laptop, có thể +20 ms trên Orin (sát ngân sách 60 ms); (c) gấp đôi tần số, cần ≤ 50 ms/bước.
- **Rủi ro.** Thấp với (a); (b) có thể không ổn định khi gradient bằng 0 (bài gốc nêu); (c) tăng tải CPU cùng lúc với tracker.
- **DEV tối thiểu.** (a) trước, vì rẻ nhất: C1 với nhiễu màu, nhánh tĩnh + crowd, `go2real-meas`.

### Ý 7 — Dự đoán đa mô hình IMM (đi thẳng / rẽ đều / dừng) (ưu tiên thấp, không khuyến nghị lúc này)
- **Cơ chế.** Bộ lọc IMM với 3 mô hình chuyển động trên mỗi vết; xác suất mode làm trọng số cho 3 giả thuyết trong rủi ro geo (như hỗn hợp Gauss của DRA-MPPI).
- **Tài liệu.** Blom và Bar-Shalom, IEEE TAC 1988 (IMM) [TT]; Schneider và Gavrila, GCPR 2013 (so sánh bộ lọc Bayes cho dự đoán người đi bộ: IMM có lợi khi người đổi trạng thái chuyển động) [TT];
  Salzmann et al., ECCV 2020 (Trajectron++) [TT]; Aslam et al., ICINCO 2025 [TT]: bộ dự đoán học giảm sai số vòng hở tới 76 % nhưng vòng kín trên robot thực không cải thiện tương ứng, dự đoán rộng gây thận trọng.
  Poddar 2023 và Schöller 2020 (đã có trong `refs.bib`): vận tốc không đổi là đối chứng mạnh.
- **Vì sao xếp thấp.** Bằng chứng nội bộ: `hyp`, `cvar`, quạt Gauss, quạt trắc địa, `haz` đều không lợi (REPORT_ALGO §5). Vết trên L1 chỉ sống 1,3 s, không đủ để IMM nhận ra mode.
  Người mô phỏng rẽ nhiều hơn người thật khoảng 1,7 lần, nên lợi ích trong mô phỏng sẽ lạc quan.

### Ý ngoài phạm vi ALGO nhưng có tác động lớn nhất: tăng tầm nhận thức
Theo mục 1.2, tăng tầm xác nhận từ 1,6 lên 2,5 m có tác dụng lớn hơn mọi ý ở trên. Các lựa chọn: OS1 (đã biết vấn đề sụt nguồn gây treo Orin), phát hiện người bằng camera độ sâu phía trước (0,3–4 m, ±43°).
VOP-Nav (Wu et al. 2026, Go2, Livox Mid-360) và RangeNav (2026) cho thấy các công trình robot bốn chân giữa đám đông gần đây đều dùng LiDAR 360° tầm xa hơn L1. Đây là quyết định của coordinator, không phải của ALGO.

### Bảng tóm tắt

| Hạng | Ý | Tác động chính | Chi phí tính | Rủi ro chính | Bằng chứng |
|---|---|---|---|---|---|
| P0 | Chế độ nhận thức kiểu L1 trong fastsim | điều kiện để đo các ý 1–2 | 0 | tham số hoá sai | — |
| 0 | Phân loại va theo khả năng tránh | chọn hướng | ngoại tuyến | oracle nhìn lại lạc quan | — |
| 1 | Vết tạm p_e + nối vết | −trễ 0,13–0,26 s, va người ↓ | ~0 ms | bóng ma → kẹt | trung bình |
| 2 | Giới hạn vận tốc theo tầm nhận thức | va at-fault ↓, thời gian ↑ | < 0,2 ms | đông cứng | mạnh (ô tô, cobot) |
| 3 | Tấm chắn dự phòng có cam kết | va "tránh được" ↓ | < 0,5 ms | dao động, kẹt | trung bình |
| 4 | Bán kính conformal theo tuổi vết | chuyển giao sim → thực | < 0,2 ms | đông cứng | trung bình |
| 5 | Trọng số rủi ro thích nghi (CDT) | kẹt ↓ | O(1) | không hội tụ trong 1 lượt | yếu |
| 6 | Nhiễu tần số thấp / SVG / 20 Hz | kẹt ↓, thời gian ↓ | 0,3–20 ms | thấp–trung bình | trung bình |
| 7 | IMM đa mode | va người ↓ (khi người rẽ) | 3–5 ms | trùng các thử nghiệm đã thất bại | yếu |

---
## 3. Danh mục tài liệu theo chủ đề

Cột "Chỗ C1 thua" trả lời: bài này có giúp ở chế độ thân nhanh + nhận thức muộn hay không. Chi phí tính ước cho Python/numpy, K = 600, T = 24, dt = 0,1, ~30 ms/bước trên Orin, ngân sách ≤ 60 ms.

### 3.1 Dự đoán người đi bộ dùng được trong thời gian thực
| Bài | Đọc | Phương pháp | Kết quả báo cáo (điều kiện) | Chi phí cài | Chỗ C1 thua |
|---|---|---|---|---|---|
| Salzmann et al., *Trajectron++*, ECCV 2020, doi:10.1007/978-3-030-58523-5_40 | TT | CVAE đồ thị, đa mode, ràng buộc động học | mạnh trên ETH/UCY (vòng hở) | cần GPU/mạng; không hợp ngân sách CPU | yếu: vết 1,3 s không đủ lịch sử |
| Schneider, Gavrila, GCPR 2013, doi:10.1007/978-3-642-40602-7_18 | TT | so sánh KF/EKF/IMM cho dự đoán người | IMM tốt hơn khi người dừng/đi | thấp | yếu (Ý 7) |
| Blom, Bar-Shalom, IEEE TAC 1988, doi:10.1109/9.1299 | TT | IMM | nền tảng | thấp | như trên |
| Aslam et al., ICINCO 2025, doi:10.5220/0013710400003982 | TT | Social-Implicit trong MPC, robot thực | −76 % sai số vòng hở, vòng kín không tương ứng | trung bình | cảnh báo: chỉ số vòng hở không đủ |
| Huang et al., *ICP*, WAFR 2024 (SPAR 2025), doi:10.1007/978-3-032-09967-9_19 | KQ | conformal hiệu chỉnh theo kế hoạch robot, GST, MPC | thành công 0,98, độ phủ 0,93 vs 0,85 (mô phỏng, 10 người ORCA) | GPU cho GST; phần CP rẻ | trung bình (Ý 4) |
| Samavi et al., *SICNav*, T-RO 2025, doi:10.1109/TRO.2024.3484634 | TT | MPC hai mức, người theo ORCA ràng buộc KKT | an toàn và tương tác; robot thực | cần NLP solver, không hợp MPPI numpy | thấp: người không chú ý không theo ORCA |
| Sun et al., *BRNE*, IJRR 2025, doi:10.1177/02783649241302342 | TT | cân bằng Nash hỗn hợp, cập nhật Bayes trên phân bố quỹ đạo | Go1 (bốn chân), 4–10 người thật, không va, không đông cứng | thấp–trung bình (lấy mẫu) | trung bình: có thể làm dự đoán tương tác cho geo; chưa thử |
| Pulicken et al., *DRIP*, arXiv 2610.40050 (2026) | TT | dự đoán phân bố khoảng hở nhỏ nhất theo chuỗi điều khiển, chỉ LiDAR, không tracker | thành công cao hơn, ít đông cứng (≤ 45 người) | cần học | đáng theo dõi: bỏ qua tracker, hợp với L1 nếu chuyển giao được |

### 3.2 Đo rủi ro trong MPPI
| Bài | Đọc | Phương pháp | Kết quả báo cáo (điều kiện) | Chi phí cài | Chỗ C1 thua |
|---|---|---|---|---|---|
| Yin, Zhang, Tsiotras, *RA-MPPI*, ICRA 2023, doi:10.1109/ICRA48891.2023.10161100 | KQ | CVaR của chi phí rủi ro trên 300 rollout nhiễu mỗi mẫu | −55,7 % va/vòng trên xe thực (20,3 → 9,0), thời gian vòng +0,27 s; bất định là **nhiễu động học robot**, vật cản tĩnh; GPU | 600 × 300 rollout: không khả thi trên CPU | thấp: bất định chính là người, không phải thân; `cvar` nội bộ đã không lợi |
| Serfling et al., *DUCCT-MPPI*, arXiv 2605.28330 (2026) | TT | ràng buộc cơ hội, UT cho định vị + MC cho dự đoán vật động; đánh giá hiệu chỉnh bằng quy tắc chấm điểm | +~28 % thành công so với MPPI-MC trong môi trường rất dày | MC có thể thay bằng bảng như DRA* | trung bình: phương pháp đánh giá hiệu chỉnh đáng dùng |
| Schmerling, Pavone, RSS 2017, doi:10.15607/RSS.2017.XIII.068 | TT | lấy mẫu quan trọng thích nghi để ước xác suất va | ước lượng hiệu quả xác suất nhỏ | trung bình | thấp |
| Lindemann et al., RA-L 2023, doi:10.1109/LRA.2023.3292071 | TT | vùng dự đoán conformal cho MPC | đảm bảo xác suất, CARLA người đi bộ | thấp | trung bình (Ý 4) |
| Dixit et al., L4DC 2023, PMLR 211:300–314 | TT | conformal thích nghi trực tuyến, nhiều bước | mô phỏng drone tránh đĩa bay | thấp | trung bình (Ý 4) |
| Lekeufack et al., *CDT*, ICRA 2024, doi:10.1109/ICRA57147.2024.10610041 | KQ | hiệu chỉnh trực tiếp tham số quyết định | xem Ý 5 | O(1) | trung bình–yếu (Ý 5) |
| Yao et al., *SoNIC*, arXiv 2407.17460 | TT | ACI tạo vùng đệm + RL có ràng buộc | CrowdNav 96,93 %, va ít hơn 4,5 lần | thuộc RL | thấp cho MPPI; tham khảo cho ACI |

### 3.3 Cải tiến thuật toán MPPI
| Bài | Đọc | Phương pháp | Kết quả báo cáo | Chi phí cài | Chỗ C1 thua |
|---|---|---|---|---|---|
| Honda et al., *SVG-MPPI*, ICRA 2024, doi:10.1109/ICRA57147.2024.10611021 | KQ | hạt dẫn hướng SVGD tìm mode, hiệp phương sai thích nghi | va 4,0 % vs 13,6 % (mô phỏng); 15,4 % vs 55,6 % (xe thực) | +5–20 ms | trung bình (Ý 6b) |
| Miura et al., ICRA 2024, doi:10.1109/ICRA57147.2024.10610501 | TT | spline + Stein cho tránh vật cản phản ứng | — | trung bình | như trên |
| Kim et al., *SMPPI*, RA-L 2022, doi:10.1109/LRA.2022.3192800 | TT | nâng đầu vào (điều khiển đạo hàm) để mượt mà vẫn tối ưu | tốt hơn MPPI + bộ lọc ngoài | thấp | thấp–trung bình: bộ lọc hiện tại có thể làm chậm phản ứng |
| Vlahov et al., RA-L 2024, doi:10.1109/LRA.2024.3382530 | TT | nhiễu tần số thấp | tốt hơn hoặc bằng, nhiều hệ | rất thấp | trung bình (Ý 6a) |
| Williams et al., *Tube-MPPI*, RSS 2018, doi:10.15607/RSS.2018.XIV.042; Gandhi et al., *RMPPI*, RA-L 2021, doi:10.1109/LRA.2021.3057563 | TT | MPPI bền vững với nhiễu động học bằng bộ điều khiển phụ | RMPPI tốt hơn MPPI và Tube-MPPI | trung bình | thấp: thân nhanh và mô hình M7 tốt (sai số 2 s 0,049 m) |
| Yi et al., *CoVO-MPC*, L4DC 2024, PMLR 242:1122–1135 | TT | hiệp phương sai lấy mẫu tối ưu theo phân tích hội tụ | +43–54 % so với MPPI (quadrotor) | trung bình | thấp–trung bình |
| Asmar et al., *MPOPI*, ICRA 2023, doi:10.1109/ICRA48891.2023.10160929 | TT | lặp lấy mẫu quan trọng thích nghi trong một chu kỳ | hiệu quả mẫu cao hơn | trung bình | thấp–trung bình |
| Poyrazoglu et al., *C-Uniform*, ICRA 2025, doi:10.1109/ICRA55743.2025.11127482 | TT | lấy mẫu đều theo không gian trạng thái | PLAN.md đã ghi là phương án cho chỗ dày | trung bình | trung bình cho kẹt |
| Yin et al., *Shield-MPPI*, RA-L 2023, doi:10.1109/LRA.2023.3315211 | TT | DCBF làm lá chắn | ít vi phạm, ít mẫu, CPU | thấp | trung bình (Ý 3) |
| Agrawal et al., *gatekeeper*, T-RO 2024, doi:10.1109/TRO.2024.3454415 | TT | quỹ đạo cam kết + dự phòng | nhanh hơn MPC 3–10 lần | thấp | trung bình (Ý 3) |
| Wang et al., *DBaS-Log-MPPI*, IROS 2025, doi:10.1109/IROS60139.2025.11245991 | TT | trạng thái rào trong rollout | an toàn và khả thi hơn | thấp | thấp–trung bình |

Bài đã có trong `refs.bib` và không nhắc lại: Biased-MPPI, log-MPPI, Contingency-MPPI, SCRAMPPI, DualGuard, PGIF, DRA-MPPI, C2U-MPPI, PL-CBF, CN-CBF, CoCoNav.

### 3.4 Robot bốn chân giữa người và xử lý che khuất / phát hiện muộn
| Bài | Đọc | Phương pháp | Kết quả báo cáo | Chi phí cài | Chỗ C1 thua |
|---|---|---|---|---|---|
| Taş, Stiller, IEEE IV 2018, doi:10.1109/IVS.2018.8500369 | PP | vật ảo ở cuối tầm nhìn, ràng buộc cơ hội vị trí dừng | xác nhận trong các kịch bản đô thị | rất thấp | **cao** (Ý 2) |
| Firoozi et al., *OA-MPC*, TCST 2025, doi:10.1109/TCST.2024.3520462 | KQ | tập tới được xấu nhất từ mép che + dừng cuối | 0,037 s/bước, định tính trên TurtleBot | thấp | cao về ý, nhưng xấu nhất + dừng = đông cứng với người không chú ý (LIT) |
| Park et al., RA-L 2023, doi:10.1109/LRA.2023.3329627 | TT | giới hạn tốc độ theo rủi ro tác nhân ảo | giảm va và khó chịu | rất thấp | cao (Ý 2) |
| Mun et al., ICRA 2023, doi:10.1109/ICRA48891.2023.10160715 | TT | suy luận người bị che từ hành vi người quan sát được (VAE + RL) | gần bằng quan sát đầy đủ (mô phỏng), TurtleBot thực | cần học | trung bình |
| Fraichard, Asama, Adv. Robotics 2004, doi:10.1163/1568553042674662 | TT | trạng thái va chạm không tránh được | nền tảng | — | dùng cho Bước 0 |
| Marvel, Norcross, RCIM 2017, doi:10.1016/j.rcim.2016.08.001 | TT | SSM: khoảng cách bảo vệ theo tốc độ và trễ | chuẩn cobot | rất thấp | cao (Ý 2) |
| Musicki et al., IEEE TAC 1994, doi:10.1109/9.293185; Plozza et al., SAS 2024, doi:10.1109/SAS60918.2024.10636369 | TT | xác suất tồn tại vết; tracker LiDAR 2D nhúng trên robot bốn chân | MOTA 85,45 %, 20 Hz | thấp | **cao** (Ý 1) |
| Xu et al., *REBot*, arXiv 2508.06229 | TT | chính sách tránh va phản xạ + hồi phục cho robot bốn chân | tỉ lệ tránh va thành công cao nhất khi thời gian phản ứng ngắn | cần học | thấp cho MPPI; xác nhận vấn đề "không đủ thời gian lập lại kế hoạch" |
| Wu et al., *VOP-Nav*, arXiv 2607.15036 | TT | vùng vận tốc an toàn VO học từ LiDAR 360° | Go2, Mid-360 | cần học | gợi ý tăng tầm cảm biến |

### 3.5 Thực hành đánh giá
| Bài | Đọc | Nội dung | Áp dụng |
|---|---|---|---|
| Biswas et al., *SocNavBench*, ACM THRI 2022, doi:10.1145/3476413 | TT | phát lại người thật, không tương tác | kiểm khái quát với người không phản ứng robot |
| Pérez-Higueras et al., *HuNavSim*, RA-L 2023, doi:10.1109/LRA.2023.3316072 | TT | người mô phỏng ROS 2 với nhiều kiểu phản ứng | mô hình người độc lập với fastsim (CN-CBF đã dùng) |
| Kästner et al., *Arena 3.0*, RSS 2024, doi:10.15607/RSS.2024.XX.074 | TT | khung đánh giá, tích hợp HuNavSim ở Arena 4.0 | phương án đánh giá độc lập |
| Mavrogiannis et al., ACM THRI 2023, doi:10.1145/3583741 | TT | tổng quan thách thức cốt lõi | cho phần Related Work |
| Stratton, Hauser, Mavrogiannis, RA-L 2025, doi:10.1109/LRA.2024.3502060 | TT | đo độ phức tạp kịch bản | phân tầng kết quả theo độ khó thay vì chỉ theo mật độ |
| Snyder et al., *STEP*, RSS 2025, doi:10.15607/RSS.2025.XXI.077 | TT | kiểm định tuần tự so sánh hai chính sách trên tỉ lệ thành công, giảm tới ~32 % số lượt | phù hợp cho thí nghiệm robot thực với ít lượt; chỉ dùng nếu được đăng ký trước |

Đề nghị bổ sung cho giao thức (không sửa PROTOCOL đã đóng băng; chỉ cho C2):
1. Báo cáo riêng **tỉ lệ va "không tránh được kể từ xác nhận"** (Bước 0) cho mọi bộ lập kế hoạch.
2. Báo cáo **khoảng cách lúc xác nhận** và **thời gian từ xác nhận đến va** như biến giải thích.
3. Mọi ý liên quan nhận thức phải đo ở cả fastsim gốc và chế độ P0.
4. Nhánh tĩnh bắt buộc cho mọi ý (thất bại thứ hai là kẹt).

---
## 4. Đoạn Related Work dự thảo (tiếng Anh, cho bài báo)

> **Safety under late perception and fast actuation.** Sampling-based MPC can be made safer either by shaping the cost or by
> filtering its output. Risk-aware variants weight samples by CVaR [@yin2023ramppi], chance constraints [@mohamed2025c2u; @serfling2026ducct]
> or Monte Carlo collision probabilities [@trevisan2025dramppi], while shielded variants add discrete-time barrier functions
> [@yin2023shield; @wang2025dbaslog] or commit to a backup controller [@agrawal2024gatekeeper; @kim2026plcbf]. Calibrated uncertainty sets from
> conformal prediction have been used in MPC among pedestrians [@lindemann2023cp; @dixit2023acp; @huang2025icp], and conformal controllers adapt
> the conservativeness of a planner online [@lekeufack2024cdt; @guo2026coconav]. Sampling-distribution improvements such as low-frequency noise
> [@vlahov2024lowfreq], smooth input lifting [@kim2022smppi], Stein-variational mode seeking [@honda2024svgmppi] and covariance design
> [@yi2024covo] reduce chattering and mode averaging. A separate line handles limited visibility: phantom agents at the edge of the visible
> region constrain the admissible speed [@tas2018limited; @park2023occlusion], worst-case reachable sets of hidden agents enter an MPC with a
> terminal stop [@firoozi2025oampc], and observed pedestrians can serve as sensors for occluded ones [@mun2023occlusion]. Most of these methods
> assume either a robot at least as agile as the pedestrians or a perception range of several metres. Our real Go2 confirms walking people at
> a median of 1.6 m with a low-mounted LiDAR; for a head-on, inattentive pedestrian this leaves less than 0.7 s after detection, so the
> remaining collisions are governed by perception latency rather than by the planner's dynamics model. We therefore evaluate C1 with
> measured fast body dynamics and report which collisions were avoidable from the moment of detection [@fraichard2004ics].

Lưu ý: câu cuối chỉ được dùng nếu Bước 0 và P0 được thực hiện. Các khoá `mohamed2025c2u`, `trevisan2025dramppi`, `kim2026plcbf`, `guo2026coconav` nằm trong `refs.bib`; các khoá còn lại nằm trong `refs_lit2.bib`.
Con số "less than 0.7 s" là phép tính tay ở mục 1.2, cần thay bằng số đo trước khi nộp.

---
## 5. Giới hạn của khảo sát
- Phần lớn bài chỉ đọc ở mức tóm tắt [TT]. Đã đọc bảng kết quả của SVG-MPPI, RA-MPPI, ICP, CDT, OA-MPC và phần phương pháp của Taş và Stiller. Shield-MPPI chưa đọc được toàn văn (chỉ trang tóm tắt).
- Không truy cập IEEE Xplore; tìm kiếm qua web (máy chủ tại Mỹ). Không tìm thấy bài nào kết hợp conformal prediction **bên trong** MPPI cho người đi bộ; điều này không có nghĩa là không tồn tại.
- Không tìm thấy bài nào định lượng ảnh hưởng của tầm phát hiện người lên tỉ lệ va của bộ lập kế hoạch đám đông trên robot bốn chân. Bảng 1.2 là phép tính tay của nghiên cứu này.
- Mọi tác động kỳ vọng ở mục 2 là ước đoán. Thứ hạng là ý kiến; Bước 0 và P0 mới là căn cứ.
- Bài năm 2026 (DUCCT-MPPI, DRIP, VOP-Nav) là preprint chưa phản biện.
