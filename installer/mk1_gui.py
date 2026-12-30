"""Fenster des Re:Connect-MK1-Installers (tkinter), nach dem Vorbild von Re:Connect F1 (installer/reconnect_f1_gui.py).

Schritte: Sprache -> Willkommen -> Hinweis (muss bestaetigt werden) -> Installieren (ein Knopf, Klasse Gefuehrt in
mk1_installer.py; auf Wunsch auch der Editor Re:Edit MK1: reedit_install.py) -> Fertig. Unter "Erweitert" liegen die
Einzelschritte (Seiten 3 und 4) und "Backup zurueckspielen ...". Die Arbeit laeuft in einem eigenen Thread; Ausgaben und
Fortschritt kommen ueber eine Warteschlange zurueck.
"""
import os
import queue
import re
import sys
import threading

try:
    import tkinter as tk
    from tkinter import ttk, filedialog
    import tkinter.font as tkfont
except Exception:                                   # noqa: BLE001 - ohne tkinter: Textmenue
    tk = None

BG, PANEL, PANEL2, LINE, TEXT, MUTE, ACC, ACC2, OK, BAD = (
    "#e9ecf1", "#ffffff", "#f4f6f9", "#dde2e9", "#1c2028", "#566070", "#f06a00", "#c65600", "#1fa45d", "#d63c3c")

