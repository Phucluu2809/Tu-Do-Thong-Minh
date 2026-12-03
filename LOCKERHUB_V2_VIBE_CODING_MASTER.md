# LOCKERHUB V2 — MASTER SPEC & AI CODING CONTRACT

> **Trạng thái:** Tài liệu yêu cầu và kiến trúc **đề xuất**, không phải báo cáo xác nhận mã nguồn hiện tại đã triển khai.  
> **Mục đích:** Dùng làm nguồn sự thật khi làm việc với Codex / Cursor / Claude Code / AI coding agent; giảm sửa lỗi dây chuyền, giảm token lãng phí, kiểm soát kiến trúc và an toàn phần cứng.  
> **Ngày soạn:** 2026-11-11. **Phạm vi:** Một trạm LockerHub có 4 ngăn, Raspberry Pi 4 8GB, webcam USB, 4 servo, 4 HC-SR04, web app Admin + Kiosk, AI OCR + xác minh khuôn mặt.

---

## 0. CÁCH SỬ DỤNG FILE NÀY

1. **Sao lưu toàn bộ repository cũ trước khi thực hiện thay đổi.** Tạo commit/tag hoặc bản sao có kiểm tra. Không xóa project cũ.
2. Đặt file này tại gốc repository dưới tên `LOCKERHUB_V2_VIBE_CODING_MASTER.md`.
3. Tạo `AGENTS.md` ngắn tại gốc với nội dung: `Đọc LOCKERHUB_V2_VIBE_CODING_MASTER.md trước mọi thay đổi. Chỉ sửa đúng phạm vi nhiệm vụ, theo quy trình và tiêu chí nghiệm thu trong tài liệu.` Nếu môi trường AI coding có định dạng hướng dẫn riêng, liên kết tới tài liệu này.
4. **Lệnh đầu tiên cho agent: chỉ AUDIT repository, không sửa code.** Sau báo cáo audit, mới lập kế hoạch migration và làm theo từng phase.
5. Chỗ nào ghi `CẦN XÁC MINH` thì agent phải kiểm tra repository/phần cứng, **không tự suy đoán** là đã chạy thành công.
6. Trước khi sửa: nêu file sẽ sửa, lý do, rủi ro, tests. Sau khi sửa: chạy test, báo diff, cập nhật danh sách công việc.

## 1. MỤC TIÊU VÀ PHẠM VI

### 1.1 Mục tiêu sản phẩm

LockerHub là trạm tủ thông minh có 4 ngăn, cho phép:

- **Giao diện Kiosk (User)**: gửi kiện bằng quét mã vận đơn qua camera / nhập mã thủ công theo chính sách xác thực; nhận kiện bằng xác minh khuôn mặt và chọn đơn được phép nhận. Giao diện thể hiện trạng thái giao dịch rõ ràng.
- **Giao diện Admin**: đăng nhập; dashboard; quản lý tài khoản, tủ/ngăn, đơn hàng, đăng ký mẫu mặt, lịch sử giao dịch, cảnh báo, trạng thái thiết bị và đồng bộ dữ liệu.
- **Edge**: Raspberry Pi vận hành FastAPI, xử lý nghiệp vụ cục bộ, SQLite, AI inference tại thiết bị nếu mô hình được triển khai trên Pi, điều khiển servo và đọc HC-SR04.
- **Cloud**: Firebase Firestore phục vụ đồng bộ và quản trị từ xa; Firebase Authentication có thể dùng cho tài khoản Admin tùy hiện trạng repository, không mặc định coi là đã cấu hình.
- **Realtime**: WebSocket/SSE (chọn một theo thực tế) cập nhật giao diện tại tủ; Firestore listeners cho giám sát cloud. Realtime hiển thị **khác** bảo đảm thời gian thực của phần cứng.

### 1.2 Điều KHÔNG giả định

- Chưa kết luận model Face Recognition/OCR đã chạy *local inference* trên Raspberry Pi: **phải kiểm tra code và thử chạy offline**.
- Chưa kết luận SQLite, WebSocket, dashboard Admin, Firestore production hay bảo vệ chống kẹt cửa đã có trong bản hiện tại.
- Chưa kết luận cảm biến siêu âm định nghĩa “có kiện” là `<8 cm` hoặc `>8 cm`: **phải hiệu chuẩn theo cách lắp**.
- Không suy diễn rằng servo đã quay tức là cửa đã đóng/khóa thật; cần phản hồi phù hợp hoặc trạng thái `UNVERIFIED`.
- Không mặc định chỉ một khuôn mặt tương đồng là đủ an toàn để mở tủ ngoài môi trường demo.

