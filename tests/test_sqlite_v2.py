import sqlite3
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from backend.app.repositories.sqlite import SQLiteStore
from backend.app.sync.outbox import OutboxWorker
from gateway.domain import LockerService, Problem
from gateway.faces import DemoFaces
from gateway.hardware import SimulatedHardware
from gateway.settings import Settings
from gateway.server import create_app
from gateway.store import MemoryStore


def station(tmp_path):
    source = MemoryStore()
    orders = {order['code']: order for order in source.orders()}
    path = tmp_path / 'station.sqlite3'
    store = SQLiteStore(path, initial_orders=orders, initial_slots=source.slots())
    settings = Settings(mode='demo', auto_close=False)
    hardware = SimulatedHardware(settings, store.slots())
    return path, store, LockerService(store, hardware, DemoFaces(), settings)


def test_sqlite_restart_preserves_reservation_receipt_and_outbox(tmp_path):
    path, store, service = station(tmp_path)
    operation = service.start('VN1001', 'deposit')
    assert store.order('VN1001')['status'] == 'deposit'
    restarted = SQLiteStore(path)
    assert restarted.order('VN1001')['status'] == 'deposit'
    assert restarted.slots()[operation['slot']]['pending'] == 'VN1001'
    assert restarted.slots()[operation['slot']]['doorObservation'] == 'OPEN_COMMAND_ACK'
    result = service.finish(operation['ticket'])
    assert SQLiteStore(path).receipt(service.digest(operation['ticket'])) == result
    assert store.slots()[operation['slot']]['doorObservation'] == 'CLOSED_UNVERIFIED'
    assert store.outbox_pending() == 2


def test_sqlite_pickup_cycle_releases_original_slot(tmp_path):
    path, store, service = station(tmp_path)
    operation = service.start('GHN240810', 'pickup')
    assert operation['slot'] == 0
    result = service.finish(operation['ticket'])
    assert result['phase'] == 'pickup'
    restarted = SQLiteStore(path)
    assert restarted.order('GHN240810')['status'] == 'done'
    assert restarted.slots()[0]['code'] is None
    assert restarted.receipt(service.digest(operation['ticket'])) == result


def test_sqlite_rejects_duplicate_command_after_restart(tmp_path):
    path, store, service = station(tmp_path)
    operation = service.start('VN1001', 'deposit')
    request_id = service.digest(operation['ticket']) + ':open'
    assert SQLiteStore(path).record_command(request_id, operation['slot'], 'open') is False
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT state FROM hardware_commands WHERE request_id=?', (request_id,)).fetchone()[0] == 'ack'


def test_sqlite_admin_recovery_keeps_review_and_audit_after_restart(tmp_path):
    path, store, service = station(tmp_path)
    order = store.order('GHN240810')
    request_id = str(uuid.uuid4())
    result = service.admin_recover_empty(1, 'GHN240810', order['updatedAt'], 'admin-1',
                                         'Đã lấy kiện bị kẹt khỏi ngăn 01', True, True, request_id)
    restarted = SQLiteStore(path)
    assert result['order']['status'] == 'needs_review'
    assert restarted.order('GHN240810')['status'] == 'needs_review'
    assert restarted.slots()[0]['code'] is None
    assert restarted.events()[0]['actorUid'] == 'admin-1'
    assert restarted.outbox_pending() == 1
    with sqlite3.connect(path) as db:
        assert db.execute('SELECT state FROM hardware_commands WHERE request_id=?',
                          (request_id,)).fetchone()[0] == 'ack'


def test_sqlite_rejects_cross_mode_and_does_not_export_ticket_hash(tmp_path):
    path, store, service = station(tmp_path)
    service.start('VN1001', 'deposit')
    with pytest.raises(RuntimeError, match='mode/trạm'):
        SQLiteStore(path, mode='production', locker='LH-01')
    event = store.due_outbox(0)[0][1]
    assert all('ticketHash' not in slot for slot in event['slots'])


def test_sqlite_rollback_preserves_state_on_invalid_transition(tmp_path):
    _, store, _ = station(tmp_path)
    before = store.slots()
    with pytest.raises(Problem):
        store.reserve('VN1001', 0, 'pickup', 'digest')
    assert store.order('VN1001')['status'] == 'waiting'
    assert store.slots() == before
    assert store.outbox_pending() == 0


