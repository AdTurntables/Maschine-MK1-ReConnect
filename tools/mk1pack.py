#!/usr/bin/env python3
"""Packt die eigene MK1-Firmware (LZ-Bitstrom, Format in firmware/stub.asm) in ein C2-Image, das sich beim Start selbst entpackt.

Hintergrund: Das EEPROM hat 8 KB, der RAM des FX2 16 KB. Das C2-Image enthält
  0x0000      LJMP 0x3E00
  SRC..0x3DFF gepackte Firmware (endet direkt vor dem Entpacker)
  0x3E00      Entpacker (firmware/stub.asm)
  0x3F70      Parameter SRC hi/lo, ENDE hi/lo
  0x3F80      Seriennummer-Deskriptor ungepackt (Platzhalter, den mk1usb/mk1eeprom ersetzen)
Der Entpacker schreibt vorwärts ab 0x0000 in denselben RAM; die gepackten Daten liegen dahinter.
Geprüft wird hier: Nachrechnen des Entpackens im selben 16-KB-RAM (auch, dass nie ungelesene Daten überschrieben werden)
und optional der echte Entpacker im Simulator ucsim_51 (--simulator).

Aufruf: mk1pack.py <main.ihx> <stub.ihx> <aus.iic> [--simulator] [--max 8192]
Als Modul: entpacken(img) -> RAM nach dem Start (für Prüfwerkzeuge).
"""
import argparse
import hashlib
import re
import subprocess
import sys

RAM = 0x4000
STUB = 0x3E00
PARAM = 0x3F70
SERIE = 0x3F80
FENSTER, MINL, MAXL = 4096, 2, 255
STUB_A_SHA = 'd4a7ade115c08fa93c83cdc6ee5022e406e105be363d0c226c181ae0f9f7c0d0'   # Entpacker Format A (Image v3)


def lies_ihx(pfad):
    mem = {}
    for zeile in open(pfad):
        zeile = zeile.strip()
        if not zeile.startswith(':'):
            continue
        b = bytes.fromhex(zeile[1:])
        n, adr, typ = b[0], (b[1] << 8) | b[2], b[3]
        if (sum(b) & 0xFF) != 0:
            raise ValueError('Prüfsummenfehler: ' + zeile)
        if typ == 0:
            for i in range(n):
                mem[adr + i] = b[4 + i]
        elif typ == 1:
            break
    return mem


def gamma_bits(v):
    """Länge des Elias-Gamma-Codes für v >= 1."""
    return 2 * v.bit_length() - 1


def treffer_kosten(L, ab):
    return 1 + gamma_bits(L - 1) + (9 if ab <= 256 else 13)


def packen(d):
    """Optimale Zerlegung (kürzester Bitstrom), Format siehe stub.asm."""
    n = len(d)
    ketten = {}
    kand = [None] * n                    # je Position: Länge -> kleinster Abstand
    for i in range(n):
        best = {}
        if i + MINL <= n:
            for j in reversed(ketten.get(d[i:i + MINL], [])):
                if i - j > FENSTER:
                    break
                k = 0
                while k < MAXL and i + k < n and d[j + k] == d[i + k]:
                    k += 1
                for L in range(MINL, k + 1):
                    if L not in best:
                        best[L] = i - j
            ketten.setdefault(d[i:i + MINL], []).append(i)
        kand[i] = best
    K = [0] * (n + 1)
    wahl = [None] * n
    for i in range(n - 1, -1, -1):
        c, w = 9 + K[i + 1], None
        for L, ab in kand[i].items():
            kt = treffer_kosten(L, ab) + K[i + L]
            if kt < c:
                c, w = kt, (L, ab)
        K[i], wahl[i] = c, w
    bits = []

    def schreiben(v, nb):
        for q in range(nb - 1, -1, -1):
            bits.append((v >> q) & 1)
    i = 0
    while i < n:
        if wahl[i] is None:
            bits.append(1); schreiben(d[i], 8); i += 1
            continue
        L, ab = wahl[i]
        v = L - 1
        bits.append(0)
        schreiben(0, v.bit_length() - 1); schreiben(v, v.bit_length())
        if ab <= 256:
            bits.append(1); schreiben(ab - 1, 8)
        else:
            bits.append(0); schreiben(ab - 1, 12)
        i += L
    assert len(bits) == K[0]
    bits += [0] * (-len(bits) % 8)
    return bytes(int(''.join(map(str, bits[k:k + 8])), 2) for k in range(0, len(bits), 8))


