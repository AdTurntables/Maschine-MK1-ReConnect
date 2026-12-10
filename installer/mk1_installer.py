"""Maschine MK1 - Re:Connect - Installer fuer die Maschine MK1 (Native Instruments, FX2LP). Spielt die eigene, class-compliant
Firmware (USB-MIDI, auch am iPad) ins EEPROM und legt den Editor Re:Edit MK1 mit auf den Rechner.
Vorbild: Re:Connect F1 (installer/reconnect_f1_installer.py).

  ReConnect-MK1-Installer.exe                    Assistent (Fenster)
  ReConnect-MK1-Installer.exe --cli              Textmenue
  ReConnect-MK1-Installer.exe --cli check | backup | install | restore DATEI | reedit
  Optionen: --lang de|en   --backup-dir ORDNER   --reedit-dir ORDNER   --no-intro

Weg zur MK1 (tools/mk1io):
  Windows  ueber NIs Treiber "Maschine Controller": er laedt beim Einstecken NIs FW 17 in den RAM, deren
           I2C-Durchreiche erreicht das EEPROM (ohne Treibertausch, ohne Adminrechte).
  macOS    ueber libusb, ohne Treiber: die eigene Firmware wird erst in den RAM geladen (experimentell).

Ablauf:
  1. Pruefen: das ganze EEPROM (8 KB) zweimal lesen, IMMER als Backup sichern, Inhalt erkennen (NIs Firmware,
     Maschine MK1 - Re:Connect in dieser oder einer anderen Fassung, abgebrochener Schreibvorgang, unbekannt).
  2. Installieren: Seriennummer der MK1 in die Firmware einsetzen, schreiben (zuerst Seite 0 ungueltig, dann die
     Seiten, Seite 0 zuletzt), zuruecklesen und vergleichen. Weicht etwas ab: automatisch das Backup zurueck.
     Die Re:Edit-Belegung (0x1F60-0x1FFF) bleibt bei einem Update stehen.
  3. Wiederherstellen: ein Backup (auch NIs Original) komplett zurueckschreiben, vorher wird der aktuelle Stand gesichert.
Das Programm enthaelt keinen Code von Native Instruments. Backups (*.mk1backup) koennen NIs Firmware enthalten und
duerfen nicht weitergegeben werden.
"""
import datetime
import glob
import hashlib
import locale
import os
import re
import sys
import time

_SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # Quellordner bzw. <RES>
for _p in (os.path.join(_SRC, "tools"), os.path.join(_SRC, "installer")):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import mk1eeprom  # noqa: E402
from mk1io import transport  # noqa: E402

PRODUCT = "Maschine MK1 - Re:Connect"
VERSION = "1.0 Beta 1"
FIRMWARE = "Firmware 7"
FIRMWARE_REL = ("firmware", "build", "mk1_midi.iic")
FIRMWARE_SHA = "26d0c16d983467e7d2518638ec2d92dd4e1266f5a30babc67178da424bc4714b"
GROESSE, SEITE = mk1eeprom.GROESSE, mk1eeprom.SEITE
KINDS_RESTORE = ("ni", "eigen", "ziel")

