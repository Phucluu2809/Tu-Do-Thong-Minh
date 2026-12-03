from concurrent.futures import ThreadPoolExecutor
import threading

import pytest

from gateway.domain import Problem, LockerService
from gateway.store import MemoryStore
from gateway.settings import Settings
from gateway.hardware import SimulatedHardware
from gateway.faces import DemoFaces
from backend.app.repositories.sqlite import SQLiteStore

USER = {'uid':'new-resident', 'apt':'A-0202'}


@pytest.fixture(params=['memory', 'sqlite'])
def store(request, tmp_path):
    seed = MemoryStore()
    if request.param == 'memory':
        return seed
    return SQLiteStore(tmp_path / 'reuse.db', initial_orders={o['code']:o for o in seed.orders()},
                       initial_slots=seed.slots())


@pytest.mark.parametrize('admin', [False, True])
def test_completed_tracking_can_start_new_cycle_and_preserves_events(store, admin):
    events = store.events()
    old = store.order('JNT771209')
    if admin:
        store.admin_create(' jnt771209 ', USER, 'new note', 'admin')
    else:
        store.register(' jnt771209 ', USER)
    order = store.order('JNT771209')
    assert order['status'] == 'waiting' and order['uid'] == USER['uid']
    assert order['apt'] == USER['apt'] and order['createdAt'] != old['createdAt']
    assert all(event in store.events() for event in events)
    assert 'đăng ký lại' in store.events()[0]['text'].lower()
    with pytest.raises(Problem):
        store.register('JNT771209', USER)


@pytest.mark.parametrize('state', ['waiting','stored','deposit','pickup','needs_review','cancelled'])
def test_only_completed_tracking_can_be_registered_again(store, state):
    settings = Settings(mode='demo', auto_close=False)
    service = LockerService(store, SimulatedHardware(settings, store.slots()), DemoFaces(), settings)
    code = 'GHN240810' if state in ('stored','pickup') else 'VN1001'
    if state in ('deposit','pickup'):
        service.start(code, state)
    elif state in ('needs_review','cancelled'):
        store._change(code, lambda order, slots: (dict(order, status=state), 'test fixture'))
    before = store.order(code)
    for create in (lambda:store.register(code, USER), lambda:store.admin_create(code, USER, '', 'admin')):
        with pytest.raises(Problem):
            create()
        assert store.order(code) == before


def test_concurrent_reuse_has_one_winner(store):
    barrier = threading.Barrier(2)
    def register(uid):
        barrier.wait()
        try:
            store.register('JNT771209', dict(USER, uid=uid))
            return True
        except Problem:
            return False
    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(register, ['one','two'])) == [False, True]


def test_done_but_still_linked_never_gets_overwritten():
    store = MemoryStore()
    store._slots[1]['pending'] = 'JNT771209'
    before = store.order('JNT771209')
    with pytest.raises(Problem):
        store.register('JNT771209', USER)
    assert store.order('JNT771209') == before


def test_previous_receipt_cannot_finish_reused_order(store):
    settings = Settings(mode='demo', auto_close=False)
    service = LockerService(store, SimulatedHardware(settings, store.slots()), DemoFaces(), settings)
    deposit = service.start('VN1001','deposit')
    service.finish(deposit['ticket'])
    pickup = service.start('VN1001','pickup')
    receipt = service.finish(pickup['ticket'])
    store.register('VN1001', USER)
    assert service.finish(pickup['ticket']) == receipt
    assert store.order('VN1001')['status'] == 'waiting'
    assert store.order('VN1001')['uid'] == USER['uid']