def test_outbox_retries_same_id_without_losing_event(tmp_path):
    path, store, _ = station(tmp_path)
    store.register('NEW001', {'uid': 'u', 'apt': 'A-1'})
    class Publisher:
        def __init__(self):
            self.calls = []
        def publish(self, event_id, payload):
            self.calls.append(event_id)
            if len(self.calls) == 1:
                raise OSError('offline')
    publisher = Publisher()
    worker = OutboxWorker(store, publisher)
    worker.run_once(clock=100)
    assert store.outbox_pending() == 1
    worker = OutboxWorker(SQLiteStore(path), publisher)
    worker.run_once(clock=101)
    assert len(publisher.calls) == 1
    worker.run_once(clock=103)
    assert publisher.calls == [publisher.calls[0]] * 2
    assert store.outbox_pending() == 0


def test_two_sqlite_writers_cannot_reserve_same_locker(tmp_path):
    path, first, _ = station(tmp_path)
    second = SQLiteStore(path)
    barrier = threading.Barrier(2)
    def reserve(store, code):
        barrier.wait()
        try:
            store.reserve(code, 1, 'deposit', code + '-hash')
            return True
        except Problem:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        results = list(pool.map(lambda pair: reserve(*pair),
                                [(first, 'VN1001'), (second, 'GHTK093821')]))
    assert results.count(True) == 1
    assert sum(bool(slot['pending']) for slot in SQLiteStore(path).slots()) == 1


def test_close_command_is_not_replayed_after_sensor_failure(tmp_path):
    _, store, service = station(tmp_path)
    operation = service.start('VN1001', 'deposit')
    service.hardware.measure = lambda _: None
    with pytest.raises(Problem, match='Cảm biến'):
        service.finish(operation['ticket'])
    with pytest.raises(Problem, match='đối soát'):
        service.finish(operation['ticket'])
    assert store.order('VN1001')['status'] == 'deposit'


def test_explicit_reopen_starts_a_new_idempotent_close_attempt(tmp_path):
    path, store, service = station(tmp_path)
    operation = service.start('GHN240810', 'pickup')
    original_measure = service.hardware.measure
    occupied_distance = original_measure(operation['slot'])
    service.hardware.measure = lambda _: occupied_distance

    with pytest.raises(Problem, match='vẫn phát hiện kiện hàng'):
        service.finish(operation['ticket'])
    service.sample_diagnostics()
    live_slot = service.diagnostics()['slots'][0]
    assert live_slot['occupancy'] == 'occupied'
    assert (live_slot['code'], live_slot['phase']) == ('GHN240810', 'pickup')

    service.reopen(operation['ticket'])
    service.hardware.measure = original_measure
    service.hardware.simulate(0, False)
    service.sample_diagnostics()
    result = service.finish(operation['ticket'])
    live_slot = service.diagnostics()['slots'][0]

    assert result['phase'] == 'pickup'
    assert live_slot['occupancy'] == 'empty'
    assert (live_slot['code'], live_slot['phase']) == (None, None)
    assert store.order('GHN240810')['status'] == 'done'
    digest = service.digest(operation['ticket'])
    with sqlite3.connect(path) as db:
        commands = db.execute(
            'SELECT request_id,state FROM hardware_commands WHERE request_id LIKE ? ORDER BY rowid',
            (digest + ':%',),
        ).fetchall()
    assert commands == [
        (digest + ':open', 'ack'),
        (digest + ':close', 'ack'),
        (digest + ':reopen:2', 'ack'),
        (digest + ':close:2', 'ack'),
    ]


def test_demo_api_can_use_sqlite_without_production_data(tmp_path):
    settings = Settings(mode='demo', storage_backend='sqlite', sqlite_path=tmp_path / 'demo.sqlite3',
                        auto_close=False)
    origin = 'http://127.0.0.1:8000'
    with TestClient(create_app(settings), base_url=origin, client=('127.0.0.1', 1234)) as client:
        token = client.post('/api/demo/login', json={'role': 'resident'}).json()['token']
        response = client.post('/api/register', headers={'Authorization': 'Bearer ' + token},
                               json={'code': 'NEW123'})
        assert response.status_code == 201
        operation = client.post('/api/station/deposit',
                                headers={'Origin': origin, 'Sec-Fetch-Site': 'same-origin'},
                                json={'code': 'NEW123'})
        assert operation.status_code == 200
        assert client.get('/api/health').json()['storage'] == 'sqlite'
    assert SQLiteStore(settings.sqlite_path, mode='demo', locker=settings.locker).order('NEW123')['status'] == 'deposit'


def test_production_sqlite_requires_migrated_database(tmp_path):
    settings = Settings(mode='production', storage_backend='sqlite', sqlite_path=tmp_path / 'missing.sqlite3')
    with pytest.raises(RuntimeError, match='migration'):
        with TestClient(create_app(settings)):
            pass
    assert not settings.sqlite_path.exists()
