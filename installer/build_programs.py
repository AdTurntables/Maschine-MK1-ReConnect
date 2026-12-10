"""Baut die fertigen Programme von Maschine MK1 - Re:Connect (Vorbild: Re:Connect F1 installer/build_programs.py).

  python installer/build_programs.py      baut dist/ReEditMK1.exe (tools/reedit/baue_exe.py), dann
                                          dist_win/ReConnect-MK1-Installer.exe (mit ReEditMK1.exe darin) und
                                          release/Maschine-MK1-ReConnect-<Version>-Windows.exe
  python installer/make_mac_app.py        Mac-ZIP (benutzt die Listen und Pruefungen hier)

Es gibt kein eigenes Setup: heruntergeladen wird nur der Installer. Er spielt die Firmware auf die MK1 und legt den
Editor Re:Edit MK1 mit auf den Rechner (installer/reedit_install.py).

Aufbau des Installers: eingefroren werden nur Python und der Starter installer/run_installer.py. Installer,
Oberflaeche, tools/mk1eeprom.py, tools/mk1pack.py, tools/mk1io/ und die Firmware liegen als Daten unter <RES> im
selben Aufbau wie im Projektordner (RES_INSTALLER) und werden von der Platte importiert.

Sicherheitsnetz gegen NIs Firmware im Programm: ni_guard() prueft jede mitgegebene Datei (kein work/, original/,
reference/, keine *.bin/*.mk1backup, kein SHA-256 eines lokal vorhandenen NI-Images, keine Bytefolge daraus) und nach
dem Bau den Inhalt der fertigen EXE (PyInstaller-Archiv). Die NI-Images bleiben dabei auf dem Rechner.
"""
import ast
import glob
import hashlib
import importlib.util
import os
import shutil
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
REEDIT_DIR = os.path.join(ROOT, "tools", "reedit")
sys.path.insert(0, REEDIT_DIR)
import baue_exe  # noqa: E402

PRODUCT = "Maschine MK1 - Re:Connect"
VERSION_TEXT = "1.0 Beta 1"                    # = mk1_installer.VERSION
VERSION_TAG = "1.0.0-beta1"                    # Dateinamen
VERSION_NUM = "1.0.0.1"                        # Windows-Dateiversion (4 Zahlen)
REPO_URL = "https://github.com/AdTurntables/Maschine-MK1-ReConnect"
DIST = os.path.join(ROOT, "dist")              # ReEditMK1.exe (baue_exe.py)
DIST_WIN = os.path.join(ROOT, "dist_win")
DIST_MAC = os.path.join(ROOT, "dist_mac")
RELEASE = os.path.join(ROOT, "release")
BUILD = os.path.join(ROOT, "work", "tmp", "release_build")
LICENSE_DIR = os.path.join(HERE, "licenses")

FIRMWARE = "firmware/build/mk1_midi.iic"
# Re:Edit MK1 (Mac-App): Starter und Daten; unter Windows baut baue_exe.py dieselben Dateien ein
RES_REEDIT = [
    "tools/reedit/reedit.py",
    "tools/reedit/mk1cfg.py",
    "tools/reedit/ui/*",
    "tools/reedit/ui/fonts/*",
    "tools/reedit/vorlagen/*.json",
]
RES_INSTALLER = [
    "installer/mk1_installer.py",
    "installer/mk1_gui.py",
    "installer/reedit_install.py",
    "installer/run_installer.py",
    "installer/THIRD_PARTY_NOTICES.txt",
    "installer/licenses/*",
    "tools/mk1eeprom.py",
    "tools/mk1pack.py",
    "tools/mk1io/*.py",
    FIRMWARE,
]
STARTER_INSTALLER = "installer/run_installer.py"
STARTER_REEDIT = "tools/reedit/reedit.py"
# Projektmodule (kommen als Daten mit, werden nie eingefroren)
LOCAL_MODULES = {"mk1_installer", "mk1_gui", "reedit_install", "run_installer", "mk1eeprom", "mk1pack", "mk1io",
                 "reedit", "mk1cfg", "baue_exe", "build_programs", "test_mk1eeprom"}
OPTIONAL_MODULES = {"usb", "libusb_package"}   # nur macOS/Linux, unter Windows bewusst nicht dabei

# Lokale NI-Images (nur zum Vergleichen; verlassen den Rechner nie, sind per .gitignore draussen)
NI_LOCAL = ["original/mk1_eeprom_8k_original.bin", "original/mk1_eeprom_fw13.iic", "reference/mk1_fx2_fw17.iic",
            "original/eeprom_lesung1_64k.bin"]
FORBIDDEN_DIRS = ("work/", "original/", "reference/", "extract/", "input/")
FORBIDDEN_EXT = (".bin", ".mk1backup", ".zip", ".exe", ".dmg", ".sys", ".dll")


