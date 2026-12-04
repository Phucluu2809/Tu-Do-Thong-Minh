# OTA ứng dụng LockerHub trên Raspberry Pi

OTA triển khai ứng dụng Python và web trên Pi. Kernel, hệ điều hành và firmware phần cứng dùng quy trình riêng. Gateway đang chạy trong terminal hoặc service cũ chỉ được chuyển sang cấu hình OTA khi đã kết thúc lượt giao nhận và kiểm tra tại tủ.

## 1. Phát hành trên máy quản lý

Tạo một cặp khóa Ed25519. Giữ khóa riêng trên máy phát hành. Chỉ sao chép khóa công khai sang Pi.

```bash
umask 077
openssl genpkey -algorithm Ed25519 -out release-private.pem
openssl pkey -in release-private.pem -pubout -out release-public.pem
.venv/bin/python -m tools.publish_ota 1.0.0 release-private.pem /tmp/lockerhub-base
.venv/bin/python -m tools.publish_ota 1.1.0 release-private.pem /tmp/lockerhub-next
```

Có thể sửa một dòng hướng dẫn web trước khi đóng gói `1.1.0`. Nên dùng hai bản sao checkout hoặc phục hồi dòng thử sau khi tạo gói. Mỗi lượt phát hành dùng số phiên bản và thư mục xuất mới. Gói chỉ chứa mã ứng dụng, tài sản web và tệp `VERSION`. Phát hành vào thư mục HTTPS có chứng chỉ tin cậy, đưa file gói và chữ ký lên trước rồi cập nhật manifest. Manifest hết hạn sau bảy ngày.

## 2. Chuẩn bị Pi một lần

Tạo thư mục `~/lockerhub-ota` thuộc tài khoản `pi`. Giữ checkout ổn định ở `~/IoT_TuDoThongMinh` để chạy agent và dùng virtual environment hiện có. Mang bản `1.0.0` và khóa công khai đã đối chiếu dấu vân tay sang Pi. Các lệnh sau chạy trên Pi khi có thư mục `/tmp/lockerhub-base` và tệp `/tmp/release-public.pem` từ máy phát hành:

```bash
cd /home/pi/IoT_TuDoThongMinh
umask 077
mkdir -p ~/lockerhub-ota/releases ~/lockerhub-ota/data ~/.config/systemd/user
install -m 644 /tmp/release-public.pem ~/lockerhub-ota/release-public.pem
mkdir ~/lockerhub-ota/releases/1.0.0
.venv/bin/python - <<'PY'
from pathlib import Path
from tools.lockerhub_ota import unpack
from tools.verify_update import stage_update

root = Path.home() / 'lockerhub-ota'
release = Path('/tmp/lockerhub-base')
verified = root / 'baseline.verified.tar.gz'
stage_update(root / 'release-public.pem', release / 'manifest.json', release / 'manifest.sig',
             release / 'lockerhub-1.0.0.tar.gz', verified)
unpack(verified, root / 'releases/1.0.0', '1.0.0')
verified.unlink()
PY
ln -s releases/1.0.0 ~/lockerhub-ota/current
install -m 600 .env ~/lockerhub-ota/gateway.env
install -m 644 deploy/lockerhub-ota-{gateway.service,agent.service,agent.timer} ~/.config/systemd/user/
```

Thêm các giá trị dưới đây vào `~/lockerhub-ota/gateway.env`. Nếu đã có cấu hình tương ứng, dùng **đường dẫn tuyệt đối thực tế** của Pi.

```ini
LOCKERHUB_CONFIG=/home/pi/IoT_TuDoThongMinh/config/lockerhub.toml
FACE_DIR=/home/pi/IoT_TuDoThongMinh/faces
SQLITE_PATH=/home/pi/IoT_TuDoThongMinh/data/lockerhub.sqlite3
```

Giữ đường dẫn tuyệt đối cho credential và dữ liệu được dùng ở production. Nếu đang có dấu bảo trì ở checkout cũ, giải quyết tại tủ trước khi chuyển service. Agent giữ mọi thư mục bản cũ để hỗ trợ khôi phục. Chỉ dọn các thư mục đã xác nhận không còn sử dụng, ngoài thời gian cập nhật.

Tạo `~/lockerhub-ota/agent.env` với quyền 600 và nội dung:

```ini
LOCKERHUB_OTA_FEED=https://ten-mien-phat-hanh.example/lockerhub/manifest.json
```

Có thể thêm `LOCKERHUB_OTA_FIRESTORE_LOCKER=LH-01` và cấu hình Application Default Credentials cho agent nếu cần đồng bộ kết quả Firestore. Agent ghi vào `lockers/LH-01/telemetry/ota` với quyền ghi thích hợp. Manifest HTTPS là nguồn phát hành; giao diện đọc kết quả OTA cục bộ ngay cả khi chưa bật cloud.

## 3. Chạy demo

Chọn profile **demo** trong tệp cấu hình mà service đọc nếu thử ở Pi thử nghiệm. Khi thay service trên tủ thật, để tủ rảnh và dừng gateway cũ trước để tránh chiếm cổng 8000. Nếu service người dùng cần chạy sau đăng xuất hoặc ngay sau khởi động, quản trị viên có thể bật linger cho tài khoản chạy service.

```bash
systemctl --user daemon-reload
systemctl --user enable --now lockerhub-ota-gateway.service
curl -fsS http://127.0.0.1:8000/api/health
systemctl --user start lockerhub-ota-agent.service
journalctl --user-unit lockerhub-ota-agent.service -n 40
```

Mở **Thông tin hệ thống → Cập nhật OTA** bằng tài khoản Admin. Chế độ kiểm tra định kỳ kích hoạt bằng `systemctl --user enable --now lockerhub-ota-agent.timer`. Khi gateway restart, phiên web giữ trong RAM hết hiệu lực và Admin có thể cần đăng nhập lại. Nếu thử tay nhiều bản liên tiếp, giữ timer tắt để kiểm soát lúc tải.

| Ca | Cách thử trên môi trường demo | Kết quả |
|---|---|---|
| Thành công | Đưa gói ký đúng `1.1.0` lên HTTPS rồi chạy agent | `success`, health và web báo `1.1.0` |
| Tủ đang bận | Mở lượt giao nhận mô phỏng trước khi chạy agent | `waiting_idle`, bản cũ tiếp tục chạy; hoàn tất lượt rồi chạy lại |
| Sai chữ ký | Tạo `1.2.0` rồi thêm khoảng trắng vào manifest đã ký | `rejected`, giữ `1.1.0` |
| Xác minh sau cài thất bại | Tạo `1.3.0` từ checkout thử có `raise RuntimeError('OTA demo failure')` trước `app = create_app()` | `rolled_back`, health trở về `1.1.0` |

Agent dùng khóa liên tiến trình để chặn yêu cầu ghi API trong khi chuyển bản. Nếu bị gián đoạn khi chuyển, giao dịch mới bị giữ lại tới khi agent chạy lại và khôi phục bản trước. Không đưa thay đổi cấu trúc dữ liệu không tương thích ngược vào demo này. Dùng bản sửa có số phiên bản mới nếu một lần nâng cấp đã thất bại.
