from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from pathlib import Path
import hashlib
import json
import os
import sqlite3

import numpy as np
import pytest
from cryptography.fernet import Fernet
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from fastapi.testclient import TestClient

from ai.face.local import LocalFaces, face_path
from backend.app.repositories.sqlite import SQLiteStore
from gateway.domain import LockerService, Problem
from gateway.faces import DemoFaces
from gateway.hardware import SimulatedHardware
from gateway.privacy import DataProtection
from gateway.server import create_app
from gateway.settings import Settings
from gateway.station_access import StationAccess
from gateway.store import MemoryStore
from tools.verify_update import stage_update
from tools.lockerhub_heartbeat import send

ORIGIN = 'http://127.0.0.1:8000'
STATION = {'Origin': ORIGIN}


def login(client, role):
    token = client.post('/api/demo/login', json={'role': role}).json()['token']
    return {'Authorization': f'Bearer {token}'}


def station_client(settings=None):
    return TestClient(create_app(settings or Settings(mode='demo', storage_backend='legacy')),
                      base_url=ORIGIN, client=('127.0.0.1', 1234))


def test_otp_claim_is_atomic_and_expires():
    clock = [0]
    access = StationAccess(clock=lambda: clock[0])
    code = access.issue_code('resident')['code']

    def attempt():
        try:
            return access.consume_code(code)
        except Problem:
            return None

    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda _: attempt(), range(2)))
    assert results.count('resident') == 1
    old = access.issue_code('resident')['code']
    new = access.issue_code('resident')['code']
    with pytest.raises(Problem):
        access.consume_code(old)
    clock[0] += access.OTP_SECONDS
    with pytest.raises(Problem):
        access.consume_code(new)


def test_otp_uses_verified_resident_and_opens_only_owned_slot():
    with station_client() as client:
        resident = login(client, 'resident')
        viewer = login(client, 'viewer')
        assert client.post('/api/pickup/otp', headers=viewer).status_code == 403
        code = client.post('/api/pickup/otp', headers=resident).json()['code']
        assert client.post('/api/station/pickup-otp', json={'code': code}).status_code == 403
        response = client.post('/api/station/pickup-otp', headers=STATION,
                               json={'code': code, 'uid': 'demo-other'})
        assert response.status_code == 200
        assert response.json()['openedSlots'] == [1]
        assert client.app.state.service.store.order('SPX882194')['status'] == 'stored'
        assert client.post('/api/station/pickup-otp', headers=STATION, json={'code': code}).status_code == 403


def test_remote_command_needs_admin_and_station_approval():
    with station_client() as client:
        admin = login(client, 'admin')
        resident = login(client, 'resident')
        srv = client.app.state.service
        assert client.post('/api/admin/remote-open', headers=resident, json={'slot': 2}).status_code == 403
        request = client.post('/api/admin/remote-open', headers=admin, json={'slot': 2})
        assert request.status_code == 202
        assert srv.hardware.angles[1] == srv.settings.closed_angle
        path = '/api/station/remote-open/' + request.json()['id']
        assert client.post(path, headers=admin, json={'physically_checked': True}).status_code == 403
        assert client.post(path, headers=admin | STATION, json={'physically_checked': False}).status_code == 422
        approved = client.post(path, headers=admin | STATION, json={'physically_checked': True})
        assert approved.status_code == 200
        assert client.post(path, headers=admin | STATION, json={'physically_checked': True}).status_code == 409
        assert srv.store.slots()[1]['phase'] is None
        assert srv.hardware.angles[1] == srv.settings.open_angle
        assert srv.diagnostics()['slots'][1]['maintenanceOpen']
        assert any('bảo trì ngăn 02' in event['text'] for event in srv.store.events())
        with pytest.raises(Problem, match='vùng cửa'):
            srv.admin_manual_move(2, 'close')
        srv.admin_manual_move(2, 'close', clearance_confirmed=True)
        assert not srv.diagnostics()['slots'][1]['maintenanceOpen']


def test_maintenance_hold_survives_gateway_restart(tmp_path):
    settings = Settings(mode='demo')
    store = MemoryStore()
    hardware = SimulatedHardware(settings, store.slots())
    service = LockerService(store, hardware, DemoFaces(), settings, maintenance_dir=tmp_path)
    service.open_empty_for_maintenance(2, 'cba123', 'requester', 'operator')
    restored = LockerService(store, hardware, DemoFaces(), settings, maintenance_dir=tmp_path)
    assert restored.diagnostics()['slots'][1]['maintenanceOpen']
    restored.admin_manual_move(2, 'close', True)
    assert not (tmp_path / '1').exists()


