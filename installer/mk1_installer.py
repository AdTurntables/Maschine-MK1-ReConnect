"""Maschine MK1 - Re:Connect - Installer fuer die Maschine MK1 (Native Instruments, FX2LP). Spielt die eigene, class-compliant
Firmware (USB-MIDI, auch am iPad) ins EEPROM und legt den Editor Re:Edit MK1 mit auf den Rechner.
Vorbild: Re:Connect F1 (installer/reconnect_f1_installer.py).

  ReConnect-MK1-Installer.exe                    Assistent (Fenster)
  ReConnect-MK1-Installer.exe --cli              Textmenue
  ReConnect-MK1-Installer.exe --cli check | backup | install | restore DATEI | reedit | diagnose
  ReConnect-MK1-Installer.exe --cli usb-on [--drop-ni] | usb-off [--keep-ni]     (Windows: WinUSB zuweisen / wieder loesen)
  Optionen: --lang de|en   --backup-dir ORDNER   --reedit-dir ORDNER   --no-intro

Weg zur MK1 (tools/mk1io):
  Windows  ueber WinUSB, den USB-Treiber von Windows. Er wird der MK1 zugewiesen (Adminrechte, Klasse Helfer) und nach dem
           Installieren wieder geloest, damit Windows sie als MIDI-Geraet erkennt.
  macOS    ueber libusb, ohne Treiber.
  Ueberall wird die eigene Firmware zuerst nur in den RAM geladen; laeuft sie dort nicht, wird nichts geschrieben.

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
import contextlib
import datetime
import glob
import hashlib
import io
import json
import locale
import os
import platform
import re
import signal
import sys
import tempfile
import threading
import time

_SRC = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))          # Quellordner bzw. <RES>
for _p in (os.path.join(_SRC, "tools"), os.path.join(_SRC, "installer")):
    if os.path.isdir(_p) and _p not in sys.path:
        sys.path.insert(0, _p)

import mk1eeprom  # noqa: E402
from mk1io import transport  # noqa: E402

PRODUCT = "Maschine MK1 - Re:Connect"
VERSION = "1.0 Beta 3"
FIRMWARE = "Firmware 7"
FIRMWARE_REL = ("firmware", "build", "mk1_midi.iic")
FIRMWARE_SHA = "26d0c16d983467e7d2518638ec2d92dd4e1266f5a30babc67178da424bc4714b"
GROESSE, SEITE = mk1eeprom.GROESSE, mk1eeprom.SEITE
KINDS_RESTORE = ("ni", "eigen", "ziel")
NI_GETESTET = (0x000D,)                                 # NI-Fassungen im EEPROM, mit denen das Installieren am Geraet lief
NI_NEUER = (0x0012,)                                    # neuer als FW 17 aus NIs Treiber, im EEPROM gesehen (GitHub-Issue 1)
EIGEN, NI_RAM = 0x0010, 0x0011                           # bcdDevice: eigene Firmware / FW 17 aus NIs Treiber

# --------------------------------------------------------------------------------------------- Texte
T = {
    "title": ("%s - Installer %s", "%s - installer %s"),
    "menu": ("\n  1  MK1 prüfen (liest nur, sichert automatisch)\n  2  Nur Backup\n  3  %s installieren\n"
             "  4  Backup zurückspielen\n  5  Beenden\n  6  Windows: USB-Zugriff einrichten\n"
             "  7  Windows: USB-Zugriff zurückstellen (danach MIDI-Gerät)\n  8  Diagnose anzeigen",
             "\n  1  Check MK1 (read only, automatic backup)\n  2  Backup only\n  3  Install %s\n"
             "  4  Write back a backup\n  5  Quit\n  6  Windows: set up USB access\n"
             "  7  Windows: reset USB access (then a MIDI device)\n  8  Show diagnosis"),
    "choice": ("Auswahl: ", "Choice: "),
    "enter": ("Enter zum Beenden ...", "Press Enter to quit ..."),
    "err": ("FEHLER: %s", "ERROR: %s"),
    "cancel": ("Abgebrochen. Es wurde nichts geschrieben.", "Cancelled. Nothing was written."),
    "nodev_win": ("Keine MK1 angeschlossen. Die MK1 direkt per USB anschließen (kein Hub), ein paar Sekunden warten, "
                  "erneut prüfen.",
                  "No MK1 connected. Connect the MK1 directly via USB (no hub), wait a few seconds, check again."),
    "need_usb": ("MK1 gefunden. Windows muss ihr für den Installer einmal den eingebauten Treiber WinUSB zuweisen: "
                 "„USB-Zugriff einrichten“ (Textmenü: 6). Es wird nichts heruntergeladen.",
                 "MK1 found. Windows has to assign its built-in WinUSB driver to it once for the installer: "
                 "“Set up USB access” (text menu: 6). Nothing is downloaded."),
    "replug": ("In der MK1 läuft noch die Firmware von NIs Treiber. Die MK1 abziehen, 5 Sekunden warten, wieder anstecken, "
               "dann „USB-Zugriff einrichten“ (Textmenü: 6).",
               "The MK1 is still running the firmware of NI's driver. Unplug the MK1, wait 5 seconds, plug it in again, "
               "then “Set up USB access” (text menu: 6)."),
    "too_many": ("Mehrere MK1 (oder leere Cypress-Geräte) angeschlossen. Bitte nur die eine MK1 angesteckt lassen.",
                 "More than one MK1 (or blank Cypress device) is connected. Please leave only the one MK1 plugged in."),
    "ram_note": ("In der MK1 läuft jetzt vorübergehend %s; im EEPROM ist nichts geändert. Nach dem Abziehen startet wieder "
                 "ihr EEPROM.",
                 "The MK1 is temporarily running %s; nothing was changed in the EEPROM. After unplugging it starts "
                 "from its EEPROM again."),
    "usb_on_ok": ("USB-Zugriff eingerichtet.", "USB access is set up."),
    "usb_off_ok": ("USB-Zugriff zurückgestellt. Die MK1 jetzt abziehen und wieder anstecken.",
                   "USB access reset. Now unplug the MK1 and plug it in again."),
    "usb_replug": ("Fast fertig: Der alte Treiber läuft noch, bis die MK1 abgezogen wird. MK1 abziehen, 5 Sekunden warten, "
                   "wieder anstecken und noch einmal „USB-Zugriff einrichten“ (Textmenü: 6). Hilft das nicht: Computer neu "
                   "starten.",
                   "Almost done: the old driver keeps running until the MK1 is unplugged. Unplug the MK1, wait 5 seconds, "
                   "plug it in and “Set up USB access” once more (text menu: 6). If that does not help, restart the "
                   "computer."),
    "usb_reboot": ("Windows braucht dafür einen Neustart. Bitte den Computer neu starten.",
                   "Windows needs a restart for this. Please restart the computer."),
    "usb_pkg_bad": ("Ein Treiberpaket ließ sich nicht entfernen: %s", "A driver package could not be removed: %s"),
    "usb_still": ("Die MK1 hängt noch am USB-Zugriff des Installers. Bitte noch einmal versuchen.",
                  "The MK1 still has the installer's USB access. Please try again."),
    "not_open": ("USB-Zugriff ist eingerichtet, die MK1 lässt sich aber nicht öffnen (%s). MK1 abziehen, 5 Sekunden warten, "
                 "wieder anstecken, noch einmal „USB-Zugriff einrichten“ (Textmenü: 6). Hilft das nicht: Computer neu "
                 "starten.",
                 "USB access is set up, but the MK1 cannot be opened (%s). Unplug the MK1, wait 5 seconds, plug it in, "
                 "“Set up USB access” once more (text menu: 6). If that does not help, restart the computer."),
    "ni_back": ("MK1 gefunden. NIs Treiber ist installiert und übernimmt sie bei jedem Einstecken. Damit der Installer "
                "arbeiten kann, muss er entfernt werden: „USB-Zugriff einrichten“ (Textmenü: 6). Für die Maschine-Software "
                "lässt er sich später neu installieren.",
                "MK1 found. NI's driver is installed and takes it over every time it is plugged in. For the installer to "
                "work it has to be removed: “Set up USB access” (text menu: 6). For the Maschine software it can be "
                "reinstalled later."),
    "ni_first": ("NIs Treiber ist noch installiert und nimmt die MK1 sonst wieder zurück. Bitte mit Entfernen einrichten "
                 "(Kommandozeile: usb-on --drop-ni).",
                 "NI's driver is still installed and would take the MK1 back. Please set up with removal (command line: "
                 "usb-on --drop-ni)."),
    "ask_drop": ("NIs Treiber für die MK1 jetzt entfernen? JA oder Enter für nein: ",
                 "Remove NI's driver for the MK1 now? YES or Enter for no: "),
    "usb_pkg": ("Treiberpaket entfernt: %s", "Driver package removed: %s"),
    "usb_denied": ("Ohne die Bestätigung von Windows (Adminrechte) geht es nicht. Es wurde nichts geändert.",
                   "This does not work without the Windows confirmation (administrator rights). Nothing was changed."),
    "usb_fail": ("Der Treiberwechsel hat nicht geklappt: %s", "Changing the driver failed: %s"),
    "ask_keep": ("Hat die MK1 wieder NIs Firmware, und soll NIs Treiber bleiben? JA oder Enter für nein: ",
                 "Does the MK1 have NI's firmware again, and should NI's driver stay? YES or Enter for no: "),
    "usb_only_win": ("Das wird nur unter Windows gebraucht.", "This is only needed on Windows."),
    "nodev_usb": ("Keine MK1 gefunden. Die MK1 per USB direkt anschließen (kein Hub), Maschine und Controller Editor "
                  "beenden. Linux: Zugriffsrechte für USB 17cc:0808 und 04b4:8613 (udev-Regel) nötig.",
                  "No MK1 found. Connect the MK1 directly via USB (no hub), close Maschine and Controller Editor. "
                  "Linux: access rights for USB 17cc:0808 and 04b4:8613 (udev rule) are needed."),
    "mac_note": ("Hinweis: Am Mac spricht der Installer die MK1 direkt über libusb an (kein Treiber nötig). Dieser Weg "
                 "ist experimentell und an der MK1 noch nicht getestet. Backup und automatischer Rückweg gelten wie "
                 "unter Windows.",
                 "Note: on the Mac the installer talks to the MK1 directly via libusb (no driver needed). This path "
                 "is experimental and not yet tested on the MK1. Backup and automatic rollback work as on Windows."),
    "serial_backup": ("Seriennummer %s aus dem Backup übernommen.", "Serial number %s taken from the backup."),
    "changed": ("Der Inhalt der MK1 ist nicht mehr der von der Prüfung. Bitte erneut prüfen. Es wurde nichts geschrieben.",
                "The MK1's content is no longer what was checked. Please check again. Nothing was written."),
    "serial_ask": ("Die Seriennummer in der MK1 fehlt. Das einzige Backup auf diesem Computer gehört zur MK1 mit %s. "
                   "Ist das diese MK1? (Aufkleber auf der Unterseite vergleichen)",
                   "The serial number in the MK1 is missing. The only backup on this computer belongs to the MK1 with %s. "
                   "Is it this MK1? (compare the label on the bottom)"),
    "serial_diff": ("Nach dem unterbrochenen Schreiben passt die Seriennummer in der MK1 (%s) nicht zum Backup (%s). Bitte "
                    "zuerst „Erweitert“ > „Backup zurückspielen“ (Textmenü: 4), danach installieren.",
                    "After the interrupted write the serial number in the MK1 (%s) does not match the backup (%s). Please "
                    "use “Advanced” > “Write back a backup” (text menu: 4) first, then install."),
    "other_ask": ("Das Backup nennt die Seriennummer %s, in der MK1 steht nach dem unterbrochenen Schreiben %s. Gehört das "
                  "Backup sicher zu dieser MK1? (Aufkleber auf der Unterseite vergleichen)",
                  "The backup has serial number %s, after the interrupted write the MK1 shows %s. Does the backup definitely "
                  "belong to this MK1? (compare the label on the bottom)"),
    "ask_yes": ("%s eintippen für ja: ", "Type %s for yes: "),
    "rescue_usb": ("Die MK1 ist noch zu retten: abziehen, 5 Sekunden warten, wieder anstecken, „USB-Zugriff einrichten“, "
                   "dann „Backup zurückspielen“ mit: %s",
                   "The MK1 can still be rescued: unplug it, wait 5 seconds, plug it in again, “Set up USB access”, then "
                   "“Write back a backup” with: %s"),
    "rescue_weg": ("Die MK1 ist nicht mehr da, das Schreiben ist unvollständig. Sie ist noch zu retten: wieder anstecken, dann "
                   "„Noch einmal versuchen“. Backup: %s",
                   "The MK1 is gone and the write is incomplete. It can still be rescued: plug it in again, then “Try again”. "
                   "Backup: %s"),
    "own_restored": ("In der MK1 ist wieder %s. Jetzt „USB-Zugriff zurückstellen“ (Textmenü: 7, dort Enter), dann die MK1 "
                     "abziehen und wieder anstecken.",
                     "%s is back in the MK1. Now “Reset USB access” (text menu: 7, press Enter there), then unplug the MK1 "
                     "and plug it in again."),
    "midi_zu": ("Ein anderes Programm hält die MK1 als MIDI-Gerät fest. Bitte alle Musikprogramme und den Editor Re:Edit MK1 "
                "schließen, die MK1 angesteckt lassen und noch einmal „USB-Zugriff einrichten“ (Textmenü: 6).",
                "Another program is using the MK1 as a MIDI device. Please close all music programs and the Re:Edit MK1 "
                "editor, leave the MK1 plugged in and “Set up USB access” once more (text menu: 6)."),
    "ni_restored": ("NIs Firmware ist wieder in der MK1. Jetzt „USB-Zugriff zurückstellen“ (Textmenü: 7, dort JA), dann neu "
                    "einstecken. Wurde NIs Treiber entfernt, ihn neu installieren.",
                    "NI's firmware is back in the MK1. Now “Reset USB access” (text menu: 7, answer YES), then plug it in "
                    "again. If NI's driver was removed, reinstall it."),
    "replug_oft": ("Der alte Treiber gibt die MK1 nicht frei. Bitte den Computer neu starten und dann noch einmal „Installation "
                   "starten“.",
                   "The old driver does not release the MK1. Please restart the computer and then “Start installation” again."),
    "retry": ("Neuer Versuch (%d von %d) ...", "Trying again (%d of %d) ..."),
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
    "k_unbekannt": ("unbekannter Inhalt (SHA-256 %s..., Kopf %s, Version %s, Seriennummer %s)",
                    "unknown content (SHA-256 %s..., header %s, version %s, serial number %s)"),
    "fw_is": ("In der MK1: %s", "In the MK1: %s"),
    "v_ok": ("Die MK1 ist geeignet. %s kann installiert werden.", "The MK1 is suitable. %s can be installed."),
    "ni_neu": ("In deiner MK1 steckt NIs Firmware %d. Damit ist die Installation noch nicht an einer echten MK1 getestet.",
               "Your MK1 contains NI's firmware %d. Installing over it has not been tested on a real MK1 yet."),
    "v_done": ("%s ist schon installiert.", "%s is already installed."),
    "v_update": ("Eine andere Fassung von %s ist installiert. Installieren bringt %s; deine Belegung aus Re:Edit bleibt.",
                 "A different build of %s is installed. Installing brings %s; your Re:Edit mapping stays."),
    "v_broken": ("Ein Schreibvorgang wurde unterbrochen. Installieren oder ein Backup zurückspielen.",
                 "A write was interrupted. Install, or write back a backup."),
    "v_no": ("Der Inhalt ist unbekannt. Es wird nichts geschrieben.", "The content is unknown. Nothing will be written."),
    "no_serial": ("Die Seriennummer der MK1 wurde im EEPROM nicht gefunden. Es wird nichts geschrieben.",
                  "The MK1's serial number was not found in the EEPROM. Nothing will be written."),
    "no_serial_broken": ("Die Seriennummer fehlt nach dem unterbrochenen Schreiben. Bitte „Erweitert“ > „Backup zurückspielen“ (Textmenü: 4) und das "
                         "Backup dieser MK1 wählen, danach installieren.",
                         "The serial number is missing after the interrupted write. Please use “Advanced” > “Write back a backup” (text menu: 4) with "
                         "this MK1's backup, then install."),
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
                    "„Erweitert“ > „Backup zurückspielen“ (Textmenü: 4) wählen.",
                    "Restore failed. Backup: %s. Do not unplug the MK1; restart the installer and choose "
                    "“Advanced” > “Write back a backup” (text menu: 4)."),
    "done": ("Fertig. %s ist im EEPROM. Belegung ändern: Re:Edit MK1.",
             "Done. %s is in the EEPROM. Change the mapping: Re:Edit MK1."),
    "done_win": ("Windows: jetzt noch „Als MIDI-Gerät freigeben“ (Textmenü: 7), dann die MK1 abziehen und wieder anstecken.",
                 "Windows: now “Release as MIDI device” (text menu: 7), then unplug the MK1 and plug it in again."),
    "done_mac": ("macOS: Die MK1 kurz abziehen und wieder anstecken. Sie erscheint in „Audio-MIDI-Setup“.",
                 "macOS: unplug the MK1 briefly and plug it in again. It shows up in “Audio MIDI Setup”."),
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


def hinweis_version(raw):
    """Hinweis, wenn im EEPROM eine NI-Fassung steckt, mit der das Installieren am Geraet noch nicht erprobt ist, sonst ''."""
    bcd = descriptor_bcd(bytes(raw)[:mk1eeprom.BELEGUNG])
    return "" if bcd is None or bcd in NI_GETESTET or bcd == EIGEN else t("ni_neu", bcd)


def unbekannt_text(raw):
    """Woran die Erkennung scheitert - fuer Rueckmeldungen, ohne Seriennummer und ohne Inhalt."""
    bcd = descriptor_bcd(raw[:mk1eeprom.BELEGUNG])
    return t("k_unbekannt", sha256(raw)[:16], "%02X" % raw[0] if raw else "-", "-" if bcd is None else bcd,
             ("gefunden", "found")[LANG] if serial_from(raw) else ("fehlt", "missing")[LANG])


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
    return transport.problem() or t("nodev_win" if transport.is_windows() else "nodev_usb")


# --------------------------------------------------------------------------------------------- Windows: USB-Zugriff
def _self_args():
    """Dieses Programm noch einmal aufrufen: (exe, Argumente davor)"""
    return (sys.executable, []) if getattr(sys, "frozen", False) else (sys.executable, ["-I", os.path.abspath(__file__)])


class KeinHelfer(OSError):
    """Der Helfer mit Adminrechten liess sich nicht erreichen (nicht: vom Nutzer abgelehnt)."""


class Helfer:
    """Ein zweiter Aufruf dieses Programms mit Adminrechten, der bis zum Schliessen offen bleibt: So fragt Windows im
    ganzen Ablauf nur einmal. Er kennt nur den Treiberwechsel der MK1 (usb_do) und liest nichts Ausfuehrbares: Auftraege
    und Antworten sind JSON ueber eine Pipe mit Zufallsname und Schluessel."""

    def __init__(self, starter=None, frist=60):
        self.starter, self.frist = starter, frist
        self.c = self.p = None
        self.ende = False                               # Fenster zu: nicht noch einmal nach Adminrechten fragen

    def _start(self):
        from multiprocessing.connection import Listener
        starter = self.starter
        if starter is None:
            from mk1io import windrv
            starter = windrv.start_elevated
        name, key = "\\\\.\\pipe\\mk1-" + os.urandom(16).hex(), os.urandom(32)
        horcher = Listener(name, "AF_PIPE", authkey=key)
        exe, args = _self_args()
        self.p = starter(exe, args + ["--cli", "usb-helper", "--pipe", name, "--key", key.hex()])
        da, erg = threading.Event(), []

        def annehmen():
            try:
                erg.append(horcher.accept())
            except Exception as e:                      # noqa: BLE001 - Grund unten melden
                erg.append(e)
            da.set()
        threading.Thread(target=annehmen, daemon=True).start()
        ende = time.monotonic() + self.frist
        while not da.wait(0.2) and time.monotonic() < ende and self.p.laeuft():
            pass
        da.wait(0.5)
        if not erg or isinstance(erg[0], Exception):
            self.close()
            raise KeinHelfer("helper: %s" % (erg[0] if erg else "no answer"))
        horcher.close()
        self.c = erg[0]

    def ruf(self, **auftrag):
        """Auftrag ausfuehren lassen: (Ergebnis wie usb_do, Text)."""
        if self.ende:
            raise OSError("closed")
        if self.c is None:
            self._start()
        try:
            self.c.send_bytes(json.dumps(auftrag).encode())
            if not self.c.poll(180):
                raise OSError("helper: timeout")
            r = json.loads(self.c.recv_bytes().decode())
        except (OSError, EOFError, ValueError) as e:
            self.close()
            raise OSError("helper: %s" % (e or "closed"))
        return r["r"], r["text"]

    def close(self):
        for x in (self.c, self.p):
            if x is not None:
                try:
                    x.close()
                except OSError:
                    pass
        self.c = self.p = None


def usb_auftrag(on, keep_ni, drop_ni):
    """usb_do mit eingesammelter Ausgabe: (Ergebnis, Text). Fehler werden zu False und Text."""
    out = io.StringIO()
    try:
        with contextlib.redirect_stdout(out):
            ok = usb_do(on, keep_ni, drop_ni=drop_ni)
    except Exception as e:                              # noqa: BLE001 - Grund an den aufrufenden Installer melden
        out.write(t("usb_fail", e))
        ok = False
    return ok, out.getvalue()


def helfer_dienst(pipe, key):
    """Die Seite mit Adminrechten: Auftraege annehmen, bis der Installer die Pipe schliesst."""
    global LANG
    from multiprocessing.connection import Client
    try:
        c = Client(pipe, "AF_PIPE", authkey=bytes.fromhex(key))
    except Exception:                                   # noqa: BLE001 - Installer schon zu: still enden, kein Fehlerfenster
        return 1
    with c:
        while True:
            try:
                a = json.loads(c.recv_bytes().decode())
            except (EOFError, OSError, ValueError):
                return 0
            LANG = 1 if a.get("lang") else 0
            ok, text = usb_auftrag(a.get("on") is True, a.get("keep_ni") is True, a.get("drop_ni") is True)
            try:
                c.send_bytes(json.dumps({"r": ok, "text": text}).encode())
            except OSError:                             # Installer mittendrin geschlossen: Zuweisung nicht stehen lassen
                if a.get("on") is True:
                    usb_auftrag(False, True, False)
                return 0


REPLUG = "replug"                                       # Ergebnis von usb_do/usb_access: erst neu einstecken
CODE_REPLUG = 3                                         # dasselbe als Exitcode


def usb_access(on, keep_ni=False, runner=None, drop_ni=False, helfer=None, still=False):
    """WinUSB zuweisen (on) oder loesen. Holt sich dafuer Adminrechte: das Programm ruft sich selbst mit usb-on/usb-off
    auf, Windows fragt nach. True, wenn es geklappt hat; REPLUG, wenn erst neu eingesteckt werden muss.
    helfer: laufender Helfer (eine Nachfrage fuer alles). still: nur bei Misserfolg etwas ausgeben."""
    if not transport.is_windows():
        say("usb_only_win")
        return False
    if helfer is not None:
        try:
            ok, text = helfer.ruf(on=bool(on), keep_ni=bool(keep_ni), drop_ni=bool(drop_ni), lang=LANG)
            if text.strip() and not (still and ok):
                print(text.strip())
            return ok
        except KeinHelfer:
            pass                                        # dann der einfache Weg mit eigener Nachfrage
        except OSError as e:
            say("usb_denied") if e.args and e.args[0] == 1223 else say("usb_fail", e)
            return False
    from mk1io import windrv
    fd, log = tempfile.mkstemp(prefix="mk1usb_", suffix=".txt")
    os.close(fd)
    exe, args = _self_args()
    args += ["--cli", "usb-on" if on else "usb-off", "--lang", "de" if LANG == 0 else "en", "--log", log]
    if keep_ni:
        args.append("--keep-ni")
    if drop_ni:
        args.append("--drop-ni")
    try:
        code = (runner or windrv.run_elevated)(exe, args)
        text = _read(log).decode("utf-8", "replace").strip()
        ok = REPLUG if code == CODE_REPLUG else code == 0
        if text and not (still and ok):
            print(text)
        return ok
    except OSError as e:
        say("usb_denied") if e.args and e.args[0] == 1223 else say("usb_fail", e)
        return False
    finally:
        try:
            os.remove(log)
        except OSError:
            pass


def _zuweisen(drv, dev, connect, sleep):
    """dev WinUSB geben und bis zur laufenden, wirklich geoeffneten eigenen Firmware bringen. Nach dem RAM-Laden meldet sich
    die MK1 mit anderer bcdDevice, Windows nimmt ihr WinUSB dabei wieder weg: dann noch einmal zuweisen.
    True = offen, REPLUG = erst neu einstecken, False = ein anderes Programm haelt die MK1 fest (Meldung ist ausgegeben)."""
    eigen = dev.bcd == EIGEN and not dev.blank
    if not dev.ready and drv.assign_winusb(dev.instance) and not eigen:
        return REPLUG
    offen = mal = 0
    while True:
        try:
            v = connect()
        except transport.BrauchtTreiber as e:
            mal += 1
            if e.dev is None or e.dev.bcd != EIGEN or e.dev.blank or mal > 2:
                raise MK1Error(t("need_usb"))
            drv.assign_winusb(e.dev.instance)           # klemmt der alte Treiber, zeigt es sich beim Oeffnen
            dev, eigen, offen = e.dev, True, 0
            continue
        except transport.NichtOffen:                    # gleich nach dem Zuweisen noch nicht bereit
            offen += 1
            if offen == 3 and eigen:                    # eingetragen, aber der alte Treiber laeuft noch
                drv.assign_winusb(dev.instance)
            if offen > 5:
                if not eigen:
                    raise
                say("midi_zu")                          # neu einstecken hilft hier nicht: das RAM-Laden finge von vorn an
                return False
            sleep(1)
            continue
        if v is None:
            raise MK1Error(t("nodev_win"))
        v.close()
        return True


def usb_do(on, keep_ni=False, drv=None, drop_ni=False, sleep=time.sleep, connect=None):
    """Der eigentliche Wechsel (laeuft mit Adminrechten). drop_ni: beim Zuweisen NIs Treiberpaket entfernen."""
    if drv is None:
        from mk1io import windrv as drv
    reboot, bad, sperrt = False, [], [inf for inf, _v in drv.driver_packages(True)]
    if drop_ni if on else not keep_ni:                  # sonst nimmt NIs Treiber die MK1 wieder (Code 10, kein MIDI)
        for inf, _ver in drv.driver_packages():
            try:
                reboot = drv.delete_package(inf) or reboot
                say("usb_pkg", inf)
            except OSError as e:                        # trotzdem weiter: das Loesen darf daran nicht haengen
                if inf in sperrt:                       # gbxavs.inf allein nimmt die MK1 nicht
                    bad.append(inf)
                say("usb_pkg_bad", e)
    if on:
        if drop_ni:
            drv.rescan()
            sleep(2)
        devs = drv.devices()
        if not devs:
            raise MK1Error(t("nodev_win"))
        if len(devs) > 1:
            raise MK1Error(t("too_many"))
        dev = devs[0]
        if dev.bcd == NI_RAM and not dev.blank:         # NIs Treiber laeuft: Zuweisen haelt nicht bis nach dem Einstecken
            if bad:
                return False
            if drv.driver_packages(True):
                say("ni_first")
                return False
            reboot = True
        if reboot:
            r = REPLUG
        else:
            if connect is None:
                fw = load_firmware()
                connect = lambda: transport.open_device(fw, log=print, sleep=sleep)     # noqa: E731
            r = _zuweisen(drv, dev, connect, sleep)
        if r:
            say("usb_replug" if r == REPLUG else "usb_on_ok")
        return r
    for d in drv.devices(present=False):
        if d.ours:
            reboot = drv.release(d.instance) or reboot
    drv.rescan()
    if any(d.ours for d in drv.devices(present=False)) and not reboot:
        say("usb_still")
        return False
    say("usb_reboot" if reboot else "usb_off_ok")
    return not bad


def ni_packages():
    """Ein Treiberpaket installiert, das die MK1 beim Einstecken uebernimmt (NIs gbxusb, auch Zadig)?"""
    if not transport.is_windows():
        return False
    from mk1io import windrv
    return bool(windrv.driver_packages(True))


def ni_stoert(drv=None):
    """Muss NIs Treiberpaket weg, bevor der USB-Zugriff haelt? Ja, wenn es da ist und die MK1 nicht schon unsere Firmware
    faehrt (sonst nimmt NIs Treiber sie bei jedem Einstecken)."""
    if drv is None:
        if not ni_packages():
            return False
        from mk1io import windrv as drv
    return bool(drv.driver_packages(True)) and any(d.blank or d.bcd != EIGEN for d in drv.devices())


def diagnose():
    """Text fuer Fehlermeldungen: System, angesteckte MK1, Treiber. Ohne Seriennummern, ohne EEPROM-Inhalt."""
    out = ["%s - installer %s" % (PRODUCT, VERSION), "System: %s" % platform.platform()]
    if transport.is_windows():
        from mk1io import windrv
        try:
            for d in windrv.devices(present=False):
                out.append("%s: %s, driver %s, problem %s, bcdDevice %s%s" % (
                    "connected" if d.problem is not None else "seen earlier", d.instance.split("\\")[1],
                    d.service or "none", "-" if d.problem is None else d.problem,
                    "?" if d.bcd is None else "0x%04X" % d.bcd, ", set up by this installer" if d.ours else ""))
            if len(out) == 2:
                out.append("no MK1 (17CC:0808) or blank FX2 (04B4:8613) known to Windows")
            for inf, ver in windrv.driver_packages():
                out.append("driver package %s: %s" % (inf, ver))
        except Exception as e:                          # noqa: BLE001 - die Diagnose darf nie selbst scheitern
            out.append("diagnosis failed: %r" % e)
    else:
        out.append(transport.problem() or "libusb ok")
    return "\n".join(out)


class _Ungestoert:
    """Waehrend des Schreibens: Strg+C wird ignoriert, Windows geht nicht in den Ruhezustand."""

    def __enter__(self):
        self.old = None
        if threading.current_thread() is threading.main_thread():
            self.old = signal.signal(signal.SIGINT, signal.SIG_IGN)
        self._sleep(0x80000001)
        return self

    def __exit__(self, *a):
        self._sleep(0x80000000)
        if self.old is not None:
            signal.signal(signal.SIGINT, self.old)

    @staticmethod
    def _sleep(flags):
        if sys.platform == "win32":
            import ctypes
            f = ctypes.windll.kernel32.SetThreadExecutionState
            f.argtypes = [ctypes.c_uint]
            f(flags)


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
        self.need_usb = False                           # Windows: WinUSB fehlt noch
        self.need_replug = False                        # Windows: als Naechstes neu einstecken
        self.ni_back = False                            # Windows: NIs Treiberpaket muss erst weg
        self.writing = False                            # GUI: jetzt nicht schliessen
        self.angefangen = False                         # der letzte install()-Aufruf hat zu schreiben begonnen
        self.weg = False                                # beim letzten Oeffnen war keine MK1 da
        self.hinweis = ""                               # GUI: Hinweis vor dem Schreiben (NI-Fassung noch nicht erprobt)
        self.gefuehrt = False                           # der gefuehrte Ablauf gibt die MK1 selbst frei

    def target(self, serie):
        """Firmware mit eingesetzter Seriennummer (genau das, was ins EEPROM kommt, ohne Auffuellung)."""
        return mk1eeprom.bauen(self.fw, serie)

    # --- Geraet
    def _open(self):
        self.need_usb = self.need_replug = self.ni_back = self.weg = False
        try:
            for n in range(4):
                try:
                    v = self.opener()
                    break
                except transport.NichtOffen:            # gleich nach der Neuanmeldung manchmal noch nicht bereit
                    if n == 3:
                        raise
                    self.sleep(1)
        except transport.BrauchtTreiber as e:
            self.need_usb = True
            self.ni_back = e.dev is not None and (e.dev.blank or e.dev.bcd != EIGEN) and ni_packages()
            raise MK1Error(t("ni_back" if self.ni_back else "need_usb"))
        except transport.NeuEinstecken:
            self.need_replug = True
            raise MK1Error(t("replug"))
        except transport.NichtOffen as e:
            self.need_replug = True
            raise MK1Error(t("not_open", e))
        except transport.ZuViele:
            raise MK1Error(t("too_many"))
        except OSError as e:
            raise MK1Error(str(e))
        if v is None:
            self.weg = True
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
            return "unbekannt", unbekannt_text(raw)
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
        # 17CC:0808 mit bcdDevice < 0x10 oder einer bekannten neueren Fassung im Firmware-Teil und eine Seriennummer
        bcd = descriptor_bcd(raw[:mk1eeprom.BELEGUNG])
        if not eigen and raw[0] == 0xC2 and bcd is not None and (bcd < 0x0010 or bcd in NI_NEUER) and serie:
            return "ni", t("k_ni", bcd, serie.strip())
        return "unbekannt", unbekannt_text(raw)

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
        self.hinweis = hinweis_version(raw) if kind == "ni" else ""
        if self.hinweis:
            print(self.hinweis)
        if kind not in ("eigen", "ziel"):
            say("ram_note", PRODUCT)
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

    def _reopen(self, v):
        """Nach einem Fehler die Verbindung neu aufbauen (gleiches Verbindungs-Objekt)."""
        v.close()
        self.sleep(1.5)
        n = self._open()
        v.mk1, v._closer = n.mk1, n._closer

    def _bring_back(self, v, ziel, serie, versuche=3):
        """ziel ins EEPROM bringen, auch nach Fehlern: mehrmals, ab dem 2. Mal mit neuer Verbindung. True = geprueft."""
        for n in range(1, versuche + 1):
            try:
                if n > 1:
                    say("retry", n, versuche)
                    self._reopen(v)
                now = v.mk1.ee_lesen()
                s_now = serial_from(now)
                heil = now[:SEITE] != b"\xFF" * SEITE   # nach einem Abbruch kann die Seriennummer selbst kaputt sein
                if heil and serie and s_now and s_now != serie:  # inzwischen eine andere MK1 angesteckt
                    say("backup_other", serie.strip(), s_now.strip())
                    return False
                if now == ziel or self.write(v.mk1, ziel, now):
                    return True
            except Exception as e:                      # noqa: BLE001 - jeder Fehler: noch ein Versuch
                say("err", e)
        return False

    def _nicht_zurueck(self, backup):
        """Meldung, wenn das Zurueckspielen auch nach allen Versuchen nicht ging."""
        if self.weg and self.gefuehrt:
            say("rescue_weg", backup)
        else:
            say("rescue_usb" if self.need_usb or self.need_replug or (self.weg and transport.is_windows()) else "restore_bad",
                backup)

    def _serie_aus_backup(self):
        """Nach abgebrochenem Schreiben: die Seriennummer, wenn alle Backups auf diesem Rechner dieselbe haben."""
        found = set()
        for p in self.backups():
            raw = _read(p)
            if self.classify(raw)[0] in KINDS_RESTORE:
                found.add(serial_from(raw))
        found.discard(None)
        return found.pop() if len(found) == 1 else None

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

    def _ja(self, key, *args):
        """Sicherheitsfrage mitten im Ablauf (im Fenster ein eigener Dialog)."""
        if getattr(self.ask, "keyed", False):
            return self.ask(t(key, *args), "frage") == t("yes_word")
        print(t(key, *args))
        return self.ask(t("ask_yes", t("yes_word"))).strip().upper() == t("yes_word")

    @staticmethod
    def _backup_intakt(path, img):
        """Pruefsumme aus dem Dateinamen bzw. der .txt daneben; ohne beides gilt nur die Inhaltspruefung."""
        m = re.search(r"_([0-9a-f]{12})\.mk1backup$", path, re.IGNORECASE)
        if not m and os.path.exists(path + ".txt"):
            m = re.search(r"^sha256 ([0-9a-f]{64})", _read(path + ".txt").decode("utf-8", "replace"), re.MULTILINE)
        return not m or sha256(img).startswith(m.group(1).lower())

    def install(self, expect_kind=None):
        self.angefangen = False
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
            if kind == "unbekannt":
                say("v_no")
                return False
            if expect_kind is not None and kind != expect_kind:
                say("changed")
                return False
            serie = serial_from(raw)
            self.hinweis = hinweis_version(raw) if kind == "ni" else ""
            if self.hinweis and not self.gefuehrt:      # im gefuehrten Ablauf steht er schon in der Frage davor
                print(self.hinweis)
            if kind == "abgebrochen":
                alt = self._serie_aus_backup()
                if serie and alt and alt != serie:      # kaputte Seriennummer nicht dauerhaft uebernehmen
                    say("serial_diff", serie.strip(), alt.strip())
                    return False
                if alt and not serie:
                    if not self._ja("serial_ask", alt.strip()):
                        say("cancel")
                        return False
                    serie = alt
                    say("serial_backup", serie.strip())
            if not serie:
                say("no_serial_broken" if kind == "abgebrochen" else "no_serial")
                return False
            ziel = mk1eeprom.ziel_bauen(self.target(serie), raw)
            self.writing = True                         # schon vor der Freigabe: dazwischen darf nichts beendet werden
            try:
                if not self.accept_disclaimer() or not self.confirm():
                    say("cancel")
                    return False
                with _Ungestoert():
                    try:
                        self.angefangen = True
                        good = self.write(v.mk1, ziel, raw)
                    except Exception as e:              # noqa: BLE001 - nach jedem Fehler zurueck
                        say("err", e)
                        good = False
                    if not good:
                        say("auto_restore")
                        if self._bring_back(v, raw, serie):
                            say("restore_ok")
                            if kind == "abgebrochen":   # "vorher" war schon unvollstaendig
                                say("v_broken")
                        else:
                            self._nicht_zurueck(self.last_backup or "-")
                        return False
            finally:
                self.writing = False
            say("done", PRODUCT)
            if sys.platform == "win32":
                if not self.gefuehrt:
                    say("done_win")
            elif sys.platform == "darwin":
                say("done_mac")
            return True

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
        if kind not in KINDS_RESTORE or not self._backup_intakt(which, img):
            say("backup_bad", text)
            return False
        with self._open() as v:
            current = self.read_eeprom(v.mk1)
            s_old, s_now = serial_from(img), serial_from(current)
            if s_old and s_now and s_old != s_now:
                if current[:SEITE] != b"\xFF" * SEITE:
                    say("backup_other", s_old.strip(), s_now.strip())
                    return False
                if not self._ja("other_ask", s_old.strip(), s_now.strip()):
                    say("cancel")
                    return False
            if current == img:
                say("same_already")
                return True
            self.save_backup(current)
            self.writing = True
            try:
                if not self.confirm():
                    say("cancel")
                    return False
                with _Ungestoert():
                    if self._bring_back(v, img, s_old):
                        if sys.platform == "win32":
                            say("ni_restored" if kind == "ni" else "own_restored", *(() if kind == "ni" else (PRODUCT,)))
                        return True
                    self._nicht_zurueck(which)
                    return False
            finally:
                self.writing = False


# --------------------------------------------------------------------------------------------- Gefuehrter Ablauf
class Gefuehrt:
    """Installieren in einem Zug: USB-Zugriff, noetigenfalls neu einstecken (wird erkannt), pruefen und sichern, nach
    Freigabe schreiben, als MIDI-Geraet freigeben, neu einstecken und nachsehen, ob sie laeuft. Benutzt nur Installer und
    usb_access; geschrieben wird allein in Installer.install().

      usb(on, keep_ni=, drop_ni=)  Treiberwechsel wie usb_access (None: nicht Windows)
      freigabe(kind)               fragt unmittelbar vor dem Schreiben, True = ja
      meld(stufe)                  zugriff | replug | anstecken | pruefen | schreiben | freigeben | replug2 | anstecken2
    """
    TAKT, RUHE, DA, MIDI = 0.3, 2.0, 15.0, 20.0           # Sekunden

    def __init__(self, inst, usb, freigabe, meld, drv=None, sleep=time.sleep):
        self.inst, self.usb, self.freigabe, self.meld, self.sleep = inst, usb, freigabe, meld, sleep
        if usb is not None and drv is None:
            from mk1io import windrv as drv
        self.drv = drv
        self.stop = threading.Event()                   # Nutzer will nicht weiter warten

    def run(self, ni_weg=False):
        """ni_weg: Der Nutzer hat zugestimmt, dass NIs Treiberpaket entfernt wird.
        laeuft | ungeprueft | nicht_gesehen | frei_fehlt | abbruch | unbekannt | fehler"""
        self.inst.gefuehrt = True
        try:
            return self._run(ni_weg)
        finally:
            self.inst.gefuehrt = False

    def _run(self, ni_weg):
        if self.usb and not self._zugriff(ni_weg):
            return "abbruch" if self.stop.is_set() else "fehler"
        self.meld("pruefen")
        kind = self.inst.check()[0]
        if kind == "unbekannt":
            self._zurueck()
            say("v_no")
            return "unbekannt"
        if kind != "ziel":
            if not self.freigabe(kind):
                self._zurueck()
                say("cancel")
                return "abbruch"
            self.meld("schreiben")
            if self.inst.install(expect_kind=kind) is not True:
                return "fehler"
        if not self.usb:
            return "ungeprueft"
        self.meld("freigeben")
        if self.usb(False, keep_ni=not ni_weg) is not True:  # ohne Zustimmung nichts von NI entfernen
            return "frei_fehlt"
        self._warte(self.drv.devices, self.DA)          # Windows meldet sie nach dem Loesen von selbst neu an
        self.meld("replug2")
        if not self._neu_eingesteckt("anstecken2"):
            return "ungeprueft"
        if self._warte(self._midi, self.MIDI):
            return "laeuft"
        return "ungeprueft" if self.stop.is_set() else "nicht_gesehen"

    def _zugriff(self, ni_weg):
        for _ in range(3):
            n = len(self.drv.devices())
            if n != 1:
                raise MK1Error(t("too_many" if n else "nodev_win"))
            drop = ni_stoert(self.drv)
            if drop and not ni_weg:
                say("ni_back")
                return False
            self.meld("zugriff")
            r = self.usb(True, drop_ni=drop)
            if r != REPLUG:
                return r is True
            self.meld("replug")
            if not self._neu_eingesteckt("anstecken"):
                say("cancel")
                return False
        say("replug_oft")
        return False

    def _zurueck(self):
        """Es wird nichts geschrieben: der MK1 ihren normalen Treiber wiedergeben."""
        if self.usb:
            self.usb(False, keep_ni=True)

    def _warte(self, bedingung, frist):
        for _ in range(int(frist / self.TAKT)):
            if bedingung():
                return True
            if self.stop.is_set():
                return False
            self.sleep(self.TAKT)
        return bool(bedingung())

    def _neu_eingesteckt(self, stufe):
        """Wartet ohne Frist auf Abziehen und Anstecken. False = der Nutzer wollte nicht warten."""
        weg = da = 0
        while weg < 2:                                  # zweimal hintereinander: kein kurzes Neuanmelden
            weg = 0 if self.drv.devices() else weg + 1
            if self.stop.is_set():
                return False
            self.sleep(self.TAKT)
        self.meld(stufe)
        while da * self.TAKT < self.RUHE:               # Windows Zeit fuer den Treiber lassen
            da = da + 1 if self.drv.devices() else 0
            if self.stop.is_set():
                return False
            self.sleep(self.TAKT)
        return not self.stop.is_set()

    def _midi(self):
        """Genau eine MK1, mit unserer Firmware gestartet, am normalen Treiber von Windows und ohne Problem?"""
        d = self.drv.devices()
        return len(d) == 1 and d[0].bcd == EIGEN and not d[0].blank and d[0].service == "usbccgp" and d[0].problem == 0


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
    keep_ni = "--keep-ni" in argv
    if keep_ni:
        argv.remove("--keep-ni")
    drop_ni = "--drop-ni" in argv
    if drop_ni:
        argv.remove("--drop-ni")
    log = None
    if "--log" in argv:                                 # nur fuer den eigenen Aufruf mit Adminrechten
        i = argv.index("--log")
        log = argv[i + 1]
        del argv[i:i + 2]
    if argv and argv[0] == "usb-helper":                # nur fuer den eigenen Aufruf mit Adminrechten (Klasse Helfer)
        return helfer_dienst(argv[argv.index("--pipe") + 1], argv[argv.index("--key") + 1])
    if argv and argv[0] in ("usb-on", "usb-off"):
        on = argv[0] == "usb-on"
        if log is None:
            ok = usb_access(on, keep_ni, drop_ni=drop_ni)
            return CODE_REPLUG if ok == REPLUG else 0 if ok else 1
        ok, text = usb_auftrag(on, keep_ni, drop_ni)
        with open(log, "w", encoding="utf-8") as fh:
            fh.write(text)
        return CODE_REPLUG if ok == REPLUG else 0 if ok else 1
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
    if argv and argv[0] == "diagnose":
        print(diagnose())
        return 0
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
                    elif c == "6":
                        drop = ni_stoert()
                        if drop and ask(t("ask_drop")).strip().upper() != t("yes_word"):
                            say("cancel")
                        else:
                            usb_access(True, drop_ni=drop)
                    elif c == "7":
                        usb_access(False, keep_ni=ask(t("ask_keep")).strip().upper() == t("yes_word"))
                    elif c == "8":
                        print(diagnose())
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
