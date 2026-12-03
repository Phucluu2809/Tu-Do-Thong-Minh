# Chạy và nghiệm thu luồng chính LockerHub

### Hai nút tự quét — cập nhật 02/12/2026

Debug nút trên terminal: log `[BUTTON]` xuất cấu hình chân/cực tính khi startup, raw GPIO và NHAN/NHA khi đổi mức, ACCEPTED/IGNORED/DELIVERED khi xử lý sự kiện, SCAN_START/SCAN_STOP/SCAN_END khi API quét chạy. `WAIT_STARTUP` nghĩa là chưa đủ điều kiện nhả cả hai nút; `ARMED` nghĩa là sẵn sàng. Thêm `--no-access-log` vào lệnh uvicorn nếu muốn ẩn các dòng HTTP polling, log BUTTON vẫn hiện. Nếu dùng systemd: `sudo journalctl -u lockerhub -f`.

Chạy gateway hardware/production, mở `http://127.0.0.1:8000/#station` trên Pi và giữ tab trạm hiển thị. Không cần đăng nhập để gửi/nhận tại trạm. Nếu tủ còn lượt đang giữ, hoàn tất hoặc đối soát trước.

- Nhấn **QR (BCM25)**: camera đọc QR chứa mã vận đơn đã đăng ký, tự kiểm tra và mở ngăn gửi; không cần nhập mã hoặc bấm mở. Đặt kiện và rời tay khỏi vùng cửa trước khi hết giờ trên LCD.
- Nhấn **Face (BCM26)**: camera tự nhận diện trong các tài khoản có hàng trong tủ; không nhập mã đơn. Cần mẫu mặt đã đăng ký đúng mode. Khi ba lần liên tiếp khớp duy nhất cùng UID, tủ mở lần lượt các ngăn của người đó. Lấy hàng và rời tay khỏi vùng cửa của từng ngăn trước khi hết giờ.
- Đổi nút trong lúc quét sẽ hủy lượt quét cũ và chuyển sang nút mới sau khi camera nhả. Khi ngăn đã được reserve, phải hoàn tất lượt cửa hiện tại; nút không ngắt giao dịch cửa.

Sau khi cập nhật code: restart gateway lúc không còn lượt mở, rồi `Ctrl+Shift+R`. Luồng này cần trang trạm đang hiển thị; chưa chạy camera độc lập khi đóng trình duyệt.

Cập nhật ngày **13/11/2026** theo code hiện tại. Tài liệu này dùng cho Raspberry Pi 4 điều khiển GPIO trực tiếp, 4 ngăn, 4 servo, 4 cảm biến kiện và một cảm biến vùng cửa bổ sung cho ngăn 1, cùng webcam USB.

## 1. Cấu hình đã chốt và đã đưa vào chương trình chính

| Mục | Cấu hình hiện tại |
|---|---|
| Mở cửa | Servo **0°** |
| Đóng cửa | Servo **140°** |
| Tốc độ đặt | **70%**, dùng chung `gateway/servo_motion.py` với bài test |
| Mốc tốc độ | 300°/giây, là ước lượng cần hiệu chỉnh theo servo thật |
| Tự đóng | Tủ thật gửi lệnh sau 15 giây khi bật profile có bộ chống kẹt độc lập. Demo dùng cảm biến giả lập. |
| Cảm biến vùng cửa ngăn 1 | Trong `hardware`, số đo/trạng thái hiện ở bảng chẩn đoán; BCM23/TRIG, BCM24/ECHO; 5 mẫu hợp lệ, dao động ≤2 cm, mẫu gần nhất ≥14 cm mới cho phép đóng |
| Đóng tay | Khi tắt tự đóng, dùng nút **Hoàn tất & đóng cửa**. |
| Nhận hàng | Quét mặt một lần để mở các ngăn của người nhận. Mỗi ngăn có bộ đếm riêng từ lúc mở. |
| Xác nhận giao/nhận | Sau lệnh đóng, ba lượt đo có lọc phải xác nhận có kiện/trống |
| Webcam / QR | **Bật webcam Pi** lấy hình USB tại Pi và tự đọc QR bằng OpenCV; dùng được trong demo |

Các bài test độc lập được giữ lại trong `tools/`. Luồng chính dùng gateway/web, không chạy song song các script test GPIO/camera.

**Đã xác nhận:** nhóm thông báo các bài test nhỏ đã đạt. Không có số đo hiệu chuẩn, danh sách ảnh thử, tỷ lệ nhận sai hoặc biên bản mất nguồn kèm thông báo, vì vậy cần ghi lại các dữ liệu này khi nghiệm thu tích hợp. Test phần cứng thành phần đạt không tự xác nhận kết nối Auth/Firestore hoặc toàn bộ quy trình.

## 2. Luồng vận hành chính

1. Quản lý cấp tài khoản và nhập mẫu mặt theo UID cư dân.
2. Cư dân đăng nhập, đăng ký mã vận đơn. Đơn ở trạng thái **Chờ giao**.
3. Shipper tới trạm, quét hoặc nhập mã. Bấm **Kiểm tra & mở ngăn tủ**.
4. Gateway kiểm tra mã, trạng thái đơn và ngăn trống; giữ ngăn bằng transaction rồi mở servo về 0°.
5. Shipper đặt kiện và rời tay khỏi vùng cửa. Gateway gửi lệnh đóng khi hết bộ đếm và kiểm tra cảm biến trước khi ghi nhận kiện. Nếu profile tắt tự đóng, dùng **Hoàn tất & đóng cửa**.
6. Ba lượt đo sau khi đóng xác nhận có kiện; đơn thành **Đã gửi tủ**, ngăn liên kết với mã đơn.
7. Cư dân chọn **Nhận hàng → Quét mặt** trên web hoặc nhấn nút **Face** trên tủ. Camera cần thấy đúng một khuôn mặt và nhận ra cùng một người có hàng qua ba khung hình liên tiếp.
8. Gateway mở các ngăn phù hợp. Cư dân lấy hết kiện trước khi bộ đếm của từng ngăn hết giờ.
9. Ba lượt đo xác nhận trống; đơn thành **Đã nhận**, ngăn được giải phóng.

