"""Safety gates for real GPIO modes; all IO here is simulated."""

import pytest

from gateway.domain import LockerService, Problem
from gateway.faces import DemoFaces
from gateway.hardware import SimulatedHardware
from gateway.settings import Settings
from gateway.store import MemoryStore


def test_all_slots_use_the_same_parcel_threshold(monkeypatch):
    monkeypatch.setenv('PARCEL_PRESENCE_THRESHOLD_CM', '7')
    settings = Settings(mode='demo')
    store = MemoryStore()
    hardware = SimulatedHardware(settings, store.slots())
    service = LockerService(store, hardware, DemoFaces(), settings)

    for index in range(4):
        assert service.occupancy(index, 7.0, True) == 'empty'
        assert service.occupancy(index, 6.9, False) == 'occupied'
        assert service.occupancy(index, 7.1) == 'empty'
        assert service.occupancy(index, (11.7, 11.9, 10.5, 11.1)[index]) == 'empty'
        assert service.occupancy(index, None) == 'unknown'
        assert service.occupancy(index, float('nan')) == 'unknown'
    hardware.simulate(0, True, distance=6.9)
    assert service.start('GHN240810', 'pickup')['slot'] == 0


@pytest.mark.parametrize('mode', ['hardware', 'production'])
def test_real_modes_never_auto_close_from_ultrasonic_evidence(mode):
    settings = Settings(mode=mode, auto_close=True, independent_close_interlock=False)
    store = MemoryStore(hardware_test=True)
    hardware = SimulatedHardware(settings, store.slots())
    service = LockerService(store, hardware, DemoFaces(), settings)
    operation = service.start('VN1001', 'deposit')
    hardware.simulate(operation['slot'], True)

    for second in range(20):
        service.tick_auto_close(clock=second)
    service._tick_timed_close(clock=float('inf'))

    assert store.order('VN1001')['status'] == 'deposit'
    assert hardware.angles[operation['slot']] == settings.open_angle
    assert service.operation_status(operation['ticket'])['autoClose'] is False
    assert settings.public()['autoClose']['enabled'] is False
    assert settings.public()['autoClose']['timedCloseSeconds'] is None


@pytest.mark.parametrize('mode', ['hardware', 'production'])
@pytest.mark.parametrize('phase,code,result', [('deposit', 'VN1001', 'stored'), ('pickup', 'GHN240810', 'done')])
def test_real_timed_close_uses_independent_protection_and_completes_once(mode, phase, code, result):
    settings = Settings(mode=mode, auto_close=True, auto_hold=15, independent_close_interlock=True)
    store = MemoryStore(hardware_test=phase == 'deposit')
    hardware = SimulatedHardware(settings, store.slots())
    service = LockerService(store, hardware, DemoFaces(), settings)
    operation = service.start(code, phase)
    digest = service.digest(operation['ticket'])
    slot = operation['slot']
    deadline = service.operations[digest]['close_at']
    assert settings.public()['autoClose']['timedCloseSeconds'] == 15
    assert 0 < service.operation_status(operation['ticket'])['timedCloseRemainingSeconds'] <= 15
    hardware.simulate(slot, phase == 'deposit')

    service._tick_timed_close(clock=deadline - 0.001)
    assert hardware.angles[slot] == settings.open_angle
    service._tick_timed_close(clock=deadline)
    assert hardware.angles[slot] == settings.closed_angle
    assert store.order(code)['status'] == result
    assert service.operation_status(operation['ticket'])['status'] == 'completed'
    hardware.close = lambda _: pytest.fail('A completed operation must not send another close command')
    service._tick_timed_close(clock=deadline + 1)


def test_timed_close_with_parcel_left_keeps_order_and_does_not_retry():
    settings = Settings(mode='production', auto_close=True, independent_close_interlock=True)
    store = MemoryStore()
    hardware = SimulatedHardware(settings, store.slots())
    service = LockerService(store, hardware, DemoFaces(), settings)
    operation = service.start('GHN240810', 'pickup')
    deadline = service.operations[service.digest(operation['ticket'])]['close_at']

    service._tick_timed_close(clock=deadline)
    assert hardware.angles[operation['slot']] == settings.closed_angle
    assert store.order('GHN240810')['status'] == 'pickup'
    assert service.operation_status(operation['ticket'])['status'] == 'error'
    hardware.close = lambda _: pytest.fail('An unsuccessful operation must not retry automatically')
    service._tick_timed_close(clock=deadline + 1)


@pytest.mark.parametrize('mode', ['hardware', 'production'])
def test_real_mode_requires_explicit_clearance_before_close(mode):
    settings = Settings(mode=mode, auto_close=False)
    store = MemoryStore(hardware_test=True)
    hardware = SimulatedHardware(settings, store.slots())
    service = LockerService(store, hardware, DemoFaces(), settings)
    operation = service.start('VN1001', 'deposit')

    with pytest.raises(Problem, match='xác nhận'):
        service.finish(operation['ticket'])

    assert hardware.angles[operation['slot']] == settings.open_angle
    assert store.order('VN1001')['status'] == 'deposit'
