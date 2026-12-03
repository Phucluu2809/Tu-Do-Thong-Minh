# LockerHub — Tủ giao nhận thông minh trên Raspberry Pi 4

LockerHub là hệ thống giao nhận 4 ngăn cho tòa nhà. Cư dân đăng ký mã vận đơn; shipper quét mã để gửi kiện; cư dân nhập mã và xác thực khuôn mặt để nhận đúng kiện. Quản lý theo dõi ngăn, cảm biến, đơn và nhật ký trên web responsive.

**Cấu hình hiện có: mở 0°, đóng theo `.env`, tốc độ đặt theo `.env`.** Auto-close 8 giây chỉ còn trong demo giả lập; hardware/production không tự đóng bằng HC-SR04. Ở `hardware`, đóng ngăn 1 còn bị chặn nếu cảm biến vùng cửa riêng BCM23/24 báo vật cản dưới 14 cm hoặc số đo không hợp lệ/không ổn định; vẫn cần người vận hành xác nhận. Với ngăn được kỳ vọng trống, số đo 10–13 cm mới được xem là trống; ngoài khoảng này cần kiểm tra. Đây không phải interlock chống kẹt đã nghiệm thu. Gateway không quay servo lúc khởi động. Xem `docs/TASKS.md` để biết giới hạn còn lại của chuyển đổi V2.

Hướng dẫn chạy và nghiệm thu từng bước: **[HUONG_DAN_CHAY_HE_THONG.md](HUONG_DAN_CHAY_HE_THONG.md)**. Hướng dẫn test linh kiện/đấu dây: [HUONG_DAN_TEST_PHAN_CUNG.md](HUONG_DAN_TEST_PHAN_CUNG.md). Tình trạng đối chiếu: [KIEM_TRA_YEU_CAU.md](KIEM_TRA_YEU_CAU.md).

## Làm việc với AI coding agent

Đưa yêu cầu cụ thể cho agent và yêu cầu đọc `AGENTS.md` trước khi sửa. Agent có thể dùng các skill trong `.agents/skills/`: `repo-explorer` để khảo sát luồng, `minimal-patch` để sửa một phạm vi nhỏ, `test-and-verify` để kiểm tra và báo kết quả. [Kiến trúc hiện tại](docs/ARCHITECTURE.md), [trạng thái bàn giao](docs/TASK_STATE.md) và [roadmap V2](docs/TASKS.md) giúp bắt đầu phiên mới mà không phải suy đoán từ tài liệu cũ.

Chạy test phần mềm: `.venv/bin/python -m pytest -q tests`. Chọn `active_mode = "demo"`, `"hardware"` hoặc `"production"` trong `config/lockerhub.toml`, dừng gateway/service cũ khi không có giao dịch mở, rồi chạy trực tiếp foreground: `.venv/bin/python -m uvicorn gateway.server:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers`. Mỗi lần chạy sẽ nạp code mới nhất; giữ terminal mở và nhấn Ctrl+C để dừng. Không dùng `--reload` với GPIO.

## 1. Các chức năng chính

**Chế độ chạy:** `demo` giả lập GPIO và bỏ qua so mặt; `hardware` dùng servo/siêu âm thật với đơn RAM, tài khoản thử và mẫu mặt thử riêng; `production` mặc định dùng Firebase, GPIO và so mặt thật. Webcam USB thật có thể dùng trong cả ba chế độ. Dashboard Admin ở cả ba mode hiển thị tín hiệu siêu âm, góc/trạng thái lệnh cuối và nút mở/đóng từng ngăn. Lệnh Admin này bỏ qua điều kiện đơn/ngăn và không ghi database; chỉ dùng tại máy trạm, không xác nhận cửa đã khóa và phải quan sát tủ thật. Bảng chẩn đoán trạm vẫn hiển thị chân GPIO và cảm biến vùng cửa BCM23/24 riêng của `hardware`.

Webcam thay đổi số node sau khi cắm lại: đặt `CAMERA_DEVICE` theo đường dẫn capture `/dev/v4l/by-id/...-video-index0` thay vì phụ thuộc `CAMERA_INDEX`. Khởi động lại gateway sau khi sửa cấu hình. Hướng dẫn chạy có ví dụ đúng webcam Microdia/Vitade AF đang dùng.

