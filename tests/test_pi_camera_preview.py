"""Real QR decoding through a fake VideoCapture; no webcam is opened."""
import base64
import time

import pytest
from fastapi.testclient import TestClient

from gateway.camera import CAMERA_LOCK, PiCameraPreview, LocalQRScanner
from gateway.domain import Problem
from gateway.server import create_app
from gateway.settings import Settings

cv2 = pytest.importorskip('cv2')
ORIGIN = 'http://127.0.0.1:8000'
HEADERS = {'Origin':ORIGIN, 'Sec-Fetch-Site':'same-origin'}


@pytest.fixture
def camera_factory(monkeypatch):
    monkeypatch.setenv('CAMERA_DEVICE', '')
    encoded = cv2.QRCodeEncoder_create().encode('VN1001')
    image = cv2.copyMakeBorder(encoded,4,4,4,4,cv2.BORDER_CONSTANT,value=255)
    image = cv2.resize(image,None,fx=10,fy=10,interpolation=cv2.INTER_NEAREST)
    cameras = []
    class Camera:
        def __init__(self, index):
            self.index, self.released = index, False
            cameras.append(self)
        def isOpened(self): return True
        def set(self, *args): return True
        def read(self): return True, cv2.cvtColor(image,cv2.COLOR_GRAY2BGR)
        def release(self): self.released = True
    monkeypatch.setattr(cv2,'VideoCapture',Camera)
    return cameras


def test_preview_uses_configured_pi_camera_decodes_qr_and_releases(camera_factory):
    preview = PiCameraPreview(Settings(mode='demo',camera=7,camera_device=''))
    try:
        session = preview.start()
        result = preview.frame(session['ticket'])
        assert session['source'] == 'raspberry-pi' and session['camera'] == 7
        assert camera_factory[0].index == 7
        assert result['code'] == 'VN1001'
        assert base64.b64decode(result['frame'].split(',',1)[1]).startswith(b'\xff\xd8')
        assert CAMERA_LOCK.locked()
        with pytest.raises(Problem,match='Camera đang được dùng'):
            LocalQRScanner(Settings(mode='demo')).scan()
    finally:
        preview.shutdown()
    assert camera_factory[0].released and not CAMERA_LOCK.locked()


def test_wrong_preview_ticket_cannot_read_or_stop_someone_elses_camera(camera_factory):
    preview = PiCameraPreview(Settings(mode='demo'))
    try:
        session = preview.start()
        for method in (preview.frame,preview.stop):
            with pytest.raises(Problem) as error:
                method('x'*43)
            assert error.value.status == 404
        assert preview.frame(session['ticket'])['code'] == 'VN1001'
    finally:
        preview.shutdown()


def test_second_preview_cannot_steal_camera(camera_factory):
    first = PiCameraPreview(Settings(mode='demo'))
    second = PiCameraPreview(Settings(mode='demo'))
    try:
        first.start()
        with pytest.raises(Problem):
            second.start()
        assert len(camera_factory) == 1
    finally:
        first.shutdown()
        second.shutdown()


def test_preview_closes_itself_when_tab_stops_polling(camera_factory):
    preview = PiCameraPreview(Settings(mode='demo'))
    try:
        preview.start()
        # Force the last access into the past without waiting twenty seconds.
        preview.last_access = time.monotonic()-preview.lease_seconds-1
        preview.thread.join(timeout=2)
        assert not preview.thread.is_alive()
        assert camera_factory[0].released and not CAMERA_LOCK.locked()
    finally:
        preview.shutdown()


def test_camera_open_failure_releases_lock(monkeypatch):
    class Camera:
        released = False
        def isOpened(self): return False
        def release(self): self.released = True
    camera = Camera()
    monkeypatch.setattr(cv2,'VideoCapture',lambda *args:camera)
    preview = PiCameraPreview(Settings(mode='demo'))
    with pytest.raises(Problem,match='Không mở được webcam USB'):
        preview.start()
    assert camera.released and not CAMERA_LOCK.locked()


def test_missing_device_path_reports_usb_disconnection(monkeypatch, tmp_path):
    class Camera:
        def isOpened(self): return False
        def release(self): pass
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *args: Camera())
    missing = tmp_path / 'missing-usb-camera'
    preview = PiCameraPreview(Settings(mode='demo', camera_device=str(missing)))
    with pytest.raises(Problem, match='Linux chưa nhận webcam'):
        preview.start()
    assert not CAMERA_LOCK.locked()


def test_demo_camera_endpoints_are_station_only_and_frames_do_not_use_actuation_quota(camera_factory):
    with TestClient(create_app(Settings(mode='demo',camera=7)),base_url=ORIGIN,client=('127.0.0.1',1234)) as client:
        assert client.post('/api/station/camera/start',json={}).status_code == 403
        session = client.post('/api/station/camera/start',headers=HEADERS,json={}).json()
        for _ in range(25):
            frame = client.post('/api/station/camera/frame',headers=HEADERS,json={'ticket':session['ticket']})
            assert frame.status_code == 200 and frame.json()['code'] == 'VN1001'
        assert client.post('/api/station/camera/frame',json={'ticket':session['ticket']}).status_code == 403
        response = client.post('/api/station/camera/stop',headers=HEADERS,json={'ticket':session['ticket']})
        assert response.status_code == 200
        assert client.get('/').headers['Permissions-Policy'].startswith('camera=(self)')
        assert not CAMERA_LOCK.locked()
    assert camera_factory[0].released


def test_remote_client_cannot_open_pi_webcam(camera_factory):
    with TestClient(create_app(Settings(mode='demo')),base_url=ORIGIN,client=('192.168.1.20',1234)) as client:
        assert client.post('/api/station/camera/start',headers=HEADERS,json={}).status_code == 403
    assert not camera_factory


def test_persistent_usb_path_overrides_index_for_preview_and_scanner(camera_factory):
    device = '/dev/v4l/by-id/usb-test-camera-video-index0'
    settings = Settings(mode='demo', camera=1, camera_device=device)
    preview = PiCameraPreview(settings)
    try:
        session = preview.start()
        assert session['camera'] == device
        assert camera_factory[0].index == device
        assert preview.frame(session['ticket'])['code'] == 'VN1001'
    finally:
        preview.shutdown()
    assert LocalQRScanner(settings).scan()['code'] == 'VN1001'
    assert camera_factory[1].index == device and camera_factory[1].released


def test_camera_index_remains_supported_without_persistent_path():
    assert Settings(camera=1, camera_device='').camera_source == 1
