# Chuẩn bị chuyển dữ liệu trạm sang SQLite

Đây là quy trình **chưa được chạy trên dữ liệu production**. Đường chạy mặc định vẫn là `STORAGE_BACKEND=legacy`. Chỉ làm tại tủ với người vận hành, sau khi đã kiểm tra bốn ngăn và sao lưu Firestore cùng repository/config.

1. Dừng `lockerhub.service`. Kiểm tra không còn giao dịch `deposit`/`pickup` đang giữ ngăn; đối soát vật lý trên hệ thống cũ. Script sẽ từ chối snapshot có phiên treo.
2. Tạo DB mới bằng lệnh bên dưới. Script chỉ đọc Firestore và ghi DB SQLite ở đường dẫn chưa tồn tại; không chạm GPIO. Giữ file DB và hai file WAL/SHM trong thư mục chỉ service có quyền truy cập.

   ```bash
   .venv/bin/python -m backend.app.repositories.migrate --locker LH-01 --sqlite /home/pi/IoT_TuDoThongMinh/data/lockerhub.sqlite3
   ```

3. So sánh số đơn, bốn liên kết ngăn, các mã đang `stored`, và 100 sự kiện gần nhất giữa Firestore và SQLite. Từ bản sao DB, kiểm thử API trong `APP_MODE=demo` với **DB demo riêng**, không trỏ tới file production.
4. Sau khi nghiệm thu bản sao và có cửa sổ rollback, đặt `STORAGE_BACKEND=sqlite` và `SQLITE_PATH` tới DB đã migration trong cấu hình vận hành, rồi khởi động **một** worker. Kiểm tra `/api/health`: `storage=sqlite`, `syncPending` không tăng mãi. Các event mới ghi vào `lockers/{locker}/edge_events/{event_id}` với ID cố định; cloud offline không làm mất outbox.
5. Nếu phải rollback, dừng service trước. SQLite và Firestore legacy có thể lệch sau khi trạm đã ghi giao dịch mới; không tự bật lại legacy cho tới khi đã đối chiếu và chuyển các thay đổi đó. Không chạy hai backend ghi đồng thời.

## Giới hạn cần xử lý trước khi vận hành production V2

- Firestore `orders/slots` cũ chưa được projector cập nhật từ `edge_events`; dashboard cloud đọc trực tiếp collection cũ sẽ không thấy thay đổi SQLite. Không chỉnh đơn/ngăn đang hoạt động từ cloud.
- Lệnh servo ACK chỉ xác nhận lời gọi driver. Không có cảm biến cửa/interlock nên `CLOSED_UNVERIFIED` không chứng minh đã khóa, và auto-close thật vẫn tắt.
- Chưa kiểm chứng migration, Firebase sync, camera/face, GPIO, mất điện và bốn ngăn trên thiết bị thật. Các điều kiện nghiệm thu mục 14/17 master spec vẫn còn mở.
