"""Face registration contracts; camera, biometric detector and Firebase Auth are fake."""
import base64
import io
import stat

import numpy as np
import pytest
from PIL import Image
from fastapi.testclient import TestClient
from gateway.camera import CAMERA_LOCK
from gateway.faces import DemoFaces, face_path
from gateway.hardware import SimulatedHardware
from gateway.server import create_app
from gateway.settings import Settings
from gateway.store import MemoryStore

ORIGIN = 'http://127.0.0.1:8000'
HEADERS = {'Authorization':'Bearer resident', 'Origin':ORIGIN}

@pytest.fixture
def client(tmp_path, monkeypatch):
    import face_recognition
    from firebase_admin import auth
    monkeypatch.setattr(auth, 'verify_id_token', lambda token, **kwargs: dict(uid=token, role='admin' if token == 'admin' else 'resident', apt='A01', locker='LH-01'))
    monkeypatch.setattr(face_recognition, 'face_locations', lambda image: [(0,10,10,0)])
    monkeypatch.setattr(face_recognition, 'face_encodings', lambda image, **kwargs: [np.ones(128)])
    settings = Settings(mode='production', face_dir=tmp_path, auto_close=False)
    store = MemoryStore(hardware_test=True)
    with TestClient(create_app(settings, store, SimulatedHardware(settings,store.slots()), DemoFaces()),base_url=ORIGIN,client=('127.0.0.1',1234)) as c:
        yield c


@pytest.fixture
def hardware_client(tmp_path, monkeypatch):
    import face_recognition
    import gateway.server as server
    monkeypatch.setattr(face_recognition, 'face_locations', lambda image: [(0,10,10,0)])
    monkeypatch.setattr(face_recognition, 'face_encodings', lambda image, **kwargs: [np.ones(128)])
    hardware_faces = tmp_path / 'hardware-test-faces'
    production_faces = tmp_path / 'production-faces'
    monkeypatch.setattr(server, 'HARDWARE_TEST_FACE_DIR', hardware_faces)
    settings = Settings(mode='hardware', face_dir=production_faces, auto_close=False)
    store = MemoryStore(hardware_test=True)
    hardware = SimulatedHardware(settings, store.slots())
    with TestClient(create_app(settings, store, hardware), base_url=ORIGIN,
                    client=('127.0.0.1',1234)) as c:
        c.app.state.service.stop_monitor()
        yield c, hardware_faces, production_faces


def photo():
    stream=io.BytesIO(); Image.new('RGB',(64,64)).save(stream,format='PNG')
    return {'image':base64.b64encode(stream.getvalue()).decode(), 'uid':'victim'}


def test_resident_upload_uses_authenticated_uid_and_private_atomic_file(client):
    assert client.get('/api/face').status_code == 401
    assert client.get('/api/face',headers={'Authorization':'Bearer admin'}).status_code == 403
    assert client.get('/api/face',headers=HEADERS).json() == {'enrolled':False}
    assert client.post('/api/face/photo',headers=HEADERS,json=photo()).status_code == 200
    directory=client.app.state.settings.face_dir
    own=face_path(directory,'resident')
    assert own.is_file() and not face_path(directory,'victim').exists()
    assert stat.S_IMODE(own.stat().st_mode) == 0o600
    assert np.load(own,allow_pickle=False).shape == (128,)
    assert client.get('/api/face',headers=HEADERS).json() == {'enrolled':True}


def test_portrait_is_encrypted_and_visible_only_to_the_owner(client):
    path = '/api/face/portrait'
    admin = {'Authorization':'Bearer admin'}
    other = {'Authorization':'Bearer victim'}
    assert client.get(path).status_code == 401
    assert client.get(path, headers=admin).status_code == 403
    assert client.put(path, headers=HEADERS, json=photo()).status_code == 200
    response = client.get(path, headers=HEADERS)
    assert response.headers['cache-control'] == 'no-store'
    raw = base64.b64decode(response.json()['image'])
    with Image.open(io.BytesIO(raw)) as image:
        assert image.format == 'JPEG'
    directory = client.app.state.settings.face_dir / 'portraits'
    saved, = directory.glob('*.enc')
    assert saved.read_bytes() != raw
    assert stat.S_IMODE(saved.stat().st_mode) == 0o600
    assert stat.S_IMODE((directory / '.key').stat().st_mode) == 0o600
    assert client.get(path, headers=other).json() == {'image':None}
    assert client.get('/api/face', headers=HEADERS).json() == {'enrolled':False}
    assert client.put(path, headers=HEADERS, json={'image':'broken'}).status_code == 422
    assert client.get(path, headers=HEADERS).json() == response.json()
    assert client.delete(path, headers=other).status_code == 200
    assert saved.exists()
    assert client.delete(path, headers=HEADERS).status_code == 200
    assert client.get(path, headers=HEADERS).json() == {'image':None}


