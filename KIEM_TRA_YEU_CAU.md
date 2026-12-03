# Tình trạng tích hợp LockerHub

Cập nhật **11/11/2026**, theo mã hiện tại và xác nhận của nhóm rằng các bài test thành phần đều đã đạt.

> **Chuyển đổi V2 đang diễn ra:** các kết quả test bên dưới là lịch sử của bản cũ, chủ yếu dùng IO giả. Xem `docs/TASKS.md` để biết thay đổi an toàn hiện tại và phần chưa nghiệm thu. Cấu hình `.env` trong checkout hiện đặt `APP_MODE=production`; không dùng mô tả demo cũ làm căn cứ vận hành.

## Kết luận về chức năng chính

Luồng đăng ký → quét mã → cấp ngăn → gửi → nhận bằng mã + khuôn mặt → trả ngăn đã có trong chương trình chính. Cấu hình hiện tại: **mở 0°, đóng 140°, tốc độ đặt 70%**. Auto-close 8 giây chỉ còn ở demo giả lập; hai mode dùng GPIO thật yêu cầu đóng thủ công với xác nhận vật cản đã rời cửa.

Chưa thể kết luận đã nghiệm thu toàn bộ production: cấu hình Firebase trong checkout đang để demo, Web config/credential chưa có và FACE_DIR cấu hình chưa có mẫu. Các bài test linh kiện đạt do nhóm xác nhận; việc chạy xuyên suốt với Auth/Firestore và tủ thật cần thực hiện theo [HUONG_DAN_CHAY_HE_THONG.md](HUONG_DAN_CHAY_HE_THONG.md).

## Đã test và nguồn xác nhận

| Hạng mục | Trạng thái / nguồn |
|---|---|
| 4 servo, chọn ngăn/góc | Nhóm xác nhận bài test thành phần đạt |
| Tốc độ chia bước 70% | Nhóm xác nhận đạt; dùng chung ServoMotion trong gateway và tools |
| 4 siêu âm đọc mỗi giây | Nhóm xác nhận đạt; có bộ đọc xung pigpio dùng chung |
| Vật dưới 10 cm đủ 8s đóng 100°, mở 0° | Nhóm xác nhận bài test kết hợp đạt; logic đã đưa vào luồng gửi có cấp phát |
| Webcam/QR | Nhóm xác nhận các test nhỏ đạt; bộ giải mã OpenCV cũng có kiểm thử ảnh QR mẫu |
| Camera/mặt trong phạm vi nhóm đã thử | Ghi nhận xác nhận tổng quát của nhóm; chưa có ảnh, số đo và biên bản chi tiết để suy ra tỷ lệ nhận sai hoặc nghiệm thu production |
| Quyền, state machine, mất số đo, hủy servo | Có kiểm thử tự động với IO giả |
| Firebase Auth/Firestore thật | Có mã tích hợp; còn cần cấu hình và nghiệm thu bằng tài khoản/project thật |

Không ghi thêm model linh kiện, ngưỡng EMPTY_CM đo thật, danh sách chân dung, tỷ lệ nhận sai hoặc thời gian cơ khí vì nhóm chưa cung cấp các dữ liệu đó.

## Những phần đã cập nhật vào hệ thống chính

| Chức năng | Hiện trạng |
|---|---|
| Góc servo và tốc độ | Cấu hình dùng chung backend/demo/frontend, mặc định mở 0° đóng 140° tốc độ 70% |
| Góc xuất phát | SERVO_START_ANGLES tùy chọn, chỉ khai báo sau kiểm tra thật; khởi động không di chuyển servo |
| Tự đóng gửi hàng | Chỉ còn trong demo giả lập; hardware/production không đóng theo HC-SR04 |
| Đóng tay và mở lại | Giữ nguyên; giao dịch lỗi vẫn bị giữ để kiểm tra |
| Webcam/QR trên Pi | Bật webcam Pi lấy hình USB qua gateway, tự giải mã QR bằng OpenCV, cả trong demo; không mở camera laptop. Phiên xem station-only có ticket và hết hạn khi ngừng xem |
| Camera | QR và face dùng chung khóa, trình duyệt nhường webcam trước khi Python đọc |
| Tab mất phản hồi | Trạng thái ticket + receipt lưu cùng transaction; không còn chỉ dựa vào phản hồi của nút đóng |
| Gọi hoàn tất lại | Trả receipt cũ, không ra lệnh servo/ghi event lần hai |
| Restart gateway giữa lượt | Không tự tiếp tục tự đóng; giữ ngăn, yêu cầu xác nhận tay hoặc đối soát |
| Hướng dẫn chạy/test | Có preflight không điều khiển GPIO và tài liệu chạy demo/production, từng ca nghiệm thu |

## Khác biệt với yêu cầu ban đầu đã chấp thuận

- Raspberry Pi 4 điều khiển GPIO trực tiếp; không dùng Arduino/Serial.
- Ngăn cấp theo đơn từ các ngăn trống đủ điều kiện, không gán một ngăn cố định cho mỗi căn hộ.
- Nhận hàng cần mã để chọn đúng kiện, sau đó so khuôn mặt 1:1 theo UID.
- Cấu hình góc mới 0° mở/140° đóng thay cấu hình gốc 0° đóng/150° mở theo xác nhận của người dùng.
- Demo lưu trong RAM gateway, không phải một web tĩnh độc lập với backend.

## Những giới hạn vẫn còn