# --------------------------------------------------------------------------------------------- Texte
T = {
    "title": ("%s - Installer %s", "%s - installer %s"),
    "menu": ("\n  1  MK1 prüfen (liest nur, sichert automatisch)\n  2  Nur Backup\n  3  %s installieren\n"
             "  4  Backup zurückspielen\n  5  Beenden",
             "\n  1  Check MK1 (read only, automatic backup)\n  2  Backup only\n  3  Install %s\n"
             "  4  Write back a backup\n  5  Quit"),
    "choice": ("Auswahl: ", "Choice: "),
    "enter": ("Enter zum Beenden ...", "Press Enter to quit ..."),
    "err": ("FEHLER: %s", "ERROR: %s"),
    "cancel": ("Abgebrochen. Es wurde nichts geschrieben.", "Cancelled. Nothing was written."),
    "nodev_win": ("Keine MK1 gefunden. Die MK1 per USB direkt anschließen (kein Hub), Maschine und Controller Editor "
                  "beenden. Unter Windows braucht der Installer NIs Treiber „Maschine Controller“ (MK1).",
                  "No MK1 found. Connect the MK1 directly via USB (no hub), close Maschine and Controller Editor. "
                  "On Windows the installer needs NI's “Maschine Controller” (MK1) driver."),
    "nodrv_win": ("NIs Treiber „Maschine Controller“ ist auf diesem PC nicht installiert. Er wird zum Schreiben "
                  "gebraucht: Treiber von Native Instruments installieren, MK1 neu einstecken, erneut prüfen.",
                  "NI's “Maschine Controller” driver is not installed on this PC. It is needed for writing: install "
                  "the driver from Native Instruments, replug the MK1, check again."),
    "seen_own": ("Diese MK1 hat schon %s (USB-MIDI-Gerät). Unter Windows lässt sie sich nicht aktualisieren: NIs "
                 "Treiber startet mit dieser Firmware nicht (Gerätefehler Code 10) - den Treiber dafür also nicht "
                 "installieren. Aktualisieren oder zurück zu NIs Firmware: am Mac mit diesem Installer.",
                 "This MK1 already has %s (USB MIDI device). It cannot be updated on Windows: NI's driver does not "
                 "start with this firmware (device error code 10) - so do not install the driver for it. To update "
                 "or go back to NI's firmware: use this installer on a Mac."),
    "drv_blocks": ("NIs Treiber ist installiert und hält diese MK1 fest - als MIDI-Gerät geht sie so nicht. Treiber "
                   "entfernen (Geräte-Manager: „Maschine Controller“ → Gerät deinstallieren, Haken „Treiber "
                   "entfernen“), dann MK1 neu einstecken.",
                   "NI's driver is installed and holds this MK1 - it cannot work as a MIDI device like this. Remove "
                   "the driver (Device Manager: “Maschine Controller” → uninstall device, tick “remove driver”), "
                   "then replug the MK1."),
    "seen_blank": ("Hinweis: Eine MK1 hat sich hier als leerer Cypress-Chip (04B4:8613) gemeldet – ein Schreibvorgang "
                   "wurde unterbrochen. Retten geht am Mac mit diesem Installer (Backup zurückspielen).",
                   "Note: an MK1 showed up here as a blank Cypress chip (04B4:8613) – a write was interrupted. "
                   "It can be rescued on a Mac with this installer (write back a backup)."),
    "nodev_usb": ("Keine MK1 gefunden. Die MK1 per USB direkt anschließen (kein Hub), Maschine und Controller Editor "
                  "beenden. Linux: Zugriffsrechte für USB 17cc:0808 und 04b4:8613 (udev-Regel) nötig.",
                  "No MK1 found. Connect the MK1 directly via USB (no hub), close Maschine and Controller Editor. "
                  "Linux: access rights for USB 17cc:0808 and 04b4:8613 (udev rule) are needed."),
    "mac_note": ("Hinweis: Am Mac spricht der Installer die MK1 direkt über libusb an (kein Treiber nötig). Dieser Weg "
                 "ist experimentell und an der MK1 noch nicht getestet. Backup und automatischer Rückweg gelten wie "
                 "unter Windows.",
                 "Note: on the Mac the installer talks to the MK1 directly via libusb (no driver needed). This path "
                 "is experimental and not yet tested on the MK1. Backup and automatic rollback work as on Windows."),
    "fw_bad": ("Die mitgelieferte Firmware fehlt oder ist beschädigt (%s). Bitte den Installer neu laden.",
               "The included firmware is missing or damaged (%s). Please download the installer again."),
    "via": ("Verbunden: %s", "Connected: %s"),
    "reading": ("Lese das EEPROM der MK1 (Durchgang %d) ...", "Reading the MK1's EEPROM (pass %d) ..."),
    "read_diff": ("Zwei Lesedurchgänge lieferten Verschiedenes. USB-Kabel prüfen, kein Hub.",
                  "Two read passes differ. Check the USB cable, no hub."),
    "backup_saved": ("Backup gespeichert: %s", "Backup saved: %s"),
    "backup_same": ("Backup schon vorhanden: %s", "Backup already exists: %s"),
    "k_ni": ("NIs Firmware (Version %d, Seriennummer %s)", "NI firmware (version %d, serial number %s)"),
    "k_ziel": ("%s mit %s (Seriennummer %s)", "%s with %s (serial number %s)"),
    "k_eigen": ("%s, andere Fassung (Seriennummer %s)", "%s, different build (serial number %s)"),
    "k_abgebrochen": ("unterbrochener Schreibvorgang (Seite 0 leer)", "interrupted write (page 0 empty)"),
    "k_unbekannt": ("unbekannter Inhalt (SHA-256 %s...)", "unknown content (SHA-256 %s...)"),
    "fw_is": ("In der MK1: %s", "In the MK1: %s"),
    "v_ok": ("Die MK1 ist geeignet. %s kann installiert werden.", "The MK1 is suitable. %s can be installed."),
    "v_done": ("%s ist schon installiert.", "%s is already installed."),
    "v_update": ("Eine andere Fassung von %s ist installiert. Installieren bringt %s; deine Belegung aus Re:Edit bleibt.",
                 "A different build of %s is installed. Installing brings %s; your Re:Edit mapping stays."),
    "v_broken": ("Ein Schreibvorgang wurde unterbrochen. Installieren oder ein Backup zurückspielen.",
                 "A write was interrupted. Install, or write back a backup."),
    "v_no": ("Der Inhalt ist unbekannt. Es wird nichts geschrieben.", "The content is unknown. Nothing will be written."),
    "no_serial": ("Die Seriennummer der MK1 wurde im EEPROM nicht gefunden. Es wird nichts geschrieben.",
                  "The MK1's serial number was not found in the EEPROM. Nothing will be written."),
    "warn": ("Während des Schreibens (etwa 20 Sekunden) das USB-Kabel nicht trennen.",
             "Do not unplug the USB cable while writing (about 20 seconds)."),
    "yes_word": ("JA", "YES"),
    "confirm": ("Jetzt schreiben? %s eintippen: ", "Write now? Type %s: "),
    "disclaimer_ask": ("Zum Fortfahren %s eintippen: ", "Type %s to continue: "),
    "writing": ("Schreibe %d Seiten ...", "Writing %d pages ..."),
    "progress": ("\r  %3d %%", "\r  %3d %%"),
    "verify": ("Lese zur Kontrolle zurück ...", "Reading back for verification ..."),
    "verify_ok": ("Kontrolle: identisch.", "Verification: identical."),
    "verify_bad": ("Kontrolle: ABWEICHUNG.", "Verification: MISMATCH."),
    "auto_restore": ("Spiele automatisch den vorherigen Stand zurück ...", "Restoring the previous state automatically ..."),
    "restore_ok": ("Vorheriger Stand wiederhergestellt.", "Previous state restored."),
    "restore_bad": ("Wiederherstellen fehlgeschlagen. Backup: %s. MK1 nicht abziehen, Installer neu starten und "
                    "„Backup zurückspielen“ wählen.",
                    "Restore failed. Backup: %s. Do not unplug the MK1; restart the installer and choose "
                    "“Write back a backup”."),
    "done": ("Fertig. %s ist im EEPROM. Die MK1 kurz abziehen und wieder anstecken: ohne NI-Treiber (iPad, Mac) "
             "meldet sie sich jetzt als USB-MIDI-Gerät „Maschine MK1“. Belegung ändern: Re:Edit MK1.",
             "Done. %s is in the EEPROM. Unplug the MK1 briefly and plug it in again: without NI's driver (iPad, Mac) "
             "it now shows up as the USB MIDI device “Maschine MK1”. Change the mapping: Re:Edit MK1."),
    "done_win": ("Windows: NIs Treiber „Maschine Controller“ startet mit dieser Firmware nicht (Gerätefehler Code 10). "
                 "Damit die MK1 an diesem PC als MIDI-Gerät läuft, den Treiber entfernen (Geräte-Manager: „Maschine "
                 "Controller“ → Gerät deinstallieren, Haken „Treiber entfernen“) und die MK1 neu einstecken. "
                 "Aktualisieren oder zurück zu NIs Firmware geht danach nur noch am Mac.",
                 "Windows: NI's “Maschine Controller” driver does not start with this firmware (device error code 10). "
                 "For the MK1 to work as a MIDI device on this PC, remove the driver (Device Manager: “Maschine "
                 "Controller” → uninstall device, tick “remove driver”) and plug the MK1 in again. Updating or "
                 "going back to NI's firmware is then only possible on a Mac."),
    "done_mac": ("macOS: Die MK1 erscheint in „Audio-MIDI-Setup“; fehlt sie, kurz abziehen.",
                 "macOS: the MK1 shows up in “Audio MIDI Setup”; if it is missing, unplug it briefly."),
    "no_backups": ("(keine Backups in %s)", "(no backups in %s)"),
    "pick_restore": ("\n%s\nNummer des Backups: ", "\n%s\nNumber of the backup: "),
    "backup_bad": ("Backup-Datei ist beschädigt oder unbekannt: %s", "Backup file is damaged or unknown: %s"),
    "backup_other": ("Das Backup gehört zu einer anderen MK1 (Seriennummer %s statt %s). Es wird nichts geschrieben.",
                     "The backup belongs to another MK1 (serial number %s instead of %s). Nothing will be written."),
    "same_already": ("Dieser Stand ist schon in der MK1.", "This state is already in the MK1."),
}

