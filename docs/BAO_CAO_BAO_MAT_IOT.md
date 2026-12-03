# Báo cáo tích hợp bảo mật LockerHub — I1–I10

Ngày kiểm tra: 02/12/2026. Bản ứng dụng: `2026.12.02-security.1` (`GET /api/health`). Đây là báo cáo triển khai và nghiệm thu cho mô hình Raspberry Pi. Kết quả test phần mềm dùng phần cứng giả và Firebase giả. Mẫu triển khai mạng cần cài và nghiệm thu trên Pi.

## I1 — Quản trị web

- Web dùng `POST /api/auth/login`, chuyển yêu cầu đăng nhập email/mật khẩu qua HTTPS tới Firebase Identity Toolkit với kiểm tra chứng chỉ, timeout và không chuyển hướng. Trình duyệt giữ ID token trong RAM. Tải lại, đăng xuất hoặc hết hạn token cần đăng nhập lại. Backend xác minh token và trạng thái thu hồi ở từng API có phân quyền.
- Giới hạn lượt thử trong 60 giây: 5 theo email đã chuẩn hóa, 30 theo địa chỉ kết nối và 120 toàn gateway. Tính cả lượt đúng và sai để chặn yêu cầu song song. Trả 429 khi vượt ngưỡng. Bộ đếm nằm trong RAM và bắt đầu lại khi gateway restart. Sau Nginx, địa chỉ gateway thấy là loopback nên hạn mức IP dùng chung cho các client qua proxy, hạn mức email vẫn riêng. Firebase vẫn áp dụng cơ chế chống lạm dụng cho kết nối trực tiếp của bên khác.
- Gateway chuyển mật khẩu hiện có cho Firebase kiểm tra khi đăng nhập. Web quản trị và CLI yêu cầu mật khẩu mới từ 6 ký tự, chặn mật khẩu mẫu và mật khẩu chỉ lặp một ký tự. Firebase có thể áp dụng chính sách riêng của dự án. Quản lý thu hồi hoặc xóa tài khoản test sau khi dùng. API tiếp tục kiểm tra claims trên token Firebase.
- Minh chứng: test trả 401 khi mở API Admin chưa đăng nhập, 429 ở lần sai thứ sáu, và phản hồi dữ liệu không hợp lệ không lặp lại mật khẩu. Trang quản trị là phần của web tĩnh, dữ liệu và hành động Admin đều nằm sau xác thực phía API.

## I2 — Danh tính và phân quyền

| Danh tính | Quyền |
|---|---|
| Chưa đăng nhập | Trang công khai. Kiosk trực tiếp trên Pi giữ luồng giao nhận hiện có theo mã, khuôn mặt, nguồn loopback và ticket. |
| Viewer | Chỉ xem trạng thái ngăn, không nhận mã vận đơn, UID, nhật ký hoặc phiên tủ. API từ chối ghi đơn, quản trị và thao tác trạm bằng phiên Viewer. |
| Cư dân | Xem và đăng ký đơn theo UID, quản lý mẫu mặt của mình. |
| Admin | Quản lý đơn/tài khoản theo API. Điều khiển bảo trì và phục hồi cơ khí yêu cầu cả quyền Admin lẫn nguồn máy trạm. |
| Thiết bị | Khóa riêng `LOCKERHUB_DEVICE_KEY` tối thiểu 32 ký tự, khuyến nghị sinh bằng `openssl rand -hex 32`. Chỉ đọc `GET /api/device/status` qua `X-Device-Key`. Khóa sai hoặc thiếu trả 401 khi đã bật. |

Kênh thiết bị mặc định tắt, trả 404 nếu chưa đặt khóa. Đặt khóa riêng trong môi trường bảo mật của Pi, mỗi Pi dùng một khóa riêng. Khóa chỉ đọc mã cụm, mode, độ mới và trạng thái ngăn. Giao diện Admin không chấp nhận khóa thiết bị thay cho token người dùng. Kiosk tại máy Pi là vùng tin cậy vật lý: quyền Viewer không thay thế kiểm soát người tiếp cận màn hình kiosk công cộng.

Cấp Viewer cho UID Firebase đã tạo qua CLI có quyền quản trị:

```bash
.venv/bin/python -m gateway.provision user UID_VIEWER viewer --name "Giám sát"
```

Minh chứng: test Viewer đọc bốn ngăn và bị từ chối điều khiển với 403. Test khóa sai bị 401, khóa đúng chỉ đọc trạng thái.

