import os
from dataclasses import dataclass, field
from pathlib import Path
from urllib.parse import urlparse
import math
import tomllib

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[1]
load_dotenv(ROOT / '.env')

DEFAULT_RUNTIME_CONFIG = ROOT / 'config' / 'lockerhub.toml'


def runtime_config():
    """Load the non-secret runtime profile selected by the operator."""
    path = Path(os.getenv('LOCKERHUB_CONFIG', str(DEFAULT_RUNTIME_CONFIG)))
    if not path.is_file():
        return {}, path
    try:
        with path.open('rb') as stream:
            config = tomllib.load(stream)
    except (OSError, tomllib.TOMLDecodeError) as exc:
        raise ValueError(f'Không đọc được file cấu hình LockerHub {path}: {exc}') from exc
    return config, path


def runtime_value(name, fallback):
    config, _ = runtime_config()
    mode = config.get('active_mode')
    profile = config.get('profiles', {}).get(mode, {}) if isinstance(mode, str) else {}
    return profile.get(name, fallback)


def configured_mode():
    config, _ = runtime_config()
    return config.get('active_mode', os.getenv('APP_MODE', 'demo'))


def values(name, default, cast):
    result = tuple(cast(x.strip()) for x in os.getenv(name, default).split(','))
    if len(result) != 4:
        raise ValueError(f'{name} phải có đúng 4 giá trị.')
    return result


def optional_pin(name):
    value = os.getenv(name, '').strip()
    return int(value) if value else None


def button_active_low(name):
    value = os.getenv(name, 'true').strip().lower()
    if value not in ('true', 'false', '1', '0'):
        raise ValueError(f'{name} chỉ nhận true/false hoặc 1/0.')
    return value in ('true', '1')


