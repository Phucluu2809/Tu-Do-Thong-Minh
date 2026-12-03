# Báo cáo tổng thể hệ thống tủ giao nhận thông minh LockerHub

*Cập nhật ngày 02/12/2026 · Mô hình Raspberry Pi 4, bốn ngăn tủ*

## 1. Tóm tắt

LockerHub là hệ thống giao nhận kiện hàng tại sảnh tòa nhà. Cư dân đăng ký mã vận đơn trước khi giao. Người giao quét hoặc nhập mã tại trạm để mở ngăn phù hợp. Khi đến nhận, cư dân xác thực khuôn mặt một lần để tủ mở các ngăn đang chứa hàng của mình, sau đó lấy kiện và xử lý đóng từng ngăn. Ban quản lý theo dõi đơn, tình trạng cảm biến và các giao dịch cần đối soát.

Raspberry Pi chạy web, API, xử lý ảnh và điều khiển tủ. Firebase cung cấp xác thực và lưu nghiệp vụ trong cấu hình production mặc định. Hệ thống có chế độ mô phỏng để trình diễn từ đăng ký đến nhận hàng trên trình duyệt.

Báo cáo dựa trên mã và cấu hình đã đối chiếu, kết quả kiểm thử phần mềm ghi trong nhật ký dự án và quan sát USB trên Pi. Các kết quả mô phỏng và các hạng mục cần nghiệm thu tại tủ được trình bày ở mục 10.

## 2. Người sử dụng và chức năng

| Người dùng | Thao tác |
|---|---|
| Người giao hàng | Tại trạm, chọn **Gửi hàng**, quét hoặc nhập mã cư dân đã đăng ký, đặt kiện vào ngăn được chỉ định và hoàn tất theo hướng dẫn. |
| Cư dân | Đăng nhập, đăng ký mã vận đơn, xem đơn của mình, đăng ký mẫu mặt. Tại trạm, xác thực bằng camera để nhận các kiện thuộc tài khoản. |
| Ban quản lý | Tạo tài khoản cư dân, quản lý đơn, xem ngăn và nhật ký, đối soát đơn bất thường. Điều khiển cơ khí và phục hồi ngăn chỉ từ máy trạm với quyền phù hợp. |
| Tài khoản Viewer | Xem trạng thái ngăn rút gọn. API từ chối lệnh điều khiển và truy cập dữ liệu quản trị. |
| Thiết bị giám sát | Nếu được cấu hình khóa riêng, đọc trạng thái ngăn từ API dành cho thiết bị. Kênh này mặc định tắt. |

Web dùng tiếng Việt. Màn trạm đưa **Gửi hàng** và **Nhận hàng** lên đầu, làm nổi bật số ngăn trong lượt đang xử lý và hiển thị khung hình khi người dùng quét. Cư dân thấy kiện đang chờ nhận. Quản lý có bộ lọc **Cần xử lý**. Mục **Kiểm tra thiết bị** mở số đo và công cụ kiểm tra webcam theo yêu cầu.

## 3. Kiến trúc hệ thống

```mermaid
flowchart LR
    K["Web trạm trên Pi"] -->|HTTP loopback| G["FastAPI Gateway"]
    U["Web cư dân và quản lý"] --> P["Nginx HTTPS khi triển khai"]
    P -->|HTTP loopback| G
    G --> S["LockerService"]
    G -->|HTTPS| F["Firebase Authentication"]
    G --> C["Camera USB và xử lý ảnh cục bộ"]
    S --> C
    S --> H["Hardware Controller"]
    H --> D["Servo, HC-SR04, nút và LCD"]
    S --> T["Store"]
    T --> L["RAM hoặc Firestore theo profile legacy"]
    T --> Q["SQLite khi bật cấu hình tùy chọn"]
    Q --> O["Outbox"]
    O -->|HTTPS| E["Firestore edge_events"]
```