Trong `demo`, bộ đếm tự đóng chỉ theo dõi lượt gửi đã cấp phát: cảm biến ngăn giả lập phải thấy kiện, đồng thời cảm biến vùng cửa giả lập phải báo thông thoáng (từ 14 cm trở lên, dao động không quá 2 cm) liên tục 8 giây. Nút mô phỏng vật cản làm bộ đếm về 0. Đây là mô phỏng, không đọc cảm biến GPIO. Trong `hardware` và `production`, ngăn có bộ bảo vệ độc lập được đóng theo giờ. Khi tắt cấu hình bộ bảo vệ, giao diện yêu cầu xác nhận để đóng. Riêng `hardware`, đóng ngăn 1 còn cần cảm biến vùng cửa riêng báo thông thoáng theo ngưỡng ở trên; ngăn 2–4 không đổi. Đây là chốt phần mềm bổ sung, không phải interlock chống kẹt đã nghiệm thu. Mỗi cụm xử lý một lượt giao nhận tại một thời điểm.

Nếu số đo mất hoặc không hợp lệ sau lệnh đóng, gateway giữ giao dịch để quản lý kiểm tra; không tự lặp lệnh đóng trên tủ thật.

## 3. Chạy thử toàn bộ giao diện bằng demo

### Phân biệt ba chế độ

| `active_mode` trong `config/lockerhub.toml` | Servo/siêu âm | Dữ liệu và đăng nhập | Nhận diện mặt |
|---|---|---|---|
| `demo` | Giả lập, cửa thật không chạy | RAM, tài khoản thử | Bỏ qua |
| `hardware` | GPIO **thật**, đúng chân cấu hình | RAM, tài khoản thử, không ghi Firebase | So mặt cục bộ, mẫu thử riêng |
| `production` | GPIO **thật** | Firestore + Firebase Auth | So mẫu UID thật |

Webcam Pi là thiết bị thật trong cả ba chế độ. Đọc được QR chưa mở cửa ngay: cần bấm **Kiểm tra & mở ngăn tủ**. `production` chỉ mở nếu mã, dữ liệu ngăn và số đo cảm biến đều hợp lệ.

### Test GPIO thật trên web, chưa cần Firebase

1. Dừng gateway đang chạy bằng Ctrl+C tại terminal của gateway, dừng các script test GPIO/webcam khác. Kiểm tra 4 ngăn trống trước khi bắt đầu; `hardware` khởi tạo bốn ngăn dữ liệu trống và các đơn chờ giao, không tạo kiện giả ở ngăn 1/3. Không dùng dữ liệu thử để quản lý kiện của cư dân.
2. Nếu đã kiểm tra cả bốn servo đang ở vị trí đóng 140°, có thể điền `SERVO_START_ANGLES=140,140,140,140` trong `.env` để giảm tốc ngay từ lệnh đầu. Nếu góc thực tế khác, điền đúng từng góc; chưa biết thì giữ trống. Không tự giả định vị trí.
3. Chạy:

```bash
cd /home/pi/IoT_TuDoThongMinh
# Sửa config/lockerhub.toml: active_mode = "hardware"
.venv/bin/python tools/check_system.py --mode hardware --connect
.venv/bin/python -m uvicorn gateway.server:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

4. Vào `http://127.0.0.1:8000`, Ctrl+F5. Banner phải ghi **TEST GPIO THẬT**, `/api/health` phải báo `hardware`. Mỗi lần đổi `active_mode` phải khởi động lại gateway.
5. Đăng nhập Admin, vào **Tổng quan** hoặc **Quản lý ngăn tủ** để xem bốn số đo và trạng thái cập nhật khoảng 1 giây, cùng góc/trạng thái lệnh cuối. Với ngăn được kỳ vọng trống, chỉ 10–13 cm mới được xác nhận trống; nhỏ hơn/lớn hơn hoặc `— cm` sẽ hiện **Cần kiểm tra**. Bảng **Kiểm tra cảm biến tại Pi** ở trang trạm còn hiện chân BCM/chân vật lý và cảm biến vùng cửa ngăn 1.
6. Tại máy trạm, bấm **Mở 0°** / **Đóng 140°** trên đúng thẻ ngăn. Nút Admin có ở cả ba mode, không yêu cầu đơn/ngăn trống và không ghi database; vì vậy phải quan sát cửa/tay/vật cản trực tiếp. Trạng thái “đã gửi lệnh” không chứng minh cửa đã tới góc hoặc khóa kín.
7. Quét QR `VN1001` hoặc nhập mã, bấm kiểm tra để cấp ngăn thật. Sau khi đặt kiện, rời tay khỏi vùng cửa và quan sát bộ đếm LCD. Nếu đang thử profile tắt tự đóng, kiểm tra vùng cửa rồi bấm **Hoàn tất & đóng cửa**. Với ngăn 1, nếu cảm biến mới báo dưới 14 cm, timeout hoặc số đo không ổn định thì cửa không đóng. Khi nhận hàng ở `hardware`, cần mẫu mặt thử của đúng UID. Khi lấy kiện xong, cảm biến cần báo 10–13 cm trong ba lượt xác nhận để hoàn tất và giải phóng ngăn; ngoài khoảng này hệ thống giữ lượt để kiểm tra.
8. Dừng gateway rồi chạy lại theo `.env` khi chuyển production. Dữ liệu hardware nằm trong RAM và mất khi tiến trình dừng; không chạy nhiều worker hoặc hai gateway dùng chung GPIO.

