"""Trusted CLI for provisioning and physical reconciliation; never a public API."""
import argparse
import os

from .settings import Settings
from .store import FirestoreStore, empty_slot
from .faces import face_path


def main():
    parser = argparse.ArgumentParser(description='LockerHub · công cụ quản trị Firebase')
    sub = parser.add_subparsers(dest='command', required=True)
    sub.add_parser('init', help='Tạo ngăn còn thiếu, không ghi đè dữ liệu')
    user = sub.add_parser('user', help='Gán claims cho UID đã tạo trong Firebase Authentication')
    user.add_argument('uid')
    user.add_argument('role', choices=['admin', 'resident', 'viewer'])
    user.add_argument('--apt')
    user.add_argument('--name', default='')
    user.add_argument('--portrait', help='Ảnh một khuôn mặt có sự đồng ý của cư dân')
    repair = sub.add_parser('reconcile', help='Chỉ dùng sau khi kiểm tra tủ thật')
    repair.add_argument('slot', type=int, choices=range(1, 5))
    repair.add_argument('outcome', choices=['stored', 'empty', 'waiting'])
    repair.add_argument('--operator', required=True)
    repair.add_argument('--reason', required=True)
    repair.add_argument('--physically-checked', action='store_true', required=True)
    args = parser.parse_args()
    settings = Settings()
    import firebase_admin
    from firebase_admin import auth, firestore
    if not firebase_admin._apps:
        firebase_admin.initialize_app()
    if args.command == 'init':
        db = firestore.client()
        for i in range(4):
            ref = db.collection('lockers').document(settings.locker).collection('slots').document(str(i))
            from google.api_core.exceptions import AlreadyExists
            try:
                ref.create(empty_slot(i))
                print(f'Đã tạo ngăn {i + 1:02d}')
            except AlreadyExists:
                print(f'Giữ nguyên ngăn {i + 1:02d} đã tồn tại')
    elif args.command == 'user':
        if args.role == 'resident' and not args.apt:
            parser.error('Cư dân cần --apt.')
        existing = auth.get_user(args.uid)
        claims = dict(existing.custom_claims or {})
        claims.update(role=args.role, locker=settings.locker, apt=args.apt or '')
        if args.portrait:
            import face_recognition
            import numpy as np
            image = face_recognition.load_image_file(args.portrait)
            encodings = face_recognition.face_encodings(image)
            if len(encodings) != 1:
                parser.error('Ảnh cần chứa đúng một khuôn mặt.')
            settings.face_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
            path = face_path(settings.face_dir, args.uid)
            np.save(path, encodings[0], allow_pickle=False)
            os.chmod(path, 0o600)
        auth.set_custom_user_claims(args.uid, claims)
        if args.name:
            auth.update_user(args.uid, display_name=args.name)
        print('Đã cấp quyền. Người dùng cần đăng xuất và đăng nhập lại.')
    else:
        if not args.reason.strip() or not args.operator.strip():
            parser.error('Cần tên người xử lý và lý do đối soát.')
        FirestoreStore(settings.locker).reconcile(args.slot - 1, args.outcome, args.operator, args.reason)
        print('Đã cập nhật đồng thời vận đơn, ngăn và nhật ký đối soát.')


if __name__ == '__main__':
    main()