| Lớp | Mã chính | Trách nhiệm |
|---|---|---|
| Web | `dist/index.html`, `dist/app.js`, `dist/auth.js`, `dist/design.css` | Giao diện tĩnh, đăng nhập, biểu mẫu, giao dịch và cập nhật định kỳ qua HTTP. Không cần bước build frontend. |
| Gateway | `gateway/server.py`, `gateway/settings.py`, `gateway/security.py` | FastAPI, xác thực, phân quyền, chọn profile và cung cấp API. |
| Nghiệp vụ | `backend/app/domain/locker.py` | Chọn và giữ ngăn, điều phối xác thực, cấp ticket, theo dõi cảm biến, hoàn tất hoặc phục hồi giao dịch. |
| Lưu trữ | `gateway/store.py`, `backend/app/repositories/sqlite.py` | Trạng thái ngăn, đơn, nhật ký, biên nhận và nhật ký lệnh. |
| Đồng bộ | `backend/app/sync/outbox.py` | Gửi sự kiện SQLite lên Firestore khi bật đường chạy production SQLite. |
| Xử lý ảnh | `ai/camera/capture.py`, `ai/ocr/qr.py`, `ai/face/local.py` | Quản lý webcam, đọc QR và nhận diện mặt trên Pi. |
| Phần cứng | `hardware/controllers/gpio.py`, `hardware/controllers/lcd.py`, `gateway/servo_motion.py` | Đọc nút và cảm biến, điều khiển servo, cập nhật LCD. |
| Triển khai | `config/lockerhub.toml`, `deploy/` | Profile, service systemd, mẫu proxy HTTPS, firewall, SSH và audit. |

Entrypoint đang dùng là `gateway.server:app`. Các import tương thích dưới `gateway/` chuyển đến lớp hiện hành khi cần. Chạy một worker vì khóa camera, phiên quét và bộ điều phối tủ có trạng thái trong tiến trình.

## 4. Các chế độ chạy

| Chế độ | Phần cứng và xác thực | Lưu trữ mặc định | Mục đích |
|---|---|---|---|
| `demo` | Servo, cảm biến và LCD giả lập. Tài khoản mẫu. Nhận hàng bằng mã, bỏ qua xác thực mặt. | RAM | Trình diễn web và giao dịch. |
| `hardware` | GPIO thật, tài khoản thử, webcam và mẫu mặt thử tách khỏi production. | RAM | Nghiệm thu tại tủ với người vận hành. |
| `production` | GPIO thật, Firebase Authentication, webcam và mẫu mặt gắn với UID tài khoản. | Firestore | Vận hành với tài khoản và dữ liệu thật sau khi nghiệm thu. |

`config/lockerhub.toml` đang chọn `production`, backend `legacy` và tắt **Reset DEV**. Đây là cấu hình được lưu trong repo. Cần xem `/api/health` để xác nhận chế độ tiến trình đang phục vụ. Có thể chọn SQLite theo profile riêng. Các bí mật và tham số hiệu chuẩn lấy từ môi trường hoặc `.env`.

## 5. Luồng gửi, nhận và phục hồi

### 5.1. Đăng ký và gửi hàng

1. Cư dân đăng ký mã vận đơn dưới tài khoản của mình, hoặc quản lý tạo đơn cho một cư dân. Đơn bắt đầu ở trạng thái **Chờ giao**.
2. Tại trạm, người giao nhập mã hoặc quét QR. Gateway kiểm tra mã và tình trạng đơn. Dịch vụ chọn một ngăn đủ điều kiện, ghi giữ ngăn trước khi gửi lệnh mở.
3. Web hiện số ngăn để người giao đặt kiện. Với tủ thật, người giao kiểm tra tay và vật cản đã rời quỹ đạo cửa rồi xác nhận đóng.
4. Dịch vụ kiểm tra sự hiện diện của kiện theo quy tắc cảm biến. Nếu đạt, đơn chuyển sang **Trong tủ**. Trường hợp cảm biến chưa xác nhận, giao dịch giữ nguyên để người dùng xử lý.

Mã vận đơn chỉ được đăng ký lại khi lượt trước đã **Đã nhận** và mã đã hết liên kết với mọi ngăn. Lượt đăng ký lại tạo trạng thái chờ giao mới. Nhật ký và biên nhận cũ vẫn dùng để truy vết.

### 5.2. Nhận hàng

1. Tại trạm, chọn **Nhận hàng → Quét mặt** trên web hoặc nhấn nút **Face** trên tủ nếu có, rồi nhìn vào camera. Trong demo, giao diện dùng mã vận đơn để mô phỏng nhận hàng.
2. Dịch vụ nhận diện trong phạm vi các UID có đơn đang lưu trong ngăn. Khi xác thực đạt, dịch vụ mở lần lượt các ngăn đủ điều kiện của UID đó. Trình duyệt nhận danh sách ngăn và ticket riêng từng ngăn.
3. Người nhận lấy hết hàng và xác nhận đã kiểm tra vùng cửa của tất cả ngăn đang hiển thị, rồi bấm **Hoàn tất & đóng các ngăn**. Tủ lần lượt đóng và kiểm tra điều kiện hoàn tất của từng ngăn. Nếu một ngăn còn kiện hoặc báo lỗi, web dừng ở ngăn đó để xử lý.
4. Nếu chỉ một phần các ngăn mở được, hệ thống trả các ngăn đã giữ cùng cảnh báo để người dùng tiếp tục xử lý.

