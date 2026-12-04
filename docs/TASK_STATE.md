# Trạng thái phiên phát triển

## Bỏ nhãn tên trang nhỏ trên thanh trên — 2026-12-04

- Bỏ nhãn góc trái trên toàn ứng dụng. Tiêu đề nội dung, mục đang chọn trong menu và các nút góc phải tiếp tục hiển thị. Bộ frontend đạt 14 ca, cập nhật bộ chọn điều hướng trong kịch bản trình duyệt và kiểm tra cú pháp. `git diff --check` đạt.

## Bỏ nhãn nhỏ trên trang Đơn hàng khách hàng — 2026-12-04

- Ẩn nhãn Đơn hàng ở góc trái thanh trên trong trang Đơn hàng của cư dân. Nhóm frontend đạt 14 ca. Kiểm tra JavaScript với cư dân, Admin và trang Tài khoản của cư dân đạt. `git diff --check` đạt.

## Tối ưu bố cục Trạm, Đơn hàng, Tài khoản và Hướng dẫn — 2026-12-04

- Tăng cỡ chữ và vùng thao tác, mở rộng các trang cần dùng thêm chiều ngang. Trạm chia cách gửi bằng camera/nhập mã và nhận bằng mặt/OTP thành hai cột ở màn rộng. Tài khoản và Hướng dẫn giữ chiều cao thẻ theo nội dung.
- Nhóm kiểm thử frontend đạt 13 ca. Firefox headless với gateway demo kiểm tra bốn trang ở 320, 390, 768, 1080, 1366 và 1920 px. Hai bố cục QR/Face production dùng template mô phỏng, không mở camera hoặc GPIO. `git diff --check` đạt.

## Tăng cỡ chữ và chiều rộng trang Tổng quan khách hàng — 2026-12-04

- Trang Tổng quan cư dân dùng hết chiều rộng khung nội dung, tăng chữ tiêu đề, bảng đơn và nút theo kích thước màn hình. Các thẻ số liệu xếp bốn cột từ 1080 px và hai cột trên màn hẹp.
- Nhóm frontend đạt 12 ca. Firefox headless trên gateway demo đo cỡ chữ, số cột và kiểm tra tràn ngang ở 320, 390, 768, 1080, 1366 và 1920 px. `git diff --check` đạt.

## Gọn cột phải trang Tổng quan khách hàng — 2026-12-04

- Bỏ hai thẻ Tài khoản và Nhận hàng ở cột phải. Bảng đơn hàng dùng toàn bộ chiều rộng. Mục Quản lý tài khoản vẫn ở menu trái, nút Nhận hàng vẫn hiện trong thông báo khi có kiện chờ nhận.
- Nhóm frontend đạt 12 ca. Kiểm tra render trực tiếp với trạng thái có kiện và chưa có kiện đạt. Đã cập nhật điểm điều hướng của kịch bản trình duyệt và kiểm tra cú pháp. `git diff --check` đạt.

## Gộp ảnh chân dung vào Quản lý khuôn mặt — 2026-12-04

- Chuyển ảnh và thao tác lưu/xóa từ thẻ riêng sang hộp thoại Quản lý khuôn mặt. Trang tài khoản hiển thị thông tin cá nhân, trạng thái nhận diện và nút mở hộp thoại. Khi API ảnh trả 404, web hướng dẫn nạp gateway mới.
- Kiểm thử giao diện và API khuôn mặt đạt **19 ca**, một cảnh báo deprecation Starlette. Kiểm tra template bằng V8 và `git diff --check` đạt. Chưa khởi động lại gateway thật.

## Hiển thị ảnh chân dung của khách hàng — 2026-12-04

- Trang Quản lý tài khoản có ảnh chân dung với thao tác tải lên, thay và xóa. Ảnh được lưu dưới dạng JPEG thu nhỏ mã hóa tại Pi trong thư mục hồ sơ tách riêng, chỉ tải qua API sau khi xác thực đúng chủ tài khoản. Tủ vẫn dùng mẫu nhận diện cho việc mở ngăn. Ảnh đã hết hạn được xóa theo hạn cấu hình của mẫu mặt, mặc định 365 ngày.
- Nhóm kiểm thử giao diện, đăng ký khuôn mặt và bảo mật đạt **27 ca**, một cảnh báo deprecation Starlette. Ca mới thử mã hóa, quyền đọc/xóa theo UID, ảnh lỗi và bảo toàn mẫu đăng ký mặt. `git diff --check` đạt. Chưa thử trình duyệt hoặc webcam thật sau bản sửa.

## Quản lý tài khoản khách hàng — 2026-12-04

- Thêm mục Quản lý tài khoản ở menu cư dân. Trang hiển thị họ tên, email, căn hộ, cụm tủ và trạng thái mẫu khuôn mặt. Dùng lại luồng đăng ký, thay và xóa mẫu hiện có. Trang cập nhật trạng thái sau khi thao tác, không cần lưu ảnh chân dung.
- Kiểm thử frontend và đăng ký khuôn mặt đạt **17 ca**, một cảnh báo deprecation Starlette. Kiểm tra JavaScript với trạng thái đã đăng ký, chưa đăng ký và demo đạt. Không dùng camera thật.

## Ẩn Trạm giao nhận trong menu khách hàng — 2026-12-04

- Menu khách hàng bỏ liên kết Trạm giao nhận. Admin và màn hình chưa đăng nhập vẫn có liên kết này. Thay đổi chỉ áp dụng cho menu bên trái.
- Nhóm kiểm thử frontend đạt 9 ca. Kiểm tra JavaScript trực tiếp với khách hàng, Admin, tài khoản chỉ xem và khách chưa đăng nhập đều đạt. `git diff --check` đạt.

## OTA ứng dụng gateway trên Pi — 2026-12-04

- Thêm công cụ phát hành ký Ed25519, agent tải qua HTTPS, kiểm tra phiên bản/manifest/SHA-256, staging giải nén giới hạn, khóa giao dịch lúc chuyển phiên bản và rollback sau health check. Bản phát hành giữ dữ liệu và cấu hình ngoài thư mục chuyển phiên bản. Gateway Admin hiện phiên bản, bản đích và trạng thái. Agent có thể đồng bộ kết quả Firestore khi được cấu hình riêng.
- `.venv/bin/python -m pytest -q tests` đạt **338 passed, 1 warning**, exit 0. Bài tích hợp dùng HTTPS cục bộ, gói ký thử và tiến trình Uvicorn demo thực tế đã nâng `1.0.0` lên `1.1.0`, từ chối manifest `1.2.0` bị sửa và khôi phục `1.1.0` sau lỗi khởi động `1.3.0`. Bài thử dùng tiến trình riêng thay cho lệnh systemd thực tế. `systemd-analyze --user verify` và `git diff --check` đạt.
- Chưa triển khai kho phát hành, cài unit hoặc bật đồng bộ Firestore trên Pi thật. Hướng dẫn cài và kịch bản demo trong [OTA.md](OTA.md).

## Tự đóng cửa tủ thật theo bộ đếm giao nhận — 2026-12-03

- Bật `independent_close_interlock` trong profile `hardware` và `production` dựa trên xác nhận của người vận hành rằng tủ có thiết bị bảo vệ độc lập. Cùng với `AUTO_CLOSE_ENABLED=true`, gateway dùng `AUTO_CLOSE_HOLD_SECONDS=15` hiện có và gửi lệnh đóng từng ngăn sau 15 giây từ lúc mở. Web bỏ xác nhận đóng trong lượt tự động. LCD tiếp tục đếm và hiển thị ngăn đang xử lý.
- Gateway dùng lại bộ điều khiển servo và kiểm tra kiện sau lệnh đóng. Giao dịch lỗi được giữ để xử lý, không phát lại lệnh đóng tự động. Lượt bị gián đoạn do khởi động lại cần đối soát. Giữ nguyên chân, góc và dữ liệu hiện có.
- `.venv/bin/python -m pytest -q tests` đạt **332 passed, 1 warning**. Ca mới kiểm tra trước hạn, đúng hạn, cả hai chiều giao nhận, nhiều ngăn, kiện chưa lấy và không phát lệnh lặp. Kiểm tra nhánh giao diện tự đóng và thủ công qua V8 đạt, nhóm frontend đạt 8 ca, `git diff --check` đạt. Chưa khởi động lại gateway hoặc thử servo/interlock trên tủ thật.

## LCD tủ thật đếm 15 giây cho lượt gửi và nhận — 2026-12-03

- `LockerService` bật đếm LCD ở hardware/production sau lệnh mở ngăn giao nhận thành công. QR hiển thị `DAT KIEN`, quét mặt hiển thị `LAY KIEN`. Khi mở nhiều ngăn, LCD hiển thị ngăn được mở gần nhất. Hết giờ hiển thị `XAC NHAN` và `DONG NGAN xx`. Kết quả đóng cửa, điều kiện an toàn và trạng thái đơn tiếp tục theo quy trình hiện có.
- Kiểm thử hai API camera dùng LCD, servo, Firebase và camera giả. Chưa khởi động lại tiến trình Pi hoặc vận hành tủ thật sau thay đổi.
- `.venv/bin/python -m pytest -q tests` đạt **326 passed, 1 warning**. Ca QR và quét mặt xác nhận LCD hiện 15 giây, còn 1 giây và nhắc xác nhận khi hết giờ. Servo mô phỏng vẫn ở góc mở tại thời điểm đó. `git diff --check` đạt.

## Đếm ngược 15 giây từ lúc mở ngăn nhận trong demo — 2026-12-03

- Luồng nhận demo bắt đầu đếm ngay khi mô phỏng mở mỗi ngăn. Web và LCD mô phỏng hiển thị số giây còn lại. Hết thời gian, demo tự đóng và cập nhật đơn sau khi kiện đã lấy và vùng cửa mô phỏng thông thoáng. Kiện còn trong ngăn hoặc có vật cản thì giữ cửa mở. Luồng gửi vẫn bắt đầu đếm sau khi mô phỏng đặt kiện và vùng cửa ổn định.
- Tủ thật vẫn cần xác nhận vùng cửa trước lệnh đóng vì repo chưa có interlock chống kẹt độc lập. Không khởi động lại gateway hoặc phát lệnh servo thật.
- `.venv/bin/python -m pytest -q tests` đạt **326 passed, 1 warning**. Test kiểm tra LCD từ lúc mở, giữ ngăn khi còn kiện hoặc có vật cản, và tự hoàn tất sau khi đủ điều kiện. `git diff --check` đạt.

## Phân loại ngăn trống theo số đo từ 7 cm trở lên — 2026-12-03

- Đổi quy tắc `PARCEL_PRESENCE_THRESHOLD_CM=7` cho bốn ngăn. Số đo hợp lệ dưới 7 cm báo có kiện, từ 7 cm trở lên báo trống. Số đo thực tế 10,5–11,9 cm của bốn ngăn trống được đưa vào test. Mô phỏng và kiểm tra giao nhận dùng cùng chiều phân loại.
- Dashboard hiện Sẵn sàng cho ngăn trống chưa gắn đơn, Đã giao hàng khi cảm biến thấy kiện đã liên kết và cửa đã được gửi lệnh đóng, Đang gửi hoặc Đang lấy theo giao dịch active. Số đo lệch với liên kết đơn có nhãn riêng để người vận hành đối soát. Chưa khởi động lại gateway hay thử đặt kiện thật. Giữ góc servo, cấu hình Pi và kiểm an toàn cửa.
- `.venv/bin/python -m pytest -q tests` đạt **325 passed, 1 warning**, exit 0, với phần cứng và dữ liệu giả. Bảy ca JavaScript kiểm tra nhãn dashboard đạt, `git diff --check` đạt.

## Khung căn mã QR và thông báo hết giờ quét — 2026-12-03

- Quan sát trên Pi `tai`: webcam Sonix có nút capture tại `/dev/video1`, symlink theo serial khớp cấu hình gateway và nút QR báo sẵn sàng. Kernel có ghi nhận reset hoặc ngắt kết nối USB trước đó. Người vận hành thấy hình trong lượt quét nhưng chưa đọc được mã và nhận thông báo chuyển chế độ.
- Thêm khung vuông căn mã trên live preview. OpenCV vẽ viền quanh mã khi phát hiện được các góc. Gateway phân biệt hết hạn lượt với đổi chế độ, và QR trả lỗi camera riêng khi nguồn không trả khung hình. Kiểm tra hủy lượt ngay cả khi QR vừa được giải mã. Giữ nguyên nguồn camera và cấu hình tủ.
- Firefox headless kiểm tra khung căn tâm QR và thông báo hết giờ ở 320/1440 px, cùng preview mặt ở 390 px với dữ liệu mô phỏng. `.venv/bin/python -m pytest -q tests` đạt **325 passed, 1 warning**, exit 0 khi chạy tuần tự. Một lượt chạy cùng Firefox có một lỗi LCD mô phỏng dao động, ca đó đạt khi chạy riêng và trong lượt cuối. `git diff --check` đạt. Chưa khởi động lại gateway đang chạy hoặc quét mã thật sau thay đổi.