DISCLAIMER = """
==============================================================================
  PLEASE READ BEFORE FLASHING
==============================================================================
  Maschine MK1 - Re:Connect is a private, non-commercial hobby project. Its only purpose
  is to keep old but good hardware - the Maschine MK1 - in use with today's
  devices such as the iPad, as a freely mappable USB MIDI controller.

  - It is not affiliated with, endorsed or supported by Native Instruments.
  - There is no commercial background. Nothing is sold, nothing is offered
    as a product or service.
  - There is NO WARRANTY of any kind. You use this software and firmware
    entirely at your own risk. Nobody accepts any liability for damage to
    your device, loss of data or any other consequence.
  - Writing a modified firmware can, in rare cases, leave a device unusable.

  If you do not know what you need this firmware for, do NOT install it.
==============================================================================
"""
DISCLAIMER_DE = """
==============================================================================
  BITTE VOR DEM AUFSPIELEN LESEN
==============================================================================
  Maschine MK1 - Re:Connect ist ein privates, nicht kommerzielles Hobbyprojekt. Sein
  einziger Zweck ist, alte, aber gute Hardware - die Maschine MK1 - mit
  heutigen Geräten wie dem iPad weiter nutzen zu können, als frei belegbaren
  USB-MIDI-Controller.

  - Es steht in keiner Verbindung zu Native Instruments und wird von Native
    Instruments weder unterstützt noch empfohlen.
  - Es gibt keinen kommerziellen Hintergrund. Es wird nichts verkauft und
    nichts als Produkt oder Dienstleistung angeboten.
  - Es gibt KEINE GEWÄHRLEISTUNG irgendeiner Art. Du benutzt diese Software
    und Firmware vollständig auf eigene Gefahr. Niemand übernimmt eine Haftung
    für Schäden am Gerät, Datenverlust oder andere Folgen.
  - Das Aufspielen einer veränderten Firmware kann in seltenen Fällen ein
    Gerät unbrauchbar machen.

  Wenn du nicht weißt, wofür du diese Firmware brauchst, installiere sie NICHT.
==============================================================================
"""
DISCLAIMER_WORD = "I UNDERSTAND"
LANG = 0


