# GoVoice Studio — chế độ Chó thật

Điều khiển Go2 thật ngay trong Studio: nối chó, khởi động phần mềm trên chó, quét bản đồ, đánh dấu
địa điểm và đồ vật, rồi chấm lên bản đồ để chó tự đi.

> **Trạng thái (30/11/2026):** toàn bộ quy trình đã chạy thử với **chó giả** (không có chó). Chưa chạy
> trên chó thật. Những chỗ ghi **cần thử trên chó** phải kiểm lại trong buổi đầu tiên.

## 0. An toàn (đọc trước mỗi buổi)

1. **Remote là phanh chính.** Luôn cầm remote. **L2+B** = phanh cứng ở firmware, chó nằm xuống, dùng
   được cả khi Orin treo. Gạt cần remote thì chó nghe remote ngay.
2. Chế độ **Chuyển động** bắt buộc tick hộp xác nhận *"Tôi đang cầm remote, L2+B là phanh"* một lần
   cho mỗi phiên app. Tắt/mở lại app phải xác nhận lại.
3. Bridge trên chó **kẹp tốc độ** đúng nấc đã chọn (`LEVEL=n`) và dừng chó sau 0,5 s không có lệnh.
4. Agent trên chó **tự dừng** khi mất liên lạc với app quá 3 s, hoặc khi bridge báo bị chặn
   (gạt remote, chó nằm, nghiêng).
5. Nút đi tự **khoá** khi: chưa xác nhận an toàn, chó ở chế độ chỉ đọc, liên kết cũ hơn 1 s, odom cũ
   hơn 0,5 s, hoặc bridge đang chặn. Di chuột lên nút để xem lý do.
6. **E‑STOP** (nút đỏ góc phải, hoặc phím **Esc**) làm cùng lúc hai việc:
   - gửi lệnh dừng tới agent qua HTTP (huỷ việc + lệnh vận tốc 0);
   - qua SSH: báo agent dừng (`kill -USR1`) và chạy `deploy/estop.sh` (5 lệnh 0 lên `/go2/cmd_vel`).

   Nếu app báo *"Agent không trả lời"*, dùng **L2+B** ngay.
7. Bắt đầu ở nấc 0 hoặc 1, chỗ thoáng, không có trẻ em hay vật dễ vỡ.

## 1. Chuẩn bị (một lần)

- Laptop có khoá SSH `~/.ssh/go2_key` (user `unitree`).
- Laptop và chó chung mạng: Wi‑Fi điện thoại "NhanHuynh" (IP chó đổi mỗi lần) hoặc dây LAN
  (`192.168.123.18`).
- Tắt tiết kiệm điện Wi‑Fi trên laptop. App sẽ cảnh báo nếu đang bật:
  `sudo iw dev wlo1 set power_save off`.
- Mở Studio, bấm **Chó thật** trên thanh trên cùng. Backend nạp lại khoảng 3 giây.

## 2. Năm bước (cột trái)

### Bước 1 · Kết nối
- Nhập IP của chó (ô nhớ các IP đã dùng). Bấm **Kiểm tra**.
- App ping, rồi SSH **chỉ đọc**, và hiện: tên máy, ping, nhiệt Orin, pin (khi bridge đang chạy), đĩa trống,
  có gói phần mềm và `dog_agent.py` chưa, các tiến trình đang chạy trên chó.
- Nếu thiếu `dog_agent.py`: bấm **Chép phần mềm lên chó**. Nút này chạy `deploy/make_bundle.sh` (kiểm hash
  mã đóng băng), `scp` gói lên chó, rồi giải nén vào `~/govoice_real`. Nó không chạy gì khác trên chó.
- Nếu app báo **có 2 bridge**: bấm **Tắt trên chó** ở bước 2 rồi khởi động lại.

### Bước 2 · Khởi động trên chó
Chọn một trong hai chế độ:

