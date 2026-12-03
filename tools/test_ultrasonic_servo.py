"""Four-slot diagnostic: <10cm for 8s -> close 100 degrees; 'mo N' -> open 0.

This operates real hardware even in APP_MODE=demo. It does not use Firebase.
"""
import argparse
import math
import select
import sys
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gateway.servo_motion import ServoMotion, valid_angle
from gateway.settings import Settings, values
from tools.test_ultrasonic import SCAN_SECONDS, UltrasonicReader, format_distances

DETECT_CM = 10.0
HOLD_SECONDS = 8.0
OPEN_ANGLE = 0.0
CLOSE_ANGLE = 100.0
MAX_SAMPLE_GAP = 2.0


class PresenceTimers:
    """Require eight elapsed seconds, not merely eight readings at 1Hz."""
    def __init__(self):
        self.since = [None] * 4
        self.previous = [None] * 4

    def reset(self, index):
        self.since[index] = self.previous[index] = None

    def update(self, distances, now, enabled):
        ready = []
        for i, distance in enumerate(distances):
            if (not enabled[i] or distance is None or not math.isfinite(distance)
                    or not 2 <= distance < DETECT_CM):
                self.reset(i)
                continue
            if self.previous[i] is not None and now - self.previous[i] > MAX_SAMPLE_GAP:
                self.since[i] = None
            if self.since[i] is None:
                self.since[i] = now
            self.previous[i] = now
            if now - self.since[i] >= HOLD_SECONDS:
                ready.append(i)
                self.reset(i)
        return ready


class ServoController:
    """One job per servo; sensor/console loop stays free while servos move."""
    def __init__(self, servos, initial_angles, motion):
        self.servos, self.motion = servos, motion
        self.angles = list(initial_angles)
        self.jobs, self.pending, self.cancel = [None] * 4, [None] * 4, [None] * 4
        self.targets, self.errors = [None] * 4, [''] * 4
        self.pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix='test-servo')

    def request(self, index, target):
        self.pending[index] = valid_angle(target)
        self.errors[index] = ''
        if self.cancel[index] is not None:
            self.cancel[index].set()

    def pump(self):
        for i in range(4):
            job = self.jobs[i]
            if job is not None and job.done():
                try:
                    self.angles[i] = job.result()
                    self.errors[i] = ''
                    print(f'\nNgăn {i + 1}: đã gửi hết hành trình tới {self.angles[i]:g}°.', flush=True)
                except InterruptedError:
                    print(f'\nNgăn {i + 1}: hủy lệnh trước.', flush=True)
                except Exception as exc:
                    self.errors[i] = str(exc)
                    print(f'\nLỖI servo ngăn {i + 1}: {exc}; tạm dừng tự đóng ngăn này.', flush=True)
                self.jobs[i] = None
                self.targets[i] = None
            if self.jobs[i] is None and self.pending[i] is not None:
                target = self.pending[i]
                self.pending[i] = None
                self.targets[i] = target
                self.cancel[i] = threading.Event()
                self.jobs[i] = self.pool.submit(self._move, i, target, self.cancel[i])

    def _move(self, index, target, cancel):
        servo = self.servos[index]
        # Confirmed by operator before GPIO initialization; never assume zero.
        start = self.angles[index] if servo.angle is None else None
        self.motion.move(servo, target, start_angle=start, cancel_event=cancel)
        return target

    def auto_enabled(self, index):
        return (self.jobs[index] is None and self.pending[index] is None
                and not self.errors[index] and self.angles[index] != CLOSE_ANGLE)

    def status(self, index):
        if self.errors[index]:
            return 'LỖI servo'
        if self.jobs[index] is not None:
            return f'đang tới {self.targets[index]:g}°'
        return f'{self.angles[index]:g}°'

    def close(self):
        for event in self.cancel:
            if event is not None:
                event.set()
        self.pool.shutdown(wait=True, cancel_futures=True)


def parse_open_command(line):
    parts = line.strip().lower().split()
    if parts == ['mo', 'all']:
        return list(range(4))
    if len(parts) == 2 and parts[0] == 'mo' and parts[1] in ('1', '2', '3', '4'):
        return [int(parts[1]) - 1]
    raise ValueError('Lệnh: mo 1 / mo 2 / mo 3 / mo 4 / mo all / q.')


