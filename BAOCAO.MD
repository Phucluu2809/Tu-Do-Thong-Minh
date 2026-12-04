# Báo cáo triển khai 10 yêu cầu LockerHub

Ngày 03/12/2026. Bản ứng dụng `2026.12.03-compliance.1`. Phạm vi gồm web responsive, FastAPI Gateway trên Raspberry Pi, Firebase, bộ điều khiển bốn ngăn và các cấu hình triển khai trong repository. Kiểm thử giao diện và luồng giao nhận dùng mô phỏng. Kết quả nghiệm thu trên tủ thật cần được bổ sung riêng.

## 1. Đối chiếu A1–B6

| Mã | Đã triển khai | Minh chứng và việc còn phải nghiệm thu |
|---|---|---|
| **A1** | Web máy tính/điện thoại gửi yêu cầu qua Gateway. Gateway kiểm quyền, điều phối nghiệp vụ và gửi lệnh qua Hardware Controller. Thiết bị trả số đo và kết quả thực thi, trạng thái được web đọc từ cache hoặc lưu tại Store. | Sơ đồ bên dưới và [kiến trúc hiện tại](docs/ARCHITECTURE.md). |
| **A2** | Authentication bằng Firebase. Collect đọc số đo, sự kiện và trạng thái đơn. Control điều phối mở ngăn theo UID hoặc yêu cầu bảo trì được duyệt. Keep-alive dùng agent HTTPS gửi mỗi 25 giây, khóa riêng và báo mất kết nối sau 75 giây. Có đường đồng bộ heartbeat ẩn danh lên Firestore. | Kiểm tra khóa sai và chuyển trạng thái theo đồng hồ mô phỏng. Cần chứng chỉ, cấu hình khóa và kiểm tra heartbeat thật trên Pi/Cloud. |
| **A3** | Pi đọc hai nút, cảm biến và điều khiển đúng servo theo số ngăn. Mã lệnh được ghi trước khi điều khiển, kết quả lệnh được ghi ACK hoặc lỗi. Lượt bảo trì gắn ngăn với yêu cầu và giữ ngăn khỏi cấp phát cho đơn. | Mô hình hiện dùng servo, nên phần rơ-le cần đối chiếu sơ đồ và thiết bị thật trước khi bổ sung driver. Chưa có kết luận đã gài khóa cơ khí. Không dùng chế độ tiết kiệm điện cho Pi trong thiết kế này. |
| **A4** | Dashboard hiển thị ngăn, kết nối, heartbeat, đơn và nhật ký. Admin được gửi yêu cầu mở ngăn trống từ xa. Yêu cầu vào hàng đợi 120 giây và cần Admin xác nhận tại trạm với ngăn/vùng cửa đã kiểm tra. | Thử yêu cầu chưa duyệt không quay servo, duyệt lần hai bị từ chối. Pi hiện báo chưa có cảm biến xác nhận cửa/khóa. Cảm biến khoảng cách dùng để phân loại kiện và vùng cửa khi có cấu hình, còn trạng thái khóa cần đầu vào riêng. |
| **B1** | Firebase ID token đã kiểm tra thu hồi, role, cụm tủ và scope của API. Frontend escape dữ liệu, CSP hạn chế script và API có Pydantic kiểm tra đầu vào. SQLite dùng truy vấn tham số hóa. Firestore Rules khóa truy cập trực tiếp từ client. | Kiểm tra 401/403, phân quyền Admin/Viewer, quyền file trên Pi và cấu hình máy chủ. Quyền IAM và Rules đã publish cần xác nhận trong dự án cloud. |
| **B2** | Cư dân tạo OTP 8 chữ số, 180 giây, ràng buộc với UID xác thực. Tại trạm, xác minh và thu hồi mã trong cùng phần khóa đồng bộ. Mã đã dùng, hết hạn hoặc bị thay thế bị từ chối. Store kiểm tra UID, đơn đang gửi tủ và liên kết ngăn trước khi mở. Khóa thiết bị tách khỏi tài khoản. | Hai luồng dùng cùng OTP chỉ có một luồng nhận UID. Thử sửa UID gửi lên vẫn chỉ mở ngăn đúng chủ. QR mã vận đơn tiếp tục dùng cho giao hàng, còn OTP là mã mở ngăn dùng một lần. |
| **B3** | Gateway chỉ bind loopback. Mẫu Nginx hỗ trợ TLS 1.2/1.3 và chặn API thao tác tại tủ từ proxy. Agent heartbeat và kết nối Firebase kiểm tra chứng chỉ. Mẫu nftables giới hạn cổng và SSH theo dải quản trị. | Đã kiểm tra cú pháp firewall/SSH và kiểm tra cấu hình unit. Cần triển khai hostname, chứng chỉ và rules tại Pi rồi đo cổng từ máy khác. |
| **B4** | Chỉ hiện preview cho phiên trạm, frame tạm trong RAM. Cư dân có thể xóa mẫu mặt của mình. Khi bật khóa dữ liệu máy chủ, nhật ký mới, dữ liệu log trong outbox và mẫu mặt mới được mã hóa Fernet. Tác vụ nền dọn sự kiện và mặt quá hạn. | Thử ciphertext trong SQLite, giải mã mẫu và xóa bản ghi quá hạn bằng dữ liệu giả. Cần cấp khóa máy chủ, sao lưu và xử lý dữ liệu cũ theo mục 5 trước nghiệm thu. |
| **B5** | Production tắt tài khoản demo, tài liệu API công khai và các cửa DEV trong cấu hình repo. Công cụ cập nhật kiểm chữ ký Ed25519 của manifest, kiểm SHA-256 và tạo bản staging độc quyền. Bản bị sửa hoặc sai chữ ký bị từ chối. | Cần chốt và bảo vệ khóa phát hành tin cậy, xác minh tài khoản thử đã đổi hoặc thu hồi. OTA gateway đã có mã tải và xác minh qua HTTPS, đợi tủ rảnh, kiểm tra bản mới và khôi phục khi lỗi. Cần nghiệm thu trên Pi. Xem [kịch bản OTA](docs/OTA.md). |
| **B6** | Đã ghi phương án nghiệm thu khoang khóa, dây điều khiển, khóa cổng USB/UART và danh sách minh chứng ở mục 7. | Cần người tại tủ kiểm tra và chụp ảnh. Phần mềm không thể xác nhận khoang đã lắp khóa hay cổng đã che kín. |