### 1.3 Nguyên tắc ưu tiên

1. An toàn người dùng và phần cứng.
2. Không mở sai ngăn, không cấp trùng ngăn, không hoàn thành đơn sai.
3. Khả năng phục hồi khi restart/mất mạng.
4. Tính nhất quán dữ liệu trước giao diện đẹp.
5. Tối ưu tải Pi và chi phí token khi phát triển.

## 2. KIẾN TRÚC MỤC TIÊU

```text
[KIOSK Web UI]            [ADMIN Web UI]
        \                    /
         ---- [FastAPI API / RBAC] ----- [WebSocket -> realtime clients]
                     |
             [Application Services]
                     |
       [State Machine / Domain Rules]
              /             \
    [SQLite + Outbox]   [Command Adapter]
         |                    |
 [Sync Worker]        [Hardware Controller]
         |           /       |          \
 [Firestore Cloud]  Servo   HC-SR04    Buttons/Camera*
                     \
           [AI Worker: local OCR / face inference]*

* Camera thuộc Capture Service và được khóa truy cập; AI Worker gọi capture,
  không để nhiều tiến trình tự mở cùng webcam.
```

**Ràng buộc:** chỉ Application Service/State Machine được quyết định trạng thái nghiệp vụ; chỉ Hardware Controller sở hữu quyền GPIO; AI đưa ra **kết quả xác minh**, không trực tiếp mở servo; Firebase là bản đồng bộ cho trạm, không phải kênh tự ý mở GPIO. Khi có admin thay đổi dữ liệu từ xa, phải đi qua API được xác thực, có ràng buộc phiên bản và cơ chế đưa thay đổi về trạm.

### 2.1 Lựa chọn kỹ thuật

| Thành phần | Khuyến nghị | Ghi chú |
|---|---|---|
| Thiết bị | Raspberry Pi 4, 8GB | Tối ưu CPU, nguồn, tản nhiệt |
| Backend | FastAPI, Python | Một modular monolith cho 4 ngăn |
| Database cục bộ | SQLite, bật WAL, FK, busy_timeout | Transaction ngắn, một nguồn ghi nghiệp vụ |
| Cloud | Firebase Cloud Firestore | Chỉ đồng bộ dữ liệu cần thiết |
| Realtime tại kiosk | FastAPI WebSocket hoặc SSE | Chọn theo code hiện tại để tránh đổi công nghệ vô ích |
| Frontend | Giữ stack hiện có nếu phù hợp; React/TS là **tùy chọn**, không bắt buộc đổi | Phân chia layout Admin/Kiosk và API rõ |
| OCR | Giải mã QR/barcode trước, OCR chữ khi cần | Không chạy video inference liên tục |
| Face AI | Model embedding cục bộ tối ưu CPU, ngưỡng theo đánh giá | Chỉ coi là Edge AI sau khi xác minh |
| Hardware | Driver + Controller + Safety Layer | DEMO không tác động GPIO |
| Deployment | systemd, log rotation | Tránh nâng độ phức tạp bằng nhiều microservice |

### 2.2 Quy tắc sở hữu dữ liệu

- **SQLite tại một trạm**: authoritative cho state phiên gửi/nhận, đơn hàng được phân bổ tại trạm, giữ ngăn, trạng thái điều khiển, lịch sử sự kiện, outbox chờ đồng bộ.
- **Cloud Firestore**: quản lý và xem tổng quan từ xa; lưu bản sao của các trường/sự kiện được phép đồng bộ; quyền sở hữu dữ liệu phải được chốt theo từng loại bản ghi.
- **Tài khoản/admin**: nếu dùng Firebase Auth, Firebase Auth là authority về định danh; app kiểm tra claims/role ở backend. SQLite chỉ cache metadata tối thiểu cần cho vận hành cục bộ nếu phù hợp.
- **Các thay đổi từ xa**: không ghi trực tiếp trạng thái cục bộ của ngăn đang hoạt động; đưa thành yêu cầu có `command_id`, version, trạng thái `PENDING/APPROVED/REJECTED/APPLIED` do trạm kiểm tra.
- **Không đồng bộ hai chiều mù quáng** hoặc last-write-wins tùy tiện. Không ghi mỗi sample siêu âm vào cloud/SQLite.

## 3. VAI TRÒ & PHÂN QUYỀN

