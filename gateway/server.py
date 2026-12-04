import ipaddress
import base64
import binascii
import json
import os
import logging
import re
import secrets
import threading
import tempfile
import time
import uuid
from pathlib import Path
from contextlib import asynccontextmanager
from typing import Literal
from starlette.concurrency import run_in_threadpool

from fastapi import Depends, FastAPI, Request
from fastapi.responses import JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, SecretStr
from fastapi.exceptions import RequestValidationError
from fastapi.exception_handlers import request_validation_exception_handler

from .domain import LockerService, Problem, ScanCancelled, normalize
from .faces import DemoFaces, LocalFaces
from .hardware import PiHardware, SimulatedHardware
from .settings import ROOT, Settings
from .store import FirestoreStore, MemoryStore
from backend.app.repositories.sqlite import SQLiteStore
from backend.app.sync.outbox import FirestorePublisher, OutboxWorker
from .camera import LocalQRScanner, PiCameraPreview
from ai.camera.capture import ScanPreview
from .button_logging import button_log, quiet_access_logs
from .security import MIN_NEW_PASSWORD_LENGTH, LoginLimit, acceptable_password, firebase_password_token
from .station_access import StationAccess, publish_cloud_heartbeat
from .privacy import DataProtection, RetentionWorker
from .ota_state import read_json, update_lock

logger = logging.getLogger('lockerhub')
HARDWARE_TEST_FACE_DIR = Path(tempfile.gettempdir()) / 'lockerhub-hardware-test-faces'


class CodeInput(BaseModel):
    code: str = Field(min_length=3, max_length=64)


class PasswordLoginInput(BaseModel):
    email: str = Field(min_length=3, max_length=254)
    password: SecretStr = Field(min_length=1, max_length=256)


class StationAutoInput(BaseModel):
    sequence: int = Field(ge=1)


class ScanModeInput(BaseModel):
    mode: Literal['qr', 'face']

class PickupOTPInput(BaseModel):
    code: SecretStr = Field(min_length=8, max_length=8)


class RemoteSlotInput(BaseModel):
    slot: int = Field(ge=1, le=4)


class RemoteApprovalInput(BaseModel):
    physically_checked: bool


class FinishInput(BaseModel):
    ticket: str = Field(min_length=32, max_length=128)
    clearance_confirmed: bool = False


class DemoInput(BaseModel):
    role: str


class DevResetInput(BaseModel):
    confirmation: str
    physically_checked: bool = False


class DemoClearanceInput(BaseModel):
    ticket: str = Field(min_length=32, max_length=128)
    blocked: bool


class ServoTestInput(BaseModel):
    slot: int = Field(ge=1, le=4)
    action: Literal['open', 'close']
    clearance_confirmed: bool = False
    observed_position: Literal['open', 'closed'] | None = None


class ClosedReferenceInput(BaseModel):
    slot: int = Field(ge=1, le=4)
    physically_checked: bool = False


class AdminOrderInput(BaseModel):
    code: str = Field(min_length=3, max_length=64)
    recipient: str = Field(min_length=1, max_length=320)
    note: str = Field(default='', max_length=1000)


class AdminAccountInput(BaseModel):
    name: str = Field(min_length=1, max_length=100)
    email: str = Field(min_length=3, max_length=254)
    apt: str = Field(min_length=1, max_length=50)
    password: str = Field(min_length=MIN_NEW_PASSWORD_LENGTH, max_length=128)


class AdminOrderUpdate(BaseModel):
    recipient: str = Field(min_length=1, max_length=320)
    note: str = Field(default='', max_length=1000)
    version: str = Field(min_length=1, max_length=100)


class AdminOrderDelete(BaseModel):
    version: str = Field(min_length=1, max_length=100)


class AdminReconcileInput(BaseModel):
    outcome: Literal['stored', 'empty', 'waiting']
    version: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=5, max_length=500)
    physically_checked: bool = False


class AdminRecoverEmptyInput(BaseModel):
    slot: int = Field(ge=1, le=4)
    expected_code: str = Field(default='', max_length=64)
    version: str = Field(default='', max_length=100)
    reason: str = Field(min_length=5, max_length=500)
    physically_checked: bool = False
    clearance_confirmed: bool = False
    request_id: uuid.UUID
    observed_position: Literal['open', 'closed'] | None = None


class AdminReviewInput(BaseModel):
    resolution: Literal['done', 'cancelled']
    version: str = Field(min_length=1, max_length=100)
    reason: str = Field(min_length=5, max_length=500)
    case_checked: bool = False