- Trạm giao nhận mặc định, shipper không cần tài khoản.
- Cư dân đăng nhập Firebase Email/Password, đăng ký mã và chỉ xem đơn của UID mình, kể cả khi cùng căn hộ với người khác.
- Quản lý xem 4 ngăn, số đo, góc đã ra lệnh, toàn bộ đơn và tối đa 100 sự kiện gần nhất.
- Bật webcam USB tại Pi ngay trên web, tự đọc QR bằng OpenCV. Trình duyệt chỉ hiển thị hình từ Pi; có thể đọc thêm barcode 1D trên ảnh Pi nếu hỗ trợ BarcodeDetector. Vẫn nhập tay/đầu đọc USB được.
- Giao dịch Firestore giữ ngăn trước khi mở. Tự đóng chỉ áp dụng cho ngăn của lượt gửi đang được cấp phát.
- Servo dùng chung bộ chia bước tốc độ đã test; góc trên web lấy từ cấu hình gateway.
- Nhận hàng: mã xác định kiện, so mặt 1:1 theo UID chủ đơn, đúng một mặt và ba khung liên tiếp đạt ngưỡng.
- Sau lệnh đóng, ba lượt đo siêu âm có lọc phải xác nhận có kiện khi gửi hoặc trống khi nhận.
- Lỗi không tự trả ngăn về trống. Có mở lại lượt đang giữ và công cụ đối soát ngoại tuyến.
- Ticket được giữ trong tab; receipt hoàn tất lưu cùng transaction để khôi phục khi mất phản hồi hoặc tải lại.
- CSV, tìm kiếm, lọc và tự làm mới dashboard. Tài khoản chỉ giữ trong bộ nhớ; tải lại trở về trạm.

## 2. Chạy demo ngay

Yêu cầu Python 3.11+. Không cần Node.js/build frontend.

```bash
cd /home/pi/IoT_TuDoThongMinh
# Chỉ tạo môi trường nếu máy chưa có .venv:
python3 -m venv .venv
.venv/bin/python -m pip install -r gateway/requirements.txt
# Chỉ sao chép nếu chưa có .env; giữ các giá trị đã hiệu chỉnh:
test -f .env || cp .env.example .env
# Sửa config/lockerhub.toml: active_mode = "demo"
.venv/bin/python tools/check_system.py --mode demo
.venv/bin/python -m uvicorn gateway.server:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

Mở **http://127.0.0.1:8000** trên Pi. Chọn tài khoản thử Cư dân hoặc Quản lý. Đơn `VN1001` và `GHTK093821` đang chờ giao; `GHN240810` đã ở tủ. Khi mở ngăn gửi, bấm **Mô phỏng đặt kiện** để thử tự đóng 8 giây, hoặc bấm đóng tay. Nhận hàng bằng mã đã gửi. Demo dùng RAM, không gọi Firebase, không quay GPIO, không xác thực mặt; dữ liệu reset khi tiến trình khởi động lại. Bật webcam Pi sẽ mở camera USB thật trên Pi để xem hình/đọc QR, không mở camera laptop.

Không mở `dist/index.html` bằng `file://`; ứng dụng cần gateway.

## 3. Kiến trúc và quyền

```text
Web trạm / cư dân / quản lý
        │ HTTP cùng nguồn; HTTPS nếu từ xa
        ▼
Python FastAPI gateway — một tiến trình, một worker
        ├── Firebase Authentication: xác minh token + custom claims
        ├── Cloud Firestore: orders / slots / events / receipts
        ├── Webcam USB: QR và so khuôn mặt, chung khóa camera
        ├── GPIO Zero + pigpiod: servo và siêu âm
        └── Bộ theo dõi 1 Hz: tự đóng ngăn của lượt gửi hợp lệ
```