1. Chưa có công tắc cửa/chốt hoặc phản hồi góc: không thể xác nhận cửa kín, chốt ăn khớp hoặc vị trí thật chỉ bằng lệnh servo.
2. Siêu âm đo kiện không phải cảm biến chống kẹt cửa; giữ giám sát thực địa.
3. So mặt ba khung chưa chống ảnh/video giả; cần liveness/yếu tố thứ hai nếu yêu cầu vận hành không giám sát.
4. Mốc tốc độ 300°/giây và số đo EMPTY_CM phải được hiệu chỉnh theo dữ liệu thật; 70% là tốc độ đặt, không tự suy ra từ tốc độ cơ khí cũ.
5. Kết quả kiểm thử phần mềm không thay thế thử Firebase thật, mất mạng/mất nguồn và đủ 4 ngăn với kiện thật.

## Kết quả kiểm thử phần mềm

**Lần xác nhận sau cập nhật chế độ hardware/telemetry/CAMERA_DEVICE: 101 test đạt**, có một cảnh báo deprecation Starlette/httpx không làm test thất bại. Kết quả máy đọc được nằm ở `artifacts/api-test-results.xml`. Bao gồm kiểm tra chọn GPIO thật trong hardware bằng factory giả, không gọi Firebase, đúng chân ngăn 2 BCM18/TRIG6/ECHO16, chặn lệnh test trong demo/production/khi có kiện, lỗi ECHO và tuổi mẫu, polling không đọc Firestore hoặc chiếm hạn mức lệnh, monitor hoạt động khi tắt tự đóng, QR qua đường dẫn thiết bị cố định và tương thích index số. Các test dùng GPIO/camera/Firebase giả, không tự quay servo thật.

Firefox QA của `tests/browser_hardware_station.py` đã đạt: 4 thẻ cảm biến, mở/đóng riêng ngăn 2, QR tự điền, gửi/tự đóng đủ 8 giây/nhận, không gọi camera laptop, không tràn ngang ở 320/390/768/1440px. Chỉ chạy khi server fixture xác nhận GPIO giả bằng header; ảnh ở `artifacts/hardware-station-desktop.png` và `artifacts/hardware-station-mobile.png`.

**Đọc phần cứng thật trong phiên kiểm tra:** khi gateway chính đã dừng, đọc hai lượt siêu âm, không khởi tạo servo: lần 1 là 45.8 / 16.6 / 16.9 / 37.8 cm; lần 2 là 49.4 / 16.6 / 18.6 / 51.0 cm. Chưa xác nhận ngăn nào trống thực tế, nên không tự ghi các giá trị này vào EMPTY_CM. Chưa kiểm tra servo chuyển động thật trong phiên này.

**Webcam Microdia/Vitade AF:** node capture ban đầu video1, video2 chỉ metadata; webcam ngắt USB rồi node capture chuyển video0. Đã cấu hình đường dẫn `/dev/v4l/by-id/...-video-index0` để không phụ thuộc số node. Lần thử thật OpenCV và V4L2 vẫn gặp `No such device` / `Protocol error`; cần kiểm tra lại kết nối USB và nghiệm thu nhận hình/QR thật. Kết quả camera giả không thay thế ca này.

Kịch bản `tests/browser_smoke.py` kiểm tra demo ở 320/390/768/1440px, các trang quản lý/cư dân, đăng ký, gửi/nhận thủ công, tự đóng 8 giây, tải lại tab và đăng xuất. Ảnh kết quả lưu trong `artifacts/`.

## Cập nhật đăng ký mặt và góc servo

Đã bổ sung mục Khuôn mặt của tôi cho cư dân, tải JPG/PNG tối đa 2 MB hoặc quét webcam Pi (3 mẫu), lấy UID từ token, thay mẫu nguyên tử và giữ mẫu cũ khi ảnh không hợp lệ. API chỉ bật production; quét trực tiếp chỉ tại máy trạm. Mẫu vector lưu cục bộ quyền 600, không lưu ảnh gốc. Góc cấu hình mở 0°, đóng 140°; gateway hiện không quay servo lúc khởi động.

Kiểm thử hiện tại: **106 test đạt**, một cảnh báo deprecation Starlette/httpx. Firefox QA tải ảnh/xem trước/đồng ý/trạng thái/quét mặt và responsive 320/390/768/1440 đã đạt bằng camera, bộ nhận diện và Auth giả. Log: artifacts/face-enrollment-browser-results.txt; ảnh: artifacts/face-enrollment-mobile.png. Chưa nghiệm thu quét mặt hoặc chuyển động servo thật trong phiên thay đổi này.

## Cập nhật CRUD đơn hàng cho admin

Đã có tạo, danh sách/chi tiết, sửa, xóa với xác nhận trên web và API dành riêng admin. Kiểm tra người nhận Firebase theo role/locker/căn hộ; căn hộ không lấy từ biểu mẫu. Đơn waiting đổi người nhận/ghi chú; done chỉ sửa ghi chú. Chặn sửa/xóa khi đang giao nhận hoặc liên kết ngăn. Transaction kiểm tra phiên bản updatedAt, liên kết slot, xóa/cập nhật và ghi audit cùng lượt; lưu actorUid admin.

Kiểm thử: **114 test đạt**, một cảnh báo deprecation Starlette/httpx. Bao gồm 8 ca CRUD mới: phân quyền, tạo/sửa/xóa/audit, trùng mã, người nhận không hợp lệ, phiên bản cũ, đơn trong tủ/pending, quyền xem theo chủ đơn, claims Firebase và writer transaction xóa/audit. Firefox CRUD, xác nhận xóa, escaping ghi chú, khóa đơn stored, ẩn controls với cư dân và responsive 320/390/768/1440 đã đạt. Dữ liệu/Firebase/GPIO đều giả; chưa thao tác đơn Firebase thật. Log: artifacts/admin-orders-browser-results.txt; ảnh: artifacts/admin-order-create-mobile.png, artifacts/admin-orders-desktop.png.
