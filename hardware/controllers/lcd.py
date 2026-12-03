import unicodedata


class I2CLcd:
    def __init__(self, address):
        from RPLCD.i2c import CharLCD

        self.lcd = CharLCD('PCF8574', address, port=1, cols=16, rows=2,
                           charmap='A00', auto_linebreaks=False)

    @staticmethod
    def _line(value):
        text = str(value).replace('Đ', 'D').replace('đ', 'd')
        text = unicodedata.normalize('NFKD', text).encode('ascii', 'ignore').decode('ascii')
        return text[:16].ljust(16)

    def show_message(self, line1, line2):
        self.lcd.clear()
        self.lcd.cursor_pos = (0, 0)
        self.lcd.write_string(self._line(line1))
        self.lcd.cursor_pos = (1, 0)
        self.lcd.write_string(self._line(line2))

    def close(self):
        self.lcd.close()
