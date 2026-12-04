# Chuyển đổi LockerHub V2

## Đã làm

- [x] Cho cư dân/Admin dùng lại mã vận đơn đã nhận xong (`done`) khi không còn liên kết ngăn; vẫn chặn trùng trong các trạng thái khác, kiểm tra transaction và giữ nhật ký/receipt cũ.

- [x] Nút QR/Face tự quét và bắt đầu giao nhận khi web trạm đang hiển thị: QR bỏ bước bấm mở; Face nhận diện UID không nhập mã, mở các ngăn cùng UID. Có guard sequence/cancel và nhận diện ba lần duy nhất. Cần nghiệm thu camera/AI/nút tại tủ.

- [x] Nút Reset DEV tạm: Admin local + cờ cấu hình + xác nhận tủ trống; đơn liên kết về Chờ giao, giữ lịch sử/tài khoản/mẫu mặt, không điều khiển servo. Tắt cờ sau khi dev xong.

- [x] Nhận nhiều ngăn cùng UID sau một lần xác thực mặt; mở lần lượt trong cùng lượt, ticket độc lập, đóng/xác nhận cảm biến từng ngăn, giữ queue khi tải lại tab. Cần nghiệm thu có operator tại tủ.

- [x] Audit read-only theo mục 15 của master spec; xác định các khoảng cách với kiến trúc V2.
- [x] Sao lưu repository trước sửa tại `/tmp/lockerhub-pre-v2-20261111.tar`; SHA-256 `1841a3e2e816f386b24e7492ac3d83321839e4bc7b52dda7dfebc17410f0c921`. Bản sao có quyền `0600` và chứa cả dữ liệu nhạy cảm, chỉ giữ cục bộ.
- [x] Bước an toàn đầu tiên: khởi tạo `PiHardware` không phát lệnh đóng; `hardware`/`production` không tự đóng dựa trên HC-SR04; đóng thủ công ở hai mode này đòi xác nhận cửa không có vật cản qua API và UI.
- [x] Sửa bộ giả lập để số đo có kiện hợp lệ theo `EMPTY_CM`/`DROP_CM` đã cấu hình.
- [x] Đưa logic thực vào `backend/app/domain/locker.py`, `ai/camera/capture.py`, `ai/ocr/qr.py`, `ai/face/local.py`, `hardware/controllers/gpio.py`; các file `gateway.*` cũ là lớp tương thích. `backend/app/main.py` cung cấp import path V2 nhưng deployment vẫn dùng entrypoint cũ.
- [x] 118 test phần mềm đạt sau khi chuyển module (GPIO/camera/Firebase giả), một cảnh báo Starlette/httpx. TestClient bị kẹt khi chạy trong sandbox; chạy ngoài sandbox hoàn tất trong 14 giây.
- [x] Cập nhật kịch bản browser hardware giả để xác nhận nút đóng bị khóa cho tới khi tích xác nhận; kịch bản browser chưa được chạy lại trong lượt này.
- [x] Admin có nút phục hồi từng ngăn tại máy trạm: kiểm tra vật lý + lý do, command ID, đối soát đơn còn liên kết, giữ đơn `stored` ở `needs_review` cho tới khi kết thúc hồ sơ; test phần mềm 144 ca đạt. Chưa thử GPIO/Firestore write thật.
- [x] Thêm `config/lockerhub.toml` để chọn demo/hardware/production và dashboard Admin polling telemetry bốn ngăn; Admin tại máy trạm có thể mở/đóng thủ công từng ngăn qua Hardware Controller mà không gọi Store/ghi database. Toàn suite 165 ca đạt với phần cứng/cloud giả; chưa nghiệm thu servo/cảm biến thật hoặc browser E2E.
- [x] Thiết kế lại frontend buildless theo hướng vận hành rõ ràng: font nền 16px, tương phản cao, copy rút gọn, thẻ tủ/nút/bảng/modal responsive; giữ nguyên API và phần cứng. Toàn suite 168 ca đạt; Firefox render trang trạm demo đạt, tương tác Admin/mobile browser E2E còn chờ môi trường DevTools ổn định.
- [x] Sửa recovery trong cùng phiên: lệnh đóng lỗi vẫn chống replay; thao tác mở lại có command ID theo lần thử và cho phép đúng một lệnh đóng mới. Dashboard Admin dùng telemetry cache/live để không chặn bởi một vòng HC-SR04 khi tải trang; test hồi quy service/SQLite đạt, phần cứng/cloud thật chưa nghiệm thu.
- [x] Thêm hai nút phần cứng QR/Face độc quyền: worker 50 ms, web poll 250 ms; nút khác cancel và nhả camera mode cũ, nhấn trùng được gộp, thành công kết thúc mode và giữ thông báo LCD theo timeout `.env`. Sau khi reserve ngăn, transaction cửa không bị nút đè. Test mock đạt; còn chờ nghiệm thu tại tủ.
- [x] Thêm tạo tài khoản cư dân Firebase từ dashboard production: chỉ Admin tại máy trạm, role/locker do server sở hữu, rollback user khi gán claims lỗi; không cho tạo Admin từ web.

