"""Main workflow integration using fake IO; no actual GPIO, camera or Firebase."""
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from gateway.domain import LockerService, Problem
from gateway.faces import DemoFaces
from gateway.hardware import SimulatedHardware
from gateway.server import create_app
from gateway.settings import Settings
from gateway.store import MemoryStore

ORIGIN = 'http://127.0.0.1:8000'
STATION = {'Origin': ORIGIN, 'Sec-Fetch-Site': 'same-origin'}


def make_service(**options):
    options.setdefault('auto_hold', 8)  # Existing scenarios explicitly exercise 8s.
    settings = Settings(mode='demo', **options)
    store = MemoryStore()
    hardware = SimulatedHardware(settings, store.slots())
    return LockerService(store, hardware, DemoFaces(), settings)


def advance(service, seconds, start=0):
    with patch('gateway.domain.time.sleep'):
        for at in range(start, seconds + 1):
            service.tick_auto_close(clock=at)


def test_auto_deposit_completes_main_order_slot_and_receipt_after_eight_seconds():
    service = make_service()
    op = service.start('VN1001', 'deposit')
    service.demo_parcel(op['ticket'])
    advance(service, 7)
    assert service.store.order('VN1001')['status'] == 'deposit'
    assert service.operation_status(op['ticket'])['elapsed'] == 7
    advance(service, 8, start=8)
    assert service.hardware.angles[op['slot']] == service.settings.closed_angle
    assert service.store.order('VN1001')['status'] == 'stored'
    assert service.store.slots()[op['slot']]['code'] == 'VN1001'
    assert service.operation_status(op['ticket'])['status'] == 'completed'


def test_auto_deposit_waits_for_clearance_and_resets_if_reading_is_unstable():
    service = make_service()
    op = service.start('VN1001', 'deposit')
    service.demo_parcel(op['ticket'])
    service.demo_clearance(op['ticket'], blocked=True)
    advance(service, 5)
    assert service.store.order('VN1001')['status'] == 'deposit'
    assert service.operation_status(op['ticket'])['elapsed'] == 0

    service.demo_clearance(op['ticket'], blocked=False)
    advance(service, 12, start=6)
    assert service.operation_status(op['ticket'])['elapsed'] == 6
    service.operations[service.digest(op['ticket'])]['clearance_distance_cm'] = 23.0
    advance(service, 20, start=13)
    assert service.store.order('VN1001')['status'] == 'deposit'
    assert service.operation_status(op['ticket'])['elapsed'] == 7
    advance(service, 21, start=21)
    assert service.store.order('VN1001')['status'] == 'stored'
    with pytest.raises(Problem, match='đặt kiện trước'):
        service.demo_clearance(op['ticket'], blocked=True)


@pytest.mark.parametrize('bad', [None, 7, 7.1, 1, float('nan')])
def test_auto_deposit_resets_on_invalid_or_outside_measurement(bad):
    service = make_service(parcel_presence_threshold_cm=7)
    op = service.start('VN1001', 'deposit')
    service.demo_parcel(op['ticket'])
    advance(service, 6)
    service.hardware.distances[op['slot']] = bad
    advance(service, 7, start=7)
    assert service.operation_status(op['ticket'])['elapsed'] == 0
    service.hardware.distances[op['slot']] = 6.9
    advance(service, 15, start=8)
    assert service.store.order('VN1001')['status'] == 'deposit'
    advance(service, 16, start=16)
    assert service.store.order('VN1001')['status'] == 'stored'


def test_auto_close_failure_holds_transaction_and_does_not_retry_blindly():
    service = make_service()
    op = service.start('VN1001', 'deposit')
    service.demo_parcel(op['ticket'])
    with patch.object(service.hardware, 'close', side_effect=OSError('fake IO fault')) as close:
        advance(service, 10)
        assert close.call_count == 1
    assert service.operation_status(op['ticket'])['status'] == 'error'
    assert service.store.slots()[op['slot']]['phase'] == 'deposit'
    assert service.store.receipt(service.digest(op['ticket'])) is None
    service.reopen(op['ticket'])
    with patch('gateway.domain.time.sleep'):
        assert service.finish(op['ticket'])['status'] == 'completed'


def test_auto_close_only_applies_to_deposit_and_can_be_disabled():
    service = make_service()
    op = service.start('GHN240810', 'pickup')
    service.hardware.distances[op['slot']] = 5
    advance(service, 12)
    assert service.store.order('GHN240810')['status'] == 'pickup'
    assert service.operation_status(op['ticket'])['autoClose']
    service = make_service(auto_close=False)
    op = service.start('VN1001', 'deposit')
    service.demo_parcel(op['ticket'])
    advance(service, 12)
    assert service.store.order('VN1001')['status'] == 'deposit'


