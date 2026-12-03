"""Exercise the real QR decoder with synthetic images, never a real webcam."""
import json
import sys
import threading
import urllib.request
from types import SimpleNamespace

import pytest

from tools import test_camera_qr as qr

cv2 = pytest.importorskip('cv2')


@pytest.fixture
def sample():
    encoded = cv2.QRCodeEncoder_create().encode('VN1001')
    padded = cv2.copyMakeBorder(encoded, 4, 4, 4, 4, cv2.BORDER_CONSTANT, value=255)
    return cv2.resize(padded, None, fx=12, fy=12, interpolation=cv2.INTER_NEAREST)


def test_decode_real_qr_from_file_without_camera(sample, tmp_path, monkeypatch, capsys):
    path = tmp_path / 'qr.png'
    assert cv2.imwrite(str(path), sample)
    monkeypatch.setattr(sys, 'argv', ['test_camera_qr.py', '--image', str(path)])
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *args: pytest.fail('Image test must not open a webcam'))
    assert qr.main() == 0
    output = capsys.readouterr().out
    assert "QR đọc được: 'VN1001'" in output
    assert 'chưa đối chiếu' in output


def test_image_without_qr_reports_no_match(sample, tmp_path, monkeypatch):
    blank = sample.copy()
    blank[:] = 255
    path = tmp_path / 'blank.png'
    cv2.imwrite(str(path), blank)
    monkeypatch.setattr(sys, 'argv', ['test_camera_qr.py', '--image', str(path)])
    assert qr.main() == 2


def test_capture_loop_decodes_and_releases_fake_webcam(sample, monkeypatch, capsys):
    class Camera:
        released = False
        def isOpened(self): return True
        def set(self, *args): return True
        def read(self): return True, cv2.cvtColor(sample, cv2.COLOR_GRAY2BGR)
        def release(self): self.released = True
    camera = Camera()
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *args: camera)
    monkeypatch.setattr(sys, 'argv', ['test_camera_qr.py', '--no-preview', '--once', '--timeout', '3'])
    assert qr.main() == 0
    assert camera.released
    assert "QR đọc được: 'VN1001'" in capsys.readouterr().out


def test_missing_webcam_is_released_and_reports_error(monkeypatch, capsys):
    class Camera:
        released = False
        def isOpened(self): return False
        def release(self): self.released = True
    camera = Camera()
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *args: camera)
    monkeypatch.setattr(sys, 'argv', ['test_camera_qr.py', '--no-preview', '--camera', '2'])
    assert qr.main() == 1
    assert camera.released
    assert 'Không mở được webcam index 2' in capsys.readouterr().err


def test_preview_routes_and_arbitrary_qr_text():
    state = qr.PreviewState(2)
    payload = '<script>alert(1)</script>'
    state.data.update(raw=payload, code=None, frames=5)
    state.image = b'test-jpeg'
    server = qr.make_preview(state, 0)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    origin = f'http://127.0.0.1:{server.server_address[1]}'
    try:
        with urllib.request.urlopen(origin + '/state', timeout=5) as response:
            assert response.headers['Cache-Control'] == 'no-store'
            assert json.load(response)['raw'] == payload
        with urllib.request.urlopen(origin, timeout=5) as response:
            page = response.read().decode()
            assert '.textContent=' in page
            assert payload not in page
        with urllib.request.urlopen(origin + '/frame.jpg', timeout=5) as response:
            assert response.headers.get_content_type() == 'image/jpeg'
            assert response.read() == b'test-jpeg'
    finally:
        server.shutdown()
        thread.join(timeout=2)
        server.server_close()


def test_tracking_format_does_not_extract_code_from_url():
    assert qr.tracking_code(' vn1001 ') == 'VN1001'
    assert qr.tracking_code('https://example.com/VN1001') is None
    assert qr.tracking_code('invalid code') is None


def test_main_qr_scanner_uses_real_decoder_and_releases_fake_camera(sample, monkeypatch):
    from gateway.camera import CAMERA_LOCK, LocalQRScanner
    from gateway.settings import Settings
    class Camera:
        released = False
        def isOpened(self): return True
        def read(self): return True, cv2.cvtColor(sample, cv2.COLOR_GRAY2BGR)
        def release(self): self.released = True
    camera = Camera()
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *args: camera)
    frames = []
    assert LocalQRScanner(Settings(mode='demo')).scan(on_frame=frames.append) == {'code':'VN1001'}
    assert frames and frames[0].ndim == 3
    assert ((frames[0][:,:,1] > frames[0][:,:,0]) & (frames[0][:,:,1] > frames[0][:,:,2])).any()
    assert camera.released
    assert not CAMERA_LOCK.locked()


def test_main_qr_scanner_rejects_concurrent_camera_access():
    from gateway.camera import CAMERA_LOCK, LocalQRScanner
    from gateway.domain import Problem
    from gateway.settings import Settings
    with CAMERA_LOCK:
        with pytest.raises(Problem, match='Camera đang được dùng'):
            LocalQRScanner(Settings(mode='demo')).scan()


@pytest.mark.parametrize('connected', (True, False))
def test_main_qr_scanner_distinguishes_no_frames_from_bad_qr(tmp_path, monkeypatch, connected):
    from ai.ocr import qr as scanner
    from gateway.domain import Problem
    from gateway.settings import Settings

    source = tmp_path / 'webcam'
    if connected:
        source.touch()
    now = 0.0

    def advance(seconds):
        nonlocal now
        now += seconds

    monkeypatch.setattr(scanner, 'time', SimpleNamespace(
        monotonic=lambda: now, sleep=advance))

    class Camera:
        released = False
        def isOpened(self): return True
        def read(self): return False, None
        def release(self): self.released = True

    camera = Camera()
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *args: camera)
    scanner_settings = Settings(mode='demo', camera_device=str(source), station_button_timeout_seconds=30)
    message = 'chưa nhận được hình' if connected else 'Linux chưa nhận webcam'
    with pytest.raises(Problem, match=message) as error:
        scanner.LocalQRScanner(scanner_settings).scan()
    assert error.value.status == 503
    assert 6 <= now < 7
    assert camera.released and not scanner.CAMERA_LOCK.locked()


def test_main_qr_scanner_honors_cancellation_after_a_code_is_decoded(sample, monkeypatch):
    from ai.ocr import qr as scanner
    from gateway.domain import ScanCancelled
    from gateway.settings import Settings

    class Camera:
        released = False
        def isOpened(self): return True
        def read(self): return True, cv2.cvtColor(sample, cv2.COLOR_GRAY2BGR)
        def release(self): self.released = True

    camera = Camera()
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *args: camera)
    checks = iter((False, True))
    with pytest.raises(ScanCancelled):
        scanner.LocalQRScanner(Settings(mode='demo')).scan(cancelled=lambda: next(checks))
    assert camera.released and not scanner.CAMERA_LOCK.locked()