## 2. Kiến trúc và ranh giới điều khiển

```mermaid
flowchart LR
    Web["Web cư dân và Admin"] -->|HTTPS| Proxy["Nginx"]
    Proxy -->|Loopback| GW["FastAPI trên Pi"]
    Kiosk["Web tại tủ"] -->|Loopback| GW
    Agent["Agent keep-alive"] -->|HTTPS và khóa riêng| Proxy
    GW -->|TLS| FB["Firebase Auth / Firestore"]
    GW --> Access["OTP và yêu cầu mở"]
    GW --> Service["LockerService"]
    Service --> Store["Firestore hoặc SQLite"]
    Service --> Controller["Hardware Controller"]
    Controller --> Cabinet["4 servo / cảm biến / nút / LCD"]
    Cabinet -->|Số đo| Controller
    Controller -->|Cache trạng thái và kết quả lệnh| GW
```

Các lệnh servo đi từ nghiệp vụ đến đúng Hardware Controller. Giao diện dùng kết quả lệnh để hướng dẫn kiểm tra tại chỗ. Khi chưa có công tắc cửa hoặc tín hiệu khóa, hệ thống hiển thị trạng thái chưa xác minh. Thay đổi này giữ điều kiện an toàn khi đóng cửa, chân GPIO, góc servo và ngưỡng hiện diện đang lưu trên Pi.

## 3. Cách sử dụng

### Cư dân nhận hàng bằng OTP

1. Đăng nhập, mở **Tổng quan** và bấm **Tạo mã nhận hàng** khi có kiện đang chờ.
2. Tại máy trạm, chọn **Nhận hàng → Nhận bằng mã một lần** và nhập 8 chữ số.
3. Gateway dùng UID gắn với mã để mở các ngăn có kiện đủ điều kiện của người đó. Người dùng lấy hết kiện và xác nhận vùng cửa trước khi hoàn tất.
4. Cấp lại mã sẽ làm mã trước mất hiệu lực. Gateway chỉ giữ băm của mã trong RAM. Restart sẽ vô hiệu mọi OTP và yêu cầu mở còn chờ. Nếu mã đã được nhận mà cảm biến hoặc lệnh cửa báo lỗi, kiểm tra ngăn và tạo mã mới khi giao dịch trước đã được xử lý.

### Quản lý gửi yêu cầu mở ngăn từ xa

1. Production chỉ bật sau khi cấu hình `LOCKERHUB_REMOTE_REQUESTS=1`. Demo cung cấp luồng này để thử mô phỏng.
2. Qua web quản trị, mở **Quản lý ngăn tủ**, chọn ngăn và bấm **Gửi yêu cầu**. Gửi yêu cầu chưa tác động đến servo.
3. Admin tại trạm kiểm tra ngăn trống và vùng cửa, sau đó bấm **Duyệt tại tủ**. Hệ thống kiểm thêm số đo, trạng thái đơn, mốc servo và hạn của yêu cầu.
4. Sau khi làm xong, dùng lệnh **Đóng** tại trạm với xác nhận vùng cửa. Nếu gateway đã khởi động lại, kiểm tra vị trí cửa và nhập mốc đang quan sát trước khi tiếp tục. File đánh dấu giữ ngăn bảo trì của production nằm trong thư mục dữ liệu cục bộ và tồn tại qua restart.
5. Khi mất phản hồi hoặc báo lỗi điều khiển, giữ ngăn để kiểm tra tại chỗ. Trạng thái **Đã gửi lệnh mở** là kết quả phần mềm.