def t(key, *a):
    s = T[key][LANG]
    return s % a if a else s


def say(key, *a):
    print(t(key, *a), flush=True)


def disclaimer_text():
    return DISCLAIMER_DE if LANG == 0 else DISCLAIMER


def _read(path):
    with open(path, "rb") as fh:
        return fh.read()


def sha256(b):
    return hashlib.sha256(bytes(b)).hexdigest()


class MK1Error(Exception):
    pass


# --------------------------------------------------------------------------------------------- Inhalt erkennen
_SERIE = re.compile(rb"S\x00N\x00-\x00(?:[\x20-\x7e]\x00){13}")
_DESKRIPTOR = re.compile(rb"\x12\x01\x00\x02...\x40\xcc\x17\x08\x08", re.DOTALL)


def serial_from(raw):
    """Seriennummer (16 Zeichen wie im String-Deskriptor) aus einem EEPROM-Abbild; Platzhalter zaehlt nicht."""
    for m in _SERIE.finditer(bytes(raw)):
        s = m.group(0).decode("utf-16-le")
        if s != mk1eeprom.PLATZHALTER:
            return s
    return None


def descriptor_bcd(img):
    """bcdDevice aus dem Device-Deskriptor 17CC:0808 im (ungepackten) Image, auch mit Klasse FF (NI) - sonst None."""
    m = _DESKRIPTOR.search(bytes(img))
    if not m:
        return None
    i = m.start()
    return img[i + 12] | (img[i + 13] << 8)


