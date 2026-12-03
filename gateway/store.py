"""Same state transitions for in-memory demonstration and Firestore transactions."""
import copy
import threading
import uuid
from datetime import datetime, timedelta, timezone

from .domain import Problem, normalize, now


def empty_slot(i):
    return {'id': i, 'code': None, 'phase': None, 'pending': None, 'ticketHash': None}


class Store:
    @staticmethod
    def _registration_available(order, slots, code):
        if any(code in (s.get('code'), s.get('pending')) for s in slots):
            raise Problem('Mã vận đơn vẫn đang liên kết với ngăn tủ. Hoàn tất giao nhận trước khi dùng lại.')
        if order and order.get('status') != 'done':
            raise Problem('Mã vận đơn đang được sử dụng hoặc chưa nhận xong. Chỉ đăng ký lại khi đã nhận hoàn tất.')

    def dev_reset_order(self, code, version, actor):
        """Operator emptied the cabinet; preserve orders/audit and release linkage."""
        def change(order, slots):
            if not order or order['updatedAt'] != version:
                raise Problem('Đơn đã thay đổi; tải lại trước khi reset DEV.')
            linked = [s for s in slots if code in (s.get('code'), s.get('pending'))]
            if len(linked) != 1 or order['status'] not in ('deposit', 'pickup', 'stored'):
                raise Problem('Liên kết đơn/ngăn không nhất quán; cần kiểm tra trực tiếp.')
            slot = linked[0]
            if (slot.get('code') not in (None, code) or slot.get('pending') not in (None, code)):
                raise Problem('Ngăn liên kết nhiều đơn; từ chối reset DEV.')
            order.update(status='waiting', updatedAt=now())
            slot.update(code=None, pending=None, phase=None, ticketHash=None)
            return order, f'RESET DEV · {actor}: ngăn {slot["id"] + 1:02d} · {code} → waiting · đã xác nhận lấy hết hàng'
        self._change(code, change, actor=actor)

    def admin_create(self, code, resident, note, actor):
        code = normalize(code)
        def change(order, slots):
            self._registration_available(order, slots, code)
            action = 'đăng ký lại' if order else 'tạo'
            return dict(code=code, uid=resident['uid'], apt=resident['apt'], note=note.strip(),
                        status='waiting', createdAt=now(), updatedAt=now()), f'ADMIN {actor}: {action} vận đơn {code} cho {resident["apt"]}'
        self._change(code, change, actor=actor)
        return self.order(code)

    def admin_update(self, code, resident, note, version, actor):
        code = normalize(code)
        def change(order, slots):
            self._admin_editable(order, slots, code, version)
            if order['status'] != 'waiting' and resident['uid'] != order['uid']:
                raise Problem('Chỉ đơn chờ giao mới được đổi người nhận.')
            if order['status'] == 'waiting':
                order.update(uid=resident['uid'], apt=resident['apt'])
            order.update(note=note.strip(), updatedAt=now())
            return order, f'ADMIN {actor}: cập nhật vận đơn {code}'
        self._change(code, change, actor=actor)
        return self.order(code)

    def admin_delete(self, code, version, actor):
        code = normalize(code)
        def change(order, slots):
            self._admin_editable(order, slots, code, version)
            return None, f'ADMIN {actor}: xóa vận đơn {code} · căn hộ {order["apt"]}'
        self._change(code, change, actor=actor)
        return {'message': 'Đã xóa đơn hàng.', 'code': code}

    def admin_reconcile(self, code, outcome, version, actor, reason, physically_checked,
                        allow_stored=False, review_on_empty=False):
        code = normalize(code)
        reason = reason.strip()
        if not physically_checked:
            raise Problem('Phải kiểm tra trực tiếp kiện và ngăn trước khi đối soát.', 422)
        def change(order, slots):
            if not order:
                raise Problem('Không tìm thấy đơn hàng.', 404)
            if order['updatedAt'] != version:
                raise Problem('Đơn đã thay đổi. Tải lại chi tiết trước khi đối soát.')
            linked = [slot for slot in slots if code in (slot.get('code'), slot.get('pending'))]
            if len(linked) != 1:
                raise Problem('Liên kết ngăn không nhất quán. Không thể đối soát tự động.')
            slot = linked[0]
            phase = slot.get('phase')
            stored = (allow_stored and order.get('status') == 'stored' and
                      phase is None and slot.get('code') == code)
            if not stored and (order.get('status') != phase or phase not in ('deposit', 'pickup')):
                raise Problem('Chỉ đối soát đơn còn liên kết với ngăn.')
            allowed = {'deposit': ('stored', 'waiting'), 'pickup': ('stored', 'empty'), 'stored': ('empty',)}
            if outcome not in allowed['stored' if stored else phase]:
                raise Problem('Kết quả đối soát không phù hợp với lượt giao nhận.', 422)
            status = ('needs_review' if stored or review_on_empty and phase == 'pickup' and outcome == 'empty'
                      else {'stored': 'stored', 'empty': 'done', 'waiting': 'waiting'}[outcome])
            order.update(status=status, updatedAt=now())
            slot.update(code=code if outcome == 'stored' else None,
                        phase=None, pending=None, ticketHash=None)
            message = f'ĐỐI SOÁT ngăn {slot["id"] + 1:02d} · {code} → {status} · {actor}: {reason}'
            return order, message
        self._change(code, change, actor=actor)
        return self.order(code)

    def admin_resolve_review(self, code, resolution, version, actor, reason, case_checked):
        code = normalize(code)
        reason = reason.strip()
        if not case_checked or len(reason) < 5 or resolution not in ('done', 'cancelled'):
            raise Problem('Cần xác minh kết quả xử lý và ghi lý do cụ thể.', 422)
        def change(order, slots):
            if not order:
                raise Problem('Không tìm thấy đơn hàng.', 404)
            if order['updatedAt'] != version:
                raise Problem('Đơn đã thay đổi. Tải lại trước khi xử lý.')
            if order['status'] != 'needs_review' or any(code in (s.get('code'), s.get('pending')) for s in slots):
                raise Problem('Chỉ kết thúc đơn cần xử lý khi không còn liên kết ngăn.')
            order.update(status=resolution, updatedAt=now())
            return order, f'ADMIN {actor}: kết thúc xử lý {code} → {resolution} · {reason}'
        self._change(code, change, actor=actor)
        return self.order(code)

    @staticmethod
    def _admin_editable(order, slots, code, version):
        if not order:
            raise Problem('Không tìm thấy đơn hàng.', 404)
        if order['updatedAt'] != version:
            raise Problem('Đơn đã thay đổi. Tải lại chi tiết trước khi sửa hoặc xóa.')
        if order['status'] not in ('waiting', 'done') or any(s['code'] == code or s['pending'] == code for s in slots):
            raise Problem('Đơn đang giao nhận hoặc còn hàng trong tủ. Hoàn tất giao nhận/đối soát trước khi sửa hoặc xóa.')

    def register(self, code, user):
        code = normalize(code)
        def change(order, slots):
            self._registration_available(order, slots, code)
            action = 'Đăng ký lại' if order else 'Đăng ký'
            return {'code': code, 'uid': user['uid'], 'apt': user['apt'], 'status': 'waiting',
                    'createdAt': now(), 'updatedAt': now()}, f'{action} vận đơn {code}'
        self._change(code, change)
        return {'message': 'Đã đăng ký vận đơn.', 'code': code}

    def reserve(self, code, index, phase, digest, *, pickup_uid=None, allowed_tickets=()):
        def change(order, slots):
            expected = 'waiting' if phase == 'deposit' else 'stored'
            if (not order or order['status'] != expected or
                any(s['phase'] and not (pickup_uid is not None and phase == 'pickup'
                    and s['phase'] == 'pickup' and s.get('ticketHash') in allowed_tickets)
                    for s in slots)):
                raise Problem('Dữ liệu đã thay đổi. Vui lòng thử lại.')
            if pickup_uid is not None and (phase != 'pickup' or order['uid'] != pickup_uid):
                raise Problem('Đơn không thuộc người vừa xác thực khuôn mặt.', 403)
            slot = slots[index]
            if (phase == 'deposit' and slot['code']) or (phase == 'pickup' and slot['code'] != code):
                raise Problem('Ngăn không còn đủ điều kiện.')
            slot.update(phase=phase, pending=code, ticketHash=digest)
            order.update(status=phase, updatedAt=now())
            return order, f'Bắt đầu {"gửi" if phase == "deposit" else "nhận"} {code} · ngăn {index + 1:02d}'
        self._change(code, change)

    def complete(self, index, digest):
        snapshot = self.slots()[index]
        code = snapshot['pending']
        if not code:
            raise Problem('Ngăn không có lượt đang xử lý.')
        result = dict(status='completed', slot=index, code=code, phase=snapshot['phase'],
                      message='Đã gửi kiện vào tủ.' if snapshot['phase'] == 'deposit' else 'Đã nhận kiện thành công.')
        def change(order, slots):
            slot = slots[index]
            if not order or slot['ticketHash'] != digest or slot['pending'] != code or order['status'] != slot['phase']:
                raise Problem('Lượt giao nhận đã thay đổi.')
            deposit = slot['phase'] == 'deposit'
            order.update(status='stored' if deposit else 'done', updatedAt=now())
            slot.update(code=code if deposit else None, phase=None, pending=None, ticketHash=None)
            return order, f'Hoàn tất {"gửi" if deposit else "nhận"} {code} · ngăn {index + 1:02d}'
        self._change(code, change, receipt=(digest, result))
        return result

    def reconcile(self, index, outcome, operator, reason):
        """Offline tool only; caller must physically inspect before invocation."""
        slot = self.slots()[index]
        code = slot['pending'] or slot['code']
        if not code:
            raise Problem('Ngăn không liên kết vận đơn để đối soát.')
        def change(order, slots):
            current = slots[index]
            if not order or (current['pending'] or current['code']) != code:
                raise Problem('Dữ liệu ngăn đã thay đổi.')
            status = {'stored': 'stored', 'empty': 'done', 'waiting': 'waiting'}[outcome]
            if outcome == 'waiting' and (current['code'] or current['phase'] != 'deposit'):
                raise Problem('Chỉ hoàn về chờ giao cho lượt gửi chưa ghi nhận kiện.')
            order.update(status=status, updatedAt=now())
            current.update(code=code if outcome == 'stored' else None, phase=None, pending=None, ticketHash=None)
            return order, f'ĐỐI SOÁT ngăn {index + 1:02d} · {code} → {status} · {operator}: {reason}'
        self._change(code, change)