## 4. Mạng và Keep-alive

- Cài DNS và chứng chỉ tin cậy rồi cấu hình [Nginx](deploy/nginx.conf.example). Chỉ proxy HTTPS được đưa ra LAN. Gateway vẫn nghe `127.0.0.1:8000`. Cấu hình mẫu giữ các endpoint gắn với máy trạm trong loopback.
- Chỉnh subnet quản trị theo mạng thật. Kiểm tra `sudo nft -c -f deploy/lockerhub-firewall.nft.example` và quy tắc SSH trước khi áp dụng từ console Pi. Xác minh bằng `ss -lntup` và `nft list ruleset`. Giữ cổng pigpiod và VNC trong vùng được phân quyền theo nhu cầu vận hành.
- Tạo hai khóa riêng nếu bật cả đọc trạng thái và heartbeat. `LOCKERHUB_DEVICE_KEY` dùng cho đọc telemetry rút gọn. `LOCKERHUB_HEARTBEAT_KEY` dùng riêng cho gửi heartbeat. Mỗi khóa cần tối thiểu 32 ký tự. Giữ khóa gateway trong môi trường máy chủ và cấu hình khóa heartbeat tương ứng trong `/etc/lockerhub/heartbeat.env` với quyền hạn chế.
- Đặt `LOCKERHUB_HEARTBEAT_URL=https://TEN_MIEN/api/device/heartbeat` trong môi trường agent. Cài [service](deploy/lockerhub-heartbeat.service) và [timer](deploy/lockerhub-heartbeat.timer), rồi bật timer. Agent chỉ gửi đến URL HTTPS đã cấu hình, kiểm tra chứng chỉ và từ chối chuyển hướng.
- Nếu cần giám sát từ Cloud khi Pi mất mạng, bật `LOCKERHUB_HEARTBEAT_FIRESTORE=1` sau khi kiểm tra IAM. Gateway ghi một dấu thời gian máy chủ vào `lockers/{locker}/telemetry/heartbeat`. Công cụ giám sát Cloud có quyền đọc so tuổi bản ghi với `timeoutSeconds=75`. Dấu thời gian cũ cho biết trạm ngừng cập nhật.

## 5. Dữ liệu và quyền riêng tư

| Dữ liệu | Cách xử lý |
|---|---|
| Token, OTP và hàng đợi mở | RAM. QR/Face preview tồn tại theo phiên và không ghi ảnh gốc ra đĩa. |
| Nhật ký nghiệp vụ | Admin đọc qua Gateway. Khi cấu hình khóa bảo vệ, nội dung sự kiện mới mã hóa và chỉ để ngoài lớp mã hóa thời gian cần cho dọn dữ liệu. Mặc định khi bật bảo vệ, sự kiện hết hạn sau 90 ngày. |
| Outbox | Khi bật bảo vệ, payload ghi mới được mã hóa trước khi lưu và gửi, khóa bản ghi không chứa mã vận đơn. Outbox đã đồng bộ được dọn khi hết hạn. Outbox chưa đồng bộ được giữ để bảo toàn lần gửi lại. |
| Mẫu nhận diện | Lưu trên Pi, định danh theo băm UID. Bản mới được mã hóa khi có khóa dữ liệu. Mặc định hết hạn sau 365 ngày khi bật bảo vệ. Cư dân có nút xóa mẫu. |
| Ảnh chân dung hồ sơ | Cư dân chủ động tải lên và có thể xóa. Pi lưu bản JPEG thu nhỏ tối đa 384 px, mã hóa với khóa cục bộ, và chỉ trả về cho chủ tài khoản. Hạn lưu mặc định 365 ngày. Ảnh hồ sơ tách riêng với mẫu nhận diện. |
| Đơn, ticket, receipt và nhật ký lệnh kỹ thuật | Giữ để xử lý nghiệp vụ, truy vết kết quả lệnh và chống phát lại. Tác vụ dọn sự kiện không xóa đơn đang giao nhận hoặc receipt. Với SQLite production, lưu trên volume mã hóa và giữ quyền file hạn chế. |