## Thông báo kết quả quét ở góc phải — 2026-12-03

- `dist/app.js`, `dist/design.css`, `dist/index.html` hiển thị thông báo ở góc trên bên phải. Cả nút web và nút vật lý dùng cùng luồng QR/Face. Thông báo phân biệt quét thành công và số ngăn cần dùng, quét lỗi theo phản hồi máy chủ, chuyển chế độ, và quét được nhưng lệnh mở cần kiểm tra. Thông báo hiện cả khi hộp thoại đang mở và tự ẩn sau 5,5 giây.
- `.venv/bin/python -m pytest -q tests` đạt **321 passed, 1 warning**, exit 0. Cảnh báo deprecation của Starlette TestClient. Firefox headless ở 320/390/1440 px đã kiểm tra góc hiển thị, QR và mặt thành công, hết thời gian, mặt không khớp, lỗi camera, lỗi bắt đầu lượt quét, lỗi mở ngăn, chuyển chế độ và tự ẩn. API trình duyệt dùng phản hồi mô phỏng. `git diff --check` đạt. Chưa thử webcam, GPIO hoặc Firebase thật.

## Triển khai 10 yêu cầu LockerHub A1–B6 — 2026-12-03

- Bổ sung nhận nhiều ngăn bằng OTP một lần theo UID, hàng đợi mở ngăn trống dành cho Admin có xác nhận tại trạm, thời gian chờ và ghi nhận lệnh, heartbeat với khóa riêng và đồng bộ Firestore tùy cấu hình. Lượt bảo trì giữ ngăn qua restart. Giao diện giữ luồng quét mặt và dùng OTP thay đường nhận DEV bằng email/mật khẩu trong cấu hình repo.
- Bổ sung bảo vệ nhật ký, outbox và mẫu mặt bằng khóa máy chủ, dọn dữ liệu theo hạn, xóa mẫu mặt theo UID, agent heartbeat HTTPS, và kiểm chữ ký bản cập nhật trước staging. [BAOCAO.MD](../BAOCAO.MD) đối chiếu từng tiêu chí, hướng dẫn bật tính năng và liệt kê minh chứng cần kiểm tra trên Pi.
- `.venv/bin/python -m pytest -q tests` đạt **320 passed, 1 warning**, exit 0. Cảnh báo deprecation đến từ TestClient của Starlette. Đã chỉnh các ca cũ cho đúng góc từ cấu hình, chữ LCD và hợp đồng của mock GPIO/QR. Firefox headless trên gateway demo ở 390 px kiểm tra gửi yêu cầu Admin, hiển thị hàng đợi và tạo/nhập OTP cư dân đến màn hình lấy hàng. `git diff --check` và `systemd-analyze verify` ba unit đạt.
- Kiểm thử dùng mô phỏng và dữ liệu tạm. Chưa đổi `.env`, firewall/SSH đang chạy, tài khoản Firebase, dữ liệu cũ hoặc cấu hình vật lý. Chưa bật timer hay TLS trên Pi. Mô hình đang dùng servo, chưa nghiệm thu rơ-le, cảm biến cửa hoặc khoang khóa và cổng bảo trì.

## Làm mới giao diện LockerHub và responsive — 2026-12-03

- Làm mới bảng màu, thanh điều hướng, trang trạm, dashboard, thẻ ngăn, bảng đơn, trang hỗ trợ/hệ thống và hộp thoại trong `dist/`. Điện thoại có menu thu gọn hỗ trợ bàn phím, nút chạm lớn và danh sách đơn dạng thẻ có nhãn. Máy tính vẫn dùng bảng. Luồng giao nhận và phân quyền tiếp tục dùng API hiện có.
- Pytest giao diện, nút, bản xem trước, quyền và nhận nhiều ngăn: **54 passed, 1 warning**, exit 0. Firefox demo đạt ở 320/390/768/1440 px, gồm menu, đăng nhập cư dân/Admin, tìm đơn, bảng/thẻ và các trang ngăn, nhật ký, hệ thống. Đã kiểm tra ảnh chụp để chỉnh viền tab và giảm thông báo chồng trên màn nhỏ. `git diff --check` đạt. Không chạy GPIO, webcam hoặc Firebase thật.

## Bỏ khung camera bên phải trạm — 2026-12-03

- Bỏ thẻ Camera tại tủ ở cột phải, mở rộng biểu mẫu gửi/nhận hết vùng nội dung. Camera quét trực tiếp tiếp tục hiện trong hộp thoại quét. Công cụ xem trước chuyển vào **Kiểm tra thiết bị**, chỉ vẽ khung khi bật và gửi lệnh dừng khi thu gọn.
- Pytest giao diện, nút và preview: **44 passed, 1 warning**, exit 0. Firefox ở 390 và 1440 px kiểm tra bố cục một cột và bật/tắt xem trước qua API mô phỏng. `git diff --check` đạt. Không mở webcam, GPIO hoặc Firebase thật.

## Ngưỡng có kiện chung 7 cm cho bốn ngăn — 2026-12-03

- Đặt `PARCEL_PRESENCE_THRESHOLD_CM=7` và bỏ ghi đè riêng ngăn 01. Khi cờ này có giá trị, số đo hợp lệ **trên 7 cm là có kiện**, **từ 7 cm trở xuống là trống**. Logic dùng chung khi đặt/lấy kiện, chẩn đoán và demo. Giữ trạng thái chưa xác định cho số đo lỗi/ngoài dải và giữ điều kiện xác nhận vùng cửa. Pi từng đo ngăn 02 sau nhận là 11,8 cm, nên cần kiểm lại thực tế trước khi dùng ngưỡng mới để giao nhận thật.
- Cấu hình mới xác nhận 7,0 cm. Toàn bộ pytest **301 passed, 9 failed, 1 warning**, exit 1. Chín lỗi trùng danh sách cũ về góc servo, LCD và mock Button/QR. Các ca mới về 7,0/7,1 cm, lỗi cảm biến và luồng demo đạt. `git diff --check` đạt. Chưa khởi động lại gateway hoặc thử cửa thật.

## Ngưỡng nhận có kiện ngăn 01 là 7 cm — 2026-12-03

- Đối chiếu số đo GPIO qua gateway: ngăn 01 chứa liên kết đơn nhưng trả các mẫu 59,8 / 59,7 / 59,3 / 13,2 cm. Cấu hình trước đó tính giới hạn có kiện là 13,5 − 7 = 6,5 cm. Theo yêu cầu, đặt `SLOT1_OCCUPIED_MAX_CM=7` trong cấu hình Pi. Settings dùng giới hạn này riêng cho phân loại có kiện ngăn 01, dùng chung cho nghiệp vụ và mô phỏng. Ngăn 02–04 dùng công thức cũ, vùng trống 10–13 cm giữ nguyên. Các mẫu quan sát vẫn lớn hơn 7 cm.
- Đọc Settings mới xác nhận 7,0 cm. Pytest an toàn, nhận nhiều ngăn, nút và demo countdown: **40 passed, 1 warning**, exit 0. Ca hồi quy kiểm tra 7,0 cm được nhận, 7,1 cm không được nhận và ngăn 02 giữ ngưỡng cũ. Gateway hiện chạy bằng terminal, chưa khởi động lại tiến trình hoặc thử phát lệnh cửa.

## Một lần xác nhận cho lượt nhận nhiều ngăn — 2026-12-03

- Web liệt kê các ngăn nhận cùng lượt trong một hộp thoại. Với thao tác đóng thủ công, cư dân kiểm tra vùng cửa của tất cả ngăn và xác nhận một lần. Frontend gọi API hoàn tất lần lượt theo ticket và lưu tiến độ từng ngăn. Nếu lỗi, web dừng ở ngăn đó và giữ các ngăn chưa xử lý. Tải lại trang kiểm tra trạng thái ticket trước khi hiện thao tác.
- Gateway tiếp tục mở các ngăn đủ điều kiện trong cùng lượt xác thực và gửi lệnh servo tuần tự. API kiểm tra an toàn và lưu kết quả riêng từng ngăn. Demo tự đóng vẫn mô phỏng từng ngăn. Không đổi API, cấu hình, GPIO, camera hoặc dữ liệu.
- Pytest hồi quy nhận nhiều ngăn, nút, giao diện, countdown và an toàn: **69 passed, 1 warning**, exit 0. Firefox 390×844 với API mô phỏng kiểm chứng khôi phục qua tải lại, một xác nhận hoàn tất ba ngăn và dừng trước ngăn 03 nếu ngăn 02 lỗi. `git diff --check` đạt. Chưa thử servo và cảm biến thật.

## Nhận hàng tạm bằng tài khoản cư dân — 2026-12-03

- Thêm **Nhận bằng tài khoản** bên dưới Quét mặt. Cư dân nhập email và mật khẩu tại trạm. Gateway dùng Firebase, giới hạn lượt thử, kiểm tra thu hồi token và quyền cư dân trên đúng cụm. UID được lấy từ xác thực và chuyển vào luồng nhận nhiều ngăn. Mỗi ngăn giữ ticket và bước xác nhận an toàn hiện có. Form xóa mật khẩu sau khi gửi và không tạo phiên đăng nhập dashboard.
- `config/lockerhub.toml` hiện bật `[dev].pickup_by_account_enabled` để thử. Đặt thành `false` và khởi động lại Gateway khi webcam hoạt động. Route chỉ hoạt động ở production và yêu cầu nguồn tại trạm.
- Pytest nhóm tự động, nhận nhiều ngăn, bảo mật, tài khoản, nút và giao diện: **71 passed, 1 warning**, exit 0. Firefox 390×844 kiểm tra vị trí form, báo lỗi mật khẩu, xóa mật khẩu và hiện hai ngăn với API mô phỏng. Chưa thử Firebase, webcam hoặc servo thật.

## Nhận hàng chỉ bằng quét mặt trên web — 2026-12-03

- Ở hardware/production, `dist/app.js` thay biểu mẫu mã vận đơn ở tab Nhận hàng bằng **Quét mặt**, kể cả khi chưa cấu hình nút GPIO. Nút web dùng cùng `/api/station/scan-mode` và `/api/station/pickup-face` với luồng nhận bằng nút trên tủ. Một lượt xác thực mở các ngăn chứa đơn hợp lệ của cùng UID và web dẫn người dùng đóng từng ngăn. Gửi hàng vẫn dùng mã. Demo giữ mã vận đơn để mô phỏng và API nhập mã cũ giữ tương thích.
- Đã cập nhật hướng dẫn, báo cáo hệ thống và phiên bản URL JavaScript. Pytest nhóm quét tự động, nhận nhiều ngăn, nút, live preview và giao diện: **60 passed, 1 warning**, exit 0. Firefox 390×844 với API mô phỏng xác nhận không có ô mã ở tab nhận, nút Quét mặt chạy khi tắt nút GPIO và hộp thoại hiện hai ngăn. Chưa thử webcam, Firebase hay servo thật. `git diff --check` đạt.

## Bỏ yêu cầu mật khẩu 12 ký tự — 2026-12-03

- Web và CLI khi tạo tài khoản yêu cầu ít nhất 6 ký tự và vẫn chặn mật khẩu mẫu, mật khẩu chỉ lặp một ký tự. Đăng nhập chuyển mật khẩu hiện có cho Firebase kiểm tra và giữ giới hạn lượt thử. Đã đồng bộ hai báo cáo và tăng phiên bản URL JavaScript.
- Kiểm thử nhóm bảo mật, tạo tài khoản, CLI, giao diện và nút: **45 passed, 1 warning**, exit 0. Xác nhận mật khẩu 6 ký tự vượt qua bước tạo tài khoản, mật khẩu ngắn hơn hoặc mẫu bị chặn lúc tạo mới, và mật khẩu của tài khoản thử hiện có được chuyển tới Firebase giả lập. Chưa xác thực tài khoản thật hoặc đổi chính sách Firebase.

## Báo cáo tổng thể LockerHub — 2026-12-02

