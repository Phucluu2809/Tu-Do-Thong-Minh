"""Expiring station credentials and the local approval queue for remote requests."""
import hashlib
import secrets
import threading
import time
from datetime import datetime, timezone

from .domain import Problem


class StationAccess:
    OTP_SECONDS = 180
    REQUEST_SECONDS = 120
    HEARTBEAT_SECONDS = 75
    CAPACITY = 128

    def __init__(self, clock=time.monotonic):
        self.clock = clock
        self.lock = threading.Lock()
        self.codes = {}
        self.requests = {}
        self.last_heartbeat = None
        self.heartbeat_at = None
        self.last_cloud_attempt = None

    def _expire_codes(self):
        now = self.clock()
        self.codes = {digest: entry for digest, entry in self.codes.items() if entry[1] > now}

    @staticmethod
    def _digest(code):
        return hashlib.sha256(code.encode()).digest()

    def issue_code(self, uid):
        with self.lock:
            self._expire_codes()
            if len(self.codes) >= self.CAPACITY:
                raise Problem('Trạm đang có nhiều mã đang chờ. Vui lòng thử lại sau.', 429)
            self.codes = {digest: (None, entry[1]) if entry[0] == uid else entry
                          for digest, entry in self.codes.items()}
            while True:
                code = f'{secrets.randbelow(10**8):08d}'
                digest = self._digest(code)
                if digest not in self.codes:
                    self.codes[digest] = (uid, self.clock() + self.OTP_SECONDS)
                    return {'code': code, 'expiresIn': self.OTP_SECONDS}

    def consume_code(self, code):
        with self.lock:
            self._expire_codes()
            digest = self._digest(code)
            entry = self.codes.get(digest)
            if entry is None or entry[0] is None:
                raise Problem('Mã nhận hàng sai, hết hạn hoặc đã dùng.', 403)
            self.codes[digest] = (None, entry[1])
            return entry[0]

    def _prune_requests(self):
        now = self.clock()
        for entry in self.requests.values():
            if entry['status'] == 'pending' and now >= entry['deadline']:
                entry['status'] = 'expired'
        self.requests = {key: entry for key, entry in self.requests.items()
                         if entry['status'] == 'processing' or now < entry['deadline'] + 300}

    def create_request(self, slot, actor):
        with self.lock:
            self._prune_requests()
            if any(entry['slot'] == slot and entry['status'] in ('pending', 'processing')
                   for entry in self.requests.values()):
                raise Problem('Ngăn này đã có yêu cầu đang chờ xử lý.', 409)
            if len(self.requests) >= self.CAPACITY:
                raise Problem('Hàng đợi yêu cầu đang đầy.', 429)
            key = secrets.token_hex(16)
            entry = {'id': key, 'slot': slot, 'actor': actor, 'status': 'pending',
                     'deadline': self.clock() + self.REQUEST_SECONDS}
            self.requests[key] = entry
            return self._public(entry)

    def _public(self, entry):
        return {'id': entry['id'], 'slot': entry['slot'], 'status': entry['status'],
                'expiresIn': max(0, int(entry['deadline'] - self.clock()))}

    def list_requests(self):
        with self.lock:
            self._prune_requests()
            return [self._public(entry) for entry in reversed(list(self.requests.values()))]

    def claim_request(self, key):
        with self.lock:
            self._prune_requests()
            entry = self.requests.get(key)
            if entry is None or entry['status'] != 'pending':
                raise Problem('Yêu cầu mở ngăn đã hết hạn hoặc đã xử lý.', 409)
            entry['status'] = 'processing'
            return entry['slot'], entry['actor']

    def finish_request(self, key, status):
        with self.lock:
            self.requests[key]['status'] = status

    def record_heartbeat(self):
        with self.lock:
            self.last_heartbeat = self.clock()
            self.heartbeat_at = datetime.now(timezone.utc).isoformat()

    def allow_cloud_heartbeat(self):
        with self.lock:
            at = self.clock()
            if self.last_cloud_attempt is not None and at - self.last_cloud_attempt < 15:
                return False
            self.last_cloud_attempt = at
            return True

    def connection(self, enabled):
        with self.lock:
            age = None if self.last_heartbeat is None else self.clock() - self.last_heartbeat
            return {'status': ('disabled' if not enabled else 'waiting' if age is None
                               else 'online' if age <= self.HEARTBEAT_SECONDS else 'offline'),
                    'ageSeconds': None if age is None else int(age), 'receivedAt': self.heartbeat_at}


def publish_cloud_heartbeat(locker):
    from firebase_admin import firestore

    firestore.client().collection('lockers').document(locker).collection('telemetry').document(
        'heartbeat').set({'receivedAt': firestore.SERVER_TIMESTAMP, 'timeoutSeconds': StationAccess.HEARTBEAT_SECONDS})
