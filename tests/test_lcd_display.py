import sys
from types import ModuleType

import pytest

from hardware.controllers.lcd import I2CLcd
from gateway.settings import Settings


def test_i2c_lcd_writes_two_ascii_lines(monkeypatch):
    instances = []

    class FakeCharLCD:
        def __init__(self, *args, **kwargs):
            self.args = args
            self.kwargs = kwargs
            self.writes = []
            instances.append(self)

        def clear(self):
            pass

        def write_string(self, value):
            self.writes.append((self.cursor_pos, value))

        def close(self):
            pass

    package = ModuleType('RPLCD')
    package.__path__ = []
    i2c = ModuleType('RPLCD.i2c')
    i2c.CharLCD = FakeCharLCD
    monkeypatch.setitem(sys.modules, 'RPLCD', package)
    monkeypatch.setitem(sys.modules, 'RPLCD.i2c', i2c)

    display = I2CLcd(0x27)
    display.show_message('Đã nhận hàng', 'KIEM TRA CUA')

    lcd = instances[0]
    assert lcd.args[:2] == ('PCF8574', 0x27)
    assert lcd.kwargs == {'port': 1, 'cols': 16, 'rows': 2,
                          'charmap': 'A00', 'auto_linebreaks': False}
    assert lcd.writes == [
        ((0, 0), 'Da nhan hang    '),
        ((1, 0), 'KIEM TRA CUA    '),
    ]


def test_lcd_i2c_address_must_be_a_valid_7_bit_address():
    assert Settings(mode='demo', lcd_i2c_address=0x3F).lcd_i2c_address == 0x3F
    with pytest.raises(ValueError, match='LCD_I2C_ADDRESS'):
        Settings(mode='demo', lcd_i2c_address=0x80)
