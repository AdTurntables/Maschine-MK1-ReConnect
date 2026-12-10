"""Starter fuer das fertige Programm "Maschine MK1 - Re:Connect Installer": ReConnect-MK1-Installer.exe (Windows, PyInstaller)
bzw. "Maschine MK1 - Re-Connect Installer.app" (macOS, python-build-standalone). Vorbild: Re:Connect F1 installer/run_installer.py.

Eingefroren werden nur Python und dieser Starter. Installer, Oberflaeche, tools/mk1eeprom.py, tools/mk1pack.py,
tools/mk1io/ und die Firmware firmware/build/mk1_midi.iic liegen als normale Dateien unter einem Ressourcen-Ordner
<RES> (Spiegel des Projektausschnitts) und werden von der Platte importiert.

<RES> ist
  * PyInstaller (Windows, onefile):        sys._MEIPASS
  * Mac-Bundle (python-build-standalone):   Contents/Resources/app (diese Datei liegt dort unter installer/)
  * Quellbetrieb:                           der Projektordner

Ohne Konsole gehen Ausgaben und Fehler in %TEMP%\\ReConnect-MK1-Installer.log (Mac: ~/Library/Logs).
"""
import importlib
import os
import sys

# Module, die der Installer und seine Oberflaeche von der Platte nachladen: hier importieren, damit PyInstaller sie
# einpackt. build_programs.py prueft zusaetzlich per Quelltext-Analyse, dass nichts fehlt (--hidden-import).
import argparse, contextlib, datetime, glob, hashlib, io, json, locale, re, shutil, struct  # noqa: E401,F401
import subprocess, tempfile, threading, time, queue, errno, binascii, traceback  # noqa: E401,F401
import importlib.util, ctypes, ctypes.util, platform, collections, functools, itertools, copy  # noqa: E401,F401
try:
    import tkinter, tkinter.ttk, tkinter.filedialog, tkinter.font  # noqa: E401,F401
except Exception:                       # noqa: BLE001
    pass
try:
    import winreg, ctypes.wintypes  # noqa: E401,F401
except (ImportError, ValueError):
    pass
try:                                    # macOS/Linux: USB ueber libusb
    import usb, usb.core, usb.util, usb.backend.libusb1  # noqa: E401,F401
except Exception:                       # noqa: BLE001
    pass
try:
    import libusb_package  # noqa: F401
except Exception:                       # noqa: BLE001
    pass

MARKER = os.path.join("installer", "mk1_installer.py")
LOG_NAME = "ReConnect-MK1-Installer.log"


def _up(start, levels=8):
    d = os.path.abspath(start)
    for _ in range(levels):
        yield d
        parent = os.path.dirname(d)
        if parent == d:
            break
        d = parent


def find_res():
    mei = getattr(sys, "_MEIPASS", None)
    if mei and os.path.isfile(os.path.join(mei, MARKER)):
        return mei
    for d in _up(os.path.dirname(os.path.abspath(__file__))):
        if os.path.isfile(os.path.join(d, MARKER)):
            return d
    return None


def log_without_console():
    if sys.stdout is not None and sys.stderr is not None:
        return None
    import tempfile as _tf
    path = os.path.join(_tf.gettempdir(), LOG_NAME)
    try:
        fh = open(path, "w", encoding="utf-8", errors="replace", buffering=1)
    except OSError:
        return None
    if sys.stdout is None:
        sys.stdout = fh
    if sys.stderr is None:
        sys.stderr = fh
    return path


def fail(text):
    try:
        if os.name == "nt":
            import ctypes as c
            c.windll.user32.MessageBoxW(None, text, "Maschine MK1 - Re:Connect", 0x10)
        elif sys.platform == "darwin":
            import subprocess as sp
            t = '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'
            sp.run(["osascript", "-e", 'display dialog %s with title "Maschine MK1 - Re:Connect" buttons {"OK"} '
                    'default button 1 with icon stop' % t], timeout=600)
    except Exception:                                  # noqa: BLE001
        pass
    print(text, file=sys.stderr)
    sys.exit(1)


def main():
    log_without_console()
    res = find_res()
    if not res:
        fail("Der Installer findet seine Programmdateien nicht (installer/mk1_installer.py).\n"
             "The installer cannot find its program files.\n\nBitte neu laden / please download again.")
    for sub in ("installer", "tools"):
        p = os.path.join(res, sub)
        if p not in sys.path:
            sys.path.insert(0, p)
    argv = [a for a in sys.argv[1:] if not a.startswith("-psn_")]
    inst = importlib.import_module("mk1_installer")
    try:
        code = inst.main(argv)
    except Exception:                                  # noqa: BLE001
        import traceback as tb
        tb.print_exc()
        fail("Unerwarteter Fehler / unexpected error:\n\n%s" % (sys.exc_info()[1],))
        return
    sys.exit(code)


if __name__ == "__main__":
    main()