class MemoryStore(Store):
    def __init__(self, hardware_test=False):
        self._lock = threading.RLock()
        self._orders, self._slots, self._events = {}, [empty_slot(i) for i in range(4)], []
        self._receipts = {}
        self._commands = {}
        seed = [('GHN240810', 'demo-resident', 'A-0601', 'stored', 0),
                ('SPX882194', 'demo-other', 'B-1202', 'stored', 2),
                ('VN1001', 'demo-resident', 'A-0601', 'waiting', None),
                ('GHTK093821', 'demo-resident', 'A-0601', 'waiting', None),
                ('JNT771209', 'demo-resident', 'A-0601', 'done', None)]
        for n, (code, uid, apt, status, index) in enumerate(seed):
            if hardware_test:
                # Test orders must not invent parcels in physical compartments.
                status, index = 'waiting', None
            at = (datetime.now(timezone.utc) - timedelta(hours=5-n)).isoformat()
            self._orders[code] = dict(code=code, uid=uid, apt=apt, status=status, createdAt=at, updatedAt=at)
            if index is not None:
                self._slots[index]['code'] = code
            self._events.insert(0, dict(uid=uid, text=f'{"Đã gửi tủ" if status == "stored" else "Đăng ký vận đơn"} {code}', at=at))

    def _change(self, code, fn, receipt=None, actor=None):
        with self._lock:
            slots = copy.deepcopy(self._slots)
            previous = copy.deepcopy(self._orders.get(code))
            order, message = fn(copy.deepcopy(previous), slots)
            if order is None:
                self._orders.pop(code, None)
            else:
                self._orders[code] = order
            self._slots = slots
            event = dict(uid=(order or previous)['uid'], text=message, at=now())
            if actor:
                event['actorUid'] = actor
            self._events.insert(0, event)
            if receipt:
                self._receipts[receipt[0]] = copy.deepcopy(receipt[1])

    def receipt(self, digest):
        with self._lock:
            return copy.deepcopy(self._receipts.get(digest))

    def order(self, code):
        with self._lock:
            return copy.deepcopy(self._orders.get(code))

    def orders(self, uid=None):
        with self._lock:
            return sorted([copy.deepcopy(o) for o in self._orders.values() if uid is None or o['uid'] == uid], key=lambda o: o['createdAt'], reverse=True)

    def slots(self):
        with self._lock:
            return copy.deepcopy(self._slots)

    def events(self):
        with self._lock:
            return copy.deepcopy(self._events[:100])

    def record_command(self, request_id, slot, operation):
        with self._lock:
            try:
                uuid.UUID(request_id)
            except ValueError:
                # Legacy demo transactions intentionally allow a supervised retry.
                return True
            if request_id in self._commands:
                return False
            self._commands[request_id] = dict(slot=slot, operation=operation, state='pending')
            return True

    def ack_command(self, request_id, fault=False):
        with self._lock:
            if request_id in self._commands:
                self._commands[request_id]['state'] = 'fault' if fault else 'ack'

    def admin_record_close(self, slot, actor, reason):
        self.record_admin_event(actor,
            f'ADMIN {actor}: gửi lệnh đóng ngăn {slot + 1:02d} · đã kiểm tra trống · {reason}')

    def record_admin_event(self, actor, text):
        with self._lock:
            self._events.insert(0, dict(uid=actor, actorUid=actor, at=now(), text=text))


