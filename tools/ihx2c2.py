#!/usr/bin/env python3
"""Intel-HEX (SDCC) -> Cypress-C2-Image für FX2LP (EEPROM-/RAM-Ladeformat).

Aufbau: C2, VID, PID, DID (je LE16), Konfig-Byte; Sätze [Länge BE16][Adresse BE16][Daten];
Ende-Satz 0x8001 E600 00 (CPU starten). Sätze werden auf höchstens 1023 Byte begrenzt.

Prüft: Code liegt vollständig unter 0x3C00 (Deskriptor-Kopie liegt ab 0x3C00), Image <= --max Byte (EEPROM 8 KB).
Aufruf: ihx2c2.py <in.ihx> <out.iic> [--vid 17CC --pid 0808 --did 0010 --max 8192]
"""
import argparse
import hashlib
import sys


def lies_ihx(pfad):
    mem = {}
    for zeile in open(pfad):
        zeile = zeile.strip()
        if not zeile.startswith(':'):
            continue
        b = bytes.fromhex(zeile[1:])
        n, adr, typ = b[0], (b[1] << 8) | b[2], b[3]
        if (sum(b) & 0xFF) != 0:
            sys.exit('Prüfsummenfehler in %s' % zeile)
        if typ == 0:
            for i in range(n):
                mem[adr + i] = b[4 + i]
        elif typ == 1:
            break
        else:
            sys.exit('Satztyp %d nicht unterstützt' % typ)
    return mem


def bloecke(mem, maxlen=1023):
    adr = sorted(mem)
    out, start, buf = [], None, bytearray()
    for a in adr:
        if start is not None and a == start + len(buf) and len(buf) < maxlen:
            buf.append(mem[a])
        else:
            if start is not None:
                out.append((start, bytes(buf)))
            start, buf = a, bytearray([mem[a]])
    if start is not None:
        out.append((start, bytes(buf)))
    return out


def main():
    p = argparse.ArgumentParser()
    p.add_argument('ihx'); p.add_argument('out')
    p.add_argument('--vid', default='17CC'); p.add_argument('--pid', default='0808'); p.add_argument('--did', default='0010')
    p.add_argument('--konfig', default='40', help='Konfig-Byte (Bit 6 = I2C 400 kHz)')
    p.add_argument('--max', type=int, default=8192); p.add_argument('--code-ende', default='3C00')
    a = p.parse_args()
    mem = lies_ihx(a.ihx)
    if not mem:
        sys.exit('leeres HEX')
    hoechste = max(mem)
    if hoechste >= int(a.code_ende, 16):
        sys.exit('Code reicht bis %#06x – kollidiert mit Bereich ab %s' % (hoechste, a.code_ende))
    le = lambda h: bytes([int(h, 16) & 0xFF, int(h, 16) >> 8])
    img = bytearray([0xC2]) + le(a.vid) + le(a.pid) + le(a.did) + bytes([int(a.konfig, 16)])
    for start, daten in bloecke(mem):
        img += bytes([len(daten) >> 8, len(daten) & 0xFF, start >> 8, start & 0xFF]) + daten
    img += bytes([0x80, 0x01, 0xE6, 0x00, 0x00])
    if len(img) > a.max:
        sys.exit('Image %d Byte > %d' % (len(img), a.max))
    open(a.out, 'wb').write(img)
    print('%s: %d Byte, Code bis %#06x, %d Sätze, SHA-256 %s' % (a.out, len(img), hoechste, len(bloecke(mem)),
                                                               hashlib.sha256(img).hexdigest()))


if __name__ == '__main__':
    main()