| Hành động | Kiosk User | Admin | Backend Controller |
|---|---:|---:|---:|
| Khởi tạo phiên gửi/nhận | Có, theo chính sách | Có thể hỗ trợ | Xác thực phiên |
| Đọc trạng thái ngăn hiển thị | Hạn chế | Có | Có |
| CRUD tài khoản/role | Không | Có quyền được cấp | Enforce authorization |
| CRUD đơn hàng | Không | Có quy tắc vòng đời | Kiểm soát invariant |
| Đăng ký/xóa mẫu mặt | Quy trình có xác minh | Có quyền được cấp | Bảo vệ PII |
| Mở ngăn | Chỉ qua workflow hợp lệ | Override có audit + xác nhận | Lệnh kiểm soát duy nhất |
| Xóa audit log | Không | Không tùy tiện | Chính sách retention |

Các route gợi ý: `/` (kiosk), `/deposit`, `/pickup`, `/admin/login`, `/admin/dashboard`, `/admin/accounts`, `/admin/lockers`, `/admin/orders`, `/admin/audit`.

**Bắt buộc:** Backend phân quyền ở API, không chỉ ẩn nút trên frontend. Định nghĩa rõ quyền truy cập Kiosk từ trình duyệt khác; có rate limit, session TTL, CSRF/CORS thích hợp theo stack, không công khai endpoint mở cửa.

## 4. LUỒNG NGHIỆP VỤ CHUẨN

### 4.1 Gửi hàng (Deposit)

1. Kiosk tạo `session_id`; khóa phiên camera/điều khiển tại trạm (không cho hai thao tác cùng lúc trên một ngăn).
2. Người gửi nhấn **GỬI HÀNG**; camera chụp nhãn hoặc người dùng nhập mã; OCR/parser trả mã + confidence; nếu thấp, yêu cầu xác nhận bằng cách thích hợp, **không tin OCR tuyệt đối**.
3. Backend xác thực mã và quyền gửi theo chính sách; từ chối mã trùng/đã hoàn tất.
4. Trong transaction SQLite: kiểm tra trạng thái ngăn và đơn, chọn một ngăn `AVAILABLE`, chuyển thành `RESERVED`, tạo giao dịch/idempotency key và outbox tương ứng. Có UNIQUE/invariant tránh hai đơn đang hoạt động chiếm cùng ngăn.
5. Gửi **một lệnh mở** `command_id` đến Hardware Controller; đợi ACK có timeout. Nếu lỗi, chuyển `ERROR/REQUIRES_ATTENTION`, không cập nhật thành đã gửi.
6. Người dùng đặt kiện; HC-SR04 cung cấp bằng chứng về sự hiện diện qua bộ lọc tín hiệu, không phải chứng cứ tuyệt đối.
7. Chỉ yêu cầu đóng cửa khi an toàn (nút xác nhận hoặc cơ chế bảo vệ đã được nghiệm thu). Nếu không có cảm biến cửa/vật cản đáng tin cậy, **không khẳng định cửa đã khóa bằng servo command**.
8. Khi xác nhận điều kiện hoàn tất, transaction cập nhật đơn `STORED`, ngăn `OCCUPIED`, ghi audit và outbox.
9. Phát WebSocket event cho kiosk/admin; Sync Worker gửi bản cập nhật lên Firestore.

### 4.2 Nhận hàng (Pickup)

1. Kiosk tạo `session_id` và khóa camera; nhấn **NHẬN HÀNG**.
2. Camera lấy ảnh theo yêu cầu; Face AI trả kết quả xác minh + confidence/quality. Cần cân nhắc chống giả mạo/liveness, PIN/OTP hoặc phương thức dự phòng cho ứng dụng thực tế.
3. Backend kiểm tra quyền nhận theo đơn, thời hạn, trạng thái `STORED`; nếu có nhiều đơn, cho chọn đúng đơn.
4. Transaction đánh dấu phiên `PICKUP_PENDING`; kiểm tra ngăn được gán; không chấp nhận yêu cầu trùng lặp.
5. Hardware Controller mở **đúng ngăn** và trả ACK. Nếu timeout, không tự kết luận đã mở.
6. Sau khi lấy kiện, đo HC-SR04 theo bộ lọc; chỉ hiển thị **nghi đã trống/đã phát hiện lấy** khi có bằng chứng đủ tin cậy; không tự hoàn tất đơn vì một sample ngẫu nhiên.
7. Người dùng nhấn **HOÀN TẤT & ĐÓNG CỬA**; kiểm tra điều kiện an toàn, thực hiện lệnh đóng qua Controller. Nếu hệ thống không có cảm biến cửa, trạng thái khóa cần được ghi `UNVERIFIED` hoặc yêu cầu xác nhận/thẩm tra bổ sung theo chính sách.
8. Chỉ đánh dấu `PICKED_UP` và `AVAILABLE` khi các điều kiện xác nhận đã quy định được thỏa mãn. Nếu chưa đủ bằng chứng, đặt `NEEDS_REVIEW`, tránh mất hàng/trùng cấp ngăn.
9. Ghi audit và outbox, đẩy cập nhật realtime tại kiosk/admin.

