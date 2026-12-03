"""SQLite station state and transactional outbox.

The existing Store contract is kept while the gateway API is migrated.
Every connection enables WAL, foreign keys and a bounded busy timeout.
"""

import copy
import json
import os
import sqlite3
import stat
import threading
import uuid
from contextlib import closing, contextmanager
from pathlib import Path

from gateway.domain import Problem, now
from gateway.store import Store, empty_slot


class SQLiteStore(Store):
    def __init__(self, path, *, mode='test', locker='test', initial_orders=None, initial_slots=None,
                 initial_events=None, protection=None):
        self.path = Path(path)
        self.protection = protection
        self.path.parent.mkdir(parents=True, exist_ok=True)
        existed = self.path.exists()
        if not existed:
            fd = os.open(self.path, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
            os.close(fd)
        elif mode == 'production' and stat.S_IMODE(self.path.stat().st_mode) & 0o077:
            raise RuntimeError('SQLite production phải có quyền file 0600.')
        if existed:
            try:
                with closing(sqlite3.connect(self.path.resolve().as_uri() + '?mode=ro', uri=True)) as check:
                    identity = check.execute('SELECT mode,locker FROM station_metadata').fetchone()
            except sqlite3.DatabaseError as exc:
                raise RuntimeError('SQLite thiếu metadata trạm hoặc dữ liệu không hợp lệ.') from exc
            if identity != (mode, locker):
                raise RuntimeError('SQLite thuộc mode/trạm khác; từ chối dùng chung dữ liệu.')
        self._lock = threading.RLock()
        with self._connect() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS schema_version (version INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS station_metadata (mode TEXT NOT NULL, locker TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS orders (code TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS slots (id INTEGER PRIMARY KEY CHECK(id BETWEEN 0 AND 3), data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS events (id TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS receipts (digest TEXT PRIMARY KEY, data TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS hardware_commands (
                    id TEXT PRIMARY KEY, request_id TEXT NOT NULL UNIQUE,
                    slot INTEGER NOT NULL CHECK(slot BETWEEN 0 AND 3),
                    operation TEXT NOT NULL CHECK(operation IN ('open','close')),
                    state TEXT NOT NULL CHECK(state IN ('pending','ack','fault')),
                    created_at TEXT NOT NULL, ack_at TEXT);
                CREATE TABLE IF NOT EXISTS sync_outbox (
                    id TEXT PRIMARY KEY, aggregate_type TEXT NOT NULL,
                    aggregate_id TEXT NOT NULL, event_type TEXT NOT NULL,
                    payload_json TEXT NOT NULL, state TEXT NOT NULL DEFAULT 'pending',
                    attempts INTEGER NOT NULL DEFAULT 0, next_retry_at REAL NOT NULL DEFAULT 0);
                CREATE INDEX IF NOT EXISTS outbox_due ON sync_outbox(state, next_retry_at);
            ''')
            db.execute('BEGIN IMMEDIATE')
            version = db.execute('SELECT version FROM schema_version').fetchone()
            if version is None:
                db.execute('INSERT INTO schema_version VALUES (1)')
            elif version[0] != 1:
                raise RuntimeError('SQLite schema version không được hỗ trợ.')
            identity = db.execute('SELECT mode,locker FROM station_metadata').fetchone()
            if identity is None:
                db.execute('INSERT INTO station_metadata VALUES (?,?)', (mode, locker))
            elif identity != (mode, locker):
                raise RuntimeError('SQLite thuộc mode/trạm khác; từ chối dùng chung dữ liệu.')
            count = db.execute('SELECT COUNT(*) FROM slots').fetchone()[0]
            if count == 0:
                slots = initial_slots if initial_slots is not None else [empty_slot(i) for i in range(4)]
                if len(slots) != 4 or sorted(s['id'] for s in slots) != list(range(4)):
                    raise ValueError('Cần đúng 4 ngăn có ID 0–3.')
                self._validate(initial_orders or {}, slots)
                for slot in slots:
                    db.execute('INSERT INTO slots VALUES (?, ?)', (slot['id'], self._json(slot)))
                for code, order in (initial_orders or {}).items():
                    db.execute('INSERT INTO orders VALUES (?, ?)', (code, self._json(order)))
                for event in reversed(initial_events or []):
                    db.execute('INSERT INTO events VALUES (?,?)', (uuid.uuid4().hex, self._event_json(event)))
            elif count != 4 or initial_orders is not None or initial_slots is not None or initial_events is not None:
                raise RuntimeError('SQLite đã có dữ liệu; không được nạp snapshot chồng lên dữ liệu cũ.')
            db.commit()

    @contextmanager
    def _connect(self):
        db = sqlite3.connect(self.path, timeout=5, isolation_level=None)
        try:
            db.execute('PRAGMA journal_mode=WAL')
            db.execute('PRAGMA foreign_keys=ON')
            db.execute('PRAGMA busy_timeout=5000')
            if self.protection:
                db.execute('PRAGMA secure_delete=ON')
            yield db
        finally:
            db.close()

    @staticmethod
    def _json(value):
        return json.dumps(value, ensure_ascii=False, separators=(',', ':'), sort_keys=True)

    def _event_json(self, event):
        return self._json(self.protection.wrap(event, event['at']) if self.protection else event)

    def _outbox_json(self, payload, at):
        return self._json(self.protection.wrap(payload, at) if self.protection else payload)

    @staticmethod
    def _validate(orders, slots):
        assigned = []
        for slot in slots:
            code, pending, phase = slot.get('code'), slot.get('pending'), slot.get('phase')
            if phase not in (None, 'deposit', 'pickup') or (phase is None) != (pending is None):
                raise Problem('Trạng thái ngăn không nhất quán.')
            if pending and (slot.get('ticketHash') is None or orders.get(pending, {}).get('status') != phase):
                raise Problem('Phiên giữ ngăn thiếu đơn hoặc ticket.')
            if code and orders.get(code, {}).get('status') not in ('stored', 'pickup'):
                raise Problem('Đơn đang chiếm ngăn không hợp lệ.')
            if phase == 'deposit' and code or phase == 'pickup' and code != pending:
                raise Problem('Ngăn đang xử lý có liên kết đơn không hợp lệ.')
            assigned.extend({value for value in (code, pending) if value})
        if len(assigned) != len(set(assigned)):
            raise Problem('Một đơn bị liên kết với nhiều ngăn.')
        for code, order in orders.items():
            if order['code'] != code:
                raise Problem('Mã đơn không nhất quán.')
            if order['status'] in ('stored', 'deposit', 'pickup') and code not in assigned:
                raise Problem('Đơn đang hoạt động nhưng không liên kết ngăn.')

    def _change(self, code, fn, receipt=None, actor=None):
        with self._lock, self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            orders = {row[0]: json.loads(row[1]) for row in db.execute('SELECT code,data FROM orders')}
            slots = [json.loads(row[0]) for row in db.execute('SELECT data FROM slots ORDER BY id')]
            previous = copy.deepcopy(orders.get(code))
            order, message = fn(copy.deepcopy(previous), slots)
            if order is None:
                orders.pop(code, None)
            else:
                orders[code] = order
            self._validate(orders, slots)
            if order is None:
                db.execute('DELETE FROM orders WHERE code=?', (code,))
            else:
                db.execute('INSERT INTO orders(code,data) VALUES (?,?) ON CONFLICT(code) DO UPDATE SET data=excluded.data',
                           (code, self._json(order)))
            for slot in slots:
                db.execute('UPDATE slots SET data=? WHERE id=?', (self._json(slot), slot['id']))
            event_id = uuid.uuid4().hex
            event = dict(uid=(order or previous)['uid'], text=message, at=now())
            if actor:
                event['actorUid'] = actor
            db.execute('INSERT INTO events VALUES (?,?)', (event_id, self._event_json(event)))
            payload = dict(order=order, slots=[{k: v for k, v in s.items() if k != 'ticketHash'} for s in slots], event=event)
            db.execute('INSERT INTO sync_outbox(id,aggregate_type,aggregate_id,event_type,payload_json) VALUES (?,?,?,?,?)',
                       (event_id, 'order', event_id if self.protection else code, 'state_changed',
                        self._outbox_json(payload, event['at'])))
            if receipt:
                db.execute('INSERT INTO receipts VALUES (?,?)', (receipt[0], self._json(receipt[1])))
            db.commit()

    def _read(self, query, args=()):
        with self._lock, self._connect() as db:
            return db.execute(query, args).fetchall()

    def receipt(self, digest):
        rows = self._read('SELECT data FROM receipts WHERE digest=?', (digest,))
        return json.loads(rows[0][0]) if rows else None

    def order(self, code):
        rows = self._read('SELECT data FROM orders WHERE code=?', (code,))
        return json.loads(rows[0][0]) if rows else None

    def orders(self, uid=None):
        orders = [json.loads(row[0]) for row in self._read('SELECT data FROM orders')]
        return sorted((o for o in orders if uid is None or o['uid'] == uid),
                      key=lambda o: o['createdAt'], reverse=True)

    def slots(self):
        slots = [json.loads(row[0]) for row in self._read('SELECT data FROM slots ORDER BY id')]
        for slot in slots:
            rows = self._read('SELECT operation,state FROM hardware_commands WHERE slot=? ORDER BY rowid DESC LIMIT 1',
                              (slot['id'],))
            if not rows:
                observation = 'UNKNOWN'
            else:
                operation, state = rows[0]
                observation = ('FAULT' if state == 'fault' else
                               'OPENING' if operation == 'open' and state == 'pending' else
                               'OPEN_COMMAND_ACK' if operation == 'open' else
                               'CLOSING' if state == 'pending' else 'CLOSED_UNVERIFIED')
            slot['doorObservation'] = observation
        return slots

    def events(self):
        if not self.protection:
            return [json.loads(row[0]) for row in self._read('SELECT data FROM events ORDER BY rowid DESC LIMIT 100')]
        rows = self._read("SELECT data FROM events WHERE julianday(json_extract(data,'$.at')) >= julianday(?) ORDER BY rowid DESC LIMIT 100",
                          (self.protection.event_cutoff().isoformat(),))
        return [self.protection.unwrap(json.loads(row[0])) for row in rows]

    def prune_events(self, cutoff):
        at = cutoff.isoformat()
        with self._lock, self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("DELETE FROM events WHERE julianday(json_extract(data,'$.at')) < julianday(?)", (at,))
            db.execute("""DELETE FROM sync_outbox WHERE state='synced'
                AND julianday(coalesce(json_extract(payload_json,'$.at'), json_extract(payload_json,'$.event.at'))) < julianday(?)""", (at,))
            db.commit()

    def record_command(self, request_id, slot, operation):
        """Return False for a replay; a pending command may have reached hardware."""
        with self._lock, self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT id FROM hardware_commands WHERE request_id=?', (request_id,)).fetchone():
                return False
            db.execute('INSERT INTO hardware_commands VALUES (?,?,?,?,?,?,?)',
                       (uuid.uuid4().hex, request_id, slot, operation, 'pending', now(), None))
            db.commit()
            return True

    def ack_command(self, request_id, fault=False):
        with self._lock, self._connect() as db:
            db.execute('UPDATE hardware_commands SET state=?,ack_at=? WHERE request_id=?',
                       ('fault' if fault else 'ack', now(), request_id))

    def admin_record_close(self, slot, actor, reason):
        event = dict(uid=actor, actorUid=actor, at=now(),
                     text=f'ADMIN {actor}: gửi lệnh đóng ngăn {slot + 1:02d} · đã kiểm tra trống · {reason}')
        self._store_admin_event(event, 'admin_close', slot)

    def record_admin_event(self, actor, text):
        self._store_admin_event(dict(uid=actor, actorUid=actor, at=now(), text=text), 'admin_action')

    def _store_admin_event(self, event, event_type, slot=None):
        event_id = uuid.uuid4().hex
        with self._lock, self._connect() as db:
            db.execute('BEGIN IMMEDIATE')
            db.execute('INSERT INTO events VALUES (?,?)', (event_id, self._event_json(event)))
            db.execute('INSERT INTO sync_outbox(id,aggregate_type,aggregate_id,event_type,payload_json) VALUES (?,?,?,?,?)',
                       (event_id, 'locker', str(slot), event_type,
                        self._outbox_json(dict(event=event, slot=slot), event['at'])))
            db.commit()

    def due_outbox(self, at, limit=50):
        rows = self._read("SELECT id,payload_json,attempts FROM sync_outbox WHERE state='pending' AND next_retry_at<=? ORDER BY rowid LIMIT ?", (at, limit))
        return [(id, json.loads(payload), attempts) for id, payload, attempts in rows]

    def mark_synced(self, event_id):
        with self._lock, self._connect() as db:
            db.execute("UPDATE sync_outbox SET state='synced' WHERE id=?", (event_id,))

    def mark_retry(self, event_id, attempts, at):
        with self._lock, self._connect() as db:
            db.execute("UPDATE sync_outbox SET attempts=?,next_retry_at=? WHERE id=?", (attempts, at, event_id))

    def outbox_pending(self):
        return self._read("SELECT COUNT(*) FROM sync_outbox WHERE state='pending'")[0][0]
