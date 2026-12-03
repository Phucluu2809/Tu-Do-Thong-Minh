"""Physical station-button contracts; all GPIO, LCD, camera and AI are fake."""

from pathlib import Path
import queue
from types import SimpleNamespace

import pytest

from gateway.domain import LockerService
from gateway.faces import DemoFaces
from gateway.hardware import PiHardware, SimulatedHardware
from gateway.settings import Settings
from gateway.store import MemoryStore


def station(**options):
    settings = Settings(mode='demo', auto_close=False, **options)
    store = MemoryStore()
    hardware = SimulatedHardware(settings, store.slots())
    return LockerService(store, hardware, DemoFaces(), settings), hardware


def test_idle_does_not_request_camera_or_face_work():
    service, hardware = station()

    service._poll_station_button()

    assert service.consume_station_input() == {'mode': 'idle', 'sequence': 0}
    assert hardware.display_message_lines == ('TU SAN SANG', 'CHUA CO THAO TAC')


def test_console_traces_press_delivery_and_duplicate_without_poll_spam(caplog):
    from gateway.button_logging import button_log
    button_log.addHandler(caplog.handler)
    try:
        service, hardware = station()
        hardware.simulate_button('qr')
        service._poll_station_button()
        service.consume_station_input()
        hardware.simulate_button('qr')
        service._poll_station_button()
        count = len(caplog.records)
        for _ in range(5):
            service._poll_station_button()
            service.consume_station_input()
        assert len(caplog.records) == count
        assert 'QR ACCEPTED' in caplog.text
        assert 'QR DELIVERED' in caplog.text
        assert 'QR IGNORED' in caplog.text
    finally:
        button_log.removeHandler(caplog.handler)


def test_real_buttons_ignore_startup_edges_until_all_are_released():
    hardware = PiHardware.__new__(PiHardware)
    hardware.button_events = queue.SimpleQueue()
    hardware.buttons = [SimpleNamespace(is_pressed=True),
                        SimpleNamespace(is_pressed=False)]
    hardware.buttons_armed = False
    hardware.button_arm_after = 0
    hardware.button_events.put('qr')

    assert hardware.poll_station_button() is None
    assert not hardware.buttons_armed

    hardware.buttons[0].is_pressed = False
    assert hardware.poll_station_button() is None
    assert hardware.buttons_armed

    hardware.button_events.put('face')
    assert hardware.poll_station_button() == 'face'


def test_button_diagnostics_explain_held_input_before_arming():
    hardware = PiHardware.__new__(PiHardware)
    hardware.buttons = [SimpleNamespace(is_pressed=True), SimpleNamespace(is_pressed=False)]
    hardware.buttons_armed = False
    assert hardware.button_status() == {
        'enabled':True, 'armed':False, 'qrPressed':True, 'facePressed':False,
    }


def test_screen_button_selects_guarded_mode_without_duplicate_event():
    service, _ = station()
    request = service.request_scan_mode('qr')
    service.require_station_button('qr', request['sequence'])
    assert service.station_input_mode == 'qr'
    assert service.consume_station_input()['mode'] == 'idle'
    assert not service.station_cancel_guard('qr', request['sequence'])()
    service.request_scan_mode('face')
    assert service.station_cancel_guard('qr', request['sequence'])()


def test_screen_scan_cannot_interrupt_an_open_locker():
    from gateway.domain import Problem
    service, _ = station()
    service.start('VN1001', 'deposit')
    with pytest.raises(Problem):
        service.request_scan_mode('qr')


@pytest.mark.parametrize(('mode', 'message'), [
    ('qr', ('CHE DO QUET QR', 'DUA MA VAO CAM')),
    ('face', ('CHE DO QUET MAT', 'NHIN VAO CAMERA')),
])
def test_button_request_is_one_shot_and_updates_lcd(mode, message):
    service, hardware = station()
    hardware.simulate_button(mode)

    service._poll_station_button()

    assert service.consume_station_input() == {
        'mode': mode, 'sequence': 1, 'timeoutSeconds': 30}
    assert service.consume_station_input() == {'mode': 'idle', 'sequence': 1}
    assert hardware.display_message_lines == message
    assert all(angle == service.settings.closed_angle for angle in hardware.angles)


