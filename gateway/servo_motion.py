"""Pace angular targets without changing the servo's calibrated PWM range."""
import logging
import math
import os
import time
from dataclasses import dataclass

logger = logging.getLogger(__name__)
CONTROL_PERIOD = 0.02  # AngularServo's default PWM frame: 20 ms.


def valid_angle(value):
    value = float(value)
    if not math.isfinite(value) or not 0 <= value <= 180:
        raise ValueError('Góc servo phải là số hữu hạn trong khoảng 0–180 độ.')
    return value


@dataclass(frozen=True)
class ServoMotion:
    speed_percent: float = 70
    base_dps: float = 300
    settle: float = 1.5

    def __post_init__(self):
        if not math.isfinite(self.speed_percent) or not 0 < self.speed_percent <= 100:
            raise ValueError('SERVO_SPEED_PERCENT cần lớn hơn 0 và không vượt quá 100.')
        if not math.isfinite(self.base_dps) or self.base_dps <= 0:
            raise ValueError('SERVO_BASE_DEG_PER_SECOND cần là số hữu hạn lớn hơn 0.')
        if not math.isfinite(self.settle) or not 0.2 <= self.settle <= 10:
            raise ValueError('SERVO_SETTLE_SECONDS cần nằm trong 0.2–10.')

    @classmethod
    def from_env(cls):
        # gateway.settings loads .env before the callers construct this object.
        return cls(
            speed_percent=float(os.getenv('SERVO_SPEED_PERCENT', '70')),
            base_dps=float(os.getenv('SERVO_BASE_DEG_PER_SECOND', '300')),
            settle=float(os.getenv('SERVO_SETTLE_SECONDS', '1.5')),
        )

    @property
    def degrees_per_second(self):
        return self.base_dps * self.speed_percent / 100

    def move(self, servo, target, *, start_angle=None, cancel_event=None):
        """Use the last commanded angle, or an explicitly known starting angle.

        AngularServo.angle is a PWM target, not physical position feedback.
        An unknown initial position cannot be ramped honestly: preserve the
        gateway's existing first-command behavior rather than blindly homing.
        The interactive tool asks the operator for that first reference.
        """
        def set_angle(value):
            if cancel_event is not None and cancel_event.is_set():
                raise InterruptedError('Đã hủy lệnh servo.')
            servo.angle = value

        def wait(delay):
            if cancel_event is None:
                time.sleep(delay)
            elif cancel_event.wait(delay):
                raise InterruptedError('Đã hủy lệnh servo.')

        if cancel_event is not None and cancel_event.is_set():
            raise InterruptedError('Đã hủy lệnh servo.')
        target = valid_angle(target)
        current = servo.angle if start_angle is None else valid_angle(start_angle)
        if current is not None:
            current = valid_angle(current)
        if self.speed_percent == 100 or current is None:
            if current is None and self.speed_percent < 100:
                logger.warning('Chưa biết góc xuất phát: lệnh servo đầu tiên chưa giới hạn tốc độ.')
            set_angle(target)
        elif current == target:
            set_angle(target)
        else:
            if start_angle is not None:
                # The operator must have verified this physical starting angle.
                set_angle(current)
            delta = target - current
            duration = abs(delta) / self.degrees_per_second
            steps = max(1, math.ceil(duration / CONTROL_PERIOD))
            delay = duration / steps
            for step in range(1, steps + 1):
                # Sleep for every step so scheduler delays cannot cause bursts
                # of catch-up commands that suddenly jump through the motion.
                wait(delay)
                set_angle(target if step == steps else current + delta * step / steps)
        wait(self.settle)
