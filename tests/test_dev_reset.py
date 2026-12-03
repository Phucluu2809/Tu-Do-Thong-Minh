from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from gateway.settings import Settings
from gateway.store import MemoryStore
from gateway.hardware import SimulatedHardware
from gateway.faces import DemoFaces
from gateway.domain import LockerService, Problem
from gateway.server import create_app
from backend.app.repositories.sqlite import SQLiteStore


@pytest.fixture(params=['memory', 'sqlite'])
def service(request, tmp_path):
    seed = MemoryStore()
    store = seed if request.param == 'memory' else SQLiteStore(tmp_path / 'test.db',
        initial_orders={o['code']: o for o in seed.orders()}, initial_slots=seed.slots())
    settings = Settings(mode='demo', auto_close=False, dev_reset_enabled=True)
    return LockerService(store, SimulatedHardware(settings, store.slots()), DemoFaces(), settings)


def test_reset_preserves_orders_and_history_without_moving_hardware(service):
    operation = service.start('VN1001', 'deposit')
    before = {o['code']: o for o in service.store.orders()}
    events = service.store.events()
    service.hardware.open = Mock(side_effect=AssertionError('must not move'))
    service.hardware.close = Mock(side_effect=AssertionError('must not move'))
    result = service.dev_reset('admin', 'RESET', True)
    assert result['hardwareMoved'] is False
    assert all(not s['phase'] and not s['code'] and not s['pending'] and not s['ticketHash']
               for s in service.store.slots())
    assert {o['code'] for o in service.store.orders()} == set(before)
    for order in service.store.orders():
        expected = 'waiting' if before[order['code']]['status'] in ('deposit', 'pickup', 'stored') else before[order['code']]['status']
        assert order['status'] == expected
        assert order['uid'] == before[order['code']]['uid']
    assert all(event in service.store.events() for event in events)
    assert 'RESET DEV' in service.store.events()[0]['text']
    with pytest.raises(Problem):
        service.finish(operation['ticket'])
    service.hardware.open.assert_not_called()
    service.hardware.close.assert_not_called()


def test_reset_held_pickup(service):
    operation = service.start('GHN240810', 'pickup')
    service.dev_reset('admin', 'RESET', True)
    assert service.store.order('GHN240810')['status'] == 'waiting'
    assert service.digest(operation['ticket']) not in service.operations


def test_disabled_unconfirmed_and_busy_reset_do_not_write(service):
    before = service.store.slots()
    for confirmation, checked in [('RESET', False), ('wrong', True)]:
        with pytest.raises(Problem):
            service.dev_reset('admin', confirmation, checked)
    service.settings.dev_reset_enabled = False
    with pytest.raises(Problem) as exc:
        service.dev_reset('admin', 'RESET', True)
    assert exc.value.status == 404
    service.settings.dev_reset_enabled = True
    with service.lock:
        with pytest.raises(Problem):
            service.dev_reset('admin', 'RESET', True)
    assert service.store.slots() == before


def test_api_requires_admin_station_and_confirmation(service):
    origin = 'http://127.0.0.1:8000'
    with TestClient(create_app(service.settings, service.store, service.hardware, service.faces),
                    base_url=origin, client=('127.0.0.1', 1000)) as client:
        payload = {'confirmation':'RESET', 'physically_checked':True}
        headers = {'Origin':origin}
        assert client.post('/api/admin/dev/reset', headers=headers, json=payload).status_code == 401
        token = client.post('/api/demo/login', json={'role':'resident'}).json()['token']
        headers['Authorization'] = 'Bearer ' + token
        assert client.post('/api/admin/dev/reset', headers=headers, json=payload).status_code == 403
        token = client.post('/api/demo/login', json={'role':'admin'}).json()['token']
        headers['Authorization'] = 'Bearer ' + token
        assert client.post('/api/admin/dev/reset', headers={'Authorization':headers['Authorization']}, json=payload).status_code == 403
        assert client.post('/api/admin/dev/reset', headers=headers, json={**payload,'physically_checked':False}).status_code == 422
        assert client.post('/api/admin/dev/reset', headers=headers, json=payload).status_code == 200
        service.settings.dev_reset_enabled = False
        assert client.post('/api/admin/dev/reset', headers=headers, json=payload).status_code == 404