def test_button_is_rejected_while_a_delivery_is_active():
    service, hardware = station()
    service.start('VN1001', 'deposit')
    before = dict(service.operations)
    hardware.simulate_button('face')

    service._poll_station_button()

    assert service.consume_station_input()['mode'] == 'idle'
    assert service.operations == before
    assert hardware.display_message_lines == ('DANG GIAO NHAN', 'HOAN TAT TRUOC')


def test_button_event_uses_cached_idle_state_while_controller_lock_is_busy():
    service, hardware = station()
    hardware.simulate_button('qr')
    service.lock.acquire()
    try:
        service._poll_station_button()
    finally:
        service.lock.release()

    assert service.station_button_pending is None
    assert service.consume_station_input()['mode'] == 'qr'


def test_button_is_processed_while_diagnostics_owns_business_lock():
    service, hardware = station()
    hardware.simulate_button('face')
    service.lock.acquire()
    service.diagnostics_sampling = True
    try:
        service._poll_station_button()
    finally:
        service.diagnostics_sampling = False
        service.lock.release()

    assert service.station_button_pending is None
    assert service.consume_station_input()['mode'] == 'face'
    assert hardware.display_message_lines == ('CHE DO QUET MAT', 'NHIN VAO CAMERA')


def test_repeated_same_button_presses_are_coalesced_during_active_window():
    service, hardware = station()
    hardware.simulate_button('qr')
    hardware.simulate_button('qr')
    hardware.simulate_button('qr')

    service._poll_station_button()
    first = service.consume_station_input()
    service._poll_station_button()
    service._poll_station_button()

    assert first['mode'] == 'qr' and first['sequence'] == 1
    assert service.consume_station_input() == {'mode': 'idle', 'sequence': 1}


def test_different_button_immediately_replaces_and_cancels_previous_mode():
    service, hardware = station()
    hardware.simulate_button('qr')
    service._poll_station_button()
    qr_cancelled = service.station_cancel_guard('qr')
    service.consume_station_input()

    hardware.simulate_button('face')
    service._poll_station_button()

    assert qr_cancelled()
    assert service.consume_station_input()['mode'] == 'face'
    assert service.station_input_mode == 'face'
    assert hardware.display_message_lines == ('CHE DO QUET MAT', 'NHIN VAO CAMERA')


def test_button_worker_has_an_independent_lifecycle():
    service, _ = station()

    service.start_monitor()
    try:
        assert service.button_thread.is_alive()
        assert service.button_thread.name == 'locker-station-buttons'
    finally:
        service.stop_monitor()

    assert not service.button_thread.is_alive()


def test_button_mode_expires_and_lcd_requires_another_press():
    service, hardware = station(station_button_timeout_seconds=30)
    hardware.simulate_button('face')
    service._poll_station_button()
    deadline = service.station_input_deadline

    service._tick_station_button_timeout(clock=deadline)

    assert service.consume_station_input() == {'mode': 'idle', 'sequence': 1}
    assert service.station_input_deadline is None
    assert hardware.display_message_lines == ('TU DANG NGHI', 'NHAN NUT DE QUET')


def test_successful_qr_scan_ends_mode_and_success_message_idles_later():
    service, hardware = station(station_button_timeout_seconds=30)
    hardware.simulate_button('qr')
    service._poll_station_button()

    service.qr_scan_succeeded()

    deadline = service.display_idle_deadline
    assert service.station_input_deadline is None
    assert service.station_input_mode is None
    assert deadline is not None
    assert service.consume_station_input() == {'mode': 'idle', 'sequence': 1}
    assert hardware.display_message_lines == ('QUET MA DON', 'THANH CONG')

    service._tick_display_idle(clock=deadline)

    assert hardware.display_message_lines == ('TU DANG NGHI', 'NHAN NUT DE QUET')


def test_failed_start_keeps_deadline_but_reserved_transaction_clears_it():
    from gateway.domain import Problem

    service, hardware = station()
    hardware.simulate_button('qr')
    service._poll_station_button()
    deadline = service.station_input_deadline

    with pytest.raises(Problem, match='Mã chưa đăng ký'):
        service.start('KHONGTONTAI', 'deposit')
    assert service.station_input_deadline == deadline

    service.start('VN1001', 'deposit')
    assert service.station_input_deadline is None