# --------------------------------------------------------------------------------------------- Ressourcen
def resource_files(patterns, root=ROOT):
    """[(absoluter Pfad, relativer Zielordner)] fuer alle Dateien der Muster."""
    out = []
    for pat in patterns:
        hits = sorted(p for p in glob.glob(os.path.join(root, *pat.split("/"))) if os.path.isfile(p))
        if not hits and "*" not in pat:
            raise FileNotFoundError(os.path.join(root, pat))
        for p in hits:
            if "__pycache__" in p:
                continue
            rel = os.path.relpath(os.path.dirname(p), root).replace("\\", "/")
            if (p, rel) not in out:
                out.append((p, rel))
    return out


def resource_map(patterns, root=ROOT):
    """{Zielpfad relativ zu <RES> (mit /): absoluter Quellpfad}"""
    return {(rel + "/" if rel != "." else "") + os.path.basename(p): p for p, rel in resource_files(patterns, root)}


# --------------------------------------------------------------------------------------------- NI-Schutz
def _ni_images():
    out = []
    for rel in NI_LOCAL:
        p = os.path.join(ROOT, *rel.split("/"))
        if os.path.isfile(p):
            with open(p, "rb") as fh:
                out.append(fh.read())
    return out


def _ni_samples(images):
    """48-Byte-Stuecke aus den NI-Images (keine Fuellbytes, keine Stellen, die die eigene Firmware auch hat)."""
    own = open(os.path.join(ROOT, *FIRMWARE.split("/")), "rb").read()
    out = []
    for raw in images:
        for off in range(0x40, min(len(raw), 0x2000), 0x100):
            chunk = raw[off:off + 48]
            if len(set(chunk)) > 12 and chunk not in own:
                out.append(chunk)
    return out


_IMAGES = None
_SAMPLES = None
_SHAS = None


def ni_check_bytes(name, data, strict=True):
    """Fehlertext, wenn data nach NI-Firmware aussieht, sonst None. strict: auch Ort/Dateiart pruefen
    (fuer die eigenen Ressourcen; Pythons eigene Dateien heissen z. B. base_library.zip)."""
    global _IMAGES, _SAMPLES, _SHAS
    if _IMAGES is None:
        _IMAGES = _ni_images()
        _SAMPLES = _ni_samples(_IMAGES)
        _SHAS = {hashlib.sha256(x).hexdigest() for x in _IMAGES}
        _SHAS |= {hashlib.sha256(x[:8192]).hexdigest() for x in _IMAGES}
    low = "/" + name.replace("\\", "/").lower()
    if strict and any("/" + d in low for d in FORBIDDEN_DIRS):
        return "Datei aus einem gesperrten Ordner: %s" % name
    if strict and low.endswith(FORBIDDEN_EXT):
        return "verbotene Dateiart: %s" % name
    if hashlib.sha256(data).hexdigest() in _SHAS:
        return "NI-Firmware (SHA-256): %s" % name
    for s in _SAMPLES:
        if s in data:
            return "enthaelt Bytes aus NIs Firmware: %s" % name
    return None


def ni_guard(items, strict=True):
    """items: [(Name, Bytes)] -> Abbruch bei NI-Firmware. Rueckgabe: Anzahl gepruefter Dateien."""
    n = 0
    for name, data in items:
        err = ni_check_bytes(name, data, strict)
        if err:
            raise SystemExit("ABBRUCH - " + err)
        n += 1
    return n


def ni_guard_files(patterns):
    items = []
    for rel, p in resource_map(patterns).items():
        with open(p, "rb") as fh:
            items.append((rel, fh.read()))
    return ni_guard(items)


def ni_guard_exe(exe):
    """Inhalt einer PyInstaller-EXE (CArchive) pruefen."""
    from PyInstaller.archive.readers import CArchiveReader
    arch = CArchiveReader(exe)
    items = []
    for name in arch.toc:
        try:
            data = arch.extract(name)
        except Exception:                          # noqa: BLE001 - z. B. eingebettetes PYZ
            continue
        if isinstance(data, (bytes, bytearray)):
            items.append((name, bytes(data)))
    return ni_guard(items, strict=False)


def samples_count():
    ni_check_bytes("x", b"", strict=False)
    return len(_IMAGES), len(_SAMPLES)


# --------------------------------------------------------------------------------------------- Importe
def imported_modules(patterns):
    mods = set()
    for rel, p in resource_map(patterns).items():
        if not p.endswith(".py"):
            continue
        with open(p, "rb") as fh:
            tree = ast.parse(fh.read(), p)
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                mods.update(a.name for a in node.names)
            elif isinstance(node, ast.ImportFrom) and node.level == 0 and node.module:
                mods.add(node.module)
                for a in node.names:
                    mods.add(node.module + "." + a.name)
    return mods


