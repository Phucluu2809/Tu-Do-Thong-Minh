import threading
from concurrent.futures import ThreadPoolExecutor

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


@pytest.fixture
def client():
    with TestClient(create_app(Settings(mode='demo')), base_url=ORIGIN, client=('127.0.0.1', 1234)) as client:
        yield client


def login(client, role):
    result = client.post('/api/demo/login', json={'role': role})
    assert result.status_code == 200
    return {'Authorization': 'Bearer ' + result.json()['token']}


def test_public_station_exposes_no_private_orders(client):
    assert client.get('/').status_code == 200
    assert client.get('/api/state').status_code == 401
    assert client.get('/api/me').status_code == 401
    config = client.get('/config.js').text
    assert 'private_key' not in config and 'GOOGLE_APPLICATION_CREDENTIALS' not in config


def test_resident_scope_is_uid_not_apartment(client):
    headers = login(client, 'resident')
    store = client.app.state.service.store
    store.register('OTHER001', {'uid': 'other-uid', 'apt': 'A-0601'})
    result = client.get('/api/state', headers=headers).json()
    assert 'slots' not in result and 'events' not in result
    assert result['orders'] and all(o['uid'] == 'demo-resident' for o in result['orders'])
    assert 'OTHER001' not in [o['code'] for o in result['orders']]


def test_server_uses_identity_and_rejects_duplicate_code(client):
    headers = login(client, 'resident')
    payload = {'code': ' new_123 ', 'uid': 'other', 'role': 'admin', 'apt': 'FAKE'}
    assert client.post('/api/register', headers=headers, json=payload).status_code == 201
    order = client.app.state.service.store.order('NEW_123')
    assert order['uid'] == 'demo-resident' and order['apt'] == 'A-0601'
    assert client.post('/api/register', headers=headers, json={'code': 'NEW_123'}).status_code == 409
    assert client.post('/api/register', headers=headers, json={'code': '<script>'}).status_code == 422
    assert client.post('/api/register', headers=login(client, 'admin'), json={'code': 'ADMIN001'}).status_code == 403


def test_admin_has_inventory_and_events_but_no_capability_hash(client):
    operation = client.post('/api/station/deposit', headers=STATION, json={'code':'VN1001'}).json()
    state = client.get('/api/state', headers=login(client, 'admin')).json()
    assert len(state['slots']) == 4 and state['events']
    assert [slot['emptyCm'] for slot in state['slots']] == list(client.app.state.settings.empty_cm)
    assert all('ticketHash' not in slot for slot in state['slots'])
    assert state['slots'][operation['slot']]['phase'] == 'deposit'


@pytest.mark.parametrize('headers', [{}, {'Origin':'https://attacker.test'}, {'Origin':ORIGIN, 'Sec-Fetch-Site':'cross-site'}])
def test_station_rejects_missing_or_wrong_origin(client, headers):
    assert client.post('/api/station/deposit', headers=headers, json={'code':'VN1001'}).status_code == 403


def test_external_clients_cannot_actuate_even_with_admin_token():
    with TestClient(create_app(Settings(mode='demo')), base_url=ORIGIN, client=('192.168.1.10', 1234)) as client:
        headers = {**login(client,'admin'), **STATION}
        assert client.post('/api/station/deposit', headers=headers, json={'code':'VN1001'}).status_code == 403


