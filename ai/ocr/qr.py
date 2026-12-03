"""Decode a shipment QR from the shared Raspberry Pi webcam."""

import time

from ai.camera.capture import CAMERA_LOCK, camera_open_error, draw_qr_outline
from gateway.domain import Problem, ScanCancelled, normalize


class LocalQRScanner:
    def __init__(self, settings):
        self.settings = settings

    def scan(self, cancelled=None, on_frame=None):
        import cv2
        cancelled = cancelled or (lambda: False)
        if not CAMERA_LOCK.acquire(blocking=False):
            raise Problem('Camera đang được dùng cho một lượt quét/xác thực khác.')
        camera = None
        try:
            camera = cv2.VideoCapture(self.settings.camera_source)
            if not camera.isOpened():
                raise Problem(camera_open_error(self.settings.camera_source), 503)
            detector = cv2.QRCodeDetector()
            timeout = self.settings.station_button_timeout_seconds
            started_at = time.monotonic()
            deadline = started_at + timeout
            frame_deadline = started_at + 6
            stream_ready = False
            invalid = False
            while time.monotonic() < deadline:
                if cancelled():
                    raise ScanCancelled()
                ok, frame = camera.read()
                if not ok or frame is None:
                    if time.monotonic() >= frame_deadline:
                        stream_ready = False
                        break
                    time.sleep(0.05)
                    continue
                stream_ready = True
                frame_deadline = time.monotonic() + 6
                raw, points, _ = detector.detectAndDecode(frame)
                if on_frame is not None:
                    draw_qr_outline(frame, points)
                    on_frame(frame)
                if raw:
                    try:
                        code = normalize(raw)
                    except Problem:
                        invalid = True
                    else:
                        if cancelled():
                            raise ScanCancelled()
                        return {'code': code}
                time.sleep(0.03)
            if not stream_ready:
                raise Problem(camera_open_error(self.settings.camera_source, no_frame=True), 503)
            raise Problem(
                'QR đã đọc không chứa mã vận đơn đúng định dạng.' if invalid else
                f'Chưa đọc được QR trong {timeout} giây. Nhấn lại nút QR để thử lại.',
                422)
        finally:
            if camera is not None:
                camera.release()
            CAMERA_LOCK.release()