Trong terminal trên Pi:

```bash
cd /home/pi/IoT_TuDoThongMinh
# Sửa config/lockerhub.toml: active_mode = "demo"
.venv/bin/python tools/check_system.py --mode demo
.venv/bin/python -m uvicorn gateway.server:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

Mở **http://127.0.0.1:8000**. Demo dùng dữ liệu RAM, tài khoản thử, cảm biến giả và không quay servo hay xác thực mặt thật. Riêng nút **Bật webcam Pi** dùng webcam USB thật gắn ở Pi để thử hình/QR. Khởi động lại tiến trình demo sẽ trả về dữ liệu mẫu.

### Ca demo A — đăng ký và đóng tay

1. Đăng nhập → **Cư dân · A-0601**.
2. Đăng ký mã mới, ví dụ `TEST-DEMO-001`; đăng xuất.
3. Chọn Gửi hàng, nhập mã đó, bấm mở ngăn.
4. Bấm Hoàn tất & đóng cửa. Kiểm tra nhận thông báo thành công.
5. Đăng nhập Quản lý, kiểm tra mã đơn ở ngăn, trạng thái Đã gửi tủ và nhật ký.

### Ca demo B — tự đóng sau 8 giây

1. Tại trạm, gửi mã mẫu đang chờ `VN1001` hoặc đăng ký mã mới.
2. Sau khi mở ngăn, bấm **Mô phỏng đặt kiện**. Cảm biến vùng cửa giả lập bắt đầu ở 20 cm.
3. Bấm **Mô phỏng vật cản**: số đo xuống 8 cm và bộ đếm bị reset. Bấm **Mô phỏng vùng cửa thông thoáng** để đưa số đo về 20 cm.
4. Quan sát bộ đếm bắt đầu lại và chạy đủ 8 giây. Không bấm đóng tay.
5. Gateway demo tự ghi Đã gửi tủ và hộp thoại tự kết thúc; dashboard phải hiện kiện trong ngăn. Số đo vùng cửa sau khi giao dịch kết thúc không kích hoạt lại cửa.

Để bật ca này nếu cấu hình hiện tại đang tắt tự đóng, đặt `AUTO_CLOSE_ENABLED=true` và `active_mode = "demo"` cho ca mô phỏng.

### Ca demo C — nhận kiện

1. Chọn Nhận hàng, nhập mã đã gửi ở ca A/B.
2. Demo bỏ qua so mặt và mở đúng ngăn.
3. Bấm Hoàn tất & đóng cửa. Kiểm tra đơn Đã nhận và ngăn trống.

Kết thúc demo bằng Ctrl+C. Không dùng tài khoản demo để kết luận Firebase hoặc khuôn mặt thật đã hoạt động.

## 4. Chuẩn bị Firebase thật, thực hiện một lần

Preflight ngày 12/11/2026 đã thấy Firebase Web config, credential hợp lệ về cấu trúc, một mẫu mặt và đọc được bốn ngăn Firestore. Đây là kiểm tra chỉ đọc; chưa nghiệm thu đăng nhập, ghi Firestore hay giao nhận thật. Chỉ bổ sung cấu hình nếu preflight ở máy triển khai báo thiếu; giữ nguyên `.env` đang dùng.

1. Trong [Firebase Console](https://console.firebase.google.com/), tạo/chọn project.
2. Bật Authentication → Email/Password; tạo tài khoản quản lý đầu tiên và ghi UID. Sau khi production hoạt động, Admin có thể tạo tài khoản cư dân từ giao diện máy trạm.
3. Tạo Cloud Firestore database mặc định `(default)`, Native mode.
4. Trong Firestore Rules, dán `firestore.rules` rồi Publish. Client không truy cập Firestore trực tiếp; gateway dùng Admin SDK/IAM.
5. Thêm Web app, lấy `apiKey`, `authDomain`, `projectId`. Kiểm tra Authorized domains cho hostname dùng đăng nhập.
6. Lưu credential service account ngoài `dist/`, ví dụ `/home/pi/locker-secrets/firebase-admin.json`, chỉ user chạy gateway được đọc. Công cụ provision cần quyền quản trị Auth; gateway cần đọc/ghi Firestore và kiểm tra tài khoản Auth.

Sửa `.env`, không ghi đè cả file nếu đã có giá trị riêng:

```dotenv
LOCKER_ID=LH-01
STATION_ORIGIN=http://127.0.0.1:8000
FIREBASE_WEB_API_KEY=YOUR_WEB_API_KEY
FIREBASE_AUTH_DOMAIN=your-project.firebaseapp.com
FIREBASE_PROJECT_ID=your-project
GOOGLE_APPLICATION_CREDENTIALS=/home/pi/locker-secrets/firebase-admin.json
FACE_DIR=/home/pi/locker-secrets/faces
CAMERA_INDEX=0

