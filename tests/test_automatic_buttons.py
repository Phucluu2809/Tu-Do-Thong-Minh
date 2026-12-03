from types import SimpleNamespace
from unittest.mock import Mock
import itertools

import numpy as np
import pytest
from fastapi.testclient import TestClient
from firebase_admin import auth

import gateway.server as server
from ai.face.local import LocalFaces, face_path
from gateway.camera import CAMERA_LOCK
from gateway.domain import LockerService, Problem, ScanCancelled
from gateway.hardware import SimulatedHardware
from gateway.settings import Settings
from gateway.store import MemoryStore
from gateway.server import create_app


@pytest.fixture
def service():
    settings = Settings(mode='production', auto_close=False)
    store = MemoryStore()
    store._orders['VN1001']['status'] = 'stored'
    store._slots[1]['code'] = 'VN1001'
    faces = Mock(spec=['identify', 'verify'])
    faces.identify.return_value = 'demo-resident'
    return LockerService(store, SimulatedHardware(settings, store.slots()), faces, settings)


def assert_lcd_countdown(service, instruction):
    _, deadline, _ = service.lcd_operation
    assert service.hardware.display_message_lines[0] == 'CON LAI 15 GIAY'
    assert service.hardware.display_message_lines[1].endswith(instruction)
    service._tick_lcd_operation(clock=deadline - 1)
    assert service.hardware.display_message_lines[0] == 'CON LAI 01 GIAY'
    service._tick_lcd_operation(clock=deadline)
    assert service.hardware.display_message_lines[0] == 'XAC NHAN'


def test_face_button_identifies_once_without_code_and_opens_owned_slots(service):
    service.hardware.simulate_button('face')
    service._poll_station_button()
    sequence = service.consume_station_input()['sequence']
    result = service.identify_and_pickup(sequence)
    assert set(result['openedSlots']) == {1, 2}
    assert service.faces.identify.call_args.args[0] == {'demo-resident', 'demo-other'}
    service.faces.verify.assert_not_called()
    assert service.store.order('SPX882194')['status'] == 'stored'


def test_timed_pickup_checks_each_opened_slot_and_preserves_unclaimed_order(service):
    service.settings.auto_close = True
    service.settings.independent_close_interlock = True
    result = service.identify_and_pickup()
    first, second = result, result['pickupQueue'][0]
    service.operations[service.digest(first['ticket'])]['close_at'] = 100
    service.operations[service.digest(second['ticket'])]['close_at'] = 101
    service.hardware.simulate(first['slot'], False)

    service._tick_timed_close(clock=100)
    assert service.hardware.angles[first['slot']] == service.settings.closed_angle
    assert service.hardware.angles[second['slot']] == service.settings.open_angle
    assert service.store.order(first['code'])['status'] == 'done'
    service._tick_timed_close(clock=101)
    assert service.hardware.angles[second['slot']] == service.settings.closed_angle
    assert service.store.order(second['code'])['status'] == 'pickup'
    assert service.operation_status(second['ticket'])['status'] == 'error'


def test_unknown_face_and_cancelled_generation_never_open(service):
    service.faces.identify.return_value = 'stranger'
    with pytest.raises(Problem):
        service.identify_and_pickup()
    assert all(s['phase'] is None for s in service.store.slots())
    with pytest.raises(ScanCancelled):
        service.identify_and_pickup(999)


def test_auto_endpoints_require_button_and_local_origin(service):
    origin = 'http://127.0.0.1:8000'
    with TestClient(create_app(service.settings, service.store, service.hardware, service.faces),
                    base_url=origin, client=('127.0.0.1', 1234)) as client:
        headers = {'Origin':origin}
        assert client.post('/api/station/pickup-face', headers=headers, json={'sequence':99}).status_code == 409
        assert client.post('/api/station/pickup-face', json={'sequence':1}).status_code == 403
        service.hardware.simulate_button('face')
        client.app.state.service._poll_station_button()
        seq = client.app.state.service.consume_station_input()['sequence']
        response = client.post('/api/station/pickup-face', headers=headers, json={'sequence':seq})
        assert response.status_code == 200
        assert set(response.json()['openedSlots']) == {1, 2}
        assert_lcd_countdown(client.app.state.service, 'LAY KIEN')
        assert service.hardware.angles[:2] == [service.settings.open_angle] * 2