- Thêm [báo cáo tổng thể hệ thống](BAO_CAO_TONG_QUAN_HE_THONG_LOCKERHUB.md) gồm kiến trúc, profile, luồng gửi/nhận, phần cứng, AI, dữ liệu, bảo mật, cách vận hành và các hạng mục nghiệm thu. Tổng hợp kết quả kiểm thử đã ghi nhận và quan sát USB chỉ đọc. Không đổi mã ứng dụng hoặc cấu hình vận hành.

## Giao diện giao nhận dễ sử dụng — 2026-12-02

- `dist/app.js`, `dist/design.css`, `dist/index.html`: đưa hai lựa chọn Gửi hàng / Nhận hàng lên đầu trạm, ưu tiên biểu mẫu trên màn hình hẹp, thu gọn khung xem trước khi camera tắt và đặt chẩn đoán vào mục mở rộng. Nút QR tự động nằm trong luồng gửi. Khu vực nhận hướng dẫn dùng nút quét mặt khi tủ đã cấu hình nút, đồng thời giữ đường nhập mã và xác thực mặt hiện có.
- Hộp thoại hiển thị số ngăn và hành động đặt/lấy rõ hơn, gồm hướng dẫn nhận nhiều ngăn, đếm ngược demo và vùng chạm xác nhận an toàn. Trang cư dân làm nổi bật kiện chờ và bước nhận. Quản lý có bộ lọc Cần xử lý, và ô tạo tài khoản hiển thị mức tối thiểu 12 ký tự giống API. Không sửa API, mode, GPIO, hiệu chuẩn hoặc dữ liệu.
- Firefox ESR headless với gateway demo đạt ở 320/390/768/1440 px. Kiểm tra chuyển gửi/nhận, mở chẩn đoán, gửi và nhận đủ hai ngăn tự đóng với cấu hình test 2 giây, đăng nhập cư dân và lọc đơn Admin. Không mở webcam thật. Smoke script cập nhật các khẳng định giao diện; kiểm tra Firefox dùng kịch bản tập trung vào các phần đã đổi.
- Pytest nhóm frontend, nút, countdown, preview, bảo mật: **41 passed, 1 warning**. Toàn suite: **292 passed, 9 failed, 1 warning**; danh sách 9 lỗi trùng lượt trước (góc servo, LCD, mock Button/QR). `git diff --check` đạt. Nghiệm thu thao tác tại màn hình Pi, camera USB và cửa thật chưa thực hiện.

## Bảo mật IoT I1–I10 — 2026-12-02

- Gateway thêm đăng nhập Firebase qua HTTPS có giới hạn lượt thử và chính sách mật khẩu từ 12 ký tự. Web giữ token trong RAM và dùng cùng origin. CLI tạo tài khoản test dùng cùng chính sách. API có quyền Viewer chỉ xem và kênh đọc trạng thái bằng khóa thiết bị riêng, mặc định tắt. Trang quản trị vẫn yêu cầu claims Admin ở API. `/config.js` giảm dữ liệu xuất cho frontend. `/api/health` báo phiên bản ứng dụng.
- Tắt Reset DEV theo cấu hình mặc định, đổi quyền file `.env` của Pi sang 0600 và giữ nội dung. Giữ cấu hình mode, hiệu chuẩn, giao dịch và dữ liệu Firebase. Mẫu triển khai TLS, firewall, SSH, audit trong `deploy/`. Tài liệu chính: [Báo cáo bảo mật I1–I10](BAO_CAO_BAO_MAT_IOT.md).
- Test API/phân quyền, tài khoản, giao diện tĩnh và nút: **38 passed** trước lần siết CSP. Toàn suite sau thay đổi: **292 passed, 9 failed, 1 warning**. Cả 4 ca bảo mật mới đều đạt. Chín ca còn lại trùng nhóm lỗi đã ghi nhận: 6 kỳ vọng góc đóng 140° trong khi cấu hình Pi 135°, 1 copy LCD idle, 1 mock GPIO Button, 1 mock QR thiếu đối số `cancelled`.
- Đã đọc cổng đang mở và phiên bản firmware Pi. `nft -c`, `sshd -t` cho mẫu và `systemd-analyze verify` cho service đều đạt. Chưa áp dụng firewall, SSH, Nginx hay auditd lên Pi. Không khởi động production, GPIO, camera hoặc Firebase thật.
- Firefox ESR headless 390 × 844 với gateway demo đạt: vào hash quản lý khi chưa đăng nhập về trạm, API Admin trả 401, đăng nhập cư dân và layout không tràn ngang, không có nút servo Admin. Chromium headless hết thời gian. Chưa thử qua HTTPS hoặc điện thoại thật.
- Cần nghiệm thu DNS/chứng chỉ, giới hạn cổng sau triển khai, chính sách mật khẩu và thu hồi phiên Firebase, quyền IAM, log audit và điện thoại thật. Thời hạn lưu đã được đề xuất trong báo cáo, chưa cài TTL hay dọn dữ liệu thật. Bổ sung ảnh vỏ tủ/cổng bảo trì để hoàn tất I10.

## Tự đóng servo mô phỏng sau 15 giây — 2026-12-02

- Demo hỗ trợ countdown cho deposit và pickup; nút mô phỏng đặt/lấy kiện báo trạng thái tương ứng, vùng cửa mô phỏng phải ổn định và thông thoáng. LCD mô phỏng cập nhật DONG SAU xx GIAY; đủ thời gian tự gọi finish, web tự chuyển ngăn kế tiếp/kết thúc qua polling. Demo auto-close không hiện form xác nhận hoặc nút hoàn tất bắt buộc; GPIO thật vẫn giữ cổng an toàn cũ.
- Theo yêu cầu 15 giây, đổi riêng AUTO_CLOSE_HOLD_SECONDS trong `.env` từ8 thành15 và đồng bộ default/example. Không đổi active_mode (đang production), góc, pin, credential hay dữ liệu cloud. Để dùng servo mô phỏng phải chọn active_mode=demo rồi restart; LCD trong mode này là trạng thái SimulatedHardware, không ghi LCD I2C thật.
- Test countdown mới + an toàn real modes + integration hẹp: **20 passed, 3 deselected, 1 warning**, exit0. Các ca lịch sử 8s có auto_hold=8 rõ ràng. JS syntax đạt; không chạy camera, GPIO, LCD I2C hoặc Firebase thật.

## Ẩn log HTTP khi trạm rảnh — 2026-12-02

- Gateway tự cài filter vào `uvicorn.access` để ẩn request HTTP thành công (1xx/2xx/3xx), gồm polling input/diagnostics. Giữ HTTP 4xx/5xx, lỗi ứng dụng và logger BUTTON. Không dừng polling hoặc thay đổi hoạt động nút/camera; không cần thêm `--no-access-log` để ẩn 200 OK nữa. Cần restart gateway.
- File: `gateway/button_logging.py`, `gateway/server.py`, `tests/test_button_logging.py`. Test logging/cực tính/nút: **39 passed**, exit 0; dùng LogRecord/GPIO giả, không chạy camera/servo/Firebase thật.

## Log nút ra terminal — 2026-12-02

- Thêm logger console riêng `lockerhub.buttons`, prefix timestamp `[BUTTON]`, không phụ thuộc access log của uvicorn. Controller log cấu hình cực tính/mức nghỉ và hai cạnh NHAN/NHA theo raw GPIO; chỉ cạnh nhấn mới vào queue. Startup log WAIT_STARTUP/ARMED một lần, không in theo vòng poll.
- Domain log ACCEPTED (sequence/timeout), IGNORED (đang giữ ngăn hoặc gộp nhấn trùng), DELIVERED khi web nhận, TIMEOUT. API quét log SCAN_START, SCAN_STOP kèm lý do từ Problem và SCAN_END. Không ghi credential, ảnh/mẫu mặt hoặc token.
- Test nút/cực tính/automatic/live preview: **42 passed, 1 warning**, exit 0, GPIO/camera/Firebase giả. Chưa restart tiến trình thật. Có thể dùng `--no-access-log` khi chạy uvicorn để ẩn HTTP polling nhưng vẫn thấy log BUTTON. File: `gateway/button_logging.py`, `hardware/controllers/gpio.py`, `backend/app/domain/locker.py`, `gateway/server.py`, tests nút/cực tính.

## Cực tính riêng cho nút QR — 2026-12-02

- Người dùng xác nhận đang nhả; đọc thật GPIO25=0, GPIO26=1, gateway armed/không giữ ngăn. Một lần theo dõi trước đó thấy GPIO25 có hai cạnh; lượt theo dõi lại 20 giây này không thấy cạnh mới, luôn0. Chưa xác nhận được high-khi-nhấn trong lượt này.
- Thêm `QR_BUTTON_ACTIVE_LOW` và `FACE_BUTTON_ACTIVE_LOW`, mặc định true. Controller giữ pull-up; QR active-high nhận callback when_released của gpiozero, Face active-low giữ when_pressed. Arming và diagnostics quy đổi trạng thái theo cực tính, vẫn chặn startup edge. Theo yêu cầu sửa logic dựa trên mức nghỉ đã đối chiếu, chỉ thêm hai khóa vào `.env`: QR false, Face true; không đổi pin/góc/mode/credential. `.env.example` ghi giá trị mặc định true và giải thích NO/NC.
- File: `gateway/settings.py`, `hardware/controllers/gpio.py`, `tests/test_button_polarity.py`, `.env.example`. Test cực tính/startup/nút/automatic/live preview: **40 passed, 1 warning**, exit 0, toàn bộ IO dùng giả lập; đọc lại Settings xác nhận QR active_low=False, Face=True. Chưa restart gateway, mở camera hoặc phát servo thật. Cần nhấn/nhả thật sau restart; nếu vẫn không có cạnh lên thì kiểm tra dây/nút thay vì đảo logic tiếp.

## Dùng lại mã vận đơn sau khi nhận hoàn tất — 2026-12-02

- `Store.register` và `Store.admin_create` cho đăng ký lại mã nếu đơn trước `done` và không còn liên kết ngăn. Mã còn waiting/deposit/stored/pickup/needs_review/cancelled vẫn bị chặn. Kiểm tra trong transaction chung cho RAM, SQLite và Firestore; không thay schema.
- Lượt mới có UID/căn hộ/ngày tạo mới và status waiting; nhật ký ghi đăng ký lại, các event/receipt cũ được giữ. Ticket cũ chỉ trả receipt cũ, không hoàn tất lượt mới. Frontend cập nhật lời nhắc. Không thay `.env`, GPIO hoặc dữ liệu Firebase thật.
- File: `gateway/store.py`, `dist/app.js`, `tests/test_tracking_reuse.py`. Test reuse/RAM/SQLite/concurrency/receipt/Admin CRUD/API: **32 passed, 1 warning**, exit 0 ngoài sandbox; JavaScript syntax đạt. Firebase/GPIO/camera giả, không ghi cloud thật. Dùng lại mã thay bản ghi đơn hiện hành; lượt cũ vẫn có nhật ký/receipt, không có bản ghi order riêng theo mỗi lượt.

## Đồng nhất nút Quét QR trên web và nút phần cứng — 2026-12-02

- Nút `scan-native` trên web trước đây vẫn gọi scanner legacy chỉ hiện spinner. Đã chuyển sang `/api/station/scan-mode` để cấp generation và chạy cùng `handleStationInput` có hình trực tiếp/tự mở ngăn như nút GPIO. Route cũ `/station/scan` giữ cho tương thích. Chọn mode qua web không phát thêm event, không tạo hai lượt quét.
- Thêm `PiHardware.button_status()` vào diagnostics và hiển thị QR/Face đang nhấn/nhả, armed/chưa sẵn sàng. Không thay đổi pull-up/debounce/arming/pin. Runtime chỉ đọc: gateway PID 11399 đang production/legacy, GPIO25=0 và GPIO26=1; GET route scan-mode mới trả404 trước restart, chứng minh backend chưa nạp route mới. Chưa nhấn nút hoặc tác động servo/camera trong chẩn đoán.
- Test hồi quy nút/automatic/live preview/frontend/pickup/preview: **68 passed, 1 warning**, exit 0, thiết bị/cloud giả. JS syntax đạt; đã thực thi hai handler JS thực với API/DOM/frame giả: nút web gọi unified workflow, frame hiện rồi bị xóa đúng lúc. Không ghi nhận browser E2E hoặc hình webcam thật. Cần restart gateway khi không còn giao dịch và hard refresh, kiểm tra dây GPIO25 nếu nhả vẫn thấp.

## Hình trực tiếp trong màn QR/Face — 2026-12-02

