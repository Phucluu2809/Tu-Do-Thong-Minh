# Hướng dẫn cho AI coding agent

Đọc [kiến trúc](docs/ARCHITECTURE.md), [trạng thái task](docs/TASK_STATE.md) và `LOCKERHUB_V2_VIBE_CODING_MASTER.md` trước khi sửa. Master spec là kiến trúc đích; `docs/ARCHITECTURE.md` mô tả code đang chạy.

- Python 3.11/FastAPI ở `gateway/` và `backend/app/`; frontend tĩnh ở `dist/`; AI ở `ai/`; GPIO ở `hardware/`. Các import `gateway.*` hiện là lớp tương thích.
- Sửa nhỏ theo một task, giữ API/dữ liệu hiện có nếu task không yêu cầu đổi. Ghi rõ file, hành vi, rủi ro và test; cập nhật `docs/TASK_STATE.md` khi bàn giao.
- Chỉ Hardware Controller gọi GPIO. AI không mở ngăn. Không coi lệnh góc servo là xác nhận cửa đã khóa; HC-SR04 không phải interlock chống kẹt. Không đổi pin, góc, ngưỡng, mode hoặc Firestore schema nếu chưa đối chiếu tủ thật.
- Không chạy `APP_MODE=hardware`/`production`, công cụ trong `tools/test_*.py`, hoặc camera thật như test tự động. Chạy `APP_MODE=demo` cho thử UI; demo có thể mở webcam USB nếu người dùng bấm camera.
- Test phần mềm: `.venv/bin/python -m pytest -q tests`. `pytest.ini` chỉ thu thập `tests/`; test phần cứng cần operator tại tủ. Báo kết quả đã chạy, phân biệt mock với hardware/cloud thật.
- Không in, commit hoặc di chuyển tùy tiện `.env`, credential Firebase, ảnh/mẫu mặt hay DB production. Giữ `.env` hiện có khi cài đặt.
