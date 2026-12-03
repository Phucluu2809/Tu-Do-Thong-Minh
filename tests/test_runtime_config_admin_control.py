"""Runtime profile and Admin manual-control contracts; all hardware is simulated."""

import pytest
from fastapi.testclient import TestClient

from gateway.faces import DemoFaces
from gateway.hardware import SimulatedHardware
from gateway.server import create_app
from gateway.settings import Settings
from gateway.store import MemoryStore

ORIGIN = 'http://127.0.0.1:8000'
STATION = {'Origin': ORIGIN, 'Sec-Fetch-Site': 'same-origin'}


def write_config(path, mode):
    path.write_text(f'''active_mode = "{mode}"
[profiles.demo]
storage_backend = "legacy"
hardware_driver = "simulated"
database = "memory"
authentication = "demo"
admin_manual_control = true
[profiles.hardware]
storage_backend = "legacy"
hardware_driver = "gpio"
database = "memory"
authentication = "demo"
admin_manual_control = true
[profiles.production]
storage_backend = "legacy"
hardware_driver = "gpio"
database = "firestore"
authentication = "firebase"
admin_manual_control = true
''')


@pytest.mark.parametrize('mode', ['demo', 'hardware', 'production'])
def test_single_runtime_file_selects_every_mode(tmp_path, monkeypatch, mode):
    config = tmp_path / 'lockerhub.toml'
    write_config(config, mode)
    monkeypatch.setenv('LOCKERHUB_CONFIG', str(config))

    settings = Settings()

    assert settings.mode == mode
    assert settings.admin_manual_control is True
    assert settings.public()['runtimeConfig']['activeMode'] == mode
    assert settings.public()['runtimeConfig']['hardwareDriver'] == (
        'simulated' if mode == 'demo' else 'gpio')


def test_invalid_profile_cannot_route_demo_to_gpio(tmp_path, monkeypatch):
    config = tmp_path / 'lockerhub.toml'
    write_config(config, 'demo')
    config.write_text(config.read_text().replace(
        'hardware_driver = "simulated"', 'hardware_driver = "gpio"', 1))
    monkeypatch.setenv('LOCKERHUB_CONFIG', str(config))

    with pytest.raises(ValueError, match='không an toàn'):
        Settings()


def login(client, role):
    response = client.post('/api/demo/login', json={'role': role})
    return {'Authorization': 'Bearer ' + response.json()['token']}


@pytest.fixture
def demo_client():
    settings = Settings(mode='demo', auto_close=False)
    store = MemoryStore()
    hardware = SimulatedHardware(settings, store.slots())
    with TestClient(create_app(settings, store, hardware, DemoFaces()),
                    base_url=ORIGIN, client=('127.0.0.1', 1234)) as client:
        client.app.state.service.stop_monitor()
        yield client, store, hardware


def test_admin_live_dashboard_is_rbac_protected_and_reports_all_slots(demo_client):
    client, _, _ = demo_client
    assert client.get('/api/admin/lockers/live').status_code == 401
    assert client.get('/api/admin/lockers/live', headers=login(client, 'resident')).status_code == 403

    response = client.get('/api/admin/lockers/live', headers=login(client, 'admin'))

    assert response.status_code == 200
    data = response.json()
    assert data['mode'] == 'demo' and data['source'] == 'simulated'
    assert data['adminManualAllowed'] is True
    assert len(data['slots']) == 4
    assert all({'distance', 'occupancy', 'angle', 'doorCommand'} <= set(slot)
               for slot in data['slots'])


def test_admin_manual_open_close_ignores_inventory_and_never_writes_store(demo_client,
                                                                          monkeypatch):
    client, store, hardware = demo_client
    admin = {**login(client, 'admin'), **STATION}
    before_orders = store.orders()
    before_slots = store.slots()
    before_events = store.events()

    # Slot 1 contains a parcel in seeded demo data; manual maintenance still acts.
    for name in ('order', 'orders', 'slots', 'events', 'record_command', 'ack_command'):
        if hasattr(store, name):
            monkeypatch.setattr(store, name, lambda *a, _name=name, **k:
                                pytest.fail(f'manual control touched store.{_name}'))

    opened = client.post('/api/admin/lockers/manual', headers=admin,
                         json={'slot': 1, 'action': 'open'})
    closed = client.post('/api/admin/lockers/manual', headers=admin,
                         json={'slot': 1, 'action': 'close'})

    assert opened.status_code == 200 and opened.json()['angle'] == 0
    assert closed.status_code == 200 and closed.json()['angle'] == hardware.settings.closed_angle
    assert opened.json()['databaseWritten'] is False
    assert closed.json()['databaseWritten'] is False
    assert hardware.angles[0] == hardware.settings.closed_angle
    # Inspect private in-memory state because public store methods are guarded above.
    assert sorted(store._orders.values(), key=lambda o: o['code']) == sorted(
        before_orders, key=lambda o: o['code'])
    assert store._slots == before_slots
    assert store._events == before_events


def test_manual_control_requires_admin_and_local_station(demo_client):
    client, _, _ = demo_client
    body = {'slot': 2, 'action': 'open'}
    assert client.post('/api/admin/lockers/manual', headers=STATION, json=body).status_code == 401
    assert client.post('/api/admin/lockers/manual',
                       headers={**login(client, 'resident'), **STATION}, json=body).status_code == 403
    assert client.post('/api/admin/lockers/manual',
                       headers=login(client, 'admin'), json=body).status_code == 403


@pytest.mark.parametrize('mode', ['hardware', 'production'])
def test_manual_control_uses_controller_in_real_modes_with_fake_hardware(monkeypatch, mode):
    settings = Settings(mode=mode, auto_close=False)
    store = MemoryStore(hardware_test=True)
    hardware = SimulatedHardware(settings, store.slots())
    if mode == 'production':
        from firebase_admin import auth
        monkeypatch.setattr(auth, 'verify_id_token', lambda *a, **k: {
            'uid': 'admin-real', 'role': 'admin', 'locker': settings.locker})
    with TestClient(create_app(settings, store, hardware, DemoFaces()),
                    base_url=ORIGIN, client=('127.0.0.1', 1234)) as client:
        client.app.state.service.stop_monitor()
        headers = ({'Authorization': 'Bearer fake'} if mode == 'production'
                   else login(client, 'admin')) | STATION
        response = client.post('/api/admin/lockers/manual', headers=headers,
                               json={'slot': 4, 'action': 'open'})
        assert response.status_code == 200
        assert hardware.angles[3] == settings.open_angle
        assert response.json()['databaseWritten'] is False
