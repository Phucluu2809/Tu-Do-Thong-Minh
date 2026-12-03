"""One-time, read-only Firestore snapshot to a new SQLite station database.

Run while the station service is stopped, after a backup and physical inventory.
This command never touches GPIO or modifies Firestore.
"""

import argparse
from pathlib import Path

from gateway.store import FirestoreStore
from .sqlite import SQLiteStore


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--locker', required=True)
    parser.add_argument('--sqlite', type=Path, required=True)
    args = parser.parse_args()
    if args.sqlite.exists():
        parser.error('SQLite đích đã tồn tại; không ghi đè.')
    source = FirestoreStore(args.locker)
    slots = source.slots()
    if any(s.get('phase') or s.get('pending') for s in slots):
        parser.error('Có lượt giao nhận đang giữ ngăn; phải đối soát trên hệ thống cũ trước.')
    orders = {o['code']: o for o in source.orders()}
    SQLiteStore(args.sqlite, mode='production', locker=args.locker,
                initial_orders=orders, initial_slots=slots, initial_events=source.events())
    print(f'Đã nạp {len(orders)} đơn và 4 ngăn vào {args.sqlite}. Chưa chuyển APP_MODE/storage hoặc thao tác GPIO.')


if __name__ == '__main__':
    main()
