"""Check a camera and face match against a local reference portrait.

This is a diagnostic only: it does not save camera frames or control GPIO.
Run from the project root with a portrait containing exactly one face.
"""
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gateway.settings import Settings


def main():
    if len(sys.argv) != 2:
        raise SystemExit(
            "Cách chạy: python tools/test_camera_face.py /duong/dan/anh_chan_dung.jpg"
        )

    portrait = Path(sys.argv[1]).expanduser()
    if not portrait.is_file():
        raise SystemExit(f"Không tìm thấy ảnh tham chiếu: {portrait}")

    try:
        import cv2
        import face_recognition
    except ImportError as exc:
        raise SystemExit(
            f"Thiếu thư viện {exc.name}. Cài opencv-python-headless và face-recognition trong .venv."
        ) from exc

    settings = Settings()
    reference_image = face_recognition.load_image_file(str(portrait))
    reference_encodings = face_recognition.face_encodings(reference_image)
    if len(reference_encodings) != 1:
        raise SystemExit(
            f"Ảnh tham chiếu phải có đúng một khuôn mặt; tìm thấy {len(reference_encodings)}."
        )
    reference = reference_encodings[0]

    camera = cv2.VideoCapture(settings.camera_source)
    if not camera.isOpened():
        camera.release()
        raise SystemExit(
            f"Không mở được camera index {settings.camera_source}; kiểm tra camera, CAMERA_INDEX và quyền truy cập."
        )

    print(f"Camera index: {settings.camera_source}; ngưỡng dự án: {settings.face_threshold:.2f}")
    print("Nhìn thẳng vào camera trong tối đa 15 giây; Ctrl+C để dừng.")
    deadline = time.monotonic() + 15
    consecutive_matches = 0
    frames_read = 0
    try:
        while time.monotonic() < deadline:
            ok, frame = camera.read()
            if not ok or frame is None:
                continue
            frames_read += 1
            rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
            encodings = face_recognition.face_encodings(rgb)
            if len(encodings) == 1:
                distance = float(face_recognition.face_distance([reference], encodings[0])[0])
                matched = distance <= settings.face_threshold
                consecutive_matches = consecutive_matches + 1 if matched else 0
                print(
                    f"Khoảng cách: {distance:.3f} | "
                    f"ngưỡng: {settings.face_threshold:.2f} | "
                    f"{'KHỚP' if matched else 'KHÔNG KHỚP'}",
                    flush=True,
                )
                if consecutive_matches >= 3:
                    print("ĐẠT: khớp liên tiếp 3 frame, theo logic xác thực của dự án.")
                    return
            else:
                consecutive_matches = 0
                print(f"Số khuôn mặt trong frame: {len(encodings)}", flush=True)

        if frames_read == 0:
            raise SystemExit("Camera mở được nhưng không đọc được frame nào.")
        raise SystemExit("CHƯA ĐẠT: không khớp liên tiếp 3 frame trong 15 giây.")
    finally:
        camera.release()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nĐã dừng kiểm tra.")
