#!/usr/bin/env python3
"""„ReConnect“-Schrift: eigene Schrift für das Startbild der MK1-Firmware (eigenes Werk, frei weitergebbar).

Schmale, kräftige Großbuchstaben mit stark abgeschrägten Ecken und leichter Schräglage. Die Buchstaben sind Vektorformen
(Vielecke in Pixel-Einheiten der halben Auflösung), werden 8-fach überabgetastet gezeichnet und auf 1 Bit gerundet – so
bleiben alle Striche gleich stark. Entworfen 06.12.2026; eine Trennlinie im unteren Drittel (STREIFEN) wurde verworfen – sie bleibt als
Einstellung, ist aber aus.
Lizenz: eigenes Werk für das Projekt – frei weitergebbar (z. B. unter derselben Lizenz wie die Firmware).

Nur die Zeichen, die das Startbild braucht: A C E H I M N O R S T :

Als Modul: wort(text) -> PIL-Bild (Modus '1'), Höhe H, Breite je nach Text.
Aufruf: eigenschrift.py <vorschau.png> [TEXT ...]
"""
import sys

from PIL import Image, ImageDraw

H = 28            # Versalhöhe (halbe Auflösung; am Display doppelt = 56 von 64 Zeilen)
T = 3.4           # Strichstärke
K = 4.5           # Abschrägung der Außenecken
ABSTAND = 2       # Pixel zwischen Buchstaben
SCHRAEG = 0.18    # Pixel nach rechts je Zeile von unten
STREIFEN = ()     # Zeilen, die als Trennlinie ausgeschnitten werden (z. B. (19,)); aus
UEBER = 8         # Überabtastung
M = H / 2         # Mitte (Querstriche)


def ach(x0, y0, x1, y1, k):
    """Achteck (Rechteck mit abgeschrägten Ecken)"""
    return [(x0 + k, y0), (x1 - k, y0), (x1, y0 + k), (x1, y1 - k), (x1 - k, y1), (x0 + k, y1), (x0, y1 - k), (x0, y0 + k)]


def rect(x0, y0, x1, y1):
    return [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]


# Jeder Buchstabe: (Breite, [(Füllwert, Vieleck), ...]) – Füllwert 1 = Tinte, 0 = ausschneiden (in dieser Reihenfolge)
def buchstaben():
    w = 11
    i0, i1 = T, w - T                      # Innenkanten der Stämme
    g = {}
    g['O'] = (w, [(1, ach(0, 0, w, H, K)), (0, ach(i0, T, i1, H - T, K - 1.6))])
    g['C'] = (w, g['O'][1] + [(0, rect(i1 - 0.5, M - 2.6, w + 1, M + 2.6))])
    g['E'] = (w, [(1, [(K, 0), (w, 0), (w, T), (T, T), (T, M - T / 2), (w - 2, M - T / 2), (w - 2, M + T / 2),
                       (T, M + T / 2), (T, H - T), (w, H - T), (w, H), (K, H), (0, H - K), (0, K)])])
    g['H'] = (w, [(1, rect(0, 0, T, H)), (1, rect(i1, 0, w, H)), (1, rect(0, M - T / 2, w, M + T / 2))])
    g['I'] = (T + 0.6, [(1, rect(0, 0, T + 0.6, H))])
    g['T'] = (w, [(1, rect(0, 0, w, T)), (1, rect(w / 2 - T / 2 - 0.2, 0, w / 2 + T / 2 + 0.2, H))])
    g['N'] = (w, [(1, rect(0, 0, T, H)), (1, rect(i1, 0, w, H)), (1, [(0, 0), (T + 0.4, 0), (w, H), (w - T - 0.4, H)])])
    mw = 13.5
    g['M'] = (mw, [(1, rect(0, 0, T, H)), (1, rect(mw - T, 0, mw, H)),
                   (1, [(0, 0), (T + 0.3, 0), (mw / 2 + T / 2, M + 1), (mw / 2 - T / 2, M + 1)]),
                   (1, [(mw, 0), (mw - T - 0.3, 0), (mw / 2 - T / 2, M + 1), (mw / 2 + T / 2, M + 1)])])
    g['A'] = (w, [(1, [(K + 1, 0), (w - K - 1, 0), (w, K + 1), (w, H), (i1, H), (i1, M + T / 2), (i0, M + T / 2), (i0, H), (0, H), (0, K + 1)]),
                  (0, [(i0 + 1, T), (i1 - 1, T), (i1, T + 1), (i1, M - T / 2), (i0, M - T / 2), (i0, T + 1)])])
    g['R'] = (w, [(1, [(0, 0), (w - K, 0), (w, K), (w, M + T / 2 - K), (w - K, M + T / 2), (0, M + T / 2)]),
                  (0, [(i0, T), (i1 - 1, T), (i1, T + 1), (i1, M - T / 2 - 1), (i1 - 1, M - T / 2), (i0, M - T / 2)]),
                  (1, rect(0, 0, T, H)),
                  (1, [(w - T - 3.2, M + T / 2 - 0.5), (w - 3.0, M + T / 2 - 0.5), (w, H), (w - T - 0.2, H)])])
    g['S'] = (w, [(1, [(K, 0), (w, 0), (w, T), (T, T), (T, M - T / 2), (w - K, M - T / 2), (w, M - T / 2 + K), (w, H - K),
                       (w - K, H), (0, H), (0, H - T), (i1, H - T), (i1, M + T / 2), (K, M + T / 2), (0, M + T / 2 - K), (0, K)])])
    g[':'] = (T, [(1, rect(0, H * 0.25, T, H * 0.25 + T)), (1, rect(0, H * 0.72 - T, T, H * 0.72))])
    g[' '] = (5, [])
    return g


GLYPHEN = buchstaben()


def wort(text):
    text = text.upper()
    breite = sum(GLYPHEN[c][0] for c in text) + ABSTAND * (len(text) - 1)
    rand = int(SCHRAEG * H) + 2
    bw, bh = int(breite + rand + 2), H
    gross = Image.new('L', (bw * UEBER, bh * UEBER), 0)
    d = ImageDraw.Draw(gross)
    x = 0.0
    for c in text:
        w, formen = GLYPHEN[c]
        for wert, eck in formen:
            pts = []
            for px, py in eck:
                sx = x + px + SCHRAEG * (H - py)       # Schräglage: oben weiter rechts
                pts.append((sx * UEBER, py * UEBER))
            d.polygon(pts, fill=255 if wert else 0)
        x += w + ABSTAND
    klein = gross.resize((bw, bh), Image.BOX)
    bild = klein.point(lambda v: 255 if v >= 128 else 0).convert('1')
    px = bild.load()
    for y in STREIFEN:
        if y < bh:
            for xx in range(bw):
                px[xx, y] = 0
    return bild.crop(bild.getbbox())


def main():
    aus = sys.argv[1]
    texte = sys.argv[2:] or ['Maschine', 'Re:Connect']
    bilder = [wort(t) for t in texte]
    gesamt = Image.new('L', (max(b.size[0] for b in bilder) + 8, sum(b.size[1] + 6 for b in bilder) + 4), 255)
    y = 4
    for b in bilder:
        gesamt.paste(b.convert('L').point(lambda v: 30 if v else 255), (4, y))
        print('%-12s %d x %d' % (texte[bilder.index(b)], b.size[0], b.size[1]))
        y += b.size[1] + 6
    gesamt.resize((gesamt.size[0] * 6, gesamt.size[1] * 6), Image.NEAREST).save(aus)


if __name__ == '__main__':
    main()
