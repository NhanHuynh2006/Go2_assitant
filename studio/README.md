# GoVoice Studio

App desktop cho GoVoice, có **hai chế độ** (công tắc **Mô phỏng / Chó thật** trên thanh trên cùng):
- **Mô phỏng**: bật Gazebo, LLM, trợ lý; chấm lên bản đồ để chó ảo đi.
- **Chó thật** (thêm 30/11): nối Go2 qua SSH, khởi động phần mềm trên chó, quét bản đồ, đánh dấu
  địa điểm/đồ vật, chấm để chó tự đi. Hướng dẫn riêng: [`HUONG_DAN_CHO_THAT.md`](HUONG_DAN_CHO_THAT.md).

Cả hai chế độ đều có: bản đồ robot tự vẽ (LiDAR + D435i) cập nhật trực tiếp, kèm đồ vật, địa điểm,
quỹ đạo và người; thẻ trạng thái robot; ô ra lệnh **vừa gõ vừa nói**; nút **E‑STOP** luôn hiện ở góc phải.

### Bố cục (v0.4, 30/11/2026)

| Vùng | Có gì |
|---|---|
| Thanh trên | Công tắc chế độ · trạng thái (Mô phỏng/Chó, LLM, Trợ lý, Liên kết) · **E‑STOP** (phím Esc) |
| Cột trái | Các **bước** (Mô phỏng: 1–3; Chó thật: Kết nối → Khởi động → Quét → Đánh dấu → Đi tới) · thẻ Robot (né vật cản, nấc tốc độ, pin/nhiệt khi là chó thật) · Địa điểm / Đồ vật |
| Giữa | Bản đồ (thanh công cụ: Lớp, Chấm nhanh, Bám, Vừa khung, Bản đồ ▾) · CPU/RAM/GPU · Nhật ký |
| Cột phải | Ra lệnh: hội thoại, nút lệnh nhanh, ô nhập + mic, đọc trả lời, từ gọi |

Cửa sổ hẹp hơn 1200 px: ô Ra lệnh chuyển xuống dưới bản đồ. Đã kiểm ở 1024, 1280, 1440, 1920 px:
không chữ nào tràn hay đè lên chữ khác (nhãn trên bản đồ tự bỏ nếu sẽ đè nhãn khác).

```
studio/
  govoice_studio.py   cửa sổ app (GTK + WebKitGTK của hệ thống, không phải Electron)
  dog_link.py         chế độ Chó thật phía laptop: SSH, hỏi agent trên chó, "robot" proxy cho trợ lý
  HUONG_DAN_CHO_THAT.md  hướng dẫn chế độ Chó thật (từng bước, an toàn)
  server.py           backend: FastAPI + WebSocket, chạy CHÍNH pipeline GoVoice bên trong
  web/                giao diện (HTML/CSS/JS thuần, không cần mạng, không cần build)
  packaging/build_deb.sh   đóng gói thành file .deb
```

## Cài

```bash
cd ~/Documents/Go2_assitant
bash studio/packaging/build_deb.sh              # tạo dist/govoice-studio_<ver>_all.deb (~45 KB)
sudo apt install ./dist/govoice-studio_0.1.0_all.deb
```

Sau đó tìm **GoVoice Studio** trong menu ứng dụng, hoặc gõ `govoice-studio`.

- Lần chạy đầu, app tự cài `fastapi` và `uvicorn` vào venv của GoVoice.
- Chạy thử mà không cài: `python3 studio/govoice_studio.py`.
- Mở bằng trình duyệt thay cho cửa sổ app: thêm `--browser`.

Gói cài chỉ chứa app. App dùng GoVoice, ROS và workspace đã có sẵn trên máy. Nếu bạn để ở
chỗ khác thì sửa đường dẫn trong `~/.config/govoice-studio/settings.json`:

```json
{"home": "~/Documents/Go2_assitant", "ros_setup": "/opt/ros/lyrical/setup.bash",
 "ws_setup": "~/ros2_ws/install/setup.bash", "port": 8765}
```

## Dùng

1. Bấm **▶ Chạy tất cả**. App lần lượt bật mô phỏng, bộ não LLM, rồi trợ lý, mất khoảng 40 giây.
   Nếu sim hoặc LLM đã chạy sẵn từ terminal, app nhận ra và dùng luôn, không bật thêm, và
   khi đóng app cũng không tắt chúng.