def test_hardware_resident_enrollment_uses_test_directory_not_production(hardware_client):
    client, hardware_faces, production_faces = hardware_client
    login = client.post('/api/demo/login', json={'role':'resident'}).json()
    headers = {'Authorization':'Bearer '+login['token'], 'Origin':ORIGIN}
    assert client.get('/api/face', headers=headers).json() == {'enrolled':False}
    assert client.post('/api/face/photo', headers=headers, json=photo()).status_code == 200
    assert face_path(hardware_faces, 'demo-resident').is_file()
    assert not production_faces.exists()
    assert client.get('/api/face', headers=headers).json() == {'enrolled':True}

    admin = client.post('/api/demo/login', json={'role':'admin'}).json()
    admin_headers = {'Authorization':'Bearer '+admin['token'], 'Origin':ORIGIN}
    assert client.get('/api/face', headers=admin_headers).status_code == 403
    assert client.post('/api/face/photo', headers=admin_headers, json=photo()).status_code == 403


def test_hardware_face_verification_reads_test_sample_and_releases_camera(hardware_client, monkeypatch):
    import cv2
    import face_recognition
    client, hardware_faces, _ = hardware_client
    login = client.post('/api/demo/login', json={'role':'resident'}).json()
    headers = {'Authorization':'Bearer '+login['token'], 'Origin':ORIGIN}
    assert client.post('/api/face/photo', headers=headers, json=photo()).status_code == 200
    cameras = []

    class Camera:
        released = False
        def __init__(self, source): cameras.append(self)
        def isOpened(self): return True
        def read(self): return True, np.zeros((64,64,3), dtype=np.uint8)
        def release(self): self.released = True

    monkeypatch.setattr(cv2, 'VideoCapture', Camera)
    monkeypatch.setattr(face_recognition, 'face_encodings', lambda image: [np.ones(128)])
    monkeypatch.setattr(face_recognition, 'face_distance', lambda known, sample: np.array([0.0]))
    client.app.state.service.faces.verify('demo-resident')
    assert face_path(hardware_faces, 'demo-resident').is_file()
    assert cameras[0].released and not CAMERA_LOCK.locked()


def test_invalid_or_multiface_replacement_preserves_previous_sample(client,monkeypatch):
    import face_recognition
    assert client.post('/api/face/photo',headers=HEADERS,json=photo()).status_code == 200
    path=face_path(client.app.state.settings.face_dir,'resident'); previous=path.read_bytes()
    monkeypatch.setattr(face_recognition,'face_locations',lambda image:[(0,1,1,0)]*2)
    assert client.post('/api/face/photo',headers=HEADERS,json=photo()).status_code == 422
    assert path.read_bytes() == previous
    assert client.post('/api/face/photo',headers=HEADERS,json={'image':'%%%'}).status_code == 422
    assert client.post('/api/face/photo',headers=HEADERS,json={'image':base64.b64encode(b'invalid').decode()}).status_code == 422
    assert path.read_bytes() == previous


def test_upload_size_bound_and_capture_requires_station(client):
    assert client.post('/api/face/photo',headers=HEADERS,content=b'x'*2900001).status_code == 413
    assert client.post('/api/station/face/capture',headers={'Authorization':'Bearer resident'},json={}).status_code == 403


def test_capture_uses_configured_camera_three_samples_and_releases(client,monkeypatch):
    import cv2
    cameras=[]
    class Camera:
        released=False
        def __init__(self,source): self.source=source; cameras.append(self)
        def isOpened(self): return True
        def set(self,*args): pass
        def read(self): return True,np.zeros((64,64,3),dtype=np.uint8)
        def release(self): self.released=True
    monkeypatch.setattr(cv2,'VideoCapture',Camera)
    result=client.post('/api/station/face/capture',headers=HEADERS,json={})
    assert result.status_code == 200
    assert cameras[0].source == client.app.state.settings.camera_source
    assert cameras[0].released and not CAMERA_LOCK.locked()
    assert client.get('/api/face',headers=HEADERS).json()['enrolled']


def test_busy_camera_is_not_stolen(client):
    CAMERA_LOCK.acquire()
    try:
        assert client.post('/api/station/face/capture',headers=HEADERS,json={}).status_code == 409
        assert CAMERA_LOCK.locked()
    finally: CAMERA_LOCK.release()
