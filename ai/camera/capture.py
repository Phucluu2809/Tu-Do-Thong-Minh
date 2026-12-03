"""Station-only QR capture; shares webcam ownership with face verification."""
import threading
import time
import base64
import secrets
from pathlib import Path

from gateway.domain import Problem, normalize

CAMERA_LOCK = threading.Lock()


class ScanPreview:
    """Latest frame from an existing QR/Face owner; never opens a camera."""
    def __init__(self):
        self.lock = threading.Lock()
        self.sequence = None
        self.frame = None
        self.active = False
        self.updated_at = 0

    def begin(self, sequence):
        with self.lock:
            self.sequence, self.frame, self.active = sequence, None, True
            self.updated_at = 0

    def publish(self, sequence, frame):
        with self.lock:
            if sequence != self.sequence or not self.active:
                return
            now = time.monotonic()
            if now - self.updated_at < .2:
                return
            self.updated_at = now
        try:
            import cv2
            height, width = frame.shape[:2]
            if width > 640:
                frame = cv2.resize(frame, (640, max(1, int(height * 640 / width))))
            ok, jpeg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 65])
            if not ok:
                return
            encoded = 'data:image/jpeg;base64,' + base64.b64encode(jpeg).decode('ascii')
        except Exception:
            return  # Preview errors must not change verification/door decisions.
        with self.lock:
            if sequence == self.sequence and self.active:
                self.frame = encoded

    def snapshot(self, sequence):
        with self.lock:
            if self.sequence != sequence:
                raise Problem('Lượt xem camera đã thay đổi.', 404)
            return {'frame': self.frame, 'active': self.active}

    def finish(self, sequence):
        with self.lock:
            if self.sequence == sequence:
                self.active, self.frame = False, None


def camera_open_error(source, *, no_frame=False):
    """Distinguish a missing capture node, a failed open and a stalled stream."""
    if isinstance(source, str) and source.startswith('/') and not Path(source).exists():
        return (f'Không mở được webcam USB tại Pi: thiết bị {source} không tồn tại. '
                'Linux chưa nhận webcam; kiểm tra cáp, cổng USB và nguồn, rồi chạy lsusb và ls -l /dev/v4l/by-id.')
    if isinstance(source, int) and not Path(f'/dev/video{source}').exists():
        return (f'Không mở được webcam USB tại Pi: /dev/video{source} không tồn tại. '
                'Kiểm tra cáp, cổng USB và nguồn; tìm lại index bằng v4l2-ctl --list-devices.')
    if no_frame:
        return ('Pi nhận webcam nhưng chưa nhận được hình. '
                'Kiểm tra kết nối USB và tắt ứng dụng khác đang dùng webcam rồi thử lại.')
    return (f'Không mở được webcam USB tại Pi ({source}). '
            'Kiểm tra quyền truy cập và tắt ứng dụng khác đang giữ camera.')


def draw_qr_outline(frame, points):
    if points is not None:
        import cv2
        cv2.polylines(frame, [points.astype('int32').reshape(-1, 1, 2)], True, (60, 210, 115), 2)


