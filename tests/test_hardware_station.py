"""Station hardware-mode contracts; fake GPIO only, never actuate real doors."""
import time
import threading
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from gateway.domain import LockerService
from gateway.faces import DemoFaces, LocalFaces
from gateway.hardware import PiHardware, SimulatedHardware
from gateway.server import create_app
from gateway.settings import Settings
from gateway.store import MemoryStore

ORIGIN = 'http://127.0.0.1:8000'
HEADERS = {'Origin': ORIGIN, 'Sec-Fetch-Site': 'same-origin'}


class FakeGPIO(SimulatedHardware):
    def simulate(self, *args, **kwargs):
        raise AssertionError('Hardware mode must read real sensors, never simulate parcels.')


@pytest.fixture
def hardware_client(monkeypatch, tmp_path):
    import gateway.server as server
    selected = []
    monkeypatch.setattr(server, 'HARDWARE_TEST_FACE_DIR', tmp_path / 'hardware-test-faces')
    def factory(settings):
        hardware = FakeGPIO(settings, MemoryStore(hardware_test=True).slots())
        selected.append(hardware)
        return hardware
    monkeypatch.setattr(server, 'PiHardware', factory)
    monkeypatch.setattr(server, 'FirestoreStore', lambda *args: pytest.fail('Hardware test must not connect to Firebase'))
    with TestClient(create_app(Settings(mode='hardware', auto_close=False)), base_url=ORIGIN, client=('127.0.0.1', 1234)) as client:
        assert len(selected) == 1
        client.app.state.service.stop_monitor()
        yield client, selected[0]


def test_hardware_mode_selects_gpio_with_empty_inventory_and_test_auth(hardware_client):
    client, hardware = hardware_client
    service = client.app.state.service
    assert all(s['code'] is None for s in service.store.slots())
    assert service.store.order('VN1001')['status'] == 'waiting'
    assert isinstance(service.faces, LocalFaces)
    assert service.faces.face_dir == client.app.state.face_enrollment.face_dir
    response = client.post('/api/demo/login', json={'role':'admin'})
    assert response.status_code == 200
    headers = {'Authorization':'Bearer '+response.json()['token']}
    assert client.get('/api/me', headers=headers).json()['role'] == 'admin'
    assert client.get('/api/health').json()['mode'] == 'hardware'


def test_admin_must_confirm_closed_reference_before_first_open():
    settings = Settings(mode='hardware', auto_close=False)
    store = MemoryStore(hardware_test=True)
    hardware = FakeGPIO(settings, store.slots())
    known = set()
    hardware.reference_known = lambda index: index in known
    hardware.confirm_closed_reference = lambda index: known.add(index)
    with TestClient(create_app(settings, store, hardware, DemoFaces()), base_url=ORIGIN,
                    client=('127.0.0.1', 1234)) as client:
        client.app.state.service.stop_monitor()
        first = client.post('/api/station/deposit', headers=HEADERS, json={'code':'VN1001'})
        assert first.status_code == 409 and not known
        assert store.order('VN1001')['status'] == 'waiting'
        body = {'slot':1, 'physically_checked':True}
        assert client.post('/api/station/servo-reference', headers=HEADERS, json=body).status_code == 401
        resident = client.post('/api/demo/login', json={'role':'resident'}).json()['token']
        assert client.post('/api/station/servo-reference', headers={**HEADERS, 'Authorization':'Bearer '+resident},
                           json=body).status_code == 403
        admin = client.post('/api/demo/login', json={'role':'admin'}).json()['token']
        headers = {**HEADERS, 'Authorization':'Bearer '+admin}
        assert client.post('/api/station/servo-reference', headers=headers,
                           json={'slot':1, 'physically_checked':False}).status_code == 422
        assert client.post('/api/station/servo-reference', headers=headers, json=body).status_code == 200
        assert known == {0} and hardware.angles == [settings.closed_angle] * 4
        assert client.post('/api/station/deposit', headers=HEADERS,
                           json={'code':'VN1001'}).status_code == 200


