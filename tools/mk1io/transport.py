"""Waehlt den Weg zur MK1 je nach System (Windows: WinUSB, sonst libusb) und liefert einheitlich ein Objekt mit
ee_lesen()/ee_seite() (mk1eeprom.Mk1) plus eine kurze Beschreibung. Der Ablauf dahinter ist ueberall derselbe (usbio)."""
import sys
import time

EIGEN_BCD = 0x0010


def is_windows():
    return sys.platform == "win32"


class BrauchtTreiber(OSError):
    """Windows: die MK1 ist da, hat aber (noch) nicht den WinUSB-Treiber. dev = windrv.Dev"""

    def __init__(self, dev):
        super().__init__(0, "MK1 without WinUSB driver")
        self.dev = dev


class NeuEinstecken(OSError):
    """NIs Treiber hat FW 17 in den RAM geladen; sie laesst sich nicht sicher anhalten. Kurz abziehen -> FW 13."""


class NichtOffen(OSError):
    """WinUSB ist zugewiesen, aber das Geraet laesst sich nicht oeffnen (alter Treiber laeuft noch, anderes Programm)."""


class ZuViele(OSError):
    pass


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


class _WinFinder:
    """Liefert usbio die geoeffneten WinUSB-Geraete und schliesst sie wieder."""

    def __init__(self, log, drv=None, opener=None):
        if drv is None:
            from . import windrv as drv
        if opener is None:
            from .winusb import Device as opener
        self.drv, self.opener, self.log, self.open = drv, opener, log, []
        self.fremd = 0

    def close(self):
        for d in self.open:
            d.close()
        self.open = []

    def first(self):
        """Das eine angesteckte Geraet oder None; klare Ausnahme, wenn etwas fehlt."""
        devs = self.drv.devices()
        if not devs:
            return None
        if len(devs) > 1:
            raise ZuViele(0, "more than one MK1")
        if not devs[0].ready:
            raise BrauchtTreiber(devs[0])
        try:
            d = self.opener(devs[0])
        except OSError as e:
            raise NichtOffen(e.errno or 0, e.strerror or str(e))
        self.open.append(d)
        if d.idVendor == self.drv.VID and d.bcdDevice == 0x0011:
            raise NeuEinstecken(0, "NI firmware 17 is running")
        return d

    def after_load(self):
        """Nach dem RAM-Laden: neu angemeldete Geraete, die sich schon oeffnen lassen. Windows gibt der eigenen Firmware
        (andere bcdDevice) wieder den normalen Treiber: haelt das 3 s an, BrauchtTreiber (WinUSB noch einmal zuweisen)."""
        self.close()
        out = []
        devs = self.drv.devices()
        neu = [d for d in devs if d.bcd == EIGEN_BCD and not d.blank and not d.ready]
        self.fremd = self.fremd + 1 if neu else 0
        if self.fremd >= 6:
            raise BrauchtTreiber(neu[0])
        for dev in devs:
            if dev.ready:
                try:
                    d = self.opener(dev)
                except OSError:                      # meldet sich gerade an
                    continue
                self.open.append(d)
                out.append(d)
        return out

    def missing_driver(self):
        """Das neu angemeldete Geraet hat (andere Seriennummer) noch keinen WinUSB-Treiber."""
        for dev in self.drv.devices():
            if not dev.ready and not dev.blank:
                raise BrauchtTreiber(dev)


def open_device(firmware, log=print, sleep=time.sleep, finder=None):
    """Verbindung oder None (keine MK1 angesteckt)."""
    from . import usbio
    if not is_windows() and finder is None:
        mk1, text = usbio.open_mk1(firmware, log, sleep)
        return None if mk1 is None else Verbindung(mk1, text)
    f = finder or _WinFinder(log)
    try:
        d = f.first()
        if d is None:
            return None
        mk1, text = usbio.open_dev(d, firmware, f.after_load, log, sleep, on_timeout=f.missing_driver)
    except BaseException:
        f.close()
        raise
    return Verbindung(mk1, "WinUSB, " + text, f.close)
