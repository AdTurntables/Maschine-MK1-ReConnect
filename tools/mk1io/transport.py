"""Waehlt den Weg zur MK1 je nach System (Windows: NIs Treiber + FW 17, sonst libusb) und liefert einheitlich ein
Objekt mit ee_lesen()/ee_seite() (mk1eeprom.Mk1) plus eine kurze Beschreibung."""
import sys
import time


def is_windows():
    return sys.platform == "win32"


class Verbindung:
    """with open_device(...) as v: v.mk1.ee_lesen() ..."""

    def __init__(self, mk1, text, closer=None):
        self.mk1, self.text, self._closer = mk1, text, closer

    def close(self):
        if self._closer:
            self._closer()
            self._closer = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def problem():
    """None, wenn der Zugriff grundsaetzlich moeglich ist, sonst ein Hinweistext."""
    if is_windows():
        return None
    from . import usbio
    return usbio.problem()


def open_device(firmware, log=print, sleep=time.sleep):
    """Verbindung oder None (keine MK1 erreichbar)."""
    if is_windows():
        from . import fw17, winio
        t, _ver = winio.open_control(log)
        if t is None:
            return None
        return Verbindung(fw17.Fw17Mk1(t.send, sleep), "NIs Treiber + FW 17 (I2C-Durchreiche)", t.close)
    from . import usbio
    mk1, text = usbio.open_mk1(firmware, log, sleep)
    if mk1 is None:
        return None
    return Verbindung(mk1, text)