- Thêm `ScanPreview` giữ một JPEG tạm trong RAM từ callback QR/Face đang đọc camera; không mở thêm VideoCapture. Web tự hiện hình và trạng thái kết nối/quét/nhận diện, đọc cache theo sequence qua API local-only. Kết thúc/lỗi/hủy xóa ảnh, sequence cũ không ghi đè hoặc xóa lượt mới. Không lưu ảnh lên đĩa/Firebase.
- File: `ai/camera/capture.py`, `ai/ocr/qr.py`, `ai/face/local.py`, `backend/app/domain/locker.py`, `gateway/server.py`, `dist/app.js`, `tests/test_scan_live_preview.py`. Nhóm hồi quy live preview/automatic/QR/enrollment/preview/nút/frontend: **63 passed, 1 warning**, exit 0, thiết bị/cloud giả; JavaScript syntax V8 đạt. Chưa mở camera/GPIO/Firebase thật hoặc thử browser E2E.

## Nút QR/Face tự quét và mở ngăn — 2026-12-02

- QR tự đọc mã rồi bắt đầu gửi qua `/api/station/deposit-qr`; Face tự nhận diện trong tập UID có đơn stored đang liên kết ngăn, mở các ngăn cùng UID qua `/api/station/pickup-face`. Không cần nhập mã hoặc bấm mở sau khi nhấn nút. Web phải mở ở trang Trạm giao nhận và tab đang hiển thị; đóng cửa vẫn cần xác nhận an toàn từng ngăn.
- Nhận diện yêu cầu ba mẫu liên tiếp khớp duy nhất một UID; mặt lạ/nhiều mặt/nhiều UID cùng đạt ngưỡng không mở. API chỉ loopback + đúng sequence nút; đổi nút hủy generation cũ. Web tiếp tục polling nút khi đang quét, chạy yêu cầu mới nhất sau khi camera cũ nhả. LCD Face đổi thành NHIN VAO CAMERA. Không đổi pin/góc/ngưỡng/.env/schema.
- File chính: `ai/face/local.py`, `backend/app/domain/locker.py`, `gateway/server.py`, `dist/app.js`, `tests/test_automatic_buttons.py`, `tests/test_station_buttons.py`. Python và JS syntax đạt; nhóm hồi quy automatic/nút/nhận nhiều đơn/frontend/enrollment/QR/preview: **75 passed, 1 warning**, exit 0, chạy ngoài sandbox. Test kiểm chứng ba mẫu duy nhất, mặt mơ hồ/mặt lạ, hủy/nhả camera, API không cần code, sequence và origin, QR tự mở. Không chạy camera/GPIO/Firebase thật hoặc browser E2E. Cần restart gateway và hard refresh tab trạm để nạp luồng mới.

## Nút Reset DEV cho trạng thái tủ — 2026-12-02

- Thêm nút Admin **Reset DEV** trong các trang dashboard; API chỉ máy trạm loopback, cờ `[dev].reset_enabled`, xác nhận đã lấy hết hàng khỏi bốn ngăn và gõ `RESET`. Đơn `deposit/pickup/stored` còn liên kết ngăn về `waiting`, giải phóng liên kết/ticket và trạng thái RAM/nút. Giữ tài khoản, mẫu mặt, lịch sử, receipt, command journal; không gọi GPIO/servo.
- Cờ DEV đang bật trong `config/lockerhub.toml` theo yêu cầu, không đổi mode/góc/pin/.env. Dev xong đặt `reset_enabled = false` hoặc xóa section `[dev]`, restart gateway để khóa API và ẩn nút. Mỗi đơn là một transaction; lỗi giữa lượt cần tải lại vì có thể đã reset một phần. Không tự sửa dữ liệu liên kết mâu thuẫn. Cửa và kiện phải do người vận hành kiểm tra trước.
- File chính: `gateway/settings.py`, `gateway/server.py`, `gateway/store.py`, `backend/app/domain/locker.py`, `dist/app.js`, `config/lockerhub.toml`, `tests/test_dev_reset.py`. Test reset DEV/frontend/nút/nhận nhiều ngăn ngoài sandbox: **50 passed, 1 warning**, exit 0, dùng RAM/SQLite tạm và GPIO/Firebase giả. Biên dịch cú pháp JS bằng V8 đạt (không chạy module/UI). Chưa gọi reset Firebase thật, điều khiển tủ hoặc chạy browser E2E. Batch ban đầu trong sandbox treo ở TestClient, đã dùng timeout bảo vệ.

## Script cấp tài khoản test — 2026-12-02

- Mở rộng theo yêu cầu: `--role user|resident|admin`, mặc định user ánh xạ resident; admin có apt rỗng, khách hàng bắt buộc căn hộ. Cấp quyền qua Firebase Admin SDK bình thường. Test sau mở rộng **6 passed**, exit 0, hoàn toàn mock; chưa tạo tài khoản cloud thật.

- Thêm `tools/create_test_account.py`: nhận email/căn hộ/tên qua CLI, nhập mật khẩu kín hai lần, tạo Firebase Auth user và claims resident/locker/apt bằng Admin SDK hiện có. Email đã tồn tại không bị sửa; gán claims lỗi sẽ thu hồi user vừa tạo. Không thêm đường đăng nhập đặc biệt hoặc lưu mật khẩu trong code.
- Test `tests/test_test_account_script.py`: **2 passed**, exit 0, Firebase hoàn toàn mock; CLI `--help` đạt. Chưa chạy script tạo user Firebase thật. Xóa script không xóa Auth user hoặc dữ liệu test liên quan; dọn user qua Firebase Console sau khi đối soát đơn/ngăn.

## Một lần quét mặt mở các ngăn cùng người nhận — 2026-12-02

- API nhận hàng dùng một mã đơn làm mốc xác thực mặt, sau đó mở lần lượt các ngăn chứa đơn `stored` của cùng UID. Các cửa được giữ mở trong cùng lượt; web liệt kê số ngăn và hướng dẫn đóng từng ngăn, mỗi ticket chỉ hoàn tất khi cảm biến xác nhận trống. Người khác cùng căn hộ không được gộp.
- `gateway/store.py` kiểm tra UID và tập ticket được phép trong transaction; `LockerService` giữ business lock trong lượt mở nhiều ngăn. Mỗi ngăn vẫn có ticket/receipt/command journal riêng; nếu mở lỗi giữa chừng, dừng mở thêm và trả đủ ticket đã giữ để phục hồi. Queue lưu trong sessionStorage. Không đổi schema Firestore, `.env`, pin, góc hoặc ngưỡng.
- File: `backend/app/domain/locker.py`, `gateway/store.py`, `gateway/server.py`, `dist/app.js`, `dist/index.html`, `tests/test_pickup_all.py`. Test mới **16 passed, 1 warning**, exit 0, kiểm tra RAM/SQLite, API không tin UID client, sai mặt, lỗi mở một phần, kiện còn, restart và chặn lượt khác. Nhóm hồi quy hẹp trước đó **37 passed**. Toàn suite **217 passed, 9 failed, 1 warning**, exit 1: chín lỗi cũ gồm góc cấu hình 135° so với test 140°, copy LCD idle, mock Button và QR cancelled. `git diff --check` đạt. Chưa chạy GPIO, camera, Firebase thật hoặc browser E2E. Gateway cần restart khi không có giao dịch rồi hard refresh để nạp luồng mới.

## Không khóa web khi pickup quên lấy kiện — 2026-11-25

- Lệnh **Hoàn tất & đóng cửa** hoặc **Mở lại ngăn** có timeout frontend 20 giây. Nếu mất kết nối/chưa rõ kết quả, modal không xoay vô hạn mà hiện **Kiểm tra lại trạng thái**; polling trạng thái dùng timeout 5 giây và ticket vẫn nằm trong `sessionStorage`.
- Trạng thái chưa rõ không cho gửi lại lệnh mở/đóng. Chỉ khi backend xác nhận `error` vì kiện còn trong ngăn mới hiện **Mở lại ngăn**; `opened` trở về bước xác nhận đóng, `completed` kết thúc bình thường. Không đổi domain state, API, GPIO, góc servo, cảm biến, `.env` hoặc dữ liệu production.
- File chính: `dist/app.js`, `dist/index.html`, `tests/test_frontend_design.py`. Test hẹp frontend/nút trạm + pickup còn kiện/mở lại + lỗi cảm biến + không auto-close pickup: **29 passed, 1 warning**, exit 0. Hardware/servo/camera/Firestore đều giả lập; chưa chạy browser E2E hoặc tủ thật.

## Tạo tài khoản cư dân từ web Admin — 2026-11-25

- Dashboard production thêm **Tạo tài khoản**: Admin tại máy trạm nhập họ tên, email, căn hộ và mật khẩu tạm; gateway tạo Firebase Auth user và tự gán claims `resident` cho đúng locker. Client không chọn role/UID và response không chứa mật khẩu.
- API mới `POST /api/admin/accounts` bị chặn ngoài production, ngoài loopback và với resident. Nếu gán claims lỗi, gateway xóa user vừa tạo theo best effort; email đã tồn tại không bị sửa quyền. Không đổi Firestore schema, GPIO, góc, ngưỡng hoặc `.env`.
- File chính: `gateway/server.py`, `dist/app.js`, `tests/test_admin_accounts.py`; hướng dẫn và kiến trúc đã cập nhật. Test API mới ngoài sandbox: **4 passed, 1 warning**; test frontend tĩnh: **6 passed**; Python compile và collection đều đạt. Toàn suite: **200 passed, 9 failed, 1 warning**. Chín lỗi là nợ hiện có của nhánh: runtime đọc góc đóng 130° trong khi test chốt 140°, copy LCD idle cũ, mock QR chưa nhận cancel guard và mock gpiozero chưa hỗ trợ Button. Firebase thật/GPIO/camera không được dùng trong test.

## Copy xác nhận đóng cửa theo Gửi/Nhận — 2026-11-25

- Frontend dùng chung `closeConfirmationPrompt(active.phase)` cho modal ban đầu và polling: Gửi hàng ghi “Đặt kiện xong…”, Nhận hàng ghi “Lấy kiện xong…”, cả hai nhắc xác nhận an toàn trước nút hoàn tất.
- Chỉ đổi nội dung UI và cache-bust `dist/app.js`; không đổi API, sensor, servo hoặc nghiệp vụ đóng cửa.
- Test tĩnh frontend và regression nút → **24 passed**, exit 0; không chạy GPIO/camera/Firebase thật.

## Chặn sự kiện QR ma lúc khởi động — 2026-11-25

- `PiHardware` xóa mọi edge nút phát sinh trong lúc pigpio/gpiozero khởi tạo và chỉ arm input sau tối thiểu 0,5 giây khi cả QR/Face đều đã nhả. Nút bị giữ thấp/thường đóng không tự mở QR; phải nhả rồi nhấn mới.
- Không đổi BCM25/26, pull-up, debounce 150 ms, API hoặc workflow. Test mới dùng đối tượng nút giả, không đọc GPIO thật.
- Test hẹp nút/startup/LCD/frontend → **25 passed**, exit 0; không mở GPIO, camera, LCD hoặc Firebase thật.

## QR/Face độc quyền, nút mới hủy luồng cũ — 2026-11-25

- Chỉ một mode nút hoạt động. Nhấn nút khác đổi mode/sequence ngay; QR và LocalFaces nhận cancel guard, kiểm tra trong vòng camera và giải phóng webcam ở `finally`. `ScanCancelled` không hiển thị lỗi xác minh nên không ghi đè LCD mode mới.
- Nhấn lặp cùng mode vẫn được gộp. Quét thành công kết thúc mode ngay; LCD giữ `QUET MA DON / THANH CONG` hoặc thông báo Face thành công theo timeout cấu hình rồi về trạng thái nghỉ nếu không có hành động khác. Scan không thành công vẫn có timeout hữu hạn để nhả camera.
- Pre-reservation có thể bị mode mới đè; sau khi Store đã reserve ngăn thì transaction cửa được bảo vệ và nút không đè. Manual web workflow không có button generation vẫn tương thích.
- Cache-bust frontend `20261125-scan-preemption`. Test hẹp nút/state/cancel QR/cancel Face/LCD/frontend với camera giả → **26 passed**, exit 0. Không chạy GPIO, camera, LCD hoặc Firebase thật.

## Cửa sổ nút và reset Face — 2026-11-25

- Scan QR/Face có timeout hữu hạn; frontend ghi nhận timeout ngay cả khi request Face đang chạy để không mắc kẹt ở Face. Hành vi thành công/hủy chéo hiện theo mục mới phía trên.
- Frontend ghi nhận timeout ngay cả khi request Face đang chạy; nếu request thất bại sau mốc timeout, `finally` đưa phase về gửi hàng và yêu cầu nhấn lại thay vì mắc kẹt ở Face. Timer/toast dùng đúng giá trị cấu hình, không hard-code 30.
- Store reserve một ngăn sẽ chuyển sang transaction riêng, tránh trạng thái nghỉ ghi đè hướng dẫn cửa đang mở/đang giao nhận.
- Test lịch sử tại thời điểm sửa reset Face: **23 passed**, dùng IO giả.