G = {
    "steps": (["Sprache", "Willkommen", "Hinweis", "Installieren", "Fertig"],
              ["Language", "Welcome", "Notice", "Install", "Done"]),
    "adv": ("Erweitert …", "Advanced …"),
    "e_sub": ("Der Installer prüft deine MK1, sichert ihren Inhalt und spielt die Firmware auf. Lass die MK1 direkt am "
              "Computer angesteckt, bis er etwas anderes sagt.",
              "The installer checks your MK1, backs up its content and writes the firmware. Leave the MK1 plugged directly "
              "into the computer until it tells you otherwise."),
    "e_go": ("Installation starten", "Start installation"),
    "e_again": ("Noch einmal versuchen", "Try again"),
    "e_stop": ("Abbrechen", "Cancel"), "e_skip": ("Ohne Prüfung beenden", "Finish without checking"),
    "e_0": ("Bitte die MK1 anstecken.", "Please plug in the MK1."),
    "e_1": ("MK1 gefunden.", "MK1 found."),
    "e_n": ("Bitte nur eine MK1 angesteckt lassen.", "Please leave only one MK1 plugged in."),
    "e_ni": ("Auf diesem Computer ist NIs Treiber für die MK1 installiert. Er blockiert die neue Firmware und wird deshalb "
             "jetzt entfernt. Die Maschine-Software findet die MK1 danach nicht mehr. Willst du später zurück, installierst "
             "du NIs Treiber einfach neu.\n\nWeiter?",
             "NI's driver for the MK1 is installed on this computer. It blocks the new firmware and is therefore removed "
             "now. The Maschine software will no longer find the MK1. If you want to go back later, simply reinstall NI's "
             "driver.\n\nContinue?"),
    "s_zugriff": ("Zugriff wird eingerichtet …", "Setting up access …"),
    "h_zugriff": ("Fragt Windows nach Adminrechten, bitte bestätigen. Das kommt nur einmal.",
                  "If Windows asks for administrator rights, please confirm. This happens only once."),
    "s_replug": ("Jetzt die MK1 abziehen.", "Now unplug the MK1."),
    "h_replug": ("Der Installer merkt es und macht von selbst weiter. Will Windows den Computer neu starten: jetzt nicht, "
                 "das hat Zeit bis nach der Installation.",
                 "The installer notices and continues by itself. If Windows wants to restart the computer: not now, that can "
                 "wait until after the installation."),
    "h_anstecken": ("Der Installer macht dann von selbst weiter. Den Computer jetzt nicht neu starten.",
                    "The installer then continues by itself. Do not restart the computer now."),
    "s_anstecken": ("Jetzt wieder anstecken.", "Now plug it in again."),
    "s_pruefen": ("MK1 wird geprüft und gesichert …", "Checking and backing up the MK1 …"),
    "h_pruefen": ("Bitte nicht abziehen.", "Please do not unplug."),
    "s_schreiben": ("Firmware wird aufgespielt …", "Writing the firmware …"),
    "h_schreiben": ("Etwa 20 Sekunden. Kabel nicht abziehen, Computer nicht ausschalten oder neu starten!",
                    "About 20 seconds. Do not unplug the cable, switch off or restart the computer!"),
    "s_freigeben": ("Die Firmware ist in der MK1. Freigeben als MIDI-Gerät …",
                    "The firmware is in the MK1. Releasing it as a MIDI device …"),
    "s_replug2": ("Fast fertig: Jetzt die MK1 abziehen.", "Almost done: now unplug the MK1."),
    "h_replug2": ("Der Installer schaut dann nach, ob sie von selbst startet.",
                  "The installer then checks whether it starts by itself."),
    "f_ni": ("Deine MK1 ist geeignet, ihr Inhalt ist gesichert.\n\n%s jetzt aufspielen? Das dauert etwa 20 Sekunden. Dabei "
             "das Kabel nicht abziehen.",
             "Your MK1 is suitable and its content is backed up.\n\nWrite %s now? This takes about 20 seconds. Do not "
             "unplug the cable meanwhile."),
    "f_eigen": ("Eine andere Fassung von %s ist installiert, ihr Inhalt ist gesichert.\n\nJetzt die neue aufspielen? Deine "
                "Belegung bleibt. Das dauert etwa 20 Sekunden. Dabei das Kabel nicht abziehen.",
                "A different build of %s is installed and backed up.\n\nWrite the new one now? Your mapping stays. This "
                "takes about 20 seconds. Do not unplug the cable meanwhile."),
    "f_abgebrochen": ("Ein früherer Schreibvorgang wurde unterbrochen.\n\n%s jetzt aufspielen, um das zu reparieren? Das "
                      "dauert etwa 20 Sekunden. Dabei das Kabel nicht abziehen.",
                      "An earlier write was interrupted.\n\nWrite %s now to repair it? This takes about 20 seconds. Do "
                      "not unplug the cable meanwhile."),
    "r_abbruch": ("Abgebrochen. In der MK1 wurde nichts geändert.", "Cancelled. Nothing was changed in the MK1."),
    "h_abbruch": ("Zum normalen Benutzen die MK1 einmal neu einstecken.", "For normal use, plug the MK1 in again once."),
    "f_probe": ("Zuerst ohne Schreiben ausprobieren: Nein wählen und die MK1 angesteckt lassen. Unsere Firmware läuft dann bis "
                "zum Abziehen nur im Arbeitsspeicher. Pads, Tasten, Regler und Displays prüfen, dann neu starten.",
                "To try it without writing first: choose No and leave the MK1 plugged in. Our firmware then runs in working "
                "memory only, until you unplug it. Check pads, buttons, knobs and displays, then start again."),
    "h_probe": ("Unsere Firmware läuft jetzt bis zum Abziehen im Arbeitsspeicher. Pads, Tasten, Regler und Displays "
                "ausprobieren. Nach dem Abziehen ist die MK1 wie vorher.",
                "Our firmware now runs in working memory until you unplug the MK1. Try pads, buttons, knobs and displays. "
                "After unplugging, the MK1 is as before."),
    "h_abbruch_ni": ("NIs Treiber wurde entfernt. Für die Maschine-Software bitte neu installieren, dann die MK1 neu einstecken.",
                     "NI's driver was removed. For the Maschine software please reinstall it, then plug the MK1 in again."),
    "r_fehler": ("Das hat nicht geklappt.", "That did not work."),
    "d_laeuft": ("Fertig, deine MK1 läuft.", "Done, your MK1 is running."),
    "d_neustart": ("Wollte Windows wegen NIs altem Treiber neu starten? Das hat keine Eile, beim nächsten normalen Neustart räumt "
                   "es die Reste weg.",
                   "Did Windows ask for a restart because of NI's old driver? There is no hurry: the next normal restart clears "
                   "the leftovers."),
    "d_ungeprueft": ("Installiert und geprüft. Zum Starten die MK1 einmal neu einstecken.",
                     "Installed and verified. Plug the MK1 in again once to start it."),
    "d_nicht_gesehen": ("Installiert und geprüft, aber Windows zeigt die MK1 noch nicht als MIDI-Gerät. Bitte den Computer neu "
                        "starten und die MK1 wieder anstecken.",
                        "Installed and verified, but Windows does not show the MK1 as a MIDI device yet. Please restart the "
                        "computer and plug the MK1 in again."),
    "h_haengt": ("Die MK1 hat noch den USB-Zugriff des Installers. Bitte „Erweitert“ und dort „USB-Zugriff zurückstellen“, dann "
                 "neu einstecken.",
                 "The MK1 still has the installer's USB access. Please use “Advanced”, then “Reset USB access”, and plug it in "
                 "again."),
    "d_frei_fehlt": ("Installiert und geprüft. Es fehlt noch „Als MIDI-Gerät freigeben“.",
                     "Installed and verified. “Release as MIDI device” is still missing."),
    "lang_title": "Language  ·  Sprache",
    "lang_sub": "Choose the language for the installer.\nWähle die Sprache für den Installer.",
    "yes": ("Ja", "Yes"), "no": ("Nein", "No"), "ok": ("OK", "OK"),
    "back": ("< Zurück", "< Back"), "next": ("Weiter >", "Next >"), "cancel": ("Abbrechen", "Cancel"),
    "close": ("Schließen", "Close"), "restore": ("Backup zurückspielen …", "Write back a backup …"),
    "welcome_sub": ("Die Maschine MK1 als frei belegbarer USB-MIDI-Controller – auch am iPad, ohne Treiber.",
                    "The Maschine MK1 as a freely mappable USB MIDI controller – also on the iPad, no drivers."),
    "welcome_body": ("Dieser Assistent bringt die Firmware %s auf deine Maschine MK1: Standard-USB-MIDI (class "
                     "compliant) mit Pads samt Anschlag, allen Tasten und Reglern, LEDs, beiden Displays und einem "
                     "kleinen Step-Sequencer. Die Belegung änderst du mit dem Editor Re:Edit MK1.\n\n"
                     "Vorher wird geprüft, ob deine MK1 passt, und ihr EEPROM wird komplett gesichert. "
                     "Mit diesem Backup kommst du jederzeit zu NIs Firmware zurück.",
                     "This wizard puts the %s firmware on your Maschine MK1: standard USB MIDI (class compliant) "
                     "with velocity-sensitive pads, all buttons and knobs, LEDs, both displays and a small step "
                     "sequencer. You change the mapping with the Re:Edit MK1 editor.\n\n"
                     "It first checks that your MK1 is suitable and backs up its whole EEPROM. "
                     "With this backup you can return to NI's firmware at any time."),
    "needs": ("Bitte vorbereiten", "Before you start"),
    "needs_list": (["Maschine MK1 (die erste Maschine, 2009)",
                    "Adminrechte: Windows fragt einmal danach. NIs Treiber ist nicht nötig",
                    "USB-Kabel direkt am Computer, kein Hub; Maschine und Controller Editor geschlossen"],
                   ["Maschine MK1 (the first Maschine, 2009)",
                    "Administrator rights: Windows asks for them once. NI's driver is not needed",
                    "USB cable directly to the computer, no hub; Maschine and Controller Editor closed"]),
    "notice_title": ("Bitte lesen", "Please read"),
    "agree": ("Ich habe diesen Hinweis gelesen und verstanden. Ich benutze %s vollständig auf eigene Gefahr.",
              "I have read and understood this notice. I use %s entirely at my own risk."),
    "check_title": ("MK1 prüfen", "Check MK1"),
    "check_sub": ("Das EEPROM der MK1 (8 KB, dort liegt ihre Firmware) wird zweimal gelesen, automatisch als Backup "
                  "gespeichert und erkannt. Auf die MK1 wird nichts geschrieben.",
                  "The MK1's EEPROM (8 KB, it holds its firmware) is read twice, saved automatically as a backup "
                  "and identified. Nothing is written to the MK1."),
    "check_go": ("Prüfen", "Check"), "check_again": ("Erneut prüfen", "Check again"),
    "running": ("Bitte warten …", "Please wait …"),
    "res_ok": ("Deine MK1 ist geeignet.", "Your MK1 is suitable."),
    "res_done": ("%s ist schon installiert.", "%s is already installed."),
    "res_upd": ("Eine andere Fassung von %s ist installiert. Installieren bringt die neue (deine Belegung bleibt).",
                "A different build of %s is installed. Installing brings the new one (your mapping stays)."),
    "res_broken": ("Ein Schreibvorgang wurde unterbrochen. Installieren repariert das.",
                   "A write was interrupted. Installing repairs it."),
    "res_no": ("Unbekannter Inhalt in der MK1. Es wird nichts geschrieben.",
               "Unknown content in the MK1. Nothing will be written."),
    "res_err": ("Prüfung nicht möglich. Details siehe unten.", "Check not possible. See details below."),
    "backup_dir": ("Backups: %s", "Backups: %s"),
    "inst_title": ("Installieren", "Install"),
    "inst_warn": ("Während des Schreibens (etwa 20 Sekunden) das USB-Kabel nicht trennen. Danach wird das EEPROM zur "
                  "Kontrolle zurückgelesen. Weicht etwas ab, wird automatisch das Backup zurückgespielt.",
                  "Do not unplug the USB cable while writing (about 20 seconds). The EEPROM is then read back for "
                  "verification. On any mismatch the backup is written back automatically."),
    "inst_go": ("Jetzt installieren", "Install now"),
    "inst_confirm": ("%s jetzt in die MK1 schreiben?", "Write %s to the MK1 now?"),
    "inst_ok": ("Installiert und geprüft.", "Installed and verified."),
    "inst_bad": ("Nicht installiert. Details siehe unten.", "Not installed. See details below."),
    "done_title": ("Fertig", "Done"),
    "done_body": ("%s ist in der MK1. Sie meldet sich "
                  "als USB-MIDI-Gerät „Maschine MK1“ – unter Windows, am Mac und am iPad (mit Kamera-Adapter).\n\n"
                  "• Belegung ändern: mit dem Editor Re:Edit MK1\n"
                  "• Sequencer: SHIFT + STEP\n"
                  "• Zurück zu NIs Firmware: „Backup zurückspielen …“",
                  "%s is in the MK1. It "
                  "shows up as the USB MIDI device “Maschine MK1” – on Windows, on the Mac and on the iPad (with camera adapter)."
                  "\n\n"
                  "• Change the mapping: with the Re:Edit MK1 editor\n"
                  "• Sequencer: SHIFT + STEP\n"
                  "• Back to NI's firmware: “Write back a backup …”"),
    "reedit_opt": ("Editor Re:Edit MK1 mit installieren (Startmenü und Desktop)",
                   "Also install the Re:Edit MK1 editor (Start menu and desktop)"),
    "reedit_run": ("Re:Edit MK1 wird installiert …", "Installing Re:Edit MK1 …"),
    "reedit_open": ("Re:Edit MK1 öffnen", "Open Re:Edit MK1"),
    "reedit_again": ("Re:Edit MK1 installieren", "Install Re:Edit MK1"),
    "rs_confirm": ("Dieses Backup jetzt komplett in die MK1 schreiben?\n%s\n\nVorher wird der aktuelle Stand gesichert.",
                   "Write this backup completely to the MK1 now?\n%s\n\nThe current state is backed up first."),
    "rs_ok": ("Zurückgespielt und geprüft.", "Written back and verified."),
    "rs_bad": ("Nicht zurückgespielt. Details im Protokoll.", "Not written back. See the log."),
    "usb_on": ("USB-Zugriff einrichten", "Set up USB access"),
    "usb_off": ("Als MIDI-Gerät freigeben", "Release as MIDI device"),
    "usb_undo": ("USB-Zugriff zurückstellen", "Reset USB access"),
    "usb_on_q": ("Windows weist der MK1 jetzt seinen eingebauten Treiber WinUSB zu. Windows fragt dafür nach "
                 "Adminrechten.\n\nSolange das so ist, läuft die MK1 nicht mit der Maschine-Software. Du kannst es hier "
                 "jederzeit zurückstellen.",
                 "Windows now assigns its built-in WinUSB driver to the MK1. It will ask for administrator rights.\n\n"
                 "While this is set, the MK1 does not work with the Maschine software. You can reset it here at any time."),
    "usb_off_q": ("Der USB-Zugriff des Installers wird gelöst, damit Windows die MK1 als MIDI-Gerät erkennt. Dabei wird auch "
                  "NIs Treiber für die MK1 entfernt (Treiberpaket „Maschine Controller“), sonst blockiert er sie. Windows "
                  "fragt nach Adminrechten.\n\nWeiter?",
                  "The installer's USB access is released so that Windows recognises the MK1 as a MIDI device. NI's driver "
                  "for the MK1 (package “Maschine Controller”) is removed as well, otherwise it blocks it. Windows asks for "
                  "administrator rights.\n\nContinue?"),
    "usb_undo_q": ("Der MK1 wieder ihren normalen Treiber geben? NIs Treiber wird dabei nicht entfernt (falls er schon "
                   "weg ist: neu installieren). Windows fragt nach Adminrechten.",
                   "Give the MK1 its normal driver back? NI's driver is not removed (if it is already gone, "
                   "reinstall it). Windows asks for administrator rights."),
    "usb_quit": ("Die MK1 hat noch den USB-Zugriff des Installers und läuft so weder als MIDI-Gerät noch mit der "
                 "Maschine-Software. Zurückstellen: „Installieren“, „Erweitert“, „USB-Zugriff zurückstellen“. Trotzdem schließen?",
                 "The MK1 still has the installer's USB access; like this it works neither as a MIDI device nor with the "
                 "Maschine software. To undo: “Install”, “Advanced”, “Reset USB access”. Close anyway?"),
    "usb_done": ("Fertig. MK1 abziehen und wieder anstecken.", "Done. Unplug the MK1 and plug it in again."),
    "res_usb": ("MK1 gefunden – jetzt „USB-Zugriff einrichten“.", "MK1 found – now “Set up USB access”."),
    "res_ni": ("MK1 mit NIs Treiber gefunden – jetzt „USB-Zugriff einrichten“.",
               "MK1 with NI's driver found – now “Set up USB access”."),
    "res_usb_bad": ("USB-Zugriff nicht eingerichtet. Der Grund steht unten.",
                    "USB access was not set up. See the reason below."),
    "usb_welche": ("Ist in der MK1 unsere Firmware Re:Connect?\n\nJa: NIs Treiber wird entfernt, sonst blockiert er sie.\n"
                   "Nein: NIs Treiber bleibt. Bist du nicht sicher, wähle Nein und drücke „Erneut prüfen“.",
                   "Is our Re:Connect firmware in the MK1?\n\nYes: NI's driver is removed, otherwise it blocks it.\n"
                   "No: NI's driver stays. If you are not sure, choose No and press “Check again”."),
    "usb_quit_end": ("Die MK1 hat noch den USB-Zugriff des Installers und meldet sich so nicht als MIDI-Gerät. Zuerst „Als "
                     "MIDI-Gerät freigeben“ drücken. Trotzdem schließen?",
                     "The MK1 still has the installer's USB access and does not show up as a MIDI device like this. First "
                     "press “Release as MIDI device”. Close anyway?"),
    "res_replug": ("MK1 abziehen, 5 Sekunden warten, anstecken, dann „USB-Zugriff einrichten“.",
                   "Unplug the MK1, wait 5 seconds, plug it in, then “Set up USB access”."),
    "usb_drop_q": ("NIs Treiber übernimmt die MK1 bei jedem Einstecken wieder. Damit der Installer arbeiten kann, wird NIs "
                   "Treiberpaket für die MK1 jetzt entfernt. Danach steckst du die MK1 einmal neu ein. Für die Maschine-Software kannst du NIs "
                   "Treiber später neu installieren. Windows fragt nach Adminrechten.\n\nWeiter?",
                   "NI's driver takes the MK1 back every time it is plugged in. For the installer to work, NI's driver "
                   "package for the MK1 is now removed. After that you plug the MK1 in again once. You can reinstall NI's driver later for the "
                   "Maschine software. Windows asks for administrator rights.\n\nContinue?"),
    "diag": ("Diagnose kopieren", "Copy diagnosis"),
    "diag_ok": ("Die Diagnose ist in der Zwischenablage. Du kannst sie in eine Fehlermeldung einfügen. Sie enthält keine "
                "Seriennummer und keinen Inhalt der MK1.",
                "The diagnosis is in the clipboard. You can paste it into a report. It contains no serial number and "
                "nothing from the MK1's memory."),
    "writing": ("Gerade wird in die MK1 geschrieben. Bitte warten und das Kabel nicht abziehen.",
                "The MK1 is being written right now. Please wait and do not unplug the cable."),
    "busy": ("Bitte warten, bis der Vorgang fertig ist.", "Please wait until the operation has finished."),
    "footer": ("Privates Hobby-Projekt, nicht von Native Instruments. Keine Gewähr.",
               "Private hobby project, not by Native Instruments. No warranty."),
}