Đặt khóa Fernet duy nhất của trạm ở môi trường tin cậy, ví dụ `/etc/lockerhub/gateway.env`. Có thể bật `LOCKERHUB_REQUIRE_DATA_PROTECTION=1` để Gateway từ chối khởi động production nếu thiếu khóa. Chọn hạn qua `LOCKERHUB_EVENT_RETENTION_DAYS` và `LOCKERHUB_FACE_RETENTION_DAYS`. Có thể sao lưu khóa trong kho bí mật để phục hồi. Khi bảo vệ đã dùng, cần giữ đúng khóa để đọc dữ liệu hoặc có quy trình luân chuyển đã thử.

Đợt triển khai này không tự ghi đè kho dữ liệu cũ. Bản ghi cũ có ngày lưu tham gia dọn theo hạn sau khi bật và sao lưu. Mẫu mặt cũ cần người dùng đăng ký lại hoặc quy trình chuyển đổi được duyệt để có bản mã hóa. Đối chiếu riêng các bản sao, backup, WAL, `edge_events` cũ chưa có trường thời gian cấp tài liệu và dữ liệu Cloud trước khi tuyên bố đã dọn hết lịch sử nhạy cảm.

## 6. Phiên bản và kiểm tra cập nhật

Quản lý khóa Ed25519 riêng ở máy phát hành. Manifest JSON chứa `version`, `artifact` đúng tên file và `sha256` chữ thường. Ký trực tiếp các byte của manifest. Pin khóa công khai đã đối chiếu qua kênh tin cậy và chỉ dùng bản staging đã xác minh:

```bash
.venv/bin/python tools/verify_update.py \
  /etc/lockerhub/release-public.pem manifest.json manifest.sig release.tgz release.verified.tgz
```

Nếu lỗi thì dừng nâng cấp. Nếu hợp lệ, sao lưu, đối chiếu phiên bản dự kiến rồi cài theo quy trình vận hành. Công cụ tạo bản đã xác minh với tên mới, tránh ghi đè file cũ. Tích hợp OTA cho ứng dụng gateway đã có mã và unit triển khai. Tủ thật chưa chuyển sang unit OTA. Xem [hướng dẫn OTA](docs/OTA.md). Kiểm tra riêng, rồi thu hồi hoặc đổi các tài khoản và khóa từng dùng trong đợt thử.

## 7. Nghiệm thu vật lý và vận hành

- Đối chiếu phần cứng đang dùng với yêu cầu rơ-le. Ghi model, sơ đồ dây, nguồn, cách ly và trạng thái mất nguồn. Nếu mô hình tiếp tục dùng servo, ghi rõ cơ cấu thực tế trong biên bản.
- Chụp khoang kỹ thuật có khóa, vị trí Pi/driver/dây tín hiệu và cửa bảo trì. Xác nhận USB/UART/SD chỉ tiếp cận khi mở khoang hoặc qua nắp bảo trì. Che thông tin định danh hoặc bí mật trước khi chụp.
- Nếu lắp cảm biến cửa hoặc khóa, kiểm tra tín hiệu từng ngăn ở các tình huống mở, đóng và đứt dây. Cần ánh xạ tín hiệu thật trước khi dùng làm xác nhận cửa.
- Nghiệm thu web điện thoại qua HTTPS, firewall, tài khoản Firebase và mất kết nối đột ngột. Thử một kiện trong các luồng mặt và OTP, ngăn bảo trì, trạng thái đọc lỗi và xác nhận cửa thực tế.
- Thu ảnh và log đã che bí mật để bàn giao. Chỉ chuyển sang vận hành sau khi đã kiểm tra hệ thống và khôi phục từ bản sao.

## 8. Kết quả kiểm thử

- `.venv/bin/python -m pytest -q tests` đạt **320 ca**, exit 0, có một cảnh báo deprecation từ TestClient của Starlette. Ca chuyên biệt kiểm tra tranh chấp mã, hạn mã, quyền điều khiển, restart, khóa heartbeat, dữ liệu mã hóa, dọn theo hạn và xác minh chữ ký. [Ca kiểm thử](tests/test_compliance.py)
- Firefox headless ở 390 px, dùng Gateway demo, đã gửi yêu cầu mở từ dashboard Admin, hiển thị hàng đợi và tạo/nhập OTP cư dân đến màn hình lấy hàng.
- `git diff --check` và `systemd-analyze verify` ba unit đạt. Kiểm tra cấu hình nftables và SSH chạy ở chế độ kiểm cú pháp. [Nhật ký thực hiện](docs/TASK_STATE.md), [báo cáo I1–I10](docs/BAO_CAO_BAO_MAT_IOT.md)

Không áp dụng firewall hoặc SSH, cấp chứng chỉ, bật timer trên hệ thống thật, sửa dữ liệu Firebase hay phát lệnh servo trong đợt này. Cờ DEV nhận bằng tài khoản đã được tắt trong cấu hình repo để dùng OTP sau khi khởi động lại gateway.