def test_qr_button_reads_then_opens_without_form_submit(service):
    origin = 'http://127.0.0.1:8000'
    # Return VN1001 to the waiting pool for this deposit case.
    service.store._slots[1]['code'] = None
    service.store._orders['VN1001']['status'] = 'waiting'
    service.hardware.simulate(1, False)
    with TestClient(create_app(service.settings, service.store, service.hardware, service.faces),
                    base_url=origin, client=('127.0.0.1', 1234)) as client:
        current = client.app.state.service
        service.hardware.simulate_button('qr')
        current._poll_station_button()
        seq = current.consume_station_input()['sequence']
        client.app.state.scanner.scan = Mock(return_value={'code':'VN1001'})
        response = client.post('/api/station/deposit-qr', headers={'Origin':origin}, json={'sequence':seq})
        assert response.status_code == 200
        assert response.json()['code'] == 'VN1001'
        assert service.store.order('VN1001')['status'] == 'deposit'
        assert_lcd_countdown(current, 'DAT KIEN')
        assert service.hardware.angles[response.json()['slot']] == service.settings.open_angle


def test_screen_qr_selects_same_camera_workflow_without_hardware_press(service):
    origin = 'http://127.0.0.1:8000'
    service.store._slots[1]['code'] = None
    service.store._orders['VN1001']['status'] = 'waiting'
    service.hardware.simulate(1, False)
    with TestClient(create_app(service.settings, service.store, service.hardware, service.faces),
                    base_url=origin, client=('127.0.0.1', 1234)) as client:
        assert client.post('/api/station/scan-mode', json={'mode':'qr'}).status_code == 403
        selected = client.post('/api/station/scan-mode', headers={'Origin':origin}, json={'mode':'qr'})
        assert selected.status_code == 200
        client.app.state.scanner.scan = Mock(return_value={'code':'VN1001'})
        response = client.post('/api/station/deposit-qr', headers={'Origin':origin},
            json={'sequence':selected.json()['sequence']})
        assert response.status_code == 200 and response.json()['code'] == 'VN1001'
        assert callable(client.app.state.scanner.scan.call_args.kwargs['on_frame'])


def test_qr_expiry_and_mode_switch_have_different_messages(service):
    origin = 'http://127.0.0.1:8000'
    headers = {'Origin':origin}
    with TestClient(create_app(service.settings, service.store, service.hardware, service.faces),
                    base_url=origin, client=('127.0.0.1', 1234)) as client:
        current = client.app.state.service

        def scanner(cancelled, on_frame):
            current._tick_station_button_timeout(clock=current.station_input_deadline)
            assert cancelled()
            raise ScanCancelled()

        client.app.state.scanner.scan = Mock(side_effect=scanner)
        selected = current.request_scan_mode('qr')
        response = client.post('/api/station/deposit-qr', headers=headers, json={'sequence':selected['sequence']})
        assert response.status_code == 422
        assert 'hết thời gian quét' in response.json()['detail']

        selected = current.request_scan_mode('qr')
        current.request_scan_mode('face')
        response = client.post('/api/station/deposit-qr', headers=headers, json={'sequence':selected['sequence']})
        assert response.status_code == 409
        assert 'chuyển sang chế độ' in response.json()['detail']
        assert all(s['phase'] is None for s in current.store.slots())


def test_screen_face_opens_only_owned_slots_without_tracking_code(service):
    origin = 'http://127.0.0.1:8000'
    headers = {'Origin': origin}
    with TestClient(create_app(service.settings, service.store, service.hardware, service.faces),
                    base_url=origin, client=('127.0.0.1', 1234)) as client:
        selected = client.post('/api/station/scan-mode', headers=headers, json={'mode': 'face'})
        assert selected.status_code == 200
        response = client.post('/api/station/pickup-face', headers=headers,
                               json={'sequence': selected.json()['sequence']})
        assert response.status_code == 200
        assert set(response.json()['openedSlots']) == {1, 2}
        assert len(response.json()['pickupQueue']) == 1
        service.faces.identify.assert_called_once()
        service.faces.verify.assert_not_called()
        assert service.store.order('SPX882194')['status'] == 'stored'


