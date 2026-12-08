"""Baut Re:Edit MK1 als eigenstaendiges Windows-Programm: dist/ReEditMK1.exe (eine Datei, kein Python noetig).

  py -3 tools/reedit/baue_exe.py          (braucht im Windows-Python: pyinstaller; pillow fuer das Symbol)

Eingefroren werden reedit.py und mk1cfg.py; Oberflaeche (ui/, mit Schrift und Gehaeusebild) und Vorlagen kommen als
Daten mit (--add-data) und liegen zur Laufzeit neben den Modulen im Entpackordner (sys._MEIPASS) - reedit.py findet
sie ueber HIER = Ordner von __file__. Das Programm startet den Server auf 127.0.0.1:8643 und oeffnet Chrome/Edge im
App-Modus; es endet mit dem Fenster. Zwischendateien: work/tmp/reedit_exe.
"""
import os
import subprocess
import sys

HIER = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HIER))
BUILD = os.path.join(ROOT, "work", "tmp", "reedit_exe")
DIST = os.path.join(ROOT, "dist")
NAME = "ReEditMK1"


def make_icon():
    """Programmsymbol: kleine MK1 (dunkles Gehaeuse, zwei Displays, 4x4 Pads in Orange). None ohne Pillow."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("Hinweis: Pillow fehlt, Programm ohne eigenes Symbol.")
        return None
    n = 512
    im = Image.new("RGBA", (n, n), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((8, 40, 504, 472), 48, fill=(40, 43, 49), outline=(120, 124, 132), width=8)
    for x0 in (40, 144):                                     # zwei Displays links oben
        d.rounded_rectangle((x0, 84, x0 + 88, 140), 8, fill=(43, 179, 238))
    for i in range(4):                                       # Regler-Reihe
        cx = 62 + i * 52
        d.ellipse((cx - 18, 176, cx + 18, 212), fill=(205, 208, 214))
    for i in range(3):                                       # Tasten links unten
        d.rounded_rectangle((40 + i * 66, 260, 92 + i * 66, 300), 6, fill=(90, 95, 104))
        d.rounded_rectangle((40 + i * 66, 330, 92 + i * 66, 370), 6, fill=(90, 95, 104))
    for r in range(4):                                       # 4x4 Pads
        for c in range(4):
            x0 = 268 + c * 56
            y0 = 92 + r * 90
            on = (r + c) % 3 == 0
            d.rounded_rectangle((x0, y0, x0 + 46, y0 + 78), 8, fill=(255, 122, 26) if on else (78, 82, 90))
    os.makedirs(BUILD, exist_ok=True)
    ico = os.path.join(BUILD, "reedit_mk1.ico")
    im.save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico


def pyinstaller_args(icon=None):
    sep = os.pathsep
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--windowed", "--onefile", "--name", NAME,
            "--distpath", DIST, "--workpath", os.path.join(BUILD, "work"), "--specpath", BUILD,
            "--paths", HIER, "--hidden-import", "mk1cfg", "--exclude-module", "tkinter",
            "--add-data", "%s%sui" % (os.path.join(HIER, "ui"), sep),
            "--add-data", "%s%svorlagen" % (os.path.join(HIER, "vorlagen"), sep)]
    if icon:
        args += ["--icon", icon]
    args.append(os.path.join(HIER, "reedit.py"))
    return args


def main():
    if os.name != "nt":
        print("Hinweis: PyInstaller baut nur fuer das eigene System (hier: %s)." % sys.platform)
    args = pyinstaller_args(make_icon())
    print("$", " ".join('"%s"' % a if " " in a else a for a in args))
    subprocess.run(args, check=True)
    out = os.path.join(DIST, NAME + (".exe" if os.name == "nt" else ""))
    print("Fertig:", out, "(%d KB)" % (os.path.getsize(out) // 1024) if os.path.exists(out) else "")


if __name__ == "__main__":
    main()
