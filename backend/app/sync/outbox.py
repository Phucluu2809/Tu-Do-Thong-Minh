"""At least once outbox delivery with stable Firestore document IDs."""

import logging
import threading
import time
from datetime import datetime


class FirestorePublisher:
    def __init__(self, locker, protection=None):
        self.locker = locker
        self.protection = protection
        self.events = None

    def publish(self, event_id, payload):
        import firebase_admin
        from firebase_admin import firestore
        if not firebase_admin._apps:
            firebase_admin.initialize_app()
        if self.events is None:
            self.events = firestore.client().collection('lockers').document(self.locker).collection('edge_events')
        # A retry targets the same document, so network failure after commit
        # cannot create a second cloud event.
        if self.protection and 'sealed' not in payload:
            payload = self.protection.wrap(payload, payload['event']['at'])
        if 'sealed' in payload:
            payload = {**payload, 'at': datetime.fromisoformat(payload['at'])}
        self.events.document(event_id).set(payload)


class OutboxWorker:
    def __init__(self, store, publisher, interval=5):
        self.store, self.publisher, self.interval = store, publisher, interval
        self.stop_event = threading.Event()
        self.thread = None

    def run_once(self, clock=None):
        at = time.time() if clock is None else clock
        for event_id, payload, attempts in self.store.due_outbox(at):
            try:
                self.publisher.publish(event_id, payload)
            except Exception:
                logging.getLogger(__name__).exception('Outbox event %s chưa đồng bộ', event_id)
                attempts += 1
                self.store.mark_retry(event_id, attempts, at + min(300, 2 ** min(attempts, 8)))
            else:
                self.store.mark_synced(event_id)

    def start(self):
        if self.thread is None:
            self.thread = threading.Thread(target=self._run, name='firestore-outbox', daemon=True)
            self.thread.start()

    def _run(self):
        while not self.stop_event.is_set():
            self.run_once()
            self.stop_event.wait(self.interval)

    def stop(self):
        self.stop_event.set()
        if self.thread is not None:
            self.thread.join(timeout=self.interval + 1)