def hidden_imports(patterns, exclude=()):
    """Stdlib-Module (und installierte optionale), die PyInstaller zusaetzlich einpacken muss."""
    out = set()
    for m in imported_modules(patterns):
        top = m.split(".")[0]
        if top in LOCAL_MODULES or top in exclude:
            continue
        if top not in sys.stdlib_module_names and top not in OPTIONAL_MODULES:
            continue
        try:
            if importlib.util.find_spec(m) is None:
                continue
        except (ImportError, ValueError, AttributeError):
            continue                                       # "from x import Klasse" ist kein Modul
        out.add(m)
    return sorted(out)


def check_py312(patterns):
    """Die Mac-Apps nutzen Python 3.12: Syntax der Ressourcen dagegen pruefen."""
    for rel, p in resource_map(patterns).items():
        if p.endswith(".py"):
            with open(p, "rb") as fh:
                ast.parse(fh.read(), p, feature_version=(3, 12))


# --------------------------------------------------------------------------------------------- Symbole
def icon_png(kind="reedit"):
    """PNG-Symbol (512 px) im Bauordner oder None ohne Pillow. kind='installer': mit Pfeil-Plakette."""
    try:
        from PIL import Image, ImageDraw
    except ImportError:
        print("Hinweis: Pillow fehlt, Programme ohne eigenes Symbol (pip install pillow).")
        return None
    ico = baue_exe.make_icon()                             # kleine MK1 (tools/reedit/baue_exe.py)
    if not ico:
        return None
    im = Image.open(ico)
    im.size = max(im.info.get("sizes", [im.size]))
    im = im.convert("RGBA").resize((512, 512), Image.LANCZOS)
    if kind == "installer":
        d = ImageDraw.Draw(im)
        d.ellipse((300, 300, 500, 500), fill=(255, 255, 255, 255))
        d.ellipse((312, 312, 488, 488), fill=(36, 160, 90, 255))
        d.rectangle((386, 340, 414, 420), fill=(255, 255, 255, 255))
        d.polygon([(350, 410), (450, 410), (400, 462)], fill=(255, 255, 255, 255))
    os.makedirs(BUILD, exist_ok=True)
    out = os.path.join(BUILD, "%s.png" % kind)
    im.save(out)
    return out


