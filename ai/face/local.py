import hashlib
import io
import time

from gateway.domain import Problem, ScanCancelled
from ai.camera.capture import CAMERA_LOCK, camera_open_error
from gateway.privacy import DataProtection


def face_path(directory, uid):
    return directory / (hashlib.sha256(uid.encode()).hexdigest() + '.npy')


class DemoFaces:
    def verify(self, uid):
        return True  # Explicit demo/hardware-test modes only; no biometric claim.


class LocalFaces:
    supports_cancel = True

    def __init__(self, settings, face_dir=None, protection=None):
        self.settings = settings
        self.face_dir = face_dir or settings.face_dir
        self.lock = CAMERA_LOCK
        self.protection = protection

    def _active(self, path):
        try:
            return path.is_file() and (self.protection is None
                    or time.time() - path.stat().st_mtime < self.protection.face_days * 86400)
        except FileNotFoundError:
            return False

    def _load(self, path):
        import numpy as np
        payload = path.read_bytes()
        if payload.startswith(DataProtection.FACE_PREFIX):
            if self.protection is None:
                raise Problem('Chưa cấu hình khóa giải mã mẫu mặt.', 503)
            payload = self.protection.decrypt_face(payload)
        return np.load(io.BytesIO(payload), allow_pickle=False)

    def delete(self, uid):
        face_path(self.face_dir, uid).unlink(missing_ok=True)
        return {'enrolled': False, 'message': 'Đã xóa mẫu khuôn mặt.'}

    def prune_expired(self):
        for path in self.face_dir.glob('*.npy'):
            if len(path.stem) == 64 and all(c in '0123456789abcdef' for c in path.stem) and not self._active(path):
                path.unlink(missing_ok=True)

    def verify(self, uid, cancelled=None):
        import cv2
        import face_recognition
        import numpy as np
        cancelled = cancelled or (lambda: False)
        if cancelled():
            raise ScanCancelled()
        path = face_path(self.face_dir, uid)
        if not self._active(path):
            raise Problem('Tài khoản chưa có mẫu khuôn mặt. Vui lòng liên hệ quản lý.', 403)
        if not self.lock.acquire(blocking=False):
            raise Problem('Webcam Pi đang được dùng. Tắt phần xem camera rồi thử nhận hàng lại.')
        try:
            sample = self._load(path)
            if sample.shape != (128,):
                raise Problem('Mẫu khuôn mặt không hợp lệ.', 503)
            camera = cv2.VideoCapture(self.settings.camera_source)
            try:
                if not camera.isOpened():
                    raise Problem(camera_open_error(self.settings.camera_source), 503)
                consecutive = 0
                deadline = time.monotonic() + 15
                while time.monotonic() < deadline:
                    if cancelled():
                        raise ScanCancelled()
                    ok, frame = camera.read()
                    if not ok:
                        continue
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    encodings = face_recognition.face_encodings(rgb)
                    if len(encodings) == 1 and face_recognition.face_distance([sample], encodings[0])[0] <= self.settings.face_threshold:
                        consecutive += 1
                        if consecutive >= 3:
                            if cancelled():
                                raise ScanCancelled()
                            return
                    else:
                        consecutive = 0
                raise Problem('Không xác thực được khuôn mặt. Hãy nhìn thẳng camera và thử lại.', 403)
            finally:
                camera.release()
        finally:
            self.lock.release()

    def status(self, uid):
        return {'enrolled': self._active(face_path(self.face_dir, uid))}

    def identify(self, uids, cancelled=None, on_frame=None):
        """Identify one unambiguous owner among eligible stored-order UIDs."""
        import cv2
        import face_recognition
        import numpy as np
        cancelled = cancelled or (lambda: False)
        if cancelled():
            raise ScanCancelled()
        owners, samples = [], []
        for uid in sorted(set(uids)):
            path = face_path(self.face_dir, uid)
            if not self._active(path):
                continue
            sample = self._load(path)
            if sample.shape != (128,) or not np.isfinite(sample).all():
                raise Problem('Mẫu mặt không hợp lệ. Liên hệ quản lý.', 503)
            owners.append(uid)
            samples.append(sample)
        if not samples:
            raise Problem('Chưa có mẫu mặt cho các tài khoản đang có hàng trong tủ.', 403)
        if not self.lock.acquire(blocking=False):
            raise Problem('Webcam Pi đang bận. Chờ giải phóng camera rồi nhấn lại nút.')
        camera = None
        try:
            camera = cv2.VideoCapture(self.settings.camera_source)
            if not camera.isOpened():
                raise Problem(camera_open_error(self.settings.camera_source), 503)
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            previous, consecutive = None, 0
            deadline = time.monotonic() + self.settings.station_button_timeout_seconds
            while time.monotonic() < deadline:
                if cancelled():
                    raise ScanCancelled()
                ok, frame = camera.read()
                match = None
                if ok and frame is not None:
                    if on_frame is not None:
                        on_frame(frame)
                    rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                    encodings = face_recognition.face_encodings(rgb)
                    if len(encodings) == 1:
                        distances = face_recognition.face_distance(samples, encodings[0])
                        matches = [uid for uid, distance in zip(owners, distances)
                                   if np.isfinite(distance) and distance <= self.settings.face_threshold]
                        if len(matches) == 1:
                            match = matches[0]
                consecutive = consecutive + 1 if match is not None and match == previous else (1 if match else 0)
                previous = match
                if consecutive >= 3:
                    if cancelled():
                        raise ScanCancelled()
                    return match
                time.sleep(.05)
            raise Problem('Chưa nhận diện được duy nhất một người có hàng. Đứng một mình, nhìn thẳng camera và nhấn lại nút Face.', 403)
        finally:
            if camera is not None:
                camera.release()
            self.lock.release()

    def _save(self, uid, encoding):
        import os
        import tempfile
        import numpy as np
        if np.asarray(encoding).shape != (128,) or not np.isfinite(encoding).all():
            raise Problem('Mẫu khuôn mặt không hợp lệ.', 422)
        directory = self.face_dir
        directory.mkdir(parents=True, exist_ok=True, mode=0o700)
        descriptor, temporary = tempfile.mkstemp(prefix='.face-', dir=directory)
        try:
            with os.fdopen(descriptor, 'wb') as stream:
                if self.protection:
                    buffer = io.BytesIO()
                    np.save(buffer, encoding, allow_pickle=False)
                    stream.write(self.protection.encrypt_face(buffer.getvalue()))
                else:
                    np.save(stream, encoding, allow_pickle=False)
            os.replace(temporary, face_path(directory, uid))
        finally:
            if os.path.exists(temporary):
                os.unlink(temporary)
        return {'enrolled': True, 'message': 'Đã lưu khuôn mặt cho tài khoản của bạn.'}

    def enroll_photo(self, uid, image_bytes):
        import io
        import numpy as np
        import face_recognition
        from PIL import Image, UnidentifiedImageError
        try:
            with Image.open(io.BytesIO(image_bytes)) as image:
                if image.format not in ('JPEG', 'PNG') or image.width * image.height > 12000000:
                    raise Problem('Dùng ảnh JPG/PNG tối đa 12 triệu điểm ảnh.', 422)
                image = image.convert('RGB')
                image.thumbnail((1280, 1280))
                rgb = np.array(image)
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
            raise Problem('Không đọc được ảnh. Chọn ảnh JPG hoặc PNG hợp lệ.', 422) from exc
        locations = face_recognition.face_locations(rgb)
        if len(locations) != 1:
            raise Problem('Ảnh cần có đúng một khuôn mặt rõ, nhìn thẳng và đủ sáng.', 422)
        encodings = face_recognition.face_encodings(rgb, known_face_locations=locations)
        if len(encodings) != 1:
            raise Problem('Chưa lấy được mẫu khuôn mặt từ ảnh này.', 422)
        return self._save(uid, encodings[0])

    def enroll_camera(self, uid):
        import cv2
        import face_recognition
        import numpy as np
        if not self.lock.acquire(blocking=False):
            raise Problem('Webcam Pi đang bận. Tắt phần xem camera hoặc script test rồi thử lại.')
        camera = None
        try:
            camera = cv2.VideoCapture(self.settings.camera_source)
            if not camera.isOpened():
                raise Problem(camera_open_error(self.settings.camera_source), 503)
            camera.set(cv2.CAP_PROP_FRAME_WIDTH, 640)
            camera.set(cv2.CAP_PROP_FRAME_HEIGHT, 480)
            samples = []
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                ok, frame = camera.read()
                if not ok or frame is None:
                    time.sleep(.1)
                    continue
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                locations = face_recognition.face_locations(rgb)
                encodings = face_recognition.face_encodings(rgb, known_face_locations=locations) if len(locations) == 1 else []
                if len(encodings) == 1:
                    encoding = encodings[0]
                    if samples and face_recognition.face_distance([samples[-1]], encoding)[0] > self.settings.face_threshold:
                        samples = []
                    samples.append(encoding)
                    if len(samples) >= 3:
                        return self._save(uid, np.mean(samples, axis=0))
                else:
                    samples = []
                time.sleep(.15)
            raise Problem('Chưa lấy đủ 3 mẫu mặt ổn định trong 20 giây. Đứng một mình, nhìn thẳng và thử lại.', 422)
        finally:
            if camera is not None:
                camera.release()
            self.lock.release()