def create_app(settings=None, store=None, hardware=None, faces=None):
    quiet_access_logs()
    settings = settings or Settings()
    ota_directory = os.getenv('LOCKERHUB_OTA_ROOT')
    ota_root = Path(ota_directory) if ota_directory else None
    version_file = ROOT / 'VERSION'
    app_version = version_file.read_text().strip() if version_file.is_file() else '2026.12.03-compliance.1'
    @asynccontextmanager
    async def lifespan(app):
        protection = DataProtection.from_env() if settings.mode == 'production' else None
        if settings.mode == 'production' and os.getenv('LOCKERHUB_REQUIRE_DATA_PROTECTION') == '1' and not protection:
            raise RuntimeError('Thiếu LOCKERHUB_DATA_KEY cho cấu hình production bắt buộc mã hóa.')
        if store is not None:
            selected_store = store
        elif settings.storage_backend == 'sqlite':
            if settings.mode == 'production' and not settings.sqlite_path.is_file():
                raise RuntimeError('Production SQLite chưa được migration; không khởi tạo DB trống.')
            selected_store = SQLiteStore(settings.sqlite_path, mode=settings.mode, locker=settings.locker,
                                         protection=protection)
        else:
            selected_store = (MemoryStore(hardware_test=settings.mode == 'hardware') if settings.mode != 'production'
                              else FirestoreStore(settings.locker, protection=protection))
        sync_worker = None
        if settings.mode == 'production' and isinstance(selected_store, SQLiteStore):
            import firebase_admin
            if not firebase_admin._apps:
                firebase_admin.initialize_app()
            sync_worker = OutboxWorker(selected_store, FirestorePublisher(settings.locker, protection))
        selected_hardware = hardware or (SimulatedHardware(settings, selected_store.slots()) if settings.mode == 'demo' else PiHardware(settings))
        face_directory = HARDWARE_TEST_FACE_DIR if settings.mode == 'hardware' else settings.face_dir
        app.state.face_enrollment = LocalFaces(settings, face_dir=face_directory, protection=protection)
        selected_faces = faces or (DemoFaces() if settings.mode == 'demo' else app.state.face_enrollment)
        data_dir = Path(os.getenv('LOCKERHUB_DATA_DIR', ROOT / 'data'))
        maintenance_dir = (data_dir / 'maintenance' / LockerService.digest(settings.locker)
                           if settings.mode == 'production' and hardware is None else None)
        app.state.service = LockerService(selected_store, selected_hardware, selected_faces, settings,
                                          maintenance_dir=maintenance_dir)
        app.state.scanner = LocalQRScanner(settings)
        app.state.camera_preview = PiCameraPreview(settings)
        app.state.scan_preview = ScanPreview()
        app.state.face_enrollment_lock = threading.Lock()
        retention = (RetentionWorker(selected_store, app.state.face_enrollment, protection,
                                     app.state.face_enrollment_lock)
                     if settings.mode != 'demo' else None)
        app.state.tokens = {}
        app.state.attempts = {}
        app.state.rate_lock = threading.Lock()
        if sync_worker:
            sync_worker.start()
        if retention:
            retention.start()
        app.state.service.start_monitor()
        try:
            yield
        finally:
            try:
                app.state.camera_preview.shutdown()
            finally:
                app.state.service.stop_monitor()
                if sync_worker:
                    sync_worker.stop()
                if retention:
                    retention.stop()
                selected_hardware.shutdown()

    app = FastAPI(title='LockerHub Gateway', docs_url=None, redoc_url=None, openapi_url=None, lifespan=lifespan)
    app.state.settings = settings
    login_limit = LoginLimit()
    device_key = os.getenv('LOCKERHUB_DEVICE_KEY', '')
    heartbeat_key = os.getenv('LOCKERHUB_HEARTBEAT_KEY', '')
    heartbeat_enabled = len(heartbeat_key) >= 32 and heartbeat_key != device_key
    cloud_heartbeat_enabled = settings.mode == 'production' and os.getenv('LOCKERHUB_HEARTBEAT_FIRESTORE') == '1'
    remote_enabled = settings.mode == 'demo' or (
        settings.mode == 'production' and os.getenv('LOCKERHUB_REMOTE_REQUESTS') == '1')
    access = StationAccess()

    @app.exception_handler(Problem)
    async def problem_handler(request, exc):
        return JSONResponse({'detail': exc.message}, status_code=exc.status)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(request, exc):
        if request.url.path in ('/api/auth/login', '/api/admin/accounts', '/api/station/pickup-account',
                               '/api/station/pickup-otp'):
            return JSONResponse({'detail': 'Thông tin tài khoản không hợp lệ.'}, status_code=422)
        return await request_validation_exception_handler(request, exc)

    @app.middleware('http')
    async def headers(request, call_next):
        if ota_root and request.method not in ('GET', 'HEAD', 'OPTIONS'):
            with update_lock(ota_root) as acquired:
                if acquired and not (ota_root / 'pending.json').exists():
                    response = await call_next(request)
                else:
                    response = JSONResponse({'detail': 'Tủ đang chuyển phiên bản. Vui lòng thử lại.'}, status_code=503)
        else:
            response = await call_next(request)
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'same-origin'
        response.headers['X-Frame-Options'] = 'DENY'
        response.headers['Permissions-Policy'] = 'camera=(self), microphone=(), geolocation=()'
        if request.url.path.startswith('/api/') or request.url.path == '/config.js':
            response.headers['Cache-Control'] = 'no-store'
        response.headers['Content-Security-Policy'] = (
            "default-src 'self'; script-src 'self'; "
            "style-src 'self'; img-src 'self' data:; media-src 'self' blob:; "
            "connect-src 'self'; frame-src 'none'; object-src 'none'; base-uri 'self'; frame-ancestors 'none'"
        )
        return response

    def current_user(request: Request):
        header = request.headers.get('authorization', '')
        if not header.startswith('Bearer '):
            raise Problem('Vui lòng đăng nhập để tiếp tục.', 401)
        return user_for_token(header[7:])

    def user_for_token(token):
        if settings.mode != 'production':
            user = app.state.tokens.get(token)
            if not user or user['expires'] < time.time():
                raise Problem('Phiên đăng nhập đã hết hạn.', 401)
        else:
            from firebase_admin import auth
            try:
                user = auth.verify_id_token(token, check_revoked=True)
            except Exception as exc:
                raise Problem('Phiên đăng nhập không hợp lệ hoặc đã hết hạn.', 401) from exc
        if user.get('role') not in ('admin', 'resident', 'viewer') or user.get('locker') != settings.locker:
            raise Problem('Tài khoản chưa được cấp quyền cho cụm tủ này.', 403)
        if user['role'] == 'resident' and not user.get('apt'):
            raise Problem('Tài khoản chưa được gán căn hộ.', 403)
        return {k: user.get(k, '') for k in ('uid', 'role', 'apt', 'locker', 'email', 'name')}

    def station_access(request: Request):
        try:
            loopback = ipaddress.ip_address(request.client.host).is_loopback
        except (ValueError, AttributeError):
            loopback = False
        if not loopback or str(request.base_url).rstrip('/') != settings.station_origin or request.headers.get('origin') != settings.station_origin:
            raise Problem('Thao tác này chỉ được thực hiện trên máy trạm tại sảnh.', 403)
        if request.headers.get('sec-fetch-site') not in (None, 'same-origin'):
            raise Problem('Nguồn yêu cầu không hợp lệ.', 403)
        if request.headers.get('x-device-key') is not None or request.headers.get('x-heartbeat-key') is not None:
            raise Problem('Thông tin xác thực thiết bị chỉ dùng để đọc trạng thái.', 403)
        if request.headers.get('authorization') and current_user(request)['role'] == 'viewer':
            raise Problem('Tài khoản chỉ xem không có quyền thao tác tại trạm.', 403)

    def station(request: Request):
        station_access(request)
        # Limit attempts at the local station, including face matching.
        with app.state.rate_lock:
            recent = [t for t in app.state.attempts.get('station', []) if t > time.monotonic() - 60]
            if len(recent) >= 20:
                raise Problem('Quá nhiều yêu cầu. Vui lòng chờ một phút.', 429)
            recent.append(time.monotonic())
            app.state.attempts['station'] = recent

    @app.get('/config.js')
    def config():
        return Response('window.LOCKER_CONFIG = ' + json.dumps(settings.public(), ensure_ascii=True) + ';', media_type='application/javascript')

    def password_token(data, request):
        email = data.email.strip().lower()
        login_limit.check(request.client.host if request.client else 'local', email)
        return firebase_password_token(
            os.getenv('FIREBASE_WEB_API_KEY', ''), email, data.password.get_secret_value(),
        )

    @app.post('/api/auth/login')
    def password_login(data: PasswordLoginInput, request: Request):
        if settings.mode != 'production':
            raise Problem('Dùng đăng nhập mô phỏng.', 404)
        return {'token': password_token(data, request)}

    @app.get('/api/device/status')
    def device_status(request: Request):
        if len(device_key) < 32:
            raise Problem('Kênh trạng thái thiết bị chưa bật.', 404)
        if not secrets.compare_digest(request.headers.get('x-device-key', '').encode(), device_key.encode()):
            raise Problem('Thông tin xác thực thiết bị không hợp lệ.', 401)
        telemetry = app.state.service.diagnostics()
        return {'locker': settings.locker, 'mode': settings.mode, 'stale': telemetry['stale'],
                'slots': [{'slot': s['slot'], 'occupancy': s['occupancy']} for s in telemetry['slots']]}

    @app.get('/api/health')
    def health():
        service = getattr(app.state, 'service', None)
        store = getattr(service, 'store', None)
        result = {'status': 'ok', 'version': app_version, 'mode': settings.mode, 'locker': settings.locker,
                'storage': 'sqlite' if isinstance(store, SQLiteStore) else 'legacy',
                'doorVerification': 'unavailable', 'deviceHeartbeat': access.connection(heartbeat_enabled),
                'syncPending': store.outbox_pending() if isinstance(store, SQLiteStore) else None}
        if ota_root:
            result['otaReady'] = bool(service and service.ready_for_update())
        return result

    @app.post('/api/device/heartbeat')
    def device_heartbeat(request: Request):
        if not heartbeat_enabled:
            raise Problem('Kênh heartbeat chưa cấu hình.', 404)
        if not secrets.compare_digest(request.headers.get('x-heartbeat-key', '').encode(), heartbeat_key.encode()):
            raise Problem('Thông tin xác thực heartbeat không hợp lệ.', 401)
        access.record_heartbeat()
        if cloud_heartbeat_enabled and access.allow_cloud_heartbeat():
            try:
                publish_cloud_heartbeat(settings.locker)
            except Exception:
                logger.exception('Không gửi được heartbeat lên Firestore.')
                raise Problem('Chưa cập nhật được heartbeat Cloud.', 503) from None
        return {'status': 'ok'}

    @app.post('/api/demo/login')
    def demo_login(data: DemoInput):
        if settings.mode == 'production':
            raise Problem('Không tìm thấy đường dẫn.', 404)
        if data.role not in ('admin', 'resident', 'viewer'):
            raise Problem('Vai trò không hợp lệ.', 422)
        token = secrets.token_urlsafe(32)
        user = dict(uid='demo-' + data.role, role=data.role, apt='A-0601' if data.role == 'resident' else '',
                    locker=settings.locker, name='Minh Anh' if data.role == 'resident' else 'Ban quản lý',
                    email=f'{data.role}@lockerhub.demo', expires=time.time() + 3600)
        # Bound ephemeral demo sessions.
        with app.state.rate_lock:
            app.state.tokens = {k: v for k, v in app.state.tokens.items() if v['expires'] > time.time()}
            if len(app.state.tokens) >= 100:
                raise Problem('Đã đạt giới hạn phiên mô phỏng.', 429)
            app.state.tokens[token] = user
        return {'token': token, 'user': {k: v for k, v in user.items() if k != 'expires'}}

    @app.get('/api/me')
    def me(user=Depends(current_user)):
        return user

    def face_user(user=Depends(current_user)):
        if user['role'] != 'resident':
            raise Problem('Chỉ cư dân đăng ký khuôn mặt cho chính tài khoản của mình.', 403)
        if settings.mode == 'demo':
            raise Problem('Đăng ký khuôn mặt chỉ bật trong hardware hoặc production.', 409)
        return user

    @app.get('/api/face')
    def face_status(user=Depends(face_user)):
        return app.state.face_enrollment.status(user['uid'])

    @app.delete('/api/face')
    def delete_face(user=Depends(face_user)):
        with app.state.face_enrollment_lock:
            return app.state.face_enrollment.delete(user['uid'])

    def enroll_face(user, source):
        # Bound expensive biometric requests and avoid concurrent replacement.
        if not app.state.face_enrollment_lock.acquire(blocking=False):
            raise Problem('Có lượt đăng ký khuôn mặt đang xử lý. Vui lòng chờ.')
        try:
            with app.state.rate_lock:
                key = 'face:' + user['uid']
                recent = [t for t in app.state.attempts.get(key, []) if t > time.monotonic() - 60]
                if len(recent) >= 5:
                    raise Problem('Đã thử đăng ký mặt nhiều lần. Chờ một phút rồi thử lại.', 429)
                app.state.attempts[key] = recent + [time.monotonic()]
            return source()
        except Problem:
            raise
        except Exception as exc:
            logger.exception('Face enrollment failed')
            raise Problem('Không lưu được mẫu mặt. Kiểm tra thư viện nhận diện và quyền ghi thư mục mẫu trên Pi.', 503) from exc
        finally:
            app.state.face_enrollment_lock.release()

    async def read_face_photo(request):
        # Read a bounded JSON payload; never accept a client-supplied UID/path.
        body = bytearray()
        async for chunk in request.stream():
            body.extend(chunk)
            if len(body) > 2900000:
                raise Problem('Ảnh quá lớn. Chọn ảnh dưới 2 MB.', 413)
        try:
            payload = json.loads(body)
            encoded = payload['image']
            if not isinstance(encoded, str):
                raise ValueError()
            photo = base64.b64decode(encoded, validate=True)
        except (ValueError, KeyError, TypeError, binascii.Error):
            raise Problem('Dữ liệu ảnh không hợp lệ.', 422)
        if not photo or len(photo) > 2097152:
            raise Problem('Chọn ảnh JPG/PNG từ 1 byte đến 2 MB.', 413)
        return photo

    @app.get('/api/face/portrait')
    def account_portrait(user=Depends(face_user)):
        with app.state.face_enrollment_lock:
            photo = app.state.face_enrollment.portrait(user['uid'])
        return {'image': base64.b64encode(photo).decode('ascii') if photo else None}

    @app.put('/api/face/portrait')
    async def save_account_portrait(request: Request, user=Depends(face_user)):
        photo = await read_face_photo(request)
        return await run_in_threadpool(enroll_face, user, lambda: app.state.face_enrollment.save_portrait(user['uid'], photo))

    @app.delete('/api/face/portrait')
    def delete_account_portrait(user=Depends(face_user)):
        with app.state.face_enrollment_lock:
            return app.state.face_enrollment.delete_portrait(user['uid'])

    @app.post('/api/face/photo')
    async def face_photo(request: Request, user=Depends(face_user)):
        photo = await read_face_photo(request)
        return await run_in_threadpool(enroll_face, user, lambda: app.state.face_enrollment.enroll_photo(user['uid'], photo))

    @app.post('/api/station/face/capture', dependencies=[Depends(station)])
    def face_capture(user=Depends(face_user)):
        with app.state.service.lock:
            if any(s['phase'] for s in app.state.service.store.slots()):
                raise Problem('Hoàn tất lượt giao nhận trước khi đăng ký mặt bằng camera.')
            return enroll_face(user, lambda: app.state.face_enrollment.enroll_camera(user['uid']))

    @app.get('/api/state')
    def state(user=Depends(current_user)):
        if user['role'] == 'viewer':
            telemetry = app.state.service.diagnostics()
            return {'orders': [], 'events': [], 'slots': [
                {'id': s['slot'] - 1, 'occupancy': 'unknown' if telemetry['stale'] else s['occupancy']}
                for s in telemetry['slots']
            ]}
        data = app.state.service.state(user)
        if user['role'] == 'admin':
            # Never expose the hash of the active station capability to dashboards.
            for slot in data['slots']:
                slot.pop('ticketHash', None)
        return data

    @app.post('/api/register', status_code=201)
    def register(data: CodeInput, user=Depends(current_user)):
        if user['role'] != 'resident':
            raise Problem('Chỉ cư dân có thể đăng ký vận đơn.', 403)
        return app.state.service.store.register(data.code, user)

    def admin_user(user=Depends(current_user)):
        if user['role'] != 'admin':
            raise Problem('Chỉ quản trị viên được quản lý đơn hàng.', 403)
        return user

    @app.get('/api/admin/ota', dependencies=[Depends(admin_user)])
    def ota_status():
        state = read_json(ota_root / 'status.json') if ota_root else {}
        return {**state, 'enabled': ota_root is not None, 'running': app_version}

    @app.post('/api/admin/dev/reset', dependencies=[Depends(station_access)])
    def admin_dev_reset(data: DevResetInput, user=Depends(admin_user)):
        return app.state.service.dev_reset(user['uid'], data.confirmation, data.physically_checked)

    @app.post('/api/admin/accounts', status_code=201, dependencies=[Depends(station)])
    def admin_create_account(data: AdminAccountInput, user=Depends(admin_user)):
        if settings.mode != 'production':
            raise Problem('Chỉ tạo tài khoản Firebase khi hệ thống chạy production.', 409)
        name = data.name.strip()
        email = data.email.strip().lower()
        apt = data.apt.strip().upper()
        if not name or not apt:
            raise Problem('Họ tên và căn hộ không được để trống.', 422)
        if not re.fullmatch(r'[^@\s]+@[^@\s]+\.[^@\s]+', email):
            raise Problem('Email không hợp lệ.', 422)
        if not acceptable_password(data.password):
            raise Problem('Hãy chọn mật khẩu khác mật khẩu mẫu hoặc mật khẩu chỉ lặp một ký tự.', 422)

        from firebase_admin import auth, exceptions as firebase_exceptions
        created = None
        def rollback_created():
            if created is None:
                return
            try:
                auth.delete_user(created.uid)
            except Exception:
                logger.exception('Could not roll back Firebase user after claims failure')
        try:
            created = auth.create_user(email=email, password=data.password, display_name=name)
            claims = {'role': 'resident', 'locker': settings.locker, 'apt': apt}
            auth.set_custom_user_claims(created.uid, claims)
        except auth.EmailAlreadyExistsError as exc:
            raise Problem('Email này đã có tài khoản Firebase.', 409) from exc
        except (firebase_exceptions.InvalidArgumentError, ValueError) as exc:
            rollback_created()
            raise Problem('Thông tin tài khoản không hợp lệ. Mật khẩu phải có ít nhất 6 ký tự.', 422) from exc
        except Exception as exc:
            rollback_created()
            logger.exception('Could not create resident Firebase account')
            raise Problem('Không tạo được tài khoản Firebase. Kiểm tra kết nối và quyền service account.', 503) from exc
        return {
            'uid': created.uid,
            'email': email,
            'name': name,
            'apt': apt,
            'role': 'resident',
            'locker': settings.locker,
        }

    def resolve_resident(identifier):
        identifier = identifier.strip()
        if settings.mode != 'production':
            examples = {'demo-resident': 'A-0601', 'demo-other': 'B-1202'}
            if identifier == 'resident@lockerhub.demo':
                identifier = 'demo-resident'
            if identifier not in examples:
                raise Problem('Dùng UID mẫu demo-resident hoặc demo-other.', 422)
            return {'uid': identifier, 'apt': examples[identifier]}
        from firebase_admin import auth
        try:
            resident = auth.get_user_by_email(identifier) if '@' in identifier else auth.get_user(identifier)
        except (auth.UserNotFoundError, ValueError) as exc:
            raise Problem('Không tìm thấy cư dân theo email/UID đã nhập.', 422) from exc
        except Exception as exc:
            logger.exception('Could not resolve order recipient')
            raise Problem('Không kiểm tra được tài khoản cư dân. Kiểm tra kết nối Firebase rồi thử lại.', 503) from exc
        claims = resident.custom_claims or {}
        if resident.disabled or claims.get('role') != 'resident' or claims.get('locker') != settings.locker or not claims.get('apt'):
            raise Problem('Người nhận phải là cư dân đang hoạt động, có căn hộ và quyền ở cụm tủ này.', 422)
        return {'uid': resident.uid, 'apt': claims['apt']}

    @app.get('/api/admin/orders', dependencies=[Depends(admin_user)])
    def admin_orders():
        return {'orders': app.state.service.store.orders()}

    @app.get('/api/admin/orders/{code}', dependencies=[Depends(admin_user)])
    def admin_order(code: str):
        code = normalize(code)
        order = app.state.service.store.order(code)
        if not order:
            raise Problem('Không tìm thấy đơn hàng.', 404)
        slot = next((s['id'] for s in app.state.service.store.slots() if code in (s['code'], s['pending'])), None)
        return {'order': order, 'slot': slot}

    @app.post('/api/admin/orders', status_code=201)
    def admin_create_order(data: AdminOrderInput, user=Depends(admin_user)):
        return app.state.service.store.admin_create(data.code, resolve_resident(data.recipient), data.note, user['uid'])

    @app.patch('/api/admin/orders/{code}')
    def admin_update_order(code: str, data: AdminOrderUpdate, user=Depends(admin_user)):
        return app.state.service.store.admin_update(code, resolve_resident(data.recipient), data.note, data.version, user['uid'])

    @app.delete('/api/admin/orders/{code}')
    def admin_delete_order(code: str, data: AdminOrderDelete, user=Depends(admin_user)):
        return app.state.service.store.admin_delete(code, data.version, user['uid'])

    @app.post('/api/admin/orders/{code}/reconcile')
    def admin_reconcile_order(code: str, data: AdminReconcileInput, user=Depends(admin_user)):
        return app.state.service.admin_reconcile(
            code, data.outcome, data.version, user['uid'], data.reason, data.physically_checked
        )

    @app.post('/api/admin/lockers/recover-empty', dependencies=[Depends(station)])
    def admin_recover_empty(data: AdminRecoverEmptyInput, user=Depends(admin_user)):
        return app.state.service.admin_recover_empty(
            data.slot, data.expected_code, data.version, user['uid'], data.reason,
            data.physically_checked, data.clearance_confirmed, str(data.request_id),
            data.observed_position)

    @app.get('/api/admin/lockers/live')
    def admin_lockers_live(user=Depends(admin_user)):
        return {**app.state.service.diagnostics(), 'deviceHeartbeat': access.connection(heartbeat_enabled),
                'remoteOpen': {'enabled': remote_enabled, 'requests': access.list_requests()}}

    @app.get('/api/admin/remote-open')
    def remote_requests(user=Depends(admin_user)):
        return {'enabled': remote_enabled, 'requests': access.list_requests()}

    @app.post('/api/admin/remote-open', status_code=202)
    def request_remote_open(data: RemoteSlotInput, user=Depends(admin_user)):
        if not remote_enabled:
            raise Problem('Kênh yêu cầu mở ngăn đang tắt.', 404)
        return access.create_request(data.slot, user['uid'])

    @app.post('/api/station/remote-open/{request_id}', dependencies=[Depends(station)])
    def approve_remote_open(request_id: uuid.UUID, data: RemoteApprovalInput, user=Depends(admin_user)):
        if not remote_enabled:
            raise Problem('Kênh yêu cầu mở ngăn đang tắt.', 404)
        if not data.physically_checked:
            raise Problem('Cần kiểm tra ngăn và vùng cửa trực tiếp trước khi mở.', 422)
        key = request_id.hex
        slot, requested_by = access.claim_request(key)
        try:
            result = app.state.service.open_empty_for_maintenance(slot, key, requested_by, user['uid'])
        except Exception:
            access.finish_request(key, 'failed')
            raise
        access.finish_request(key, 'acknowledged')
        return result

    @app.post('/api/admin/lockers/manual', dependencies=[Depends(station_access)])
    def admin_lockers_manual(data: ServoTestInput, user=Depends(admin_user)):
        return app.state.service.admin_manual_move(data.slot, data.action, data.clearance_confirmed, data.observed_position)

    @app.post('/api/admin/orders/{code}/resolve-review')
    def admin_resolve_review(code: str, data: AdminReviewInput, user=Depends(admin_user)):
        return app.state.service.store.admin_resolve_review(
            code, data.resolution, data.version, user['uid'], data.reason, data.case_checked)

    def run_start(code, phase):
        try:
            if phase == 'pickup':
                return app.state.service.start_pickup_all(code)
            return app.state.service.start(code, phase)
        except Problem:
            raise
        except Exception as exc:
            logger.exception('Station start failed')
            raise Problem('Không thể xử lý giao nhận. Vui lòng liên hệ quản lý.', 503) from exc

    @app.post('/api/station/deposit', dependencies=[Depends(station)])
    def deposit(data: CodeInput):
        return run_start(data.code, 'deposit')

    @app.post('/api/station/pickup', dependencies=[Depends(station)])
    def pickup(data: CodeInput):
        return run_start(data.code, 'pickup')

    @app.post('/api/station/pickup-account', dependencies=[Depends(station)])
    def account_pickup(data: PasswordLoginInput, request: Request):
        if settings.mode != 'production' or not settings.dev_pickup_by_account_enabled:
            raise Problem('Chức năng nhận hàng bằng tài khoản đang tắt.', 404)
        resident = user_for_token(password_token(data, request))
        if resident['role'] != 'resident' or not resident['uid']:
            raise Problem('Vui lòng dùng tài khoản cư dân để nhận hàng.', 403)
        return app.state.service.start_pickup_for_account(resident['uid'])

    @app.post('/api/pickup/otp')
    def issue_pickup_otp(user=Depends(current_user)):
        if user['role'] != 'resident':
            raise Problem('Chỉ cư dân có thể cấp mã nhận hàng.', 403)
        if not app.state.service.has_pickup(user['uid']):
            raise Problem('Bạn chưa có đơn đang chờ nhận.', 404)
        return access.issue_code(user['uid'])

    @app.post('/api/station/pickup-otp', dependencies=[Depends(station)])
    def redeem_pickup_otp(data: PickupOTPInput):
        code = data.code.get_secret_value()
        if not re.fullmatch(r'[0-9]{8}', code):
            raise Problem('Mã nhận hàng phải gồm 8 chữ số.', 422)
        uid = access.consume_code(code)
        return app.state.service.start_pickup_for_account(uid)

    def station_scan_error(mode, sequence, error):
        if isinstance(error, ScanCancelled) and app.state.service.station_scan_expired(sequence):
            instruction = ('Đưa mã QR vào giữa khung rồi nhấn lại nút QR.' if mode == 'QR'
                           else 'Nhìn thẳng camera rồi nhấn lại nút quét mặt.')
            error = Problem(f'Đã hết thời gian quét. {instruction}', 422)
        button_log.info('%s SCAN_STOP: status=%d reason=%s', mode, error.status, error.message)
        return error

    @app.post('/api/station/pickup-face', dependencies=[Depends(station)])
    def automatic_pickup(data: StationAutoInput):
        try:
            app.state.service.require_station_button('face', data.sequence)
            button_log.info('FACE SCAN_START: sequence=%d; dang mo camera nhan dien', data.sequence)
            app.state.scan_preview.begin(data.sequence)
            return app.state.service.identify_and_pickup(data.sequence,
                on_frame=lambda frame: app.state.scan_preview.publish(data.sequence, frame))
        except Problem as exc:
            raise station_scan_error('FACE', data.sequence, exc)
        finally:
            app.state.scan_preview.finish(data.sequence)
            button_log.info('FACE SCAN_END: sequence=%d', data.sequence)

    @app.post('/api/station/scan-mode', dependencies=[Depends(station)])
    def select_scan_mode(data: ScanModeInput):
        return app.state.service.request_scan_mode(data.mode)

    @app.post('/api/station/deposit-qr', dependencies=[Depends(station)])
    def automatic_deposit(data: StationAutoInput):
        if settings.mode == 'demo':
            raise Problem('Quét nút tự động cần hardware hoặc production.', 409)
        if any(s['phase'] for s in app.state.service.store.slots()):
            raise Problem('Hoàn tất lượt giao nhận hiện tại trước khi quét tiếp.')
        guard = app.state.service.station_cancel_guard('qr', data.sequence)
        try:
            app.state.service.require_station_button('qr', data.sequence)
            button_log.info('QR SCAN_START: sequence=%d; dang mo camera doc ma', data.sequence)
            app.state.scan_preview.begin(data.sequence)
            result = app.state.scanner.scan(cancelled=guard,
                on_frame=lambda frame: app.state.scan_preview.publish(data.sequence, frame))
            return app.state.service.start_scanned_deposit(result['code'], guard)
        except Problem as exc:
            raise station_scan_error('QR', data.sequence, exc)
        finally:
            app.state.scan_preview.finish(data.sequence)
            button_log.info('QR SCAN_END: sequence=%d', data.sequence)

    @app.post('/api/station/scan-preview', dependencies=[Depends(station_access)])
    def automatic_scan_preview(data: StationAutoInput):
        return app.state.scan_preview.snapshot(data.sequence)

    @app.post('/api/station/complete', dependencies=[Depends(station)])
    def complete(data: FinishInput):
        return app.state.service.finish(data.ticket, clearance_confirmed=data.clearance_confirmed)

    @app.post('/api/station/reopen', dependencies=[Depends(station)])
    def reopen(data: FinishInput):
        return app.state.service.reopen(data.ticket)

    @app.post('/api/station/status', dependencies=[Depends(station_access)])
    def operation_status(data: FinishInput):
        return app.state.service.operation_status(data.ticket)

    @app.post('/api/station/diagnostics', dependencies=[Depends(station_access)])
    def diagnostics():
        return app.state.service.diagnostics()

    @app.post('/api/station/input', dependencies=[Depends(station_access)])
    def station_input():
        return app.state.service.consume_station_input()

    @app.post('/api/station/servo-test', dependencies=[Depends(station)])
    def servo_test(data: ServoTestInput):
        return app.state.service.diagnostic_move(data.slot, data.action)

    @app.post('/api/station/servo-reference', dependencies=[Depends(station)])
    def servo_reference(data: ClosedReferenceInput, user=Depends(admin_user)):
        return app.state.service.confirm_closed_reference(data.slot, data.physically_checked)

    @app.post('/api/demo/parcel', dependencies=[Depends(station)])
    def demo_parcel(data: FinishInput):
        return app.state.service.demo_parcel(data.ticket)

    @app.post('/api/demo/clearance', dependencies=[Depends(station)])
    def demo_clearance(data: DemoClearanceInput):
        return app.state.service.demo_clearance(data.ticket, data.blocked)

    @app.post('/api/station/scan', dependencies=[Depends(station)])
    def scan_qr():
        if settings.mode == 'demo':
            raise Problem('Demo dùng nút Bật webcam Pi hoặc nhập mã mẫu.', 409)
        if any(slot['phase'] for slot in app.state.service.store.slots()):
            raise Problem('Hãy hoàn tất lượt giao nhận hiện tại trước khi quét kiện tiếp theo.')
        try:
            result = app.state.scanner.scan(
                cancelled=app.state.service.station_cancel_guard('qr'))
            app.state.service.qr_scan_succeeded()
            return result
        except Problem:
            raise
        except Exception as exc:
            logger.exception('QR scanner failed')
            raise Problem('Không thể đọc QR tại Pi. Kiểm tra webcam, OpenCV hoặc nhập mã thủ công.', 503) from exc

    @app.post('/api/station/camera/start', dependencies=[Depends(station)])
    def camera_start():
        return app.state.camera_preview.start()

    @app.post('/api/station/camera/frame', dependencies=[Depends(station_access)])
    def camera_frame(data: FinishInput):
        return app.state.camera_preview.frame(data.ticket)

    @app.post('/api/station/camera/stop', dependencies=[Depends(station_access)])
    def camera_stop(data: FinishInput):
        return app.state.camera_preview.stop(data.ticket)

    # Production files are same-origin with API. No CORS wildcard or client DB writes.
    app.mount('/', StaticFiles(directory=ROOT / 'dist', html=True), name='web')
    return app


app = create_app()