def test_closed_reference_can_restore_paced_reopen_after_restart():
    from gateway.domain import Problem
    settings = Settings(mode='hardware', auto_close=False)
    store = MemoryStore(hardware_test=True)
    hardware = FakeGPIO(settings, store.slots())
    known = set()
    hardware.reference_known = lambda index: True  # configured startup angle
    hardware.reference_verified = lambda index: index in known
    hardware.confirm_closed_reference = lambda index: known.add(index)
    service = LockerService(store, hardware, DemoFaces(), settings)
    service.confirm_closed_reference(1, True)
    operation = service.start('VN1001', 'deposit')
    known.clear()  # command angle is unknown after a process/power restart
    hardware.angles[0] = 140  # operator physically verified a closed door
    recovered = LockerService(store, hardware, DemoFaces(), settings)
    with pytest.raises(Problem, match='Gateway đã khởi động lại'):
        recovered.reopen(operation['ticket'])
    recovered.confirm_closed_reference(1, True)
    assert recovered.reopen(operation['ticket'])['slot'] == 0


def test_slot_two_manual_commands_and_validation_are_station_only(hardware_client):
    client, hardware = hardware_client
    body = {'slot':2, 'action':'open'}
    assert client.post('/api/station/servo-test', json=body).status_code == 403
    response = client.post('/api/station/servo-test', headers=HEADERS, json=body)
    assert response.status_code == 200 and response.json()['angle'] == 0
    assert hardware.angles == [hardware.settings.closed_angle, 0, hardware.settings.closed_angle, hardware.settings.closed_angle]
    assert client.post('/api/station/servo-test', headers=HEADERS, json={'slot':2, 'action':'close'}).json()['angle'] == hardware.settings.closed_angle
    for body in ({'slot':0,'action':'open'}, {'slot':5,'action':'close'}, {'slot':2,'action':'rotate'}):
        assert client.post('/api/station/servo-test', headers=HEADERS, json=body).status_code == 422


def test_telemetry_includes_four_readings_errors_pins_and_staleness(hardware_client):
    client, hardware = hardware_client
    service = client.app.state.service
    service.stop_monitor()
    service.settings.parcel_presence_threshold_cm = 7
    hardware.distances = [11.7, 6.5, None, float('nan')]
    service.sample_diagnostics()
    assert client.post('/api/station/diagnostics', json={}).status_code == 403
    for _ in range(25):
        r = client.post('/api/station/diagnostics', headers=HEADERS, json={})
        assert r.status_code == 200
    data = r.json()
    assert data['source'] == 'gpio' and not data['stale']
    assert [s['distance'] for s in data['slots']] == [11.7, 6.5, None, None]
    assert data['slots'][0]['occupancy'] == 'empty'
    second = data['slots'][1]
    assert (second['servo'], second['trig'], second['echo']) == (18, 6, 16)
    assert second['occupancy'] == 'occupied'
    assert all(s['error'] for s in data['slots'][2:])
    assert data['door1Clearance'] == {
        'distance': 20.0, 'status': 'clear',
        'error': 'Vùng cửa thông thoáng theo ngưỡng.',
        'trig': 23, 'echo': 24, 'thresholdCm': 14.0}
    service.telemetry_at = time.monotonic() - 5
    assert service.diagnostics()['stale']


def test_admin_live_sensor_status_uses_10_to_13_cm_empty_band(hardware_client):
    client, hardware = hardware_client
    service = client.app.state.service
    service.stop_monitor()
    service.settings.parcel_presence_threshold_cm = None
    hardware.distances = [10, 13, 9.9, 13.1]
    service.sample_diagnostics()

    response = client.get('/api/admin/lockers/live', headers={
        'Authorization': 'Bearer ' + client.post(
            '/api/demo/login', json={'role': 'admin'}).json()['token']})

    assert response.status_code == 200
    assert [slot['occupancy'] for slot in response.json()['slots']] == [
        'empty', 'empty', 'unknown', 'unknown']


