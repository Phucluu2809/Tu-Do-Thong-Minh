"""Điều khiển lần lượt 4 servo theo cấu hình GPIO/PWM của LockerHub.

Chạy: python tools/test_servos.py
Nhập ngăn 1–4, nhập góc 0–180, rồi tiếp tục chọn ngăn. Nhập q để thoát.
Script điều khiển phần cứng thật, kể cả khi APP_MODE=demo.
"""
import argparse
import math
import os
import sys
from contextlib import ExitStack
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from gateway.settings import values  # Cùng bộ đọc .env với gateway.
from gateway.servo_motion import ServoMotion


def control_loop(servos, pins, motion):
    while True:
        raw = input("\nChọn ngăn [1-4, q để thoát]: ").strip()
        if raw.lower() == "q":
            return
        try:
            slot = int(raw)
        except ValueError:
            print("Ngăn phải là số nguyên từ 1 đến 4.")
            continue
        if not 1 <= slot <= 4:
            print("Chỉ có ngăn 1, 2, 3 hoặc 4.")
            continue

        index = slot - 1
        while True:
            raw = input(f"Góc cho ngăn {slot} [0-180, q để thoát]: ").strip()
            if raw.lower() == "q":
                return
            try:
                angle = float(raw)
            except ValueError:
                print("Hãy nhập góc bằng số, ví dụ 0, 90 hoặc 150.")
                continue
            if not math.isfinite(angle) or not 0 <= angle <= 180:
                print("Góc phải là số hữu hạn từ 0 đến 180 độ.")
                continue
            break

        start_angle = None
        if motion.speed_percent < 100 and servos[index].angle is None:
            print("Lượt đầu cần góc xuất phát để quay chậm; hãy nhập góc hiện tại đã kiểm tra.")
            while True:
                raw = input(f"Góc hiện tại của ngăn {slot} [0-180, q để thoát]: ").strip()
                if raw.lower() == "q":
                    return
                try:
                    start_angle = float(raw)
                except ValueError:
                    print("Hãy nhập góc hiện tại bằng số.")
                    continue
                if not math.isfinite(start_angle) or not 0 <= start_angle <= 180:
                    print("Góc hiện tại phải là số hữu hạn từ 0 đến 180 độ.")
                    continue
                break

        # Cùng bộ điều khiển tốc độ với PiHardware.open()/close().
        motion.move(servos[index], angle, start_angle=start_angle)
        print(f"Đã gửi góc {angle:g}° tới ngăn {slot} · BCM GPIO{pins[index]}.")


def main():
    parser = argparse.ArgumentParser(
        description="Test 4 servo LockerHub: nhập ngăn, nhập góc, rồi lặp lại.",
        epilog="Dùng GPIO/PWM trong .env; điều khiển servo thật dù APP_MODE=demo.",
    )
    parser.parse_args()

    try:
        pins = values("SERVO_PINS", "17,18,27,22", int)
        if len(set(pins)) != 4 or any(pin < 2 or pin > 27 for pin in pins):
            raise ValueError("SERVO_PINS cần 4 chân BCM khác nhau, trong khoảng 2–27.")
        minimum = float(os.getenv("SERVO_MIN_PULSE_MS", "0.5"))
        maximum = float(os.getenv("SERVO_MAX_PULSE_MS", "2.5"))
        if not (math.isfinite(minimum) and math.isfinite(maximum) and 0 < minimum < maximum < 20):
            raise ValueError("Dải xung cần 0 < SERVO_MIN_PULSE_MS < SERVO_MAX_PULSE_MS < 20 ms.")
        motion = ServoMotion.from_env()

        from gpiozero import AngularServo
        from gpiozero.pins.pigpio import PiGPIOFactory

        print("Test 4 servo · GPIO Zero + pigpio, cùng cách điều khiển của gateway.")
        print("Dừng gateway/script GPIO khác trước khi test. Script này điều khiển servo thật.")
        print("Dùng nguồn servo riêng, chung GND; kiểm tra hành trình khi đã tháo tải cơ khí.")
        print("Ngăn → chân BCM: " + ", ".join(f"{i + 1} → GPIO{pin}" for i, pin in enumerate(pins)))
        print(f"Dải xung: {minimum:g}–{maximum:g} ms · Chờ ổn định: {motion.settle:g} giây.")
        if motion.speed_percent == 100:
            print("Tốc độ 100%: gửi góc trực tiếp như phiên bản cũ.")
        else:
            print(f"Tốc độ đặt: {motion.speed_percent:g}% · khoảng {motion.degrees_per_second:g}°/giây theo mốc cấu hình.")
            print("Lần đầu mỗi ngăn sẽ hỏi góc hiện tại. Không nhập đoán nếu chưa biết vị trí servo.")
        print(f"Góc trong .env: {os.getenv('SERVO_CLOSED_ANGLE', '100')}° đóng, {os.getenv('SERVO_OPEN_ANGLE', '0')}° mở. Có thể nhập góc khác trong 0–180°.")

        # LIFO cleanup: đóng mọi servo trước khi ngắt kết nối pigpiod.
        # Cũng thu hồi các chân đã tạo nếu khởi tạo một servo phía sau thất bại.
        with ExitStack() as cleanup:
            factory = PiGPIOFactory(host=os.getenv("PIGPIO_ADDR", "127.0.0.1"))
            cleanup.callback(factory.close)
            servos = []
            for pin in pins:
                servo = AngularServo(
                    pin,
                    min_angle=0,
                    max_angle=180,
                    initial_angle=None,
                    min_pulse_width=minimum / 1000,
                    max_pulse_width=maximum / 1000,
                    pin_factory=factory,
                )
                cleanup.callback(servo.close)
                servos.append(servo)

            print("Sẵn sàng. Chưa phát lệnh vị trí; nhập q hoặc Ctrl+C để thoát.")
            control_loop(servos, pins, motion)
    except (KeyboardInterrupt, EOFError):
        print("\nĐã dừng test.")
    except ImportError as exc:
        print(f"Thiếu thư viện {exc.name}. Cài trong .venv: python -m pip install gpiozero pigpio", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Không thể tiếp tục test servo: {exc}", file=sys.stderr)
        print("Kiểm tra cấu hình .env, kết nối pigpiod và tiến trình khác đang dùng GPIO.", file=sys.stderr)
        return 1
    finally:
        print("Kết thúc chương trình; không phát lệnh tự đưa servo về góc đóng.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
