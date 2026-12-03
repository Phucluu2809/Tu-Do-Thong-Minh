import logging
import math
import os
import queue
import statistics
import threading
import time

from gateway.settings import values
from gateway.servo_motion import ServoMotion
from gateway.button_logging import button_log


class SimulatedHardware:
    def __init__(self, settings, slots):
        self.settings = settings
        self.angles = [settings.closed_angle] * 4
        empty_distance = self._empty_distance()
        self.distances = [self._occupied_distance(i) if s['code'] else empty_distance for i, s in enumerate(slots)]
        self.clearance_distance = 20.0
        self.display_message_lines = ('TU SAN SANG', 'CHUA CO THAO TAC')
        self.display_lock = threading.Lock()
        self.button_events = queue.SimpleQueue()

    def _occupied_distance(self, index):
        threshold = self.settings.parcel_presence_threshold_cm
        if threshold is not None:
            return max(2.0, threshold - 1.0)
        return max(2.0, self.settings.empty_cm[index] - self.settings.drop_cm - 1)

    def _empty_distance(self):
        threshold = self.settings.parcel_presence_threshold_cm
        if threshold is not None:
            return threshold
        return (self.settings.empty_distance_min_cm + self.settings.empty_distance_max_cm) / 2

    def open(self, index):
        self.angles[index] = self.settings.open_angle

    def close(self, index):
        self.angles[index] = self.settings.closed_angle

    def confirm_observed_reference(self, index, position):
        """Record an operator-observed endpoint without simulating motion."""
        self.angles[index] = (self.settings.open_angle if position == 'open'
                              else self.settings.closed_angle)

    def reference_verified(self, index):
        return self.angles[index] is not None

    def measure(self, index):
        return self.distances[index]

    def measure_all(self):
        return [self.measure(i) for i in range(4)]

    def measure_live(self, index):
        return self.measure(index)

    def measure_clearance(self):
        return self.clearance_distance

    def show_message(self, line1, line2):
        with self.display_lock:
            self.display_message_lines = (line1[:16], line2[:16])

    def poll_station_button(self):
        try:
            return self.button_events.get_nowait()
        except queue.Empty:
            return None

    def simulate_button(self, mode):
        if mode not in ('qr', 'face'):
            raise ValueError('Chế độ nút chỉ nhận qr hoặc face.')
        self.button_events.put(mode)

    def simulate(self, index, occupied, distance=None):
        self.distances[index] = (distance if distance is not None else self._occupied_distance(index)) if occupied else self._empty_distance()

    def shutdown(self):
        pass


