from types import SimpleNamespace

import pytest

from gateway.settings import Settings
from hardware.controllers.gpio import PiHardware


@pytest.fixture
def hardware(monkeypatch):
    import gpiozero
    import gpiozero.pins.pigpio
    import hardware.controllers.lcd as lcd
    class Device:
        def __init__(self, pin, **kwargs):
            self.pin = SimpleNamespace(number=pin)
            self.angle = None
        def close(self):
            pass
    class Button(Device):
        def __init__(self, pin, **kwargs):
            super().__init__(pin, **kwargs)
            assert kwargs['pull_up'] is True
            self.is_pressed = pin == 25  # idle: QR LOW, Face HIGH
            self.when_pressed = None
            self.when_released = None
    for kind in ('AngularServo','DigitalInputDevice','DigitalOutputDevice'):
        monkeypatch.setattr(gpiozero, kind, Device)
    monkeypatch.setattr(gpiozero, 'Button', Button)
    monkeypatch.setattr(gpiozero.pins.pigpio, 'PiGPIOFactory', lambda **kwargs: SimpleNamespace(close=lambda:None))
    monkeypatch.setattr(lcd, 'I2CLcd', lambda address: SimpleNamespace(show_message=lambda *args:None,close=lambda:None))
    result = PiHardware(Settings(mode='hardware', qr_button_pin=25, face_button_pin=26,
                                qr_button_active_low=False, face_button_active_low=True))
    result.button_arm_after = 0
    yield result
    result.shutdown()


def test_inverted_qr_and_normal_face_both_arm_at_idle(hardware):
    assert hardware.poll_station_button() is None
    assert hardware.buttons_armed
    status = hardware.button_status()
    assert not status['qrPressed'] and not status['facePressed']
    qr, face = hardware.buttons
    assert callable(qr.when_pressed) and callable(qr.when_released)
    assert callable(face.when_pressed) and callable(face.when_released)


def test_qr_high_edge_generates_one_press_low_is_release(hardware):
    hardware.poll_station_button()
    qr = hardware.buttons[0]
    qr.is_pressed = False  # raw HIGH: physical QR pressed
    qr.when_released()
    assert hardware.button_status()['qrPressed']
    assert hardware.poll_station_button() == 'qr'
    assert hardware.poll_station_button() is None
    qr.is_pressed = True  # raw LOW: physical QR released
    qr.when_pressed()
    assert not hardware.button_status()['qrPressed']
    assert hardware.poll_station_button() is None
    face = hardware.buttons[1]
    face.is_pressed = True
    face.when_pressed()
    assert hardware.poll_station_button() == 'face'


def test_console_logs_both_edges_without_queueing_release(hardware, caplog):
    from gateway.button_logging import button_log
    button_log.addHandler(caplog.handler)
    try:
        hardware.poll_station_button()
        qr = hardware.buttons[0]
        qr.is_pressed = False
        qr.when_released()
        assert hardware.poll_station_button() == 'qr'
        qr.is_pressed = True
        qr.when_pressed()
        assert hardware.poll_station_button() is None
        assert 'QR BCM25 raw=1 -> NHAN' in caplog.text
        assert 'QR BCM25 raw=0 -> NHA' in caplog.text
        assert 'ARMED' in caplog.text
    finally:
        button_log.removeHandler(caplog.handler)


def test_held_inverted_button_still_does_not_scan_on_startup(hardware):
    qr = hardware.buttons[0]
    qr.is_pressed = False  # raw HIGH, QR held
    qr.when_released()
    assert hardware.poll_station_button() is None
    assert not hardware.buttons_armed
    qr.is_pressed = True
    assert hardware.poll_station_button() is None
    assert hardware.buttons_armed
    assert hardware.poll_station_button() is None


def test_button_polarities_default_to_original_active_low(monkeypatch):
    monkeypatch.delenv('QR_BUTTON_ACTIVE_LOW', raising=False)
    monkeypatch.delenv('FACE_BUTTON_ACTIVE_LOW', raising=False)
    settings = Settings(mode='demo')
    assert settings.qr_button_active_low and settings.face_button_active_low


def test_invalid_polarity_is_rejected(monkeypatch):
    monkeypatch.setenv('QR_BUTTON_ACTIVE_LOW', 'invalid')
    with pytest.raises(ValueError, match='QR_BUTTON_ACTIVE_LOW'):
        Settings(mode='demo')
