#!/usr/bin/env python3
"""Maschine MK1 (17CC:0808, Cypress FX2LP) – Werkzeug für WSL + pyusb (Gerät per usbipd durchgereicht).

Befehle:
  info                      Deskriptoren und Strings (nur lesen)
  load <image.iic>          C2-Image per 0xA0 in den RAM laden (wie NIs Treiber; kein EEPROM-Schreiben).
                            Seriennummer des Geräts wird wie bei NI in den Platzhalter eingesetzt.
                            Nur Images aus der Whitelist (SHA-256) oder mit --eigenes.
  devinfo                   EP1-Befehl 0x01 (nur mit FW 17 im RAM)
  eeprom-read <datei> [--groesse N]   EEPROM (I²C 0x51, 2-Byte-Adresse) über EP1-Befehl 0 lesen (FW 17 im RAM)
  watch [sekunden]          Auto-Meldungen (Tasten/Encoder) und EP4 (Pads) mitschneiden -> JSON-Zeilen

Schreibende EEPROM-Befehle gibt es hier absichtlich nicht.
"""
import sys, time, struct, hashlib, json, argparse
import usb.core, usb.util

VID, PID = 0x17CC, 0x0808
WHITELIST = {  # SHA-256 der C2-Images, die ohne --eigenes geladen werden dürfen
    'cc137643459bd0d18248cb33ff54816d62cf78477f2f0a88e94728f4d7839310': 'NI FW 17 (Treiberpakete 2.6.0–3.0.1)',
}
PLATZHALTER = 'SN-XXXXXXXXXXXXX'


def finde(timeout=0.0):
    t0 = time.time()
    while True:
        d = usb.core.find(idVendor=VID, idProduct=PID)
        if d is not None or time.time() - t0 >= timeout:
            return d
        time.sleep(0.25)


def string(d, idx):
    try:
        return usb.util.get_string(d, idx) if idx else None
    except Exception as e:
        return '<%s>' % e


def cmd_info(a):
    d = finde()
    if d is None: sys.exit('Gerät nicht gefunden (usbipd attach?)')
    print('bcdDevice %#06x  Klasse %02x/%02x/%02x  bcdUSB %#06x  Geschwindigkeit %s' % (
        d.bcdDevice, d.bDeviceClass, d.bDeviceSubClass, d.bDeviceProtocol, d.bcdUSB, d.speed))
    print('Hersteller %r  Produkt %r  Serie %r' % (string(d, d.iManufacturer), string(d, d.iProduct), string(d, d.iSerialNumber)))
    for cfg in d:
        print('Konfiguration %d  MaxPower %d mA  Attr %#04x' % (cfg.bConfigurationValue, cfg.bMaxPower * 2, cfg.bmAttributes))
        for intf in cfg:
            print('  Interface %d Alt %d  Klasse %02x/%02x/%02x  %s' % (intf.bInterfaceNumber, intf.bAlternateSetting,
                  intf.bInterfaceClass, intf.bInterfaceSubClass, intf.bInterfaceProtocol, string(d, intf.iInterface)))
            for ep in intf:
                print('    EP %#04x  Attr %#04x  MaxPacket %d  Interval %d' % (ep.bEndpointAddress, ep.bmAttributes, ep.wMaxPacketSize, ep.bInterval))


def c2_saetze(img):
    assert img[0] == 0xC2, 'kein C2-Image'
    o = 8; out = []
    while o < len(img):
        ln = (img[o] << 8) | img[o + 1]; adr = (img[o + 2] << 8) | img[o + 3]
        last = bool(ln & 0x8000); ln &= 0x7FFF
        out.append((adr, img[o + 4:o + 4 + ln], last)); o += 4 + ln
        if last: break
    return out


def cpucs(d, wert):
    d.ctrl_transfer(0x40, 0xA0, 0xE600, 0, bytes([wert]), timeout=2000)