def default_backup_dir():
    docs = os.path.join(os.path.expanduser("~"), "Documents")
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes
            buf = ctypes.create_unicode_buffer(wintypes.MAX_PATH)
            if ctypes.windll.shell32.SHGetFolderPathW(None, 0x05, None, 0, buf) == 0 and buf.value:
                docs = buf.value
        except Exception:                               # noqa: BLE001
            pass
    return os.path.join(docs, "ReConnect-MK1-Backup")


def load_firmware():
    p = os.path.join(_SRC, *FIRMWARE_REL)
    try:
        fw = _read(p)
    except OSError as e:
        raise MK1Error(t("fw_bad", e))
    if sha256(fw) != FIRMWARE_SHA:
        raise MK1Error(t("fw_bad", "SHA-256 %s" % sha256(fw)[:16]))
    try:
        mk1eeprom.pruefen(fw, mit_serie=False)
    except mk1eeprom.Fehler as e:
        raise MK1Error(t("fw_bad", e))
    return fw


def nodev_text():
    prob = transport.problem()
    if prob:
        return prob
    if not transport.is_windows():
        return t("nodev_usb")
    from mk1io import winio
    seen = winio.seen_devices()
    drv = winio.driver_installed()
    if any(v == winio.VID and bcd == 0x0010 for v, _p, bcd, _i in seen):
        # Eigene Firmware: NIs Treiber bricht in prepareHardware ab (nur ein Interface mit EP 0x81/0x01 erlaubt)
        lines = [t("seen_own", PRODUCT)] + ([t("drv_blocks")] if drv else [])
    else:
        lines = [t("nodev_win") if drv else t("nodrv_win")]
    if any(v == winio.CY_VID for v, _p, _b, _i in seen):
        lines.append(t("seen_blank"))
    return "\n".join(lines)


