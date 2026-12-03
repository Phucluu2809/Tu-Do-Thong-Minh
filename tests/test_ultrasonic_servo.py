"""Timing, independent slots and interruptible servo jobs; no actual GPIO."""
import threading
import time
from unittest.mock import patch

import pytest

from gateway.servo_motion import ServoMotion
from tools.test_ultrasonic_servo import PresenceTimers, ServoController, parse_open_command


def test_close_requires_eight_elapsed_seconds_not_eight_samples():
    timers = PresenceTimers()
    for second in range(8):
        assert timers.update([5, None, 20, 10], second, [True] * 4) == []
    assert timers.update([5, None, 20, 10], 8, [True] * 4) == [0]


@pytest.mark.parametrize('bad', [None, 10, 10.1, 0, 1, float('nan'), float('inf')])
def test_invalid_or_outside_distance_resets_hold(bad):
    timers = PresenceTimers()
    for second in range(7):
        timers.update([5] * 4, second, [True] * 4)
    assert timers.update([bad] * 4, 7, [True] * 4) == []
    assert timers.since == [None] * 4
    for second in range(8, 16):
        assert timers.update([5] * 4, second, [True] * 4) == []
    assert timers.update([5] * 4, 16, [True] * 4) == [0, 1, 2, 3]


def test_slots_have_independent_timers_and_closed_busy_slots_do_not_trigger():
    timers = PresenceTimers()
    for second in range(9):
        distances = [5, 6 if second >= 3 else 20, 7, 8]
        ready = timers.update(distances, second, [True, True, False, False])
        assert ready == ([0] if second == 8 else [])
    for second in range(9, 12):
        ready = timers.update([5, 6, 7, 8], second, [False, True, False, False])
        assert ready == ([1] if second == 11 else [])


def test_measurement_gap_does_not_count_as_continuous_presence():
    timers = PresenceTimers()
    for second in range(7):
        timers.update([5] * 4, second, [True] * 4)
    assert timers.update([5] * 4, 10, [True] * 4) == []
    assert timers.since == [10] * 4


def test_manual_open_resets_only_that_slots_countdown():
    timers = PresenceTimers()
    for second in range(7):
        timers.update([5] * 4, second, [True] * 4)
    timers.reset(1)
    assert timers.since == [0, None, 0, 0]
    assert timers.update([5] * 4, 7, [True] * 4) == []
    assert timers.update([5] * 4, 8, [True] * 4) == [0, 2, 3]


@pytest.mark.parametrize('line,expected', [('mo 1', [0]), ('MO 4', [3]), ('mo all', [0, 1, 2, 3])])
def test_open_commands(line, expected):
    assert parse_open_command(line) == expected


@pytest.mark.parametrize('line', ['mo 0', 'mo 5', 'mo', 'abc', 'mo all extra'])
def test_invalid_commands(line):
    with pytest.raises(ValueError):
        parse_open_command(line)


class FakeServo:
    def __init__(self):
        self.angle = None


def pump_until(controller, condition, timeout=2):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        controller.pump()
        if condition():
            return
        time.sleep(0.005)
    pytest.fail('Servo job did not finish')


def test_controller_only_moves_selected_slot_and_reopens_closed_slot():
    class Motion:
        def move(self, servo, target, *, start_angle, cancel_event):
            assert start_angle in (0, None)
            servo.angle = target
    servos = [FakeServo() for _ in range(4)]
    controller = ServoController(servos, [0] * 4, Motion())
    try:
        controller.request(2, 100)
        pump_until(controller, lambda: controller.angles[2] == 100)
        assert not controller.auto_enabled(2)
        assert all(servo.angle is None for i, servo in enumerate(servos) if i != 2)
        controller.request(2, 0)
        pump_until(controller, lambda: controller.angles[2] == 0)
        assert controller.auto_enabled(2)
    finally:
        controller.close()


def test_open_cancels_close_and_never_runs_two_jobs_for_same_servo():
    started = threading.Event()
    class Motion:
        active = 0
        targets = []
        def move(self, servo, target, *, start_angle, cancel_event):
            self.active += 1
            assert self.active == 1
            self.targets.append(target)
            try:
                if target == 100:
                    servo.angle = 25
                    started.set()
                    assert cancel_event.wait(1)
                    raise InterruptedError()
                servo.angle = target
            finally:
                self.active -= 1
    motion = Motion()
    controller = ServoController([FakeServo() for _ in range(4)], [0] * 4, motion)
    try:
        controller.request(0, 100)
        controller.pump()
        assert started.wait(1)
        controller.request(0, 0)
        pump_until(controller, lambda: motion.targets == [100, 0] and controller.jobs[0] is None)
        assert controller.angles[0] == 0
    finally:
        controller.close()


def test_servo_failure_disables_automatic_retry_until_successful_manual_open():
    class Motion:
        def move(self, servo, target, **kwargs):
            if target == 100:
                raise OSError('fake GPIO failure')
            servo.angle = target
    controller = ServoController([FakeServo() for _ in range(4)], [0] * 4, Motion())
    try:
        controller.request(1, 100)
        pump_until(controller, lambda: bool(controller.errors[1]))
        assert not controller.auto_enabled(1)
        controller.request(1, 0)
        pump_until(controller, lambda: controller.jobs[1] is None and not controller.errors[1])
        assert controller.auto_enabled(1)
    finally:
        controller.close()


def test_cancellation_stops_ramp_and_settling_without_real_sleep():
    servo = FakeServo()
    stop = threading.Event()
    stop.set()
    with patch('gateway.servo_motion.time.sleep') as sleep:
        with pytest.raises(InterruptedError):
            ServoMotion().move(servo, 100, start_angle=0, cancel_event=stop)
    assert servo.angle is None
    sleep.assert_not_called()
    # Cancelling during the first wait must also prevent reaching the target.
    stop.clear()
    def cancel_on_wait(delay):
        stop.set()
        return True
    with patch.object(stop, 'wait', side_effect=cancel_on_wait):
        with pytest.raises(InterruptedError):
            ServoMotion().move(servo, 100, start_angle=0, cancel_event=stop)
    assert servo.angle == 0