SERVO_CLOSED_ANGLE=140
SERVO_OPEN_ANGLE=0
SERVO_SPEED_PERCENT=70
SERVO_BASE_DEG_PER_SECOND=300
SERVO_SETTLE_SECONDS=1.5
AUTO_CLOSE_ENABLED=false
AUTO_CLOSE_DISTANCE_CM=10
AUTO_CLOSE_HOLD_SECONDS=8
```

Đặt `active_mode = "production"` trong `config/lockerhub.toml` rồi khởi động lại gateway. File TOML chỉ chọn profile chạy; không đặt credential hoặc bí mật Firebase vào đó.

Giữ chân GPIO và xung PWM theo kết quả đo thật. `PARCEL_PRESENCE_THRESHOLD_CM=7` đặt ngưỡng chung cho bốn ngăn. Số đo hợp lệ dưới 7 cm báo có kiện, từ 7 cm trở lên báo trống. Khi bỏ cấu hình này, `EMPTY_CM` tiếp tục có hiệu lực theo quy tắc cũ. Tự đóng thật cần cả `AUTO_CLOSE_ENABLED=true` và `independent_close_interlock=true` trong profile TOML. Chỉ giữ cờ profile khi tủ có bộ chống kẹt hoạt động độc lập. `AUTO_CLOSE_HOLD_SECONDS=15` tính từ lệnh mở của từng ngăn. `AUTO_CLOSE_DISTANCE_CM` là ngưỡng cảm biến ngăn giả lập để xác nhận kiện; cảm biến vùng cửa giả lập trong demo dùng ngưỡng cố định 14 cm và dung sai ổn định 2 cm. Riêng logic phân loại trạng thái trống yêu cầu số đo 10–13 cm; ngoài khoảng này Admin sẽ thấy **Cần kiểm tra**. Cảm biến vùng cửa phần cứng cửa 1 dùng BCM23/24 theo cấu hình mặc định. `EMPTY_CM` dùng cho phân loại kiện trong ngăn đang được kỳ vọng có hàng, không thay thế việc đo thực tế.

Kích hoạt `.venv` khi chạy các lệnh sau hoặc luôn dùng `.venv/bin/python`:

```bash
.venv/bin/python -m gateway.provision init
.venv/bin/python -m gateway.provision user ADMIN_UID admin --name "Ban quản lý"
.venv/bin/python -m gateway.provision user RESIDENT_UID resident --apt A-0601 --name "Minh Anh" --portrait /duong/dan/anh_cu_dan.jpg
```

Thay UID và ảnh bằng dữ liệu thật. Ảnh cần đúng một mặt và có sự đồng ý của cư dân. Mẫu vector gắn UID, không gắn riêng số căn hộ. Hai người cùng căn hộ vẫn sở hữu đơn khác nhau. Đổi claims xong cần đăng xuất/đăng nhập lại.

Để tạo cư dân mới trên web: chạy `production`, mở đúng `STATION_ORIGIN` trên Pi, đăng nhập Admin rồi bấm **Tạo tài khoản**. Nhập họ tên, email, căn hộ và mật khẩu tạm tối thiểu 6 ký tự. Gateway tạo Firebase Auth user và tự gán `role=resident`, `locker` hiện tại, `apt`; form không cho chọn quyền Admin. Gửi mật khẩu tạm cho cư dân qua kênh riêng. Email đã tồn tại không bị sửa quyền; muốn đổi claims hoặc tạo Admin vẫn dùng `gateway.provision`/Firebase Console theo quy trình quản trị.

## 5. Kiểm tra trước khi chạy production

Đóng hết script test, tắt webcam trên các tab/ứng dụng khác, kiểm tra trạng thái kiện/cửa trước khi khởi động gateway. Nếu gateway đang chạy bằng terminal, Ctrl+C tại terminal đó; nếu dùng service thì dừng khi không còn khách đang giao nhận:

```bash
sudo systemctl stop lockerhub
```

Kiểm tra cấu hình, thư viện và thiết bị mà chưa tạo GPIO hoặc mở camera:

```bash
.venv/bin/python tools/check_system.py --mode production
```

Kiểm tra thêm kết nối pigpiod và quyền đọc 4 document ngăn Firestore:

```bash
.venv/bin/python tools/check_system.py --mode production --connect --firebase
```

Các lệnh preflight không quay servo, không chụp hình và không ghi Firebase. Không tính preflight là nghiệm thu cảm biến/camera/servo thật.

Nếu pigpiod chưa chạy, dùng cách khởi động đã test trên máy trong `HUONG_DAN_TEST_PHAN_CUNG.md`, mục 3. Không mở cổng 8888 ra mạng ngoài, không chạy thêm daemon khi đã có một tiến trình.

### Góc xuất phát để hạn chế tốc độ ngay lệnh đầu

Gateway không di chuyển servo khi khởi động. Nếu đã kiểm tra cả 4 cửa thực tế đang đóng đúng 140°, có thể đặt:

```dotenv
SERVO_START_ANGLES=140,140,140,140
```

Nếu các ngăn khác nhau, điền bốn góc đã kiểm tra theo thứ tự ngăn 1–4. Nếu chưa biết góc thực, để trống và kiểm tra lại trước khi giao nhận; không điền đoán. Không có phản hồi góc nên khi để trống, lệnh đầu mỗi servo vẫn gửi trực tiếp, chưa giới hạn tốc độ. Sau mất điện hoặc di chuyển cửa bằng tay cần xác nhận lại giá trị này trước lần chạy mới; đây là khai báo của người vận hành, không phải phép đo.

## 6. Chạy chương trình chính trên Pi

```bash
cd /home/pi/IoT_TuDoThongMinh
.venv/bin/python -m uvicorn gateway.server:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

Mở **http://127.0.0.1:8000** trên chính Pi gắn tủ và webcam. Kiểm tra trang không còn banner demo và thông tin hệ thống ghi mở 0°, đóng 140°. Kiểm tra `http://127.0.0.1:8000/api/health` báo `mode: production`; health chỉ xác nhận tiến trình/chế độ, không thay thế preflight.