### 4.3 State machine

Tách **trạng thái nghiệp vụ ngăn** với **trạng thái cơ khí và chất lượng cảm biến**.

- Locker business state: `AVAILABLE → RESERVED → DEPOSIT_OPEN → OCCUPIED → PICKUP_OPEN → AVAILABLE`; nhánh lỗi `ERROR/MAINTENANCE/NEEDS_REVIEW`.
- Order state: `CREATED → DEPOSIT_PENDING → STORED → PICKUP_PENDING → PICKED_UP`; nhánh `CANCELLED/FAILED/NEEDS_REVIEW`.
- Door/actuator observation: `UNKNOWN / OPENING / OPEN_COMMAND_ACK / CLOSING / CLOSED_UNVERIFIED / CLOSED_CONFIRMED / FAULT` (chỉ có `CLOSED_CONFIRMED` nếu có cảm biến hoặc bằng chứng được nghiệm thu).
- Sensor occupancy observation: `UNKNOWN / POSSIBLY_EMPTY / EMPTY_CONFIRMED / POSSIBLY_OCCUPIED / OCCUPIED_CONFIRMED / SENSOR_FAULT`.

**Chỉ domain service chuyển trạng thái.** Mỗi chuyển trạng thái phải có precondition, command_id/session_id, timestamp, audit, quy tắc retry và bù trừ khi lỗi.

## 5. HC-SR04: LOGIC 8 GIÂY & AN TOÀN ĐÓNG CỬA

**Vấn đề được nêu:** yêu cầu cảm biến ổn định liên tục đủ 8 giây dễ bị thất bại vì nhiễu/phản xạ/tay người. **Không dùng 8 giây ổn định liên tục** làm điều kiện hoàn tất mặc định.

### 5.1 Quy tắc bắt buộc

- `8 giây` nếu sử dụng là **cửa sổ quan sát hoặc timeout kiểm tra**, **không phải** điều kiện cảm biến phải ổn định suốt 8 giây.
- **Không** kết luận an toàn để tự đóng chỉ vì có **một lần đo `< 8 cm`**. Khoảng cách ngắn có thể chính là tay/vật cản.
- Không biết `<8 cm` là *có kiện* hay *trống* nếu chưa hiệu chuẩn theo hướng lắp cảm biến và đo vật mẫu.
- Lấy mẫu theo chu kỳ hợp lý, có timeout, bỏ mẫu bất hợp lệ/outlier, theo dõi lỗi cảm biến; có thể thử voting `3/5` hoặc median và hysteresis (chỉ là giả thuyết cần hiệu chuẩn).
- Tách **xác nhận đã lấy kiện** ra khỏi **điều kiện an toàn đóng cửa**. HC-SR04 đơn lẻ không chứng minh tay người không nằm trong quỹ đạo cửa.
- Nếu chưa có cảm biến vật cản/cửa và cơ chế chống kẹt tin cậy: ưu tiên người dùng chủ động xác nhận, vận hành có giám sát và không quảng bá tính năng tự đóng an toàn. Timeout không được buộc đóng khi trạng thái không chắc chắn.
- Với servo có lực đủ gây kẹt, cần đánh giá cơ khí, giới hạn lực, thiết kế chống kẹt hoặc phần cứng an toàn bổ sung trước khi bật auto-close.

### 5.2 Thuật toán theo trạng thái (pseudocode, không triển khai GPIO)

```python
# Các ngưỡng và chiều so sánh là CẤU HÌNH CẦN HIỆU CHUẨN.
# Đây chỉ là bộ suy luận hiện diện của kiện, KHÔNG là interlock an toàn cửa.

while pickup_session.active:
    distance = sensor.read_with_timeout()
    if is_valid(distance) and not is_outlier(distance):
        observations.add(classify_presence(distance, calibrated_thresholds))

    if observations.has_sufficient_evidence('EMPTY'):
        session.occupancy_hint = 'EMPTY_CONFIRMED'
        ui.show('Đã phát hiện ngăn trống. Hãy xác nhận hoàn tất.')

    if observation_window_elapsed(8):
        if session.occupancy_hint != 'EMPTY_CONFIRMED':
            ui.show('Chưa xác minh được trạng thái. Vui lòng thử lại hoặc gọi hỗ trợ.')
        # KHÔNG tự động đóng chỉ vì hết thời gian
        break

# Chỉ yêu cầu đóng sau khi xác nhận và safety_interlock cho phép.
# Nếu không có interlock đáng tin cậy, không dùng bộ suy luận HC-SR04 làm
# bằng chứng duy nhất để kích hoạt auto-close.
```