### 5.3. Trạng thái đơn và lỗi giao dịch

```text
Chờ giao → Đang gửi → Trong tủ → Đang lấy → Đã nhận
                         Một số giao dịch lỗi → Cần xử lý → Đã nhận / Đã hủy
```

- **Mất mạng hoặc hết thời gian chờ:** trình duyệt giữ ticket trong `sessionStorage` và tra trạng thái. Nếu có biên nhận, web kết thúc lượt. Nếu cần phục hồi, người dùng chỉ gửi lệnh mới theo bước API xác nhận.
- **Cảm biến không đạt:** web có thể yêu cầu mở lại ngăn để lấy hoặc đặt lại kiện. Lượt mở lại dùng lần thử riêng để tránh gửi trùng lệnh đã xử lý.
- **Quên lấy kiện:** đơn và ngăn được giữ theo kết quả kiểm tra. Khi cần quản lý hỗ trợ, quản lý kiểm tra thực tế và dùng luồng phục hồi hoặc đối soát. Đơn chưa rõ kết quả có trạng thái **Cần xử lý**.
- **Reset DEV:** chỉ khả dụng khi bật cờ trong TOML, có tài khoản Admin và thực hiện tại trạm. Chức năng giải phóng liên kết nghiệp vụ dựa trên xác nhận đã dọn bốn ngăn. Động cơ không được điều khiển trong thao tác reset.

## 6. Phần cứng, nút bấm và LCD

| Ngăn | Servo | HC-SR04 TRIG | HC-SR04 ECHO |
|---|---|---|---|
| 01 | BCM17 / chân 11 | BCM5 / chân 29 | BCM12 / chân 32 |
| 02 | BCM18 / chân 12 | BCM6 / chân 31 | BCM16 / chân 36 |
| 03 | BCM27 / chân 13 | BCM13 / chân 33 | BCM20 / chân 38 |
| 04 | BCM22 / chân 15 | BCM19 / chân 35 | BCM21 / chân 40 |

| Thiết bị | Cấu hình ghi nhận |
|---|---|
| Nút quét QR | BCM25 / chân vật lý 22 theo cấu hình tủ đã ghi nhận. Cực tính dùng `QR_BUTTON_ACTIVE_LOW`. |
| Nút quét mặt | BCM26 / chân vật lý 37 theo cấu hình tủ đã ghi nhận. Cực tính dùng `FACE_BUTTON_ACTIVE_LOW`. |
| LCD1602 I²C | SDA BCM2, SCL BCM3, bus 1, địa chỉ PCF8574 mặc định `0x27`. |
| Cảm biến vùng cửa ngăn 01 | Trong chế độ `hardware`, mặc định TRIG BCM23, ECHO BCM24 và ngưỡng 14 cm. |
| Webcam | USB qua V4L2. `CAMERA_DEVICE` chọn đường dẫn thiết bị, hoặc dùng `CAMERA_INDEX` khi chưa đặt đường dẫn. |

Đây là sơ đồ theo mã và cấu hình đã ghi nhận. Đối chiếu tủ thực tế trước khi đổi dây hoặc chỉnh góc. Servo cần nguồn phù hợp và chung GND với Pi. ECHO của HC-SR04 cần tương thích mức 3,3 V của GPIO. Xem [hướng dẫn nghiệm thu phần cứng](../HUONG_DAN_TEST_PHAN_CUNG.md).

**Nút bấm và camera.** Trạm khởi động ở trạng thái nghỉ. Cần có tab **Trạm giao nhận** trên Pi để nhận sự kiện nút. Nút bấm đổi chế độ quét, cập nhật LCD và gọi luồng camera tương ứng. Nếu bấm nút khác trước khi giữ ngăn, phiên quét cũ bị hủy và phiên mới được ưu tiên sau khi camera được giải phóng. Khi đã có giao dịch giữ ngăn, người dùng xử lý giao dịch cửa trước. Thời hạn quét mặc định là 30 giây, điều chỉnh bằng `STATION_BUTTON_TIMEOUT_SECONDS`. Quét thành công kết thúc phiên quét ngay. LCD hiển thị hướng dẫn, kết quả hoặc trạng thái nghỉ. Mã nội dung LCD theo nghiệp vụ nằm trong `backend/app/domain/locker.py`.