# --------------------------------------------------------------------------------------------- Installer
class Installer:
    def __init__(self, opener=None, backup_dir=None, ask=input, sleep=time.sleep):
        self.fw = load_firmware()
        self.ask, self.sleep = ask, sleep
        self.opener = opener or (lambda: transport.open_device(self.fw, log=lambda m: print(m, flush=True),
                                                               sleep=sleep))
        self.backup_dir = backup_dir or default_backup_dir()
        self.on_progress = None                         # GUI: Fortschritt 0..100
        self.last_backup = None

    def target(self, serie):
        """Firmware mit eingesetzter Seriennummer (genau das, was ins EEPROM kommt, ohne Auffuellung)."""
        return mk1eeprom.bauen(self.fw, serie)

    # --- Geraet
    def _open(self):
        try:
            v = self.opener()
        except OSError as e:
            raise MK1Error(str(e))
        if v is None:
            raise MK1Error(nodev_text())
        say("via", v.text)
        return v

    def read_eeprom(self, mk1, passes=2):
        got = []
        for n in range(passes):
            say("reading", n + 1)
            got.append(mk1.ee_lesen())
        if any(g != got[0] for g in got) or len(got[0]) != GROESSE:
            raise MK1Error(t("read_diff"))
        return got[0]

    # --- Erkennen
    def classify(self, raw):
        """(Art, Text). Art: ni | ziel | eigen | abgebrochen | unbekannt"""
        raw = bytes(raw)
        if len(raw) != GROESSE:
            return "unbekannt", t("k_unbekannt", sha256(raw)[:16])
        serie = serial_from(raw)
        if raw[:SEITE] == b"\xFF" * SEITE:
            return "abgebrochen", t("k_abgebrochen")
        eigen = False
        try:
            _saetze, ende = mk1eeprom.c2_saetze(raw)       # eigene Images: Saetze <= 1023 Byte, streng geprueft
            img = raw[:ende]
            mk1eeprom.pruefen(img)
            eigen = True
        except mk1eeprom.Fehler:
            pass
        if eigen and serie:
            if img == self.target(serie):
                return "ziel", t("k_ziel", PRODUCT, FIRMWARE, serie.strip())
            return "eigen", t("k_eigen", PRODUCT, serie.strip())
        # NIs Firmware (FW 13 hat einen Satz mit 4510 Byte, den c2_saetze ablehnt): C2-Kopf, Device-Deskriptor
        # 17CC:0808 mit bcdDevice < 0x10 im Firmware-Teil und eine Seriennummer
        bcd = descriptor_bcd(raw[:mk1eeprom.BELEGUNG])
        if not eigen and raw[0] == 0xC2 and bcd is not None and bcd < 0x0010 and serie:
            return "ni", t("k_ni", bcd, serie.strip())
        return "unbekannt", t("k_unbekannt", sha256(raw)[:16])

    # --- Backup
    def save_backup(self, raw):
        os.makedirs(self.backup_dir, exist_ok=True)
        sha = sha256(raw)
        for p in glob.glob(os.path.join(self.backup_dir, "*_%s.mk1backup" % sha[:12])):
            if _read(p) == raw:
                say("backup_same", p)
                self.last_backup = p
                return p
        path = os.path.join(self.backup_dir, "MK1_%s_%s.mk1backup" % (
            datetime.datetime.now().strftime("%Y-%m-%d_%H%M%S"), sha[:12]))
        with open(path, "wb") as fh:
            fh.write(raw)
        if _read(path) != raw:
            raise MK1Error("backup file could not be written correctly")
        with open(path + ".txt", "w", encoding="utf-8") as fh:
            fh.write("Maschine MK1 EEPROM backup (8 KB, 24xx64)\nsha256 %s\nbytes %d\ncontent %s\n"
                     "Do not share: may contain Native Instruments firmware.\n"
                     % (sha, len(raw), self.classify(raw)[1]))
        say("backup_saved", path)
        self.last_backup = path
        return path

    # --- Pruefen
    def check(self):
        """Liest zweimal, sichert, erkennt. Schreibt nichts. Rueckgabe (Art, Text, Abbild)."""
        with self._open() as v:
            raw = self.read_eeprom(v.mk1)
        self.save_backup(raw)
        kind, text = self.classify(raw)
        say("fw_is", text)
        if kind == "ziel":
            say("v_done", PRODUCT)
        elif kind == "eigen":
            say("v_update", PRODUCT, FIRMWARE)
        elif kind == "abgebrochen":
            say("v_broken")
        elif kind == "unbekannt":
            say("v_no")
        else:
            say("v_ok", PRODUCT)
        return kind, text, raw

    def backup(self):
        with self._open() as v:
            return self.save_backup(self.read_eeprom(v.mk1))

    # --- Schreiben
    def write(self, mk1, ziel, vorher):
        """ziel (Vielfaches von 32 Byte, ab Adresse 0) schreiben: Seite 0 ungueltig, geaenderte Seiten, Seite 0,
        zuruecklesen. Rueckgabe True, wenn das Zuruecklesen stimmt."""
        ziel, vorher = bytes(ziel), bytes(vorher)
        assert len(ziel) % SEITE == 0 and 0 < len(ziel) <= GROESSE
        seiten = [a for a in range(SEITE, len(ziel), SEITE) if vorher[a:a + SEITE] != ziel[a:a + SEITE]]
        total = len(seiten) + 2
        say("writing", total)
        done = [0]

        def step():
            done[0] += 1
            pct = done[0] * 100 // total
            if self.on_progress:
                self.on_progress(pct)
            elif done[0] % 16 == 0 or done[0] == total:
                sys.stdout.write(t("progress", pct))
                sys.stdout.flush()
        mk1.ee_seite(0, b"\xFF" * SEITE)                # ab hier startet die MK1 als leere FX2 (rettbar), nie halb
        step()
        for a in seiten:
            mk1.ee_seite(a, ziel[a:a + SEITE])
            step()
        mk1.ee_seite(0, ziel[:SEITE])
        step()
        if not self.on_progress:
            print()
        say("verify")
        nachher = mk1.ee_lesen()
        good = nachher[:len(ziel)] == ziel
        say("verify_ok" if good else "verify_bad")
        return good

    def _ask(self, prompt, key):
        f = self.ask
        return f(prompt, key) if getattr(f, "keyed", False) else f(prompt)

    def accept_disclaimer(self):
        if not getattr(self.ask, "keyed", False):       # im Fenster steht der Hinweis auf einer eigenen Seite
            print(disclaimer_text())
        a = self._ask(t("disclaimer_ask", DISCLAIMER_WORD), "disclaimer")
        return " ".join(a.strip().upper().split()) == DISCLAIMER_WORD

    def confirm(self, key="confirm"):
        print(t("warn"))
        return self._ask(t(key, t("yes_word")), key).strip().upper() == t("yes_word")

    def install(self, expect_kind=None):
        with self._open() as v:
            raw = self.read_eeprom(v.mk1)
            self.save_backup(raw)
            if not self.last_backup or _read(self.last_backup) != raw:
                raise MK1Error("no valid backup - nothing written")
            kind, text = self.classify(raw)
            say("fw_is", text)
            if kind == "ziel":
                say("v_done", PRODUCT)
                return True
            if kind == "unbekannt" or (expect_kind is not None and kind != expect_kind):
                say("v_no")
                return False
            serie = serial_from(raw)
            if not serie:
                say("no_serial")
                return False
            ziel = mk1eeprom.ziel_bauen(self.target(serie), raw)
            if not self.accept_disclaimer() or not self.confirm():
                say("cancel")
                return False
            try:
                good = self.write(v.mk1, ziel, raw)
            except (MK1Error, mk1eeprom.Fehler, OSError, AssertionError) as e:
                say("err", e)
                good = False
            if good:
                say("done", PRODUCT)
                if sys.platform == "win32":
                    say("done_win")
                elif sys.platform == "darwin":
                    say("done_mac")
                return True
            say("auto_restore")
            try:
                now = v.mk1.ee_lesen()
                if now == raw or self.write(v.mk1, raw, now):
                    say("restore_ok")
                    return False
            except (MK1Error, mk1eeprom.Fehler, OSError) as e:
                say("err", e)
            say("restore_bad", self.last_backup or "-")
            return False

    # --- Wiederherstellen
    def backups(self):
        return sorted(glob.glob(os.path.join(self.backup_dir, "*.mk1backup")))

    def restore(self, which=None):
        """which: Pfad einer .mk1backup-Datei oder None (fragen)."""
        if which is None:
            files = self.backups()
            lines = "\n".join("  %d  %s  (%s)" % (i + 1, os.path.basename(p), self.classify(_read(p))[1])
                              for i, p in enumerate(files)) or "  " + t("no_backups", self.backup_dir)
            a = self._ask(t("pick_restore", lines), "pick").strip()
            if not (a.isdigit() and 1 <= int(a) <= len(files)):
                say("cancel")
                return False
            which = files[int(a) - 1]
        img = _read(which)
        kind, text = self.classify(img)
        if kind not in KINDS_RESTORE:
            say("backup_bad", text)
            return False
        with self._open() as v:
            current = self.read_eeprom(v.mk1)
            s_old, s_now = serial_from(img), serial_from(current)
            if s_old and s_now and s_old != s_now:
                say("backup_other", s_old.strip(), s_now.strip())
                return False
            if current == img:
                say("same_already")
                return True
            self.save_backup(current)
            if not self.confirm():
                say("cancel")
                return False
            return self.write(v.mk1, img, current)