class PiHardware:
    """Direct BCM GPIO; fresh, sequential echo reads avoid stale/overlapping queues."""
    def __init__(self, settings):
        from gpiozero import AngularServo, Button, DigitalInputDevice, DigitalOutputDevice
        from gpiozero.pins.pigpio import PiGPIOFactory
        servo_pins = values('SERVO_PINS', '17,18,27,22', int)
        trig_pins = values('TRIG_PINS', '5,6,13,19', int)
        echo_pins = values('ECHO_PINS', '12,16,20,21', int)
        clearance_pins = (settings.door1_clearance_trig_pin, settings.door1_clearance_echo_pin)
        pins = servo_pins + trig_pins + echo_pins + clearance_pins
        if len(set(pins)) != 14 or any(p < 2 or p > 27 for p in pins):
            raise ValueError('14 chân BCM phải khác nhau và nằm trong 2–27.')
        self.closed = settings.closed_angle
        self.opened = settings.open_angle
        if not (0 <= self.closed <= 180 and 0 <= self.opened <= 180 and self.closed != self.opened):
            raise ValueError('Góc servo cần trong khoảng 0–180 và khác nhau.')
        self.motion = ServoMotion(settings.speed_percent, settings.base_dps, settings.servo_settle)
        self.start_angles = settings.start_angles
        self.confirmed_after_start = set()
        self.settle = self.motion.settle
        self.settings, self.angles = settings, [None] * 4
        self.factory = PiGPIOFactory(host=os.getenv('PIGPIO_ADDR', '127.0.0.1'))
        # Physical positions are unknown on startup. Initializing GPIO must not
        # move any door; a held transaction may have been interrupted by reboot.
        self.servos, self.triggers, self.echoes = [], [], []
        self.clearance_trigger = self.clearance_echo = None
        self.lcd = None
        self.lcd_faulted = False
        self.display_lock = threading.Lock()
        self.buttons = []
        self.button_active_low = (settings.qr_button_active_low, settings.face_button_active_low)
        self.button_events = queue.SimpleQueue()
        self.buttons_armed = settings.qr_button_pin is None
        self.button_arm_after = time.monotonic() + 0.5
        try:
            for servo, trig, echo in zip(servo_pins, trig_pins, echo_pins):
                self.servos.append(AngularServo(servo, min_angle=0, max_angle=180, initial_angle=None,
                    min_pulse_width=float(os.getenv('SERVO_MIN_PULSE_MS', '0.5')) / 1000,
                    max_pulse_width=float(os.getenv('SERVO_MAX_PULSE_MS', '2.5')) / 1000, pin_factory=self.factory))
                self.triggers.append(DigitalOutputDevice(trig, initial_value=False, pin_factory=self.factory))
                self.echoes.append(DigitalInputDevice(echo, pull_up=False, pin_factory=self.factory))
            self.clearance_trigger = DigitalOutputDevice(
                clearance_pins[0], initial_value=False, pin_factory=self.factory)
            self.clearance_echo = DigitalInputDevice(
                clearance_pins[1], pull_up=False, pin_factory=self.factory)
            if settings.qr_button_pin is not None:
                def callback(selected, pin, active_low, level):
                    def changed():
                        pressed = (level == 0) == active_low
                        button_log.info('%s BCM%d raw=%d -> %s (active_low=%s, armed=%s)',
                            selected.upper(), pin, level, 'NHAN' if pressed else 'NHA',
                            active_low, self.buttons_armed)
                        if pressed:
                            self.button_events.put(selected)
                    return changed
                for pin, mode, active_low in ((settings.qr_button_pin, 'qr', settings.qr_button_active_low),
                                  (settings.face_button_pin, 'face', settings.face_button_active_low)):
                    button = Button(pin, pull_up=True, bounce_time=0.15,
                                    pin_factory=self.factory)
                    button.when_pressed = callback(mode, pin, active_low, 0)
                    button.when_released = callback(mode, pin, active_low, 1)
                    self.buttons.append(button)
                    button_log.info('%s BCM%d configured: pull_up=True active_low=%s raw=%d; press=%d release=%d',
                        mode.upper(), pin, active_low, 0 if button.is_pressed else 1,
                        0 if active_low else 1, 1 if active_low else 0)
        except Exception:
            self.shutdown()
            raise
        if set(pins).intersection((2, 3)):
            logging.getLogger(__name__).error(
                'LCD I2C không khởi tạo: BCM2/3 đang được dùng cho servo/cảm biến.')
        else:
            try:
                from hardware.controllers.lcd import I2CLcd
                self.lcd = I2CLcd(settings.lcd_i2c_address)
                self.show_message('TU SAN SANG', 'CHUA CO THAO TAC')
            except (ImportError, OSError) as exc:
                logging.getLogger(__name__).warning('LCD I2C không khả dụng: %s', exc)

    def show_message(self, line1, line2):
        with self.display_lock:
            if self.lcd is None or self.lcd_faulted:
                return
            try:
                self.lcd.show_message(line1, line2)
            except OSError:
                self.lcd_faulted = True
                logging.getLogger(__name__).exception('Lỗi ghi LCD I2C; giao dịch tủ vẫn tiếp tục.')

    def _button_pressed(self, index):
        electrical_low = self.buttons[index].is_pressed
        active_low = getattr(self, 'button_active_low', (True, True))[index]
        return bool(electrical_low if active_low else not electrical_low)

    def button_status(self):
        return {'enabled':bool(self.buttons), 'armed':self.buttons_armed,
                'qrPressed':bool(self.buttons and self._button_pressed(0)),
                'facePressed':bool(self.buttons and self._button_pressed(1))}

    def poll_station_button(self):
        if not self.buttons_armed:
            # GPIO edges can be emitted while pigpio/gpiozero initializes. Discard
            # them and require every physical button to be released before arming.
            try:
                while True:
                    self.button_events.get_nowait()
            except queue.Empty:
                pass
            if (time.monotonic() < self.button_arm_after
                    or any(self._button_pressed(i) for i in range(len(self.buttons)))):
                if not getattr(self, '_button_wait_logged', False):
                    button_log.info('WAIT_STARTUP: cho on dinh va nha ca hai nut (QR=%s Face=%s)',
                        'NHAN' if self.buttons and self._button_pressed(0) else 'NHA',
                        'NHAN' if len(self.buttons) > 1 and self._button_pressed(1) else 'NHA')
                    self._button_wait_logged = True
                return None
            self.buttons_armed = True
            button_log.info('ARMED: da nha ca hai nut, san sang nhan QR/Face')
            return None
        try:
            return self.button_events.get_nowait()
        except queue.Empty:
            return None

    def open(self, index):
        self.motion.move(self.servos[index], self.opened, start_angle=self._reference(index))
        self.angles[index] = self.opened

    def close(self, index):
        self.motion.move(self.servos[index], self.closed, start_angle=self._reference(index))
        self.angles[index] = self.closed

    def _reference(self, index):
        references = getattr(self, 'start_angles', None)
        return references[index] if self.servos[index].angle is None and references is not None else None

    def reference_known(self, index):
        return self.servos[index].angle is not None or self._reference(index) is not None

    def reference_verified(self, index):
        """A configured startup angle alone cannot resolve an interrupted session."""
        return self.servos[index].angle is not None or index in getattr(self, 'confirmed_after_start', set())

    def confirm_closed_reference(self, index):
        """Operator confirmed physical closed position; do not send PWM here."""
        self.confirm_observed_reference(index, 'closed')

    def confirm_observed_reference(self, index, position):
        """Record an observed open/closed endpoint; never send PWM here."""
        if position not in ('open', 'closed'):
            raise ValueError('Vị trí quan sát chỉ nhận open hoặc closed.')
        if self.start_angles is None:
            self.start_angles = [None] * 4
        else:
            self.start_angles = list(self.start_angles)
        self.start_angles[index] = self.opened if position == 'open' else self.closed
        if not hasattr(self, 'confirmed_after_start'):
            self.confirmed_after_start = set()
        self.confirmed_after_start.add(index)

    def measure_live(self, index):
        """One fresh sample for the 1Hz deposit monitor; confirmation stays filtered."""
        return self._pulse(index)

    def _pulse(self, index):
        return self._pulse_devices(self.triggers[index], self.echoes[index])

    def _pulse_clearance(self):
        return self._pulse_devices(self.clearance_trigger, self.clearance_echo)

    def _pulse_devices(self, trigger, echo):
        import pigpio
        connection = self.factory.connection
        echo_pin = echo.pin.number
        trig_pin = trigger.pin.number
        if connection.read(echo_pin):
            return None
        done = threading.Event()
        sample = {'rise': None, 'micros': None}
        def edge(gpio, level, tick):
            if level == 1:
                sample['rise'] = tick
            elif level == 0 and sample['rise'] is not None:
                sample['micros'] = pigpio.tickDiff(sample['rise'], tick)
                done.set()
        callback = connection.callback(echo_pin, pigpio.EITHER_EDGE, edge)
        try:
            # pigpiod timestamps edges in microseconds, independent of Python polling.
            connection.gpio_trigger(trig_pin, 10, 1)
            if not done.wait(0.06):
                return None
        finally:
            callback.cancel()
        distance = sample['micros'] * 0.01715
        return round(distance, 1) if math.isfinite(distance) and 2 <= distance < self.settings.sensor_max_cm else None

    def measure_clearance(self):
        readings = []
        for _ in range(5):
            value = self._pulse_clearance()
            if value is not None:
                readings.append(value)
            time.sleep(0.06)
        if (len(readings) != 5
                or max(readings) - min(readings) > self.settings.door1_clearance_tolerance_cm):
            return None
        return min(readings)

    def measure(self, index):
        readings = []
        for _ in range(5):
            value = self._pulse(index)
            if value is not None:
                readings.append(value)
            time.sleep(0.06)
        # A timeout is never interpreted as an empty compartment.
        if len(readings) < 4 or max(readings) - min(readings) > self.settings.empty_tolerance:
            return None
        return statistics.median(readings)

    def measure_all(self):
        return [self.measure(i) for i in range(4)]

    def shutdown(self):
        # Release GPIO without issuing a blind close command.
        if self.lcd is not None:
            try:
                self.lcd.close()
            except OSError:
                logging.getLogger(__name__).exception('Lỗi đóng kết nối LCD I2C.')
        devices = self.servos + self.triggers + self.echoes + self.buttons + [
            self.clearance_trigger, self.clearance_echo]
        for device in devices:
            if device is not None:
                device.close()
        self.factory.close()