def entpacken_ram(ram, src, ende):
    """Rechnet stub.asm nach (gleiche Reihenfolge der Zugriffe). Wirft, wenn ungelesene Daten überschrieben würden."""
    z, nbit, puf = 0, 0, 0

    def holen():
        nonlocal src
        b = ram[src]; src += 1
        return b

    def bit():
        nonlocal nbit, puf
        if nbit == 0:
            puf = holen(); nbit = 8
        nbit -= 1
        c = (puf >> 7) & 1
        puf = (puf << 1) & 0xFF
        return c

    def bits(nb):
        v = 0
        for _ in range(nb):
            v = (v << 1) | bit()
        return v

    def setzen(b):
        nonlocal z
        if z >= src and z < STUB:
            raise ValueError('Entpacken überschreibt ungelesene Daten bei %#06x' % z)
        ram[z] = b; z += 1

    while z != ende:
        if bit():
            setzen(bits(8))
        else:
            nz = 0
            while not bit():
                nz += 1
            v = (1 << nz) | bits(nz)
            L = (v + 1) & 0xFF or 256
            ab1 = bits(8) if bit() else bits(12)
            q = (z - ab1 - 1) & 0xFFFF
            for _ in range(L):
                setzen(ram[q]); q += 1
        if z > ende:
            raise ValueError('über das Ende hinaus entpackt')
    return ram


def entpacken_ram_a(ram, src, ende):
    """Altes Format A (LZSS mit Flag-Bytes, Länge 3..18, Entpacker 131 Byte) – steckt in EEPROM-Image v3.
    Nur noch zum Erkennen/Prüfen alter Images (z. B. EEPROM-Inhalt vor dem Überschreiben)."""
    z, bits, fl = 0, 0, 0

    def holen():
        nonlocal src
        b = ram[src]; src += 1
        return b

    def setzen(b):
        nonlocal z
        if z >= src and z < STUB:
            raise ValueError('Entpacken überschreibt ungelesene Daten bei %#06x' % z)
        ram[z] = b; z += 1

    while z != ende:
        if bits == 0:
            fl = holen(); bits = 8
        bits -= 1
        lit = fl & 1; fl >>= 1
        if lit:
            setzen(holen())
        else:
            b0 = holen(); b1 = holen()
            n = (b1 & 0x0F) + 3
            q = (z - (((b1 >> 4) << 8) | b0) - 1) & 0xFFFF
            for _ in range(n):
                setzen(ram[q]); q += 1
        if z > ende:
            raise ValueError('über das Ende hinaus entpackt')
    return ram


def c2_saetze(img):
    assert img[0] == 0xC2, 'kein C2-Image'
    o, out = 8, []
    while o < len(img):
        ln = (img[o] << 8) | img[o + 1]; adr = (img[o + 2] << 8) | img[o + 3]
        last = bool(ln & 0x8000); ln &= 0x7FFF
        if last:
            break
        out.append((adr, bytes(img[o + 4:o + 4 + ln]))); o += 4 + ln
    return out


def ist_gepackt(img):
    s = dict(c2_saetze(img))
    return s.get(0) == bytes([0x02, STUB >> 8, STUB & 0xFF]) and PARAM in s


def entpacken(img):
    """RAM-Inhalt (16 KB) nach dem Start eines gepackten Images, sonst einfach die geladenen Sätze."""
    ram = bytearray(RAM)
    for adr, daten in c2_saetze(img):
        ram[adr:adr + len(daten)] = daten
    if ist_gepackt(img):
        p = ram[PARAM:PARAM + 4]
        stub = dict(c2_saetze(img))[STUB]
        f = entpacken_ram_a if hashlib.sha256(stub).hexdigest() == STUB_A_SHA else entpacken_ram
        f(ram, (p[0] << 8) | p[1], (p[2] << 8) | p[3])
    return bytes(ram)


def zusammenbauen(prog, stub, serie, kopf):
    """prog = entpackte Firmware ab 0x0000, stub = Entpacker-Bytes ab 0x3E00, serie = Bytes ab 0x3F80, kopf = 8 C2-Kopfbytes."""
    ende = len(prog)
    gep = packen(prog)
    src = STUB - len(gep)
    if src < 3:
        raise ValueError('gepackte Firmware zu groß für den RAM')
    if STUB + len(stub) > PARAM:
        raise ValueError('Entpacker zu groß')
    saetze = [(0, bytes([0x02, STUB >> 8, STUB & 0xFF]))]
    for k in range(0, len(gep), 1023):
        saetze.append((src + k, gep[k:k + 1023]))
    saetze.append((STUB, bytes(stub)))
    saetze.append((PARAM, bytes([src >> 8, src & 0xFF, ende >> 8, ende & 0xFF])))
    if serie:
        saetze.append((SERIE, bytes(serie)))
    img = bytearray(kopf)
    for adr, daten in saetze:
        img += bytes([len(daten) >> 8, len(daten) & 0xFF, adr >> 8, adr & 0xFF]) + daten
    img += bytes([0x80, 0x01, 0xE6, 0x00, 0x00])
    if entpacken(bytes(img))[:ende] != prog:
        raise ValueError('Nachrechnen: entpackt ungleich Original')
    return bytes(img), gep, src