@dataclass
class Settings:
    mode: str = field(default_factory=configured_mode)
    independent_close_interlock: bool = field(default_factory=lambda: runtime_value('independent_close_interlock', False))
    storage_backend: str = field(default_factory=lambda: runtime_value(
        'storage_backend', os.getenv('STORAGE_BACKEND', 'legacy')))
    sqlite_path: Path = field(default_factory=lambda: Path(os.getenv('SQLITE_PATH', str(ROOT / 'data' / 'lockerhub.sqlite3'))))
    locker: str = field(default_factory=lambda: os.getenv('LOCKER_ID', 'LH-01'))
    building: str = field(default_factory=lambda: os.getenv('BUILDING_NAME', 'The Garden Residence'))
    station_origin: str = field(default_factory=lambda: os.getenv('STATION_ORIGIN', 'http://127.0.0.1:8000').rstrip('/'))
    empty_cm: tuple = field(default_factory=lambda: values('EMPTY_CM', '49,48,50,49', float))
    drop_cm: float = field(default_factory=lambda: float(os.getenv('DROP_CM', '7')))
    parcel_presence_threshold_cm: float | None = field(default_factory=lambda: (
        float(value) if (value := os.getenv('PARCEL_PRESENCE_THRESHOLD_CM', '').strip()) else None))
    empty_tolerance: float = field(default_factory=lambda: float(os.getenv('EMPTY_TOLERANCE_CM', '3')))
    empty_distance_min_cm: float = 10.0
    empty_distance_max_cm: float = 13.0
    sensor_max_cm: float = field(default_factory=lambda: float(os.getenv('SENSOR_MAX_CM', '100')))
    face_dir: Path = field(default_factory=lambda: Path(os.getenv('FACE_DIR', str(ROOT / 'faces'))))
    camera: int = field(default_factory=lambda: int(os.getenv('CAMERA_INDEX', '0')))
    camera_device: str = field(default_factory=lambda: os.getenv('CAMERA_DEVICE', '').strip())
    face_threshold: float = field(default_factory=lambda: float(os.getenv('FACE_THRESHOLD', '0.45')))
    closed_angle: float = field(default_factory=lambda: float(os.getenv('SERVO_CLOSED_ANGLE', '140')))
    open_angle: float = field(default_factory=lambda: float(os.getenv('SERVO_OPEN_ANGLE', '0')))
    speed_percent: float = field(default_factory=lambda: float(os.getenv('SERVO_SPEED_PERCENT', '70')))
    base_dps: float = field(default_factory=lambda: float(os.getenv('SERVO_BASE_DEG_PER_SECOND', '300')))
    servo_settle: float = field(default_factory=lambda: float(os.getenv('SERVO_SETTLE_SECONDS', '1.5')))
    start_angles: tuple | None = field(default_factory=lambda: values('SERVO_START_ANGLES', '', float) if os.getenv('SERVO_START_ANGLES', '').strip() else None)
    auto_close: bool = field(default_factory=lambda: os.getenv('AUTO_CLOSE_ENABLED', 'true').lower() in ('true', '1', 'yes'))
    auto_distance: float = field(default_factory=lambda: float(os.getenv('AUTO_CLOSE_DISTANCE_CM', '10')))
    auto_hold: float = field(default_factory=lambda: float(os.getenv('AUTO_CLOSE_HOLD_SECONDS', '15')))
    auto_clear_distance: float = 14.0
    auto_clear_stability: float = 2.0
    door1_clearance_trig_pin: int = field(default_factory=lambda: int(os.getenv('DOOR1_CLEARANCE_TRIG_PIN', '23')))
    door1_clearance_echo_pin: int = field(default_factory=lambda: int(os.getenv('DOOR1_CLEARANCE_ECHO_PIN', '24')))
    lcd_i2c_address: int = field(default_factory=lambda: int(os.getenv('LCD_I2C_ADDRESS', '0x27'), 0))
    qr_button_pin: int | None = field(default_factory=lambda: optional_pin('QR_BUTTON_PIN'))
    face_button_pin: int | None = field(default_factory=lambda: optional_pin('FACE_BUTTON_PIN'))
    qr_button_active_low: bool = field(default_factory=lambda: button_active_low('QR_BUTTON_ACTIVE_LOW'))
    face_button_active_low: bool = field(default_factory=lambda: button_active_low('FACE_BUTTON_ACTIVE_LOW'))
    station_button_timeout_seconds: int = field(default_factory=lambda: int(
        os.getenv('STATION_BUTTON_TIMEOUT_SECONDS', '30')))
    door1_clearance_min_cm: float = field(default_factory=lambda: float(os.getenv('DOOR1_CLEARANCE_MIN_CM', '14')))
    door1_clearance_tolerance_cm: float = 2.0
    admin_manual_control: bool = field(default_factory=lambda: bool(runtime_value(
        'admin_manual_control', True)))
    dev_reset_enabled: bool = field(default_factory=lambda: runtime_config()[0].get('dev', {}).get('reset_enabled', False))
    dev_pickup_by_account_enabled: bool = field(default_factory=lambda: runtime_config()[0].get(
        'dev', {}).get('pickup_by_account_enabled', False))

    def __post_init__(self):
        if not isinstance(self.independent_close_interlock, bool):
            raise ValueError('independent_close_interlock phải là true hoặc false.')
        if self.mode not in ('demo', 'hardware', 'production'):
            raise ValueError('active_mode chỉ nhận demo, hardware hoặc production.')
        config, _ = runtime_config()
        if config:
            profiles = config.get('profiles')
            required = {'demo', 'hardware', 'production'}
            if not isinstance(profiles, dict) or not required.issubset(profiles):
                raise ValueError('File cấu hình phải có đủ profiles.demo, profiles.hardware và profiles.production.')
            expected_driver = 'simulated' if self.mode == 'demo' else 'gpio'
            if profiles[self.mode].get('hardware_driver') != expected_driver:
                raise ValueError(f'Profile {self.mode} có hardware_driver không an toàn.')
        if self.storage_backend not in ('legacy', 'sqlite'):
            raise ValueError('STORAGE_BACKEND chỉ nhận legacy hoặc sqlite.')
        if not isinstance(self.admin_manual_control, bool):
            raise ValueError('admin_manual_control trong profile phải là true hoặc false.')
        if not isinstance(self.dev_reset_enabled, bool):
            raise ValueError('dev.reset_enabled phải là true hoặc false.')
        if not isinstance(self.dev_pickup_by_account_enabled, bool):
            raise ValueError('dev.pickup_by_account_enabled phải là true hoặc false.')
        parsed = urlparse(self.station_origin)
        if parsed.scheme != 'http' or parsed.hostname not in ('localhost', '127.0.0.1', '::1') or parsed.path:
            raise ValueError('STATION_ORIGIN phải là HTTP loopback, không có đường dẫn.')
        if not self.locker or '/' in self.locker:
            raise ValueError('LOCKER_ID không hợp lệ.')
        if not (0 < self.empty_tolerance < self.drop_cm < min(self.empty_cm)):
            raise ValueError('Cần 0 < EMPTY_TOLERANCE_CM < DROP_CM < EMPTY_CM.')
        if min(self.empty_cm) - self.drop_cm <= 2:
            raise ValueError('EMPTY_CM - DROP_CM phải lớn hơn khoảng cách đo hợp lệ tối thiểu 2 cm.')
        if max(self.empty_cm) + self.empty_tolerance >= self.sensor_max_cm:
            raise ValueError('SENSOR_MAX_CM phải lớn hơn khoảng cách ngăn trống.')
        if (not math.isfinite(self.empty_distance_min_cm)
                or not math.isfinite(self.empty_distance_max_cm)
                or not 2 <= self.empty_distance_min_cm < self.empty_distance_max_cm < self.sensor_max_cm - 1):
            raise ValueError('Khoảng cảm biến ngăn trống không hợp lệ.')
        if (self.parcel_presence_threshold_cm is not None
                and not 2 < self.parcel_presence_threshold_cm < self.sensor_max_cm - 1):
            raise ValueError('PARCEL_PRESENCE_THRESHOLD_CM phải nằm trong khoảng đo hợp lệ.')
        if not 0 < self.face_threshold < 1:
            raise ValueError('FACE_THRESHOLD cần nằm trong (0, 1).')
        from .servo_motion import ServoMotion, valid_angle
        valid_angle(self.closed_angle)
        valid_angle(self.open_angle)
        if self.closed_angle == self.open_angle:
            raise ValueError('Góc mở và đóng phải khác nhau.')
        ServoMotion(self.speed_percent, self.base_dps, self.servo_settle)
        if self.start_angles is not None:
            for angle in self.start_angles:
                valid_angle(angle)
        if not math.isfinite(self.auto_distance) or not 2 < self.auto_distance < self.sensor_max_cm:
            raise ValueError('AUTO_CLOSE_DISTANCE_CM cần lớn hơn 2 và nhỏ hơn SENSOR_MAX_CM.')
        if not math.isfinite(self.auto_hold) or self.auto_hold < 1:
            raise ValueError('AUTO_CLOSE_HOLD_SECONDS cần là số hữu hạn từ 1 giây.')
        if not math.isfinite(self.auto_clear_distance) or not 2 < self.auto_clear_distance < self.sensor_max_cm:
            raise ValueError('Ngưỡng vùng cửa phải lớn hơn 2 cm và nhỏ hơn SENSOR_MAX_CM.')
        if not math.isfinite(self.auto_clear_stability) or not 0 < self.auto_clear_stability < self.auto_clear_distance:
            raise ValueError('Dung sai ổn định vùng cửa không hợp lệ.')
        if (not math.isfinite(self.door1_clearance_min_cm)
                or not 2 < self.door1_clearance_min_cm < self.sensor_max_cm):
            raise ValueError('DOOR1_CLEARANCE_MIN_CM cần lớn hơn 2 và nhỏ hơn SENSOR_MAX_CM.')
        if (not math.isfinite(self.door1_clearance_tolerance_cm)
                or not 0 < self.door1_clearance_tolerance_cm < self.door1_clearance_min_cm):
            raise ValueError('Dung sai ổn định cảm biến vùng cửa 1 không hợp lệ.')
        if not 0x03 <= self.lcd_i2c_address <= 0x77:
            raise ValueError('LCD_I2C_ADDRESS phải nằm trong dải địa chỉ I2C 0x03–0x77.')
        button_pins = (self.qr_button_pin, self.face_button_pin)
        if (self.qr_button_pin is None) != (self.face_button_pin is None):
            raise ValueError('QR_BUTTON_PIN và FACE_BUTTON_PIN phải được cấu hình cùng nhau.')
        if self.qr_button_pin is not None:
            if len(set(button_pins)) != 2 or any(pin < 2 or pin > 27 for pin in button_pins):
                raise ValueError('Hai chân nút phải khác nhau và nằm trong BCM2–27.')
            reserved = set(values('SERVO_PINS', '17,18,27,22', int))
            reserved.update(values('TRIG_PINS', '5,6,13,19', int))
            reserved.update(values('ECHO_PINS', '12,16,20,21', int))
            reserved.update((self.door1_clearance_trig_pin, self.door1_clearance_echo_pin, 2, 3))
            if reserved.intersection(button_pins):
                raise ValueError('Chân nút bị trùng servo, cảm biến hoặc I2C LCD.')
        if not 5 <= self.station_button_timeout_seconds <= 300:
            raise ValueError('STATION_BUTTON_TIMEOUT_SECONDS phải từ 5 đến 300 giây.')

    def public(self):
        config, path = runtime_config()
        profile = config.get('profiles', {}).get(self.mode, {})
        return {
            'mode': self.mode, 'storage': self.storage_backend, 'locker': self.locker, 'building': self.building,
            'devResetEnabled': self.dev_reset_enabled,
            'pickupByAccountEnabled': self.mode == 'production' and self.dev_pickup_by_account_enabled,
            'emptyToleranceCm': self.empty_tolerance,
            'emptyDistanceRangeCm': [self.empty_distance_min_cm, self.empty_distance_max_cm],
            'parcelPresenceThresholdCm': self.parcel_presence_threshold_cm,
            'servo': {'openAngle': self.open_angle, 'closedAngle': self.closed_angle, 'speedPercent': self.speed_percent},
            'autoClose': {'enabled': self.auto_close_active, 'distanceCm': self.auto_distance, 'holdSeconds': self.auto_hold,
                          'timedCloseSeconds': self.timed_close_seconds,
                          'clearDistanceCm': self.auto_clear_distance, 'stableToleranceCm': self.auto_clear_stability},
            'camera': {'source': 'raspberry-pi', 'index': self.camera, 'device': self.camera_device},
            'wiring': self.wiring,
            'stationButtons': {
                'enabled': self.qr_button_pin is not None,
                'timeoutSeconds': self.station_button_timeout_seconds,
            },
            'servoStartKnown': self.start_angles is not None,
            'runtimeConfig': {
                'file': str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else path.name,
                'activeMode': self.mode,
                'hardwareDriver': profile.get('hardware_driver', 'simulated' if self.mode == 'demo' else 'gpio'),
                'database': profile.get('database', self.storage_backend),
                'adminManualControl': self.admin_manual_control,
            },
        }

    @property
    def auto_close_active(self):
        # HC-SR04 cannot establish that the door path is clear on real hardware.
        # Preserve the demo animation, but never actuate a physical servo from it.
        return self.mode == 'demo' and self.auto_close

    @property
    def timed_close_seconds(self):
        if self.mode in ('hardware', 'production') and self.auto_close and self.independent_close_interlock is True:
            return self.auto_hold
        return None

    @property
    def camera_source(self):
        """Prefer a persistent V4L capture path; keep legacy numeric configuration."""
        return self.camera_device or self.camera

    @property
    def wiring(self):
        return [dict(slot=i + 1, servo=servo, trig=trig, echo=echo) for i, (servo, trig, echo) in enumerate(zip(
            values('SERVO_PINS', '17,18,27,22', int), values('TRIG_PINS', '5,6,13,19', int),
            values('ECHO_PINS', '12,16,20,21', int)))]
