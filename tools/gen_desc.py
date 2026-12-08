#!/usr/bin/env python3
"""Erzeugt firmware/desc.h: USB-Deskriptoren der eigenen MK1-Firmware (USB-MIDI, Audio Class 1.0).

Endpunkte: EP2 OUT (MIDI vom Host), EP6 IN (MIDI zum Host), Bulk.
Seriennummer = Platzhalter 'SN-XXXXXXXXXXXXX' (16 Zeichen); mk1usb.py load bzw. der Image-Bau setzen die echte ein.
"""
import sys

VID, PID = 0x17CC, 0x0808
BCD_DEVICE = 0x0010          # < 0x0011 -> NI-Treiber lädt am Rechner weiterhin FW 17 in den RAM
MAX_POWER_MA = 400
HERSTELLER = 'Native Instruments'
PRODUKT = 'Maschine MK1'
SERIE = 'SN-XXXXXXXXXXXXX'


def le16(v): return [v & 0xFF, v >> 8]


def device():
    return [18, 1] + le16(0x0200) + [0, 0, 0, 64] + le16(VID) + le16(PID) + le16(BCD_DEVICE) + [1, 2, 3, 1]


def qualifier():
    return [10, 6] + le16(0x0200) + [0, 0, 0, 64, 1, 0]


def config(maxpkt, typ=2):
    ms = []
    ms += [6, 0x24, 2, 1, 1, 0]                    # MIDI IN Jack embedded, ID 1
    ms += [6, 0x24, 2, 2, 2, 0]                    # MIDI IN Jack external, ID 2
    ms += [9, 0x24, 3, 1, 3, 1, 2, 1, 0]           # MIDI OUT Jack embedded, ID 3 <- ext IN 2
    ms += [9, 0x24, 3, 2, 4, 1, 1, 1, 0]           # MIDI OUT Jack external, ID 4 <- emb IN 1
    ms += [9, 5, 0x02, 2] + le16(maxpkt) + [0, 0, 0]   # EP2 OUT bulk
    ms += [5, 0x25, 1, 1, 1]                       # -> emb IN jack 1
    ms += [9, 5, 0x86, 2] + le16(maxpkt) + [0, 0, 0]   # EP6 IN bulk
    ms += [5, 0x25, 1, 1, 3]                       # <- emb OUT jack 3
    ms_hdr = [7, 0x24, 1] + le16(0x0100) + le16(7 + len(ms))
    ac = [9, 4, 0, 0, 0, 1, 1, 0, 0]               # Interface 0: AudioControl
    ac += [9, 0x24, 1] + le16(0x0100) + le16(9) + [1, 1]
    msi = [9, 4, 1, 0, 2, 1, 3, 0, 0]              # Interface 1: MIDIStreaming
    body = ac + msi + ms_hdr + ms
    total = 9 + len(body)
    return [9, typ] + le16(total) + [2, 1, 0, 0x80, MAX_POWER_MA // 2] + body


def string(s):
    b = s.encode('utf-16le')
    return [2 + len(b), 3] + list(b)


SERIE_ADR = 0x3F80           # Seriennummer liegt ungepackt an fester Stelle (tools/mk1pack.py, firmware/stub.asm)


def carr(name, data):
    rows = ', '.join('0x%02X' % x for x in data)
    at = ' __at(0x%04X)' % SERIE_ADR if name == 'd_str3' else ''
    return 'static __code const unsigned char%s %s[%d] = { %s };\n' % (at, name, len(data), rows)


def main(out):
    parts = [
        ('d_device', device()), ('d_qual', qualifier()),
        ('d_cfg_hs', config(512)), ('d_cfg_fs', config(64)),
        # Other-Speed-Konfigurationen baut die Firmware zur Laufzeit aus d_cfg_* (Typ-Byte 7)
        ('d_str0', [4, 3, 0x09, 0x04]), ('d_str1', string(HERSTELLER)),
        ('d_str2', string(PRODUKT)), ('d_str3', string(SERIE)),
    ]
    with open(out, 'w') as f:
        f.write('/* erzeugt von tools/gen_desc.py – nicht von Hand ändern */\n')
        for n, d in parts:
            f.write(carr(n, d))
        f.write('#define BCD_DEVICE 0x%04X\n' % BCD_DEVICE)
        f.write('#define SERIE_ADR 0x%04X\n' % SERIE_ADR)
    for n, d in parts:
        print('%-9s %3d Byte' % (n, len(d)))


if __name__ == '__main__':
    main(sys.argv[1])