| Đối tượng | Quyền |
|---|---|
| Khách tại trạm | Giao/nhận theo mã và ticket; không đọc danh sách đơn/nhật ký |
| Cư dân `resident` | Đơn của UID mình, đăng ký mã; căn hộ lấy từ claims |
| Quản lý `admin` | Xem dữ liệu cụm; tại máy trạm có thể mở/đóng thủ công từng ngăn mà không ghi đơn/database |
| CLI tin cậy | Cấp claims, nhập mẫu mặt, tạo ngăn còn thiếu và đối soát |

Claims: `role`, `locker`; resident cần thêm `apt`. Gateway kiểm tra token thu hồi. API tác động tủ và tra cứu ticket chỉ nhận loopback, đúng Origin và địa chỉ gốc trạm. Lệnh phần cứng giới hạn 20 yêu cầu/phút; polling trạng thái không tiêu tốn hạn mức đó.

## 4. Phần cứng và cấu hình đã test

Pi điều khiển GPIO trực tiếp qua `hardware/controllers/gpio.py`.

| Ngăn | Servo signal | TRIG | ECHO qua chia áp |
|---|---|---|---|
| 01 | BCM17 / chân 11 | BCM5 / chân 29 | BCM12 / chân 32 |
| 02 | BCM18 / chân 12 | BCM6 / chân 31 | BCM16 / chân 36 |
| 03 | BCM27 / chân 13 | BCM13 / chân 33 | BCM20 / chân 38 |
| 04 | BCM22 / chân 15 | BCM19 / chân 35 | BCM21 / chân 40 |

Servo dùng nguồn riêng đúng điện áp/đủ dòng, chung GND với Pi. HC-SR04 thường có ECHO 5 V, phải giảm mức trước GPIO 3.3 V, ví dụ ECHO → 330Ω → GPIO; GPIO → 470Ω → GND. Ngắt nguồn trước khi đổi dây. Webcam USB dùng OpenCV/V4L2; CSI cần adapter/driver phù hợp riêng.

Cài thư viện:

```bash
sudo apt update
sudo apt install -y python3-dev build-essential cmake libopenblas-dev
.venv/bin/python -m pip install -r gateway/requirements-pi.txt
```

Cần daemon `pigpiod` đã được cấu hình và chạy; xem hướng dẫn phần cứng mục 3, gồm trường hợp IPv4/IPv6. Không mở cổng pigpio ra mạng ngoài.

Các biến chính trong `.env`:

```dotenv
SERVO_CLOSED_ANGLE=140
SERVO_OPEN_ANGLE=0
SERVO_SPEED_PERCENT=70
SERVO_BASE_DEG_PER_SECOND=300
SERVO_MIN_PULSE_MS=0.5
SERVO_MAX_PULSE_MS=2.5
SERVO_SETTLE_SECONDS=1.5
SERVO_START_ANGLES=
AUTO_CLOSE_ENABLED=true
AUTO_CLOSE_DISTANCE_CM=10
AUTO_CLOSE_HOLD_SECONDS=8
EMPTY_CM=49,48,50,49
DROP_CM=7
EMPTY_TOLERANCE_CM=3
SENSOR_MAX_CM=100
```

`EMPTY_CM` và `DROP_CM` dùng cho ngưỡng nhận diện kiện khi ngăn được kỳ vọng có hàng. Nếu ngăn được kỳ vọng trống, chỉ số đo trong khoảng 10–13 cm mới được xác nhận trống; thấp/cao hơn hoặc mất số đo cần kiểm tra. `EMPTY_TOLERANCE_CM` vẫn dùng cho các kiểm tra hiệu chuẩn hiện có. Tự đóng demo dùng ngưỡng riêng và reset bộ đếm khi mất số đo hoặc ra ngoài ngưỡng. Các mẫu dưới 2 cm không được dùng vì ngoài dải hợp lệ của bộ đọc hiện tại.

70% là tốc độ đặt dựa trên mốc 300°/giây, không phải phép đo 70% tốc độ cơ khí cũ. Chia góc thành bước khoảng 20 ms; chờ ổn định thêm SERVO_SETTLE_SECONDS sau chuyển động. Đặt tốc độ 100 để gửi góc trực tiếp như trước.