def initial_positions(raw):
    if raw is not None:
        angles = [valid_angle(value.strip()) for value in raw.split(',')]
        if len(angles) != 4:
            raise ValueError('--initial-angles cần đúng 4 góc, ví dụ 0,0,0,0.')
        return angles
    print('Xác nhận góc hiện tại trước khi test: mở = 0°, đóng = 100°. Không nhập đoán.')
    angles = []
    for i in range(4):
        while True:
            raw = input(f'Góc hiện tại ngăn {i + 1} [0-180, q để thoát]: ').strip()
            if raw.lower() == 'q':
                raise EOFError()
            try:
                angles.append(valid_angle(raw))
                break
            except ValueError as exc:
                print(exc)
    return angles


def run(reader, controller):
    timers = PresenceTimers()
    next_scan = time.monotonic()
    print('Lệnh mở: mo 1 / mo 2 / mo 3 / mo 4 / mo all. Nhập q hoặc Ctrl+C để dừng.', flush=True)
    while True:
        controller.pump()
        now = time.monotonic()
        if now >= next_scan:
            distances = reader.read_all()
            now = time.monotonic()
            ready = timers.update(distances, now, [controller.auto_enabled(i) for i in range(4)])
            for index in ready:
                print(f'\nNgăn {index + 1}: dưới 10 cm liên tục đủ 8 giây -> tự đóng 100°.', flush=True)
                controller.request(index, CLOSE_ANGLE)
            controller.pump()
            statuses = []
            for i in range(4):
                elapsed = 0 if timers.since[i] is None else now - timers.since[i]
                statuses.append(f'N{i + 1}: {controller.status(i)}, đếm {elapsed:.1f}/8s')
            print(f'[{time.strftime("%H:%M:%S")}] {format_distances(distances)}\n    ' + ' | '.join(statuses), flush=True)
            next_scan += SCAN_SECONDS
            if next_scan < now:
                next_scan = now + SCAN_SECONDS
        readable, _, _ = select.select([sys.stdin], [], [], min(0.1, max(0, next_scan - time.monotonic())))
        if readable:
            line = sys.stdin.readline()
            if not line or line.strip().lower() == 'q':
                return
            if not line.strip():
                continue
            try:
                for index in parse_open_command(line):
                    timers.reset(index)
                    controller.request(index, OPEN_ANGLE)
                    print(f'\nYêu cầu mở ngăn {index + 1} về 0°; bắt đầu đếm lại sau khi mở xong.', flush=True)
            except ValueError as exc:
                print(exc, flush=True)


def main():
    parser = argparse.ArgumentParser(description='Test 4 siêu âm mỗi 1s: dưới 10cm đủ 8s đóng 100°, lệnh mo N mở 0°.')
    parser.add_argument('--initial-angles', help='4 góc hiện tại đã kiểm tra, ví dụ 0,0,0,0; mặc định hỏi từng ngăn.')
    args = parser.parse_args()
    try:
        angles = initial_positions(args.initial_angles)
        settings = Settings()
        pins = values('SERVO_PINS', '17,18,27,22', int)
        all_pins = pins + values('TRIG_PINS', '5,6,13,19', int) + values('ECHO_PINS', '12,16,20,21', int)
        if len(set(all_pins)) != 12 or any(pin < 2 or pin > 27 for pin in all_pins):
            raise ValueError('12 chân servo/TRIG/ECHO phải khác nhau, dùng số BCM 2–27.')
        motion = ServoMotion.from_env()
        from gpiozero import AngularServo
        import os
        minimum = float(os.getenv('SERVO_MIN_PULSE_MS', '0.5')) / 1000
        maximum = float(os.getenv('SERVO_MAX_PULSE_MS', '2.5')) / 1000
        if not (math.isfinite(minimum) and math.isfinite(maximum) and 0 < minimum < maximum < 0.02):
            raise ValueError('Dải xung servo không hợp lệ.')
        print(f'TEST PHẦN CỨNG THẬT · mở 0°, đóng 100° · tốc độ đặt {motion.speed_percent:g}%.', flush=True)
        print('Dừng gateway/script GPIO khác trước khi test. Không dùng cảm biến này để phát hiện kẹt cửa.', flush=True)
        with ExitStack() as cleanup:
            reader = UltrasonicReader(settings)
            cleanup.callback(reader.close)
            servos = []
            for pin in pins:
                servo = AngularServo(pin, min_angle=0, max_angle=180, initial_angle=None,
                    min_pulse_width=minimum, max_pulse_width=maximum, pin_factory=reader.factory)
                cleanup.callback(servo.close)
                servos.append(servo)
            controller = ServoController(servos, angles, motion)
            # Stop/join servo jobs before releasing their GPIO and factory.
            cleanup.callback(controller.close)
            run(reader, controller)
    except (KeyboardInterrupt, EOFError):
        print('\nĐã dừng test; không tự đưa cửa về góc khác.')
        return 0
    except Exception as exc:
        print(f'Lỗi test siêu âm/servo: {exc}', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
