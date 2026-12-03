"""Read-only preflight: dependencies, configuration and optional service access.

Never creates GPIO devices, captures images, moves servos or writes Firebase.
"""
import argparse
import importlib
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gateway.settings import Settings


def main():
    parser = argparse.ArgumentParser(description='Kiểm tra trước khi chạy LockerHub; không điều khiển phần cứng.')
    parser.add_argument('--mode', choices=['demo', 'hardware', 'production'], help='Chế độ cần kiểm tra, không thay đổi .env.')
    parser.add_argument('--connect', action='store_true', help='Chỉ hỏi kết nối/phiên bản pigpiod, không phát lệnh GPIO.')
    parser.add_argument('--firebase', action='store_true', help='Thử đọc 4 ngăn Firestore; không ghi dữ liệu.')
    args = parser.parse_args()
    failures = 0

    def check(label, success, detail=''):
        nonlocal failures
        print(f'{"OK" if success else "THIẾU/LỖI"}: {label}' + (f' · {detail}' if detail else ''))
        if not success:
            failures += 1

    try:
        settings = Settings(**({'mode': args.mode} if args.mode else {}))
    except Exception as exc:
        print(f'Cấu hình chưa hợp lệ: {exc}')
        return 1
    print(f'LockerHub · kiểm tra {settings.mode} · {settings.locker}')
    print(f'Servo: mở {settings.open_angle:g}°, đóng {settings.closed_angle:g}°, tốc độ đặt {settings.speed_percent:g}%.')
    print(f'Tự đóng theo cảm biến: {"bật trong demo" if settings.auto_close_active else "tắt ở mode thật"}; cấu hình tham khảo dưới {settings.auto_distance:g} cm trong {settings.auto_hold:g}s.')
    common = ['fastapi', 'uvicorn', 'dotenv', 'firebase_admin.auth', 'firebase_admin.firestore']
    production = ['gpiozero', 'pigpio', 'cv2', 'numpy', 'dlib', 'face_recognition', 'face_recognition_models']
    for name in common + (production if settings.mode == 'production' else ['gpiozero', 'pigpio', 'cv2'] if settings.mode == 'hardware' else []):
        try:
            importlib.import_module(name)
            check(name, True)
        except Exception:
            check(name, False, 'không import được trong Python đang chạy')

    if settings.mode == 'hardware':
        print('TEST GPIO THẬT: dữ liệu thử và tài khoản thử; xác thực khuôn mặt cục bộ, không ghi Firebase.')
        check(f'Camera {settings.camera_source}', Path(settings.camera_device or f'/dev/video{settings.camera}').exists(), 'chỉ kiểm tra node, chưa xác nhận stream')
        if settings.start_angles is None:
            print('Chưa có SERVO_START_ANGLES: lệnh đầu mỗi servo chưa giới hạn tốc độ.')

    if settings.mode == 'production':
        for key in ('FIREBASE_WEB_API_KEY', 'FIREBASE_AUTH_DOMAIN', 'FIREBASE_PROJECT_ID'):
            value = os.getenv(key, '')
            check(key, bool(value) and not value.startswith(('YOUR', 'your-')), 'chỉ kiểm tra đã điền, không in giá trị')
        credential = Path(os.getenv('GOOGLE_APPLICATION_CREDENTIALS', '/nonexistent'))
        try:
            data = json.loads(credential.read_text())
            valid = all(data.get(key) for key in ('project_id', 'client_email', 'private_key'))
            check('Credential Firebase Admin', valid, 'có cấu trúc service account')
            project = os.getenv('FIREBASE_PROJECT_ID', '')
            if project:
                check('Credential và Web app cùng project', data.get('project_id') == project)
        except Exception:
            check('Credential Firebase Admin', False, 'file chưa có hoặc JSON không hợp lệ')
        check(f'Camera {settings.camera_source}', Path(settings.camera_device or f'/dev/video{settings.camera}').exists(), 'chỉ kiểm tra node thiết bị, chưa mở camera')
        samples = len(list(settings.face_dir.glob('*.npy'))) if settings.face_dir.is_dir() else 0
        check('Mẫu khuôn mặt', samples > 0, f'{samples} mẫu; cần provision đúng UID cư dân')
        if settings.start_angles is None:
            print('CHÚ Ý: chưa khai báo SERVO_START_ANGLES; lệnh đầu mỗi servo chưa giới hạn tốc độ. Chỉ điền sau khi kiểm tra góc thực tế.')

    if args.connect:
        try:
            import pigpio
            connection = pigpio.pi(os.getenv('PIGPIO_ADDR', '127.0.0.1'))
            try:
                check('Kết nối pigpiod', bool(connection.connected))
                if connection.connected:
                    print('Phiên bản pigpiod:', connection.get_pigpio_version())
            finally:
                connection.stop()
        except Exception:
            check('Kết nối pigpiod', False, 'kiểm tra daemon và PIGPIO_ADDR')
    if args.firebase:
        try:
            import firebase_admin
            from firebase_admin import firestore
            if not firebase_admin._apps:
                firebase_admin.initialize_app()
            root = firestore.client().collection('lockers').document(settings.locker)
            slots = [root.collection('slots').document(str(i)).get(timeout=10).to_dict() for i in range(4)]
            check('Đọc 4 ngăn Firestore', all(slot and slot.get('id') == i for i, slot in enumerate(slots)))
            print('Giao dịch đang giữ:', sum(bool(slot and slot.get('phase')) for slot in slots))
        except Exception:
            check('Đọc Firestore', False, 'kiểm tra credential, IAM, mạng và provision init; không in nội dung khóa')
    print(f'Kết quả: {failures} mục cần xử lý.' if failures else 'Đủ các mục đã kiểm tra. Tiếp tục nghiệm thu luồng chính theo hướng dẫn.')
    return 1 if failures else 0


if __name__ == '__main__':
    raise SystemExit(main())