def cmd_load(a):
    img = bytearray(open(a.image, 'rb').read())
    h = hashlib.sha256(img).hexdigest()
    if h not in WHITELIST and not a.eigenes:
        sys.exit('Image %s nicht in der Whitelist (ggf. --eigenes)' % h)
    print('Image:', WHITELIST.get(h, 'eigenes'), h[:16])
    d = finde()
    if d is None: sys.exit('Gerät nicht gefunden')
    serie = string(d, d.iSerialNumber) or ''
    ph = PLATZHALTER.encode('utf-16le')
    if ph in img:
        if len(serie) != len(PLATZHALTER):
            sys.exit('Seriennummer %r hat nicht 16 Zeichen – Abbruch' % serie)
        i = img.find(ph); img[i:i + len(ph)] = serie.encode('utf-16le')
        print('Seriennummer eingesetzt:', repr(serie))
    print('vorher bcdDevice %#06x' % d.bcdDevice)
    if d.bcdDevice == 0x0010:                    # eigene Firmware: I2C-Polling anhalten, sonst hängt der Zweit-Chip
        d.ctrl_transfer(0x40, 0x56, 0, 0, b'', timeout=1000); time.sleep(0.05)
    elif d.bcdDevice == 0x0011:
        print('Achtung: FW 17 läuft – Anhalten mitten in einer Chip-Lesung kann den I2C-Bus blockieren (dann aus-/einstecken)')
    cpucs(d, 1)                                  # CPU anhalten
    n = 0
    for adr, daten, last in c2_saetze(bytes(img)):
        if last: break
        for k in range(0, len(daten), 16):        # wie NIs Treiber: 16-Byte-Stücke
            d.ctrl_transfer(0x40, 0xA0, adr + k, 0, daten[k:k + 16], timeout=2000); n += 1
    cpucs(d, 0)                                  # Start
    print('%d Pakete geschrieben, CPU gestartet – warte auf Neuanmeldung' % n)
    usb.util.dispose_resources(d)
    time.sleep(2.5)
    for _ in range(40):
        d2 = finde()
        if d2 is not None and d2.bcdDevice != d.bcdDevice:
            print('neu angemeldet: bcdDevice %#06x' % d2.bcdDevice); return
        time.sleep(0.5)
    print('Gerät nicht wieder gesehen (usbipd: attach --auto-attach nötig?)')


class Ep1:
    def __init__(self, alt=0):
        self.d = finde()
        if self.d is None: sys.exit('Gerät nicht gefunden')
        if self.d.bcdDevice != 0x0011: sys.exit('Nicht FW 17 im RAM (bcdDevice %#06x) – erst load' % self.d.bcdDevice)
        try:
            if self.d.is_kernel_driver_active(0): self.d.detach_kernel_driver(0)
        except Exception: pass
        try:
            aktiv = self.d.get_active_configuration().bConfigurationValue
        except usb.core.USBError:
            aktiv = None
        if aktiv != 1:
            self.d.set_configuration(1)
        self.d.set_interface_altsetting(0, alt)
        # Datenumschaltung auf beiden Seiten zurücksetzen (FW 17: CLEAR_FEATURE -> TOGCTL, Code 0x04E9)
        for ep in ((0x01, 0x81) if alt == 0 else (0x01, 0x81, 0x84, 0x08)):
            self.d.clear_halt(ep)
        # alte Antworten verwerfen
        while True:
            try: self.d.read(0x81, 64, timeout=50)
            except usb.core.USBTimeoutError: break

    def cmd(self, data, timeout=1000):
        self.d.write(0x01, bytes(data), timeout=timeout)
        r = bytes(self.d.read(0x81, 64, timeout=timeout))
        if r[0] != data[0]:
            raise RuntimeError('Antwort auf %#x unerwartet: %s' % (data[0], r.hex()))
        return r


def cmd_devinfo(a):
    e = Ep1()
    r = e.cmd([0x01])
    names = ['fw_version', 'hw_subtype', 'num_erp', 'num_analog_in', 'num_digital_in', 'num_digital_out',
             'num_analog_audio_out', 'num_analog_audio_in', 'num_digital_audio_out', 'num_digital_audio_in',
             'num_midi_out', 'num_midi_in', 'data_alignment']
    v = [struct.unpack_from('<H', r, 1)[0]] + list(r[3:15])
    print(r.hex(' ')); print(dict(zip(names, v)))