| Chế độ | Lệnh trên chó | Dùng khi |
|---|---|---|
| **Chỉ đọc** | `READONLY=1 VIEW=0 DEPTH=0 bash deploy/start_stack.sh` + agent không `--allow-motion` | quét bản đồ bằng cách dắt chó bằng remote; xem cảm biến |
| **Chuyển động** | `LEVEL=n VIEW=0 DEPTH=0 bash deploy/start_stack.sh` + agent `--allow-motion --speed-level n` | chấm để chó tự đi |

- **Nấc tốc độ** trong bước này là trần của bridge. Muốn tăng nấc: **Tắt trên chó** rồi khởi động lại.
  Muốn giảm nấc thì đổi ở thẻ Robot, không cần khởi động lại.
- Bấm **Khởi động**. Ô nhật ký hiện đầu ra của `start_stack.sh` (tần số odom, IMU, LiDAR). Mất khoảng 30 s.
- Khi agent lên, app **tự nối trợ lý**. Bộ não LLM trên laptop là tuỳ chọn: không bật vẫn nghe được lệnh
  quen thuộc ("đi tới bếp", "xoay trái 90 độ"…).
- **Tắt trên chó** chạy `bash deploy/start_stack.sh stop`, tắt bridge và agent theo PID.
- Bộ điều khiển mặc định: **C1 + êm** (C1~cs, giống `real_trial.py --cs`). Đổi ở thẻ Robot, chỉ có
  C1, C1 + êm, B1, B1 + êm. Chỉ đổi được khi chó đang đứng yên.

### Bước 3 · Quét bản đồ
- Dắt chó đi chậm một vòng, bằng remote (chế độ Chỉ đọc) hoặc chấm vào chỗ **chưa quét** (chế độ
  Chuyển động). Bản đồ lớn dần trên màn hình. Tường được giữ lại, vết người đi qua tự xoá.
- **Dừng quét / Bắt đầu quét**: dừng hoặc tiếp tục cộng thêm vào bản đồ.
- **Quét mới**: xoá bản đồ quét và bản đồ sống trên chó, quét từ đầu.
- **Lưu bản đồ**: ghi `maps/<tên>.pgm/.yaml` (mở được bằng RViz/Nav2) và `.npz`, kèm địa điểm và đồ vật
  (`<tên>.places.yaml`, `<tên>.objects.yaml`).
- **Mở bản đồ**: nạp lại bản đồ đã lưu, tạm dừng quét. Sau đó phải **căn gốc** (bước 4).
- Gốc toạ độ là **chỗ chó đứng lúc agent khởi động**, vẽ bằng dấu ★ “gốc” và mũi tên hướng mũi chó.
  Nếu agent khởi động lại giữa chừng, app tự tạm dừng quét và nhắc căn gốc.

### Bước 4 · Đánh dấu
- Bấm một điểm trên bản đồ, rồi:
  - **Đặt tên**: tạo địa điểm, ví dụ "phòng ngủ". Sau đó nói "đi tới phòng ngủ".
  - **Đồ vật**: nhập tên và màu, ví dụ "ghế", màu đỏ. Sau đó nói "đi tới cái ghế đỏ".
- **Chấm đặt tên**: mỗi lần bấm lên bản đồ mở ngay ô đặt tên, tiện khi đánh dấu nhiều chỗ.
- **Căn gốc**: dùng khi mở bản đồ cũ. Đặt chó đúng ★ (hoặc một chỗ đã biết), bấm nút, bấm chỗ chó đang đứng
  rồi **kéo theo hướng mũi chó**, xác nhận. Agent đặt lại khung toạ độ và vẽ lại bản đồ sống sau 1–2 s.

### Bước 5 · Đi tới
- Bấm điểm rồi **Đi tới đây**, bấm đúp để đi luôn, **Chấm nhanh** (bấm rồi kéo để chọn hướng), Shift + bấm
  để tạo lộ trình, bấm một địa điểm ở danh sách, hoặc nói/gõ lệnh.
- Chấm điểm mới khi chó đang đi thì chó **đổi đích** ngay.
- Hộp "Nút đi đang khoá" ở bước 5 cho biết vì sao chưa đi được.

## 3. Đọc màn hình