MAC_TEXTS = {
    "driver": ("macOS: kein Treiber nötig – der Zugriff über libusb ist experimentell und an der MK1 noch nicht "
               "getestet (zum Lesen wird die eigene Firmware kurz in den RAM geladen, wie es NIs Treiber tut)",
               "macOS: no driver needed – access via libusb is experimental and not yet tested on the MK1 (for "
               "reading, the own firmware is briefly loaded into RAM, as NI's driver does)"),
    "reedit_opt": ("Editor Re:Edit MK1 mit installieren (Ordner Programme)",
                   "Also install the Re:Edit MK1 editor (Applications folder)"),
}


def platform_texts(platform=None):
    """Texte ausserhalb von Windows: kein NI-Treiber (libusb)."""
    platform = sys.platform if platform is None else platform
    if platform == "win32":
        return
    for L in (0, 1):
        G["needs_list"][L][1] = MAC_TEXTS["driver"][L]
    if platform == "darwin":
        G["reedit_opt"] = MAC_TEXTS["reedit_opt"]


platform_texts()


def disclaimer_paragraphs(text):
    """Den Hinweis aus dem Textmenue (feste Zeilen, ===-Rahmen) als Ueberschrift + Absaetze/Punkte."""
    blocks, cur = [], []
    for ln in text.splitlines():
        ln = ln.strip()
        if not ln or set(ln) == {"="}:
            if cur:
                blocks.append(cur)
                cur = []
            continue
        cur.append(ln)
    if cur:
        blocks.append(cur)
    head, paras = blocks[0][0], []
    for blk in blocks[1:]:
        start = True
        for ln in blk:
            if start or ln.startswith("- "):
                paras.append("•  " + ln[2:] if ln.startswith("- ") else ln)
                start = False
            else:
                paras[-1] += " " + ln
    return head, paras