def i2c_lesen(e, adr7, n):
    r = e.cmd([0x00, (adr7 << 1) | 1, n, 0])
    if r[1] != 0: raise RuntimeError('I2C-Lesefehler Status %d' % r[1])
    return r[2:2 + n]


def i2c_adresse_setzen(e, adr7, wort):
    # Nur Adresszeiger setzen (2 Adressbytes, ohne Stop, ohne Daten) – schreibt nichts in eine 2-Byte-EEPROM.
    r = e.cmd([0x00, adr7 << 1, 2, 1, wort >> 8, wort & 0xFF])
    if r[1] != 0: raise RuntimeError('I2C-Adressfehler Status %d bei %#06x' % (r[1], wort))


def cmd_eeprom_read(a):
    e = Ep1()
    # 1) Anwesenheit 0x51 nur mit „current address read“ prüfen (kein Schreibzugriff)
    probe = i2c_lesen(e, 0x51, 1)
    print('0x51 antwortet, aktuelles Byte', probe.hex())
    out = bytearray()
    blk = 32
    for adr in range(0, a.groesse, blk):
        i2c_adresse_setzen(e, 0x51, adr)
        out += i2c_lesen(e, 0x51, blk)
        if adr % 0x1000 == 0: print('  %#06x' % adr, flush=True)
    open(a.datei, 'wb').write(out)
    print('gelesen %d Byte -> %s  SHA-256 %s' % (len(out), a.datei, hashlib.sha256(out).hexdigest()))
    # Größe über Spiegelung bestimmen
    for g in (0x800, 0x1000, 0x2000, 0x4000, 0x8000):
        if g < len(out) and out[g:g + 0x800] == out[0:0x800] and out[:g] == out[g:2 * g][:g]:
            print('Inhalt wiederholt sich ab %#x -> EEPROM vermutlich %d KB' % (g, g // 1024)); break


def cmd_watch(a):
    e = Ep1(alt=1)
    d = e.d
    e.d.write(0x01, bytes([0x0B, 1, 10, 5]))      # Auto-Meldungen wie Linux-caiaq
    t_end = time.time() + a.sekunden
    t0 = time.time(); letzte = {}
    while time.time() < t_end:
        for ep, n in ((0x81, 64), (0x84, 512)):
            try:
                r = bytes(d.read(ep, n, timeout=20))
            except usb.core.USBTimeoutError:
                continue
            # Pads: jedes 16-Bit-Wort = Pad-Nr<<12 | Druck; nur Änderungen je Pad protokollieren
            if ep == 0x84:
                for k in range(0, len(r) - 1, 2):
                    w = r[k] | (r[k + 1] << 8); pad, druck = w >> 12, w & 0xFFF
                    if abs(druck - letzte.get(pad, 0)) >= 24 or (druck == 0) != (letzte.get(pad, 0) == 0):
                        letzte[pad] = druck
                        print(json.dumps({'t': round(time.time() - t0, 3), 'pad': pad, 'druck': druck}), flush=True)
            else:
                print(json.dumps({'t': round(time.time() - t0, 3), 'ep': hex(ep), 'hex': r.hex()}), flush=True)
    e.d.write(0x01, bytes([0x0B, 0, 0, 0]))


def main():
    p = argparse.ArgumentParser()
    s = p.add_subparsers(dest='c', required=True)
    s.add_parser('info')
    l = s.add_parser('load'); l.add_argument('image'); l.add_argument('--eigenes', action='store_true')
    s.add_parser('devinfo')
    r = s.add_parser('eeprom-read'); r.add_argument('datei'); r.add_argument('--groesse', type=lambda x: int(x, 0), default=0x10000)
    w = s.add_parser('watch'); w.add_argument('sekunden', type=float, nargs='?', default=10)
    a = p.parse_args()
    {'info': cmd_info, 'load': cmd_load, 'devinfo': cmd_devinfo, 'eeprom-read': cmd_eeprom_read, 'watch': cmd_watch}[a.c](a)


if __name__ == '__main__':
    main()
