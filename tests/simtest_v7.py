#!/usr/bin/env python3
"""Simulator-Test der v7-Firmware-Routinen (in WSL: python3 tests/simtest_v7.py).

Übersetzt firmware/simtest.c (bindet main.c mit SIMTEST ein) mit SDCC, lässt es in ucsim_51 laufen und vergleicht den
Speicher danach mit dem erwarteten Verhalten: Standardbelegung, MIDI von Tasten/Pads/Umschaltern/Programmwechsel,
Reglerarten (relativ, absolut mit Grenzen, Zweierkomplement, aus), LED-Rückmeldung vom Host, SysEx Seite schreiben/lesen
(inkl. abgelehnter Seiten und fremder Kennung), Belegung aus dem EEPROM laden und bei falscher Prüfsumme verwerfen.
Die Erwartung der Standardbelegung kommt aus tools/reedit/mk1cfg.py (eine Quelle für Editor und Test).
"""
import os
import re
import subprocess
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HIER)
FW = os.path.join(ROOT, 'firmware')
AUS = os.path.join(ROOT, 'work', 'simtest')
sys.path.insert(0, os.path.join(ROOT, 'tools', 'reedit'))
import mk1cfg  # noqa: E402


def bauen():
    os.makedirs(AUS, exist_ok=True)
    r = subprocess.run(['sdcc', '-mmcs51', '--model-small', '--std-c99', '--opt-code-size', '--code-loc', '0x0000',
                        '--code-size', '0x6000', '--xram-loc', '0x3000', '--xram-size', '0x0C00', '--iram-size', '256',
                        '-o', AUS + '/', 'simtest.c'], cwd=FW, capture_output=True, text=True)
    if r.returncode:
        sys.exit('SDCC:\n' + r.stdout + r.stderr)
    m = re.search(r'C:\s+([0-9A-F]{8})\s+_sim_ende\b', open(os.path.join(AUS, 'simtest.map')).read())
    return int(m.group(1), 16)


def lesen(text, start, n):
    mem = {}
    for z in text.splitlines():
        m = re.match(r'^\s*0x([0-9a-fA-F]{4,})((?:\s+[0-9a-fA-F]{2}){1,16})', z)
        if m:
            a = int(m.group(1), 16)
            for i, h in enumerate(m.group(2).split()):
                mem[a + i] = int(h, 16)
    fehlt = [a for a in range(start, start + n) if a not in mem]
    if fehlt:
        raise ValueError('Simulator: %d Byte ab %#x fehlen' % (len(fehlt), fehlt[0]))
    return bytes(mem[a] for a in range(start, start + n))


def laufen(ende):
    cmd = ['break 0x%04x' % ende, 'run', 'dump xram 0x6000 0x67ff 16', 'dump xram 0x3b00 0x3bff 16',
           'dump xram 0x9f60 0x9fff 16', 'dump xram 0x7000 0x703f 16', 'quit']
    r = subprocess.run(['ucsim_51', '-t', '8052', '-X', '48M', os.path.join(AUS, 'simtest.ihx')],
                       input='\n'.join(cmd) + '\n', capture_output=True, text=True, timeout=600)
    o = r.stdout
    return lesen(o, 0x6000, 2048), lesen(o, 0x3b00, 256), lesen(o, 0x9f60, 160), lesen(o, 0x7000, 64)


def pakete(blk):
    n = blk[255] // 4
    return [tuple(blk[i * 4:i * 4 + 4]) for i in range(n)]


def sysex_antwort(seite, daten):
    m = [0xF0, 0x7D, 0x4D, 0x31, 0x02, seite] + [x for b in daten for x in (b >> 4, b & 15)] + [0xF7]
    p = [(0x04, m[i], m[i + 1], m[i + 2]) for i in range(0, 69, 3)]
    return p + [(0x06, m[69], 0xF7, 0)]