def reedit_available():
    """Bringt dieses Installer-Programm Re:Edit MK1 mit (reedit_install.py)? Aus den Quellen: nein."""
    try:
        import reedit_install
        return sys.platform in ("win32", "darwin") and reedit_install.payload() is not None
    except Exception:                               # noqa: BLE001
        return False


def dpi_aware():
    if sys.platform == "win32":
        try:
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except Exception:                           # noqa: BLE001
            pass


def available():
    if tk is None:
        return False
    try:
        r = tk.Tk()
        r.withdraw()
        r.destroy()
        return True
    except Exception:                               # noqa: BLE001
        return False


class _QueueWriter:
    def __init__(self, q):
        self.q = q

    def write(self, s):
        if s:
            self.q.put(("log", s))

    def flush(self):
        pass


def make_ask(zi, holder):
    """ask() fuer den Installer im Fenster: Entscheidungen fallen vorher im Fenster, hier nur nach Schluessel."""
    def ask(prompt, key=None):
        a = holder.answers
        if key == "disclaimer":
            return zi.DISCLAIMER_WORD if a.get("disclaimer") else "-"
        if key == "confirm":
            return zi.t("yes_word") if a.get("confirm") else "-"
        if key == "frage" and a.get("confirm"):         # Frage mitten im Ablauf: das Fenster zeigt sie, wir warten
            e, res = threading.Event(), []
            holder.q.put(("ask", (prompt, res, e)))
            e.wait()
            return zi.t("yes_word") if res and res[0] else "-"
        return "-"
    ask.keyed = True
    return ask