def test_completion_retry_and_process_restart_return_receipt_without_moving_servo():
    service = make_service()
    op = service.start('VN1001', 'deposit')
    with patch('gateway.domain.time.sleep'):
        receipt = service.finish(op['ticket'])
    events = len(service.store.events())
    restarted = LockerService(service.store, service.hardware, DemoFaces(), service.settings)
    with patch.object(service.hardware, 'close') as close:
        assert restarted.finish(op['ticket']) == receipt
        assert restarted.operation_status(op['ticket']) == receipt
        close.assert_not_called()
    assert len(service.store.events()) == events


def test_restart_keeps_incomplete_slot_held_and_does_not_auto_resume_hardware():
    service = make_service()
    op = service.start('VN1001', 'deposit')
    service.demo_parcel(op['ticket'])
    restarted = LockerService(service.store, service.hardware, DemoFaces(), service.settings)
    advance(restarted, 20)
    assert restarted.operation_status(op['ticket'])['status'] == 'held'
    assert service.store.order('VN1001')['status'] == 'deposit'


def test_missed_samples_reset_elapsed_time():
    service = make_service()
    op = service.start('VN1001', 'deposit')
    service.demo_parcel(op['ticket'])
    advance(service, 6)
    advance(service, 10, start=10)
    assert service.operation_status(op['ticket'])['elapsed'] == 0


def test_database_completion_error_does_not_write_receipt_or_release_slot():
    service = make_service()
    op = service.start('VN1001', 'deposit')
    with patch.object(service.store, 'complete', side_effect=OSError('fake database fault')), patch('gateway.domain.time.sleep'):
        with pytest.raises(Problem):
            service.finish(op['ticket'])
    assert service.store.order('VN1001')['status'] == 'deposit'
    assert service.store.slots()[op['slot']]['phase'] == 'deposit'
    assert service.store.receipt(service.digest(op['ticket'])) is None


def test_status_polling_does_not_exhaust_actuation_limit_and_is_station_only():
    with TestClient(create_app(Settings(mode='demo')), base_url=ORIGIN, client=('127.0.0.1', 1234)) as client:
        config = client.get('/config.js').text
        servo = client.app.state.settings
        assert f'"closedAngle": {servo.closed_angle}' in config and f'"openAngle": {servo.open_angle}' in config
        op = client.post('/api/station/deposit', headers=STATION, json={'code':'VN1001'}).json()
        for _ in range(25):
            assert client.post('/api/station/status', headers=STATION, json={'ticket':op['ticket']}).status_code == 200
        assert client.post('/api/station/status', json={'ticket':op['ticket']}).status_code == 403
        assert client.post('/api/station/status', headers=STATION, json={'ticket':'x' * 43}).status_code == 404
        assert client.post('/api/demo/parcel', headers=STATION, json={'ticket':op['ticket']}).status_code == 200
        assert client.post('/api/station/complete', headers=STATION, json={'ticket':op['ticket']}).status_code == 200


def test_demo_clearance_control_is_station_only_and_not_exposed_in_hardware_mode():
    with TestClient(create_app(Settings(mode='demo')), base_url=ORIGIN, client=('127.0.0.1', 1234)) as client:
        op = client.post('/api/station/deposit', headers=STATION, json={'code':'VN1001'}).json()
        payload = {'ticket':op['ticket'], 'blocked':True}
        assert client.post('/api/demo/clearance', json=payload).status_code == 403
        assert client.post('/api/demo/clearance', headers=STATION, json=payload).status_code == 409
        assert client.post('/api/demo/parcel', headers=STATION, json={'ticket':op['ticket']}).status_code == 200
        response = client.post('/api/demo/clearance', headers=STATION, json=payload)
        assert response.status_code == 200
        assert response.json()['clearanceDistanceCm'] == 8.0

    settings = Settings(mode='hardware', auto_close=True)
    store = MemoryStore(hardware_test=True)
    hardware = SimulatedHardware(settings, store.slots())
    with TestClient(create_app(settings, store, hardware, DemoFaces()), base_url=ORIGIN,
                    client=('127.0.0.1', 1234)) as client:
        assert client.post('/api/demo/clearance', headers=STATION,
                           json={'ticket':'x' * 43, 'blocked':True}).status_code == 404


def test_qr_scan_endpoint_does_not_open_or_reserve_any_slot(monkeypatch):
    settings = Settings(mode='production')
    store = MemoryStore()
    hardware = SimulatedHardware(settings, store.slots())
    with TestClient(create_app(settings, store, hardware, DemoFaces()), base_url=ORIGIN, client=('127.0.0.1', 1234)) as client:
        monkeypatch.setattr(client.app.state.scanner, 'scan', lambda **_: {'code':'VN1001'})
        assert client.post('/api/station/scan-mode', headers=STATION, json={'mode':'qr'}).status_code == 200
        with patch.object(hardware, 'open') as opened:
            assert client.post('/api/station/scan', headers=STATION, json={}).json() == {'code':'VN1001'}
            opened.assert_not_called()
        assert all(slot['phase'] is None for slot in store.slots())
