import re
import secrets
import threading
import hashlib
import math
import time
import logging
from datetime import datetime, timezone
from gateway.button_logging import button_log


class Problem(Exception):
    def __init__(self, message, status=409):
        self.message, self.status = message, status
        super().__init__(message)


class ScanCancelled(Problem):
    def __init__(self):
        super().__init__('Đã chuyển sang chế độ quét khác.', 409)


def normalize(code):
    code = code.strip().upper()
    if not re.fullmatch(r'[A-Z0-9_-]{3,64}', code):
        raise Problem('Mã vận đơn dài 3–64 ký tự, chỉ gồm A–Z, 0–9, dấu - và _.', 422)
    return code


def now():
    return datetime.now(timezone.utc).isoformat()


class LockerService:
    """One gateway/worker; Firestore transactions also guard durable reservations."""
    LCD_OPERATION_SECONDS = 15

    def __init__(self, store, hardware, faces, settings, maintenance_dir=None):
        self.store, self.hardware, self.faces, self.settings = store, hardware, faces, settings
        self.lock = threading.Lock()
        self.operations = {}
        self.maintenance_dir = maintenance_dir
        self.maintenance_open = {index for index in range(4) if maintenance_dir
                                 and (maintenance_dir / str(index)).exists()}
        self.monitor_stop = threading.Event()
        self.monitor_thread = None
        self.button_thread = None
        self.telemetry_lock = threading.Lock()
        self.station_input_lock = threading.Lock()
        self.telemetry_at = None
        self.telemetry_distances = [None] * 4
        self.telemetry_errors = ['Chờ lần đo đầu tiên.'] * 4
        self.door1_clearance_telemetry = None
        self.diagnostics_sampling = False
        self.diagnostic_slots = self.store.slots()
        self.display_idle_deadline = None
        self.lcd_operation = None
        self.station_input_event = None
        self.station_input_mode = None
        self.station_input_sequence = 0
        self.station_button_pending = None
        self.station_input_deadline = None
        self.station_expired_sequence = None

    def _slots(self):
        self.diagnostic_slots = self.store.slots()
        return self.diagnostic_slots

    @staticmethod
    def digest(ticket):
        return hashlib.sha256(ticket.encode()).hexdigest()

    def _actuate(self, request_id, slot, operation):
        """Journal before GPIO; a replay with an uncertain outcome needs inspection."""
        journal = getattr(self.store, 'record_command', None)
        if journal and not journal(request_id, slot, operation):
            raise Problem('Lệnh đã được gửi trước đó. Kiểm tra ngăn và đối soát trước khi thử lại.')
        if operation == 'close':
            self._display_message('RUT TAY KHOI CUA', 'DONG SAU KHI XA')
        try:
            (self.hardware.open if operation == 'open' else self.hardware.close)(slot)
        except Exception:
            if journal:
                self.store.ack_command(request_id, fault=True)
            raise
        if operation == 'open':
            self._display_message(f'LENH MO NGAN {slot + 1:02d}', 'RUT TAY KHOI CUA')
        if journal:
            self.store.ack_command(request_id)

    def _display_message(self, line1, line2, idle_after=None):
        self.display_idle_deadline = (
            time.monotonic() + idle_after if idle_after is not None else None)
        display = getattr(self.hardware, 'show_message', None)
        if callable(display):
            try:
                display(line1, line2)
            except OSError:
                logging.getLogger(__name__).exception('Không thể cập nhật LCD; giao dịch tủ vẫn tiếp tục.')

    def _tick_display_idle(self, clock=None):
        deadline = self.display_idle_deadline
        current = time.monotonic() if clock is None else clock
        if deadline is None or current < deadline or not self.lock.acquire(blocking=False):
            return
        try:
            if self.display_idle_deadline is not None and current >= self.display_idle_deadline:
                self._display_message('TU DANG NGHI', 'NHAN NUT DE QUET')
        finally:
            self.lock.release()

    def _start_lcd_operation(self, digest, slot, phase):
        if self.settings.mode == 'demo':
            return
        duration = self.settings.timed_close_seconds
        deadline = time.monotonic() + (duration if duration is not None else self.LCD_OPERATION_SECONDS)
        seconds = math.ceil(duration) if duration is not None else self.LCD_OPERATION_SECONDS
        if duration is not None:
            self.operations[digest]['close_at'] = deadline
        self.lcd_operation = (digest, deadline, seconds)
        self._display_lcd_operation(slot, phase, seconds)

    def _display_lcd_operation(self, slot, phase, seconds):
        instruction = 'DAT KIEN' if phase == 'deposit' else 'LAY KIEN'
        self._display_message(f'CON LAI {seconds:02d} GIAY', f'NGAN {slot + 1:02d} {instruction}')

    def _tick_lcd_operation(self, clock=None):
        if self.lcd_operation is None or not self.lock.acquire(blocking=False):
            return
        try:
            operation = self.lcd_operation
            if operation is None:
                return
            digest, deadline, previous = operation
            record = self.operations.get(digest)
            if not record or record['status'] != 'opened':
                self.lcd_operation = None
                return
            current = time.monotonic() if clock is None else clock
            remaining = math.ceil(deadline - current)
            if remaining <= 0:
                self.lcd_operation = None
                if 'close_at' not in record:
                    self._display_message('XAC NHAN', f'DONG NGAN {record["slot"] + 1:02d}')
            elif remaining != previous:
                self.lcd_operation = (digest, deadline, remaining)
                self._display_lcd_operation(record['slot'], record['phase'], remaining)
        finally:
            self.lock.release()

    def _tick_timed_close(self, clock=None):
        if self.settings.timed_close_seconds is None or not self.lock.acquire(blocking=False):
            return
        try:
            current = time.monotonic() if clock is None else clock
            due = [(digest, record) for digest, record in self.operations.items()
                   if record['status'] == 'opened' and record.get('close_at', math.inf) <= current]
            for digest, record in due:
                slot = self._slots()[record['slot']]
                if slot.get('ticketHash') != digest or slot['phase'] != record['phase']:
                    record.update(status='error', message='Dữ liệu ngăn đã thay đổi; cần đối soát.')
                    continue
                try:
                    self._finish_locked(slot, digest)
                except Problem as exc:
                    logging.getLogger(__name__).info('Tự đóng ngăn %d cần xử lý: %s', slot['id'] + 1, exc.message)
        finally:
            self.lock.release()

    def start_monitor(self):
        if self.monitor_thread is None:
            self.monitor_thread = threading.Thread(target=self._monitor, daemon=True, name='locker-auto-close')
            self.monitor_thread.start()
        if self.button_thread is None:
            self.button_thread = threading.Thread(
                target=self._button_monitor, daemon=True, name='locker-station-buttons')
            self.button_thread.start()

    def stop_monitor(self):
        self.monitor_stop.set()
        if self.monitor_thread is not None:
            self.monitor_thread.join()
        if self.button_thread is not None:
            self.button_thread.join()

    def _monitor(self):
        while not self.monitor_stop.is_set():
            started = time.monotonic()
            try:
                self.sample_diagnostics()
                self.tick_auto_close()
                self._tick_timed_close()
                self._tick_lcd_operation()
                self._tick_display_idle()
            except Exception:
                logging.getLogger(__name__).exception('Không thể cập nhật tự đóng; giữ giao dịch để kiểm tra.')
            self.monitor_stop.wait(max(0.05, 1 - (time.monotonic() - started)))

    def _button_monitor(self):
        while not self.monitor_stop.is_set():
            try:
                self._poll_station_button()
                self._tick_station_button_timeout()
            except Exception:
                logging.getLogger(__name__).exception(
                    'Không thể xử lý nút trạm; giữ nguyên giao dịch hiện tại.')
            self.monitor_stop.wait(0.05)

    def _poll_station_button(self):
        poll = getattr(self.hardware, 'poll_station_button', None)
        if not callable(poll):
            return
        mode = self.station_button_pending or poll()
        if mode not in ('qr', 'face'):
            return
        if self.lock.acquire(blocking=False):
            try:
                active = any(slot['phase'] for slot in self.store.slots())
            finally:
                self.lock.release()
        else:
            # Sensor sampling or pre-reservation verification may own the business
            # lock. Cached phase metadata is enough to switch camera mode; once a
            # slot is reserved its cached phase blocks the switch as a transaction.
            active = any(slot['phase'] for slot in self.diagnostic_slots)
        self.station_button_pending = None
        if active:
            button_log.info('%s IGNORED: dang co ngan giao nhan, phai hoan tat truoc', mode.upper())
            self._display_message('DANG GIAO NHAN', 'HOAN TAT TRUOC', idle_after=5)
            return
        with self.station_input_lock:
            if (self.station_input_deadline is not None
                    and self.station_input_mode == mode):
                button_log.info('%s IGNORED: che do nay dang quet, gop lan nhan lap', mode.upper())
                return
            self.station_input_sequence += 1
            self.station_input_mode = mode
            self.station_input_deadline = (
                time.monotonic() + self.settings.station_button_timeout_seconds)
            self.station_input_event = {
                'mode': mode, 'sequence': self.station_input_sequence,
                'timeoutSeconds': self.settings.station_button_timeout_seconds,
            }
            button_log.info('%s ACCEPTED: sequence=%d timeout=%ds; cho web tram nhan lenh',
                            mode.upper(), self.station_input_sequence, self.settings.station_button_timeout_seconds)
        if mode == 'qr':
            self._display_message('CHE DO QUET QR', 'DUA MA VAO CAM')
        else:
            self._display_message('CHE DO QUET MAT', 'NHIN VAO CAMERA')

    def _tick_station_button_timeout(self, clock=None):
        current = time.monotonic() if clock is None else clock
        expired = False
        with self.station_input_lock:
            if self.station_input_deadline is not None and current >= self.station_input_deadline:
                self.station_expired_sequence = self.station_input_sequence
                self.station_input_deadline = None
                self.station_input_event = None
                self.station_input_mode = None
                expired = True
        if expired:
            button_log.info('TIMEOUT: ket thuc che do quet, tu ve nghi')
            self._display_message('TU DANG NGHI', 'NHAN NUT DE QUET')

    def consume_station_input(self):
        with self.station_input_lock:
            event = self.station_input_event
            self.station_input_event = None
            if event:
                button_log.info('%s DELIVERED: web da nhan sequence=%d', event['mode'].upper(), event['sequence'])
            return event or {'mode': 'idle', 'sequence': self.station_input_sequence}

    def station_cancel_guard(self, mode, expected_sequence=None):
        """Capture one physical-button mode generation for cancellable AI work."""
        with self.station_input_lock:
            if expected_sequence is not None and (self.station_input_mode != mode or
                    self.station_input_sequence != expected_sequence):
                return lambda: True
            sequence = (self.station_input_sequence
                        if self.station_input_mode == mode else None)
        if sequence is None:
            return lambda: False  # Preserve manual web workflows without a button.

        def cancelled():
            with self.station_input_lock:
                return (self.station_input_mode != mode
                        or self.station_input_sequence != sequence)
        return cancelled

    def require_station_button(self, mode, sequence):
        with self.station_input_lock:
            if self.station_input_mode != mode or self.station_input_sequence != sequence:
                raise ScanCancelled()

    def station_scan_expired(self, sequence):
        with self.station_input_lock:
            return self.station_expired_sequence == sequence

    def request_scan_mode(self, mode):
        """An on-screen button selects the same guarded automatic workflow."""
        if mode not in ('qr', 'face'):
            raise Problem('Chế độ quét không hợp lệ.', 422)
        if not self.lock.acquire(timeout=.7):
            raise Problem('Trạm đang xử lý. Chờ lượt hiện tại kết thúc.')
        try:
            if any(s['phase'] for s in self._slots()):
                raise Problem('Hoàn tất lượt giao nhận hiện tại trước khi quét tiếp.')
            with self.station_input_lock:
                self.station_input_sequence += 1
                self.station_input_mode = mode
                self.station_input_event = None
                self.station_input_deadline = time.monotonic() + self.settings.station_button_timeout_seconds
                result = {'mode':mode, 'sequence':self.station_input_sequence,
                          'timeoutSeconds':self.settings.station_button_timeout_seconds}
            self._display_message('CHE DO QUET QR' if mode == 'qr' else 'CHE DO QUET MAT',
                                  'DUA MA VAO CAM' if mode == 'qr' else 'NHIN VAO CAMERA')
            return result
        finally:
            self.lock.release()

    def _scan_succeeded(self, mode, line1, line2):
        with self.station_input_lock:
            if self.station_input_mode != mode:
                raise ScanCancelled()
            self.station_input_deadline = None
            self.station_input_event = None
            self.station_input_mode = None
        self._display_message(
            line1, line2, idle_after=self.settings.station_button_timeout_seconds)

    def qr_scan_succeeded(self):
        """End QR mode and retain its success message for the display timeout."""
        self._scan_succeeded('qr', 'QUET MA DON', 'THANH CONG')

    def sample_diagnostics(self):
        """One sequential sample per sensor; never overlap a transaction/motion."""
        if not self.lock.acquire(blocking=False):
            return
        self.diagnostics_sampling = True
        try:
            distances, errors = [], []
            for i in range(4):
                try:
                    distance = self.hardware.measure_live(i)
                    valid = distance is not None and math.isfinite(distance) and 2 <= distance < self.settings.sensor_max_cm
                    distances.append(distance if valid else None)
                    errors.append('' if valid else 'Không có ECHO hợp lệ; kiểm tra dây, nguồn và vật phản xạ.')
                except Exception:
                    distances.append(None)
                    errors.append('Lỗi đọc GPIO; kiểm tra pigpiod và kết nối cảm biến.')
                # Keep successive HC-SR04 triggers apart to reduce cross-talk.
                if self.settings.mode != 'demo':
                    self.monitor_stop.wait(0.06)
            clearance = None
            if self.settings.mode == 'hardware':
                try:
                    distance = self.hardware.measure_clearance()
                    valid = (distance is not None and math.isfinite(distance)
                             and 2 <= distance < self.settings.sensor_max_cm)
                    if not valid:
                        clearance = dict(distance=None, status='unknown',
                                         error='Chưa có 5 mẫu ổn định trong dung sai 2 cm.')
                    elif distance < self.settings.door1_clearance_min_cm:
                        clearance = dict(distance=distance, status='blocked',
                                         error=f'Có vật cản dưới {self.settings.door1_clearance_min_cm:g} cm; đóng cửa bị chặn.')
                    else:
                        clearance = dict(distance=distance, status='clear',
                                         error='Vùng cửa thông thoáng theo ngưỡng.')
                    clearance.update(
                        trig=self.settings.door1_clearance_trig_pin,
                        echo=self.settings.door1_clearance_echo_pin,
                        thresholdCm=self.settings.door1_clearance_min_cm)
                except Exception:
                    clearance = dict(
                        distance=None, status='unknown',
                        error='Lỗi đọc GPIO; kiểm tra pigpiod và kết nối cảm biến.',
                        trig=self.settings.door1_clearance_trig_pin,
                        echo=self.settings.door1_clearance_echo_pin,
                        thresholdCm=self.settings.door1_clearance_min_cm)
            with self.telemetry_lock:
                self.telemetry_distances, self.telemetry_errors = distances, errors
                self.door1_clearance_telemetry = clearance
                self.telemetry_at = time.monotonic()
        finally:
            self.diagnostics_sampling = False
            self.lock.release()

    def diagnostics(self):
        with self.telemetry_lock:
            distances, errors = list(self.telemetry_distances), list(self.telemetry_errors)
            clearance = (None if self.door1_clearance_telemetry is None
                         else dict(self.door1_clearance_telemetry))
            age = None if self.telemetry_at is None else round(time.monotonic() - self.telemetry_at, 1)
        busy = self.lock.locked() and not self.diagnostics_sampling
        # UI polling reads cached inventory, never four Firestore documents per second.
        slots = self.diagnostic_slots
        held = any(s['phase'] for s in slots)
        legacy_manual_allowed = (self.settings.mode == 'hardware' and not busy
                                 and not any(s['phase'] or s['code'] for s in slots))
        return dict(source='simulated' if self.settings.mode == 'demo' else 'gpio', mode=self.settings.mode,
                    stationButtons=getattr(self.hardware, 'button_status', lambda: None)(),
                    ageSeconds=age, stale=age is None or age > 3, busy=busy, held=held,
                    door1Clearance=clearance,
                    manualAllowed=legacy_manual_allowed,
                    adminManualAllowed=self.settings.admin_manual_control and not busy,
                    slots=[dict(**pins, distance=distances[i], error=errors[i],
                                code=self.diagnostic_slots[i].get('code'),
                                pending=self.diagnostic_slots[i].get('pending'),
                                phase=self.diagnostic_slots[i].get('phase'),
                                occupancy=self.occupancy(
                                    i, distances[i], self._expected_occupied(self.diagnostic_slots[i]),
                                    detect_occupied=self.diagnostic_slots[i]['phase'] == 'pickup'),
                                angle=self.hardware.angles[i],
                                doorCommand=self._door_command(self.hardware.angles[i]),
                                maintenanceOpen=i in self.maintenance_open,
                                referenceKnown=getattr(self.hardware, 'reference_known', lambda _: True)(i),
                                referenceVerified=getattr(self.hardware, 'reference_verified', lambda _: True)(i),
                                emptyCm=self.settings.empty_cm[i]) for i, pins in enumerate(self.settings.wiring)])

    def ready_for_update(self):
        """Accept a service restart only outside active cabinet operations."""
        if not self.lock.acquire(blocking=False):
            return False
        try:
            if self.maintenance_open or any(slot['phase'] for slot in self._slots()):
                return False
            if any(self._door_command(angle) in ('open_commanded', 'intermediate_commanded')
                   for angle in self.hardware.angles):
                return False
            with self.station_input_lock:
                return self.station_input_mode is None
        finally:
            self.lock.release()

    def _door_command(self, angle):
        """Describe the last commanded endpoint; this is not physical feedback."""
        if angle is None:
            return 'unknown'
        if math.isclose(angle, self.settings.open_angle, abs_tol=0.1):
            return 'open_commanded'
        if math.isclose(angle, self.settings.closed_angle, abs_tol=0.1):
            return 'closed_commanded'
        return 'intermediate_commanded'

    def open_empty_for_maintenance(self, slot, request_id, requester, operator):
        if not self.settings.admin_manual_control:
            raise Problem('Điều khiển bảo trì đang tắt.', 404)
        with self.lock:
            index = slot - 1
            slots = self._slots()
            if any(item['phase'] for item in slots) or slots[index]['code'] or index in self.maintenance_open:
                raise Problem('Chỉ mở bảo trì ngăn trống khi trạm không giao nhận.', 409)
            if self.occupancy(index, self.hardware.measure(index), False) != 'empty':
                raise Problem('Cảm biến chưa xác nhận ngăn trống.', 409)
            if not getattr(self.hardware, 'reference_known', lambda _: True)(index):
                raise Problem('Cần xác minh vị trí cửa tại tủ trước khi mở.', 409)
            self.store.record_admin_event(operator,
                f'Đã duyệt yêu cầu mở bảo trì ngăn {slot:02d} · yêu cầu {request_id} · người gửi {requester}')
            if self.maintenance_dir:
                self.maintenance_dir.mkdir(parents=True, exist_ok=True, mode=0o700)
                (self.maintenance_dir / str(index)).touch(mode=0o600, exist_ok=False)
            self.maintenance_open.add(index)
            try:
                self._actuate(request_id, index, 'open')
            except Exception as exc:
                raise Problem('Chưa xác định được kết quả lệnh mở. Kiểm tra cửa tại tủ.', 503) from exc
            return {'slot': slot, 'status': 'command_acknowledged',
                    'message': f'Đã gửi lệnh mở ngăn {slot:02d}. Kiểm tra cửa thực tế tại tủ.'}

    def admin_manual_move(self, slot, action, clearance_confirmed=False, observed_position=None):
        """Admin maintenance actuation; deliberately does not read/write the store."""
        if not self.settings.admin_manual_control:
            raise Problem('Điều khiển thủ công Admin đang tắt trong file cấu hình.', 404)
        if not self.lock.acquire(timeout=0.7):
            raise Problem('Controller đang bận. Chờ thao tác hiện tại hoàn tất rồi thử lại.')
        try:
            index = slot - 1
            if action == 'close':
                if index in self.maintenance_open and not clearance_confirmed:
                    raise Problem('Cần xác nhận vùng cửa trống trước khi đóng ngăn bảo trì.', 422)
                if index in self.maintenance_open and not self.hardware.reference_verified(index):
                    if observed_position not in ('open', 'closed'):
                        raise Problem('Cần xác nhận vị trí cửa ngăn bảo trì sau khi khởi động lại.', 422)
                    self.hardware.confirm_observed_reference(index, observed_position)
                self._display_message('RUT TAY KHOI CUA', 'DONG SAU KHI XA')
            try:
                (self.hardware.open if action == 'open' else self.hardware.close)(index)
            except Exception as exc:
                raise Problem('Lệnh servo lỗi. Kiểm tra controller, nguồn servo và dây signal.', 503) from exc
            angle = self.hardware.angles[index]
            if action == 'close' and index in self.maintenance_open:
                if self.maintenance_dir:
                    (self.maintenance_dir / str(index)).unlink(missing_ok=True)
                self.maintenance_open.discard(index)
            self._display_message(
                f'LENH {"MO" if action == "open" else "DONG"} {slot:02d}',
                'RUT TAY KHOI CUA' if action == 'open' else 'KIEM TRA CUA')
            return {
                'slot': slot,
                'action': action,
                'angle': angle,
                'doorCommand': self._door_command(angle),
                'databaseWritten': False,
                'message': (f'Đã gửi lệnh {"mở" if action == "open" else "đóng"} ngăn {slot:02d}. '
                            'Lệnh thủ công không cập nhật đơn hàng hoặc database.'),
            }
        finally:
            self.lock.release()

    def confirm_closed_reference(self, slot, physically_checked):
        if self.settings.mode == 'demo':
            raise Problem('Chỉ xác minh góc servo trên tủ thật.', 404)
        if not physically_checked:
            raise Problem('Cần kiểm tra trực tiếp cửa đang đóng và không có tay/vật cản.', 422)
        with self.lock:
            confirm = getattr(self.hardware, 'confirm_closed_reference', None)
            if confirm is None:
                raise Problem('Bộ điều khiển không hỗ trợ xác minh góc servo.', 503)
            confirm(slot - 1)
        return {'slot': slot, 'message': 'Đã ghi mốc đóng sau khi kiểm tra thực tế. Chưa gửi lệnh servo.'}

    def diagnostic_move(self, slot, action):
        if self.settings.mode != 'hardware':
            raise Problem('Điều khiển kiểm tra chỉ bật trong APP_MODE=hardware.', 404)
        if not self.lock.acquire(timeout=0.7):
            raise Problem('GPIO đang bận. Chờ hoàn tất thao tác rồi thử lại.')
        try:
            if any(s['phase'] or s['code'] for s in self._slots()):
                raise Problem('Đang có kiện hoặc lượt giao nhận. Hoàn tất gửi/nhận trước khi test servo riêng.')
            if action == 'open' and not getattr(self.hardware, 'reference_known', lambda _: True)(slot - 1):
                raise Problem('Chưa biết góc xuất phát. Xác minh cửa đang đóng trước khi mở.')
            if action == 'close':
                self._display_message('RUT TAY KHOI CUA', 'DONG SAU KHI XA')
            try:
                (self.hardware.open if action == 'open' else self.hardware.close)(slot - 1)
            except Exception as exc:
                raise Problem('Lệnh servo lỗi. Kiểm tra pigpiod, nguồn servo và dây signal.', 503) from exc
            self._display_message(
                f'LENH {"MO" if action == "open" else "DONG"} {slot:02d}',
                'RUT TAY KHOI CUA' if action == 'open' else 'KIEM TRA CUA')
            return dict(slot=slot, angle=self.hardware.angles[slot - 1], message=f'Đã gửi lệnh {"mở" if action == "open" else "đóng"} ngăn {slot:02d}. Quan sát cửa thực tế để xác nhận.')
        finally:
            self.lock.release()

    def _track(self, slot, close_attempt=1):
        record = dict(slot=slot['id'], code=slot['pending'], phase=slot['phase'], status='opened',
                      since=None, previous=None, elapsed=0, distance=None, message='',
                      close_attempt=close_attempt,
                      parcel_placed=False, clearance_distance_cm=None,
                      clearance_min_cm=None, clearance_max_cm=None)
        if self.settings.auto_close_active and slot['phase'] == 'pickup':
            record.update(opened_at=time.monotonic(), countdownSeconds=math.ceil(self.settings.auto_hold))
            self._display_message(f"DONG SAU {record['countdownSeconds']:02d} GIAY", 'LAY KIEN RA')
        self.operations[slot['ticketHash']] = record
        return record

    @staticmethod
    def _expected_occupied(slot):
        if slot['phase'] == 'pickup':
            return False
        return slot['phase'] == 'deposit' or bool(slot['code'])

    def occupancy(self, index, distance, expected_occupied=None, detect_occupied=False):
        if distance is None or not 2 <= distance < self.settings.sensor_max_cm - 1:
            return 'unknown'
        threshold = self.settings.parcel_presence_threshold_cm
        if threshold is not None:
            return 'occupied' if distance < threshold else 'empty'
        if self.settings.empty_distance_min_cm <= distance <= self.settings.empty_distance_max_cm:
            return 'empty'
        baseline = self.settings.empty_cm[index]
        occupied_limit = baseline - self.settings.drop_cm
        if detect_occupied and distance <= occupied_limit:
            return 'occupied'
        if expected_occupied is False:
            return 'unknown'
        if distance <= occupied_limit:
            return 'occupied'
        if (expected_occupied is None
                and abs(distance - baseline) <= self.settings.empty_tolerance):
            return 'empty'
        return 'unknown'

    def state(self, user):
        orders = self.store.orders(None if user['role'] == 'admin' else user['uid'])
        result = {'orders': orders, 'updatedAt': now()}
        if user['role'] == 'admin':
            # The monitor owns periodic GPIO reads. A dashboard request consumes the
            # cache so it cannot add four blocking HC-SR04 reads or contend with a move.
            slots = self._slots()
            with self.telemetry_lock:
                measurements = list(self.telemetry_distances)
            for slot in slots:
                i = slot['id']
                slot.update(distance=measurements[i], occupancy=self.occupancy(
                    i, measurements[i], self._expected_occupied(slot),
                    detect_occupied=slot['phase'] == 'pickup'),
                            angle=self.hardware.angles[i], emptyCm=self.settings.empty_cm[i])
            result.update(slots=slots, events=self.store.events())
        return result

    def dev_reset(self, actor, confirmation, physically_checked):
        if not self.settings.dev_reset_enabled:
            raise Problem('Reset DEV đang tắt.', 404)
        if confirmation != 'RESET' or not physically_checked:
            raise Problem('Phải nhập RESET và xác nhận cả bốn ngăn đã lấy hết hàng.', 422)
        if not self.lock.acquire(blocking=False):
            raise Problem('Tủ đang xử lý lệnh. Chờ lệnh kết thúc trước khi reset DEV.', 409)
        try:
            snapshots = self._slots()
            orders = {o['code']: o for o in self.store.orders()}
            codes = []
            for slot in snapshots:
                linked = {c for c in (slot.get('code'), slot.get('pending')) if c}
                if len(linked) > 1 or (slot.get('phase') and not linked):
                    raise Problem('Dữ liệu ngăn không nhất quán; không reset tự động.')
                for code in linked:
                    if code in codes or code not in orders or orders[code]['status'] not in ('deposit', 'pickup', 'stored'):
                        raise Problem('Dữ liệu đơn không nhất quán; không reset tự động.')
                    codes.append(code)
            for code in codes:
                self.store.dev_reset_order(code, orders[code]['updatedAt'], actor)
                for slot in snapshots:
                    if code in (slot.get('code'), slot.get('pending')):
                        self.operations.pop(slot.get('ticketHash'), None)
                self._slots()
            self.operations.clear()
            self._slots()
            with self.station_input_lock:
                self.station_input_event = None
                self.station_input_mode = None
                self.station_input_deadline = None
                self.station_input_sequence += 1
            self._display_message('RESET DEV XONG', 'TU DANG NGHI', idle_after=5)
            return {'message': f'Đã reset trạng thái {len(codes)} đơn/ngăn về Chờ giao. Không gửi lệnh servo.',
                    'resetCodes': codes, 'hardwareMoved': False}
        finally:
            self.lock.release()

    def start(self, code, phase):
        return self._start(code, phase)

    def start_pickup_all(self, code):
        """One face verification; independent durable tickets for every owned slot."""
        with self.lock:
            return self._pickup_all_locked(code)

    def _linked_pickup_orders(self, uid, slots):
        linked = {slot['code'] for slot in slots if slot['code']}
        return [order for order in self.store.orders(uid)
                if order['status'] == 'stored' and order['code'] in linked]

    def has_pickup(self, uid):
        with self.lock:
            return bool(self._linked_pickup_orders(uid, self._slots()))

    def start_pickup_for_account(self, uid):
        """Start the existing batch flow for a resident authenticated by the gateway."""
        with self.lock:
            slots = self._slots()
            if any(slot['phase'] for slot in slots):
                raise Problem('Hoàn tất lượt giao nhận hiện tại trước khi nhận tiếp.')
            orders = self._linked_pickup_orders(uid, slots)
            if not orders:
                raise Problem('Tài khoản này không có hàng đang chờ nhận.', 404)
            return self._pickup_all_locked(orders[0]['code'], pickup_uid=uid)

    def identify_and_pickup(self, sequence=None, on_frame=None):
        with self.lock:
            slots = self._slots()
            if any(s['phase'] for s in slots):
                raise Problem('Hoàn tất lượt giao nhận hiện tại trước khi quét tiếp.')
            linked = {s['code'] for s in slots if s['code']}
            orders = [o for o in self.store.orders() if o['status'] == 'stored' and o['code'] in linked]
            if not orders:
                raise Problem('Không có đơn hàng đang trong tủ để nhận.', 404)
            identify = getattr(self.faces, 'identify', None)
            if not callable(identify):
                raise Problem('Quét mặt tự động cần bộ nhận diện thật và mẫu mặt đã đăng ký.', 409)
            guard = self.station_cancel_guard('face', sequence)
            if guard():
                raise ScanCancelled()
            if on_frame is None:
                uid = identify({o['uid'] for o in orders}, cancelled=guard)
            else:
                uid = identify({o['uid'] for o in orders}, cancelled=guard, on_frame=on_frame)
            if guard():
                raise ScanCancelled()
            owned = [o for o in orders if o['uid'] == uid]
            if not owned:
                raise Problem('Người vừa quét không có đơn được phép nhận.', 403)
            return self._pickup_all_locked(owned[0]['code'], pickup_uid=uid, start_guard=guard)

    def start_scanned_deposit(self, code, guard):
        with self.lock:
            return self._start(code, 'deposit', lock_held=True, start_guard=guard, capture_open_error=True)

    def _pickup_all_locked(self, code, pickup_uid=None, start_guard=None):
        # Caller owns the business lock throughout identification/reservations.
        order = self.store.order(normalize(code))
        if not order:
            raise Problem('Không tìm thấy đơn đang chờ nhận.')
        uid = order['uid']
        candidates = self.store.orders(uid)
        if pickup_uid is not None and uid != pickup_uid:
            raise Problem('Người nhận đã thay đổi. Vui lòng quét lại.', 409)
        first = self._start(code, 'pickup', capture_open_error=True, lock_held=True,
                            expected_uid=uid, pickup_uid=pickup_uid, start_guard=start_guard)
        operations = [first]
        warnings = []
        if not first.get('openError'):
            for order in candidates:
                if order['code'] == first['code'] or order['status'] != 'stored':
                    continue
                try:
                    operation = self._start(order['code'], 'pickup', pickup_uid=uid,
                        allowed_tickets=tuple(self.digest(op['ticket']) for op in operations),
                        capture_open_error=True, lock_held=True)
                    operations.append(operation)
                    if operation.get('openError'):
                        warnings.append(operation['openError'])
                        break
                except Exception:
                    logging.getLogger(__name__).exception('Batch pickup stopped after partial opening')
                    warnings.append('Có ngăn chưa mở được. Hoàn tất các ngăn đã mở rồi liên hệ quản lý hoặc quét lại.')
                    break
        return dict(first, pickupQueue=operations[1:],
                    openedSlots=[op['slot'] + 1 for op in operations],
                    pickupWarnings=warnings)

    def _start(self, code, phase, *, pickup_uid=None, allowed_tickets=(), capture_open_error=False, lock_held=False, expected_uid=None, start_guard=None):
        code = normalize(code)
        # A diagnostic round is bounded (<0.5s); let user actions wait for it.
        if not lock_held and not self.lock.acquire(timeout=0.7):
            raise Problem('Trạm đang xử lý một yêu cầu khác. Vui lòng thử lại.')
        try:
            slots = self._slots()
            if any(s['phase'] and not (pickup_uid is not None and s['phase'] == 'pickup'
                       and s.get('ticketHash') in allowed_tickets) for s in slots):
                raise Problem('Có ngăn đang giao nhận hoặc cần đối soát. Hãy hoàn tất lượt hiện tại.')
            order = self.store.order(code)
            expected = 'waiting' if phase == 'deposit' else 'stored'
            if not order or order['status'] != expected:
                raise Problem('Mã chưa đăng ký hoặc chưa ở trạng thái phù hợp.')
            if expected_uid is not None and order['uid'] != expected_uid:
                raise Problem('Người nhận đã thay đổi. Vui lòng quét lại.', 409)
            if pickup_uid is not None and (phase != 'pickup' or order['uid'] != pickup_uid):
                raise Problem('Đơn không thuộc người vừa xác thực.', 403)
            distances = self.hardware.measure_all()
            button_face_mode = False
            if phase == 'pickup':
                eligible = [s for s in slots if s['code'] == code and not s['phase']
                            and self.occupancy(s['id'], distances[s['id']], True) == 'occupied']
                if not eligible:
                    self._display_message('KIEN KHONG KHOP', 'GOI QUAN LY')
                    raise Problem('Không tìm thấy ngăn khớp dữ liệu và cảm biến. Liên hệ quản lý.')
                try:
                    guard = self.station_cancel_guard('face')
                    if pickup_uid is not None:
                        pass  # UID came only from this service's verified batch.
                    elif getattr(self.faces, 'supports_cancel', False):
                        self.faces.verify(order['uid'], cancelled=guard)
                    else:
                        self.faces.verify(order['uid'])
                    if pickup_uid is None and guard():
                        raise ScanCancelled()
                    with self.station_input_lock:
                        button_face_mode = pickup_uid is None and self.station_input_mode == 'face'
                    if button_face_mode:
                        self._scan_succeeded('face', 'QUET KHUON MAT', 'THANH CONG')
                except ScanCancelled:
                    raise
                except Problem:
                    self._display_message('KHONG XAC MINH', 'KIEM TRA LAI')
                    raise
            else:
                eligible = [s for s in slots if not s['code'] and not s['phase'] and s['id'] not in self.maintenance_open
                            and self.occupancy(s['id'], distances[s['id']], False) == 'empty']
            if not eligible:
                self._display_message('KHONG CO NGAN', 'GOI QUAN LY')
                raise Problem('Không còn ngăn trống đủ điều kiện. Vui lòng liên hệ quản lý.')
            slot = eligible[0]['id']
            if button_face_mode:
                with self.station_input_lock:
                    if self.station_input_mode is not None:
                        raise ScanCancelled()
            if not getattr(self.hardware, 'reference_known', lambda _: True)(slot):
                self._display_message('CAN KIEM TRA', 'VI TRI CUA')
                raise Problem('Chưa biết góc xuất phát của servo. Quản lý cần xác minh cửa đang đóng tại tủ trước khi mở.')
            ticket = secrets.token_urlsafe(32)
            if start_guard is not None and start_guard():
                raise ScanCancelled()
            # Hash only is durable; the random capability is returned to this station.
            import hashlib
            if phase != 'pickup':
                self.store.reserve(code, slot, phase, hashlib.sha256(ticket.encode()).hexdigest())
            else:
                self.store.reserve(code, slot, phase, self.digest(ticket),
                                   pickup_uid=order['uid'], allowed_tickets=allowed_tickets)
            slots[slot].update(phase=phase, pending=code)
            # The button mode only ends early after a real transaction owns a slot.
            # Invalid codes and failed face checks retain the original 30s deadline.
            with self.station_input_lock:
                self.station_input_deadline = None
                self.station_input_event = None
                self.station_input_mode = None
            self._display_message(f'DANG MO NGAN {slot + 1:02d}',
                                  'DAT KIEN VAO TU' if phase == 'deposit' else 'LAY KIEN RA')
            try:
                self._actuate(self.digest(ticket) + ':open', slot, 'open')
            except Exception as exc:
                self._display_message('LOI GPIO', 'GOI QUAN LY')
                if capture_open_error:
                    message = 'Không xác nhận được lệnh mở. Kiểm tra cửa và liên hệ quản lý.'
                    record = self._track(dict(id=slot, pending=code, phase=phase, ticketHash=self.digest(ticket)))
                    record.update(status='error', message=message)
                    return dict(ticket=ticket, slot=slot, phase=phase, code=code, openError=message)
                raise Problem('Không xác nhận được lệnh mở. Ngăn đã được giữ để quản lý đối soát.', 503) from exc
            digest = self.digest(ticket)
            self._track(dict(id=slot, pending=code, phase=phase, ticketHash=digest))
            self._start_lcd_operation(digest, slot, phase)
            return {'ticket': ticket, 'slot': slot, 'phase': phase, 'code': code}
        finally:
            if not lock_held:
                self.lock.release()

    def finish(self, ticket, clearance_confirmed=False):
        digest = self.digest(ticket)
        with self.lock:
            receipt = self.store.receipt(digest)
            if receipt:
                return receipt
            slot = next((s for s in self._slots() if s.get('ticketHash') == digest and s['phase']), None)
            if not slot:
                raise Problem('Lượt giao nhận đã hoàn tất hoặc phiên không hợp lệ.', 404)
            verified = getattr(self.hardware, 'reference_verified', None)
            if self.settings.mode != 'demo' and digest not in self.operations and verified and not verified(slot['id']):
                raise Problem('Gateway đã khởi động lại; quản lý cần kiểm tra cửa và xác minh góc trước khi đóng.', 409)
            if self.settings.mode != 'demo' and not clearance_confirmed:
                raise Problem('Cần xác nhận tay và vật cản đã rời cửa trước khi gửi lệnh đóng.', 422)
            return self._finish_locked(slot, digest)

    def _finish_locked(self, slot, digest):
        i, phase = slot['id'], slot['phase']
        record = self.operations.get(digest) or self._track(slot)
        record.update(status='closing', message='Đang đóng cửa và kiểm tra kiện.')
        try:
            if self.settings.mode == 'hardware' and i == 0:
                self._require_door1_clearance()
            attempt = record.get('close_attempt', 1)
            request_id = digest + (':close' if attempt == 1 else f':close:{attempt}')
            self._actuate(request_id, i, 'close')
            if self.settings.mode == 'demo':
                self.hardware.simulate(i, phase == 'deposit')
            wanted = 'occupied' if phase == 'deposit' else 'empty'
            for _ in range(3):
                observed = self.occupancy(
                    i, self.hardware.measure(i), phase == 'deposit', detect_occupied=phase == 'pickup')
                if observed != wanted:
                    if phase == 'deposit' and observed == 'empty':
                        self._display_message('CHUA THAY KIEN', 'KIEM TRA NGAN')
                        message = ('Chưa phát hiện kiện hàng trong ngăn sau lệnh đóng. Lượt vẫn được giữ; '
                                   'hãy kiểm tra cửa trực tiếp, đặt kiện đúng ngăn rồi thử lại.')
                    elif phase == 'pickup' and observed == 'occupied':
                        self._display_message('KIEN VAN CON', 'MO LAI NGAN')
                        message = ('Cảm biến vẫn phát hiện kiện hàng trong ngăn sau lệnh đóng. '
                                   'Lượt vẫn được giữ; hãy kiểm tra ngăn rồi thử lại.')
                    else:
                        self._display_message('CAM BIEN LOI', 'GOI QUAN LY')
                        message = ('Cảm biến không xác định được trạng thái kiện hàng sau lệnh đóng. '
                                   'Lượt vẫn được giữ; hãy kiểm tra cảm biến và cửa.')
                    raise Problem(message)
                time.sleep(0.15)
            result = self.store.complete(i, digest)
            slot.update(code=slot['pending'] if phase == 'deposit' else None, phase=None, pending=None, ticketHash=None)
            record.update(status='completed', message=result['message'])
            self._display_message('DA NHAN KIEN' if phase == 'deposit' else 'DA LAY HANG',
                                  'KIEM TRA CUA', idle_after=10)
            # Completion receipts are durable; memory only needs active operations.
            self.operations.pop(digest, None)
            return result
        except Exception as exc:
            message = exc.message if isinstance(exc, Problem) else 'Lỗi GPIO, cảm biến hoặc database. Ngăn vẫn được giữ để đối soát.'
            record.update(status='error', message=message, since=None, elapsed=0)
            if isinstance(exc, Problem):
                raise
            self._display_message('LOI HE THONG', 'GOI QUAN LY')
            raise Problem(message, 503) from exc

    def _require_door1_clearance(self):
        measure = getattr(self.hardware, 'measure_clearance', None)
        distance = measure() if callable(measure) else None
        if (distance is None or not math.isfinite(distance)
                or not 2 <= distance < self.settings.sensor_max_cm):
            self._display_message('CAM BIEN CUA LOI', 'KHONG DONG CUA')
            raise Problem('Không xác minh được vùng cửa 1; cửa chưa được đóng.', 503)
        if distance < self.settings.door1_clearance_min_cm:
            self._display_message('CANH BAO VAT CAN', 'KHONG DONG CUA')
            raise Problem('Phát hiện vật cản gần cửa 1; hãy dọn vùng cửa rồi thử lại.', 409)

    def operation_status(self, ticket):
        digest = self.digest(ticket)
        with self.lock:
            receipt = self.store.receipt(digest)
            if receipt:
                return receipt
            slot = next((s for s in self._slots() if s.get('ticketHash') == digest and s['phase']), None)
            if not slot:
                raise Problem('Phiên giao nhận không còn hiệu lực. Liên hệ quản lý nếu kiện chưa được xử lý.', 404)
            record = self.operations.get(digest)
            # After a process restart, leave hardware held for manual confirmation.
            if record is None:
                return dict(slot=slot['id'], code=slot['pending'], phase=slot['phase'], status='held',
                            elapsed=0, distance=None, autoClose=False,
                            message='Gateway đã khởi động lại. Quản lý kiểm tra cửa và xác minh góc tại tủ trước khi tiếp tục hoặc đối soát.')
            remaining = max(0, math.ceil(record['close_at'] - time.monotonic())) if 'close_at' in record else None
            return {key: value for key, value in record.items()
                    if key not in ('since', 'previous', 'opened_at', 'close_at', 'clearance_distance_cm',
                                   'clearance_min_cm', 'clearance_max_cm')} | {
                'autoClose': self.settings.auto_close_active,
                'timedCloseRemainingSeconds': remaining,
                'holdSeconds': self.settings.auto_hold, 'distanceCm': self.settings.auto_distance,
                'clearDistanceCm': self.settings.auto_clear_distance,
                'stableToleranceCm': self.settings.auto_clear_stability,
                'clearanceDistanceCm': record['clearance_distance_cm'],
            }

    def tick_auto_close(self, clock=None):
        if not self.settings.auto_close_active or not self.lock.acquire(blocking=False):
            return
        try:
            for digest, record in list(self.operations.items()):
                if record['status'] != 'opened':
                    continue
                try:
                    distance = self.hardware.measure_live(record['slot'])
                    at = time.monotonic() if clock is None else clock
                    record['distance'] = distance
                    depositing = record['phase'] == 'deposit'
                    if not depositing:
                        record['countdownSeconds'] = max(0, math.ceil(record['opened_at'] + self.settings.auto_hold - at))
                        countdown = record['countdownSeconds']
                    if depositing and self.settings.parcel_presence_threshold_cm is None:
                        parcel_ready = distance is not None and 2 <= distance < self.settings.auto_distance
                    else:
                        wanted = 'occupied' if depositing else 'empty'
                        parcel_ready = self.occupancy(record['slot'], distance, depositing) == wanted
                    if not parcel_ready:
                        record.update(since=None, previous=None, elapsed=0, clearance_min_cm=None, clearance_max_cm=None)
                        if not depositing and countdown:
                            self._display_message(f'DONG SAU {countdown:02d} GIAY', 'LAY KIEN RA')
                        else:
                            self._display_message('CHO KIEN ON DINH', 'CHUA DEM NGUOC' if depositing else 'CHUA DONG CUA')
                        continue
                    clearance = record['clearance_distance_cm']
                    if (not record['parcel_placed'] or clearance is None or not math.isfinite(clearance)
                            or clearance < self.settings.auto_clear_distance):
                        record.update(since=None, previous=None, elapsed=0, clearance_min_cm=None, clearance_max_cm=None)
                        if not depositing and countdown:
                            self._display_message(f'DONG SAU {countdown:02d} GIAY', 'CHO VUNG CUA')
                        else:
                            self._display_message('CHO VUNG CUA', 'CHUA DEM NGUOC' if depositing else 'CHUA DONG CUA')
                        continue
                    if record['previous'] is not None and at - record['previous'] > 2:
                        record.update(since=None, clearance_min_cm=None, clearance_max_cm=None)
                    minimum = clearance if record['clearance_min_cm'] is None else min(record['clearance_min_cm'], clearance)
                    maximum = clearance if record['clearance_max_cm'] is None else max(record['clearance_max_cm'], clearance)
                    if record['since'] is not None and maximum - minimum > self.settings.auto_clear_stability:
                        record.update(since=None, clearance_min_cm=clearance, clearance_max_cm=clearance)
                    else:
                        record.update(clearance_min_cm=minimum, clearance_max_cm=maximum)
                    if record['since'] is None:
                        record['since'] = at
                    record.update(previous=at, elapsed=round(at - record['since'], 1))
                    remaining = max(0, math.ceil(self.settings.auto_hold - record['elapsed']))
                    if not depositing:
                        remaining = countdown
                    self._display_message(f'DONG SAU {remaining:02d} GIAY',
                        'DA DAT KIEN' if record['phase'] == 'deposit' else 'DA LAY KIEN')
                    if (depositing and at - record['since'] >= self.settings.auto_hold) or (not depositing and remaining == 0):
                        slot = self._slots()[record['slot']]
                        if slot.get('ticketHash') != digest or slot['phase'] != record['phase']:
                            record.update(status='error', message='Dữ liệu ngăn đã thay đổi; cần đối soát.')
                            continue
                        self._finish_locked(slot, digest)
                except Exception as exc:
                    record.update(status='error', since=None, elapsed=0,
                                  message=exc.message if isinstance(exc, Problem) else 'Tự đóng gặp lỗi; ngăn vẫn được giữ. Kiểm tra rồi đóng tay hoặc liên hệ quản lý.')
                    logging.getLogger(__name__).exception('Tự đóng ngăn thất bại')
        finally:
            self.lock.release()

    def demo_parcel(self, ticket):
        if self.settings.mode != 'demo':
            raise Problem('Không tìm thấy đường dẫn.', 404)
        digest = self.digest(ticket)
        with self.lock:
            record = self.operations.get(digest)
            if not record or record['status'] != 'opened':
                raise Problem('Không có lượt giao nhận đang mở.', 409)
            if record['parcel_placed']:
                raise Problem('Kiện hàng đã được mô phỏng trong lượt này.', 409)
            depositing = record['phase'] == 'deposit'
            demo_distance = (min(5, self.settings.auto_distance / 2)
                             if depositing and self.settings.parcel_presence_threshold_cm is None else None)
            self.hardware.simulate(record['slot'], depositing, distance=demo_distance)
            record.update(parcel_placed=True, clearance_distance_cm=20.0)
            message = ('Đã mô phỏng đặt kiện. Bắt đầu đếm khi vùng cửa ổn định.' if depositing
                       else 'Đã mô phỏng lấy kiện. Cửa sẽ đóng khi bộ đếm từ lúc mở về 0.')
            return {'message': message,
                    'clearanceDistanceCm': record['clearance_distance_cm']}

    def demo_clearance(self, ticket, blocked):
        if self.settings.mode != 'demo':
            raise Problem('Không tìm thấy đường dẫn.', 404)
        digest = self.digest(ticket)
        with self.lock:
            record = self.operations.get(digest)
            if not record or record['status'] != 'opened' or not record['parcel_placed']:
                raise Problem('Hãy mô phỏng đặt kiện trước khi thử cảm biến vùng cửa.', 409)
            distance = 8.0 if blocked else 20.0
            record['clearance_distance_cm'] = distance
            if blocked:
                record.update(since=None, previous=None, elapsed=0, clearance_min_cm=None, clearance_max_cm=None)
            if record['phase'] == 'pickup':
                return {'clearanceDistanceCm': distance,
                        'message': 'Đã mô phỏng vật cản. Cửa giữ mở.' if blocked
                        else 'Vùng cửa mô phỏng đã thông thoáng.'}
            return {'clearanceDistanceCm': distance,
                    'message': 'Đã mô phỏng vật cản ở 8 cm; bộ đếm được đặt lại.' if blocked
                    else 'Đã mô phỏng vùng cửa thông thoáng ở 20 cm; bộ đếm sẽ bắt đầu lại.'}

    def reopen(self, ticket):
        import hashlib
        digest = hashlib.sha256(ticket.encode()).hexdigest()
        with self.lock:
            slot = next((s for s in self._slots() if s.get('ticketHash') == digest and s['phase']), None)
            if not slot:
                raise Problem('Lượt giao nhận không còn hiệu lực.', 404)
            verified = getattr(self.hardware, 'reference_verified', None)
            if self.settings.mode != 'demo' and digest not in self.operations and verified and not verified(slot['id']):
                raise Problem('Gateway đã khởi động lại; quản lý cần kiểm tra cửa và xác minh góc trước khi mở lại.', 409)
            if not getattr(self.hardware, 'reference_known', lambda _: True)(slot['id']):
                raise Problem('Chưa biết góc xuất phát của servo; quản lý cần kiểm tra ngăn trước khi mở lại.')
            record = self.operations.get(digest)
            if record and record['status'] != 'error':
                raise Problem('Ngăn đã được mở lại. Hãy lấy hoặc đặt kiện rồi bấm Hoàn tất & đóng cửa.')
            next_attempt = (record.get('close_attempt', 1) if record else 1) + 1
            try:
                self._actuate(f'{digest}:reopen:{next_attempt}', slot['id'], 'open')
            except Exception as exc:
                self._display_message('LOI GPIO', 'GOI QUAN LY')
                raise Problem('Không xác nhận được lệnh mở lại. Vui lòng liên hệ quản lý.', 503) from exc
            self._track(slot, close_attempt=next_attempt)
            self._start_lcd_operation(digest, slot['id'], slot['phase'])
            return {'slot': slot['id'], 'message': 'Đã gửi lệnh mở lại ngăn. Lần đóng tiếp theo đã sẵn sàng.'}

    def admin_reconcile(self, code, outcome, version, actor, reason, physically_checked):
        """Resolve a held transaction without issuing any hardware command."""
        code = normalize(code)
        with self.lock:
            slot = next((s for s in self._slots() if code in (s.get('code'), s.get('pending'))), None)
            digest = slot.get('ticketHash') if slot else None
            order = self.store.admin_reconcile(
                code, outcome, version, actor, reason, physically_checked
            )
            if digest:
                self.operations.pop(digest, None)
            self._slots()
            return order

    def admin_recover_empty(self, slot_number, expected_code, version, actor, reason,
                            physically_checked, clearance_confirmed, request_id,
                            observed_position=None):
        """Local, supervised recovery; GPIO ACK does not prove a locked door."""
        reason = reason.strip()
        if not physically_checked or not clearance_confirmed:
            raise Problem('Phải xác nhận ngăn đã lấy hết hàng và vùng cửa không có tay/vật cản.', 422)
        if len(reason) < 5:
            raise Problem('Cần ghi lý do xử lý cụ thể.', 422)
        index = slot_number - 1
        with self.lock:
            if index in self.maintenance_open:
                raise Problem('Ngăn đang bảo trì. Dùng chức năng đóng bảo trì tại tủ.', 409)
            slot = self._slots()[index]
            if (slot.get('phase') == 'deposit' and slot.get('code') or
                slot.get('phase') == 'pickup' and slot.get('code') != slot.get('pending') or
                bool(slot.get('phase')) != bool(slot.get('pending')) or
                not slot.get('phase') and slot.get('ticketHash')):
                raise Problem('Dữ liệu ngăn không nhất quán. Giữ nguyên để kiểm tra.')
            code = slot.get('pending') or slot.get('code')
            if (code or '') != expected_code:
                raise Problem('Liên kết ngăn đã thay đổi. Tải lại trước khi xử lý.')
            order = self.store.order(code) if code else None
            if code and (not order or order.get('updatedAt') != version):
                raise Problem('Phiên bản đơn đã thay đổi. Tải lại trước khi xử lý.')
            if code and order.get('status') not in ('deposit', 'pickup', 'stored'):
                raise Problem('Trạng thái đơn không phù hợp để phục hồi ngăn.')
            if self.settings.mode != 'demo':
                if observed_position is not None:
                    confirm = getattr(self.hardware, 'confirm_observed_reference', None)
                    if confirm is None:
                        raise Problem('Bộ điều khiển không hỗ trợ ghi nhận vị trí cửa.', 503)
                    confirm(index, observed_position)
                elif not getattr(self.hardware, 'reference_verified', lambda _: False)(index):
                    raise Problem('Chọn vị trí cửa thực tế: đang mở 0° hoặc đã đóng 140°.', 422)
            try:
                self._actuate(request_id, index, 'close')
            except Problem:
                raise
            except Exception as exc:
                raise Problem('Không xác nhận được lệnh đóng. Giữ nguyên dữ liệu, kiểm tra cửa thực tế.', 503) from exc
            if code:
                outcome = 'waiting' if order['status'] == 'deposit' else 'empty'
                result = self.store.admin_reconcile(code, outcome, version, actor, reason, True,
                                                    allow_stored=True, review_on_empty=True)
                digest = slot.get('ticketHash')
                if digest:
                    self.operations.pop(digest, None)
            else:
                self.store.admin_record_close(index, actor, reason)
                result = None
            if self.settings.mode == 'demo':
                self.hardware.simulate(index, False)
            self._slots()
            return dict(slot=slot_number, order=result,
                        message='Đã gửi lệnh đóng và đối soát ngăn trống. Kiểm tra cửa thực tế; chưa xác nhận khóa.')
