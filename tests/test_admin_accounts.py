"""Account provisioning contracts; Firebase and hardware are fully mocked."""
from types import SimpleNamespace

from fastapi.testclient import TestClient
from firebase_admin import auth

from gateway.faces import DemoFaces
from gateway.hardware import SimulatedHardware
from gateway.server import create_app
from gateway.settings import Settings
from gateway.store import MemoryStore


def production_client(monkeypatch, role='admin'):
    monkeypatch.setattr(auth, 'verify_id_token', lambda *args, **kwargs: {
        'uid': role + '-uid', 'role': role, 'locker': 'LH-01',
        'apt': 'A-0001' if role == 'resident' else '',
    })
    settings = Settings(mode='production')
    store = MemoryStore()
    app = create_app(settings, store, SimulatedHardware(settings, store.slots()), DemoFaces())
    return TestClient(app, base_url='http://127.0.0.1:8000', client=('127.0.0.1', 1234))


def station_headers():
    return {'Authorization': 'Bearer fake', 'Origin': 'http://127.0.0.1:8000'}


def test_admin_creates_resident_with_server_owned_claims(monkeypatch):
    calls = {}
    monkeypatch.setattr(auth, 'create_user', lambda **kwargs: calls.setdefault(
        'user', SimpleNamespace(uid='new-resident', **kwargs)
    ))
    monkeypatch.setattr(auth, 'set_custom_user_claims', lambda uid, claims: calls.update(uid=uid, claims=claims))

    with production_client(monkeypatch) as client:
        response = client.post('/api/admin/accounts', headers=station_headers(), json={
            'name': ' Nguyễn Văn A ', 'email': ' Resident@Example.com ',
            'apt': ' a-0601 ', 'password': 'a9Vx2Q',
        })

    assert response.status_code == 201
    assert response.json() == {
        'uid': 'new-resident', 'email': 'resident@example.com', 'name': 'Nguyễn Văn A',
        'apt': 'A-0601', 'role': 'resident', 'locker': 'LH-01',
    }
    assert calls['claims'] == {'role': 'resident', 'locker': 'LH-01', 'apt': 'A-0601'}
    assert calls['user'].password == 'a9Vx2Q'
    assert 'password' not in response.json()


def test_account_creation_rejects_short_or_example_passwords(monkeypatch):
    monkeypatch.setattr(auth, 'create_user', lambda **kwargs: (_ for _ in ()).throw(AssertionError('must not create')))
    with production_client(monkeypatch) as client:
        for password in ('a9Vx2', '111111', '123456'):
            response = client.post('/api/admin/accounts', headers=station_headers(), json={
                'name': 'A', 'email': 'a@example.com', 'apt': 'A1', 'password': password,
            })
            assert response.status_code == 422
            assert password not in response.text


def test_account_creation_requires_admin_and_local_station(monkeypatch):
    monkeypatch.setattr(auth, 'create_user', lambda **kwargs: (_ for _ in ()).throw(AssertionError('must not create')))
    payload = {'name': 'A', 'email': 'a@example.com', 'apt': 'A1', 'password': '123456'}
    with production_client(monkeypatch, role='resident') as client:
        assert client.post('/api/admin/accounts', headers=station_headers(), json=payload).status_code == 403
    with production_client(monkeypatch) as client:
        assert client.post('/api/admin/accounts', headers={'Authorization': 'Bearer fake'}, json=payload).status_code == 403


def test_claim_failure_deletes_incomplete_firebase_user(monkeypatch):
    deleted = []
    monkeypatch.setattr(auth, 'create_user', lambda **kwargs: SimpleNamespace(uid='rollback-me'))
    monkeypatch.setattr(auth, 'set_custom_user_claims', lambda *args: (_ for _ in ()).throw(RuntimeError('offline')))
    monkeypatch.setattr(auth, 'delete_user', deleted.append)
    with production_client(monkeypatch) as client:
        response = client.post('/api/admin/accounts', headers=station_headers(), json={
            'name': 'A', 'email': 'a@example.com', 'apt': 'A1', 'password': 'temporary-secret',
        })
    assert response.status_code == 503
    assert deleted == ['rollback-me']


def test_non_production_never_writes_firebase(monkeypatch):
    monkeypatch.setattr(auth, 'create_user', lambda **kwargs: (_ for _ in ()).throw(AssertionError('must not create')))
    settings = Settings(mode='demo')
    with TestClient(create_app(settings), base_url='http://127.0.0.1:8000', client=('127.0.0.1', 1234)) as client:
        token = client.post('/api/demo/login', json={'role': 'admin'}).json()['token']
        response = client.post('/api/admin/accounts', headers={
            'Authorization': 'Bearer ' + token, 'Origin': 'http://127.0.0.1:8000',
        }, json={'name': 'A', 'email': 'a@example.com', 'apt': 'A1', 'password': '123456'})
    assert response.status_code == 409