@pytest.mark.parametrize(('distance', 'status'), [
    (8, 'blocked'),
    (20, 'clear'),
    (None, 'unknown'),
    (float('nan'), 'unknown'),
])
def test_door_one_clearance_diagnostics_reports_live_state(hardware_client, distance, status):
    client, hardware = hardware_client
    service = client.app.state.service
    service.stop_monitor()
    before = list(hardware.angles)
    hardware.clearance_distance = distance

    service.sample_diagnostics()
    response = client.post('/api/station/diagnostics', headers=HEADERS, json={})

    assert response.status_code == 200
    assert response.json()['door1Clearance']['status'] == status
    assert hardware.angles == before


def test_hardware_order_uses_sensor_changes_and_blocks_manual_commands(hardware_client):
    client, hardware = hardware_client
    result = client.post('/api/station/deposit', headers=HEADERS, json={'code':'VN1001'})
    assert result.status_code == 200
    operation = result.json()
    index = operation['slot']
    assert hardware.angles[index] == 0
    assert client.post('/api/station/servo-test', headers=HEADERS, json={'slot':2,'action':'open'}).status_code == 409
    assert client.post('/api/demo/parcel', headers=HEADERS, json={'ticket':operation['ticket']}).status_code == 404
    hardware.distances[index] = hardware._occupied_distance(index)
    assert client.post('/api/station/complete', headers=HEADERS, json={'ticket':operation['ticket']}).status_code == 422
    assert hardware.angles[index] == 0
    assert client.post('/api/station/complete', headers=HEADERS,
                       json={'ticket':operation['ticket'], 'clearance_confirmed':True}).status_code == 200
    assert hardware.angles[index] == hardware.settings.closed_angle
    assert client.app.state.service.store.order('VN1001')['status'] == 'stored'
    # Stored parcels also prevent opening arbitrary doors in test mode.
    assert client.post('/api/station/servo-test', headers=HEADERS, json={'slot':2,'action':'open'}).status_code == 409
    assert not client.app.state.service.diagnostics()['manualAllowed']


def test_empty_deposit_reports_no_parcel_after_close_check(hardware_client):
    client, hardware = hardware_client
    operation = client.post('/api/station/deposit', headers=HEADERS,
                            json={'code':'VN1001'}).json()

    response = client.post('/api/station/complete', headers=HEADERS,
                           json={'ticket':operation['ticket'], 'clearance_confirmed':True})

    assert response.status_code == 409
    assert 'Chưa phát hiện kiện hàng' in response.json()['detail']
    assert hardware.angles[0] == client.app.state.service.settings.closed_angle
    assert client.app.state.service.store.order('VN1001')['status'] == 'deposit'


@pytest.mark.parametrize('distance, expected_status', [
    (13.9, 409),
    (None, 503),
    (float('nan'), 503),
])
def test_door_one_clearance_sensor_blocks_close_when_obstructed_or_unknown(
        hardware_client, distance, expected_status):
    client, hardware = hardware_client
    operation = client.post('/api/station/deposit', headers=HEADERS,
                            json={'code':'VN1001'}).json()
    hardware.distances[0] = hardware._occupied_distance(0)
    hardware.clearance_distance = distance

    response = client.post('/api/station/complete', headers=HEADERS,
                           json={'ticket':operation['ticket'], 'clearance_confirmed':True})

    assert response.status_code == expected_status
    assert hardware.angles[0] == 0
    assert client.app.state.service.store.order('VN1001')['status'] == 'deposit'


def test_door_one_clearance_at_threshold_allows_operator_confirmed_close(hardware_client):
    client, hardware = hardware_client
    operation = client.post('/api/station/deposit', headers=HEADERS,
                            json={'code':'VN1001'}).json()
    hardware.distances[0] = hardware._occupied_distance(0)
    hardware.clearance_distance = 14

    response = client.post('/api/station/complete', headers=HEADERS,
                           json={'ticket':operation['ticket'], 'clearance_confirmed':True})

    assert response.status_code == 200
    assert hardware.angles[0] == client.app.state.service.settings.closed_angle


