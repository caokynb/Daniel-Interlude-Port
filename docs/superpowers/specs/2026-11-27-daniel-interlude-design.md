# Thiết kế: Mở rộng Daniel hỗ trợ Live Overlay cho Interlude (và giữ nguyên osu!)

## 1. Mục tiêu & Lý do (Intent & Why)
Mở rộng công cụ **Daniel** (hiện chỉ hỗ trợ `osu!mania` 4K qua `tosu` hoặc `osu_memory`) để hoạt động làm **live overlay cho cả game Interlude (YAVSRG)** tại `D:\Games\Interlude-win64`, đồng thời giữ nguyên hỗ trợ osu! trong cùng một ứng dụng thống nhất.

Lõi tính độ khó của Daniel (`xdc1.exe` + `dan_scale`) hoàn toàn độc lập với osu!: chỉ cần chuỗi nốt 4K `(column, head_ms, tail_ms)` đã chia cho hệ số tốc độ (`rate`) là tính ra được bậc Dan, rating, skillsets và đồ thị strain. Vì [Interlude.exe](file:///D:/Games/Interlude-win64/Interlude.exe) (`.NET 9.0.22` 64-bit) không có WebSocket API cục bộ kiểu `tosu`, phiên bản mở rộng sẽ dùng một helper .NET nhỏ đọc bộ nhớ tiến trình ở chế độ chỉ đọc qua **ClrMD (`Microsoft.Diagnostics.Runtime`)** kết hợp giải mã trực tiếp dữ liệu nốt từ bộ nhớ/database của Interlude.

---

## 2. Phạm vi (Goals, Non-goals, Anti-goals)

### Goals
* **Live overlay cho Interlude**: Tự động phát hiện `Interlude.exe`, đọc chart 4K đang chọn/đang chơi, `rate`, mod, màn hình hiện tại (`LevelSelect`, `Lobby`, `Play`, `Practice`, `Replay`, `Score`) và thời gian phát nhạc (`ms`).
* **Hỗ trợ mod thay đổi nốt (theo lựa chọn 1A)**: Đọc trực tiếp chart **đã áp mod** (`NoLN`, `Inverse`, `Randomise`, `MoreNotes`, `ColumnSwap`...) từ `ModdedChart` trong bộ nhớ Interlude.
  * Khi `NoLN` đang bật trong Interlude: tính theo chart đã loại bỏ LN.
  * Khi `NoLN` không bật: phím `L` của Daniel vẫn bật/tắt LN độc lập như bên osu!.
* **Hỗ trợ chế độ Replay (theo lựa chọn 2)**: Khi xem Replay trong Interlude, tính bậc Dan và skillset theo **`rate` và `with_mods` gốc của chính replay đó** (không bị ảnh hưởng bởi tốc độ tua `playback_speed` hay rate ngoài menu), đồng thời bám tiến độ phát lại trên đồ thị.
* **Chuyển nguồn ưu tiên cố định & phím tắt chuyển tay (theo lựa chọn 3B)**: Có thứ tự ưu tiên cố định, nhưng **tự động nhường khi `tosu` chạy ngầm ở trạng thái rảnh `waiting_map`** (không có osu! mở map) để không chặn Interlude; kèm phím tắt chuyển nguồn thủ công trên overlay (`Auto` / `Interlude` / `osu!`).
* **Hỗ trợ song song cả osu! và Interlude** trên mã nguồn Python chính thức của `TheBagelOfMan/Daniel`, kèm `xdc1.exe` và `icon.ico` trích từ [Daniel-v2.1.exe](file:///C:/Users/Admin/Downloads/Daniel-v2.1.exe).

### Non-goals
* Không patch, sửa đổi hay thay thế file `Interlude.exe` hoặc `Daniel-v2.1.exe` gốc.
* Không hỗ trợ các keymode khác 4K (`Keys != 4`); khi gặp map khác 4K sẽ hiển thị trạng thái không hỗ trợ tương tự Daniel gốc.
* Không làm trình duyệt/chấm điểm hàng loạt thư viện `charts.db` offline trong phạm vi phiên bản này.

### Anti-goals
* Không scan chữ ký byte thô trên tiến trình `.NET 9.0` 64-bit dễ gãy khi game cập nhật hoặc GC dịch chuyển đối tượng.
* Không tạm dừng (`suspend`) tiến trình `Interlude.exe` khi poll dữ liệu (tránh gây drop FPS).
* Không yêu cầu quyền Administrator (`asInvoker`).

---

## 3. Các hướng tiếp cận đã cân nhắc (Approaches)
1. **Cách 1 (Đã chọn & đã kiểm chứng kỹ thuật bằng spike thực tế)**: Dùng helper C# (`InterludeReader`) dựa trên `Microsoft.Diagnostics.Runtime` (ClrMD 4.2+) gắn vào tiến trình `Interlude.exe` (`suspend: false`), đọc theo tên field quản lý bởi F# (`SelectedChart`, `Screen`, `SongPlayer`, `ReplayControls`), kết hợp với mã nguồn Python `TheBagelOfMan/Daniel` và `xdc1.exe`.
   * *Đánh đổi*: Cần .NET runtime/DAC (`mscordaccore_universal.dll` đi kèm ClrMD 4.2); đổi lại giữ nguyên game gốc `Interlude.exe` auto-update bình thường và độ trễ đọc thực tế đo được chỉ ~`6–25 ms`/lần poll.
2. **Cách 2 (Không chọn)**: Tự build lại mã nguồn mở GPLv3 của `YAVSRG/YAVSRG` để gắn thêm WebSocket server cục bộ kiểu `tosu` (buộc người dùng thay thế `Interlude.exe` gốc và mất auto-update).
3. *(Đã loại)* Scan pattern bộ nhớ thô từ Python kiểu `osu_memory.py` trên `.NET 9.0` 64-bit.

---

## 4. Kiến trúc & Các quyết định kỹ thuật

### 4.1. Cấu trúc dự án mới (Quyết định triển khai)
Tạo dự án tại `C:\Users\Admin\.gemini\antigravity\scratch\daniel-interlude\`:
* **Nền tảng mã nguồn Daniel *(call đã chốt)***: Dùng trực tiếp mã nguồn Python chính thức từ repo công khai `TheBagelOfMan/Daniel` (`src/daniel.py`, `src/algorithm.py`, `src/dan_scale.py`, `src/graph_fast.py`, `src/osu_file_parser.py`, `src/osu_memory.py`), kết hợp `xdc1.exe` và `icon.ico` trích xuất từ `Daniel-v2.1.exe` vào `assets/` — đảm bảo 100% tương thích thuật toán và giao diện Daniel gốc mà không phải dịch ngược bytecode.
* `InterludeReader/`: Project C# (.NET 10, ClrMD `4.2.x`) biên dịch sẵn để Python gọi qua `stdin`/`stdout` JSON lines.
* `src/interlude_memory.py`: Quản lý tiến trình con `InterludeReader`, kiểm tra tiến trình `Interlude.exe`, phát tín hiệu state về `daniel.py`, tự động nối lại nếu game khởi động lại.
* `src/interlude_db.py`: Fallback giải mã `Chart` BLOB từ `<game_dir>/Songs/charts.db` (chế độ SQLite read-only `?mode=ro`) khi cần đối chiếu/kiểm thử hoặc khi `WITH_MODS` chưa khởi tạo.
* `run_daniel.bat` *(call đã chốt)*: Script chạy nhanh ứng dụng bằng Python trên máy (kèm tùy chọn đóng gói PyInstaller nếu muốn).

### 4.2. Đọc trạng thái live & chart đã áp mod từ `InterludeReader`
`InterludeReader` gắn vào `Interlude.exe` (`suspend: false`), tìm static fields theo **tiền tố tên** (bỏ hậu tố `@<số_dòng>` để bền qua các bản cập nhật Interlude):
1. **Xác định màn hình hiện tại** (`Interlude.dll` -> `<StartupCode$Interlude>.$Screen`):
   * Đọc `current_type@` (`Interlude.UI.ScreenType`: `SplashScreen=0`, `MainMenu=1`, `Lobby=2`, `LevelSelect=3`, `Play=4`, `Practice=5`, `EditHud=6`, `Replay=7`, `Score=8`).
2. **Xác định nguồn chart, mod và rate theo màn hình**:
   * **Khi ở `Replay` (`ScreenType == Replay`)**: Đọc `current@` (`ReplayScreen`) -> tìm `ReplayControls` (hoặc trường `with_mods` + `rate` trên `ReplayControls` / `ReplayScreen`) để lấy **`ModdedChart` (`with_mods`)** và **`rate` gốc của replay** (không dùng `playback_speed` để tính Dan).
   * **Các màn hình khác (`LevelSelect`, `Lobby`, `Play`, `Practice`, `Score`)**: Đọc `<StartupCode$Interlude>.$SelectedChart`:
     * `CACHE_DATA@` -> `ChartMeta` (`Hash@`, `Keys@`, `Title@`, `DifficultyName@`).
     * `_rate@` -> `Get@.x.contents@` (rate đang chọn).
     * `WITH_MODS@` -> `ModdedChart` (`Keys@`, `Notes@`, `ModsSelected@`, `ModsApplied@`, `Status@`).
3. **Trích xuất nốt từ `ModdedChart.Notes@` *(call đã chốt để nhẹ & nhanh)***:
   * `Notes@` là mảng `TimeItem<byte[]>[]` chứa sẵn tất cả nốt đã áp mod (`NoLN`, `Inverse`, `Randomise`, `MoreNotes`, `ColumnSwap`...).
   * `InterludeReader` chỉ đọc và tuần tự hóa `Notes@` khi **chữ ký `(chart_key, mods_sig)` thay đổi** (hoặc khi `WITH_MODS` vừa tính xong), gửi kèm một lần trong JSON line để tránh gửi lại hàng nghìn nốt mỗi 30 ms.
   * Khi chưa đổi bài/đổi mod, mỗi nhịp ~30 ms chỉ đọc và xuất metadata gọn (`hash`, `rate`, `time_ms`, `playing`, `state_tag`, `screen_type`, `no_ln`).
   * *Ghi nhận `NoLN`*: Kiểm tra `ModsSelected@` / `ModsApplied@` (hoặc khóa `"NoLN"` / `"noln"` trong map mod) để báo cờ `no_ln=True` cho `daniel.py`. Khi `no_ln=True`, thuật toán luôn tính theo chart đã bỏ LN; khi `no_ln=False`, phím `L` của Daniel bật/tắt LN như bình thường.
4. **Đọc thời gian nhạc & trạng thái phát**:
   * Đọc `<StartupCode$Percyqaz-Flux>.$Audio` -> `Song@` (`Percyqaz.Flux.Audio.SongPlayer`, fallback quét heap nếu cần): `time_at_start_of_frame`, `rate`, `loading`, `state._tag`, `song.Playing@`.
   * Lưu ý kiểm chứng lúc triển khai: xác nhận đơn vị `time_at_start_of_frame` khi chạy `rate != 1.0` trong Interlude để `FastGraph.update_position` chạy khớp chính xác thanh tiến độ trên đồ thị.

### 4.3. Điều phối nhiều nguồn (`osu!` / `tosu` / `Interlude`) & UI *(3B)*
* **Chế độ mặc định (`Auto`, ưu tiên cố định)**:
  * Thăm dò theo thứ tự: `tosu` (chỉ nhận quyền ưu tiên nếu `tosu` thực sự có dữ liệu osu!, **bỏ qua nếu `tosu` chỉ mở ngầm ở `waiting_map`**) -> `osu!.exe` -> `Interlude.exe`.
  * Khi một nguồn đã kết nối, giữ cố định nguồn đó cho đến khi tiến trình/kết nối đóng, hoặc khi người dùng bấm phím tắt chuyển nguồn.
* **Phím tắt chuyển nguồn thủ công *(call đã chốt)***: Thêm phím tắt (ví dụ **`M`**) trên cửa sổ Daniel để xoay vòng chế độ nguồn (`Auto` -> `Interlude` -> `osu!`) và reset sạch UI/graph khi chuyển nguồn.
* **Xử lý Pause markers trên Interlude *(call đã chốt)***: Chỉ cho phép gắn vạch đỏ pause (`add_pause_marker`) khi đang ở màn hình `Play` / `Practice` / `Replay` (tránh nhạc preview lặp lại ở `LevelSelect` vẽ vạch đỏ giả), và xóa pause markers khi tua ngược trong `Replay` hoặc lặp đoạn trong `Practice`.

---

## 5. Kiểm thử & Xác minh
* Kiểm thử đơn vị cho bộ chuyển đổi `Notes@` -> `(col, head_ms, tail_ms)` và `interlude_db.py` (đối chiếu kết quả `xdc1` với file `.origins/*.osu` gốc).
* Kiểm thử tích hợp với `Interlude.exe` đang chạy thực tế: kiểm tra chuyển bài, chỉnh rate lẻ (`1.075x`, `1.2x`), bật/tắt mod (`NoLN`, `Inverse`, `Randomise`), bấm `L`, chạy Gameplay + Pause, và mở Replay với `playback_speed` khác `rate`.
* Kiểm thử không làm vỡ luồng osu! hiện có (`tosu` / `osu_memory`).