class App:
    LAST = 5                                        # Index der Seite "Fertig"
    GUT = ("laeuft", "ungeprueft", "nicht_gesehen", "frei_fehlt")   # Ergebnisse, bei denen die Firmware drin ist
    EINFACH = 6                                     # Installieren in einem Zug; 3 und 4 sind die Einzelschritte ("Erweitert")
    SCHRITT = {0: 0, 1: 1, 2: 2, 3: 3, 4: 3, 5: 4, 6: 3}    # Seite -> Zeile links
    WEITER = {0: 1, 1: 2, 2: 6, 3: 4, 4: 5, 6: 5}
    ZURUECK = {1: 0, 2: 1, 3: 6, 4: 3, 6: 2}

    def __init__(self, zi, backup_dir, intro, opener=None):
        self.zi = zi
        self.L = zi.LANG
        self.q = queue.Queue()
        self.busy = False
        self.accepted = None
        self.inhalt = None                              # zuletzt sicher erkannter EEPROM-Inhalt
        self.kind = None
        self.lauf = None                                # laufender gefuehrter Ablauf (Gefuehrt)
        self.stufe = None
        self.wartet = False                             # er wartet nur aufs Umstecken: Schliessen ist erlaubt
        self.ergebnis = None                            # wie er zuletzt ausging
        self.ni_weg = False
        self.helfer = zi.Helfer() if sys.platform == "win32" else None
        self.answers = {}
        self.last_line = ""
        self.page = 0
        self.root = tk.Tk()
        self.root.withdraw()
        self.root.title("%s – Installer %s" % (zi.PRODUCT, zi.VERSION))
        self.root.configure(bg=BG)
        self.k = max(1.0, self.root.winfo_fpixels("1i") / 96.0)
        self.root.geometry("%dx%d" % (self.px(880), self.px(620)))
        self.root.minsize(self.px(880), self.px(600))
        self.root.protocol("WM_DELETE_WINDOW", self.quit)
        if sys.platform == "darwin":                    # Cmd+Q und "Beenden" sonst an quit() vorbei, auch beim Schreiben
            self.root.createcommand("::tk::mac::Quit", self.quit)
        fams = set(tkfont.families())
        self.font = next((f for f in ("Segoe UI Variable Text", "Segoe UI", "SF Pro Text", "Helvetica Neue", "Arial")
                          if f in fams), "TkDefaultFont")
        st = ttk.Style(self.root)
        try:
            st.theme_use("clam")
        except tk.TclError:
            pass
        st.configure("R.Horizontal.TProgressbar", troughcolor=PANEL2, background=ACC, bordercolor=LINE,
                     lightcolor=ACC, darkcolor=ACC, thickness=14)
        self.reedit_avail = reedit_available()
        self.want_reedit = tk.BooleanVar(master=self.root, value=self.reedit_avail)
        self.reedit_offered = False
        self.reedit = None
        self.inst = zi.Installer(opener=opener, backup_dir=backup_dir, ask=make_ask(zi, self))
        self.inst.on_progress = lambda p: self.q.put(("progress", p))
        self._build()
        sys.stdout = _QueueWriter(self.q)
        self.root.after(60, self._pump)
        if intro:
            self._intro()
        else:
            self._show_main()

    # ------------------------------------------------------------------ Grundgeruest
    def next_on(self, state):
        on = state == "normal"
        self.b_next.configure(state=state, bg=ACC if on else PANEL2, cursor="hand2" if on else "arrow")

    def px(self, n):
        return int(n * self.k)

    def g(self, key):
        v = G[key]
        return v[self.L] if isinstance(v, tuple) else v

    def F(self, size, weight="normal"):
        return (self.font, size, weight)

    def button(self, parent, text, cmd, primary=False):
        return tk.Button(parent, text=text, command=cmd, font=self.F(10, "bold" if primary else "normal"),
                         bg=ACC if primary else PANEL, fg="#ffffff" if primary else TEXT,
                         activebackground=ACC2 if primary else PANEL2, activeforeground="#ffffff" if primary else TEXT,
                         disabledforeground="#a3abb8", relief="flat", bd=0, padx=16, pady=7, cursor="hand2",
                         highlightthickness=1, highlightbackground=LINE)

    def _build(self):
        r = self.root
        side = tk.Frame(r, bg=PANEL, width=self.px(230), highlightthickness=1, highlightbackground=LINE)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        head = tk.Frame(side, bg=PANEL)
        head.pack(anchor="w", padx=24, pady=(26, 0))
        tk.Label(head, text="Re:", font=self.F(20, "bold"), bg=PANEL, fg=ACC, padx=0, bd=0).pack(side="left")
        tk.Label(head, text="Connect", font=self.F(20, "bold"), bg=PANEL, fg=TEXT, padx=0, bd=0).pack(side="left")
        tk.Label(side, text="MK1", font=self.F(30, "bold"), bg=PANEL, fg=TEXT).pack(anchor="w", padx=22)
        tk.Label(side, text="Installer %s" % self.zi.VERSION, font=self.F(9), bg=PANEL, fg=MUTE).pack(
            anchor="w", padx=26, pady=(2, 22))
        self.step_labels = []
        for _ in self.g("steps"):
            lab = tk.Label(side, text="", font=self.F(11), bg=PANEL, fg=MUTE, anchor="w")
            lab.pack(fill="x", padx=14, pady=2, ipady=5)
            self.step_labels.append(lab)
        self.footer = tk.Label(side, text="", font=self.F(8), bg=PANEL, fg=MUTE, wraplength=self.px(190), justify="left")
        self.footer.pack(side="bottom", anchor="w", padx=20, pady=18)
        main = tk.Frame(r, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        self.body = tk.Frame(main, bg=BG)
        self.body.pack(fill="both", expand=True, padx=34, pady=(28, 10))
        bar = tk.Frame(main, bg=BG)
        bar.pack(fill="x", padx=34, pady=(0, 22))
        self.b_rs = self.button(bar, "", self.links)
        self.b_rs.pack(side="left")
        self.b_cancel = self.button(bar, "", self.quit)
        self.b_cancel.pack(side="right")
        self.b_next = self.button(bar, "", self.next, primary=True)
        self.b_next.pack(side="right", padx=(0, 10))
        self.b_back = self.button(bar, "", self.back)
        self.b_back.pack(side="right", padx=(0, 10))
        self._relabel()

    def _relabel(self):
        for i, name in enumerate(self.g("steps")):
            self.step_labels[i].configure(text="  %d   %s" % (i + 1, name))
        self.footer.configure(text=self.g("footer"))
        self.b_back.configure(text=self.g("back"))
        self.b_cancel.configure(text=self.g("cancel"))

    def clear(self):
        for w in self.body.winfo_children():
            w.destroy()

    def h1(self, text, sub=None):
        tk.Label(self.body, text=text, font=self.F(20, "bold"), bg=BG, fg=TEXT, anchor="w").pack(fill="x")
        if sub:
            tk.Label(self.body, text=sub, font=self.F(10), bg=BG, fg=MUTE, anchor="w", justify="left",
                     wraplength=self.px(580)).pack(fill="x", pady=(6, 14))

    def text(self, parent, txt, size=10, fg=TEXT, bold=False, bg=BG, width=570):
        lab = tk.Label(parent, text=txt, font=self.F(size, "bold" if bold else "normal"), bg=bg, fg=fg, anchor="w",
                       justify="left", wraplength=self.px(width))
        lab.pack(fill="x")
        return lab

    def logbox(self, height=9):
        fr = tk.Frame(self.body, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        fr.pack(fill="both", expand=True, pady=(12, 0))
        self.log = tk.Text(fr, height=height, bg=PANEL, fg=TEXT, font=("Consolas", 9), relief="flat", bd=8,
                           wrap="word", state="disabled")
        self.log.pack(fill="both", expand=True)

    def dialog(self, text, question=True):
        top = tk.Toplevel(self.root, bg=BG)
        top.title(self.zi.PRODUCT)
        top.transient(self.root)
        top.resizable(False, False)
        tk.Label(top, text=text, font=self.F(11), bg=BG, fg=TEXT, wraplength=self.px(440), justify="left").pack(
            anchor="w", padx=26, pady=(24, 18))
        res = {"v": False}
        bar = tk.Frame(top, bg=BG)
        bar.pack(fill="x", padx=26, pady=(0, 22))

        def done(v):
            res["v"] = v
            top.grab_release()
            top.destroy()
        if question:
            self.button(bar, self.g("no"), lambda: done(False)).pack(side="right")
            self.button(bar, self.g("yes"), lambda: done(True), primary=True).pack(side="right", padx=(0, 10))
        else:
            self.button(bar, self.g("ok"), lambda: done(True), primary=True).pack(side="right")
        top.protocol("WM_DELETE_WINDOW", lambda: done(False))
        top.update_idletasks()
        x = self.root.winfo_rootx() + (self.root.winfo_width() - top.winfo_width()) // 2
        y = self.root.winfo_rooty() + (self.root.winfo_height() - top.winfo_height()) // 3
        top.geometry("+%d+%d" % (max(x, 0), max(y, 0)))
        top.grab_set()
        top.focus_force()
        self.root.wait_window(top)
        return res["v"]

    # ------------------------------------------------------------------ Intro: kleine MK1, Pads laufen als Welle
    def _intro(self):
        W, H = self.px(520), self.px(400)
        top = tk.Toplevel(self.root, bg="#15181e")
        top.overrideredirect(True)
        try:
            top.attributes("-topmost", True)
        except tk.TclError:
            pass
        top.geometry("%dx%d+%d+%d" % (W, H, (top.winfo_screenwidth() - W) // 2, (top.winfo_screenheight() - H) // 2))
        c = tk.Canvas(top, width=W, height=H, bg="#15181e", highlightthickness=0, cursor="hand2")
        c.pack()
        c.create_rectangle(30, 30, 490, 350, fill="#23272f", outline="#3a404b", width=2)
        lcd = [c.create_rectangle(x, 58, x + 92, 104, fill="#0d2a38", outline="#2b4b5c") for x in (56, 162)]
        txt = [c.create_text(x + 46, 81, text="", font=("Consolas", 12, "bold"), fill="#2bb3ee") for x in (56, 162)]
        for i in range(4):
            c.create_oval(64 + i * 50, 128, 94 + i * 50, 158, fill="#c8ccd2", outline="#5b6270")
        for r in range(2):
            for k in range(3):
                c.create_rectangle(58 + k * 62, 196 + r * 52, 106 + k * 62, 228 + r * 52, fill="#3a404b",
                                   outline="#4b525e")
        pads = []
        for r in range(4):
            for k in range(4):
                x, y = 288 + k * 48, 58 + r * 70
                pads.append((r, k, c.create_rectangle(x, y, x + 40, y + 60, fill="#30353f", outline="#454c58")))
        title = c.create_text(260, 378, text="Maschine MK1 - Re:Connect", font=self.F(12, "bold"), fill="#15181e")
        words = ("Maschine", "Re:Connect")
        st = {"i": 0, "done": False}

        def finish(_=None):
            if st["done"]:
                return
            st["done"] = True
            top.destroy()
            self._show_main()

        def frame():
            if st["done"]:
                return
            i = st["i"]
            for r, k, item in pads:
                on = (r + k - i // 3) % 7 == 0 and i < 54
                c.itemconfigure(item, fill=ACC if on else "#30353f")
            for n, w in enumerate(words):
                c.itemconfigure(txt[n], text=w[:max(0, i // 2 - n * 3)])
            c.itemconfigure(title, fill=ACC if i > 8 else "#15181e")
            st["i"] += 1
            if st["i"] > 64:
                self.root.after(200, finish)
            else:
                self.root.after(45, frame)
        del lcd
        c.scale("all", 0, 0, self.k, self.k)
        for w in (top, c):
            w.bind("<Button-1>", finish)
        top.bind("<Key>", finish)
        frame()

    def _show_main(self):
        self.root.deiconify()
        self.show(0)

    # ------------------------------------------------------------------ Seiten
    def show(self, n):
        self.page = n
        for i, lab in enumerate(self.step_labels):
            z = self.SCHRITT[n]
            lab.configure(fg=ACC if i == z else (TEXT if i < z else MUTE), bg=PANEL2 if i == z else PANEL,
                          font=self.F(11, "bold" if i == z else "normal"))
        self.clear()
        self.b_back.configure(state="normal" if n in self.ZURUECK else "disabled")
        if n < 3:
            self.b_rs.pack_forget()
        else:
            self.b_rs.configure(text=self.g("adv" if n == self.EINFACH else "restore"), state="normal")
            self.b_rs.pack(side="left")
        self.b_next.configure(text=self.g("next"))
        self.next_on("normal")
        self.b_cancel.configure(text=self.g("close") if n == self.LAST else self.g("cancel"))
        getattr(self, "p%d" % n)()

    def links(self):
        """Knopf unten links: von der einfachen Seite zu den Einzelschritten, dort das Zurueckspielen."""
        if self.page != self.EINFACH:
            self.restore_dialog()
        elif not self.busy:
            self.show(3)

    # ------------------------------------------------------------------ Installieren in einem Zug
    def p6(self):
        self.h1(self.g("inst_title"), self.g("e_sub"))
        self.res = self.text(self.body, "", 14, bold=True)
        self.hint = self.text(self.body, "", 10, fg=MUTE)
        self.bar = ttk.Progressbar(self.body, style="R.Horizontal.TProgressbar", maximum=100)
        self.bar.pack(fill="x", pady=(10, 6))
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=6)
        self.b_go = self.button(row, self.g("e_go"), self.start, primary=True)
        self.b_go.pack(side="left")
        self.b_stop = self.button(row, self.g("e_stop"), self.nicht_warten)
        self.button(row, self.g("diag"), self.copy_diag).pack(side="right", padx=(10, 0))
        if self.reedit_avail:
            tk.Checkbutton(self.body, text=self.g("reedit_opt"), variable=self.want_reedit, font=self.F(10), bg=BG,
                           fg=TEXT, activebackground=BG, selectcolor=PANEL, anchor="w").pack(fill="x", pady=(4, 0))
            self.reedit_offered = True
        self.logbox(6)
        self.next_on("disabled")
        self.ergebnis = None
        self._suchen(self.b_go)

    def _suchen(self, knopf):
        """Solange nichts laeuft: anzeigen, ob eine MK1 angesteckt ist."""
        if self.page != self.EINFACH or self.b_go is not knopf or self.busy or self.ergebnis:
            return
        n = 1
        if sys.platform == "win32":
            from mk1io import windrv
            n = len(windrv.devices())
            self.res.configure(text=self.g("e_0" if n == 0 else "e_1" if n == 1 else "e_n"), fg=OK if n == 1 else ACC2)
        self.b_go.configure(state="normal" if n == 1 else "disabled", bg=ACC if n == 1 else PANEL2)
        self.root.after(1000, lambda: self._suchen(knopf))

    def start(self):
        if self.busy:
            return
        win = sys.platform == "win32"
        self.ni_weg = win and self.zi.ni_packages()
        if self.ni_weg and not self.dialog(self.g("e_ni")):
            return
        self.ergebnis, self.answers, self.inst.angefangen = "laeuft gerade", {}, False
        self.inst.hinweis = ""
        self.bar["value"] = 0
        self.b_go.configure(state="disabled", bg=PANEL2)
        self.b_rs.configure(state="disabled")
        self.res.configure(text=self.g("running"), fg=MUTE)
        self.hint.configure(text="")

        def usb(on, **kw):
            return self.zi.usb_access(on, helfer=self.helfer, still=True, **kw)
        self.lauf = self.zi.Gefuehrt(self.inst, usb if win else None, self._freigabe,
                                     lambda stufe: self.q.put(("stufe", stufe)))
        self.work(lambda: self.lauf.run(self.ni_weg), self._fertig)

    def _mit_hinweis(self, text, *mehr):
        """Vor jeder Schreibfrage: Hinweis, wenn die NI-Fassung in der MK1 noch nicht am Geraet erprobt ist."""
        return "\n\n".join((self.inst.hinweis,) + mehr + (text,)) if self.inst.hinweis else text

    def _freigabe(self, kind):
        """Aus dem Arbeitsthread: Das Fenster fragt; erst sein Ja hinterlegt die Freigabe (siehe quit)."""
        e, res = threading.Event(), []
        self.q.put(("freigabe", (self._mit_hinweis(self.g("f_" + kind) % self.zi.PRODUCT, self.g("f_probe")), res, e)))
        e.wait()
        return bool(res and res[0])

    def nicht_warten(self):
        if self.lauf:
            self.lauf.stop.set()

    def _stufe(self, stufe):
        self.stufe = stufe
        self.wartet = stufe in ("replug", "anstecken", "replug2", "anstecken2")
        if self.page != self.EINFACH:
            return
        kurz = "anstecken" if stufe == "anstecken2" else stufe
        self.res.configure(text=self.g("s_" + kurz), fg=ACC if self.wartet else TEXT)
        self.hint.configure(text=self.g("h_" + kurz) if "h_" + kurz in G else "")
        if self.wartet:
            self.b_stop.configure(text=self.g("e_skip" if stufe.endswith("2") else "e_stop"))
            self.b_stop.pack(side="left", padx=(10, 0))
        else:
            self.b_stop.pack_forget()

    def _fertig(self, r):
        self.answers, self.lauf, self.wartet = {}, None, False
        self.ergebnis = r if isinstance(r, str) else "fehler"
        if self.ergebnis in self.GUT:
            self.kind = self.inhalt = "ziel"
            if self.helfer and self.ergebnis in ("laeuft", "ungeprueft"):
                self.helfer.close()                     # Adminrechte nicht laenger als noetig
            self.show(self.LAST)
            return
        self.kind = self.inhalt = None
        self.b_rs.configure(state="normal")
        self.b_stop.pack_forget()
        self.b_go.configure(text=self.g("e_again"), state="normal", bg=ACC)
        if self.ergebnis == "abbruch":
            self.res.configure(text=self.g("r_abbruch"), fg=ACC2)
            hinweise = [self.g("h_probe")] if self.inst.hinweis else []
            if self.ni_weg and not self.zi.ni_packages():
                hinweise.append(self.g("h_abbruch_ni"))
            self.hint.configure(text="\n".join(hinweise) or self.g("h_abbruch"))
        elif self.inst.angefangen and (self.inst.need_usb or self.inst.need_replug):
            self.kind = self._fehler_kind()             # Schreiben gestoert: die Einzelschritte zum Retten zeigen
            text = self.last_line
            self.show(3)
            self.dialog(text, question=False)
        else:
            self.res.configure(text=self.g("r_fehler"), fg=BAD)
            self.hint.configure(text=self._einfach_text(self.last_line))
        if self.ergebnis in ("abbruch", "unbekannt") and self.usb_held():
            self.hint.configure(text=(self.last_line + "\n" if self.ergebnis == "unbekannt" else "") + self.g("h_haengt"))

    def _einfach_text(self, text):
        """Die Meldungen nennen den Knopf der Einzelschritte; auf der einfachen Seite heisst er „Noch einmal versuchen“."""
        for a in ("noch einmal „USB-Zugriff einrichten“ (Textmenü: 6)", "„USB-Zugriff einrichten“ (Textmenü: 6)",
                  "“Set up USB access” once more (text menu: 6)", "“Set up USB access” (text menu: 6)"):
            text = text.replace(a, ("“%s”" if self.L else "„%s“") % self.g("e_again"))
        return text

    def p0(self):
        self.h1(G["lang_title"], G["lang_sub"])
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=10)
        for L, name in ((0, "Deutsch"), (1, "English")):
            self.button(row, name, lambda L=L: self.set_lang(L), primary=(L == self.L)).pack(side="left", padx=(0, 12))
        self.next_on("disabled")

    def set_lang(self, L):
        self.L = L
        self.zi.LANG = L
        self._relabel()
        self.show(1)

    def p1(self):
        self.h1(self.zi.PRODUCT, self.g("welcome_sub"))
        self.text(self.body, self.g("welcome_body") % self.zi.PRODUCT)
        tk.Frame(self.body, bg=BG, height=14).pack()
        box = tk.Frame(self.body, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        box.pack(fill="x")
        inner = tk.Frame(box, bg=PANEL)
        inner.pack(fill="x", padx=16, pady=12)
        self.text(inner, self.g("needs"), 10, bold=True, bg=PANEL)
        for s in self.g("needs_list"):
            self.text(inner, "•  " + s, 10, fg=MUTE, bg=PANEL, width=535)

    def p2(self):
        self.h1(self.g("notice_title"))
        fr = tk.Frame(self.body, bg=PANEL, highlightthickness=1, highlightbackground=LINE)
        fr.pack(fill="both", expand=True)
        tx = tk.Text(fr, bg=PANEL, fg=TEXT, font=self.F(10), relief="flat", bd=12, wrap="word", height=14,
                     spacing1=2, spacing3=4)
        head, paras = disclaimer_paragraphs(self.zi.disclaimer_text())
        tx.tag_configure("h", font=self.F(12, "bold"), spacing3=8)
        tx.insert("end", head + "\n", "h")
        tx.insert("end", "\n".join(paras))
        tx.configure(state="disabled")
        tx.pack(fill="both", expand=True)
        if self.accepted is None:
            self.accepted = tk.BooleanVar(value=False)
        tk.Checkbutton(self.body, text=self.g("agree") % self.zi.PRODUCT, variable=self.accepted,
                       font=self.F(10), bg=BG, fg=TEXT, activebackground=BG, selectcolor=PANEL,
                       wraplength=self.px(560), justify="left", anchor="w",
                       command=lambda: self.next_on("normal" if self.accepted.get() else "disabled")).pack(
            fill="x", pady=(12, 0))
        self.next_on("normal" if self.accepted.get() else "disabled")

    def p3(self):
        self.ergebnis = None
        self.h1(self.g("check_title"), self.g("check_sub"))
        self.res = self.text(self.body, "", 12, bold=True)
        self.text(self.body, self.g("backup_dir") % self.inst.backup_dir, 9, fg=MUTE)
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=10)
        self.b_check = self.button(row, self.g("check_again") if self.kind else self.g("check_go"), self.run_check,
                                   primary=self.kind is None)
        self.b_check.pack(side="left")
        if sys.platform == "win32":
            self.b_usb = self.button(row, self.g("usb_on"), self.usb_on)
            self.b_usb.pack(side="left", padx=(10, 0))
            row = tk.Frame(self.body, bg=BG)
            row.pack(anchor="w", pady=(0, 10))
            # liegt unsere Firmware im EEPROM, muss auch NIs Treiber weg (sonst Code 10)
            self.button(row, self.g("usb_undo"), self.usb_undo).pack(
                side="left", padx=(0, 10))
        self.button(row, self.g("diag"), self.copy_diag).pack(side="left")
        self.logbox()
        self._show_kind()

    def _show_kind(self):
        k = self.kind
        texts = {None: ("", MUTE), "usb": (self.g("res_ni" if self.inst.ni_back else "res_usb"), ACC2),
                 "replug": (self.g("res_replug"), ACC2), "usbfehler": (self.g("res_usb_bad"), BAD), "fehler": (self.g("res_err"), BAD),
                 "ziel": (self.g("res_done") % self.zi.PRODUCT, OK),
                 "eigen": (self.g("res_upd") % self.zi.PRODUCT, ACC2),
                 "abgebrochen": (self.g("res_broken"), ACC2),
                 "unbekannt": (self.g("res_no"), BAD), "ni": (self.g("res_ok"), OK)}
        txt, col = texts.get(k, ("", MUTE))
        self.res.configure(text=txt, fg=col)
        self.next_on("normal" if k in ("ni", "eigen", "abgebrochen", "ziel") else "disabled")

    def _fehler_kind(self):
        return "usb" if self.inst.need_usb else "replug" if self.inst.need_replug else "fehler"

    def run_check(self):
        self.res.configure(text=self.g("running"), fg=MUTE)

        def done(r):
            self.kind = r[0] if isinstance(r, tuple) else self._fehler_kind()
            if isinstance(r, tuple):
                self.inhalt = r[0]
            if self.page == 3:
                self.b_check.configure(text=self.g("check_again"))
                self._show_kind()
        self.work(self.inst.check, done)

    def copy_diag(self):
        text = self.zi.diagnose()
        if hasattr(self, "log") and self.log.winfo_exists():
            text += "\n\n" + re.sub(r"SN-\S+", "SN-...", self.log.get("1.0", "end").strip())
        self.root.clipboard_clear()
        self.root.clipboard_append(text)
        self.dialog(self.g("diag_ok"), question=False)

    def usb_on(self):
        drop = self.zi.ni_stoert()
        if self.busy or not self.dialog(self.g("usb_drop_q" if drop else "usb_on_q")):
            return

        def done(ok):
            if ok is True:
                self.run_check()
                return
            if ok == self.zi.REPLUG:
                self.inst.need_usb = self.inst.ni_back = False
                self.inst.need_replug = True
                self.kind = "replug"
            else:
                self.kind = "usbfehler"
            if self.page == 3:
                self._show_kind()
        self.work(lambda: self.zi.usb_access(True, drop_ni=drop, helfer=self.helfer), done)

    def usb_undo(self):
        """NIs Treiber bleibt, wenn die MK1 NIs Firmware hat; mit unserer muss er weg. Unbekannt: fragen."""
        if self.busy:
            return
        if self.inhalt is None and self.zi.ni_packages():
            self.usb_off(not self.dialog(self.g("usb_welche")))
        else:
            self.usb_off(self.inhalt not in ("ziel", "eigen"))

    def usb_off(self, keep_ni):
        """keep_ni: nur zuruecknehmen (MK1 hat noch bzw. wieder NIs Firmware)."""
        if self.busy or not self.dialog(self.g("usb_undo_q" if keep_ni else "usb_off_q")):
            return

        def done(ok):
            if ok is True:
                self.kind = "ziel" if self.page == self.LAST else None
                self.dialog(self.last_line or self.g("usb_done"), question=False)
                if self.page == self.LAST and self.ergebnis:
                    self.ergebnis = "ungeprueft"
                    if self.helfer:
                        self.helfer.close()
                    self.show(self.LAST)
            elif self.page == self.LAST:
                self.dialog(self.last_line, question=False)
            if self.page == 3:
                self._show_kind()
        self.work(lambda: self.zi.usb_access(False, keep_ni, helfer=self.helfer), done)

    def usb_held(self):
        if sys.platform != "win32":
            return False
        try:
            from mk1io import windrv
            return any(d.ours for d in windrv.devices(present=False))
        except Exception:                               # noqa: BLE001
            return False

    def p4(self):
        if self.kind == "ziel":
            self.show(5)
            return
        self.h1(self.g("inst_title"), self.g("inst_warn"))
        self.res = self.text(self.body, "", 12, bold=True)
        self.bar = ttk.Progressbar(self.body, style="R.Horizontal.TProgressbar", maximum=100)
        self.bar.pack(fill="x", pady=(10, 6))
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=6)
        self.b_inst = self.button(row, self.g("inst_go"), self.run_install, primary=True)
        self.b_inst.pack(side="left")
        if self.reedit_avail:
            tk.Checkbutton(self.body, text=self.g("reedit_opt"), variable=self.want_reedit, font=self.F(10), bg=BG,
                           fg=TEXT, activebackground=BG, selectcolor=PANEL, anchor="w").pack(fill="x", pady=(4, 0))
            self.reedit_offered = True
        self.logbox(8)
        self.next_on("disabled")

    def run_install(self):
        if self.busy or not self.dialog(self._mit_hinweis(self.g("inst_confirm") % self.zi.PRODUCT)):
            return
        self.answers = {"disclaimer": bool(self.accepted and self.accepted.get()), "confirm": True}
        self.b_inst.configure(state="disabled", bg=PANEL2)
        self.res.configure(text=self.g("running"), fg=MUTE)

        def done(ok):
            self.answers = {}
            if ok is True:
                self.res.configure(text=self.g("inst_ok"), fg=OK)
                self.kind = self.inhalt = "ziel"
                self.next_on("normal")
                if self.reedit_avail and self.want_reedit.get():
                    self.install_reedit()
            else:
                self.res.configure(text=self.g("inst_bad"), fg=BAD)
                self.b_inst.configure(state="normal", bg=ACC)
                self.kind = self.inhalt = None          # Inhalt kann jetzt ein anderer sein; install() erkennt ihn neu
                if self.inst.need_usb or self.inst.need_replug:
                    self.kind = self._fehler_kind()
                    self.dialog(self.last_line, question=False)
                    self.show(3)                        # dort sind die Knoepfe dafuer
        self.work(self.inst.install, done, expect_kind=self.kind)

    def p5(self):
        self.h1(self.g("done_title"))
        erg = self.ergebnis or (None if sys.platform == "win32" else "ungeprueft")
        if erg in self.GUT:
            self.text(self.body, self.g("d_" + erg), 13, fg=OK if erg == "laeuft" else ACC2, bold=True)
            if self.ni_weg and erg in ("laeuft", "ungeprueft"):
                self.text(self.body, self.g("d_neustart"), 10, fg=MUTE)
            tk.Frame(self.body, bg=BG, height=10).pack()
        self.text(self.body, self.g("done_body") % self.zi.PRODUCT, 11)
        self.next_on("disabled")
        if sys.platform == "win32" and (self.ergebnis not in ("laeuft", "ungeprueft") or self.usb_held()):
            self.button(self.body, self.g("usb_off"), lambda: self.usb_off(False), primary=True).pack(
                anchor="w", pady=(12, 0))
        if not self.reedit_avail:
            return
        tk.Frame(self.body, bg=BG, height=16).pack()
        self.reedit_state = self.text(self.body, "", 10)
        row = tk.Frame(self.body, bg=BG)
        row.pack(anchor="w", pady=10)
        self.b_reedit = self.button(row, self.g("reedit_open"), self.open_reedit, primary=True)
        self.b_reedit.pack(side="left")
        if self.reedit is None and self.reedit_offered and self.want_reedit.get():
            self.install_reedit()
        else:
            self._show_reedit()

    # ------------------------------------------------------------------ Re:Edit MK1 auf den Rechner
    def install_reedit(self):
        if self.busy or not self.reedit_avail:
            return
        import reedit_install
        if hasattr(self, "reedit_state") and self.reedit_state.winfo_exists():
            self.reedit_state.configure(text=self.g("reedit_run"), fg=MUTE)

        def run():
            ok, path, lines = reedit_install.install(self.L)
            for ln in lines:
                print(ln)
            return (ok, path, lines)

        def done(r):
            self.reedit = r if isinstance(r, tuple) else (False, None, [str(r)])
            if self.page == 4:
                self.next_on("normal")
            elif self.page == self.LAST:
                self.next_on("disabled")
            self._show_reedit()
        self.work(run, done)

    def _show_reedit(self):
        if self.page != self.LAST or not hasattr(self, "b_reedit") or not self.b_reedit.winfo_exists():
            return
        r = self.reedit
        if r is None:
            self.reedit_state.configure(text="")
            self.b_reedit.configure(text=self.g("reedit_again"), command=self.install_reedit)
            return
        ok, _path, lines = r
        self.reedit_state.configure(text="\n".join(lines), fg=OK if ok else BAD)
        if ok:
            self.b_reedit.configure(text=self.g("reedit_open"), command=self.open_reedit)
        else:
            self.b_reedit.configure(text=self.g("reedit_again"), command=self.install_reedit)

    def open_reedit(self):
        if self.reedit and self.reedit[0]:
            import reedit_install
            try:
                reedit_install.launch(self.reedit[1])
            except OSError as e:
                self.dialog(str(e), question=False)

    # ------------------------------------------------------------------ Backup zurueckspielen
    def restore_dialog(self):
        if self.busy:
            self.dialog(self.g("busy"), question=False)
            return
        v = filedialog.askopenfilename(parent=self.root, initialdir=self.inst.backup_dir,
                                       filetypes=[("MK1 backup", "*.mk1backup")])
        if not v or not self.dialog(self.g("rs_confirm") % os.path.basename(v)):
            return
        self.answers = {"confirm": True}
        if self.page != 3:
            self.show(3)                                # dort sind auch die Knoepfe fuer den USB-Zugriff
        if not hasattr(self, "log") or not self.log.winfo_exists():
            self.logbox(8)

        def done(ok):
            self.answers = {}
            hilfe = self.inst.need_usb or self.inst.need_replug
            self.kind = self._fehler_kind() if ok is not True and hilfe else None
            self.inhalt = None
            if ok is True:                              # zurueckgelesen und gleich: der Inhalt ist der des Backups
                self.kind = self.inhalt = self.inst.classify(self.zi._read(v))[0]
            text = self.g("rs_ok") if ok is True else self.g("rs_bad")
            if sys.platform == "win32" and (ok is True or hilfe):
                text += "\n\n" + self.last_line
            self.dialog(text, question=False)
            if self.page == 3:
                self._show_kind()
        self.work(lambda: self.inst.restore(v), done)

    # ------------------------------------------------------------------ Arbeit im Hintergrund
    def work(self, fn, done, **kw):
        if self.busy:
            return
        self.busy = True
        self.b_back.configure(state="disabled")
        self.next_on("disabled")

        def run():
            try:
                r = fn(**kw)
                if r is None:
                    r = True
            except Exception as e:                  # noqa: BLE001 - jeder Fehler ins Protokoll
                print(self.zi.t("err", e))
                r = e
            self.q.put(("done", (done, r)))
        threading.Thread(target=run, daemon=True).start()

    def _pump(self):
        try:
            while True:
                kind, v = self.q.get_nowait()
                if kind == "log":
                    self.last_line = v.strip() or self.last_line
                    if hasattr(self, "log") and self.log.winfo_exists():
                        self.log.configure(state="normal")
                        self.log.insert("end", v)
                        self.log.see("end")
                        self.log.configure(state="disabled")
                elif kind == "progress":
                    if hasattr(self, "bar") and self.bar.winfo_exists():
                        self.bar["value"] = v
                elif kind == "ask":
                    prompt, res, e = v
                    try:
                        res.append(self.dialog(prompt))
                    finally:
                        e.set()
                elif kind == "freigabe":
                    prompt, res, e = v
                    try:
                        ja = self.dialog(prompt)
                        self.answers = {"disclaimer": bool(self.accepted and self.accepted.get()), "confirm": True} if ja else {}
                        res.append(ja)
                    finally:
                        e.set()
                elif kind == "stufe":
                    self._stufe(v)
                elif kind == "done":
                    self.busy = False
                    self.b_back.configure(state="normal" if self.page in self.ZURUECK else "disabled")
                    fn, r = v
                    fn(r)
        except queue.Empty:
            pass
        self.root.after(60, self._pump)

    def next(self):
        if not self.busy and self.page in self.WEITER:
            self.show(self.WEITER[self.page])

    def back(self):
        if not self.busy and self.page in self.ZURUECK:
            self.show(self.ZURUECK[self.page])

    def quit(self):
        if self.inst.writing:
            self.dialog(self.g("writing"), question=False)
            return
        if self.busy and not self.wartet and not self.dialog(self.g("busy") + "\n\n" + self.g("cancel") + "?"):
            return
        if self.usb_held() and not self.dialog(self.g("usb_quit_end" if self.page == self.LAST else "usb_quit")):
            return
        # Waehrend der Fragen lief die Arbeit weiter. Erst die Freigabe entziehen, dann nachsehen: entweder schreibt sie
        # schon (dann bleibt das Fenster offen), oder sie bekommt keine Freigabe mehr.
        self.answers = {}
        if self.inst.writing:
            self.dialog(self.g("writing"), question=False)
            return
        self.nicht_warten()
        if self.helfer:
            self.helfer.ende = True
            self.helfer.close()
        sys.stdout = sys.__stdout__
        self.root.destroy()


def run(zi, backup_dir, intro=True, opener=None):
    dpi_aware()
    try:
        app = App(zi, backup_dir, intro, opener)
    except zi.MK1Error as e:
        print(zi.t("err", e))
        return 1
    app.root.mainloop()
    return 0