2. Ra lệnh bằng một trong các cách:
   - gõ vào ô lệnh;
   - bấm nút mic để nói;
   - bấm một địa điểm hoặc đồ vật ở cột trái;
   - bấm lên bản đồ rồi **Đi tới đây**, hoặc **Chấm nhanh** (phím G).
3. **E‑STOP** (hoặc phím **Esc**) dừng tất cả robot ngay.

Nút đi (Đi tới đây, Lộ trình, Chấm nhanh, lệnh di chuyển nhanh) **bị khoá** khi trợ lý chưa sẵn sàng;
di chuột lên nút để xem lý do. Hộp thoại xác nhận thay cho cửa sổ `prompt()/confirm()` của trình duyệt.

## Chấm trên bản đồ để đi

| Thao tác | Kết quả |
|---|---|
| Bấm lên bản đồ | Hiện hộp cho biết chỗ đó **trống / chưa quét / vật cản**, kèm nút **▶ Đi tới đây** |
| Bấm đúp | Đi luôn |
| **⌖ Chấm nhanh** (phím G): bấm rồi **kéo** | Đi tới điểm đó, tới nơi thì quay mặt theo hướng vừa kéo (giống 2D Goal Pose của RViz) |
| Shift + bấm nhiều điểm | Thành **lộ trình** đánh số. Bấm **▶ Đi lộ trình**, hoặc **↻ Tuần tra** để lặp lại 3 vòng |
| 📍 Đặt tên (trong hộp) | Lưu chỗ đó thành địa điểm. Sau đó nói "đi tới <tên>" là robot tới |
| Chấm điểm mới khi robot đang đi | **Đổi đích** ngay, không phải xếp hàng chờ |

- Chấm lên vật cản hoặc sát tường (cách dưới 22 cm) thì bị từ chối.
- Chấm vào chỗ **chưa quét** thì vẫn đi được: robot vừa đi vừa dò, gặp vật thì vòng qua.

### Quét bản đồ rồi lưu
- **Bản đồ quét** không phai: tường và đồ đạc robot đã thấy được giữ lại. Vết người đi qua
  tự xoá khi robot thấy chỗ đó trống trở lại.
- Bản đồ dùng để tránh vật khi đi vẫn là bản đồ "sống" (quên dần sau vài giây) để né người.
- Menu **Bản đồ ▾** trên thanh công cụ: **Lưu bản đồ…** ghi ra `maps/<tên>.pgm` + `.yaml` theo định
  dạng ROS map_server, mở được bằng RViz/Nav2, kèm `.npz` để app mở lại đúng.
- **Mở bản đồ…** nạp lại bản đồ đã lưu. **Quét lại từ đầu…** xoá bản đồ để quét từ đầu.

### Ngoài đời (Go2 thật)
Dùng chế độ **Chó thật** (bước 3 Quét bản đồ → Lưu; bước 4 Đánh dấu; bước 5 Đi tới). Xem
[`HUONG_DAN_CHO_THAT.md`](HUONG_DAN_CHO_THAT.md).

⚠️ **Lưu ý khi tắt/bật lại phần mềm trên chó.** Gốc toạ độ bản đồ là **chỗ chó đứng lúc agent
khởi động** (dấu ★ “gốc” trên bản đồ). Bản đồ lưu từ lần trước chỉ khớp khi bạn **căn gốc**: đặt chó
đúng ★ (hoặc một chỗ đã biết), bấm **Căn gốc**, bấm chỗ chó đứng rồi kéo theo hướng mũi chó.
Chưa có định vị tự động trên bản đồ (bộ định vị 3D trong repo ROS chưa nối vào GoVoice).

| Phím | Việc |
|---|---|
| Esc | E‑STOP (hoặc huỷ chọn đích) |
| / | nhảy tới ô lệnh |
| M | bật/tắt mic |
| G | chọn đích trên bản đồ |
| F | camera bám robot đang chọn |
| Lăn chuột / kéo | phóng to / di chuyển bản đồ |