def bauen(main_ihx, stub_ihx, konfig=0x40, vid=0x17CC, pid=0x0808, did=0x0010):
    mem = lies_ihx(main_ihx)
    stub = lies_ihx(stub_ihx)
    code = {a: v for a, v in mem.items() if a < 0x3C00}
    extra = {a: v for a, v in mem.items() if a >= 0x3C00}
    if any(not (SERIE <= a < RAM) for a in extra) or (extra and min(extra) != SERIE):
        raise ValueError('Daten oberhalb 0x3C00 außerhalb des Seriennummer-Bereichs')
    if min(stub) != STUB or max(stub) >= PARAM:
        raise ValueError('Entpacker liegt nicht in %#06x..%#06x' % (STUB, PARAM))
    ende = max(code) + 1
    prog = bytes(code.get(i, 0) for i in range(ende))
    kopf = bytes([0xC2, vid & 0xFF, vid >> 8, pid & 0xFF, pid >> 8, did & 0xFF, did >> 8, konfig])
    img, gep, src = zusammenbauen(prog, bytes(stub[a] for a in range(STUB, max(stub) + 1)),
                                  bytes(extra[a] for a in range(SERIE, max(extra) + 1)) if extra else b'', kopf)
    return img, prog, gep, src, ende


def umpacken(img, prog):
    """Gepacktes Image mit geänderter Firmware neu packen (gleicher Entpacker, Seriennummer, Kopf) – für Tests."""
    s = dict(c2_saetze(img))
    return zusammenbauen(bytes(prog), s[STUB], s.get(SERIE, b''), bytes(img[:8]))[0]


def firmware(img):
    """Entpackte Firmware (0x0000..ENDE-1) eines gepackten Images."""
    p = dict(c2_saetze(img))[PARAM]
    return entpacken(img)[:(p[2] << 8) | p[3]]


def simulator(img, prog):
    """Echten Entpacker in ucsim_51 laufen lassen (Code = ROM, Daten = XRAM; beim FX2 ist beides derselbe RAM)."""
    s = dict(c2_saetze(img))
    p = s[PARAM]
    src, ende = (p[0] << 8) | p[1], (p[2] << 8) | p[3]
    cmd = []
    for adr, daten in c2_saetze(img):
        if adr in (0, STUB):
            continue
        for k in range(0, len(daten), 16):
            cmd.append('set memory xram 0x%04x %s' % (adr + k, ' '.join('0x%02x' % b for b in daten[k:k + 16])))
    stub = s[STUB]
    for k in range(0, len(stub), 16):
        cmd.append('set memory rom 0x%04x %s' % (STUB + k, ' '.join('0x%02x' % b for b in stub[k:k + 16])))
    cmd += ['set memory rom 0x0000 0x80 0xfe', 'break 0x0000', 'pc 0x%04x' % STUB, 'run',
            'dump xram 0x0000 0x%04x 16' % (ende - 1), 'quit']
    r = subprocess.run(['ucsim_51', '-t', '8052', '-X', '48M'], input='\n'.join(cmd) + '\n',
                       capture_output=True, text=True, timeout=600)
    mem = bytearray(ende)
    gesehen = 0
    for z in r.stdout.splitlines():
        m = re.match(r'^\s*0x([0-9a-fA-F]{4,})((?:\s+[0-9a-fA-F]{2}){1,16})', z)
        if m:
            a = int(m.group(1), 16)
            for i, h in enumerate(m.group(2).split()):
                if a + i < ende:
                    mem[a + i] = int(h, 16); gesehen += 1
    if gesehen < ende:
        raise ValueError('Simulator: nur %d von %d Byte gelesen\n%s' % (gesehen, ende, r.stdout[-2000:]))
    if bytes(mem) != prog:
        i = next(k for k in range(ende) if mem[k] != prog[k])
        raise ValueError('Simulator: entpackt ungleich Original ab %#06x' % i)
    return True


def main():
    a = argparse.ArgumentParser()
    a.add_argument('ihx'); a.add_argument('stub'); a.add_argument('out')
    a.add_argument('--max', type=int, default=8192); a.add_argument('--simulator', action='store_true')
    x = a.parse_args()
    img, prog, gep, src, ende = bauen(x.ihx, x.stub)
    print('Firmware %d Byte -> gepackt %d Byte (%.0f %%), liegt %#06x..0x3DFF, entpackt 0x0000..%#06x'
          % (len(prog), len(gep), 100.0 * len(gep) / len(prog), src, ende - 1))
    print('Nachrechnen im RAM: gleich')
    if x.simulator:
        simulator(img, prog)
        print('Simulator ucsim_51: Entpacker liefert dieselben %d Byte' % ende)
    if len(img) > x.max:
        sys.exit('Image %d Byte > %d' % (len(img), x.max))
    open(x.out, 'wb').write(img)
    print('%s: %d Byte (frei %d), SHA-256 %s' % (x.out, len(img), x.max - len(img), hashlib.sha256(img).hexdigest()))


if __name__ == '__main__':
    main()