def test_station_account_pickup_uses_verified_uid_and_opens_only_its_slots(service, monkeypatch):
    origin = 'http://127.0.0.1:8000'
    service.settings.dev_pickup_by_account_enabled = True
    credentials = {'email': ' Alice@Example.com ', 'password': 'test-pass'}
    sign_in = Mock(return_value='verified-token')
    verify = Mock(return_value={'uid': 'demo-resident', 'role': 'resident', 'apt': 'A-0601', 'locker': 'LH-01'})
    monkeypatch.setenv('FIREBASE_WEB_API_KEY', 'test-key')
    monkeypatch.setattr(server, 'firebase_password_token', sign_in)
    monkeypatch.setattr(auth, 'verify_id_token', verify)
    app = create_app(service.settings, service.store, service.hardware, service.faces)
    with TestClient(app, base_url=origin, client=('127.0.0.1', 1234)) as client:
        assert client.post('/api/station/pickup-account', json=credentials).status_code == 403
        invalid = client.post('/api/station/pickup-account', headers={'Origin': origin},
                              json={'email': credentials['email'], 'password': 'x' * 257})
        assert invalid.status_code == 422 and 'x' * 257 not in invalid.text
        sign_in.assert_not_called()
        response = client.post('/api/station/pickup-account', headers={'Origin': origin},
                               json={**credentials, 'uid': 'demo-other'})
    assert response.status_code == 200
    assert set(response.json()['openedSlots']) == {1, 2}
    assert 'token' not in response.json() and 'test-pass' not in response.text
    assert service.store.order('SPX882194')['status'] == 'stored'
    sign_in.assert_called_once_with('test-key', 'alice@example.com', 'test-pass')
    verify.assert_called_once_with('verified-token', check_revoked=True)
    service.faces.verify.assert_not_called()
    service.faces.identify.assert_not_called()


@pytest.mark.parametrize('case,status', [
    ('disabled', 404), ('bad-password', 401), ('admin', 403), ('wrong-locker', 403), ('no-parcels', 404),
])
def test_station_account_pickup_denies_invalid_attempts(service, monkeypatch, case, status):
    origin = 'http://127.0.0.1:8000'
    service.settings.dev_pickup_by_account_enabled = case != 'disabled'
    sign_in = Mock(return_value='verified-token')
    if case == 'bad-password':
        sign_in.side_effect = Problem('Không đăng nhập được.', 401)
    claims = {'uid': 'no-parcels', 'role': 'admin' if case == 'admin' else 'resident',
              'apt': 'A-0601', 'locker': 'LH-99' if case == 'wrong-locker' else 'LH-01'}
    monkeypatch.setattr(server, 'firebase_password_token', sign_in)
    monkeypatch.setattr(auth, 'verify_id_token', Mock(return_value=claims))
    app = create_app(service.settings, service.store, service.hardware, service.faces)
    with TestClient(app, base_url=origin, client=('127.0.0.1', 1234)) as client:
        response = client.post('/api/station/pickup-account', headers={'Origin': origin},
                               json={'email': 'test@example.com', 'password': 'test-pass'})
    assert response.status_code == status
    assert all(slot['phase'] is None for slot in service.store.slots())
    if case == 'disabled':
        sign_in.assert_not_called()


@pytest.mark.parametrize('distances,expected', [([.1,.8], 'alice'), ([.1,.2], None), ([.8,.8], None)])
def test_identification_requires_three_unique_matches_and_releases_camera(tmp_path, monkeypatch, distances, expected):
    import cv2
    import face_recognition
    import ai.face.local as local
    for uid in ('alice','bob'):
        np.save(face_path(tmp_path, uid), np.zeros(128), allow_pickle=False)
    camera = Mock()
    camera.isOpened.return_value = True
    camera.read.return_value = (True, np.zeros((4,4,3), dtype=np.uint8))
    monkeypatch.setattr(cv2, 'VideoCapture', lambda source: camera)
    monkeypatch.setattr(cv2, 'cvtColor', lambda frame, code: frame)
    encoding = Mock(return_value=[np.zeros(128)])
    monkeypatch.setattr(face_recognition, 'face_encodings', encoding)
    monkeypatch.setattr(face_recognition, 'face_distance', lambda samples, value: distances)
    ticks = itertools.count()
    monkeypatch.setattr(local, 'time', SimpleNamespace(monotonic=lambda: next(ticks), sleep=lambda _:None))
    faces = LocalFaces(Settings(mode='demo', face_dir=tmp_path, station_button_timeout_seconds=5))
    frames = []
    if expected:
        assert faces.identify(['alice','bob'], on_frame=frames.append) == expected
        assert encoding.call_count == 3
        assert len(frames) == 3
    else:
        with pytest.raises(Problem):
            faces.identify(['alice','bob'])
    camera.release.assert_called_once()
    assert not CAMERA_LOCK.locked()


def test_identification_cancellation_releases_camera(tmp_path, monkeypatch):
    import cv2
    np.save(face_path(tmp_path, 'alice'), np.zeros(128), allow_pickle=False)
    camera = Mock()
    camera.isOpened.return_value = True
    monkeypatch.setattr(cv2, 'VideoCapture', lambda source: camera)
    calls = iter([False, True])
    faces = LocalFaces(Settings(mode='demo', face_dir=tmp_path))
    with pytest.raises(ScanCancelled):
        faces.identify(['alice'], cancelled=lambda: next(calls))
    camera.release.assert_called_once()
    assert not CAMERA_LOCK.locked()
