"""Motion timing and first-position behavior, without GPIO or real sleeping."""
from unittest.mock import patch

import pytest

from gateway.hardware import PiHardware
from gateway.servo_motion import ServoMotion


class FakeServo:
    def __init__(self, initial=None):
        self._angle = initial
        self.commands = []

    @property
    def angle(self):
        return self._angle

    @angle.setter
    def angle(self, value):
        self.commands.append(value)
        self._angle = value


@pytest.mark.parametrize('start,target', [(0, 150), (150, 0), (90.5, 91)])
def test_seventy_percent_ramps_monotonically_and_reaches_exact_target(start, target):
    servo = FakeServo(start)
    motion = ServoMotion(speed_percent=70, base_dps=300, settle=0.2)
    with patch('gateway.servo_motion.time.sleep') as sleep:
        motion.move(servo, target)
    assert servo.angle == target
    assert servo.commands[-1] == target
    assert all(min(start, target) <= angle <= max(start, target) for angle in servo.commands)
    assert servo.commands == sorted(servo.commands, reverse=target < start)
    delays = [call.args[0] for call in sleep.call_args_list]
    assert sum(delays[:-1]) == pytest.approx(abs(target - start) / 210)
    assert all(0 < delay <= 0.02 for delay in delays[:-1])
    assert delays[-1] == 0.2


def test_lower_percentage_increases_movement_time():
    durations = []
    for speed in (70, 50):
        with patch('gateway.servo_motion.time.sleep') as sleep:
            ServoMotion(speed_percent=speed, settle=0.2).move(FakeServo(0), 150)
        durations.append(sum(call.args[0] for call in sleep.call_args_list[:-1]))
    assert durations[1] / durations[0] == pytest.approx(70 / 50)


def test_known_first_position_allows_ramp_without_assuming_zero():
    servo = FakeServo()
    with patch('gateway.servo_motion.time.sleep'):
        ServoMotion().move(servo, 150, start_angle=90)
    assert servo.commands[0] == 90
    assert all(90 <= value <= 150 for value in servo.commands)
    assert servo.angle == 150


def test_operator_confirmed_closed_reference_paces_first_open_like_close():
    hardware = PiHardware.__new__(PiHardware)
    hardware.servos = [FakeServo() for _ in range(4)]
    hardware.angles = [None] * 4
    hardware.start_angles = None
    hardware.closed, hardware.opened = 140, 0
    hardware.motion = ServoMotion(speed_percent=70, base_dps=300, settle=0.2)
    assert not hardware.reference_known(0)
    hardware.confirm_closed_reference(0)
    assert hardware.reference_known(0) and not hardware.reference_known(1)
    assert hardware.servos[0].commands == []  # confirmation never moves GPIO
    with patch('gateway.servo_motion.time.sleep') as sleep:
        hardware.open(0)
    opening_time = sum(call.args[0] for call in sleep.call_args_list[:-1])
    assert hardware.servos[0].commands[0] == 140
    assert hardware.servos[0].commands[-1] == 0
    with patch('gateway.servo_motion.time.sleep') as sleep:
        hardware.close(0)
    closing_time = sum(call.args[0] for call in sleep.call_args_list[:-1])
    assert opening_time == pytest.approx(closing_time)
    assert opening_time == pytest.approx(140 / 210)


def test_operator_observed_open_reference_paces_recovery_close():
    hardware = PiHardware.__new__(PiHardware)
    hardware.servos = [FakeServo() for _ in range(4)]
    hardware.angles = [None] * 4
    hardware.start_angles = (140, 140, 140, 140)
    hardware.confirmed_after_start = set()
    hardware.closed, hardware.opened = 140, 0
    hardware.motion = ServoMotion(speed_percent=70, base_dps=300, settle=0.2)
    hardware.confirm_observed_reference(0, 'open')
    assert hardware.reference_verified(0)
    assert hardware.servos[0].commands == []  # observation never moves GPIO
    with patch('gateway.servo_motion.time.sleep') as sleep:
        hardware.close(0)
    assert hardware.servos[0].commands[0] == 0
    assert hardware.servos[0].commands[-1] == 140
    assert sum(call.args[0] for call in sleep.call_args_list[:-1]) == pytest.approx(140 / 210)