def icon_ico(kind="reedit"):
    png = icon_png(kind)
    if not png:
        return None
    from PIL import Image
    ico = png[:-4] + ".ico"
    Image.open(png).save(ico, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
    return ico


def icon_icns(kind="reedit"):
    """PNG-basiertes .icns (laeuft auch unter Windows) oder None ohne Pillow."""
    import io
    import struct
    png = icon_png(kind)
    if not png:
        return None
    from PIL import Image
    im = Image.open(png).convert("RGBA")
    body = b""
    for typ, size in ((b"ic09", 512), (b"ic08", 256), (b"ic07", 128), (b"ic14", 512), (b"ic13", 256)):
        buf = io.BytesIO()
        im.resize((size, size), Image.LANCZOS).save(buf, "PNG")
        body += typ + struct.pack(">I", 8 + len(buf.getvalue())) + buf.getvalue()
    return b"icns" + struct.pack(">I", 8 + len(body)) + body


# --------------------------------------------------------------------------------------------- Pruefungen
def check_versions():
    sys.path.insert(0, HERE)
    sys.path.insert(0, os.path.join(ROOT, "tools"))
    import mk1_installer as zi
    if zi.VERSION != VERSION_TEXT:
        raise SystemExit("Versionen passen nicht: mk1_installer.VERSION=%r, build_programs=%r"
                         % (zi.VERSION, VERSION_TEXT))
    zi.load_firmware()                                     # SHA-256 und Aufbau der Firmware
    return zi


# --------------------------------------------------------------------------------------------- PyInstaller
def version_file(name, exe, description):
    os.makedirs(BUILD, exist_ok=True)
    nums = tuple(int(x) for x in VERSION_NUM.split("."))
    text = """VSVersionInfo(
  ffi=FixedFileInfo(filevers=%(n)r, prodvers=%(n)r, mask=0x3f, flags=0x0, OS=0x40004, fileType=0x1, subtype=0x0,
                    date=(0, 0)),
  kids=[StringFileInfo([StringTable('040904B0', [
    StringStruct('CompanyName', 'Maschine MK1 - Re:Connect'),
    StringStruct('FileDescription', %(desc)r),
    StringStruct('FileVersion', %(ver)r),
    StringStruct('InternalName', %(name)r),
    StringStruct('OriginalFilename', %(exe)r),
    StringStruct('ProductName', %(prod)r),
    StringStruct('ProductVersion', %(ver)r)])]),
        VarFileInfo([VarStruct('Translation', [1033, 1200])])]
)
""" % {"n": nums, "desc": description, "ver": VERSION_TEXT, "name": name, "exe": exe, "prod": PRODUCT}
    p = os.path.join(BUILD, name + "_version.txt")
    with open(p, "w", encoding="utf-8") as fh:
        fh.write(text)
    return p


def pyinstaller(name, starter, patterns, description, icon=None, exclude=(), distpath=DIST_WIN, extra=()):
    """extra: [(Quelldatei, Zielordner unter <RES>)] zusaetzlich (z. B. die fertige ReEditMK1.exe)."""
    work = os.path.join(BUILD, "pyi_" + name)
    args = [sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile", "--windowed",
            "--name", name, "--distpath", distpath, "--workpath", work, "--specpath", work,
            "--version-file", version_file(name, name + ".exe", description)]
    if icon:
        args += ["--icon", icon]
    for mod in sorted(LOCAL_MODULES | set(exclude)):
        args += ["--exclude-module", mod]                 # kommen als Daten mit bzw. werden nicht gebraucht
    for mod in hidden_imports(patterns, exclude):
        args += ["--hidden-import", mod]
    for src, dest in list(resource_files(patterns)) + list(extra):
        args += ["--add-data", "%s%s%s" % (src, os.pathsep, dest)]
    args.append(os.path.join(ROOT, *starter.split("/")))
    print("PyInstaller:", name, "(%d Ressourcen)" % len(resource_files(patterns)))
    subprocess.run(args, check=True)
    exe = os.path.join(distpath, name + (".exe" if os.name == "nt" else ""))
    n = ni_guard_exe(exe)
    print("  %s: %.1f MB, %d Teile geprueft (keine NI-Firmware)" % (exe, os.path.getsize(exe) / 1e6, n))
    return exe


def build_reedit():
    """dist/ReEditMK1.exe mit tools/reedit/baue_exe.py bauen und pruefen."""
    args = baue_exe.pyinstaller_args(baue_exe.make_icon())
    i = args.index("--onefile")
    args[i:i] = ["--version-file", version_file(baue_exe.NAME, baue_exe.NAME + ".exe",
                                                "Re:Edit MK1 - MIDI editor for Maschine MK1 - Re:Connect")]
    print("PyInstaller:", baue_exe.NAME)
    subprocess.run(args, check=True)
    exe = os.path.join(baue_exe.DIST, baue_exe.NAME + ".exe")
    n = ni_guard_exe(exe)
    print("  %s: %.1f MB, %d Teile geprueft (keine NI-Firmware)" % (exe, os.path.getsize(exe) / 1e6, n))
    return exe


NO_SSL = ("ssl", "_ssl", "_hashlib")                      # kein HTTPS noetig: OpenSSL bleibt draussen
WIN_OUT = os.path.join(RELEASE, "Maschine-MK1-ReConnect-%s-Windows.exe" % VERSION_TAG)


def build_windows():
    if os.name != "nt":
        print("Hinweis: die Windows-Programme werden unter Windows gebaut (hier entstehen Programme fuer",
              sys.platform + ").")
    if importlib.util.find_spec("PyInstaller") is None:
        raise SystemExit("PyInstaller fehlt: python -m pip install pyinstaller")
    check_versions()
    check_py312(RES_INSTALLER + RES_REEDIT)
    imgs, samp = samples_count()
    if not imgs:
        print("Hinweis: keine lokalen NI-Images gefunden, NI-Pruefung nur ueber Ordner/Dateiart.")
    print("Ressourcen geprueft:", ni_guard_files(RES_INSTALLER + RES_REEDIT),
          "Dateien, keine NI-Firmware (%d Images, %d Vergleichsstuecke)" % (imgs, samp))
    os.makedirs(DIST_WIN, exist_ok=True)
    p = os.path.join(DIST_WIN, "ReConnect-MK1-Installer.exe")
    if os.path.exists(p):
        os.remove(p)
    reedit = build_reedit()
    extra = [(reedit, "reedit_app")]
    pylic = os.path.join(sys.base_prefix, "LICENSE.txt")
    if os.path.isfile(pylic):
        os.makedirs(BUILD, exist_ok=True)
        dst = os.path.join(BUILD, "Python-LICENSE.txt")
        shutil.copyfile(pylic, dst)
        extra.append((dst, "installer/licenses"))
    inst = pyinstaller("ReConnect-MK1-Installer", STARTER_INSTALLER, RES_INSTALLER,
                       "Maschine MK1 - Re:Connect Installer", icon_ico("installer"), exclude=NO_SSL, extra=extra)
    os.makedirs(RELEASE, exist_ok=True)
    shutil.copyfile(inst, WIN_OUT)
    print("Fertig: %s (%.1f MB)" % (WIN_OUT, os.path.getsize(WIN_OUT) / 1e6))


if __name__ == "__main__":
    build_windows()
