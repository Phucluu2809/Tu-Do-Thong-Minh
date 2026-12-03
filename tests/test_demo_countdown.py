from unittest.mock import patch

import pytest

from gateway.domain import LockerService
from gateway.settings import Settings
from gateway.store import MemoryStore
from gateway.hardware import SimulatedHardware
from gateway.faces import DemoFaces


@pytest.mark.parametrize('phase,code,expected', [('deposit','VN1001','stored'),('pickup','GHN240810','done')])
def test_demo_automatically_closes_after_fifteen_seconds_and_updates_lcd(phase, code, expected):
    settings = Settings(mode='demo', auto_close=True, auto_hold=15)
    store = MemoryStore()
    hardware = SimulatedHardware(settings, store.slots())
    service = LockerService(store, hardware, DemoFaces(), settings)
    with patch('gateway.domain.time.monotonic', return_value=0):
        op = service.start(code, phase)
    service.demo_parcel(op['ticket'])
    with patch('gateway.domain.time.sleep'):
        for second in range(15):
            service.tick_auto_close(clock=second)
            assert hardware.display_message_lines[0] == f'DONG SAU {15-second:02d} GIAY'
            assert hardware.angles[op['slot']] == settings.open_angle
        service.tick_auto_close(clock=15)
    assert hardware.angles[op['slot']] == settings.closed_angle
    assert store.order(code)['status'] == expected
    assert service.operation_status(op['ticket'])['status'] == 'completed'


def test_demo_pickup_obstruction_keeps_door_open_during_countdown():
    settings = Settings(mode='demo', auto_close=True, auto_hold=15)
    store = MemoryStore()
    service = LockerService(store, SimulatedHardware(settings, store.slots()), DemoFaces(), settings)
    with patch('gateway.domain.time.monotonic', return_value=0):
        op = service.start('GHN240810','pickup')
    service.demo_parcel(op['ticket'])
    for second in range(8):
        service.tick_auto_close(clock=second)
    service.demo_clearance(op['ticket'], True)
    service.tick_auto_close(clock=8)
    assert service.operation_status(op['ticket'])['elapsed'] == 0
    assert service.hardware.display_message_lines == ('DONG SAU 07 GIAY', 'CHO VUNG CUA')
    assert store.order('GHN240810')['status'] == 'pickup'


def test_demo_pickup_counts_from_open_and_waits_if_the_parcel_is_still_inside():
    settings = Settings(mode='demo', auto_close=True, auto_hold=15)
    store = MemoryStore()
    hardware = SimulatedHardware(settings, store.slots())
    service = LockerService(store, hardware, DemoFaces(), settings)
    with patch('gateway.domain.time.monotonic', return_value=100):
        op = service.start('GHN240810', 'pickup')
    ticket = op['ticket']
    assert hardware.display_message_lines[0] == 'DONG SAU 15 GIAY'
    service.tick_auto_close(clock=114)
    assert hardware.display_message_lines[0] == 'DONG SAU 01 GIAY'
    assert service.operation_status(ticket)['countdownSeconds'] == 1
    service.tick_auto_close(clock=115)
    assert hardware.angles[op['slot']] == settings.open_angle
    assert store.order('GHN240810')['status'] == 'pickup'

    service.demo_parcel(ticket)
    service.demo_clearance(ticket, blocked=True)
    service.tick_auto_close(clock=116)
    assert hardware.angles[op['slot']] == settings.open_angle
    service.demo_clearance(ticket, blocked=False)
    service.tick_auto_close(clock=117)
    assert hardware.angles[op['slot']] == settings.closed_angle
    assert store.order('GHN240810')['status'] == 'done'