## Worker ưu tiên cho nút phần cứng — 2026-11-25

- Tách đọc nút khỏi monitor cảm biến thành worker `locker-station-buttons` khoảng 50 ms. Khi telemetry đang đo HC-SR04 và giữ business lock, nút dùng metadata ngăn cache để cập nhật LCD/sự kiện ngay; transaction thật vẫn có ưu tiên và làm sự kiện nút chờ thử lại.
- Thêm lock riêng cho trạng thái nút và ghi LCD, tránh web/timeout/transaction ghi chồng. Frontend đọc `/api/station/input` mỗi 250 ms riêng khỏi diagnostics 1 giây; không tăng tần suất đọc GPIO cảm biến.
- Các lần nhấn lặp cùng nút trong một cửa sổ 30 giây được gộp thành một yêu cầu, tránh bốn lần nhấn cũ làm web tự quét lại nhiều lượt.
- Cache-bust `dist/app.js` để trình duyệt nhận polling mới. Không đổi pin, debounce 150 ms, timeout 30 giây, API contract, servo, sensor threshold hoặc database.
- Test hẹp thực chạy: nhóm worker ưu tiên/nút/LCD/frontend/QR giả → **22 passed**, exit 0. Một batch có `tests/test_hardware_station.py` bị dừng exit 130 sau khi treo ở `TestClient` sandbox; không ghi PASS nhóm đó. Không mở GPIO, camera, LCD hoặc Firebase thật.
- Vị trí sửa nội dung LCD đã ghi trong `HUONG_DAN_CHAY_HE_THONG.md`: nghiệp vụ ở `backend/app/domain/locker.py`, startup ở `hardware/controllers/gpio.py`, driver format 16 ký tự ở `hardware/controllers/lcd.py`.

## Timeout cho hai nút QR / khuôn mặt — 2026-11-25

- Thêm `STATION_BUTTON_TIMEOUT_SECONDS`, mặc định 30 giây và chỉ nhận 5–300 giây. Khi hết hạn mà chưa bắt đầu thao tác, domain xóa sự kiện nút và LCD hiện `TU DANG NGHI / NHAN NUT DE QUET`.
- Bộ quét QR dùng cùng timeout thay cho 15 giây hard-code; không đọc được mã thì giải phóng camera và yêu cầu nhấn lại nút QR. Giao diện Face tự rời chế độ nhận nếu hết cửa sổ mà người dùng chưa bắt đầu xác minh. Khi workflow giao nhận bắt đầu, deadline nút được hủy để không ghi đè thông báo giao dịch.
- Nội dung LCD khi timeout được đổi thành `TU DANG NGHI / NHAN NUT DE QUET`; test nút và LCD chạy lại → **11 passed**, exit 0, dùng phần cứng giả.
- Sau khi decoder trả QR hợp lệ, route báo domain để kết thúc mode QR và LCD hiện `QUET MA DON / THANH CONG`. Bước này không giữ ngăn, ghi DB hoặc mở servo; workflow vẫn phải xác thực mã đơn riêng.
- Test sau cập nhật thông báo QR: nhóm nút/LCD và QR scanner giả → **15 passed**, exit 0. Không mở camera, GPIO, LCD hoặc Firebase thật.
- Không sửa `.env`, chân GPIO, servo, ngưỡng cảm biến, mode hoặc schema. `.env.example` có biến mẫu; sửa `.env` thật cần restart gateway.
- Test thực chạy: compile Python đạt; nhóm timeout/nút/LCD/frontend và QR scanner giả → **17 passed**, exit 0. Một batch rộng trước đó có **21 passed, 2 failed**: một test phụ thuộc `.env` đã được sửa, còn test preview mở socket bị sandbox chặn; chạy lại nhóm liên quan đạt 17/17. Không mở camera/GPIO/LCD/Firebase thật.
- File: `gateway/settings.py`, `backend/app/domain/locker.py`, `ai/ocr/qr.py`, `dist/app.js`, `dist/index.html`, `.env.example`, `tests/test_station_buttons.py`, `docs/ARCHITECTURE.md`, `HUONG_DAN_CHAY_HE_THONG.md`.

## Hai nút phần cứng chọn QR / khuôn mặt — 2026-11-25

- Thêm hai input nút tùy chọn do `PiHardware` sở hữu, dùng pull-up nội và chống dội 150 ms. `QR_BUTTON_PIN`/`FACE_BUTTON_PIN` mặc định để trống nên không chiếm GPIO khi chưa đối chiếu tủ thật; phải cấu hình đủ cặp, khác nhau và không trùng servo, HC-SR04, cảm biến vùng cửa hoặc BCM2/3 I2C.
- Lúc rảnh LCD hiện `TU SAN SANG / CHUA CO THAO TAC`, camera/QR/Face không chạy. Nút QR phát sự kiện một lần qua API local để giao diện gọi bộ quét QR hiện có. Nút Face chuyển sang luồng nhận và yêu cầu mã vận đơn trước khi xác minh mặt; không quét vô danh. Nếu giao dịch đang chạy, LCD báo hoàn tất lượt hiện tại và không đổi chế độ.
- Nhấn nút không mở servo, không giữ ngăn và không ghi database. Sự kiện chờ nếu controller đang giữ lock, tránh mất lần nhấn trong lúc lấy mẫu ngắn. Giao diện web tại Pi phải đang mở để nhận sự kiện. BCM25/26 chỉ được ghi trong hướng dẫn như chân ứng viên; `.env.example` không tự gán chân.
- File: `gateway/settings.py`, `hardware/controllers/gpio.py`, `backend/app/domain/locker.py`, `gateway/server.py`, `dist/app.js`, `dist/index.html`, `.env.example`, `tests/test_station_buttons.py`, `docs/ARCHITECTURE.md`, `HUONG_DAN_CHAY_HE_THONG.md`.
- Kiểm tra thực chạy: compile Python đạt; `tests/test_station_buttons.py tests/test_lcd_display.py tests/test_frontend_design.py` → **13 passed**, exit 0. Toàn suite `timeout 180 .venv/bin/python -m pytest -q tests` không hoàn tất và không có summary do hiện tượng `TestClient` treo trong sandbox, nên không ghi PASS toàn suite. Tất cả test đạt dùng hardware/LCD/camera/AI giả; chưa đấu nút, đọc GPIO, mở webcam, điều khiển servo hoặc kết nối Firebase thật.
- Rủi ro/việc còn lại: kiểm tra trực tiếp chân còn trống, đo mức điện và đấu từng nút GPIO↔GND trước khi điền `.env`; restart gateway có operator tại tủ; xác nhận LCD và trình duyệt phản ứng đúng. Không chạy test phần cứng tự động.

## Tích hợp LCD1602 I2C — 2026-11-25

- Thêm driver PCF8574/RPLCD tùy chọn cho PiHardware, địa chỉ mặc định `0x27` và dependency `RPLCD`/`smbus2`. Hiển thị nhắc rút tay/cách xa cửa, mở ngăn, lỗi cảm biến/vật cản, cần lấy kiện và kết quả giao nhận; nội dung ASCII, không khẳng định cửa đã khóa.
- Theo chân mặc định trong `.env.example`, SDA=BCM2/chân vật lý 3, SCL=BCM3/chân vật lý 5; GND chân 6. Nếu BCM2/3 bị dùng trong cấu hình GPIO, LCD được bỏ qua và có log lỗi. Thiếu LCD/lỗi I2C không chặn giao dịch. Không đọc hoặc sửa `.env`, không đổi chân servo/cảm biến.
- Hướng dẫn đấu nguồn an toàn và bật I2C tại `HUONG_DAN_CHAY_HE_THONG.md`; dùng level shifter I2C hai chiều khi LCD cấp 5V. Kiểm tra phần cứng thật sau khi người dùng nối: `i2cdetect -y 1` thấy địa chỉ `0x27`; gọi driver RPLCD ghi `LCD OK / I2C 0x27` thành công. Người dùng hiện báo thấy các ô đen, chưa xác nhận chữ đọc được; gateway restart chưa rõ. Cần chỉnh biến trở tương phản và, nếu vẫn chỉ có ô đen, kiểm tra lại khởi tạo controller/backpack.
- Test thực chạy: `tests/test_gateway.py`, `tests/test_hardware_station.py`, `tests/test_lcd_display.py` → **53 passed, 1 warning** (Starlette/httpx deprecation). Có đặt `SERVO_CLOSED_ANGLE=140` riêng cho tiến trình test vì test cũ hard-code góc này còn `.env` cục bộ dùng góc khác; không sửa `.env`. Test tự động dùng GPIO/LCD giả; không kết nối Firebase hay camera. Ngoài ra đã quét I2C và ghi thử lên LCD thật; không điều khiển servo hoặc đọc GPIO thật. Đã cài `RPLCD 1.4.0` và `smbus2 0.6.1` trong venv.
- Cập nhật thông báo: sau lệnh mở thành công, LCD nhắc rút tay khỏi cửa; cảnh báo rút tay/cách xa cửa được hiển thị ngay trước mỗi lệnh đóng, gồm cả điều khiển Admin. Kết quả gửi/nhận được giữ khoảng 10 giây rồi chuyển về `TU SAN SANG / CHUA CO THAO TAC`. Không thêm thời gian chờ trước khi đóng và không thay đổi kiểm tra cảm biến/an toàn.
- Kiểm tra lại sau cập nhật: `SERVO_CLOSED_ANGLE=140 .venv/bin/python -m pytest -q tests/test_gateway.py tests/test_hardware_station.py tests/test_lcd_display.py` → **54 passed, 1 warning** (Starlette/httpx deprecation), exit 0. Phần cứng được mô phỏng/mock; không khởi động production/hardware, không điều khiển servo thật, không dùng camera hoặc Firestore.
- File: `hardware/controllers/lcd.py`, `hardware/controllers/gpio.py`, `backend/app/domain/locker.py`, `gateway/settings.py`, `gateway/requirements-pi.txt`, `.env.example`, `tests/test_lcd_display.py`, `tests/test_gateway.py`, `tests/test_hardware_station.py`, `docs/ARCHITECTURE.md`, `HUONG_DAN_CHAY_HE_THONG.md`. Rủi ro còn lại: chưa thấy chữ rõ; chỉnh nhẹ biến trở tương phản khi đang cấp nguồn. Nếu vẫn chỉ hiện ô đen sau khi chỉnh và restart gateway an toàn, cần ảnh mặt trước/backpack để xác định ánh xạ module.

## Pickup retry và cập nhật trạng thái Admin — 2026-11-25

- Khi pickup còn kiện, số đo ngoài dải trống 10–13 cm nhưng đạt ngưỡng hiện hữu được phân loại `occupied`; Admin hiển thị đúng trạng thái trong lượt pickup thay vì lỗi cảm biến chung. Sau khi lấy kiện, số đo thuộc dải 10–13 cm mới xác nhận ngăn trống.
- `/api/admin/lockers/live` vẫn dùng telemetry cache, poll khoảng mỗi giây. Endpoint kèm metadata ngăn đã cache; khi ngăn bắt đầu/kết thúc lượt, trình duyệt làm mới `/api/state` ngay thay vì đợi poll nền 15 giây. Không tăng tần suất đọc GPIO hoặc truy vấn Firestore định kỳ.
- Thêm cache-busting cho `dist/app.js` để sau khi gateway phục vụ HTML mới, trình duyệt không tái sử dụng bundle cũ. Sau khi cập nhật code Python cần khởi động lại đúng gateway; hard refresh trình duyệt lần đầu. Không dừng service hay thao tác tủ production trong phiên này.
- Test thực chạy: 6 mục test hồi quy/API và `tests/test_frontend_design.py` → **9 passed, 1 warning** (Starlette/httpx deprecation); `git diff --check` đạt. Dùng hardware giả và SQLite tạm; không chạy GPIO, Firestore, camera hay browser E2E thật.
- File: `backend/app/domain/locker.py`, `dist/app.js`, `dist/index.html`, `tests/test_sqlite_v2.py`, `tests/test_frontend_design.py`, `docs/ARCHITECTURE.md`. Rủi ro còn lại: cadence khoảng một giây không phải WebSocket tức thời; cảm biến thật vẫn cần được quan sát/đối chiếu tại tủ.

## Hiện tại