| Chỗ | Ý nghĩa |
|---|---|
| Chip **Chó: chuyển động / chỉ đọc / tắt** | chế độ đang chạy trên chó |
| Chip **Liên kết 23 ms** | thời gian agent trả lời. Xanh < 150 ms, vàng < 500 ms, đỏ: chậm hoặc mất |
| Chip đỏ **Mất liên kết** trên bản đồ | agent không trả lời; nút đi bị khoá, chó tự dừng sau 3 s |
| Thẻ Robot: Pin, Nhiệt động cơ, Odom, LiDAR | lấy từ `/go2/status` và agent. Odom/LiDAR là "tuổi" dữ liệu (càng nhỏ càng tốt) |
| “Dừng vì …” | lý do agent dừng gần nhất (E‑STOP, mất liên lạc, remote giành quyền) |
| Nhật ký → **Lệnh SSH / Agent chó / Bridge chó** | đầu ra lệnh vừa chạy, `~/realprep/logs/agent.log`, `bridge.log` trên chó |

## 4. Kiến trúc (vì sao làm vậy)

- **Vòng điều khiển chạy trên chó** (`deploy/dog_agent.py`, một `RealRobotTools` giống `real_trial.py`).
  Qua Wi‑Fi, một lần quét L1 là 128 kB, và Wi‑Fi tiết kiệm điện làm odom còn 4 Hz, nên điều khiển từ
  laptop sẽ giật.
- Laptop chỉ gửi **lệnh** (đi tới x, y) và nhận **trạng thái** (~1 kB) cùng **bản đồ** (5–15 kB nén) qua
  HTTP, cổng 8790, có token mới cho mỗi lần khởi động.
- Laptop **không** vào DDS domain 1 của chó. Fast DDS 3 của laptop từng làm Cyclone 0.10 trên chó
  làm chết bridge (`deploy/DEPLOY.md` §9).
- Chuyển động chỉ đi một đường: `/go2/cmd_vel` → `go2_hardware_bridge --allow-motion` (kẹp tốc độ) →
  `SportClient.Move`. Không SDK trong agent, không LowCmd.
- Động tác (chào, nằm, đứng) **không** đi qua bridge, nên ở chế độ này app bỏ qua chúng. Dùng remote.

## 5. Thử không cần chó

```bash
cd ~/Documents/Go2_assitant
GOVOICE_STUDIO_FAKE_DOG=1 python3 studio/govoice_studio.py --browser    # hoặc: studio/server.py --mode dog
```

- App hiện nhãn **CHÓ GIẢ**. SSH được giả lập. "Agent" là `deploy/dog_agent.py --fake` chạy trên
  127.0.0.1: căn hộ 10×8 m, 1 người đi lại, động học kẹp theo nấc.
- Ở chế độ Chỉ đọc, chó giả tự đi một vòng (giả lập người dắt bằng remote) để thử quét bản đồ.

## 6. Giới hạn đã biết

- **Cần thử trên chó:** lệnh SSH thật (kiểm tra, khởi động, tắt, E‑STOP), đọc pin qua
  `ros2 topic echo --once /go2/status`, agent trên Foxy/Python 3.8 (đã kiểm cú pháp 3.8 bằng
  `deploy/py38check.py`, chưa chạy trên Orin), băng thông và độ trễ HTTP qua hotspot.
- Lưới bản đồ của bộ điều khiển rộng ±12 m quanh gốc (mặc định của mã đóng băng). Đi xa hơn thì ra ngoài lưới.
- Chưa có định vị tự động trên bản đồ cũ. Phải căn gốc bằng tay.
- Lệnh nói tên địa điểm **chưa có** có thể bị bộ hiểu lệnh nhanh (Reflex) hiểu thành "đi thẳng". Khi thử
  với chó giả, câu "đi tới phòng ngủ" (khi chưa có địa điểm đó) làm chó đi thẳng 2 s ở nấc đang chọn.
  Nên đặt tên địa điểm trước rồi mới gọi, và dùng nấc thấp.
- Không dùng chung với `real_trial.py`, `go2_auto` hay `tour_driver`. `start_stack.sh` từ chối chạy nếu
  có chúng.