## I3 — Cổng và firewall

Kết quả quan sát trên Pi bằng `sudo ss -lntup` ngày 02/12/2026, trước khi áp dụng mẫu:

| Dịch vụ | Socket quan sát | Phạm vi đích |
|---|---|---|
| SSH | TCP 22 IPv4/IPv6 | Chỉ dải IP quản trị, đăng nhập khóa SSH |
| pigpiod | TCP 8888, IPv4 wildcard | Nội bộ Pi. Unit gói hiện có tham số `-l`, socket wildcard tự nó chưa chứng minh kết nối ngoài máy được chấp nhận. |
| wayvnc | TCP 5900, wildcard | Chặn ngoài Pi hoặc tắt nếu không dùng |
| Avahi | UDP 5353, 53520, 46162 tại lần đo | Mẫu firewall chặn mDNS ngoài Pi. Sau khi áp dụng, dùng DNS/IP quản trị thay cho tên `.local` nếu cần. |
| CUPS | TCP 631, loopback | Chỉ nội bộ |
| Tiến trình phát triển | TCP 11926, 37647, 40667, loopback | Chỉ nội bộ |
| LockerHub / Nginx | Chưa lắng nghe ở 8000/443 tại lần đo | Gateway `127.0.0.1:8000`, chỉ proxy TLS mở 443 |
| SQLite / Firestore | SQLite là file. Firestore là cloud. | Không mở cổng database trên Pi |

`sudo nft list tables` không liệt kê bảng tại lần kiểm tra. [Mẫu nftables](../deploy/lockerhub-firewall.nft.example) mặc định drop inbound, cho loopback, kết nối đã thiết lập, ICMP, DHCP, HTTPS và SSH từ subnet quản trị. `sudo nft -c -f deploy/lockerhub-firewall.nft.example` đã kiểm tra thành công mà không nạp rules. Dải `192.168.1.0/24` chỉ là ví dụ. Xác nhận subnet thật và chuẩn bị console trước khi áp dụng. Mẫu [SSH](../deploy/lockerhub-sshd.conf.example) tắt mật khẩu và root login, cần thử khóa SSH trước khi áp dụng. Chụp `sudo nft list ruleset` và `sudo ss -lntup` sau khi triển khai.

## I4 — Các chặng truyền dữ liệu

| Chặng | Bảo vệ |
|---|---|
| Trình duyệt điện thoại/máy tính → Nginx | HTTPS TLS 1.2/1.3, chứng chỉ tin cậy khớp hostname, HSTS. |
| Nginx → Gateway | HTTP loopback 127.0.0.1:8000, cùng Pi, Host upstream cố định. Proxy chặn API trạm và lệnh bảo trì cửa. |
| Màn hình kiosk trên Pi → Gateway | HTTP loopback, giới hạn Origin chính xác và địa chỉ loopback. Đây là phạm vi nội bộ máy. |
| Gateway → Firebase Auth / Firestore | HTTPS bằng thư viện HTTP/SDK với kiểm tra chứng chỉ, không hạ cấp HTTPS. |
| Gateway → pigpiod → thiết bị GPIO | Truy cập nội bộ Pi. GPIO/I²C là dây nối cục bộ, bảo vệ bằng giới hạn tiếp cận vật lý. |

[Mẫu Nginx](../deploy/nginx.conf.example) cần DNS và chứng chỉ thật. Chạy `sudo nginx -t`, sau đó kiểm tra URL HTTPS từ điện thoại qua tên miền có chứng chỉ hợp lệ. MQTT và LoRa không có trong cấu hình dự án hiện tại nên hai chặng này không áp dụng.

## I5 — Dữ liệu cá nhân và thời gian lưu

