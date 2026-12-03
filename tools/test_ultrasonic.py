"""Read four ultrasonic sensors every second without initializing any servo.

Run: .venv/bin/python tools/test_ultrasonic.py
"""
import argparse
import sys
import time
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gateway.hardware import PiHardware
from gateway.settings import Settings, values

SCAN_SECONDS = 1.0
QUIET_SECONDS = 0.06


class UltrasonicReader:
    """Own only sensor GPIO; reuse the gateway's pigpio echo-timestamp reader."""
    def __init__(self, settings):
        import os
        from gpiozero import DigitalInputDevice, DigitalOutputDevice
        from gpiozero.pins.pigpio import PiGPIOFactory
        self.settings = settings
        self.trig_pins = values('TRIG_PINS', '5,6,13,19', int)
        self.echo_pins = values('ECHO_PINS', '12,16,20,21', int)
        pins = self.trig_pins + self.echo_pins
        if len(set(pins)) != 8 or any(pin < 2 or pin > 27 for pin in pins):
            raise ValueError('8 chân TRIG/ECHO phải khác nhau, dùng số BCM trong 2–27.')
        self.cleanup = ExitStack()
        self.triggers, self.echoes = [], []
        try:
            self.factory = PiGPIOFactory(host=os.getenv('PIGPIO_ADDR', '127.0.0.1'))
            self.cleanup.callback(self.factory.close)
            for trig, echo in zip(self.trig_pins, self.echo_pins):
                trigger = DigitalOutputDevice(trig, initial_value=False, pin_factory=self.factory)
                self.cleanup.callback(trigger.close)
                self.triggers.append(trigger)
                sensor = DigitalInputDevice(echo, pull_up=False, pin_factory=self.factory)
                self.cleanup.callback(sensor.close)
                self.echoes.append(sensor)
        except BaseException:
            self.cleanup.close()
            raise

    def read_all(self):
        distances = []
        for index in range(4):
            # Same fresh echo pulse as PiHardware, one sample per sensor/cycle.
            # Its normal 5-sample measure_all() needs >1.2s even without errors.
            distances.append(PiHardware._pulse(self, index))
            time.sleep(QUIET_SECONDS)
        return distances

    def close(self):
        self.cleanup.close()


def format_distances(distances):
    return ' | '.join(f'Ngăn {i + 1}: {"LỖI/không có số đo" if value is None else f"{value:.1f} cm"}'
                      for i, value in enumerate(distances))


def main():
    argparse.ArgumentParser(description='Đọc 4 cảm biến siêu âm mỗi 1 giây, không điều khiển servo.').parse_args()
    reader = None
    try:
        reader = UltrasonicReader(Settings())
        print('Đọc 4 siêu âm mỗi 1 giây; Ctrl+C để dừng. Không khởi tạo servo.', flush=True)
        next_scan = time.monotonic()
        while True:
            distances = reader.read_all()
            print(f'[{time.strftime("%H:%M:%S")}] {format_distances(distances)}', flush=True)
            next_scan += SCAN_SECONDS
            now = time.monotonic()
            if next_scan < now:
                next_scan = now
            time.sleep(max(0, next_scan - now))
    except KeyboardInterrupt:
        print('\nĐã dừng đo.')
        return 0
    except Exception as exc:
        print(f'Lỗi test siêu âm: {exc}', file=sys.stderr)
        return 1
    finally:
        if reader is not None:
            reader.close()


if __name__ == '__main__':
    raise SystemExit(main())