class PiCameraPreview:
    """Opt-in, short-lived preview of the gateway's camera, including in demo.

    A session capability stays in POST bodies; frames are not saved to disk.
    Only the worker accesses VideoCapture and releases the shared camera lock.
    """
    lease_seconds = 20

    def __init__(self, settings):
        self.settings = settings
        self.control = threading.Lock()
        self.data_lock = threading.Lock()
        self.token = None
        self.thread = None
        self.stop_event = threading.Event()
        self.ready = threading.Event()
        self.last_access = 0
        self.data = {}

    def start(self):
        with self.control:
            if self.thread is not None and self.thread.is_alive():
                raise Problem('Webcam Pi đang được một tab khác sử dụng. Tắt camera ở tab đó trước.')
            if not CAMERA_LOCK.acquire(blocking=False):
                raise Problem('Webcam Pi đang được dùng để quét hoặc xác thực khuôn mặt.')
            self.token = secrets.token_urlsafe(32)
            ticket = self.token
            self.stop_event = threading.Event()
            self.ready = threading.Event()
            self.last_access = time.monotonic()
            with self.data_lock:
                self.data = dict(frame=None, code=None, raw='', frames=0, error='',
                                 message='Đang chờ QR…', source='raspberry-pi', camera=self.settings.camera_source)
            self.thread = threading.Thread(target=self._capture, daemon=True, name='pi-camera-preview')
            try:
                self.thread.start()
            except BaseException:
                CAMERA_LOCK.release()
                self.token = None
                raise
        if not self.ready.wait(6):
            self.stop_event.set()
            raise Problem('Webcam Pi chưa trả hình trong 6 giây. Kiểm tra USB và CAMERA_INDEX.', 503)
        with self.data_lock:
            error = self.data.get('error')
        if error:
            self.stop(ticket)
            raise Problem(error, 503)
        return {'ticket': ticket, 'source':'raspberry-pi', 'camera':self.settings.camera_source}

    def _capture(self):
        camera = None
        try:
            import cv2
            camera = cv2.VideoCapture(self.settings.camera_source)
            if not camera.isOpened():
                raise RuntimeError(camera_open_error(self.settings.camera_source))
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
            detector = cv2.QRCodeDetector()
            failures = 0
            while not self.stop_event.is_set():
                if time.monotonic() - self.last_access > self.lease_seconds:
                    raise RuntimeError('Phiên webcam Pi hết hạn vì tab đã ngừng xem. Bấm bật lại camera.')
                ok, frame = camera.read()
                if not ok or frame is None:
                    failures += 1
                    if failures >= 20:
                        raise RuntimeError('Webcam Pi không trả được hình. Kiểm tra USB hoặc ứng dụng đang dùng camera.')
                    self.stop_event.wait(0.08)
                    continue
                failures = 0
                raw, points, _ = detector.detectAndDecode(frame)
                code, message = None, 'Đưa QR vào khung hình; hệ thống đọc tại Raspberry Pi.'
                if raw:
                    try:
                        code = normalize(raw)
                        message = f'Đã đọc mã {code}. Kiểm tra rồi bấm mở ngăn.'
                    except Problem:
                        message = 'Đã thấy QR nhưng nội dung chưa đúng mã vận đơn. QR cần chứa mã trực tiếp, không phải URL/JSON.'
                draw_qr_outline(frame, points)
                encoded, jpeg = cv2.imencode('.jpg', frame, [cv2.IMWRITE_JPEG_QUALITY, 75])
                if not encoded:
                    raise RuntimeError('Không mã hóa được hình webcam Pi.')
                with self.data_lock:
                    self.data['frame'] = 'data:image/jpeg;base64,' + base64.b64encode(jpeg).decode('ascii')
                    self.data['frames'] += 1
                    # Retain the last decoded result when a QR leaves the frame.
                    if raw or not self.data['raw']:
                        self.data.update(raw=raw, code=code, message=message)
                self.ready.set()
                self.stop_event.wait(0.1)
        except Exception as exc:
            with self.data_lock:
                self.data.update(error=str(exc), frame=None)
        finally:
            if camera is not None:
                camera.release()
            self.ready.set()
            CAMERA_LOCK.release()

    def frame(self, ticket):
        with self.control:
            if self.token is None or not secrets.compare_digest(ticket, self.token):
                raise Problem('Phiên webcam không còn hiệu lực. Bấm bật lại camera Pi.', 404)
            self.last_access = time.monotonic()
            with self.data_lock:
                result = dict(self.data)
            if result.get('error'):
                raise Problem(result['error'], 503)
            return result

    def stop(self, ticket):
        with self.control:
            if self.token is None:
                return {'message':'Webcam Pi đã tắt.'}
            if not secrets.compare_digest(ticket, self.token):
                raise Problem('Phiên webcam không còn hiệu lực.', 404)
            self.stop_event.set()
            worker = self.thread
        if worker is not None:
            worker.join(timeout=3)
            if worker.is_alive():
                raise Problem('Webcam Pi đang giải phóng thiết bị. Chờ rồi thử lại.', 503)
        with self.control:
            if self.token == ticket:
                self.token = None
                with self.data_lock:
                    self.data = {}
        return {'message':'Đã tắt webcam Pi.'}

    def shutdown(self):
        if self.token is not None:
            self.stop(self.token)