| Dữ liệu | Mục đích và quyền | Thời gian lưu |
|---|---|---|
| Firebase UID, email, tên hiển thị, căn hộ, role | Đăng nhập, cấp quyền và tìm người nhận. Người dùng xem thông tin phiên mình, Admin vận hành cơ sở tài khoản. Đơn dùng UID thay cho tên. | Theo vòng đời tài khoản, quản lý thu hồi và xóa khi kết thúc sử dụng. |
| Mã đơn, UID, căn hộ, ghi chú, trạng thái và thời gian | Giao nhận/đối soát. Cư dân chỉ xem đơn mình, Admin xem trong cụm, Viewer/thiết bị không nhận các trường này. | Đề xuất 90 ngày sau hoàn tất. Hiện chưa có tác vụ xóa tự động. Đối soát đơn giữ ngăn trước khi dọn. |
| Audit, nhật ký điều khiển và biên nhận | Truy vết giao nhận, chống lặp lệnh. Tài khoản có quyền quản trị truy cập phần lịch sử nghiệp vụ. | Đề xuất 90 ngày theo đợt dọn quản trị, giữ lâu hơn nếu cần xử lý sự cố. Chưa cài TTL. |
| Ảnh webcam/ảnh gửi đăng ký | Quét hoặc tạo mẫu mặt. Ảnh preview chỉ tồn tại tạm trong RAM và phục vụ ở máy trạm. | Hết phiên quét/xem hoặc hết timeout. Ảnh đăng ký xử lý để trích mẫu, app không lưu ảnh gốc. |
| Mẫu mặt dạng vector | Xác thực nhận hàng. Lưu ở Pi theo SHA-256 của UID, thư mục riêng, mẫu web ghi bằng file tạm rồi thay thế nguyên tử. | Đến khi đăng ký lại, rút đồng ý hoặc ngừng sử dụng. Quản lý phải dọn mẫu trên Pi riêng khi xóa tài khoản. |
| Token và dữ liệu giới hạn lượt thử | Xác thực phiên và hạn chế lạm dụng. Token người dùng ở RAM trình duyệt, mã băm email giới hạn ở RAM gateway. | Phiên trình duyệt và hạn token Firebase. Lượt thử có cửa sổ 60 giây. |

Các ảnh/credential thử có sẵn trong workspace thuộc phạm vi dọn dữ liệu của quản trị viên. Giữ ngoài vùng web và kho mã nguồn. Chưa bật chính sách tự xóa dữ liệu thật trong lần tích hợp này.

## I6 — Firebase và khóa truy cập

API kiểm tra ID token, thu hồi, role và mã cụm. Firestore Rules trong repo từ chối truy cập trực tiếp từ client. Admin SDK thực thi bằng IAM, vì vậy rules không thay cho kiểm tra quyền Gateway. `.env`, JSON Admin SDK và mẫu mặt có quy tắc ignore và nằm ngoài `dist/`. File `.env` trên Pi đã đổi quyền từ 0644 sang 0600 cho chủ sở hữu `pi`; nội dung không đổi. `/config.js` không còn trả cấu hình Firebase vì trình duyệt chỉ gọi Gateway. Dùng service account riêng cho Gateway, cấp quyền đọc/ghi dữ liệu Firestore và quyền Firebase Auth cần cho xác minh/quản lý tài khoản đang bật. Không cấp Owner/Editor cho khóa runtime. Nếu tách tạo tài khoản sang máy quản trị, dùng danh tính quản trị riêng và giảm quyền Auth của Gateway tương ứng. Giữ credential ở đường dẫn ngoài repo với quyền đọc hạn chế, xoay khóa khi từng chia sẻ ra ngoài.

Minh chứng tự động: 401 cho token sai, 403 cho viewer/resident vào các API Admin, Admin hợp lệ đọc được. IAM, Firestore Rules đã publish và rotation cần chụp từ Firebase/GCP Console bằng tài khoản có quyền. Lần kiểm tra này không truy cập Firebase thật.

## I7 — Web trên điện thoại

Dự án dùng web responsive. Điện thoại vào hostname HTTPS của Nginx, đăng nhập bằng chính API web. Nguồn ngoài Pi bị proxy chặn ở API trạm/mở cửa.

Kiểm tra Firefox ESR headless ở viewport 390 × 844 với gateway demo trên loopback đạt: truy cập hash quản lý khi chưa đăng nhập đưa về trạm, API Admin trả 401, cư dân demo đăng nhập được, giao diện không tràn ngang và không hiện nút điều khiển Admin. Chromium headless hết thời gian; kết quả kiểm tra giao diện lấy từ Firefox. Nghiệm thu còn lại là dùng điện thoại thật qua HTTPS, kiểm tra quyền Viewer/cư dân và xác nhận cả Admin mobile cũng bị proxy từ chối lệnh cơ khí.

## I8 — Cấu hình và audit