## Chưa làm — theo thứ tự ưu tiên

- [ ] Chốt state machine V2 và API contract; PASS khi mọi chuyển trạng thái có precondition, session/command ID và test lỗi.
- [ ] Tách tiếp `LockerService` thành Application Service/State Machine và hoàn thiện Capture Service, AI Worker; PASS khi API cũ vẫn có test hồi quy và chỉ controller gọi GPIO. Hiện mới chuyển vị trí module, chưa tách trách nhiệm trong `LockerService`.
- [~] Thêm command journal/idempotency/ACK timeout: SQLite và Firestore legacy ghi lệnh trước GPIO và chặn replay, trạng thái ACK chỉ xác nhận lời gọi driver. Chưa kiểm tra quyền ghi journal Firestore trên tủ hoặc đo timeout/ACK vật lý.
- [~] Thêm SQLite, migration và outbox: đã có transaction state + audit + outbox, retry cùng event ID, script migration khi trạm dừng và không có phiên treo. Chưa kích hoạt production, chưa kiểm chứng Firestore/cloud thật.
- [ ] Đồng bộ Firestore có retry/version conflict; PASS khi reconnect không trùng event hoặc ghi đè ngăn đang dùng.
- [ ] Bổ sung trạng thái cơ khí/cảm biến `UNVERIFIED`/`NEEDS_REVIEW`; PASS khi thiếu phản hồi cửa không giải phóng ngăn.
- [ ] Nghiệm thu từng cảm biến, servo, interlock, camera và AI trên Pi; PASS khi có biên bản bốn ngăn và ca lỗi/mất điện.
- [ ] Hoàn thiện realtime, RBAC, session Kiosk, E2E, deployment; PASS theo checklist mục 14 master spec.
- [ ] Kiểm tra quyền ghi collection `hardware_commands` và audit bằng một ca nghiệm thu có người đứng tại tủ; PASS khi lệnh không bị lặp, quan sát cửa thật, trạng thái đơn/ngăn/audit khớp Firestore và ca mất ACK giữ nguyên liên kết.
- [ ] Nghiệm thu cổng production và vận hành dịch vụ: PASS khi `lockerhub.service` một worker hoạt động, `/api/health` đúng mode/storage, đăng nhập resident/admin thật, gửi/nhận thử ở cả bốn ngăn với cảm biến đã hiệu chuẩn và có biên bản lỗi/mất mạng.

## Giới hạn hiện tại

Gateway production vẫn dùng Firestore trực tiếp, chưa có SQLite/outbox hay WebSocket/SSE. Xác nhận của người dùng trước lệnh đóng chưa thay thế interlock cơ khí. Không coi bản chuyển đổi V2 là hoàn tất hoặc đã nghiệm thu production.

## OTA ứng dụng trên Raspberry Pi

- [x] Tạo và xác minh gói ký Ed25519, tải qua HTTPS, chờ tủ rảnh, chuyển bản và tự khôi phục khi kiểm tra thất bại.
- [x] Hiện phiên bản đang chạy, bản đích và kết quả trên trang Thông tin hệ thống của Admin.
- [ ] Triển khai kho HTTPS, cài unit OTA và nghiệm thu trên Pi theo [kịch bản OTA](OTA.md).