### 5.3 Bộ test tối thiểu

1. Không có hàng; có hàng; tay đang ở trong tủ; kiện sát cảm biến; bề mặt hấp thụ âm.
2. Số đo nhảy bất thường `5, 12, 6, 18, 7...` và mẫu invalid/timeout.
3. Lấy hàng nhanh/chậm, người dùng giữ tay lâu, người dùng đổi ý đặt lại kiện.
4. Mất tín hiệu hoặc reboot trong lúc cửa mở: không tự hoàn tất giao dịch hoặc tự đóng thiếu điều kiện an toàn.
5. Test mỗi ngăn riêng: cảm biến hướng nào, khoảng cách trống và có kiện, phân phối mẫu, độ nhiễu, ngưỡng và hysteresis.

## 6. PHẦN CỨNG & GPIO (THEO THÔNG TIN HIỆN CÓ, PHẢI ĐỐI CHIẾU PHẦN CỨNG)

| Ngăn | Servo signal (BCM) | HC-SR04 TRIG (BCM) | HC-SR04 ECHO (BCM) |
|---|---:|---:|---:|
| 01 | 17 | 5 | 12 |
| 02 | 18 | 6 | 16 |
| 03 | 27 | 13 | 20 |
| 04 | 22 | 19 | 21 |

- ECHO HC-SR04 thông thường ở mức 5V; **phải giảm mức xuống GPIO 3.3V** của Raspberry Pi.
- Servo dùng nguồn đủ dòng, không lấy nguồn cho nhiều servo trực tiếp từ GPIO; nối chung GND có thiết kế nguồn phù hợp.
- Chỉ một chủ sở hữu GPIO; không để REST endpoint, AI worker hoặc frontend tự đổi chân GPIO.
- Cấu hình ở `.env`/config, có validate startup: `SERVO_PINS`, `TRIG_PINS`, `ECHO_PINS`, góc đóng/mở và các ngưỡng thực nghiệm.
- Hardware test chỉ chạy có chủ đích; không dùng cùng lúc với production controller.

## 7. SQLITE + FIRESTORE: LƯỢC ĐỒ & ĐỒNG BỘ

### 7.1 Bảng SQLite đề xuất

```text
users_cache (nếu có nhu cầu offline và policy)
lockers(id, state, active_order_id, version, updated_at)
orders(id, recipient_id, locker_id, state, version, updated_at, ...)
transactions(id, order_id, type, state, session_id, started_at, completed_at)
hardware_commands(id, locker_id, operation, state, request_id, created_at, ack_at)
audit_events(id, actor, action, entity_type, entity_id, before_json, after_json, at)
sync_outbox(id, aggregate_type, aggregate_id, version, event_type, payload_json, state, attempts, next_retry_at)
sync_inbox(id, external_event_id, received_at, state)  # nếu có lệnh cloud -> edge
```

**Invariant bắt buộc**: một ngăn tối đa một đơn hoạt động; một đơn chỉ thuộc một ngăn; `request_id/command_id` duy nhất; version dùng optimistic locking khi cần; foreign key & index; migration DB có version.

### 7.2 Đồng bộ tin cậy

- Trong **cùng SQLite transaction**: thay đổi state + ghi `audit_events` + ghi `sync_outbox`.
- Sync Worker gửi outbox có retry/backoff và idempotency; xác nhận cloud rồi đánh dấu `SYNCED`; không xóa hàng đợi khi gửi thất bại.
- Firestore áp Security Rules cho client SDK; **Firebase Admin SDK bypasses Security Rules**, nên backend bắt buộc kiểm tra authorization.
- Không ghi credential vào Git. Firebase key JSON giữ trong `secrets/` và cấu hình bằng path; có `.env.example` không chứa bí mật.
- Nếu thao tác cần quyền/hồ sơ mới từ cloud mà Pi offline và không có quyền local hợp lệ: từ chối an toàn, không mở tủ.
- Cloud/Admin thay đổi đơn khi ngăn đang sử dụng: áp dụng command workflow có kiểm soát, không sửa đè trạng thái cục bộ một cách âm thầm.

## 8. EDGE AI, CAMERA VÀ BẢO MẬT