Luôn chạy một gateway, một worker cho cụm. Tài khoản cư dân và quản lý đăng nhập bằng email/mật khẩu thật. Người giao hàng không cần tài khoản. Không chọn role bằng nút demo trong production.

Có thể dùng Chromium kiosk:

```bash
chromium --kiosk http://127.0.0.1:8000
```

Truy cập điện thoại cần HTTPS reverse proxy theo `deploy/nginx.conf.example`; chặn `/api/station/` ở proxy. Điện thoại dùng đăng ký/xem đơn, thao tác phần cứng chỉ tại trạm loopback. Giữ `--no-proxy-headers`.

## 7. Nghiệm thu luồng chính với Firebase và tủ thật

Dùng các mã mới cho mỗi lượt, ví dụ `TEST-20261111-001`; không đăng ký lại mã đã dùng. Ghi thời gian, UID thử, ngăn thực tế, số đo và kết quả quan sát.

| Ca | Thao tác | Kết quả cần thấy |
|---|---|---|
| 1. Cư dân đăng ký | Đăng nhập resident, đăng ký mã mới | Chờ giao; UID/căn hộ lấy từ tài khoản; Firestore có order và event |
| 2. Tách quyền | Hai tài khoản resident cùng căn hộ xem đơn | Mỗi UID chỉ thấy đơn của mình; admin thấy toàn bộ |
| 3. Quét mã | Dùng QR chứa đúng mã vừa đăng ký | Mã điền vào ô; quét chưa tự mở cửa, vẫn phải bấm kiểm tra/mở |
| 4. Cấp ngăn | Bấm mở khi có ngăn đủ điều kiện | Chọn ngăn trống, giữ phase/pending, quay về 0° với tốc độ đặt 70% |
| 5. Giám sát an toàn | Đặt kiện, kiểm tra tay/vật cản rời cửa | Không có lệnh đóng tự động từ HC-SR04; người giao bấm hoàn tất tại trạm |
| 6. Mất ECHO | Ngắt tín hiệu cảm biến trong bài nghiệm thu có người giám sát | Không đánh dấu giao thành công; giữ lượt để kiểm tra |
| 7. Đóng tay | Gửi đơn khác, đặt kiện rồi bấm hoàn tất | Đóng 140° và xác nhận có kiện; không cần chờ bộ đếm 8 giây |
| 8. Nhận đúng chủ | Chọn Nhận hàng → Quét mặt hoặc nhấn Face trên tủ, rồi nhìn webcam | Mở các ngăn có hàng của UID đã xác thực. Các ngăn của người khác giữ nguyên. |
| 9. Nhận sai | Thử sai mặt, thiếu mẫu hoặc có nhiều mặt trong khung | Không mở; trạng thái kiện được giữ |
| 10. Hoàn tất nhận | Lấy kiện rồi đóng tay | Đóng 140°, ba lượt đo trống; order done và ngăn trống |
| 11. Nhật ký | Admin kiểm tra sau các lượt | Có đăng ký, bắt đầu, hoàn tất; receipt được ghi cùng transaction hoàn tất |
| 12. Khôi phục tab | Tải lại tab lúc đang gửi/nhận | Tab khôi phục ticket; xem được kết quả nếu lượt đã hoàn tất |
| 13. Mất phản hồi | Thử lại nút hoàn tất với ticket đã xong | Trả kết quả receipt cũ; không quay servo/ghi sự kiện thêm |
| 14. Gateway khởi động lại | Khởi động lại khi một lượt còn pending | Ngăn vẫn bị giữ; cần xác minh mốc servo và đối soát tại tủ |
| 15. Đầy tủ | Cả 4 ngăn đang chứa kiện | Không cấp thêm ngăn, không ghi đè đơn |

### Webcam USB trên Pi và tự đọc QR

Nguồn hình của nút **Bật webcam Pi** hiện là webcam USB gắn **Raspberry Pi**, được Python/OpenCV đọc qua `CAMERA_INDEX`. Trình duyệt chỉ hiển thị ảnh Pi gửi về; không xin camera laptop, không dùng `getUserMedia`. QR được giải mã trên Pi nên không phụ thuộc `BarcodeDetector` của trình duyệt.

1. Cắm USB webcam vào Pi; chạy `v4l2-ctl --list-devices` để xác định node capture.
2. Chạy `v4l2-ctl --device=/dev/video1 --all` (thay số theo thiết bị) và tìm **Device Caps: Video Capture**. Một webcam có thể tạo thêm node **Metadata Capture**; node đó không xuất hình. Với Microdia/Vitade AF hiện tại, `/dev/video1` là hình, `/dev/video2` là metadata: đặt `CAMERA_INDEX=1` trong `.env`. Không chọn các node codec/ISP của Pi. Số index có thể đổi khi cắm lại USB hoặc khởi động lại; cần kiểm tra lại nếu mất hình.
3. Dừng/khởi động lại gateway sau cập nhật code hoặc CAMERA_INDEX, rồi tải lại trình duyệt bằng Ctrl+F5.

   Khuyến nghị dùng đường dẫn cố định từ `ls -l /dev/v4l/by-id/`. `CAMERA_DEVICE` có giá trị sẽ được ưu tiên hơn `CAMERA_INDEX`, dùng chung cho xem hình, quét QR, so mặt và script test. Webcam hiện tại:

   ```dotenv
   CAMERA_DEVICE=/dev/v4l/by-id/usb-Sonix_Technology_Co.__Ltd._USB_2.0_Camera_SN0001-video-index0
   ```

   Trong tên symlink, `video-index0` là luồng capture của webcam, có thể trỏ tới `/dev/video0` hoặc `/dev/video1`; không nhầm với số node. Để `CAMERA_DEVICE=` trống nếu muốn chọn bằng số. Nếu stream báo `No such device`/`Protocol error` và `dmesg` ghi USB disconnect, kiểm tra cáp, cổng USB và nguồn; đổi index không sửa được lỗi mất kết nối vật lý.