**Vị trí đầu:** gateway không di chuyển servo khi khởi động. Nếu đã kiểm tra cả 4 đang đóng đúng 140°, có thể khai báo `SERVO_START_ANGLES=140,140,140,140` để chia bước ngay lệnh đầu. Không điền đoán; sau mất điện/di chuyển cửa bằng tay phải xác nhận lại. Để trống thì lệnh đầu mỗi servo chưa giới hạn tốc độ. Góc hiển thị là lệnh PWM, không phải phản hồi vị trí.

## 5. Firebase thật và chạy production

Các thành phần đã được nhóm xác nhận test đạt. Trước khi chạy production, dùng preflight kiểm tra Web config, credential và mẫu mặt trong FACE_DIR; cấu hình thực tế có thể được thay đổi trong `.env` mà không sửa code.

Tóm tắt: tạo project, bật Email/Password và Firestore `(default)`, áp dụng `firestore.rules`, tạo Web app, đặt config/credential ngoài web, tạo user Auth và ghi UID. Điền `.env` theo hướng dẫn chi tiết. Khởi tạo và cấp quyền:

```bash
.venv/bin/python -m gateway.provision init
.venv/bin/python -m gateway.provision user ADMIN_UID admin --name "Ban quản lý"
.venv/bin/python -m gateway.provision user RESIDENT_UID resident --apt A-0601 --name "Minh Anh" --portrait /private/resident.jpg
.venv/bin/python tools/check_system.py --mode production --connect --firebase
```

Thay UID/ảnh thật và đặt `active_mode = "production"` trong `config/lockerhub.toml`. Công cụ preflight chỉ đọc cấu hình/dịch vụ, không điều khiển thiết bị hoặc ghi Firebase. Người dùng cần đăng xuất/đăng nhập lại sau khi đổi claims. Mẫu mặt lưu tại `FACE_DIR/<SHA256-UID>.npy`, quyền file 600, không nằm trong `dist/`.

Sau khi dừng các script test, chạy một gateway:

```bash
.venv/bin/python -m uvicorn gateway.server:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

Mở địa chỉ STATION_ORIGIN ngay trên Pi gắn tủ. Nếu xem trạm từ laptop, dùng SSH tunnel `ssh -N -L 8000:127.0.0.1:8000 pi@DIA_CHI_PI`, rồi mở http://127.0.0.1:8000; webcam vẫn là USB của Pi. Điện thoại dùng HTTPS Nginx theo `deploy/nginx.conf.example`, chặn `/api/station/`; giữ Host công khai và `--no-proxy-headers`. Chỉ bật `deploy/lockerhub.service` sau khi đã nghiệm thu, không chạy đồng thời service và uvicorn thủ công.

## 6. Dữ liệu và API

Gốc `lockers/LH-01`, thay theo LOCKER_ID:

| Collection | Khóa | Nội dung |
|---|---|---|
| orders | Mã chuẩn hóa | code, uid, apt, status, createdAt, updatedAt |
| slots | 0–3 | id, code, phase, pending, ticketHash |
| events | Tự sinh | uid, text, at (server timestamp) |
| receipts | SHA-256 ticket | Kết quả hoàn tất để thử lại/khôi phục, không chứa ticket thô |

```text
waiting → deposit → stored → pickup → done
                       ↘ needs_review → done / cancelled
