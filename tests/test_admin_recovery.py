"""Supervised locker recovery: API authorization, state, audit and command replay."""
from uuid import uuid4

from fastapi.testclient import TestClient

from gateway.server import create_app
from gateway.settings import Settings


def session():
    return TestClient(create_app(Settings(mode='demo')),
                      base_url='http://127.0.0.1:8000', client=('127.0.0.1', 1234))


def admin(client):
    token = client.post('/api/demo/login', json={'role': 'admin'}).json()['token']
    return {'Authorization': 'Bearer ' + token, 'Origin': 'http://127.0.0.1:8000'}


def body(store, slot=1, code='GHN240810'):
    order = store.order(code) if code else None
    return dict(slot=slot, expected_code=code, version=order['updatedAt'] if order else '',
                reason='Đã lấy kiện và kiểm tra trực tiếp ngăn', physically_checked=True,
                clearance_confirmed=True, request_id=str(uuid4()))


def test_stored_parcel_recovery_keeps_order_for_review_and_blocks_replay():
    with session() as client:
        headers = admin(client)
        store = client.app.state.service.store
        hardware = client.app.state.service.hardware
        calls = []
        original_close = hardware.close
        hardware.close = lambda index: (calls.append(index), original_close(index))
        payload = body(store)
        url = '/api/admin/lockers/recover-empty'
        assert client.post(url, headers=headers, json={**payload, 'physically_checked': False}).status_code == 422
        assert client.post(url, headers={k: v for k, v in headers.items() if k != 'Origin'}, json=payload).status_code == 403
        assert client.post('/api/admin/orders/GHN240810/reconcile', headers=headers, json={
            'outcome': 'empty', 'version': payload['version'], 'reason': payload['reason'],
            'physically_checked': True}).status_code == 409
        assert calls == []
        result = client.post(url, headers=headers, json=payload)
        assert result.status_code == 200
        assert result.json()['order']['status'] == 'needs_review'
        assert store.slots()[0]['code'] is None
        assert store.events()[0]['actorUid'] == 'demo-admin'
        assert store._commands[payload['request_id']]['state'] == 'ack'
        assert calls == [0]
        assert client.post(url, headers=headers, json=payload).status_code == 409
        assert calls == [0]
        review = {'resolution': 'cancelled', 'version': result.json()['order']['updatedAt'],
                  'reason': 'Đã xác minh kiện được hoàn trả cho người gửi', 'case_checked': True}
        review_url = '/api/admin/orders/GHN240810/resolve-review'
        assert client.post(review_url, headers=headers, json={**review, 'case_checked': False}).status_code == 422
        resolved = client.post(review_url, headers=headers, json=review)
        assert resolved.status_code == 200 and resolved.json()['status'] == 'cancelled'
        assert store.events()[0]['actorUid'] == 'demo-admin'
        assert client.post(review_url, headers=headers, json=review).status_code == 409


def test_held_pickup_and_deposit_reconcile_after_close_only():
    with session() as client:
        headers = admin(client)
        store = client.app.state.service.store
        store.reserve('GHN240810', 0, 'pickup', 'pickup-ticket')
        pickup = client.post('/api/admin/lockers/recover-empty', headers=headers,
                             json=body(store)).json()
        assert pickup['order']['status'] == 'needs_review'
        assert store.slots()[0]['phase'] is None
        store.reserve('VN1001', 1, 'deposit', 'deposit-ticket')
        deposit = client.post('/api/admin/lockers/recover-empty', headers=headers,
                              json=body(store, 2, 'VN1001')).json()
        assert deposit['order']['status'] == 'waiting'
        assert store.slots()[1]['pending'] is None


def test_stale_or_failed_close_leaves_order_linked():
    with session() as client:
        headers = admin(client)
        store = client.app.state.service.store
        hardware = client.app.state.service.hardware
        payload = body(store)
        url = '/api/admin/lockers/recover-empty'
        assert client.post(url, headers=headers, json={**payload, 'version': 'old'}).status_code == 409
        assert client.post(url, headers=headers, json={**payload, 'expected_code': 'OTHER'}).status_code == 409
        assert payload['request_id'] not in store._commands
        def broken_close(index):
            raise OSError('servo offline')
        hardware.close = broken_close
        assert client.post(url, headers=headers, json=payload).status_code == 503
        assert store.order('GHN240810')['status'] == 'stored'
        assert store.slots()[0]['code'] == 'GHN240810'
        assert store._commands[payload['request_id']]['state'] == 'fault'
        assert client.post(url, headers=headers, json=payload).status_code == 409


def test_inconsistent_link_never_sends_close_command():
    with session() as client:
        headers = admin(client)
        store = client.app.state.service.store
        hardware = client.app.state.service.hardware
        payload = body(store)
        store._slots[0]['phase'] = 'deposit'
        store._slots[0]['pending'] = 'VN1001'
        store._slots[0]['ticketHash'] = 'other-ticket'
        calls = []
        hardware.close = lambda index: calls.append(index)
        assert client.post('/api/admin/lockers/recover-empty', headers=headers,
                           json={**payload, 'observed_position': 'open'}).status_code == 409
        assert calls == []
        assert payload['request_id'] not in store._commands


def test_empty_slot_still_audits_and_requires_verified_reference():
    with session() as client:
        headers = admin(client)
        service = client.app.state.service
        store = service.store
        payload = body(store, 2, '')
        service.settings.mode = 'hardware'  # SimulatedHardware remains injected; no GPIO is opened.
        service.hardware.reference_verified = lambda index: False
        assert client.post('/api/admin/lockers/recover-empty', headers=headers, json=payload).status_code == 422
        assert payload['request_id'] not in store._commands
        result = client.post('/api/admin/lockers/recover-empty', headers=headers,
                             json={**payload, 'observed_position': 'open'})
        assert result.status_code == 200 and result.json()['order'] is None
        assert service.hardware.angles[1] == service.settings.closed_angle
        assert 'đóng ngăn 02' in store.events()[0]['text']
        assert client.post('/api/admin/lockers/recover-empty', headers=headers,
                           json={**payload, 'observed_position': 'open'}).status_code == 409


def test_recovery_requires_admin_even_at_station():
    with session() as client:
        token = client.post('/api/demo/login', json={'role': 'resident'}).json()['token']
        headers = {'Authorization': 'Bearer ' + token, 'Origin': 'http://127.0.0.1:8000'}
        assert client.post('/api/admin/lockers/recover-empty', headers=headers,
                           json=body(client.app.state.service.store)).status_code == 403
        assert client.post('/api/admin/orders/GHN240810/resolve-review', headers=headers,
                           json={'resolution': 'done', 'version': 'x', 'reason': 'Đã xác minh kết quả',
                                 'case_checked': True}).status_code == 403