@pytest.mark.parametrize('mode', ['demo', 'production'])
def test_manual_commands_are_unavailable_in_other_modes(mode):
    settings = Settings(mode=mode, auto_close=False)
    store = MemoryStore()
    with TestClient(create_app(settings, store, SimulatedHardware(settings, store.slots()), DemoFaces()), base_url=ORIGIN, client=('127.0.0.1',1234)) as client:
        assert client.post('/api/station/servo-test', headers=HEADERS, json={'slot':2,'action':'open'}).status_code == 404


def test_remote_station_cannot_read_gpio_telemetry():
    with TestClient(create_app(Settings(mode='demo')), base_url=ORIGIN, client=('192.168.1.2',1234)) as client:
        assert client.post('/api/station/diagnostics', headers=HEADERS, json={}).status_code == 403


def test_polling_telemetry_does_not_query_firestore(hardware_client, monkeypatch):
    client, _ = hardware_client
    service = client.app.state.service
    monkeypatch.setattr(service.store, 'slots', lambda: pytest.fail('Telemetry must not read DB on each poll'))
    assert len(service.diagnostics()['slots']) == 4


def test_operator_command_waits_for_sensor_round_without_disabling_controls(hardware_client):
    client, hardware = hardware_client
    service = client.app.state.service
    service.lock.acquire()
    service.diagnostics_sampling = True
    assert service.diagnostics()['manualAllowed']
    def release_sensor_round():
        service.diagnostics_sampling = False
        service.lock.release()
    timer = threading.Timer(0.05, release_sensor_round)
    timer.start()
    try:
        assert service.diagnostic_move(2, 'open')['angle'] == 0
    finally:
        timer.join()


def test_live_monitor_runs_with_auto_close_disabled(hardware_client):
    client, hardware = hardware_client
    service = client.app.state.service
    service.monitor_thread = None
    service.monitor_stop.clear()
    hardware.distances = [44, 22, 18, 49]
    service.start_monitor()
    try:
        deadline = time.monotonic() + 2
        while service.telemetry_distances != hardware.distances and time.monotonic() < deadline:
            time.sleep(0.01)
        assert service.telemetry_distances == hardware.distances
    finally:
        service.stop_monitor()


def test_pi_pin_mapping_routes_slot_two_to_bcm18(monkeypatch):
    import gpiozero
    import gpiozero.pins.pigpio
    import hardware.controllers.lcd as lcd_driver
    from gateway.servo_motion import ServoMotion
    class Device:
        def __init__(self, pin, **kwargs):
            self.pin, self.angle = SimpleNamespace(number=pin), None
            self.is_pressed = False
        def close(self): pass
    class Factory:
        def __init__(self, **kwargs): pass
        def close(self): pass
    for kind in ('AngularServo', 'DigitalInputDevice', 'DigitalOutputDevice', 'Button'):
        monkeypatch.setattr(gpiozero, kind, Device)
    monkeypatch.setattr(gpiozero.pins.pigpio, 'PiGPIOFactory', Factory)
    monkeypatch.setattr(ServoMotion, 'move', lambda self, servo, target, **kwargs: setattr(servo, 'angle', target))
    monkeypatch.setattr(lcd_driver, 'I2CLcd', lambda address: SimpleNamespace(
        show_message=lambda *_: None, close=lambda: None))
    settings = Settings(mode='hardware')
    hardware = PiHardware(settings)
    try:
        assert [d.pin.number for d in hardware.servos] == [17,18,27,22]
        assert [d.pin.number for d in hardware.triggers] == [5,6,13,19]
        assert [d.pin.number for d in hardware.echoes] == [12,16,20,21]
        assert hardware.clearance_trigger.pin.number == 23
        assert hardware.clearance_echo.pin.number == 24
        assert all(d.angle is None for d in hardware.servos)
        readings = iter([14.5, 14.5, 13.8, 14.5, 14.5])
        monkeypatch.setattr(hardware, '_pulse_clearance', lambda: next(readings))
        monkeypatch.setattr('hardware.controllers.gpio.time.sleep', lambda _: None)
        assert hardware.measure_clearance() == 13.8
        hardware.open(1)
        assert hardware.servos[1].pin.number == 18 and hardware.servos[1].angle == 0
        hardware.close(1)
        assert hardware.servos[1].angle == settings.closed_angle
    finally:
        hardware.shutdown()