```

Giữ ngăn trước lệnh mở. Chỉ hoàn tất khi ba lượt đo khớp; đơn, ngăn, event và receipt ghi trong cùng transaction. Mã gồm A–Z, số, dấu -/_, dài 3–64, không dùng lại mã cũ. Client không đọc/ghi Firestore trực tiếp; Admin SDK dùng IAM.

| API | Quyền / tác dụng |
|---|---|
| GET /config.js | Cấu hình web công khai, góc/tự đóng và Firebase Web config |
| GET /api/health | Trạng thái tiến trình và chế độ, không phải kiểm tra toàn bộ thiết bị |
| GET /api/me, /api/state | Bearer token; dữ liệu theo role/UID |
| POST /api/register | Resident, JSON code |
| GET /api/face | Resident production; trạng thái đã đăng ký mẫu |
| POST /api/face/photo | Resident production; ảnh JPG/PNG base64, UID từ token |
| POST /api/station/face/capture | Resident production tại trạm; quét mặt webcam Pi |
| POST /api/station/scan | Trạm, quét QR một lần bằng webcam Pi, chưa mở ngăn |
| POST /api/station/camera/start, /frame, /stop | Trạm, phiên xem hình và tự đọc QR trên Pi; frame/stop cần ticket, dùng được trong demo |
| POST /api/station/deposit, /pickup | Trạm, JSON code; pickup cần khớp mặt |
| POST /api/station/complete, /reopen | Trạm, JSON ticket |
| POST /api/station/status | Trạm, JSON ticket; bộ đếm/lỗi/receipt |
| POST /api/station/diagnostics | Trạm; 4 số đo cached, chân GPIO, góc lệnh, lỗi/tuổi mẫu; không tính vào hạn mức lệnh servo |
| POST /api/station/servo-test | Chỉ hardware + trạm; slot 1–4, action open/close; chặn khi có kiện/giao dịch |
| GET /api/admin/lockers/live | Admin; trạng thái cached của 4 cảm biến và lệnh servo gần nhất |
| POST /api/admin/lockers/manual | Admin tại máy trạm; mở/đóng từng ngăn ở mọi mode, không đọc/ghi đơn hoặc database |
| POST /api/admin/lockers/recover-empty | Admin tại máy trạm; xác nhận ngăn/vùng cửa trống, ghi lý do và command ID, gửi lệnh đóng rồi đối soát từng ngăn |
| POST /api/admin/orders/{code}/resolve-review | Admin; kết thúc đơn cần xử lý thành đã nhận hoặc đã hủy sau xác minh |
| POST /api/demo/login | Tài khoản thử cho demo/hardware, không có trong production |
| POST /api/demo/parcel | Chỉ demo; trạm + ticket; hardware đọc kiện thật |

Receipt cho phép thử lại hoàn tất mà không quay servo/ghi sự kiện lần hai. Sau gateway restart, lượt chưa hoàn tất vẫn bị giữ, không tự tiếp tục tự đóng với vị trí chưa kiểm tra. Tab trạm có thể đóng tay hoặc kỹ thuật viên đối soát sau kiểm tra thật.

## 7. Đối soát và giới hạn

```bash
.venv/bin/python -m gateway.provision reconcile 2 stored --operator "Ky thuat vien" --reason "Da kiem tra dung kien va cua" --physically-checked
```

CLI dùng ngăn 1–4. `stored`: thực tế chứa đúng kiện; `empty`: kiện đã nhận và trống; `waiting`: lượt gửi chưa ghi nhận kiện, trả về chờ giao. Không xóa riêng pending/code trong Console. CLI cập nhật đồng thời đơn/ngăn/nhật ký, không quay servo thay người kiểm tra.

Siêu âm không chứng minh cửa kín, chốt ăn khớp hoặc phát hiện tay kẹt. Nhận diện ba khung chưa chống ảnh/video giả. Mất mạng/số đo sai giữ ngăn để đối soát. Đây vẫn là hệ thống thử nghiệm có giám sát cho đến khi nghiệm thu các giới hạn cơ khí/sinh trắc học.

## 8. Kiểm thử và cấu trúc

```bash
.venv/bin/python -m pip install -r gateway/requirements-dev.txt
.venv/bin/python -m pytest -q
```

`pytest.ini` chỉ thu thập `tests/`, không tự chạy các CLI phần cứng trong tools/. Kiểm thử trình duyệt dùng `tests/browser_smoke.py` với gateway demo/Firefox riêng, có cả ca tự đóng 8 giây. Test phần mềm dùng IO/Firebase giả; ca nghiệm thu Firebase và tủ thật nằm trong hướng dẫn chạy hệ thống.

```text
 dist/                     Web responsive, Firebase Auth phía client
 config/lockerhub.toml     Chọn demo / hardware / production (không chứa bí mật)
 gateway/settings.py       Cấu hình chung, public config
 gateway/server.py         API, xác thực, vòng đời monitor
 gateway/domain.py         Đăng ký giao nhận, tự đóng, trạng thái ticket
 gateway/hardware.py       GPIO/siêu âm thật và mô phỏng
 gateway/servo_motion.py   Tốc độ chia bước dùng chung
 gateway/camera.py         Xem webcam Pi, quét QR và khóa camera dùng chung
 gateway/faces.py          So mặt 1:1 theo UID
 gateway/store.py          Firestore/MemoryStore và receipt nguyên tử
 gateway/provision.py      Tài khoản, mẫu mặt, khởi tạo, đối soát
 tools/check_system.py     Preflight không điều khiển thiết bị
 tools/test_*.py           Các bài test thành phần
 tests/                    Test logic, API, QR, motion và trình duyệt
 deploy/                   systemd và Nginx mẫu
 firestore.rules           Chặn Firestore client, gateway dùng IAM