**Đóng cửa.** Demo có bộ đếm mặc định 15 giây từ khi trạng thái kiện và vùng cửa mô phỏng đạt điều kiện ổn định. Web và LCD mô phỏng hiển thị đếm ngược. Ở chế độ thật, thao tác đóng yêu cầu xác nhận của người vận hành. Góc servo hiển thị là góc lệnh, còn trạng thái khóa cửa cần kiểm tra thực tế. HC-SR04 đo khoảng cách. Việc triển khai tự đóng thật cần cơ chế bảo vệ độc lập đã được nghiệm thu.

## 7. Camera và nhận diện

- OpenCV mở webcam trên Pi và đọc QR. Xem trước mã từ camera Pi có thể hỗ trợ thêm mã vạch 1D nếu trình duyệt có `BarcodeDetector`.
- Luồng tự động lấy hình ngay từ camera đang quét. Web hiển thị hình và trạng thái để người dùng căn chỉnh. Bộ nhớ chỉ giữ khung JPEG tạm theo phiên, được dọn khi kết thúc, lỗi hoặc hủy.
- Cư dân có thể đăng ký mẫu từ ảnh, camera của thiết bị hoặc webcam tại Pi theo chế độ và quyền. Camera của trình duyệt cần quyền người dùng và ngữ cảnh bảo mật.
- Pi lưu mẫu khuôn mặt dạng vector theo mã băm UID. Ghi mẫu mới thay mẫu cũ sau khi xử lý thành công. Ảnh gốc phục vụ trích mẫu trong phiên xử lý.
- Luồng nhận diện theo nút cần một khuôn mặt khớp duy nhất một UID qua ba lần liên tiếp. Mặt lạ, nhiều mặt hoặc kết quả mơ hồ làm quá trình xác thực thất bại. Tủ chỉ mở theo kết quả xác thực đã được dịch vụ nghiệp vụ chấp nhận.

## 8. Dữ liệu, API và bảo mật

### 8.1. Tổ chức dữ liệu

| Nhóm dữ liệu | Vai trò |
|---|---|
| Tài khoản Firebase, claims `role`, `locker`, `apt` | Danh tính, phân quyền cụm tủ và căn hộ. Đơn liên kết với UID người nhận. |
| `orders`, `slots` | Trạng thái đơn và bốn ngăn. Giao dịch lưu trữ kiểm tra liên kết đơn/ngăn trước khi thay đổi trạng thái. |
| `events`, `receipts`, `hardware_commands` | Lịch sử nghiệp vụ, biên nhận chống lặp và truy vết các lệnh được ghi journal. Lệnh bảo trì thủ công có phạm vi riêng. |
| Mẫu khuôn mặt | File cục bộ trên Pi, production dùng `FACE_DIR`, hardware dùng thư mục thử riêng. |
| `sync_outbox` | Với SQLite, giữ sự kiện cần gửi và thử lại bằng ID cố định. |

Firestore legacy lưu nghiệp vụ dưới `lockers/{locker}`. SQLite dùng WAL và giữ dữ liệu cục bộ theo mode/cụm tủ. Đường đồng bộ SQLite hiện gửi sự kiện sang `edge_events`. Việc dựng lại dữ liệu cloud `orders/slots` từ sự kiện và migration production còn cần nghiệm thu. Xem [quy trình migration](SQLITE_MIGRATION.md).

### 8.2. Nhóm API chính

| Nhóm | Ví dụ | Truy cập |
|---|---|---|
| Sức khỏe và phiên | `GET /api/health`, `POST /api/auth/login`, `GET /api/me` | Health phục vụ kiểm tra, thông tin phiên yêu cầu token. |
| Cư dân | `GET /api/state`, `POST /api/register`, `GET /api/face`, `POST /api/face/photo` | Token hợp lệ và quyền tương ứng với thao tác. |
| Trạm | `POST /api/station/deposit-qr`, `pickup-face`, `complete`, `reopen`, `status` trong nhóm `/api/station/` | Máy trạm loopback và origin hợp lệ. Luồng quét tự động kiểm tra sequence, luồng cửa dùng ticket. |
| Quản trị | `/api/admin/orders`, `/api/admin/accounts`, `/api/admin/lockers/live` | Quyền Admin. Tạo tài khoản tại trạm và các thao tác cơ khí có thêm điều kiện nguồn và chế độ. |
| Thiết bị | `GET /api/device/status` | Khóa thiết bị riêng khi kênh đã bật, chỉ đọc trạng thái rút gọn. |