def test_full_deposit_pickup_cycle_and_replay(client):
    result = client.post('/api/station/deposit', headers=STATION, json={'code':'vn1001'})
    assert result.status_code == 200
    operation = result.json()
    service = client.app.state.service
    index = operation['slot']
    assert service.hardware.display_message_lines == (
        f'LENH MO NGAN {index + 1:02d}', 'RUT TAY KHOI CUA')
    assert service.hardware.angles[index] == service.settings.open_angle
    assert service.store.order('VN1001')['status'] == 'deposit'
    assert client.post('/api/station/complete', headers=STATION, json={'ticket':'x'*43}).status_code == 404
    assert client.post('/api/station/complete', headers=STATION, json={'ticket':operation['ticket']}).status_code == 200
    assert service.hardware.angles[index] == service.settings.closed_angle
    assert service.store.order('VN1001')['status'] == 'stored'
    assert service.hardware.display_message_lines == ('DA NHAN KIEN', 'KIEM TRA CUA')
    deadline = service.display_idle_deadline
    assert deadline is not None
    service._tick_display_idle(clock=deadline - 0.1)
    assert service.hardware.display_message_lines == ('DA NHAN KIEN', 'KIEM TRA CUA')
    service._tick_display_idle(clock=deadline)
    assert service.hardware.display_message_lines == ('TU DANG NGHI', 'NHAN NUT DE QUET')
    assert service.store.slots()[index]['code'] == 'VN1001'
    assert client.post('/api/station/complete', headers=STATION, json={'ticket':operation['ticket']}).json()['status'] == 'completed'
    pickup = client.post('/api/station/pickup', headers=STATION, json={'code':'VN1001'}).json()
    assert pickup['slot'] == index
    assert client.post('/api/station/complete', headers=STATION, json={'ticket':pickup['ticket']}).status_code == 200
    assert service.store.order('VN1001')['status'] == 'done'
    assert service.hardware.display_message_lines == ('DA LAY HANG', 'KIEM TRA CUA')
    deadline = service.display_idle_deadline
    assert deadline is not None
    service._tick_display_idle(clock=deadline)
    assert service.hardware.display_message_lines == ('TU DANG NGHI', 'NHAN NUT DE QUET')
    assert service.store.slots()[index]['code'] is None
    assert client.post('/api/station/deposit', headers=STATION, json={'code':'VN1001'}).status_code == 409


def test_held_transaction_blocks_next_request(client):
    assert client.post('/api/station/deposit', headers=STATION, json={'code':'VN1001'}).status_code == 200
    assert client.post('/api/station/deposit', headers=STATION, json={'code':'GHTK093821'}).status_code == 409
    assert client.app.state.service.store.order('GHTK093821')['status'] == 'waiting'


def service_for_test(**settings_overrides):
    settings = Settings(mode='demo', **settings_overrides)
    store = MemoryStore()
    hardware = SimulatedHardware(settings, store.slots())
    return LockerService(store, hardware, DemoFaces(), settings)


def test_lcd_warns_after_open_and_before_close():
    service = service_for_test()
    operation = service.start('VN1001', 'deposit')
    index = operation['slot']
    assert service.hardware.display_message_lines == (
        f'LENH MO NGAN {index + 1:02d}', 'RUT TAY KHOI CUA')

    messages_at_close = []
    close = service.hardware.close

    def observe_close(slot):
        messages_at_close.append(service.hardware.display_message_lines)
        close(slot)

    service.hardware.close = observe_close
    service.finish(operation['ticket'])

    assert messages_at_close == [('RUT TAY KHOI CUA', 'DONG SAU KHI XA')]


def test_gpio_failure_retains_durable_reservation():
    service = service_for_test()
    def fail(index):
        raise OSError('GPIO unavailable')
    service.hardware.open = fail
    with pytest.raises(Problem, match='giữ'):
        service.start('VN1001', 'deposit')
    assert service.store.order('VN1001')['status'] == 'deposit'
    assert any(s['pending'] == 'VN1001' and s['phase'] == 'deposit' for s in service.store.slots())


def test_lcd_write_failure_is_logged_without_blocking_transaction(caplog):
    service = service_for_test()

    def fail_display(*_):
        raise OSError('I2C unavailable')

    service.hardware.show_message = fail_display
    operation = service.start('VN1001', 'deposit')

    assert operation['phase'] == 'deposit'
    assert service.store.order('VN1001')['status'] == 'deposit'
    assert 'Không thể cập nhật LCD' in caplog.text


def test_failed_sensor_confirmation_can_reopen_and_retry():
    service = service_for_test()
    operation = service.start('VN1001', 'deposit')
    read = service.hardware.measure
    service.hardware.measure = lambda i: None
    with pytest.raises(Problem, match='Cảm biến'):
        service.finish(operation['ticket'])
    assert service.hardware.display_message_lines == ('CAM BIEN LOI', 'GOI QUAN LY')
    assert service.store.order('VN1001')['status'] == 'deposit'
    assert service.store.slots()[operation['slot']]['phase'] == 'deposit'
    service.reopen(operation['ticket'])
    assert service.hardware.display_message_lines == (
        f'LENH MO NGAN {operation["slot"] + 1:02d}', 'RUT TAY KHOI CUA')
    assert service.hardware.angles[operation['slot']] == service.settings.open_angle
    service.hardware.measure = read
    service.finish(operation['ticket'])
    assert service.store.order('VN1001')['status'] == 'stored'