4. Mở trang trạm đúng địa chỉ `STATION_ORIGIN`, mặc định **http://127.0.0.1:8000**.
5. Bấm **Bật webcam Pi**. Hình xuất hiện, QR hợp lệ được tự điền vào ô mã. Kiểm tra mã rồi mới bấm mở ngăn.

Nút này dùng được cả khi `active_mode = "demo"`; chỉ camera là thật, không tự đổi Firebase/GPIO sang production. Trình duyệt có hỗ trợ BarcodeDetector có thể đọc thêm barcode 1D từ **ảnh Pi**, không mở camera laptop. QR chứa URL/JSON sẽ có thông báo nội dung chưa phải mã vận đơn; QR cần chứa trực tiếp mã như `TEST-20261111-001`.

**Mở giao diện trên laptop:** dùng chuyển tiếp cổng SSH tới Pi, thay địa chỉ IP thật:

```bash
# Chạy trên laptop, giữ terminal SSH này mở:
ssh -N -L 8000:127.0.0.1:8000 pi@DIA_CHI_IP_PI
```

Sau đó mở **http://127.0.0.1:8000** trên laptop. Hình vẫn từ USB webcam trên Pi. Địa chỉ trình duyệt phải khớp `STATION_ORIGIN`; `localhost` và `127.0.0.1` là hai Origin khác nhau. Không đổi chặn API trạm hoặc mở webcam công khai qua Nginx chỉ để xem từ laptop; dùng tunnel có quyền SSH.

Camera được tắt khi bấm tắt, rời trang/tab hoặc trước thao tác gửi/nhận để nhường thiết bị. Nếu tab mất kết nối, phiên xem tự hết hạn sau khoảng 20 giây và nhả camera. QR và so mặt dùng chung khóa, tránh hai tác vụ chiếm webcam. Tắt các script test camera/webcam ở trình duyệt khác trước khi chạy.

Khi không thấy hình: kiểm tra USB/index, tắt `tools/test_camera_qr.py` hoặc ứng dụng đang dùng webcam, kiểm tra địa chỉ trạm, restart gateway. Nút **Quét QR bằng webcam tại Pi** trong production vẫn có thể dùng để quét một lần trong 15 giây mà không bật phần xem liên tục.

## 8. Khi có lỗi hoặc cần mở lại

- Số đo không phù hợp sau lệnh đóng: giữ order/slot đang xử lý, không đánh dấu thành công.
- Hộp thoại có lỗi: kiểm tra kiện/cửa. Nếu lệnh đóng có kết quả không chắc chắn, giữ lượt và nhờ Admin đối soát; không thử lặp lệnh mù quáng.
- Nếu tab mất mạng, giữ ticket và kết nối lại để đọc trạng thái/receipt. Nếu gateway khởi động lại giữa lượt, người vận hành kiểm tra cửa và mốc servo trước khi xử lý.
- Admin tại máy trạm mở **Quản lý ngăn tủ**, chọn **Kiểm tra · đóng & giải phóng** trên đúng ngăn. Chỉ dùng sau khi đã lấy hết kiện và xác nhận vùng cửa trống. Chọn đúng vị trí đang nhìn thấy: cửa mở `0°` hoặc đã đóng `140°`; lựa chọn này ghi mốc để giới hạn tốc độ và không tự quay servo. Nhập lý do rồi gửi lệnh. Đơn đang Trong tủ/Đang lấy chuyển thành **Cần xử lý đơn**, không bị đánh dấu Đã nhận. Admin xác minh hồ sơ riêng để ghi Đã nhận hoặc Đã hủy. Sau thao tác phải quan sát cửa thật; nếu cảm biến vẫn lệch, ngăn tiếp tục báo **Cần kiểm tra** và chưa được cấp phát.
- Không xóa riêng `pending` trong Console. Có thể đối soát các lượt gián đoạn qua giao diện Admin sau khi kiểm tra thực tế.

Siêu âm phát hiện kiện, không xác nhận cánh cửa đã kín hay phát hiện bàn tay kẹt. So mặt ba khung chưa có chống ảnh/video giả. Các giới hạn này vẫn cần xử lý nếu đưa vào sử dụng không giám sát.

## 9. Chạy lại kiểm thử phần mềm

```bash
.venv/bin/python -m pytest -q
```

Kiểm thử bao phủ quyền, giao/nhận, tự đóng 8 giây, reset bộ đếm, lỗi GPIO/database, receipt, khởi động lại, tốc độ servo và QR mẫu. Các thiết bị và Firebase được thay bằng lớp giả trong bộ test; kết quả này bổ sung chứ không thay thế các ca production ở mục 7.

Kiểm thử Firefox/demo và ảnh giao diện: xem `tests/browser_smoke.py`. Bản script hiện có cả ca tự đóng 8 giây bằng nút mô phỏng đặt kiện. Cần khởi động lại gateway demo/profile Firefox nếu lượt test trước bị dừng giữa giao nhận.

## 10. Chạy trực tiếp trong terminal

Đây là cách chạy khuyến nghị khi đang phát triển để mỗi lần khởi động dùng code mới nhất và xem log trực tiếp. Chỉ thực hiện khi không có giao dịch đang mở:

