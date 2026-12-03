"""Multiple owned lockers, one verification; no physical IO or cloud."""
from unittest.mock import Mock

import pytest

from gateway.domain import LockerService, Problem
from gateway.settings import Settings
from gateway.store import MemoryStore
from gateway.hardware import SimulatedHardware
from backend.app.repositories.sqlite import SQLiteStore


@pytest.fixture(params=['memory', 'sqlite'])
def service(request, tmp_path):
    source = MemoryStore()
    source._orders['VN1001']['status'] = 'stored'
    source._slots[1]['code'] = 'VN1001'
    # Same apartment must never confer ownership.
    source._orders['SPX882194']['apt'] = 'A-0601'
    store = source if request.param == 'memory' else SQLiteStore(
        tmp_path / 'test.sqlite', initial_orders=source._orders, initial_slots=source.slots())
    settings = Settings(mode='demo', auto_close=False)
    hardware = SimulatedHardware(settings, store.slots())
    return LockerService(store, hardware, Mock(spec=['verify']), settings)


def test_one_face_opens_all_owned_slots_and_finishes_independently(service):
    result = service.start_pickup_all('GHN240810')
    service.faces.verify.assert_called_once_with('demo-resident')
    assert result['openedSlots'] == [1, 2]
    assert service.hardware.angles[:2] == [service.settings.open_angle] * 2
    assert service.hardware.angles[2] == service.settings.closed_angle
    assert service.store.order('SPX882194')['status'] == 'stored'
    first, second = result, result['pickupQueue'][0]
    assert first['ticket'] != second['ticket']
    with pytest.raises(Problem):
        service.start('GHTK093821', 'deposit')
    service.finish(first['ticket'])
    assert service.store.order(second['code'])['status'] == 'pickup'
    service.finish(second['ticket'])
    assert service.store.order(first['code'])['status'] == 'done'
    assert service.store.order(second['code'])['status'] == 'done'


def test_face_rejection_opens_nothing(service):
    service.faces.verify.side_effect = Problem('Mặt không khớp', 403)
    with pytest.raises(Problem, match='Mặt không khớp'):
        service.start_pickup_all('GHN240810')
    assert all(slot['phase'] is None for slot in service.store.slots())
    assert service.hardware.angles == [service.settings.closed_angle] * 4


def test_partial_open_error_returns_all_reserved_tickets(service):
    opened = service.hardware.open
    def fail_second(index):
        if index == 1:
            raise OSError('fake servo error')
        opened(index)
    service.hardware.open = fail_second
    result = service.start_pickup_all('GHN240810')
    second = result['pickupQueue'][0]
    assert second['openError'] and result['pickupWarnings']
    assert service.operation_status(second['ticket'])['status'] == 'error'
    assert service.store.order(second['code'])['status'] == 'pickup'
    assert service.store.order('SPX882194')['status'] == 'stored'


def test_parcel_left_in_first_slot_does_not_complete_other_slots(service):
    result = service.start_pickup_all('GHN240810')
    occupied_distance = service.hardware.distances[result['slot']]
    service.hardware.measure = lambda index: occupied_distance
    with pytest.raises(Problem, match='vẫn phát hiện kiện'):
        service.finish(result['ticket'])
    assert service.store.order('GHN240810')['status'] == 'pickup'
    assert service.store.order('VN1001')['status'] == 'pickup'


def test_store_rejects_foreign_uid_even_with_allowed_tickets(service):
    result = service.start_pickup_all('GHN240810')
    with pytest.raises(Problem, match='không thuộc'):
        service.store.reserve('SPX882194', 2, 'pickup', 'fake',
            pickup_uid='demo-resident', allowed_tickets=tuple(
                service.digest(op['ticket']) for op in [result] + result['pickupQueue']))


def test_an_existing_operation_blocks_batch_before_face_verification(service):
    service.start('SPX882194', 'pickup')
    service.faces.verify.reset_mock()
    with pytest.raises(Problem, match='đang giao nhận'):
        service.start_pickup_all('GHN240810')
    service.faces.verify.assert_not_called()


def test_restart_preserves_each_held_ticket(service):
    result = service.start_pickup_all('GHN240810')
    restarted = LockerService(service.store, service.hardware, service.faces, service.settings)
    for operation in [result] + result['pickupQueue']:
        assert restarted.operation_status(operation['ticket'])['status'] == 'held'


def test_api_returns_owned_queue_and_ignores_client_identity(service):
    from fastapi.testclient import TestClient
    from gateway.server import create_app
    origin = 'http://127.0.0.1:8000'
    with TestClient(create_app(service.settings, service.store, service.hardware, service.faces),
                    base_url=origin, client=('127.0.0.1', 1234)) as client:
        response = client.post('/api/station/pickup', headers={'Origin': origin},
            json={'code': 'GHN240810', 'uid': 'demo-other', 'verified_uid': 'demo-other'})
        assert response.status_code == 200
        assert response.json()['openedSlots'] == [1, 2]
        service.faces.verify.assert_called_once_with('demo-resident')