def test_configured_closed_start_paces_open_but_is_not_restart_verification():
    hardware = PiHardware.__new__(PiHardware)
    hardware.servos = [FakeServo() for _ in range(4)]
    hardware.angles = [None] * 4
    hardware.start_angles = (140, 140, 140, 140)
    hardware.confirmed_after_start = set()
    hardware.closed, hardware.opened = 140, 0
    hardware.motion = ServoMotion(speed_percent=70, base_dps=300, settle=0.2)
    assert hardware.reference_known(0)
    assert not hardware.reference_verified(0)
    with patch('gateway.servo_motion.time.sleep') as sleep:
        hardware.open(0)
    assert hardware.servos[0].commands[0] == 140
    assert len(hardware.servos[0].commands) > 2
    assert sum(call.args[0] for call in sleep.call_args_list[:-1]) == pytest.approx(140 / 210)
    assert hardware.reference_verified(0)


def test_unknown_first_position_is_not_blindly_homed(caplog):
    servo = FakeServo()
    with patch('gateway.servo_motion.time.sleep') as sleep:
        ServoMotion(settle=0.2).move(servo, 150)
    assert servo.commands == [150]
    sleep.assert_called_once_with(0.2)
    assert 'lệnh servo đầu tiên chưa giới hạn tốc độ' in caplog.text


def test_hundred_percent_restores_direct_command():
    servo = FakeServo(0)
    with patch('gateway.servo_motion.time.sleep') as sleep:
        ServoMotion(speed_percent=100, settle=0.2).move(servo, 150)
    assert servo.commands == [150]
    sleep.assert_called_once_with(0.2)


def test_interrupted_ramp_does_not_command_final_target():
    servo = FakeServo(0)
    with patch('gateway.servo_motion.time.sleep', side_effect=[None, KeyboardInterrupt()]):
        with pytest.raises(KeyboardInterrupt):
            ServoMotion().move(servo, 150)
    assert 0 < servo.angle < 150
    assert 150 not in servo.commands


@pytest.mark.parametrize('configuration', [
    {'speed_percent': 0}, {'speed_percent': -1}, {'speed_percent': 101},
    {'speed_percent': float('nan')}, {'base_dps': 0}, {'base_dps': float('inf')},
    {'settle': float('nan')},
])
def test_invalid_motion_configuration_rejected(configuration):
    with pytest.raises(ValueError):
        ServoMotion(**configuration)


def test_invalid_target_does_not_issue_any_command():
    servo = FakeServo(0)
    for target in (-1, 181, float('nan'), float('inf')):
        with pytest.raises(ValueError):
            ServoMotion().move(servo, target)
    assert servo.commands == []


def test_gateway_open_close_use_ramp_without_gpio_initialization():
    hardware = PiHardware.__new__(PiHardware)
    hardware.servos = [FakeServo(0) for _ in range(4)]
    hardware.angles = [None] * 4
    hardware.opened, hardware.closed = 150, 0
    hardware.motion = ServoMotion(settle=0.2)
    with patch('gateway.servo_motion.time.sleep'):
        hardware.open(2)
        assert hardware.angles[2] == 150
        hardware.close(2)
    assert hardware.angles[2] == 0
    assert len(hardware.servos[2].commands) > 2
    assert all(not servo.commands for i, servo in enumerate(hardware.servos) if i != 2)


def test_four_servo_console_asks_start_once_and_only_moves_selected_slot():
    from tools.test_servos import control_loop
    servos = [FakeServo() for _ in range(4)]
    # slot 1 -> target 150, known start 0; same slot -> target 0, no new start;
    # slot 4 -> target 90, known start 150; then quit.
    inputs = ['1', '150', '0', '1', '0', '4', '90', '150', 'q']
    with patch('builtins.input', side_effect=inputs) as read, patch('gateway.servo_motion.time.sleep'):
        control_loop(servos, [17, 18, 27, 22], ServoMotion(settle=0.2))
    assert servos[0].angle == 0 and servos[3].angle == 90
    assert not servos[1].commands and not servos[2].commands
    assert sum('Góc hiện tại' in call.args[0] for call in read.call_args_list) == 2