def test_admin_state_uses_cached_telemetry_without_triggering_gpio_round():
    service = service_for_test()
    service.sample_diagnostics()
    service.hardware.measure_all = lambda: pytest.fail('state() must use cached telemetry')

    state = service.state({'uid': 'admin-1', 'role': 'admin'})

    assert len(state['slots']) == 4
    assert all(slot['distance'] is not None for slot in state['slots'])


def test_unknown_sensor_never_becomes_free_slot():
    service = service_for_test()
    service.hardware.measure_all = lambda: [None]*4
    with pytest.raises(Problem, match='ngăn trống'):
        service.start('VN1001', 'deposit')
    assert service.store.order('VN1001')['status'] == 'waiting'
    assert all(angle == service.settings.closed_angle for angle in service.hardware.angles)


@pytest.mark.parametrize('distance', [9.9, 13.1, 49, None])
def test_expected_empty_slot_outside_10_to_13_cm_needs_inspection(distance):
    service = service_for_test(parcel_presence_threshold_cm=None)
    assert service.occupancy(0, distance, expected_occupied=False) == 'unknown'


@pytest.mark.parametrize('distance', [10, 11.5, 13])
def test_expected_empty_slot_is_confirmed_only_inside_10_to_13_cm(distance):
    service = service_for_test(parcel_presence_threshold_cm=None)
    assert service.occupancy(0, distance, expected_occupied=False) == 'empty'


def test_expected_occupied_slot_keeps_parcel_detection_outside_empty_band():
    service = service_for_test(parcel_presence_threshold_cm=None)
    occupied_distance = min(9.9, service.settings.empty_cm[0] - service.settings.drop_cm)
    assert service.occupancy(0, occupied_distance, expected_occupied=True) == 'occupied'
    assert service.occupancy(0, 11.5, expected_occupied=True) == 'empty'


def test_full_locker_does_not_overwrite_any_order():
    service = service_for_test(parcel_presence_threshold_cm=7)
    service.hardware.measure_all = lambda: [6] * 4
    before = service.store.slots()
    with pytest.raises(Problem, match='ngăn trống'):
        service.start('VN1001', 'deposit')
    assert service.store.slots() == before


def test_face_mismatch_never_reserves_or_opens():
    service = service_for_test()
    def reject(uid):
        raise Problem('Mặt không khớp',403)
    service.faces.verify = reject
    with pytest.raises(Problem, match='không khớp'):
        service.start('GHN240810','pickup')
    assert service.store.order('GHN240810')['status'] == 'stored'
    assert service.hardware.angles[0] == service.settings.closed_angle


def test_concurrent_requests_only_one_reservation():
    service = service_for_test()
    barrier = threading.Barrier(2)
    def start(code):
        barrier.wait()
        try:
            return service.start(code,'deposit')
        except Problem:
            return None
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(start,['VN1001','GHTK093821']))
    assert sum(r is not None for r in results) == 1
    assert sum(s['phase'] is not None for s in service.store.slots()) == 1


def test_reconcile_changes_order_slot_and_audit_together():
    service = service_for_test()
    op = service.start('VN1001','deposit')
    service.store.reconcile(op['slot'],'waiting','Kỹ thuật viên','Đã kiểm tra ngăn trống')
    assert service.store.order('VN1001')['status'] == 'waiting'
    assert service.store.slots()[op['slot']]['phase'] is None
    assert 'ĐỐI SOÁT' in service.store.events()[0]['text']


def test_production_disables_demo_and_uses_verified_claims(monkeypatch):
    from firebase_admin import auth
    settings = Settings(mode='production')
    store = MemoryStore()
    hardware = SimulatedHardware(settings, store.slots())
    with TestClient(create_app(settings, store, hardware, DemoFaces()), base_url=ORIGIN) as client:
        assert client.post('/api/demo/login', json={'role':'admin'}).status_code == 404
        monkeypatch.setattr(auth, 'verify_id_token', lambda *a, **kw: {'uid':'u','role':'admin','locker':'OTHER'})
        assert client.get('/api/state',headers={'Authorization':'Bearer fake'}).status_code == 403
        monkeypatch.setattr(auth, 'verify_id_token', lambda *a, **kw: {'uid':'u','role':'resident','locker':settings.locker})
        assert client.get('/api/state',headers={'Authorization':'Bearer fake'}).status_code == 403
        monkeypatch.setattr(auth, 'verify_id_token', lambda *a, **kw: {'uid':'demo-resident','role':'resident','locker':settings.locker,'apt':'A-0601'})
        response = client.get('/api/state',headers={'Authorization':'Bearer fake'})
        assert response.status_code == 200 and 'slots' not in response.json()