- Chỉ chạy inference khi nhấn **Quét mã gửi hàng** hoặc **Quét mặt nhận hàng**. Không phân tích video liên tục nếu không có yêu cầu.
- `Capture Service` độc quyền webcam và timeout; có khóa camera để tránh tranh chấp giữa OCR/Face.
- OCR: nếu nhãn là QR/barcode, dùng bộ decoder trước; OCR chữ xử lý nhiều trường hợp sai, yêu cầu xác nhận mã nếu chất lượng thấp.
- Face: detection → quality check → embedding → so khớp với người được phép nhận → policy liveness/second factor; không gửi ảnh/mẫu mặt lên cloud khi không cần.
- Không gọi dự án là **Edge AI đã chạy thành công** khi chưa xác minh model thực thi trên Pi và thử không có Internet.
- Không lưu raw ảnh/embedding vào log; quản lý đồng ý, mã hóa/quyền truy cập, retention & xóa an toàn theo yêu cầu pháp lý áp dụng.
- Tách AI Worker khỏi Hardware Controller: inference nặng không được làm mất heartbeat hoặc làm trễ safety logic.

## 9. CHẾ ĐỘ CHẠY

| Mode | Database | AI | GPIO |
|---|---|---|---|
| `demo` | Mock/in-memory hoặc demo DB tách biệt | Mock nếu cần | **Không được dùng GPIO thật** |
| `hardware_test` | DB test tách biệt | Theo bài test | GPIO thật có xác nhận operator |
| `production` | SQLite thật + Firestore config | Local inference đã kiểm tra | GPIO thật, có safety checks |

**Không cho phép lẫn `demo` với dữ liệu hoặc GPIO production.** Khi startup validate config bắt buộc theo mode; thiếu Firebase credentials trong production thì báo trạng thái degraded hoặc từ chối các luồng cần cloud, không tự giả vờ online.

## 10. CẤU TRÚC CODE ĐÍCH (CHỈ TẠO DẦN SAU AUDIT)

```text
LockerHub/
├── AGENTS.md
├── LOCKERHUB_V2_VIBE_CODING_MASTER.md
├── .env.example
├── .gitignore
├── backend/
│   └── app/
│       ├── main.py
│       ├── config.py
│       ├── api/               # admin, kiosk, events, health
│       ├── auth/              # identity, roles, policies
│       ├── domain/            # states, entities, invariants
│       ├── services/          # deposit, pickup, locker, account
│       ├── repositories/      # SQLite; cloud adapter separate
│       ├── sync/              # outbox worker, retries
│       └── integrations/      # Firebase SDK adapter
├── ai/
│   ├── camera/
│   ├── ocr/
│   └── face/
├── hardware/
│   ├── interfaces/
│   ├── drivers/
│   ├── controllers/
│   ├── safety/
│   └── mock/
├── frontend/
│   ├── admin/
│   └── kiosk/
├── tests/
│   ├── unit/
│   ├── integration/
│   ├── e2e/
│   └── hardware/
├── migrations/
├── scripts/
├── deployment/
└── docs/
```

Giữ frontend/templates/static hiện có nếu đang dùng server-rendered HTML và hoạt động tốt; **không bắt buộc chuyển React**. Không tự tách microservice/Redis/MQTT nếu chưa có lợi ích định lượng.

## 11. BỘ API CONTRACT KHUNG (PHẢI ĐỐI CHIẾU CODE HIỆN TẠI)

| Route đề xuất | Mục đích | Ghi chú |
|---|---|---|
| `POST /api/kiosk/sessions` | Mở phiên kiosk | Rate limit và timeout |
| `POST /api/kiosk/deposits/scan` | Quét mã | Image/OCR -> mã đã kiểm tra |
| `POST /api/kiosk/deposits` | Tạo giao dịch gửi | Idempotency key |
| `POST /api/kiosk/pickups/verify` | Xác minh nhận | Không trả embedding/ảnh |
| `POST /api/kiosk/pickups` | Bắt đầu nhận | Ownership & role policy |
| `POST /api/kiosk/transactions/{id}/complete` | Yêu cầu hoàn tất | Không mặc định đã khóa cửa |
| `GET /api/admin/lockers` | Xem ngăn | RBAC |
| `GET /api/admin/orders` | Xem đơn | RBAC |
| `POST /api/admin/...` | CRUD qua service | Audit, validate, không sửa cứng trạng thái |
| `GET /api/system/health` | Trạng thái hệ thống | Không lộ secrets |
| `WS /ws/events` | Realtime | Scope theo role/session |

**Không tự thay endpoint hiện có theo bảng này khi audit.** Nếu đổi API, phải có migration plan và tests đồng thời với frontend.

## 12. QUY TẮC VIBE CODING ĐỂ GIẢM TOKEN VÀ LỖI