```

Tham khảo: [Firebase custom claims](https://firebase.google.com/docs/auth/admin/custom-claims), [Firestore transactions](https://firebase.google.com/docs/firestore/manage-data/transactions), [AngularServo](https://gpiozero.readthedocs.io/en/stable/api_output.html#angularservo), [HC-SR04](https://gpiozero.readthedocs.io/en/stable/api_input.html#distancesensor-hc-sr04).

## Đăng ký khuôn mặt trên web

Chọn `active_mode = "production"`, khởi động lại gateway, đăng nhập tài khoản **cư dân** đã được cấp quyền Firebase, vào **Tổng quan → Tài khoản của bạn → Khuôn mặt của tôi**. Có hai cách:

1. **Đăng ký bằng ảnh:** chọn JPG/PNG tối đa 2 MB, đúng một khuôn mặt, nhìn thẳng và đủ sáng; xem ảnh đã chọn, tích đồng ý rồi bấm đăng ký. Có thể tải ảnh từ thiết bị cư dân đang dùng.
2. **Quét mặt trực tiếp tại Pi:** đăng nhập tại `http://127.0.0.1:8000` trên Pi (hoặc tunnel SSH đúng Origin), tích đồng ý rồi bấm quét. Webcam USB tại Pi lấy ba mẫu liên tiếp cùng một khuôn mặt trong tối đa 20 giây. Tắt script camera khác; hệ thống tự nhả phần xem webcam của tab trước khi quét.

Mở lại mục Khuôn mặt để xem trạng thái đã đăng ký. Đăng ký lại sẽ thay mẫu trước; ảnh lỗi/không có mặt/nhiều người không ghi đè mẫu cũ. API chỉ dùng UID của tài khoản đang đăng nhập, cư dân không chọn UID khác. Tài khoản quản lý không đăng ký mặt qua mục cư dân. Demo/hardware không ghi mẫu thật.

Ảnh gốc không được lưu. Vector nhận diện được lưu trên Pi ở `FACE_DIR/<SHA256-UID>.npy`, quyền file 600, dùng trực tiếp khi nhận hàng. Đây là mẫu đặc trưng nhận diện, không phải dữ liệu được mã hóa bằng khóa. Cấu hình `FACE_DIR` phải cho user chạy gateway quyền ghi; Firebase tiếp tục quản lý tài khoản, quyền và vận đơn. Mẫu không trả về trình duyệt hoặc ghi vào thư mục web.

Nếu webcam còn lỗi USB/Protocol error, dùng ảnh trước hoặc khắc phục USB rồi quét lại. Quét ba mẫu chưa phải kiểm tra chống ảnh/video giả. Các API mới: GET `/api/face`, POST `/api/face/photo` (JSON `image` base64), POST `/api/station/face/capture` (máy trạm). Mỗi tài khoản tối đa 5 lượt đăng ký/phút.

**Servo:** mở 0°, đóng 140°, tốc độ đặt 70%. Gateway hardware/production không gửi lệnh servo khi khởi động; vị trí cửa chưa được xác minh. Auto-close từ HC-SR04 bị vô hiệu hóa với GPIO thật, kể cả khi `AUTO_CLOSE_ENABLED=true`; người vận hành phải xác nhận tay/vật cản đã rời cửa trước lệnh đóng thủ công. Chưa có interlock cơ khí được nghiệm thu.