- Mục tiêu: chuyển dần từ gateway hiện tại sang LockerHub V2 theo master spec, không giả định đã nghiệm thu production.
- Repo chưa có commit hoặc GitHub remote tại lần khảo sát này; không có CI GitHub hiện hữu.
- `docs/TASKS.md` là danh sách migration và tiêu chí nghiệm thu. File này ghi trạng thái bàn giao ngắn, không lặp toàn bộ roadmap.

## Ngưỡng ngăn trống, Admin realtime và chạy foreground — 2026-11-25

- Ngăn được kỳ vọng trống chỉ được xác nhận `empty` khi HC-SR04 đo từ 10 đến 13 cm (bao gồm hai đầu). Số đo nhỏ hơn/lớn hơn hoặc không hợp lệ trả `unknown`, nên UI Admin hiện **Cần kiểm tra** thay vì gán nhầm trống/có hàng. Với ngăn có đơn, giữ logic hiện diện kiện hiện tại; khi ngăn được giải phóng sau pickup, 10–13 cm xác nhận đã trống. Mô phỏng cũng phát khoảng trống giữa dải để flow demo khớp.
- Dashboard Admin tiếp tục dùng `/api/admin/lockers/live` với telemetry cache mỗi giây; nhãn theo live sensor dùng cùng occupancy classification. Không thêm GPIO đọc đồng bộ vào GET state.
- README và hướng dẫn vận hành ưu tiên chạy uvicorn foreground để lấy code mới nhất sau mỗi lần khởi động, xem log trong terminal, Ctrl+C để dừng; service systemd chỉ là lựa chọn riêng. Không tự dừng service trên thiết bị thật trong phiên này.
- Test thực chạy: `tests/test_gateway.py` → 27 passed; nhóm telemetry/clearance hardware station → 11 passed, 12 deselected; frontend/admin runtime config → 12 passed, 1 deselected. Mỗi lệnh có 1 cảnh báo Starlette/httpx. Tất cả IO hardware/cloud là giả lập; không đo cảm biến thật hoặc điều khiển servo.
- Một lần chạy batch rộng hơn trước khi sửa các test mới có lỗi contract test hard-code góc 140° trong khi runtime config hiện khác, cùng một assertion occupancy cũ đã được cập nhật theo dải mới. Không sửa `.env` hoặc góc servo; chưa chạy lại toàn suite.
- Rủi ro: dải 10–13 cm là ngưỡng theo yêu cầu người dùng, chưa đo/hiệu chuẩn độc lập cả bốn ngăn; cần xác nhận số đo thực tế trước khi dùng làm điều kiện cấp ngăn. Muốn nhận code mới, cần khởi động lại đúng gateway foreground và không để service cũ chiếm GPIO/cổng.

## Sửa luồng nhận hàng và trạng thái Admin production — 2026-11-25

- Dashboard Admin không còn tự kích hoạt một vòng đọc bốn HC-SR04 trong `GET /api/state`; route dùng telemetry do monitor cập nhật khoảng mỗi giây. Thẻ ngăn cập nhật trực tiếp nhãn **Sẵn sàng / Có kiện / Cần kiểm tra / Chờ cảm biến** theo `/api/admin/lockers/live`, thay vì giữ nhãn từ lần tải dữ liệu 15 giây. Nút mở/đóng Admin hiện ngay khi profile bật `admin_manual_control`, vẫn gọi Hardware Controller và không ghi Store/database.
- Sửa kịch bản nhận/gửi bị giữ: lần đóng thất bại vẫn giữ nguyên command ID để chặn replay. Sau khi người dùng chủ động **Mở lại ngăn**, service tăng số lần thử và tạo command ID mới cho đúng một lần mở/đóng kế tiếp. UI buộc mở lại/xử lý kiện trước khi cho đóng lần nữa, tránh vòng lặp thông báo “Lệnh đã được gửi trước đó”. Không đổi trạng thái đơn/ngăn cho tới khi ba lần đo cảm biến đều đạt.
- File chính: `backend/app/domain/locker.py`, `dist/app.js`, `tests/test_gateway.py`, `tests/test_sqlite_v2.py`. Không đổi pin, góc 0°/140°, tốc độ 70%, ngưỡng, mode, Firebase schema hoặc dữ liệu production.
- Test hồi quy hẹp: **4 passed, 1 warning** — gồm cache telemetry, giữ chống replay nếu chưa mở lại, và SQLite `đóng lỗi → mở lại → lấy kiện → đóng thành công`. Test frontend tĩnh: **4 passed**. Tất cả dùng hardware/store giả hoặc SQLite tạm; chưa chạy GPIO, webcam, Firebase hay browser E2E thật. `node --check` không chạy vì Pi chưa cài Node.js.
- Bộ test API dùng `TestClient` vẫn treo trong sandbox như đã ghi nhận trước đây. Chạy toàn suite bên ngoài sandbox hoàn tất: **162 passed, 9 failed, 1 warning**. Cả 9 lỗi là contract cấu hình có sẵn: runtime production hiện đọc `closed_angle=130°` trong khi test/yêu cầu đã chốt 140°; các test recovery/cache mới đều đạt. Không tự sửa `.env` hoặc góc tủ trong task này. Cần đối chiếu cửa thật rồi thống nhất lại `SERVO_CLOSED_ANGLE`, restart `lockerhub.service`, hard refresh trình duyệt và nghiệm thu có người đứng tại tủ; góc hiển thị vẫn chỉ là lệnh cuối, không phải phản hồi khóa cửa.

## Thiết kế lại giao diện web dễ đọc — 2026-11-25

- Thêm `dist/design.css` làm lớp thiết kế mới sau stylesheet cũ: cỡ chữ nền 16px, nhãn thường 14–15px, metadata tối thiểu 12px; tăng tương phản, khoảng cách, kích thước nút và trạng thái focus. Sidebar, dashboard, bảng đơn, trang trạm, modal và breakpoint 320–1440px được chỉnh đồng bộ mà không đổi API.
- `dist/app.js` rút gọn tiêu đề/banner/nội dung lặp; trang Admin ưu tiên bốn chỉ số, trạng thái bốn ngăn, điều khiển mở/đóng và hoạt động gần nhất. Thao tác phục hồi dài chỉ hiện ở trang **Quản lý ngăn tủ**, không chen vào Tổng quan. Trang trạm chỉ giữ camera, chọn Gửi/Nhận và mã vận đơn; bỏ các khối quảng cáo/lặp hướng dẫn.
- Không đổi mode, `.env`, pin, góc, ngưỡng, Firebase schema, RBAC hoặc đường gọi Hardware Controller. `config/lockerhub.toml` được quan sát đang ở `hardware`; QA dùng một bản TOML tạm ở `/tmp` ép `demo`, sau đó đã dừng và xóa.
- Test tĩnh mới `tests/test_frontend_design.py`: kiểm tra design layer được nạp sau CSS cũ, font tối thiểu và copy chính đã rút gọn → **3 passed**. Toàn suite `.venv/bin/python -m pytest -q tests` → **168 passed, 1 warning** Starlette/httpx, exit 0; GPIO/camera/Firebase đều giả lập.
- Firefox headless tải/render gateway demo tạm thành công ở 1440×1000; server ghi nhận `index`, CSS/JS/config và diagnostics đều HTTP 200. Ảnh đã được xem trực tiếp để kiểm tra bố cục trang trạm. Chromium CDP vẫn timeout tại `Page.navigate`; Firefox BiDi không mở endpoint, nên chưa ghi PASS tương tác Admin/mobile E2E tự động. `tests/browser_smoke.py` đã thêm contract font 16px, nav 14px, nút servo 42px và overflow 320/390/768/1440px cho lần chạy browser tiếp theo.

## File chọn mode và điều khiển thủ công Admin — 2026-11-25

- Thêm `config/lockerhub.toml` làm nơi chọn duy nhất `active_mode = "demo" | "hardware" | "production"`; file không chứa bí mật. Profile đang để `production` để giữ nguyên mode vận hành trước thay đổi. `.env` tiếp tục giữ credential, pin và hiệu chuẩn. `gateway/settings.py` kiểm tra profile không thể trỏ demo vào GPIO hoặc hardware/production vào simulator.
- Dashboard Admin ở **Tổng quan** và **Quản lý ngăn tủ** đọc telemetry cached mỗi giây qua `GET /api/admin/lockers/live`: đủ bốn số đo siêu âm, góc và trạng thái lệnh servo cuối. Trạng thái này không được mô tả là phản hồi cửa/khóa cơ khí.
- Thêm `POST /api/admin/lockers/manual` cho Admin tại máy trạm mở/đóng từng ngăn ở cả ba mode. Service gọi trực tiếp Hardware Controller dưới lock, bỏ qua điều kiện đơn/kiện và cố ý không gọi Store, command journal, event hoặc receipt. Response trả `databaseWritten=false`; UI ghi rõ “không ghi database”. Legacy `/api/station/servo-test` vẫn giữ điều kiện cũ để không đổi API đang chạy.
- File chính: `config/lockerhub.toml`, `gateway/settings.py`, `gateway/server.py`, `backend/app/domain/locker.py`, `dist/app.js`, `dist/style.css`, `tests/test_runtime_config_admin_control.py`; tài liệu chạy/kiến trúc/README đã cập nhật.
- Test hẹp: **9 passed**. Toàn suite: `.venv/bin/python -m pytest -q tests` → **165 passed, 1 warning** Starlette/httpx, exit 0. Test dùng `SimulatedHardware`, MemoryStore/Firebase token giả; không chạy GPIO, camera hoặc Firebase thật. Test chứng minh lệnh Admin hoạt động khi ngăn có kiện nhưng state Store trước/sau không đổi, đồng thời resident/khách/nguồn không phải máy trạm bị từ chối.
- Browser smoke trên gateway demo riêng không hoàn tất: Chromium CDP timeout tại `Page.navigate`; `--dump-dom` cũng timeout. Không ghi PASS E2E/responsive tự động cho giao diện mới. Không phát lệnh servo thật. Khi nghiệm thu phải đăng nhập Admin ngay trên Pi, quan sát đúng từng cửa và nhớ HC-SR04 không phải interlock chống kẹt.

## Phục hồi ngăn và kiểm tra production — 2026-11-12

- Người dùng muốn xử lý cả ngăn còn đơn hoặc có kiện bị kẹt. Đã thêm nút Admin trên từng ngăn: chỉ máy trạm loopback và Admin được gọi API; trước lệnh đóng phải xác nhận ngăn đã lấy hết kiện, vùng cửa trống và nhập lý do. Service đối chiếu mã/phiên bản, mốc servo đã xác minh, ghi command ID chống lặp, gửi lệnh đóng rồi mới cập nhật đơn/ngăn. Không phát lệnh đóng đồng loạt; ACK vẫn là `CLOSED_UNVERIFIED`.
- Đơn `stored` hoặc `pickup` được giải phóng chuyển `needs_review`, không tự ghi đã nhận. Admin xác minh kết quả riêng để chuyển `done` hoặc `cancelled`, kèm lý do/audit. Đơn `deposit` đang treo về `waiting`. Nếu lỗi lệnh/ghi DB, dữ liệu còn liên kết để kiểm tra. Các slot có cảm biến lệch vẫn hiện **Cần kiểm tra** và không được tự cấp phát.
- Firestore legacy có command journal mới ở `lockers/{locker}/hardware_commands`; SQLite giữ command journal/audit/outbox. Không đổi `.env`, GPIO, ngưỡng hoặc dữ liệu thật. UI hiển thị đúng loại DB đang chọn; preflight không còn báo nhầm auto-close thật.
- Tiền kiểm chỉ đọc thực chạy: `.venv/bin/python tools/check_system.py --mode production --connect --firebase` → exit 0. Dependencies, cấu trúc credential và project Firebase, camera node, một mẫu mặt, pigpiod v79, bốn slot Firestore đều đạt; `0` lượt giữ lúc đo. Lệnh không mở camera/servo và không ghi Firebase. `lockerhub.service` là `inactive`, cổng 8000 không lắng nghe lúc kiểm tra.
- Test phần mềm thực chạy ngoài sandbox: `PYTHONDONTWRITEBYTECODE=1 .venv/bin/python -m pytest -q -p no:cacheprovider tests` → **144 passed, 1 warning** Starlette/httpx, exit 0. Test API phục hồi, phân quyền, lệnh lặp, dữ liệu ngăn không nhất quán, lỗi GPIO giả, SQLite restart/audit/outbox và xử lý đơn; GPIO/camera/Firebase đều giả. Parse Python thành công.
- Browser QA chưa đạt: Chromium headless `--dump-dom` không trả HTML trong môi trường này; không ghi PASS UI browser. Chưa thử ghi Firestore `hardware_commands`, servo, cảm biến, camera hay đăng nhập Firebase thật trên tủ. Production V2 theo master spec chưa nghiệm thu: SQLite chưa là source of truth, chưa có projector/inbox cloud và interlock; không bật tự đóng thật. Kế hoạch/tiêu chí còn mở ở [TASKS.md](TASKS.md).