1. Mỗi lượt chỉ nhận **một task cụ thể**; không “sửa toàn bộ project” khi chưa có audit.
2. Agent đọc tài liệu này + file liên quan tới task; tìm trước bằng `rg`/grep, không dump toàn bộ repository vào context nếu không cần.
3. Trước khi thay đổi, đưa `Plan` tối đa 10 dòng: files, behavior, invariant, tests.
4. Không sửa module ngoài phạm vi nếu không giải thích và được yêu cầu; ưu tiên patch nhỏ.
5. Trước khi viết logic, tạo **test tái hiện lỗi** (nếu khả thi) và chốt expected behavior.
6. Kiểm tra đầy đủ flow thành công và flow lỗi; cập nhật regression tests.
7. Không đổi GPIO, góc servo, threshold, camera path, role/security rules hay cấu trúc Firestore mà không đối chiếu config thực tế.
8. Không trộn UI, DB, AI, hardware vào cùng một endpoint lớn.
9. Không “fix” bằng sleep dài hoặc vòng chờ ổn định vô hạn; dùng timeout, state, error handling, recovery.
10. Không khẳng định test PASS nếu chỉ là suy đoán; phân biệt **unit**, **mock integration**, **hardware verified**, **cloud verified**.
11. Không bao giờ commit `.env`, `secrets/`, credentials, dữ liệu khuôn mặt, raw captures, file database production.
12. Sau mỗi task xuất báo cáo ngắn: `Changed`, `Why`, `Tests run + result`, `Risks`, `Next task`, và cập nhật `docs/TASKS.md`.

## 13. KẾ HOẠCH MIGRATION KHÔNG PHÁ VỠ BẢN CŨ

### Phase 0 — Backup + Audit (READ-ONLY)

- Ghi nhận branch, dependencies, entrypoint, .env fields (chỉ tên, không hiện giá trị bí mật), DB, schema Firestore, UI pages, GPIO pins.
- Vẽ sequence flow gửi/nhận dựa trên code; tìm nơi thay trạng thái ở frontend/backend/Firebase/hardware.
- Kiểm tra đã có Face/OCR local, demo/production, auth & role, camera locks, sensor filtering chưa.
- Danh sách **KEEP / REFACTOR / REPLACE** từng module, kèm file path + evidence.
- Không sửa code; không reset DB; không thao tác GPIO.

### Phase 1 — Freeze contracts & tests

- Chốt states, API, schema, GPIO, ngưỡng sensor sau đo thử.
- Thêm regression tests cho đường đi hiện tại. Thiết kế `tests/e2e` cho 4 ngăn.

### Phase 2 — Tách domain + controller ở chế độ mock

- Trích logic gửi/nhận thành service/state machine; trừu tượng hóa camera, servo, HC-SR04.
- Test giao dịch đồng thời, idempotency, ACK timeout, lỗi cảm biến.

### Phase 3 — SQLite + outbox + Firestore

- Migration có kiểm tra backup; chốt authority theo trường dữ liệu.
- Test cloud offline/online, retry, không trùng event và xung đột version.

### Phase 4 — AI và hardware thật

- Tích hợp OCR, face, camera lock; benchmark trên Raspberry Pi.
- Test lần lượt từng ngăn và từng tình huống an toàn. Chưa bật auto-close nếu chưa có kiểm chứng an toàn.

### Phase 5 — Admin & Kiosk E2E + release

- RBAC đúng; dashboard realtime; audit đầy đủ; chạy systemd; restart recovery; stress/light-load test.
- Chỉ chuyển branch V2 thành main sau khi đáp ứng checklist nghiệm thu.

## 14. ACCEPTANCE TESTS BẮT BUỘC

- [ ] Admin chưa login không đọc/sửa endpoint quản trị.
- [ ] User Kiosk không thể gọi API mở servo trực tiếp.
- [ ] Đơn sai/trùng/đã nhận bị từ chối đúng lý do.
- [ ] Hai yêu cầu đồng thời không cấp chung một ngăn.
- [ ] Một `command_id` gửi lại không khiến servo mở thêm lần nữa.
- [ ] Nhận diện khuôn mặt thất bại không thể mở ngăn.
- [ ] Face/OCR chạy tại Pi được xác minh nếu muốn công bố Edge AI.
- [ ] Sensor nhiễu hoặc timeout không làm giao dịch treo vô hạn hoặc tự đóng nguy hiểm.
- [ ] Dữ liệu `UNKNOWN/NEEDS_REVIEW` không bị coi là `AVAILABLE`.
- [ ] Không mở sai ngăn khi hai user tương tác gần nhau.
- [ ] Restart sau khi mở cửa không tự xác nhận đã đóng/nhận thành công.
- [ ] Firestore offline không gây mất event; reconnect đồng bộ không nhân đôi.
- [ ] WebSocket mất kết nối không ảnh hưởng state machine / servo.
- [ ] `demo` không động đến GPIO / database production.
- [ ] Giám sát CPU, RAM, nhiệt và log khi AI chạy; không nghẽn controller.
- [ ] `git status` không chứa Firebase credential, ảnh mặt hoặc `.env` thật.