def main():
    ende = bauen()
    erg, seite3b, ee, led = laufen(ende)
    fehler = []

    def gleich(name, ist, soll):
        if ist != soll:
            fehler.append('%s:\n  ist  %r\n  soll %r' % (name, ist, soll))

    std = mk1cfg.to_bytes(mk1cfg.default_mapping())
    gleich('Standardbelegung (cfg_laden, EEPROM leer) = mk1cfg.default_mapping (ohne Prüfbyte)', erg[256:256 + 159], std[:159])
    gleich('Prüfbyte im RAM (Standard: 0)', erg[256 + 159], 0)
    soll1 = [(0x09, 0x91, 0, 127), (0x08, 0x81, 0, 0),               # MUTE
             (0x09, 0x90, 36, 100), (0x08, 0x80, 36, 0),             # Pad 1
             (0x0B, 0xB3, 70, 127), (0x0B, 0xB3, 70, 0),             # Umschalter CC 70 Kanal 4: an, aus
             (0x0C, 0xC0, 5, 0),                                     # Programmwechsel (beim Loslassen nichts)
             (0x0B, 0xB0, 20, 66), (0x0B, 0xB2, 21, 67), (0x0B, 0xB0, 22, 0x7F),
             (0x0B, 0xB2, 21, 127), (0x0B, 0xB0, 23, 0)]
    gleich('MIDI zum Host (Teil 1)', pakete(erg[0:256]), soll1)
    gleich('LED Pad 1 an/aus, Umschalter an/aus', list(erg[420:424]), [50, 0, 63, 0])
    gleich('Reglerwerte kv', list(erg[424:435]), [66, 127, 63, 0, 69, 64, 64, 64, 64, 64, 64])
    gleich('LED-Rückmeldung (MUTE, roh 57, Pad an/aus, CC 70 Kanal 4)', list(erg[435:440]), [50, 10, 63, 0, 63])
    seite1 = bytes(range(0x10, 0x30))
    gleich('SysEx-Antworten (Seite 1 geschrieben, Seite 4 gelesen, Rest abgelehnt)', pakete(erg[512:768]),
           sysex_antwort(1, seite1) + sysex_antwort(4, b'\xff' * 32))
    ee1 = erg[1024:1184]
    gleich('EEPROM Seite 1 nach dem Schreiben', ee1[32:64], seite1)
    gleich('EEPROM sonst unberührt', ee1[:32] + ee1[64:], b'\xff' * 128)
    gleich('cfg Seite 1 übernommen', erg[1184:1216], seite1)
    gueltig = bytearray(std)
    gueltig[mk1cfg.C_EL + 84] = 0x91; gueltig[mk1cfg.C_EL + 85] = 60
    gueltig[159] = (-sum(gueltig[:159])) & 0xFF
    gleich('gültige Belegung geladen', erg[768:928], bytes(gueltig))
    gleich('falsche Prüfsumme -> Standard (Pad 1)', list(erg[930:932]), [0x01, 36])

    def an_aus(el, vel):                         # Standardbelegung: Note an/aus des Elements el
        b, n = std[mk1cfg.C_EL + 2 * el], std[mk1cfg.C_EL + 2 * el + 1]
        assert b & 3 == 1, 'Element %d ist in der Standardbelegung keine Note' % el
        return (0x09, 0x90 | b >> 4, n, vel), (0x08, 0x80 | b >> 4, n, 0)
    p_an, p_aus = an_aus(42, 99)
    t0_an, t0_aus = an_aus(0, 127)
    t1_an, t1_aus = an_aus(1, 127)
    gleich('echte Wege: Pad über pad_probe, zwei Tasten gleichzeitig über chip_poll', pakete(erg[1280:1536]),
           [p_an, p_aus, t0_an, t1_an, t0_aus, t1_aus])
    gleich('Pad-Zustand nach Drücken (0x80) / Loslassen (0), Tastenstand am Ende', list(erg[1272:1275]), [0x80, 0, 0])
    gleich('seq_modus an/aus: seq_an, Pakete (16 Noten aus + SHIFT aus / 16)', list(erg[1275:1279]),
           [1, 17 * 4, 0, 16 * 4])

    if fehler:
        print('FEHLER (%d):' % len(fehler))
        print('\n'.join(fehler))
        sys.exit(1)
    print('Simulator-Test v7: alle %d Prüfungen gleich' % 15)


if __name__ == '__main__':
    main()
