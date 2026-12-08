#!/usr/bin/env python3
"""Rendert das Startbild (links „Maschine“, rechts „Re:Connect“) mit einer TrueType-Schrift für firmware/splash.h.

Die Wörter werden in halber Auflösung abgelegt; die Firmware zeichnet jedes Pixel 2 x 2 (spart Platz im 8-KB-EEPROM).
Format je Wort (spaltenweise, packt sich am besten): Gruppen zu 3 Pixeln Breite; je Gruppe HB Bytes mit je zwei Zeilen
(hohes Halbbyte = gerade Zeile, niedriges = ungerade), je Halbbyte 3 Bit (Bit 2 = linkes Pixel).
Eine Gruppe ergibt am Display 6 Pixel = 2 Spaltenadressen (2B3P).

Schrift: die eigene Schrift aus tools/eigenschrift.py (frei weitergebbar). Mit --schrift DATEI.ttf laesst sich zum
Ausprobieren auch eine TrueType-Schrift nehmen (deren Lizenz beachten).
Aufruf: gen_splash.py <ausgabe.h> [--links T] [--rechts T] [--schrift S] [--schwelle N] [--vorschau bild.png]
"""
import argparse
import os

from PIL import Image, ImageDraw, ImageFont

HIER = os.path.dirname(os.path.abspath(__file__))
SCHRIFTEN = {
    'eigen': None,               # eigene Schrift tools/eigenschrift.py (frei weitergebbar)
}
SCHRIFT = SCHRIFTEN['eigen']
BREITE, HOEHE = 126, 30          # halbe Auflösung: 42 Gruppen = 84 Spaltenadressen, 60 Zeilen


SCHWELLE = 100


def rendern(text, hoehe, schwelle=None):   # 100: kräftiger, Doppelpunkt bleibt erhalten
    schwelle = SCHWELLE if schwelle is None else schwelle
    groesse = hoehe
    for _ in range(80):
        f = ImageFont.truetype(SCHRIFT, groesse)
        l, o, r, u = f.getbbox(text)
        if u - o <= hoehe:
            break
        groesse -= 1
    bild = Image.new('L', (r - l + 8, u - o + 4), 0)
    ImageDraw.Draw(bild).text((-l + 4, -o + 2), text, font=f, fill=255)
    bw = bild.point(lambda v: 255 if v >= schwelle else 0).convert('1')
    return bw.crop(bw.getbbox()), groesse


def passend(text):
    """größte Schrift, deren Bild in BREITE x HOEHE passt"""
    for h in range(HOEHE, 6, -1):
        bw, gr = rendern(text, h)
        if bw.size[0] <= BREITE and bw.size[1] <= HOEHE:
            return bw, gr
    raise ValueError('Text passt nicht: %r' % text)


def bild(text):
    """Wortbild (halbe Auflösung) in der gewählten Schrift -> (Bild, Schriftgröße bzw. Versalhöhe)"""
    if SCHRIFT is None:
        import eigenschrift
        bw = eigenschrift.wort(text)
        if bw.size[0] > BREITE or bw.size[1] > HOEHE:
            raise ValueError('Text passt nicht: %r (%d x %d)' % (text, bw.size[0], bw.size[1]))
        return bw, eigenschrift.H
    return passend(text)


def gruppen(bw):
    w, h = bw.size
    g = (w + 2) // 3
    px = bw.load()
    return [[sum((1 if k * 3 + i < w and px[k * 3 + i, y] else 0) << (2 - i) for i in range(3)) for k in range(g)]
            for y in range(h)], g


def spaltenweise(zeilen, g):
    hb = (len(zeilen) + 1) // 2
    z = zeilen + [[0] * g] * (len(zeilen) & 1)
    return bytes((z[y][k] << 4) | z[y + 1][k] for k in range(g) for y in range(0, 2 * hb, 2)), hb


def main():
    a = argparse.ArgumentParser()
    a.add_argument('out')
    a.add_argument('--links', default='Maschine')
    a.add_argument('--rechts', default='Re:Connect')
    a.add_argument('--vorschau')
    a.add_argument('--schrift', default='eigen', help="'eigen' oder Pfad zu einer .ttf")
    a.add_argument('--schwelle', type=int, default=100)
    x = a.parse_args()
    global SCHRIFT, SCHWELLE
    SCHRIFT, SCHWELLE = SCHRIFTEN.get(x.schrift, x.schrift), x.schwelle
    daten = bytearray()
    defs = []
    vorschau = Image.new('L', (520, 64), 255)
    for n, text in enumerate((x.links, x.rechts)):
        bw, gr = bild(text)
        zeilen, g = gruppen(bw)
        d, hb = spaltenweise(zeilen, g)
        defs.append('#define SPL%d_OFS %d\n#define SPL%d_G %d\n#define SPL%d_HB %d\n#define SPL%d_H %d\n'
                    % (n, len(daten), n, g, n, hb, n, len(zeilen)))
        daten += d
        groß = bw.convert('L').point(lambda v: 40 if v else 255).resize((bw.size[0] * 2, bw.size[1] * 2), Image.NEAREST)
        vorschau.paste(groß, (n * 265 + ((85 - 2 * g) // 2) * 3, (64 - 2 * len(zeilen)) // 2))
        print('%-12r Schriftgröße %d, Bild %d x %d (am Display %d x %d), %d Gruppen, %d Byte'
              % (text, gr, bw.size[0], bw.size[1], 2 * bw.size[0], 2 * bw.size[1], g, len(d)))
    if x.vorschau:
        vorschau.resize((1040, 128), Image.NEAREST).save(x.vorschau)
    with open(x.out, 'w', encoding='utf-8') as f:
        quelle = ('eigener Schrift tools/eigenschrift.py (frei weitergebbar)' if SCHRIFT is None else
                  '%s (Lizenz: ReadMe im selben Ordner)' % os.path.relpath(SCHRIFT, os.path.join(HIER, '..')).replace(os.sep, '/'))
        f.write('/* erzeugt von tools/gen_splash.py aus %s – nicht von Hand ändern */\n' % quelle)
        f.write(''.join(defs))
        f.write('static __code const u8 spl_bm[%d] = {\n' % len(daten))
        for i in range(0, len(daten), 16):
            f.write('    ' + ', '.join('0x%02X' % b for b in daten[i:i + 16]) + ',\n')
        f.write('};\n')


if __name__ == '__main__':
    main()