### Sửa phục hồi sau restart

- Hộp phục hồi trước đây chỉ chặn với lỗi “chưa xác minh góc servo”, nhưng không cho khai báo cửa đang mở. Đã thêm lựa chọn vị trí quan sát `0° đang mở` hoặc `140° đã đóng`. Controller chỉ ghi mốc trong RAM, không phát PWM; lệnh đóng kế tiếp dùng mốc để đi theo tốc độ 70%. API vẫn chấp nhận client cũ nếu mốc đã được xác minh trước đó.
- Test hẹp `tests/test_admin_recovery.py tests/test_servo_motion.py tests/test_hardware_station.py` → 40 passed, 1 warning, exit 0. Toàn suite → 145 passed, 1 warning, exit 0. GPIO/camera/Firebase đều giả; chưa gửi lệnh tới servo thật.

## Đã xác minh

- Pytest hiện có trong `pytest.ini`; `tests/` dùng mock cho GPIO/camera/Firebase. Lần chạy sau khi thêm bộ AI coding starter: `PYTHONDONTWRITEBYTECODE=1 timeout 90 .venv/bin/python -m pytest -q -p no:cacheprovider tests` → 118 passed, 1 warning (Starlette/httpx), exit 0, chạy ngoài sandbox. Đây không phải nghiệm thu phần cứng/cloud.
- Các lớp tương thích `gateway.*` vẫn được test sau khi chuyển code sang `backend/`, `ai/`, `hardware/`.
- Ba skill `repo-explorer`, `minimal-patch`, `test-and-verify` đều qua `quick_validate.py` của skill-creator. Repo chưa có GitHub remote nên chưa tạo workflow CI có nơi chạy.
- Đã bỏ `README-LockerHub.md` mô tả Arduino/Serial cũ; `readme.MD` là README hiện hành.
- Admin có luồng đối soát đơn `deposit/pickup` bị gián đoạn. Luồng bắt buộc xác nhận kiểm tra vật lý và lý do, không gọi servo, cập nhật đơn/ngăn/audit cùng transaction. Test API Admin: 10 passed; toàn suite: 120 passed, 1 warning, exit 0. GPIO/camera/Firebase đều giả; chưa chạy lại browser QA.

## Việc kế tiếp

SQLite/outbox V2 đã có đường chạy tùy chọn, không tự chuyển production. Cần chốt state machine/API contract, kiểm tra migration với bản sao dữ liệu thật, projector cloud và trường hợp xung đột trước khi đổi source of truth. Cần nghiệm thu cơ khí/cảm biến/AI trên Pi và bổ sung interlock hoặc chính sách vận hành được duyệt.

## Sửa giao diện Admin: nút Đăng xuất bị che

- `dist/style.css`: menu dọc cuộn trong khoảng trống, vùng tài khoản giữ ở đáy; tên dài rút gọn để không đẩy nút ra ngoài.
- `dist/index.html`, `dist/app.js`: thêm nút Đăng xuất trên thanh trên khi đã đăng nhập, dùng cùng handler đăng xuất hiện có. Không đổi API hay nghiệp vụ.
- Đã chụp và xem Chromium headless với fixture bố cục Admin tại 1024×600, 375×667 và 320×568: nút ở thanh trên hiện trong cả ba; nút trong sidebar hiện ở desktop với tên tài khoản dài và nhiều mục menu. Chưa chạy browser E2E trên app thật trong lượt sửa CSS này.

## Chẩn đoán camera và GPIO tại Pi

- `.env` trỏ `CAMERA_DEVICE` tới webcam USB Sonix; tại lần kiểm tra này không có `/dev/v4l/by-id` và `lsusb` chỉ còn root hub/VIA hub, không có Sonix. Kernel ghi USB disconnect lúc 22:30 ngày 2026-11-11, sau đó reset lỗi `-71` và không enumerate lại thiết bị. `vcgencmd get_throttled` trả `0x0`. Cần kiểm tra cáp/cổng/nguồn hoặc webcam trực tiếp trên Pi; phần mềm không thể mở một thiết bị chưa được Linux nhận.
- `pigpiod` active; `lockerhub.service` inactive và không có gateway ở `127.0.0.1:8000` tại lúc kiểm tra. `APP_MODE=demo` chỉ mô phỏng servo/cảm biến; khởi tạo `PiHardware` không quay servo theo thiết kế an toàn. Chưa chạy lệnh mở/đóng hoặc đọc sensor GPIO thật trong lượt này.
- Thông báo ở preview/QR/face phân biệt node camera không tồn tại với camera bận. Test phần mềm liên quan: `PYTHONDONTWRITEBYTECODE=1 timeout 90 .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_pi_camera_preview.py tests/test_camera_qr.py tests/test_face_enrollment.py` → 23 passed, 1 cảnh báo Starlette/httpx, exit 0; camera là mock.

## Bốn ngăn cùng báo cần kiểm tra

- Gateway đang chạy `mode=hardware`, `storage=legacy`, pigpiod active; trạng thái chẩn đoán cache lúc kiểm tra: ngăn 1 `9.6 cm/unknown`, ngăn 2 `4.3 cm/occupied`, ngăn 3 `17.0 cm/unknown`, ngăn 4 `3.9 cm/occupied`. `.env` có `EMPTY_CM=13.5,16.5,10.9,16.5`, `DROP_CM=7`, `EMPTY_TOLERANCE_CM=3`; không ngăn nào khớp điều kiện empty. Không tự sửa cấu hình hay chuyển ngăn thành available vì chưa kiểm tra vật lý.
- `dist/app.js` hiển thị số đo và dải trống kỳ vọng; API Admin bổ sung `emptyCm` để giải thích lệch ngưỡng. Test `tests/test_gateway.py` → 18 passed, 1 cảnh báo Starlette/httpx, exit 0 ngoài sandbox. Gateway phần cứng đang chạy chưa restart nên chưa nạp mã mới.
- Servo không tự về 140° khi startup vì `PiHardware` đặt `initial_angle=None` để không tác động cửa có trạng thái chưa biết. Chế độ hardware có nút đóng thủ công từng ngăn khi không có kiện/lượt giữ và người vận hành đã kiểm tra cửa; chưa gửi lệnh servo trong lượt này.
- Người vận hành xác nhận trực tiếp cả bốn ngăn trống và cửa đang đóng. Mười hai mẫu cache kế tiếp: ngăn 1 khoảng 10.6–10.7 cm (sát biên empty), ngăn 2 4.2–4.3 cm (ổn định nhưng cách baseline 16.5 cm), ngăn 3 chủ yếu 17.0 cm, đôi lần gần 29.9 cm (baseline 10.9 cm), ngăn 4 khoảng 11.5–12.5 cm (trước đó có 3.9 cm, baseline 16.5 cm). Chưa có mẫu khi đặt kiện nên chưa thể chốt ngưỡng/chiều phân loại; ngăn 2 đặc biệt quá gần để dùng `DROP_CM=7`. Cần đo có kiện và kiểm tra hướng lắp/bề mặt phản xạ. Không đổi `.env` hoặc phát lệnh servo.

## Tốc độ mở servo và yêu cầu tự đóng của shipper

- `PiHardware` hỗ trợ ghi mốc góc đóng từ xác nhận trực tiếp của Admin mà không phát PWM; `LockerService` chặn lần mở đầu khi chưa có mốc, trước khi giữ đơn/ngăn. API `/api/station/servo-reference` yêu cầu Admin, nguồn máy trạm và `physically_checked=true`. UI chẩn đoán hiển thị nút xác minh từng ngăn. Sau đó mở và đóng cùng bộ `ServoMotion`; mốc chỉ tồn tại đến restart.
- Người dùng xác nhận tủ chỉ có 4 HC-SR04, không có cảm biến cửa/vật cản hoặc interlock độc lập. Không bật tự đóng GPIO thật theo HC-SR04 `<5 cm`/8 giây: ngăn 02 đã đo khoảng 4.3 cm khi trống; một khoảng cách ngắn cũng có thể là tay. Chờ phần cứng chống kẹt hoặc nút xác nhận vật lý có quy trình an toàn; không đổi `.env`, GPIO hoặc ngưỡng.
- Test phần mềm: `PYTHONDONTWRITEBYTECODE=1 timeout 90 .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_servo_motion.py tests/test_hardware_station.py tests/test_v2_safety.py` → 36 passed, 1 warning, exit 0. Toàn suite `... tests` → 134 passed, 1 warning, exit 0. Có test phục hồi thao tác mở sau restart bằng mốc đã xác minh. GPIO/camera/Firestore đều mock; chưa chạy lệnh servo thật hoặc kiểm thử phần cứng sau thay đổi.
- Đã thử tải UI bằng Chromium headless trên một gateway `APP_MODE=demo` cổng 8765, nhưng lệnh `--dump-dom` không hoàn tất; đã dừng riêng tiến trình thử và gateway demo. Không ghi nhận browser PASS cho UI mới.

## Mốc góc 140° lúc khởi động

- Người dùng xác nhận bốn cửa luôn ở vị trí đóng 140° trước khi khởi động bình thường. Đã đổi duy nhất `SERVO_START_ANGLES` trong `.env` từ rỗng sang `140,140,140,140`; không đổi pin, góc đích, tốc độ, sensor threshold, mode hoặc bí mật. `Settings(mode='hardware')` đọc lại được `(140.0, 140.0, 140.0, 140.0)`, `closed_angle=140.0`, `speed_percent=70.0`.
- `PiHardware.reference_known()` dùng mốc cấu hình cho lượt mở đầu; `reference_verified()` tách xác nhận vật lý sau restart. Giao dịch đang giữ ngăn sau restart vẫn yêu cầu quản lý xác minh trực tiếp trước khi đóng/mở lại. UI hiển thị nút xác minh theo `referenceVerified` để có thể phục hồi phiên này.
- Test narrow liên quan → 37 passed, 1 warning, exit 0. Toàn suite `PYTHONDONTWRITEBYTECODE=1 timeout 90 .venv/bin/python -m pytest -q -p no:cacheprovider tests` → 135 passed, 1 warning, exit 0. Chỉ mock GPIO/camera/Firestore; chưa chạy lại trên tủ thật. Gateway đang chạy phải được khởi động lại có chủ đích để nhận cấu hình mới.

## Thay đổi ngày 2026-11-11: lõi SQLite V2

- Thêm `backend/app/repositories/sqlite.py`: WAL, transaction ngắn, khóa ghi, kiểm tra liên kết đơn/ngăn, receipt, audit, outbox và command journal. DB gắn với mode/trạm; production từ chối tạo DB rỗng. Không sửa `.env`, GPIO, ngưỡng hoặc dữ liệu Firestore thật.
- Thêm `backend/app/sync/outbox.py`: retry/backoff, event ID cố định trong `edge_events`; không gửi ticket hash. Thêm script migration snapshot Firestore → DB mới; từ chối DB đích đã tồn tại hoặc còn lượt giữ ngăn.
- `LockerService` ghi lệnh mở/đóng trước GPIO khi store hỗ trợ journal; lệnh lặp có kết quả không chắc chắn yêu cầu đối soát. Admin thấy `doorObservation`, trong đó `CLOSED_UNVERIFIED` không xác nhận cửa khóa.
- Test mới: `tests/test_sqlite_v2.py` kiểm tra gửi, nhận, restart, hai writer đồng thời, outbox offline/retry, API demo, guard production và lệnh lặp. Toàn suite cuối: `PYTHONDONTWRITEBYTECODE=1 timeout 90 .venv/bin/python -m pytest -q -p no:cacheprovider tests` → 130 passed, 1 cảnh báo Starlette/httpx, exit 0 ngoài sandbox; trong sandbox timeout 90 giây ở TestClient. Test dùng giả lập GPIO/AI/Firestore; chưa kiểm chứng cloud hoặc phần cứng thật. `node --check dist/app.js` chưa chạy được vì máy không có Node (`exit 127`).
- Quy trình chuyển dữ liệu và rollback ở [SQLITE_MIGRATION.md](SQLITE_MIGRATION.md). Chưa chạy script trên Firestore thật; chưa kích hoạt SQLite production.

## Yêu cầu tự đóng khi nhận hàng — 2026-11-12

