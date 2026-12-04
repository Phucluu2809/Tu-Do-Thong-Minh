"""Envelope protection and bounded retention for persisted application records."""
import json
import logging
import os
import threading
from datetime import datetime, timedelta, timezone

from cryptography.fernet import Fernet


class DataProtection:
    FACE_PREFIX = b'LOCKERHUB-FACE-1\n'

    def __init__(self, key, event_days=90, face_days=365):
        if not 1 <= event_days <= 3650 or not 1 <= face_days <= 3650:
            raise ValueError('Thời hạn lưu phải trong khoảng 1–3650 ngày.')
        self.cipher = Fernet(key)
        self.event_days = event_days
        self.face_days = face_days

    @classmethod
    def from_env(cls):
        key = os.getenv('LOCKERHUB_DATA_KEY', '').strip()
        if not key:
            return None
        try:
            return cls(key, int(os.getenv('LOCKERHUB_EVENT_RETENTION_DAYS', '90')),
                       int(os.getenv('LOCKERHUB_FACE_RETENTION_DAYS', '365')))
        except (ValueError, TypeError):
            raise RuntimeError('Cấu hình mã hóa hoặc thời hạn lưu dữ liệu không hợp lệ.') from None

    def wrap(self, data, at):
        payload = json.dumps(data, ensure_ascii=False, separators=(',', ':')).encode()
        return {'at': at, 'sealed': self.cipher.encrypt(payload).decode('ascii')}

    def unwrap(self, record):
        if 'sealed' not in record:
            return record
        return json.loads(self.cipher.decrypt(record['sealed'].encode())) | {'at': record['at']}

    def encrypt_face(self, data):
        return self.FACE_PREFIX + self.cipher.encrypt(data)

    def decrypt_face(self, data):
        if not data.startswith(self.FACE_PREFIX):
            return data
        return self.cipher.decrypt(data[len(self.FACE_PREFIX):])

    def event_cutoff(self):
        return datetime.now(timezone.utc) - timedelta(days=self.event_days)


class RetentionWorker:
    def __init__(self, store, faces, protection, face_lock, interval=1800):
        self.store = store
        self.faces = faces
        self.protection = protection
        self.face_lock = face_lock
        self.interval = interval
        self.stopping = threading.Event()
        self.thread = threading.Thread(target=self.run, daemon=True, name='lockerhub-retention')

    def run(self):
        while not self.stopping.wait(self.interval):
            if self.protection and hasattr(self.store, 'prune_events'):
                try:
                    self.store.prune_events(self.protection.event_cutoff())
                except Exception:
                    logging.getLogger(__name__).exception('Không thể dọn nhật ký theo hạn lưu.')
            try:
                with self.face_lock:
                    self.faces.prune_expired()
            except Exception:
                logging.getLogger(__name__).exception('Không thể dọn mẫu mặt hết hạn.')

    def start(self):
        self.thread.start()

    def stop(self):
        self.stopping.set()
        self.thread.join(timeout=5)