```bash
cd /home/pi/IoT_TuDoThongMinh
# Chọn active_mode = "hardware" trong config/lockerhub.toml
.venv/bin/python -m uvicorn gateway.server:app --host 127.0.0.1 --port 8000 --workers 1 --no-proxy-headers
```

Nếu service cũ đang giữ cổng/GPIO, dừng và tắt tự khởi động trước khi chạy lệnh thủ công:

```bash
sudo systemctl disable --now lockerhub
```

Giữ terminal mở trong lúc chạy; xem log ngay tại đó và nhấn Ctrl+C để dừng. Không bật `--reload` khi dùng GPIO. Service systemd chỉ là lựa chọn triển khai riêng sau nghiệm thu, không chạy đồng thời với phiên uvicorn thủ công.

## LCD1602 I2C

Code hỗ trợ LCD1602 có backpack I²C PCF8574. Với cấu hình chân mặc định trong `.env.example`, BCM2/3 chưa được dùng:

| LCD | Raspberry Pi | Ghi chú |
|---|---|---|
| SDA | BCM2, chân vật lý 3 | SDA1 / I²C bus 1 |
| SCL | BCM3, chân vật lý 5 | SCL1 / I²C bus 1 |
| GND | chân vật lý 6 | Nối chung mass |
| VCC | chân vật lý 1 (3.3V) hoặc 2 (5V) | Chỉ cấp đúng điện áp module hỗ trợ |

Nhiều backpack LCD được cấp 5V và kéo SDA/SCL lên 5V. Raspberry Pi không chịu được tín hiệu GPIO 5V: nếu cấp LCD bằng chân 5V, đặt bộ chuyển mức logic I²C hai chiều giữa LCD và Pi; hoặc chỉ cấp 3.3V nếu module xác nhận hỗ trợ. Không nối trực tiếp SDA/SCL có mức 5V vào Pi.

Bật I²C trong `raspi-config` → **Interface Options** → **I2C**, rồi kiểm tra địa chỉ bằng `i2cdetect -y 1` (thường `0x27` hoặc `0x3f`). Mặc định code dùng `LCD_I2C_ADDRESS=0x27`; nếu module hiện địa chỉ khác, đặt biến này trong `.env` trước khi chạy lại gateway. Không thay các chân GPIO hiện có nếu chưa đối chiếu dây thật; code sẽ ghi log và bỏ qua LCD nếu BCM2/3 bị trùng. Cài driver trên Pi bằng:

```bash
.venv/bin/python -m pip install "RPLCD>=1.3.1,<2" "smbus2>=0.4.3,<1"
```

Sau khi khởi động, màn hình báo sẵn sàng; sau lệnh mở thành công LCD nhắc **rút tay khỏi cửa**, và ngay trước lệnh đóng sẽ hiện lại cảnh báo **rút tay, chờ đến khi đã cách xa cửa**. Khi gửi hoặc nhận hoàn tất, kết quả còn hiển thị khoảng 10 giây rồi màn hình chuyển về `TU SAN SANG / CHUA CO THAO TAC`. LCD cũng hiển thị lỗi cảm biến/vật cản và kiện còn trong ngăn. Nội dung dùng chữ không dấu cho tương thích LCD1602. LCD chỉ hiển thị; không phải cảm biến cửa/khóa và không thay thế kiểm tra trực tiếp. Lỗi hoặc thiếu LCD được ghi log nhưng không dừng chức năng tủ.

## Hai nút chọn QR / khuôn mặt

Gateway hỗ trợ hai nút nhấn thường hở. Mỗi nút nối một đầu vào GPIO BCM đã cấu hình, đầu còn lại vào GND; code dùng pull-up nội nên **không nối nút vào 5V hoặc 3.3V**. Chống dội phần mềm là 150 ms.

| Nút | Biến cấu hình | Khi nhấn |
|---|---|---|
| Quét QR | `QR_BUTTON_PIN` | LCD hiện `CHE DO QUET QR / DUA MA VAO CAM`, giao diện máy trạm mới mở bộ quét QR |
| Quét mặt | `FACE_BUTTON_PIN` | LCD hiện `CHE DO QUET MAT / NHIN VAO CAMERA`. Sau khi nhận diện, tủ mở các ngăn có hàng của người đó. |

Để trống cả hai biến là trạng thái mặc định an toàn: không tạo GPIO input, camera và AI vẫn nghỉ. Phải cấu hình cả hai chân, khác nhau và không trùng servo, HC-SR04, cảm biến vùng cửa hoặc BCM2/3 của I2C. Theo sơ đồ hiện đang ghi nhận, BCM25 (chân vật lý 22) và BCM26 (chân vật lý 37) là **ứng viên**, nhưng chỉ điền sau khi kiểm tra trực tiếp rằng tủ thật không dùng hai chân này:

```dotenv
QR_BUTTON_PIN=25
FACE_BUTTON_PIN=26
STATION_BUTTON_TIMEOUT_SECONDS=30
```

`STATION_BUTTON_TIMEOUT_SECONDS` nhận giá trị từ 5 đến 300 giây. Sau khi sửa `.env`, phải khởi động lại gateway. Khi chưa quét thành công, đây là timeout tối đa để scanner nhả camera. Khi quét thành công, mode kết thúc ngay và cùng giá trị này trở thành thời gian giữ thông báo thành công trên LCD; sau đó LCD hiện `TU DANG NGHI / NHAN NUT DE QUET` nếu không có hành động khác.

Khi QR hợp lệ được giải mã, mode QR dừng và LCD hiện `QUET MA DON / THANH CONG`. Đây mới là xác nhận đọc mã; ngăn chỉ được mở sau khi workflow kiểm tra mã đơn và điều kiện ngăn thành công.