- Người dùng chọn giữ tốc độ servo 70%; `PiHardware.open()` và `PiHardware.close()` dùng chung `ServoMotion` và cùng tốc độ. Settings đọc được trong phiên này: 70%, 300°/giây cơ sở, mốc góc khởi động đã cấu hình; hành trình 140° mất khoảng 0,67 giây, chưa tính thời gian settle 1,5 giây. Không phát lệnh servo thật.
- Người dùng muốn tự đóng trên tủ thật sau 8 giây với HC-SR04 ổn định trong 2 cm và khoảng cách dưới 5 cm, nhưng xác nhận chưa cần cơ chế chống kẹt. Không bật yêu cầu này: HC-SR04 không xác nhận đường cửa đã thông thoáng, và số đo ngăn 02 khi trống từng ổn định khoảng 4,2–4,3 cm nên ngưỡng dưới 5 cm có thể nhận nhầm ngăn trống là có kiện.
- Giữ nguyên: `hardware`/`production` không tự đóng theo HC-SR04; thao tác đóng cần xác nhận người dùng đã rời tay/vật cản. Luồng tự đóng hiện chỉ có trong `demo`. Không sửa GPIO, ngưỡng, `.env` hoặc logic điều khiển. Chỉ xem xét tự đóng thật sau khi có và kiểm chứng cơ chế chống kẹt độc lập, đồng thời hiệu chuẩn nhận diện kiện riêng cho từng ngăn.
- Kiểm tra: `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_v2_safety.py tests/test_main_integration.py` → 18 passed, 1 cảnh báo Starlette/httpx, exit 0. Tất cả IO được giả lập; không kiểm tra GPIO/camera/Firestore thật.
- Rủi ro/việc tiếp theo: tự đóng trên tủ thật chưa được hỗ trợ cho tới khi interlock được lắp/nghiệm thu và cảm biến hiện diện được hiệu chuẩn.

## Đăng ký khuôn mặt từ camera thiết bị — 2026-11-12

- Nút `Hoàn tất & đóng cửa` đã có trong phiên giao nhận; chế độ thật vẫn yêu cầu người dùng xác nhận vùng cửa đã trống. Không đổi luồng đóng cửa.
- `admin` và `resident` vẫn là hai vai trò Firebase riêng. Chỉ cư dân đăng ký khuôn mặt; camera laptop/điện thoại chỉ dùng lấy mẫu đăng ký. Xác thực nhận hàng và mở ngăn tiếp tục tại webcam Pi ở trạm; không có mở cửa từ xa.
- `dist/app.js`: thêm camera trình duyệt bật theo yêu cầu sau consent, xem trước và chụp ảnh gửi qua API hiện có; dừng các track khi chụp/đóng modal/rời trang. Server tiếp tục gắn mẫu theo UID từ token, không nhận UID do client gửi, chỉ lưu encoding. `gateway/server.py` chỉ cho phép camera cùng origin qua `Permissions-Policy`; trình duyệt vẫn cần HTTPS và người dùng cấp quyền.
- Test: `.venv/bin/python -m pytest -q -p no:cacheprovider tests/test_face_enrollment.py tests/test_pi_camera_preview.py` → 15 passed, 1 cảnh báo Starlette/httpx, exit 0. Script `tests/browser_face_enrollment.py` biên dịch cú pháp Python thành công; chưa chạy E2E vì fixture browser/API giả không hoạt động trong môi trường này. `node --check dist/app.js` không chạy được vì Node.js chưa cài. Không mở webcam, GPIO hoặc Firebase thật.
- Triển khai cần phục vụ webapp qua HTTPS để camera thiết bị hoạt động; chưa cấu hình chứng chỉ/domain hoặc reverse proxy trong task này.
- Kiểm tra có operator tại tủ ngày 2026-11-12: gateway đang `mode=hardware`; API camera Pi trả `received=true`, `frames=1`, `error=none`, sau đó `stop` thành công. Không phát lệnh servo, không chạy face verification; phạm vi người dùng chọn là chỉ kiểm tra camera.

## Face enrollment và xác thực ở hardware/production — 2026-11-12

- Tách điều kiện đăng ký/xác thực khuôn mặt khỏi test login. `dist/app.js` bật luồng camera/ảnh cho `hardware` và `production`, chỉ bỏ qua face trong `demo`; giao diện hardware cảnh báo rằng khớp mặt khi nhận hàng có thể mở servo thật.
- `gateway/server.py` chọn `LocalFaces` trong hardware và production. Hardware lưu mẫu cư dân thử trong `HARDWARE_TEST_FACE_DIR` (mặc định nằm dưới thư mục tạm), còn production tiếp tục dùng `FACE_DIR`; `LocalFaces` dùng cùng thư mục riêng cho enroll, status và verify. Chỉ resident được phép đăng ký.
- Test cập nhật ở `tests/test_hardware_station.py`, `tests/test_face_enrollment.py`: kiểm tra wiring LocalFaces, đăng ký và xác thực cư dân hardware dùng thư mục thử thay vì thư mục production; admin bị từ chối.
- Kiểm tra: `PYTHONDONTWRITEBYTECODE=1 timeout 120 .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_face_enrollment.py tests/test_hardware_station.py tests/test_pi_camera_preview.py` → 30 passed, 1 cảnh báo Starlette/httpx, exit 0. Camera, face detector, GPIO và Firebase đều giả lập; không chạy AI nhận hàng hoặc lệnh servo thật.
- Rủi ro/việc tiếp theo: đăng ký từ camera laptop/điện thoại vẫn cần HTTPS và quyền camera. Chưa chạy browser E2E mới, webcam thật, production/Firebase hoặc xác thực khuôn mặt tại trạm. Trong hardware, nhận diện thật có thể kích hoạt cửa thật nên chỉ thử có operator giám sát; thư mục mẫu hardware là dữ liệu tạm. Không có Node.js nên chưa chạy kiểm tra cú pháp JavaScript.

## Cải thiện màn hình cư dân — 2026-11-12

- `dist/app.js`: thẻ chào cư dân phân biệt đơn đang chờ giao với kiện đã ở trong tủ; khi có kiện sẵn sàng nhận, thêm nút đi thẳng tới trạm với tab “Nhận hàng” được chọn. Nút không tự mở ngăn và không đổi API/nghiệp vụ.
- `dist/style.css`: thêm khoảng cách cho nút nhận hàng trong thẻ chào. `tests/browser_smoke.py`: thêm kiểm tra trạng thái chờ giao và lối tắt tới màn nhận.
- Kiểm tra cú pháp JavaScript bằng V8 trong Chromium (biên dịch source, không thực thi module) đạt; `tests/browser_smoke.py` biên dịch cú pháp Python đạt; kiểm tra whitespace đạt. Browser smoke chưa đạt: lệnh DevTools timeout khi chờ phản hồi `Page.navigate`; gateway vẫn ghi nhận `GET /` trả 200, nhưng tương tác/render chưa được xác nhận trong browser. Không có GPIO/camera/Firestore thật được dùng.
- Rủi ro/việc tiếp theo: chạy lại `tests/browser_smoke.py` trong môi trường Chromium có thể truy cập gateway demo; xác nhận responsive trên điện thoại sau khi thấy trang thật.

## Mô phỏng cảm biến vùng cửa cho auto-close demo — 2026-11-12

- `demo` giờ tách cảm biến kiện khỏi cảm biến vùng cửa giả lập. Sau khi bấm **Mô phỏng đặt kiện**, bộ đếm chỉ chạy khi vùng cửa đọc từ 14 cm trở lên, toàn dải dao động không quá 2 cm và liên tục đủ 8 giây. Nút **Mô phỏng vật cản** đặt số đo 8 cm và reset bộ đếm; nút vùng cửa thông thoáng đặt lại 20 cm. Sau khi giao dịch kết thúc, mẫu cảm biến tiếp theo không phát lệnh cửa.
- `hardware`/`production` vẫn bị chặn auto-close; không thêm GPIO, không đọc cảm biến mới thật, không sửa `.env`. Endpoint mô phỏng chỉ khả dụng ở `demo`.
- Cập nhật `gateway/settings.py`, `backend/app/domain/locker.py`, `gateway/server.py`, `dist/app.js`, `tests/test_main_integration.py`, `tests/browser_smoke.py`, [hướng dẫn chạy](../HUONG_DAN_CHAY_HE_THONG.md) và [kiến trúc](ARCHITECTURE.md).
- Kiểm tra lại: cùng lệnh pytest ở trên → 33 passed, 1 cảnh báo Starlette/httpx, exit 0. Chromium headless tải `dist/index.html` thành công (exit 0); đây chỉ là kiểm tra tải/parse, không thay thế browser E2E. `/api/health` trên gateway cổng 8765 trả `status=ok`, `mode=demo`. Không có GPIO/camera/Firebase thật.
- Rủi ro/việc tiếp theo: browser tích hợp không truy cập được `127.0.0.1:8765` (`ERR_CONNECTION_REFUSED`), nên chưa xác nhận thao tác UI/bộ đếm tương tác. Gateway demo còn chạy riêng trên loopback; mô phỏng số đo rõ (20 cm thông thoáng, 8 cm vật cản), không đánh giá chất lượng/cấu hình cảm biến thật. Tự đóng thật vẫn không được bật.

## Chặn lệnh đóng cửa 1 bằng cảm biến vùng cửa — 2026-11-13

- `hardware` bổ sung cảm biến HC-SR04 riêng cho cửa 1: BCM23 TRIG, BCM24 ECHO; ngưỡng 14 cm. Trước lệnh đóng, cần xác nhận người vận hành như cũ và đủ 5 mẫu hợp lệ ổn định trong dung sai 2 cm; dùng mẫu gần nhất để quyết định. Có mẫu dưới 14 cm, timeout hoặc dải đo không ổn định thì chặn đóng; từ 14 cm trở lên mới cho phép gửi lệnh. Không áp dụng cho cửa 2–4, `demo` hoặc `production`; không bật tự đóng.
- Bảng chẩn đoán tại trạm giờ đọc mẫu vật lý và hiển thị trạng thái cảm biến vùng cửa ngăn 1 (thông thoáng/vật cản/không rõ), BCM23/24 và ngưỡng. Chỉ đọc cảm biến, không phát lệnh servo; dữ liệu chỉ được lấy trong `hardware`.
- Cấu hình chân/ngưỡng có mặc định `DOOR1_CLEARANCE_TRIG_PIN=23`, `DOOR1_CLEARANCE_ECHO_PIN=24`, `DOOR1_CLEARANCE_MIN_CM=14`; không sửa `.env`. Người dùng xác nhận đã xử lý tương thích điện áp, nhưng chưa đo/kiểm chứng tại tủ.
- Lỗi sau kiểm tra kiện phân biệt rõ: gửi hàng nhưng cảm biến báo ngăn trống sẽ hiện “Chưa phát hiện kiện hàng”; nhận hàng nhưng còn kiện và số đo không rõ có thông báo riêng. Không đổi quy tắc giữ giao dịch.
- Test giả lập: `PYTHONDONTWRITEBYTECODE=1 timeout 120 .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_hardware_station.py tests/test_v2_safety.py` → 21 passed, 1 cảnh báo Starlette/httpx; demo integration: 16 passed, 1 cảnh báo. Chưa chạy GPIO, servo hoặc cảm biến thật.
- Kiểm tra thông báo mới: `PYTHONDONTWRITEBYTECODE=1 timeout 120 .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_hardware_station.py` → 18 passed, 1 cảnh báo Starlette/httpx. Chỉ dùng GPIO giả lập.
- Kiểm tra telemetry cảm biến vùng cửa và regressions: `PYTHONDONTWRITEBYTECODE=1 timeout 120 .venv/bin/python -m pytest -q -p no:cacheprovider tests/test_hardware_station.py tests/test_v2_safety.py tests/test_main_integration.py` → 42 passed, 1 cảnh báo Starlette/httpx. Chưa đọc GPIO thật hoặc xem UI trên Pi.
- Chưa chạy browser E2E; xác nhận số đo BCM23/24 trên UI cần operator chạy `hardware` tại Pi.
- Rủi ro: đây là chốt phần mềm bổ sung cho thao tác đóng có xác nhận người vận hành, không phải interlock độc lập/chống kẹt đã nghiệm thu. Cần kiểm tra cảm biến/hướng lắp và chạy có giám sát trước khi dùng ở tủ thật.

## Cách cập nhật

Sau mỗi task, ghi: hành vi đã đổi, file chính, test thực chạy và kết quả, rủi ro còn lại, task kế tiếp. Giữ lịch sử migration dài trong `TASKS.md`.
