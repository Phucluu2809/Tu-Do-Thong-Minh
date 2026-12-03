"""Trusted CLI to create Firebase resident/admin accounts with normal claims.

Run with the project's venv from the repository root. No GPIO or camera access.
Passwords are entered interactively and are never written to a file.
"""
import argparse
import getpass
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


def create_account(auth, *, email, password, name, apt, locker, role='resident'):
    role = 'resident' if role == 'user' else role
    if role not in ('resident', 'admin'):
        raise ValueError('Quyền chỉ nhận user, resident hoặc admin.')
    apt = apt.strip().upper() if role == 'resident' else ''
    if role == 'resident' and not apt:
        raise ValueError('Khách hàng cần căn hộ --apt.')
    user = auth.create_user(email=email, password=password, display_name=name)
    try:
        auth.set_custom_user_claims(user.uid, {
            'role': role, 'apt': apt, 'locker': locker,
        })
    except Exception:
        try:
            auth.delete_user(user.uid)
        except Exception:
            raise RuntimeError(
                'Gán quyền và thu hồi tài khoản đều thất bại. '
                f'Kiểm tra/xóa UID {user.uid} trong Firebase Console.'
            ) from None
        raise RuntimeError('Gán quyền thất bại; đã xóa tài khoản vừa tạo.') from None
    return user.uid


def main():
    parser = argparse.ArgumentParser(description='Tạo tài khoản user/admin trên Firebase thật bằng quyền quản trị của Pi.')
    parser.add_argument('--email', required=True)
    parser.add_argument('--role', choices=('user', 'resident', 'admin'), default='user',
                        help='user/resident = khách hàng; admin = ban quản lý (mặc định: user)')
    parser.add_argument('--apt', default='', help='Căn hộ, bắt buộc cho user/resident')
    parser.add_argument('--name', default='Tài khoản test')
    args = parser.parse_args()
    email, apt, name = args.email.strip().lower(), args.apt.strip().upper(), args.name.strip()
    role = 'resident' if args.role in ('user', 'resident') else 'admin'
    if not email or not name or (role == 'resident' and not apt):
        parser.error('Email và tên không được trống; user/resident cần --apt.')
    if role == 'admin':
        apt = ''
    from gateway.security import MIN_NEW_PASSWORD_LENGTH, acceptable_password
    from gateway.settings import Settings
    settings = Settings()
    print(f'Tạo tài khoản {role} trên Firebase thật, cụm {settings.locker}: {email} / {apt or "không có căn hộ"}')
    password = getpass.getpass(f'Mật khẩu test (ít nhất {MIN_NEW_PASSWORD_LENGTH} ký tự): ')
    if not acceptable_password(password) or password != getpass.getpass('Nhập lại mật khẩu: '):
        parser.error(f'Dùng mật khẩu từ {MIN_NEW_PASSWORD_LENGTH} ký tự, tránh mật khẩu mẫu và nhập hai lần giống nhau.')
    import firebase_admin
    from firebase_admin import auth
    if not firebase_admin._apps:
        firebase_admin.initialize_app()
    try:
        uid = create_account(auth, email=email, password=password, name=name,
                             apt=apt, locker=settings.locker, role=role)
    except auth.EmailAlreadyExistsError:
        parser.exit(1, 'Email đã tồn tại; không thay mật khẩu hoặc quyền tài khoản cũ.\n')
    except RuntimeError as exc:
        parser.exit(1, str(exc) + '\n')
    except Exception:
        parser.exit(1, 'Không tạo được tài khoản. Kiểm tra kết nối, email và quyền Firebase Admin.\n')
    print(f'Đã tạo: {email}\nUID: {uid}\nQuyền: {role}\nCăn hộ: {apt or "—"}')
    print('Đăng nhập web bằng email và mật khẩu vừa nhập. Mật khẩu không được lưu trong script.')
    print('Dọn test: xóa user trong Firebase Console > Authentication > Users.')
    print('Xóa script không xóa tài khoản, đơn hàng hay mẫu khuôn mặt đã tạo.')


if __name__ == '__main__':
    main()
