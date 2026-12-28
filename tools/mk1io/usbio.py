"""macOS/Linux: die MK1 ueber libusb (pyusb, libusb-package) ansprechen - kein Treiber noetig.

  bcdDevice 0x0010 (Maschine MK1 - Re:Connect laeuft)   -> direkt mk1eeprom.Mk1 (Vendor-Requests 0x58/0x59/0x5C)
  sonst (NIs FW 13/17, leere FX2 04B4:8613)  -> zuerst die eigene Firmware per 0xA0 in den RAM laden (wie NIs Treiber
                                               es mit FW 17 tut; ins EEPROM wird dabei nichts geschrieben), auf die
                                               Neuanmeldung mit bcdDevice 0x0010 warten, dann wie oben.
Die Steuer-Anfragen gehen an das Geraet (Endpoint 0); macOS darf dabei seine Audio-/MIDI-Treiber behalten.
[V] Am Geraet unter macOS noch nicht getestet (experimentell, wie beim F1). Unter Linux/WSL ist derselbe Weg
(tools/mk1usb.py, tools/mk1eeprom.py) am Geraet erprobt.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mk1eeprom  # noqa: E402

VID, PID = mk1eeprom.VID, mk1eeprom.PID
CY_VID, CY_PID = mk1eeprom.CY_VID, mk1eeprom.CY_PID
EIGEN_BCD = 0x0010
RAM_SERIE = "SN-RAM-INSTALL  "            # nur fuer die Anmeldung waehrend des Installierens (16 Zeichen)

NEED_USB = ("Für macOS/Linux fehlt das Python-Paket 'pyusb' (und libusb, z. B. über 'libusb-package'). / "
            "macOS/Linux needs the Python package 'pyusb' (and libusb, e.g. via 'libusb-package').")


class UsbUnavailable(OSError):
    pass


def _find_all():
    try:
        import usb.core
        import usb.util  # noqa: F401
    except ImportError:
        raise UsbUnavailable(NEED_USB)
    try:
        import libusb_package
        finder = libusb_package.find
    except ImportError:
        finder = usb.core.find
    out = []
    for vid, pid in ((VID, PID), (CY_VID, CY_PID)):
        try:
            out += list(finder(find_all=True, idVendor=vid, idProduct=pid) or [])
        except usb.core.NoBackendError:
            raise UsbUnavailable("libusb nicht gefunden / libusb not found")
    return out


def problem():
    try:
        _find_all()
    except UsbUnavailable as e:
        return str(e)
    return None


def device_string(d, idx):
    import usb.util
    try:
        return usb.util.get_string(d, idx) if idx else None
    except Exception:                                   # noqa: BLE001
        return None


def ram_laden(d, image, sleep=time.sleep):
    """C2-Image per 0xA0 in den RAM (CPU anhalten, Saetze in 16-Byte-Stuecken, CPU starten) - wie tools/mk1usb.py."""
    if d.idVendor == VID and d.bcdDevice == EIGEN_BCD:
        d.ctrl_transfer(0x40, 0x56, 0, 0, b"", timeout=1000)      # eigene Firmware: I2C-Abfrage vorher anhalten
        sleep(0.05)
    saetze, _ = mk1eeprom.c2_saetze(image)
    d.ctrl_transfer(0x40, 0xA0, 0xE600, 0, b"\x01", timeout=2000)
    for adr, daten in saetze:
        for k in range(0, len(daten), 16):
            d.ctrl_transfer(0x40, 0xA0, adr + k, 0, daten[k:k + 16], timeout=2000)
    try:
        d.ctrl_transfer(0x40, 0xA0, 0xE600, 0, b"\x00", timeout=2000)
    except OSError:
        pass                    # die Firmware laeuft schon und meldet sich ab; ob sie wirklich da ist, prueft open_dev


def _serial(d):
    f = getattr(d, "serial", None)                      # WinUSB-Geraet (mk1io.winusb)
    return f() if callable(f) else device_string(d, d.iSerialNumber)


def _dispose(d):
    try:
        import usb.util
        usb.util.dispose_resources(d)
    except Exception:                                   # noqa: BLE001
        pass


def open_mk1(firmware, log=print, sleep=time.sleep, wait=20.0):
    """libusb: (mk1eeprom.Mk1, Beschreibung) oder (None, None). firmware: eigenes C2-Image mit Platzhalter."""
    devs = _find_all()
    if not devs:
        return None, None
    return open_dev(devs[0], firmware, _find_all, log, sleep, wait)


def open_dev(d, firmware, find, log=print, sleep=time.sleep, wait=20.0, on_timeout=None):
    """Aus einem gefundenen Geraet d ein mk1eeprom.Mk1 machen: laeuft die eigene Firmware nicht schon, sie in den RAM
    laden und auf die Neuanmeldung warten. find() -> Liste der dann vorhandenen Geraete."""
    if d.idVendor == VID and d.bcdDevice == EIGEN_BCD:
        return mk1eeprom.Mk1(d), "Maschine MK1 - Re:Connect (bcdDevice 0x0010)"
    serie = _serial(d) if d.idVendor == VID else None
    serie = (serie or RAM_SERIE)[:16].ljust(16)
    was = "04B4:8613" if d.idVendor == CY_VID else "NI, bcdDevice %#06x" % d.bcdDevice
    log("MK1 (%s): eigene Firmware in den RAM laden, EEPROM bleibt unberührt / loading own firmware into RAM, EEPROM "
        "stays untouched ..." % was)
    ram_laden(d, mk1eeprom.bauen(firmware, serie), sleep)
    _dispose(d)
    sleep(2.5)
    for _ in range(max(1, int(wait / 0.5))):
        for d2 in find():
            if d2.idVendor == VID and d2.bcdDevice == EIGEN_BCD:
                return mk1eeprom.Mk1(d2), "eigene Firmware im RAM / own firmware in RAM"
        sleep(0.5)
    if on_timeout:
        on_timeout()
    raise OSError(0, "Die MK1 hat sich nach dem Laden in den RAM nicht neu gemeldet. USB kurz abziehen und erneut "
                     "versuchen. / The MK1 did not come back after loading into RAM. Unplug USB briefly and retry.")