## 15. PROMPT ĐẦU TIÊN CHO AI CODING AGENT — COPY/PASTE

```text
Bạn là Senior Software Architect + IoT/Edge AI Engineer.

Hãy đọc LOCKERHUB_V2_VIBE_CODING_MASTER.md tại gốc repository.
NHIỆM VỤ HIỆN TẠI: CHỈ AUDIT (READ-ONLY). KHÔNG SỬA CODE.

1) Kiểm kê cây thư mục, stack, entrypoint, database, frontend, AI, GPIO.
2) Truy vết luồng GỬI HÀNG và NHẬN HÀNG qua frontend -> API -> services
   -> database -> hardware -> events, nêu chính xác file/function liên quan.
3) Kiểm tra phân quyền Admin/Kiosk, session, OCR, Face, camera locks.
4) Tìm state ownership chồng chéo, race conditions, retry không idempotent,
   sensor 8s và những chỗ tự đóng cửa không có interlock.
5) Xác định phần nào đã được chứng minh hoạt động, phần nào chưa.
6) Liệt kê KEEP/REFACTOR/REPLACE có lý do và rủi ro.
7) Lập kế hoạch migration chia task nhỏ với acceptance test cho từng task.

KHÔNG:
- Chỉnh sửa, xóa, format hay tạo file trong lượt audit.
- Thực thi GPIO, mở cửa, khởi động production service.
- In credential hoặc đọc/hiển thị giá trị bí mật.
- Tự tạo kết luận về Edge AI, Firebase, SQLite, WebSocket mà không có bằng chứng.

OUTPUT CHAT:
A. Executive summary (ngắn)
B. Bản đồ module và data flow với file/function evidence
C. Top 10 vấn đề theo mức độ nghiêm trọng
D. KEEP / REFACTOR / REPLACE
E. Roadmap V2 chia task nhỏ + tiêu chí PASS/FAIL
F. Những điều cần xác minh trên hardware thật
```

## 16. MẪU PROMPT TRIỂN KHAI CHO TỪNG TASK (SAU AUDIT)

```text
Đọc LOCKERHUB_V2_VIBE_CODING_MASTER.md và báo cáo audit đã duyệt.
TASK: <một thay đổi nhỏ cụ thể>
SCOPE: <file/module cho phép sửa>
EXPECTED: <hành vi trước/sau, case thành công và thất bại>
INVARIANTS: <những điều tuyệt đối không được phá>
TESTS: <test tự động cần thêm/chạy>

Trước sửa: liệt kê kế hoạch ngắn + files sẽ sửa.
Sau sửa: chạy tests, nêu kết quả thật, diff summary, rủi ro còn lại.
Không thay đổi GPIO/API/DB schema ngoài phạm vi.
```

---

## 17. NHỮNG QUYẾT ĐỊNH CẦN ĐO/KIỂM CHỨNG TRƯỚC PRODUCTION

1. Vị trí và hướng lắp 4 HC-SR04, khoảng cách **trống/có kiện/tay người** ở từng ngăn, phân phối nhiễu và ngưỡng chính xác.
2. Loại servo, cơ cấu khóa, phản hồi trạng thái cửa và cách bảo vệ chống kẹt; có được bật auto-close hay không.
3. Cách lưu mặt đã đăng ký, kỹ thuật Face Recognition hiện tại, tốc độ/accuracy trên Pi, cơ chế chống giả mạo.
4. OCR hiện tại chạy ở local hay cloud, nhãn là mã chữ hay QR/barcode.
5. Source-of-truth cho đơn hàng được tạo từ Admin từ xa, xung đột khi Pi offline.
6. Stack frontend hiện có (Jinja/HTML/JS hay React), không chuyển công nghệ nếu chỉ vì tái cấu trúc.
7. Camera gắn trực tiếp vào Pi hay truy cập qua trình duyệt, cách quản lý quyền camera.
8. Quyền Kiosk/nhận hàng ngoài demo: yếu tố xác thực bổ sung, quyền riêng tư, retention dữ liệu.

**Quy tắc kết thúc:** V2 chỉ được coi là hoàn chỉnh sau khi kiểm thử luồng thực tế, an toàn cơ khí và khả năng phục hồi. Không thay thế bằng báo cáo “đã code xong”.