# --------------------------------------------------------------------------------------------- Start
def install_reedit(target=None, skip_missing=False):
    """Re:Edit MK1 aus dem Installer auf den Rechner legen (reedit_install.py). skip_missing: im Quellbetrieb still."""
    import reedit_install
    if skip_missing and not reedit_install.payload():
        return True
    ok, _path, lines = reedit_install.install(LANG, target)
    for ln in lines:
        print(ln)
    return ok


def main(argv=None, opener=None, ask=input):
    global LANG
    argv = list(sys.argv[1:] if argv is None else argv)
    lang = (locale.getlocale()[0] or os.environ.get("LANG") or "en").lower()
    backup_dir, reedit_dir, interactive = None, None, False
    intro = opener is None and "--no-intro" not in argv
    if "--no-intro" in argv:
        argv.remove("--no-intro")
    cli = "--cli" in argv or opener is not None
    if "--cli" in argv:
        argv.remove("--cli")
    for opt in ("--lang", "--backup-dir", "--reedit-dir"):
        if opt in argv:
            i = argv.index(opt)
            val = argv[i + 1]
            del argv[i:i + 2]
            if opt == "--lang":
                lang = val
            elif opt == "--backup-dir":
                backup_dir = val
            else:
                reedit_dir = val
    LANG = 0 if lang.startswith(("de", "german")) else 1
    if not argv and not cli:
        try:
            import mk1_gui
        except Exception:                               # noqa: BLE001
            mk1_gui = None
        if mk1_gui is not None and mk1_gui.available():
            return mk1_gui.run(sys.modules[__name__], backup_dir, intro)
    say("title", PRODUCT, VERSION)
    if argv and argv[0] == "reedit":                    # nur Re:Edit MK1 einrichten (keine MK1 noetig)
        return 0 if install_reedit(reedit_dir) else 1
    if not transport.is_windows() and opener is None:
        say("mac_note")
    ok = False
    try:
        inst = Installer(opener, backup_dir, ask)
        cmd = argv[0] if argv else None
        if cmd is None:
            interactive = True
            while True:
                print(t("menu", PRODUCT))
                c = ask(t("choice")).strip()
                try:
                    if c == "1":
                        inst.check()
                    elif c == "2":
                        inst.backup()
                    elif c == "3":
                        if inst.install() is True and opener is None:
                            install_reedit(reedit_dir, skip_missing=True)
                    elif c == "4":
                        inst.restore()
                    elif c == "5":
                        ok = True
                        break
                except (MK1Error, mk1eeprom.Fehler, OSError) as e:
                    say("err", e)
        elif cmd == "check":
            ok = inst.check()[0] != "unbekannt"
        elif cmd == "backup":
            ok = bool(inst.backup())
        elif cmd == "install":
            ok = inst.install()
            if ok is True and opener is None:
                install_reedit(reedit_dir, skip_missing=True)
        elif cmd == "restore":
            ok = inst.restore(argv[1] if len(argv) > 1 else None)
        else:
            print(__doc__)
    except (MK1Error, mk1eeprom.Fehler, OSError) as e:
        say("err", e)
    except (KeyboardInterrupt, EOFError):
        print()
    if interactive or (getattr(sys, "frozen", False) and not argv):
        try:
            ask(t("enter"))
        except (KeyboardInterrupt, EOFError):
            pass
    return 0 if ok else 1


if __name__ == "__main__":
    sys.exit(main())
