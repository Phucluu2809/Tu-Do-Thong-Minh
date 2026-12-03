import logging

from fastapi.testclient import TestClient
from firebase_admin import auth

import gateway.server as server
from gateway.domain import Problem
from gateway.faces import DemoFaces
from gateway.hardware import SimulatedHardware
from gateway.settings import Settings
from gateway.store import MemoryStore

ORIGIN = 'http://127.0.0.1:8000'


def client_for(mode):
    settings = Settings(mode=mode, dev_reset_enabled=False)
    store = MemoryStore()
    return TestClient(server.create_app(settings, store, SimulatedHardware(settings, store.slots()), DemoFaces()),
                      base_url=ORIGIN, client=('127.0.0.1', 1234))


def test_viewer_can_read_redacted_state_but_cannot_actuate_or_manage():
    with client_for('demo') as client:
        assert client.get('/api/admin/orders').status_code == 401
        token = client.post('/api/demo/login', json={'role': 'viewer'}).json()['token']
        headers = {'Authorization': 'Bearer ' + token, 'Origin': ORIGIN}
        state = client.get('/api/state', headers=headers).json()
        assert state['orders'] == state['events'] == []
        assert len(state['slots']) == 4 and set(state['slots'][0]) == {'id', 'occupancy'}
        assert client.post('/api/station/deposit', headers=headers, json={'code': 'VN1001'}).status_code == 403
        assert client.post('/api/admin/lockers/manual', headers=headers, json={'slot':1, 'action':'open'}).status_code == 403
        assert client.post('/api/register', headers=headers, json={'code':'ABC123'}).status_code == 403
        assert client.post('/api/admin/dev/reset', headers=headers, json={'confirmation':'RESET'}).status_code == 403


def test_login_limits_failed_attempts_and_does_not_echo_password(monkeypatch):
    key = 'fixture'
    monkeypatch.setenv('FIREBASE_WEB_API_KEY', key)
    attempts = []
    def reject(api_key, email, password):
        assert api_key == key
        attempts.append(email)
        raise Problem('Không đăng nhập được.', 401)
    monkeypatch.setattr(server, 'firebase_password_token', reject)
    with client_for('production') as client:
        for _ in range(5):
            result = client.post('/api/auth/login', json={'email':' Test@example.com ', 'password':'fixture-not-real-123'})
            assert result.status_code == 401
        blocked = client.post('/api/auth/login', json={'email':'TEST@example.com', 'password':'fixture-not-real-123'})
        assert blocked.status_code == 429 and attempts == ['test@example.com'] * 5
        malformed = client.post('/api/auth/login', json={'password':'fixture-not-real-123'})
        assert malformed.status_code == 422 and 'fixture-not-real-123' not in malformed.text
        assert key not in client.get('/config.js').text


def test_login_token_and_cloud_claim_validation(monkeypatch):
    def sign_in(api_key, email, password):
        assert email == 'test@example.com'
        assert password == '111111'
        return 'fake-firebase-id'

    monkeypatch.setattr(server, 'firebase_password_token', sign_in)
    def verify(token, *, check_revoked):
        assert check_revoked
        if token != 'fake-firebase-id':
            raise ValueError('invalid ID token')
        return {'uid': 'fake-admin', 'role': 'admin', 'locker': 'LH-01'}
    monkeypatch.setattr(auth, 'verify_id_token', verify)
    with client_for('production') as client:
        result = client.post('/api/auth/login', json={'email':'test@example.com','password':'111111'})
        assert result.json() == {'token':'fake-firebase-id'}
        assert result.headers['cache-control'] == 'no-store'
        assert client.get('/api/admin/orders', headers={'Authorization':'Bearer wrong'}).status_code == 401
        assert client.get('/api/admin/orders', headers={'Authorization':'Bearer fake-firebase-id'}).status_code == 200


def test_device_credential_is_separate_from_user_access(monkeypatch):
    monkeypatch.setenv('LOCKERHUB_DEVICE_KEY', 't' * 32)
    with client_for('demo') as client:
        assert client.get('/api/device/status').status_code == 401
        assert client.get('/api/device/status', headers={'X-Device-Key':'wrong'}).status_code == 401
        headers = {'X-Device-Key':'t' * 32}
        status = client.get('/api/device/status', headers=headers)
        assert status.status_code == 200 and len(status.json()['slots']) == 4
        assert set(status.json()['slots'][0]) == {'slot','occupancy'}
        assert client.get('/api/admin/orders', headers=headers).status_code == 401
        assert client.post('/api/station/deposit', headers={**headers, 'Origin': ORIGIN},
                           json={'code':'VN1001'}).status_code == 403