## Quản lý đơn hàng bằng tài khoản admin (CRUD)

Đăng nhập **Quản lý → Đơn hàng**. Nút **Tạo đơn hàng** cũng có trên trang Tổng quan.

- **Tạo:** nhập mã vận đơn, email hoặc UID cư dân, ghi chú tùy chọn (tối đa 1000 ký tự). Gateway kiểm tra tài khoản cư dân còn hoạt động, có quyền đúng cụm tủ; căn hộ lấy từ custom claims Firebase. Đơn mới luôn ở trạng thái Chờ giao.
- **Xem:** chọn **Chi tiết** tại mỗi dòng để xem UID chủ đơn, căn hộ, trạng thái, ngăn, ngày tạo/cập nhật và ghi chú.
- **Sửa:** đơn Chờ giao được đổi người nhận và ghi chú. Đơn Đã nhận chỉ sửa ghi chú; mã vận đơn và lịch sử căn hộ được giữ. Muốn đổi mã của đơn chờ giao: xóa đơn đó rồi tạo mã đúng.
- **Xóa:** chọn **Xóa**, xem hộp xác nhận rồi xác nhận xóa. Chỉ đơn Chờ giao hoặc Đã nhận, không liên kết ngăn tủ, được xóa. Nhật ký và receipt giao nhận được giữ.
- **Đối soát đơn bị kẹt:** với đơn Đang gửi/Đang lấy, chọn **Đối soát**, kiểm tra trực tiếp ngăn và kiện, chọn đúng kết quả, nhập lý do rồi xác nhận. Lượt gửi có thể về Trong tủ hoặc Chờ giao; lượt nhận có thể về Trong tủ hoặc Đã nhận. Đối soát không phát lệnh servo.

Đơn đang gửi/đang lấy/đã gửi trong tủ không được sửa hoặc xóa qua CRUD. Cần hoàn tất giao nhận hoặc đối soát sau kiểm tra thực tế; không dùng CRUD để đổi trạng thái tùy ý hoặc mở cửa. Kiểm tra liên kết ngăn và thay đổi đơn nằm trong cùng transaction Firestore, tránh xóa đơn trong lúc trạm vừa cấp ngăn. Nếu ai đó đã thay đổi đơn sau khi mở biểu mẫu, API từ chối lưu/xóa; đóng và mở lại chi tiết để lấy phiên bản mới.

Mọi API CRUD đều kiểm tra role admin và locker trong token trên gateway; cư dân không gọi được dù tự gửi HTTP. Nhật ký ghi UID admin thực hiện. Firestore client rules vẫn deny all; CRUD dùng Admin SDK trên gateway. Demo/hardware dùng RAM để thử, với người nhận mẫu `demo-resident` (A-0601) hoặc `demo-other` (B-1202); khởi động lại mất dữ liệu thử.

| API | Nội dung |
|---|---|
| GET /api/admin/orders | Danh sách đơn của cụm tủ |
| GET /api/admin/orders/{code} | Chi tiết đơn và số ngăn (index 0–3 hoặc null) |
| POST /api/admin/orders | JSON code, recipient (email/UID), note |
| PATCH /api/admin/orders/{code} | JSON recipient, note, version (updatedAt từ chi tiết) |
| DELETE /api/admin/orders/{code} | JSON version; kiểm tra phiên bản và liên kết ngăn trước khi xóa |
| POST /api/admin/orders/{code}/reconcile | JSON outcome, version, reason, physically_checked; cập nhật đơn/ngăn/audit cùng transaction |

Sau cập nhật code, khởi động lại gateway rồi Ctrl+F5 và đăng nhập admin. Thử bằng một mã mới: tạo → xem → sửa người nhận/ghi chú → xóa; kiểm tra thêm nhật ký và danh sách đơn của cư dân. Không cần chỉnh Firestore rules hoặc cấp quyền ghi trực tiếp cho trình duyệt.