def test_heartbeat_key_is_separate_and_expires(monkeypatch):
    monkeypatch.setenv('LOCKERHUB_HEARTBEAT_KEY', 'h' * 32)
    monkeypatch.setenv('LOCKERHUB_DEVICE_KEY', 'd' * 32)
    with station_client() as client:
        assert client.get('/api/health').json()['deviceHeartbeat']['status'] == 'waiting'
        assert client.post('/api/device/heartbeat', headers={'X-Heartbeat-Key': 'd' * 32}).status_code == 401
        assert client.post('/api/device/heartbeat', headers={'X-Heartbeat-Key': 'h' * 32}).status_code == 200
        assert client.get('/api/health').json()['deviceHeartbeat']['status'] == 'online'
    clock = [0]
    access = StationAccess(clock=lambda: clock[0])
    access.record_heartbeat()
    clock[0] = 76
    assert access.connection(True)['status'] == 'offline'


def test_heartbeat_sender_requires_https_and_does_not_follow_redirects(monkeypatch):
    attempts = []
    def post(url, **kwargs):
        attempts.append((url, kwargs))
        return type('Response', (), {'status_code': 302})()
    monkeypatch.setattr('tools.lockerhub_heartbeat.requests.post', post)
    with pytest.raises(ValueError):
        send('http://example.test/api/device/heartbeat', 'h' * 32)
    assert attempts == []
    with pytest.raises(RuntimeError, match='302'):
        send('https://example.test/api/device/heartbeat', 'h' * 32)
    assert attempts[0][1]['verify'] is True
    assert attempts[0][1]['allow_redirects'] is False


def test_privacy_encrypts_log_and_outbox_and_expires_only_history(tmp_path):
    protector = DataProtection(Fernet.generate_key())
    path = tmp_path / 'station.sqlite'
    store = SQLiteStore(path, protection=protector)
    store.register('PARCEL73', {'uid': 'resident-private', 'apt': 'A1'})
    old = (datetime.now(timezone.utc) - timedelta(days=91)).isoformat()
    with sqlite3.connect(path) as db:
        event = db.execute('SELECT data FROM events').fetchone()[0]
        outbox = db.execute('SELECT payload_json,aggregate_id FROM sync_outbox').fetchone()
        assert 'PARCEL73' not in event and 'resident-private' not in event and 'sealed' in event
        assert all('PARCEL73' not in field for field in outbox)
        db.execute('UPDATE events SET data = json_set(data, \'$.at\', ?)', (old,))
    assert store.events() == []
    store.prune_events(protector.event_cutoff())
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT COUNT(*) FROM events').fetchone()[0] == 0
    assert store.order('PARCEL73')['status'] == 'waiting'
    assert store.outbox_pending() == 1


def test_face_sample_encrypted_and_expired(tmp_path):
    protection = DataProtection(Fernet.generate_key(), face_days=10)
    faces = LocalFaces(Settings(mode='demo'), face_dir=tmp_path, protection=protection)
    faces._save('alice', np.zeros(128))
    path = face_path(tmp_path, 'alice')
    assert path.read_bytes().startswith(DataProtection.FACE_PREFIX)
    np.testing.assert_array_equal(faces._load(path), np.zeros(128))
    old = (datetime.now(timezone.utc) - timedelta(days=11)).timestamp()
    os.utime(path, (old, old))
    assert not faces.status('alice')['enrolled']
    faces.prune_expired()
    assert not path.exists()


def test_signed_update_stages_only_verified_bytes(tmp_path):
    from cryptography.exceptions import InvalidSignature
    private = Ed25519PrivateKey.generate()
    key, manifest, signature, artifact, staged = (
        tmp_path / name for name in ('key.pem', 'manifest.json', 'manifest.sig', 'release.tgz', 'staged.tgz'))
    key.write_bytes(private.public_key().public_bytes(Encoding.PEM, PublicFormat.SubjectPublicKeyInfo))
    artifact.write_bytes(b'release')
    manifest.write_text(json.dumps({'version': '1', 'artifact': artifact.name,
                                   'sha256': hashlib.sha256(b'release').hexdigest()}))
    signature.write_bytes(private.sign(manifest.read_bytes()))
    artifact.write_bytes(b'changed')
    with pytest.raises(ValueError, match='SHA-256'):
        stage_update(key, manifest, signature, artifact, staged)
    assert not staged.exists()
    artifact.write_bytes(b'release')
    assert stage_update(key, manifest, signature, artifact, staged) == '1'
    assert staged.read_bytes() == b'release'
    signature.write_bytes(b'\0' * 64)
    with pytest.raises(InvalidSignature):
        stage_update(key, manifest, signature, artifact, tmp_path / 'bad.tgz')
    assert not (tmp_path / 'bad.tgz').exists()