### 8.3. Bảo mật và quyền riêng tư

Gateway production xác minh Firebase ID token và quyền theo cụm tủ. Web giữ token trong RAM. Lượt thử đăng nhập bị giới hạn và Firebase xác thực mật khẩu hiện có. Khi cấp tài khoản mới, LockerHub yêu cầu ít nhất 6 ký tự và chặn mật khẩu mẫu hoặc mật khẩu chỉ lặp một ký tự. Firestore Rules trong repo từ chối truy cập trực tiếp từ client. Tài khoản dịch vụ của Gateway cần được kiểm tra IAM trên cloud. Proxy HTTPS dùng chứng chỉ thật khi triển khai, còn kiosk cùng máy dùng loopback. Dự án có mẫu cấu hình firewall, SSH và audit. Chính sách giữ dữ liệu, kiểm tra điện thoại qua HTTPS và ảnh bảo vệ vật lý còn thuộc đợt nghiệm thu. Xem [báo cáo bảo mật I1–I10](BAO_CAO_BAO_MAT_IOT.md).

## 9. Hướng dẫn chạy và chẩn đoán

### 9.1. Chạy demo riêng

Nếu muốn giữ profile đang lưu, tạo cấu hình demo tạm. Lệnh sau dùng cổng 8765 để tách khỏi gateway của tủ. Dừng bằng **Ctrl+C** và xóa file cấu hình tạm sau khi thử.

```bash
cd /home/pi/IoT_TuDoThongMinh
demo_config="$(mktemp)"
sed -E 's/^[[:space:]]*active_mode[[:space:]]*=.*/active_mode = "demo"/' config/lockerhub.toml > "$demo_config"
APP_MODE=demo LOCKERHUB_CONFIG="$demo_config" STATION_ORIGIN=http://127.0.0.1:8765 \
  .venv/bin/python -m uvicorn gateway.server:app \
  --host 127.0.0.1 --port 8765 --workers 1 --no-proxy-headers
rm -f "$demo_config"
```

Mở `http://127.0.0.1:8765` trên Pi. Vào **Trạm giao nhận**, đăng nhập tài khoản demo để kiểm tra cư dân hoặc quản lý. Tại trạm, thử mã mẫu `VN1001`, mô phỏng đặt kiện và nhận lại kiện. Một lượt nhận có thể kèm ngăn khác đã được nạp sẵn cho cùng cư dân demo.

### 9.2. Vận hành tủ thật

Trước khi chạy, kiểm tra dây, nguồn, cửa thực tế, profile, cấu hình webcam, thông tin đăng nhập và vùng trống trước cửa. Nếu triển khai bằng systemd, dùng một instance `lockerhub.service` và xem log bằng `journalctl -u lockerhub -f`. Khi đã có gateway chạy ở cổng mặc định, kiểm tra từ Pi:

```bash
curl --fail http://127.0.0.1:8000/api/health
```

Xem [quy trình cài đặt và chạy đầy đủ](../HUONG_DAN_CHAY_HE_THONG.md) và [unit systemd](../deploy/lockerhub.service).

| Hiện tượng | Nơi kiểm tra trước |
|---|---|
| Webcam không lên hình | `lsusb`, `lsusb -t`, `v4l2-ctl --list-devices`, đường dẫn `/dev/v4l/by-id/`. Khi USB đã được nhận, kiểm tra tiếp đường dẫn cấu hình và ứng dụng đang giữ camera. |
| Chuột sáng đèn nhưng Pi không thấy thiết bị | Dùng `sudo journalctl -kf -n 0` để xem sự kiện cắm lại. Thử một thiết bị đã xác nhận hoạt động trên từng nhóm cổng. Điện cấp và kết nối dữ liệu cần được kiểm tra riêng. |
| Bấm nút mà không hiện quét | Xem trạng thái nút trong **Kiểm tra thiết bị**, kiểm tra tab trạm, log `[BUTTON]`, mức nhả/cực tính và giao dịch đang giữ ngăn. |
| Ngăn báo còn hàng hoặc không hoàn tất | Xem số đo và lỗi của ngăn. Làm theo màn hình mở lại hoặc nhờ quản lý kiểm tra thực tế và đối soát. |
| Đăng nhập thất bại | Kiểm tra quyền theo cụm, trạng thái tài khoản, cấu hình Firebase và giới hạn lượt thử. |