class FirestoreStore(Store):
    def __init__(self, locker, protection=None):
        import firebase_admin
        from firebase_admin import firestore
        if not firebase_admin._apps:
            firebase_admin.initialize_app()
        self.db, self.fs = firestore.client(), firestore
        self.root = self.db.collection('lockers').document(locker)
        self.protection = protection
        # Never silently initialize or overwrite real hardware inventory.
        if len(list(self.root.collection('slots').stream())) != 4 or any(
            slot is None or slot.get('id') != i for i, slot in enumerate(self.slots())
        ):
            raise RuntimeError('Chưa khởi tạo đủ 4 ngăn. Chạy python -m gateway.provision init.')

    def _change(self, code, fn, receipt=None, actor=None):
        order_ref = self.root.collection('orders').document(code)
        slot_refs = [self.root.collection('slots').document(str(i)) for i in range(4)]
        event_ref = self.root.collection('events').document()
        @self.fs.transactional
        def commit(transaction):
            doc = order_ref.get(transaction=transaction)
            before = [ref.get(transaction=transaction).to_dict() for ref in slot_refs]
            if any(s is None for s in before):
                raise Problem('Dữ liệu ngăn chưa được khởi tạo đầy đủ.', 503)
            slots = copy.deepcopy(before)
            order, message = fn(doc.to_dict() if doc.exists else None, slots)
            if order is None:
                transaction.delete(order_ref)
            else:
                transaction.set(order_ref, order)
            for ref, old, new in zip(slot_refs, before, slots):
                if old != new:
                    transaction.set(ref, new)
            event = dict(uid=(order or doc.to_dict())['uid'], text=message, at=self.fs.SERVER_TIMESTAMP)
            if actor:
                event['actorUid'] = actor
            transaction.set(event_ref, self._event_document(event))
            if receipt:
                transaction.set(self.root.collection('receipts').document(receipt[0]), receipt[1])
        commit(self.db.transaction())

    def receipt(self, digest):
        return self.root.collection('receipts').document(digest).get().to_dict()

    def order(self, code):
        return self.root.collection('orders').document(code).get().to_dict()

    def orders(self, uid=None):
        query = self.root.collection('orders')
        if uid is not None:
            from google.cloud.firestore_v1.base_query import FieldFilter
            query = query.where(filter=FieldFilter('uid', '==', uid))
        return sorted([d.to_dict() for d in query.stream()], key=lambda o: o['createdAt'], reverse=True)

    def slots(self):
        return [self.root.collection('slots').document(str(i)).get().to_dict() for i in range(4)]

    def events(self):
        docs = self.root.collection('events').order_by('at', direction=self.fs.Query.DESCENDING).limit(100).stream()
        result = []
        for doc in docs:
            event = doc.to_dict()
            if self.protection:
                if hasattr(event.get('at'), 'tzinfo') and event['at'] < self.protection.event_cutoff():
                    continue
                event = self.protection.unwrap(event)
            if hasattr(event.get('at'), 'isoformat'):
                event['at'] = event['at'].isoformat()
            result.append(event)
        return result

    def record_command(self, request_id, slot, operation):
        from google.api_core.exceptions import Conflict
        ref = self.root.collection('hardware_commands').document(request_id)
        try:
            ref.create(dict(slot=slot, operation=operation, state='pending', createdAt=self.fs.SERVER_TIMESTAMP))
        except Conflict:
            return False
        return True

    def ack_command(self, request_id, fault=False):
        self.root.collection('hardware_commands').document(request_id).update(
            dict(state='fault' if fault else 'ack', ackAt=self.fs.SERVER_TIMESTAMP))

    def admin_record_close(self, slot, actor, reason):
        self.record_admin_event(actor,
            f'ADMIN {actor}: gửi lệnh đóng ngăn {slot + 1:02d} · đã kiểm tra trống · {reason}')

    def _event_document(self, event):
        if not self.protection:
            return event
        payload = {key: value for key, value in event.items() if key != 'at'}
        return self.protection.wrap(payload, self.fs.SERVER_TIMESTAMP)

    def record_admin_event(self, actor, text):
        event = dict(uid=actor, actorUid=actor, at=self.fs.SERVER_TIMESTAMP, text=text)
        self.root.collection('events').document().set(self._event_document(event))

    def prune_events(self, cutoff):
        from google.cloud.firestore_v1.base_query import FieldFilter
        for name in ('events', 'edge_events'):
            docs = list(self.root.collection(name).where(filter=FieldFilter('at', '<', cutoff)).limit(250).stream())
            if docs:
                batch = self.db.batch()
                for doc in docs:
                    batch.delete(doc.reference)
                batch.commit()