Reset DEV mặc định tắt trong TOML. Web không có API sửa file cấu hình. Cấu hình quan trọng do người quản trị hệ điều hành thay qua file. Kiosk không nhận lệnh qua proxy. [Mẫu auditd](../deploy/lockerhub-audit.rules.example) theo dõi ghi/đổi thuộc tính file môi trường, TOML và service. Sau khi cài auditd và nạp rules, dùng `sudo ausearch -k lockerhub_config -i` kiểm tra UID/thời điểm/path. Không đưa nội dung config hoặc bí mật vào báo cáo. Test Viewer bị 403 khi gọi reset, quyền sở hữu file và auditd cần nghiệm thu trên Pi.

## I9 — Phần mềm và firmware

`GET /api/health` báo phiên bản ứng dụng `2026.12.02-security.1`. Kernel là `Linux 6.12.109+rpt-rpi-v8`. `vcgencmd version` báo firmware Pi bản release ngày 14/09/2026, mã `a86983925695a7e63166327d7c002d64040ed31d`. Dependencies có file khóa `gateway/requirements-lock.txt`. Git tại lần kiểm tra chưa phân giải được `HEAD`, nên chưa thể ghi mã commit. Dự án không có chức năng cập nhật firmware/OTA, vì vậy ca từ chối chữ ký firmware không áp dụng.

## I10 — Bảo vệ vật lý

Chưa có ảnh hiện trường đủ để xác nhận. Minh chứng cần bổ sung: ảnh vỏ tủ và mặt trong khoang Pi, ảnh cách che GPIO/USB/SD hoặc cổng debug nếu dùng, và mô tả ai giữ chìa khóa/vào được khoang bảo trì. Che thông tin QR, địa chỉ và credential trước khi chụp. Phần mềm không xác nhận được khóa hoặc nắp che đã lắp.

## Kiểm tra phần mềm

Toàn bộ suite `pytest`: **292 đạt, 9 lỗi, 1 cảnh báo**. Bốn test mới trong `tests/test_security_requirements.py` đều đạt. Chín lỗi thuộc nhóm đã ghi nhận: góc servo 135° so với test chốt 140°, nội dung LCD khi idle và mock GPIO Button/QR chưa cập nhật. `nft -c`, `sshd -t` cho mẫu và `systemd-analyze verify` cho unit đều đạt. Xem [trạng thái task](TASK_STATE.md) để đối chiếu mã và môi trường kiểm tra.

## Thứ tự triển khai và thu minh chứng

1. Trong Firebase Console, kiểm tra chính sách mật khẩu, đổi hoặc xóa tài khoản mẫu, thu hồi phiên cũ và kiểm tra quyền IAM của service account. Đối chiếu Firestore Rules đã publish với file trong repo. Chụp vai trò và kết quả từ chối, che thông tin riêng.
2. Chuẩn bị hostname DNS và chứng chỉ máy chủ, cài Nginx với mẫu ở mục I4. Kiểm tra `sudo nginx -t`, bảo đảm gateway trên `127.0.0.1:8000` và kiểm tra chứng chỉ từ một máy khác bằng `curl --fail https://TEN_MIEN/api/health`.
3. Tại console Pi, thay dải quản trị trong mẫu firewall, kiểm tra bằng `sudo nft -c -f` rồi tích hợp vào cấu hình nftables của hệ điều hành. Thử khóa SSH ở một kết nối quản trị khác trước khi nạp cấu hình SSH. Chụp danh sách cổng và rules có hiệu lực. Kiểm tra từ điện thoại rằng web qua 443 và API trạm bị từ chối.
4. Cài auditd nếu Pi hỗ trợ, đưa các quy tắc với đường dẫn thực tế vào `/etc/audit/rules.d/` và nạp bằng `sudo augenrules --load`. Kiểm tra bằng một thay đổi cấu hình do quản trị viên thực hiện, rồi xuất `sudo ausearch -k lockerhub_config -i`.
5. Xác nhận lịch lưu và xóa với người quản lý dữ liệu, thu ảnh vật lý ở mục I10 và hoàn tất biên bản kiểm thử trên điện thoại thật.

Tài liệu đối chiếu: [Firebase Auth REST](https://firebase.google.com/docs/reference/rest/auth), [Firebase Custom Claims](https://firebase.google.com/docs/auth/admin/custom-claims), [Firebase Authentication Limits](https://firebase.google.com/docs/auth/limits), [Nginx HTTPS](https://nginx.org/en/docs/http/configuring_https_servers.html).