## 10. Kiểm thử, kết quả và các hạng mục nghiệm thu

| Hạng mục | Kết quả đã ghi nhận |
|---|---|
| Bộ kiểm thử phần mềm toàn dự án | 292 đạt, 9 lỗi, 1 cảnh báo ở lượt gần nhất. Các lỗi liên quan kỳ vọng góc servo 140° trong khi cấu hình lúc kiểm thử là 135°, nội dung LCD lúc nghỉ và mock GPIO/QR. |
| Nhóm kiểm thử giao diện, nút, countdown, preview và bảo mật | 41 đạt, 1 cảnh báo. |
| Web ở kích thước điện thoại và máy tính | Firefox ESR headless kiểm tra 320/390/768/1440 px. Đã thử chuyển gửi/nhận, chẩn đoán, đăng nhập cư dân, quản lý và nhận hai ngăn. Bộ đếm đặt 2 giây riêng trong ca kiểm thử. |
| Quyền Admin, Viewer và khóa thiết bị | Các ca bảo mật mới đạt, gồm từ chối Admin khi chưa đăng nhập, chặn Viewer gửi lệnh, từ chối khóa sai và giới hạn đăng nhập. |
| Kiểm tra mẫu triển khai | Đã kiểm tra cú pháp nftables, SSH và unit systemd. HTTPS, firewall và auditd cần triển khai và xác nhận hiệu lực tại Pi. |
| Trạng thái USB của Pi | Lần đối chiếu cho báo cáo thấy root hub và hub VIA, chưa thấy webcam trong cây USB. Lịch sử kernel từng nhận `0c45:6366` rồi ghi lỗi `-71` khi giao tiếp với nhánh USB 2.0. Cần xử lý kết nối USB trước khi nghiệm thu quét thật. |

Các kết quả pytest/Firefox là bằng chứng từ đợt kiểm thử trước đã ghi trong [nhật ký task](TASK_STATE.md). Đợt viết báo cáo đối chiếu mã, tài liệu và trạng thái USB, không khởi động sản xuất hay phát lệnh cửa.

Thứ tự nghiệm thu đề xuất:

1. Xác nhận webcam xuất hiện trong USB/V4L2, thử hình và thử QR tại trạm. Sau đó thử nhận diện đúng người, sai người và trường hợp có nhiều mặt.
2. Có người vận hành tại tủ để xác nhận dây, nút, LCD, nguồn, hành trình servo và điều kiện cảm biến của cả bốn ngăn. Đối chiếu góc thực tế với cấu hình trước khi sửa các ca kiểm thử.
3. Chạy một lượt giao và nhận thật có kiểm soát. Kiểm tra nhận nhiều ngăn, kiện còn trong tủ, mất kết nối và thao tác đối soát.
4. Nghiệm thu HTTPS và truy cập bằng điện thoại, firewall sau khi nạp, quyền Firebase IAM, log audit, lịch lưu dữ liệu và ảnh bảo vệ khoang Pi.
5. Nếu chọn SQLite cho production, thực hiện sao lưu, migration thử và kiểm tra đồng bộ trước khi chuyển dữ liệu thật.

## 11. Tài liệu liên quan

- [README và cấu trúc repo](../readme.MD)
- [Kiến trúc và luồng kỹ thuật hiện tại](ARCHITECTURE.md)
- [Master spec và kiến trúc mục tiêu V2](../LOCKERHUB_V2_VIBE_CODING_MASTER.md)
- [Hướng dẫn chạy hệ thống](../HUONG_DAN_CHAY_HE_THONG.md)
- [Hướng dẫn kiểm tra phần cứng](../HUONG_DAN_TEST_PHAN_CUNG.md)
- [Yêu cầu và đối chiếu kiểm thử](../KIEM_TRA_YEU_CAU.md)
- [Báo cáo bảo mật IoT I1–I10](BAO_CAO_BAO_MAT_IOT.md)