Nếu đang chạy QR mà nhấn Face, QR bị hủy, webcam được nhả và Face trở thành mode duy nhất; chiều ngược lại tương tự. Kết quả/lỗi từ mode cũ không được ghi đè LCD mode mới. Khi một ngăn đã được reserve và cửa đang thuộc giao dịch, nút khác không được phép đè luồng đó.

Khi đang có giao dịch, hai nút không đổi chế độ và LCD báo `DANG GIAO NHAN / HOAN TAT TRUOC`. Nhấn nút chỉ chọn workflow, không tự mở ngăn và không ghi database. Giao diện web tại Pi phải đang mở vì nó nhận sự kiện nút qua API local. Nút Face không quét vô danh: mã vận đơn phải được nhập/quét trước để backend biết mẫu mặt nào được phép nhận.

Nút được xử lý bởi worker riêng khoảng mỗi 50 ms, không chờ vòng đo HC-SR04. Trang web hỏi sự kiện nút mỗi 250 ms; đây chỉ là đọc hàng đợi nút, không làm cảm biến đo nhanh hơn. Nếu vẫn phải nhấn nhiều lần, kiểm tra tiếp điểm nút và dây BCM25/chân vật lý 22 hoặc BCM26/chân vật lý 37 xuống GND.

Khi gateway khởi động, các cạnh GPIO phát sinh trong lúc pigpio/gpiozero khởi tạo bị xóa. Hai nút chỉ được arm sau ít nhất 0,5 giây và sau khi cả hai đều ở trạng thái nhả; vì vậy chương trình không tự mở mode QR. Nếu dùng nút thường đóng hoặc dây đang kéo BCM25/26 xuống GND, hệ thống sẽ tiếp tục đứng nghỉ cho tới khi chân được nhả, rồi cần một lần nhấn mới.

### Sửa nội dung LCD

- Các câu theo nghiệp vụ, nút, timeout, mở/đóng và lỗi nằm trong `backend/app/domain/locker.py`, tìm `_display_message(`.
- Hai câu lúc vừa khởi động nằm trong `hardware/controllers/gpio.py`, tìm `show_message(` hoặc `display_message_lines`.
- `hardware/controllers/lcd.py` chỉ là driver chuyển chữ có dấu sang ASCII, cắt và đệm mỗi dòng 16 ký tự; không nên đặt nội dung nghiệp vụ tại đây.

LCD1602 chỉ có 16 ký tự mỗi dòng. Nên dùng chữ không dấu và kiểm tra cả hai dòng sau khi sửa; khởi động lại gateway để nhận code mới.

## Đăng ký khuôn mặt trên web

Chọn `active_mode = "production"`, khởi động lại gateway, đăng nhập tài khoản **cư dân** đã được cấp quyền Firebase, vào **Tổng quan → Tài khoản của bạn → Khuôn mặt của tôi**. Có hai cách:

1. **Đăng ký bằng ảnh:** chọn JPG/PNG tối đa 2 MB, đúng một khuôn mặt, nhìn thẳng và đủ sáng; xem ảnh đã chọn, tích đồng ý rồi bấm đăng ký. Có thể tải ảnh từ thiết bị cư dân đang dùng.
2. **Quét mặt trực tiếp tại Pi:** đăng nhập tại `http://127.0.0.1:8000` trên Pi (hoặc tunnel SSH đúng Origin), tích đồng ý rồi bấm quét. Webcam USB tại Pi lấy ba mẫu liên tiếp cùng một khuôn mặt trong tối đa 20 giây. Tắt script camera khác; hệ thống tự nhả phần xem webcam của tab trước khi quét.

Mở lại mục Khuôn mặt để xem trạng thái đã đăng ký. Đăng ký lại sẽ thay mẫu trước; ảnh lỗi/không có mặt/nhiều người không ghi đè mẫu cũ. API chỉ dùng UID của tài khoản đang đăng nhập, cư dân không chọn UID khác. Tài khoản quản lý không đăng ký mặt qua mục cư dân. Demo/hardware không ghi mẫu thật.

Ảnh gốc không được lưu. Vector nhận diện được lưu trên Pi ở `FACE_DIR/<SHA256-UID>.npy`, quyền file 600, dùng trực tiếp khi nhận hàng. Đây là mẫu đặc trưng nhận diện, không phải dữ liệu được mã hóa bằng khóa. Cấu hình `FACE_DIR` phải cho user chạy gateway quyền ghi; Firebase tiếp tục quản lý tài khoản, quyền và vận đơn. Mẫu không trả về trình duyệt hoặc ghi vào thư mục web.

Nếu webcam còn lỗi USB/Protocol error, dùng ảnh trước hoặc khắc phục USB rồi quét lại. Quét ba mẫu chưa phải kiểm tra chống ảnh/video giả. Các API mới: GET `/api/face`, POST `/api/face/photo` (JSON `image` base64), POST `/api/station/face/capture` (máy trạm). Mỗi tài khoản tối đa 5 lượt đăng ký/phút.

**Servo:** mở 0°, đóng 140°, tốc độ đặt 70%. Gateway hardware/production không gửi lệnh servo khi khởi động; vị trí cửa vẫn chưa được xác minh. Lệnh đầu chưa giảm tốc nếu không có góc xuất phát đã kiểm tra. Hai mode GPIO thật tự gửi lệnh đóng theo giờ khi có cấu hình bộ bảo vệ độc lập. Nút đóng thủ công vẫn yêu cầu xác nhận vùng cửa. HC-SR04 dùng để kiểm tra kiện.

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