def test_button_pins_are_optional_but_must_be_a_non_conflicting_pair():
    disabled = Settings(mode='demo', qr_button_pin=None, face_button_pin=None)
    assert disabled.qr_button_pin is None
    with pytest.raises(ValueError, match='cùng nhau'):
        Settings(mode='demo', qr_button_pin=25, face_button_pin=None)
    with pytest.raises(ValueError, match='bị trùng'):
        Settings(mode='demo', qr_button_pin=17, face_button_pin=26)
    configured = Settings(mode='demo', qr_button_pin=25, face_button_pin=26)
    assert (configured.qr_button_pin, configured.face_button_pin) == (25, 26)
    with pytest.raises(ValueError, match='STATION_BUTTON_TIMEOUT_SECONDS'):
        Settings(mode='demo', station_button_timeout_seconds=4)


def test_qr_scanner_uses_configured_button_timeout(monkeypatch):
    import cv2
    import numpy as np
    from types import SimpleNamespace
    import ai.ocr.qr as qr_module
    from gateway.domain import Problem
    from gateway.camera import CAMERA_LOCK, LocalQRScanner

    class Camera:
        released = False

        def isOpened(self): return True
        def read(self): return True, np.zeros((16, 16, 3), dtype=np.uint8)
        def release(self): self.released = True

    camera = Camera()
    clock = iter((0, 0, 0, 7))
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *args: camera)
    monkeypatch.setattr(qr_module, 'time', SimpleNamespace(monotonic=lambda: next(clock), sleep=lambda _: None))

    with pytest.raises(Problem, match='6 giây.*Nhấn lại nút QR'):
        LocalQRScanner(Settings(mode='demo', station_button_timeout_seconds=6)).scan()

    assert camera.released and not CAMERA_LOCK.locked()


def test_qr_scanner_switch_cancels_and_releases_camera(monkeypatch):
    import cv2
    from gateway.camera import CAMERA_LOCK, LocalQRScanner
    from gateway.domain import ScanCancelled

    class Camera:
        released = False
        def isOpened(self): return True
        def read(self): return False, None
        def release(self): self.released = True

    camera = Camera()
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *args: camera)

    with pytest.raises(ScanCancelled):
        LocalQRScanner(Settings(mode='demo')).scan(cancelled=lambda: True)

    assert camera.released and not CAMERA_LOCK.locked()


def test_face_scanner_switch_cancels_and_releases_camera(tmp_path, monkeypatch):
    import cv2
    import numpy as np
    from gateway.camera import CAMERA_LOCK
    from gateway.domain import ScanCancelled
    from gateway.faces import LocalFaces, face_path

    uid = 'resident'
    tmp_path.mkdir(exist_ok=True)
    np.save(face_path(tmp_path, uid), np.ones(128), allow_pickle=False)

    class Camera:
        released = False
        def isOpened(self): return True
        def read(self): return True, np.zeros((8, 8, 3), dtype=np.uint8)
        def release(self): self.released = True

    camera = Camera()
    monkeypatch.setattr(cv2, 'VideoCapture', lambda *args: camera)
    checks = iter((False, True))

    with pytest.raises(ScanCancelled):
        LocalFaces(Settings(mode='demo'), face_dir=tmp_path).verify(
            uid, cancelled=lambda: next(checks))

    assert camera.released and not CAMERA_LOCK.locked()


def test_frontend_maps_buttons_to_existing_secure_workflows():
    app = (Path(__file__).parents[1] / 'dist' / 'app.js').read_text()
    html = (Path(__file__).parents[1] / 'dist' / 'index.html').read_text()

    assert "selected.mode === 'qr'" in app and "'station/deposit-qr'" in app
    assert "selected.mode === 'face'" in app and "'station/pickup-face'" in app
    assert 'selected.timeoutSeconds || stationButtonTimeout' in app
    assert 'setInterval(pollStationInput, 250)' in app
    assert 'if (form.id === \'station-form\' && !active) resetExpiredStationMode()' in app
    assert '/app.js?v=' in html


def test_scan_route_notifies_domain_after_decoder_success():
    server = (Path(__file__).parents[1] / 'gateway' / 'server.py').read_text()

    scan_call = server.index('result = app.state.scanner.scan(')
    lcd_call = server.index('app.state.service.qr_scan_succeeded()')
    assert scan_call < lcd_call
