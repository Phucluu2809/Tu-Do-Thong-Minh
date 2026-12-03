"""Interactive, single-servo calibration for locker slot 1 (BCM GPIO17).

Run from the project root after verifying the servo model, safe pulse range,
power supply, common ground, and pigpiod connection. This directly controls
real hardware even when APP_MODE=demo.
"""
import os
import sys
from pathlib import Path

# Running ``python tools/test_servo_gpio17.py`` puts tools/ on sys.path,
# so add the project root to make the gateway package importable.
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from gpiozero import AngularServo
from gpiozero.pins.pigpio import PiGPIOFactory

from gateway.settings import Settings
from gateway.servo_motion import ServoMotion


PIN = 17  # BCM GPIO17; physical header pin 11; locker slot 1
MIN_PULSE_WIDTH = float(os.getenv("SERVO_MIN_PULSE_MS", "0.5")) / 1000
MAX_PULSE_WIDTH = float(os.getenv("SERVO_MAX_PULSE_MS", "2.5")) / 1000


def main():
    Settings()  # Load project .env and validate settings
    motion = ServoMotion.from_env()
    factory = PiGPIOFactory(host=os.getenv("PIGPIO_ADDR", "127.0.0.1"))
    servo = None
    try:
        servo = AngularServo(
            PIN,
            min_angle=0,
            max_angle=180,
            initial_angle=None,
            min_pulse_width=MIN_PULSE_WIDTH,
            max_pulse_width=MAX_PULSE_WIDTH,
            pin_factory=factory,
        )

        print("Đang test servo ngăn 1: BCM GPIO17 (chân vật lý 11).")
        print(f"Dải xung: {MIN_PULSE_WIDTH * 1000:g}–{MAX_PULSE_WIDTH * 1000:g} ms.")
        print(f"Tốc độ đặt: {motion.speed_percent:g}% (mốc {motion.base_dps:g}°/giây).")
        print("Tháo tải cơ khí. Servo bắt đầu ở 90 độ.")
        print("Lệnh đầu về 90° chưa giới hạn tốc độ vì chưa biết góc xuất phát; các lệnh sau dùng tốc độ cấu hình.")
        print("Nhập góc 0-180 để thử; q để ngắt PWM và thoát.")
        motion.move(servo, 90)

        while True:
            raw = input("Góc servo: ").strip()
            if raw.lower() == "q":
                break
            try:
                angle = float(raw)
            except ValueError:
                print("Hãy nhập số hoặc q.")
                continue
            if not 0 <= angle <= 180:
                print("Góc phải nằm trong khoảng 0-180.")
                continue

            motion.move(servo, angle)
            print("Đã gửi góc:", angle)
    except KeyboardInterrupt:
        print("\nDừng test.")
    finally:
        if servo is not None:
            servo.detach()
            servo.close()
        factory.close()


if __name__ == "__main__":
    main()
