#!/usr/bin/env python3
"""Testwerkzeug für die eigene MK1-Firmware (läuft in WSL mit pyusb, Gerät per usbipd angebunden).

  status                 Debug-Request 0x53 (ab Firmware v5 kurz: Chip-Init, Warteschlange, I2C-Diagnose, verworfene Lesungen)  [nur bis v6: v7 hat 0x53 nicht mehr]
  chip                   letzte 29 Byte vom Zweit-Chip (0x51 an der Adresse aus firmware/build/main.rst; 0x55 entfällt ab v5)  [nur bis v6]
  peek <adr> [n]         XDATA lesen (0x51)  [nur bis v6]
  poke <adr> <wert>      XDATA schreiben (0x52) – entfällt ab Firmware v4 (Platz)
  led <idx> <wert>       LED setzen (per MIDI Kanal 3 CC; 0x54 entfällt ab v5), Wert 0..127
  lesen [s]              USB-MIDI von EP 0x86 mitlesen und anzeigen
  senden <b1> <b2> <b3>  ein MIDI-Ereignis (hex) an EP 0x02 senden, z. B. 90 24 7f
  i2cw <adr7> <hex..>    I2C schreiben (0x58), z. B. i2cw 23 13 01 06 ff f2
  i2cr <adr7> <n>        I2C lesen (0x59)
  display                Display-Pins/Reset wie FW 17 (0x5A)
  ledaus                 alle LEDs aus (0x5B) – entfällt ab Firmware v4 (Platz)
  lauflicht              alle LEDs nacheinander per MIDI (Kanal 3 CC) an und aus
Kein EEPROM-Zugriff.
"""
import sys
import time

import usb.core
import usb.util

VID, PID = 0x17CC, 0x0808


def map_adresse(name):
    """XDATA-Adresse einer Variablen aus dem Listing des letzten Baus (main.rst; muss zur Firmware im Gerät passen)."""
    import os, re
    plan = os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', 'firmware', 'build', 'main.rst')
    for z in open(plan):
        m = re.match(r'\s+([0-9A-F]{6})\s+\d+\s+(\w+):', z)
        if m and m.group(2) == name:
            return int(m.group(1), 16)
    raise SystemExit('%s nicht in %s' % (name, plan))


def geraet():
    d = usb.core.find(idVendor=VID, idProduct=PID)
    if d is None:
        sys.exit('Gerät nicht gefunden')
    if d.bcdDevice != 0x0010:
        sys.exit('läuft nicht die eigene Firmware (bcdDevice %#06x)' % d.bcdDevice)
    return d


def midi_oeffnen(d):
    for i in (0, 1):
        try:
            if d.is_kernel_driver_active(i):
                d.detach_kernel_driver(i)
        except (usb.core.USBError, NotImplementedError):
            pass
    try:
        aktiv = d.get_active_configuration().bConfigurationValue
    except usb.core.USBError:
        aktiv = None
    if aktiv != 1:
        d.set_configuration(1)
    usb.util.claim_interface(d, 1)
    return d


def vendor_in(d, rq, wv=0, wi=0, n=64):
    return bytes(d.ctrl_transfer(0xC0, rq, wv, wi, n, timeout=1000))


def vendor_out(d, rq, wv=0, wi=0):
    d.ctrl_transfer(0x40, rq, wv, wi, b'', timeout=1000)


NAMEN = {0x8: 'Note aus', 0x9: 'Note an', 0xB: 'CC'}


def zeige(p):
    for i in range(0, len(p) - 3, 4):
        cin, b1, b2, b3 = p[i] & 0xF, p[i + 1], p[i + 2], p[i + 3]
        if cin == 0 and b1 == 0:
            continue
        extra = ''
        if cin == 0xB:
            extra = '  (relativ %+d)' % (b3 - 64)
        print('%8.3f  %-8s Kanal %d  %3d  %3d%s' % (time.time() % 1000, NAMEN.get(cin, 'CIN %X' % cin),
                                                   (b1 & 0xF) + 1, b2, b3, extra), flush=True)


def main():
    if len(sys.argv) < 2:
        sys.exit(__doc__)
    c, a = sys.argv[1], sys.argv[2:]
    d = geraet()
    if c == 'status':
        s = vendor_in(d, 0x53, n=13)
        print('chip_init %d  qh %d qt %d' % tuple(s[:3]))
        print('I2CS beim Start %02X, nach Aufräumen %02X, aufgeräumt %d, jetzt %02X' % (s[3], s[4], s[5], s[9]))
        print('I2C-Fehler: Schritt %02X, I2CS dabei %02X, Fehlerzähler %d' % tuple(s[6:9]))
        print('Chip-Lesungen verworfen (Null oder verschoben): %d' % s[10])
        print('Pad-Proben (Zähler, läuft über): %d' % (s[11] | (s[12] << 8)))
    elif c == 'chip':
        s = vendor_in(d, 0x51, map_adresse('_chip'), 0, 29)
        print('ERP  ', s[:22].hex(' '))
        print('Tasten', s[22:28].hex(' '), ' Version', s[28])
    elif c == 'peek':
        adr = int(a[0], 16); n = int(a[1]) if len(a) > 1 else 16
        print(vendor_in(d, 0x51, adr, 0, n).hex(' '))
    elif c == 'poke':
        vendor_out(d, 0x52, int(a[0], 16), int(a[1], 16))
    elif c == 'i2cw':
        d.ctrl_transfer(0x40, 0x58, int(a[0], 16), 0, bytes(int(x, 16) for x in a[1:]), timeout=3000)
    elif c == 'i2cr':
        print(vendor_in(d, 0x59, int(a[0], 16), 0, int(a[1])).hex(' ') or '(nichts – Fehler, siehe status)')
    elif c == 'display':
        vendor_out(d, 0x5A)
    elif c == 'ledaus':
        vendor_out(d, 0x5B)
    elif c == 'led':
        midi_oeffnen(d)
        d.write(0x02, bytes([0x0B, 0xB2, int(a[0]), int(a[1])]), timeout=1000)
    elif c == 'lesen':
        dauer = float(a[0]) if a else 30
        midi_oeffnen(d)
        ende = time.time() + dauer
        while time.time() < ende:
            try:
                zeige(bytes(d.read(0x86, 512, timeout=200)))
            except usb.core.USBTimeoutError:
                pass
    elif c == 'senden':
        midi_oeffnen(d)
        b = [int(x, 16) for x in a]
        d.write(0x02, bytes([b[0] >> 4] + b), timeout=1000)
    elif c == 'lauflicht':
        midi_oeffnen(d)
        for n in range(58):
            d.write(0x02, bytes([0x0B, 0xB2, n, 127]), timeout=1000)
            time.sleep(0.08)
            d.write(0x02, bytes([0x0B, 0xB2, n, 0]), timeout=1000)
    else:
        sys.exit(__doc__)


if __name__ == '__main__':
    main()