**Chống nghe nhầm tiếng TV:**
- Mic chỉ nhận câu có từ lệnh (đi, tới, xoay, tên đồ vật, …) và bỏ câu dài hơn 25 từ.
- Muốn chắc hơn thì điền ô **Từ gọi** (từ đánh thức), ví dụ "gô ơi". Khi đó robot chỉ nghe câu có gọi
  tên. Gọi riêng "gô ơi" thì robot đáp "Dạ?" và chờ lệnh 8 giây.
- "Dừng lại" luôn được nhận.

## Robot thật

### Cách mới (khuyên dùng): chế độ Chó thật, ngay trong app trên laptop

Bấm **Chó thật** trên thanh trên cùng (backend nạp lại ~3 s; lần mở sau nhớ chế độ đã chọn,
hoặc ép bằng `python3 studio/server.py --mode dog`). Làm theo 5 bước ở cột trái. Chi tiết và an toàn:
[`HUONG_DAN_CHO_THAT.md`](HUONG_DAN_CHO_THAT.md).

```
laptop (Studio)                                     chó (Orin, Foxy)
 giao diện + hiểu lệnh (Combo/Reflex/LLM)  ── SSH ──> deploy/start_stack.sh  (bridge kẹp tốc độ, READONLY hoặc LEVEL=n)
 DogProxyTools (robot "đại diện")          ── HTTP ─> deploy/dog_agent.py    (RealRobotTools: nhận thức + C1, chạy TẠI CHÓ)
   cổng 8790, token mỗi phiên, 5 lần/giây <─ JSON ──   trạng thái + bản đồ (zlib, ~5–15 kB)
                                                       /go2/cmd_vel -> go2_hardware_bridge -> SportClient.Move
```

- Vòng điều khiển chạy trên chó (Wi‑Fi chỉ mang lệnh và trạng thái). Laptop **không** vào DDS domain 1
  của chó, nên không gặp lỗi Fast DDS ↔ Cyclone làm bridge chết.
- Thử không cần chó: `GOVOICE_STUDIO_FAKE_DOG=1 python3 studio/server.py --mode dog`. SSH được giả lập,
  agent chạy `deploy/dog_agent.py --fake` trên 127.0.0.1 (căn hộ 10×8 m, 1 người đi lại). App hiện nhãn **CHÓ GIẢ**.
- Trước lần đầu: bấm **Chép phần mềm lên chó** ở bước 1 (chạy `deploy/make_bundle.sh`, scp, giải nén
  vào `~/govoice_real`), hoặc làm tay theo `deploy/DEPLOY.md` §1–2.

### Cách cũ: backend chạy trên chó

Backend chạy **trên chó** (Jetson, Python 3.8), còn app trên laptop nối tới qua Wi‑Fi:

```bash
# trên Jetson (sau start_real.sh phần bridge + realsense, hoặc tự bật chúng)
python3 studio/server.py --real --host 0.0.0.0 --port 8765
#   -> in ra: http://<ip>:8765/?token=XXXX

# trên laptop
govoice-studio --url "http://192.168.123.18:8765/?token=XXXX"
```

- Mọi lệnh từ máy khác phải có token. Token lưu ở `~/.config/govoice-studio/token` trên chó.
- Mở bằng điện thoại cũng được: dán URL có token vào trình duyệt.
- Chế độ `--real` chưa được thử trên phần cứng.

## Tài nguyên (đo trên laptop RTX 4060, ngày 21/11/2026)

| Tiến trình | RAM | CPU khi robot đứng | CPU khi robot đang đi |
|---|---|---|---|
| backend, gồm cả trợ lý GoVoice (bản đồ, A\*, LiDAR, D435i) | 180 MB | 19 % | 23 % |
| WebKit (vẽ giao diện) | 220 MB | 14 % | 36 % |
| cửa sổ GTK | 220 MB | 5 % | 18 % |

CPU tính theo % của **một** nhân.

- Bản đồ chỉ vẽ lại khi có thay đổi, tối đa 30 hình/giây.
- Khi cửa sổ bị thu nhỏ thì không vẽ.
- Trên Linux, Tauri cũng dùng chính WebKitGTK này nên RAM tương đương. Electron kèm theo
  nguyên một Chromium (~150 MB đĩa, thường 300–500 MB RAM).
