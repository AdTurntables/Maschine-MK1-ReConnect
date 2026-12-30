<h1 align="center">Maschine MK1 - Re:Connect</h1>

A new firmware gives the Maschine MK1 two things:

**1. A built-in step sequencer.** Program beats right on the device: 16 tracks,
16 steps, 8 patterns, tempo and swing on the knobs, everything shown on the two displays. No Maschine software and no
sequencer app needed: plug the MK1 into an iPad, a Mac or a PC and it plays its patterns as MIDI notes into any app
that makes sound from MIDI (drum app, synth, DAW).

**2. A driver-free, freely assignable USB-MIDI controller** that works class compliant (iPad, Mac, Windows and
probably Linux and Android). With Re:Edit MK1, a graphical editor, you decide what every pad, button and knob sends.
The assignment is stored in the MK1 itself.

| Device | Status |
|---|---|
| iPad | **tested** on my own unit: the MK1 shows up as the standard USB-MIDI device "Maschine MK1" without drivers; pads, buttons, knobs and the step sequencer work. Tested with an earlier build of the firmware; the current build (firmware 7 with Re:Edit assignment) has not been checked on the iPad yet. |
| Windows (10/11) | **tested** (Windows 11, without NI's driver): MIDI, LEDs, displays, sequencer, Re:Edit MK1 reading and writing the assignment. |
| Mac | MIDI: should work, the MK1 is a standard USB-MIDI device. **Not tested yet.** |
| Linux, Android | should work as a standard USB-MIDI device. **Not tested yet.** Android needs USB host (OTG). Feedback welcome. |
| **Installer** | **Windows 11: tested on my own MK1** (28 December 2026): check and backup, back to NI's firmware, from there to Re:Connect, release as MIDI device. Also tested with NI's driver 3.0.1 installed, from "Start installation" to "Done" in one go. **Not tested: the rescue after an interrupted write**, Windows 10 and the Mac installer. Please read [Before you start](#before-you-start). |

*[Deutsche Version weiter unten](#deutsch)*

> **Private hobby project with no commercial background. Not a product of Native Instruments.
> Use at your own risk, without any warranty.** Current version: **1.0 Beta 3**, a public test run.

## The built-in step sequencer
The original MK1 was only a remote control for NI's Maschine software: without it, it could do nothing. With
Maschine MK1 - Re:Connect the sequencer runs **inside the MK1**. It sends notes to whatever you plug it into (for example a
drum app on the iPad, a DAW, or a hardware synth via a USB host), and it keeps running while you switch back to controller mode.

| What | How |
|---|---|
| Switch sequencer ↔ controller | **SHIFT + STEP** |
| Set steps | pads 1–16 = steps 1–16 of the selected track (on/off) |
| Select a track (16 tracks = 16 pads/sounds) | **SELECT + pad**, or STEP < / STEP > |
| Clear a track · mute a track | **ERASE + pad** · **MUTE + pad** |
| 8 patterns | **Group A–H** (while playing: change at the end of the bar) |
| Start/stop · from step 1 | **PLAY** · **RESTART** |
| Tempo · swing | Tempo knob 40–250 BPM · Swing knob 0–50 % |
| Sync | follows MIDI clock from your app (start/stop/continue); without clock it runs on its own |

Track *n* plays note 35 + *n* on channel 1, exactly like pad *n*, so any drum app with the usual layout (note 36 =
first pad) works straight away. The pads show the steps of the track, the running step lights up brightly, the
Group buttons show the pattern. The left display shows pattern, track, note, tempo, swing and PLAY/STOP; the right
display shows the 16 steps with a running marker.

Tested on the device and on the iPad. Patterns live in the MK1's working memory: they are gone when you unplug it.

![Re:Edit MK1, the editor for the Maschine MK1 (German and English, switch at the top right)](grafik/reedit_mk1_en.png)

## Why this project?
I'm not a programmer or an IT specialist. I've been a DJ for many years and always loved my gear, and it made me sad
that some devices simply can't be used anymore at some point. It's a real shame to watch good equipment gather dust until
it ends up in the bin.

That's how the idea for the **Re:Connect project** came about: breathing new life into old DJ and music hardware.
After the Traktor Kontrol Z2 ([Z2-Re:Connect](https://github.com/AdTurntables/Z2-ReConnect)) and the Traktor Kontrol F1
([F1-Re:Connect](https://github.com/AdTurntables/F1-ReConnect)), the Maschine MK1 is the third device.

## What the MK1 can do with Re:Connect
- **Built-in step sequencer** (see above), without Maschine software or a sequencer app
- Standard USB-MIDI (class compliant), no drivers needed. Name: "Maschine MK1"
- 16 pads with velocity, 41 buttons, 8 knobs plus Volume, Tempo and Swing (endless, relative or absolute)
- Every control freely assignable with Re:Edit MK1: note, CC or program change, channel 1–16, momentary or toggle;
  knobs relative (64 ± n), absolute (0–127) or two's complement; fixed velocity or pad sensitivity
- LEDs: buttons light while pressed, pads with their velocity; your software can set every LED via MIDI
- Both displays work on their own: last pad, note and velocity, last button, Volume/Tempo/Swing, the last MIDI message
  from your software, K1–K8 as bars
- Not included: aftertouch, and MIDI over the DIN sockets (USB only)
- Start screen "Maschine | Re:Connect" when plugged in
- The firmware is completely new and our own (C for the 8051 in the MK1's Cypress FX2LP). It contains no code from
  Native Instruments.

## Download
Under **[Releases](../../releases)**:

| File | What for |
|---|---|
| `Maschine-MK1-ReConnect-1.0.0-beta3-Windows.exe` | **Installer for Windows**: writes the firmware to the MK1 and installs the **Re:Edit MK1** editor on your computer |
| `Maschine-MK1-ReConnect-1.0.0-beta3-Mac.dmg` | **Follows later, not in the release yet.** Installer for macOS (Apple Silicon + Intel): the same, as the app **Maschine MK1 - Re-Connect Installer** |
| `SHA256SUMS.txt` | checksums of the files |

There is no separate setup: you download only the installer. It does everything in one go.

## Before you start
The MK1 keeps its firmware in a small memory chip (EEPROM, 8 KB). The installer replaces it with Maschine MK1 - Re:Connect.
It **always** saves the complete old content first (backup in `Documents/ReConnect-MK1-Backup`), reads it twice,
writes, reads back and compares. If anything differs, it writes the backup back automatically.

**Which computer for which step:**

| What | Windows | Mac |
|---|---|---|
| First install (MK1 still has NI's firmware) | yes | yes (experimental) |
| Update, or back to NI's firmware | yes | yes (experimental) |
| Rescue after an interrupted write | yes | yes (experimental) |
| Using the MK1 afterwards (MIDI, Re:Edit MK1) | yes | yes |

**Windows:** the installer reaches the MK1 through **WinUSB**, a driver that is part of Windows. It assigns it to the MK1 for
the installation and releases it again afterwards by itself; Windows normally asks for administrator rights once. Nothing
else is downloaded and NI's driver is not needed. If NI's driver for the MK1 is installed, it takes the MK1 every time it is
plugged in and would block the new firmware ("device error code 10"). The installer therefore asks and then removes NI's
driver package for the MK1. To use the Maschine software again later, reinstall NI's driver. If the installer stops with an
error or is closed halfway, "Advanced" > "Reset USB access" undoes the assignment. **Mac:** the installer talks to the MK1
through libusb, no driver needed.

Before anything is written, the installer starts the new firmware in the MK1's working memory only. If it does not run
there, nothing is written.

Keep in mind:
- With Maschine MK1 - Re:Connect the MK1 no longer works with NI's Maschine software. You can go back any time with the backup.
- Connect the MK1 directly (no hub). **Never unplug it, switch off the computer or let it go to sleep while writing (about 20
  seconds).** An interrupted write leaves the MK1 unable to start, and the way back below is untested.
- **Backups may contain NI's firmware. Keep them for yourself, do not share them.**
- MK1s with NI's firmware 13 are tested. There are also MK1s with firmware 18: the installer accepts them. On one of them the
  new firmware ran from working memory without problems, but installing over firmware 18 has not been tried yet. It tells you before writing and offers a trial without writing: choose "No", leave the MK1 plugged in
  and check pads, buttons, knobs and displays. After unplugging, the MK1 is as before.
  If NI's driver was removed, reinstall it for the Maschine software.
- Interrupted write: leave the MK1 plugged in, start the installer again and use "Advanced" > "Write back a backup". If it was unplugged,
  it shows up as an empty Cypress chip (USB `04b4:8613`); the installer can then start it again the same way. This rescue
  has not been tried on a device yet.

## Installation
**Windows**
1. Close Maschine and Controller Editor, plug in the MK1 directly.
2. Start `Maschine-MK1-ReConnect-1.0.0-beta3-Windows.exe`. Windows SmartScreen may warn because the program is not signed:
   "More info" → "Run anyway".
3. Choose your language, read the note, press **Start installation** and confirm the Windows question. If NI's driver is
   installed, the installer first asks to remove it and then tells you to unplug the MK1 and plug it in again.
   Windows may ask for a restart because of NI's old driver. Do not restart during the installation; it can wait.
4. The installer checks the MK1, makes the backup and asks before it writes. Leave the cable plugged in while it writes. It
   also puts **Re:Edit MK1** on your computer (Start menu, desktop, entry under Apps for removal).
5. When it tells you to, unplug the MK1 and plug it in again. The installer notices and shows "Done, your MK1 is running".

The single steps and "Write back a backup" are under **Advanced**.

Something does not work? **Copy diagnosis** on the Install page puts a short report on the clipboard (no serial number, nothing
from the MK1's memory). Please paste it into an [issue](../../issues/new/choose).

**macOS**
1. Open the DMG and start **Maschine MK1 - Re-Connect Installer**. It is not notarised by Apple: on older macOS right-click →
   Open → Open; on macOS 15 and newer close the message, then System Settings → Privacy & Security → "Open Anyway".
2. Connect the MK1 directly, close the Maschine software. Allow access to "Documents" if asked (backup).
3. **Start installation**, confirm the question before writing, then plug the MK1 in again. Re-Edit MK1 goes into "Applications".

**iPad / iPhone:** after the install, connect the MK1 with Apple's camera adapter (Lightning) or a USB-C adapter.
If the iPad reports that the device needs too much power, use an adapter with its own power input (USB-C adapter
with power, Lightning USB 3 camera adapter) or a powered USB hub.

## Re:Edit MK1
The editor shows the MK1 as a picture. Click a control and set what it sends. **Read from MK1** and **Write to MK1**
go over the normal MIDI connection (SysEx), no driver and no installer needed; only the 160-byte assignment area is
written, never the firmware. The **live test** lights up what you press on the device. Templates: standard, absolute
knobs, drums on channel 10, buttons as CC. Files: `*.mk1.reedit.json`.
Needs Google Chrome, Microsoft Edge or Brave (Web MIDI with SysEx). German and English.

## Default assignment
| Control | MIDI |
|---|---|
| Pads 1–16 | channel 1, notes 36–51 (pad 1 bottom left), velocity |
| Buttons | channel 2, one note per button (table in [docs/MIDI_BELEGUNG.md](docs/MIDI_BELEGUNG.md)) |
| Knobs K1–K8, Volume, Tempo, Swing | channel 1, CC 20–30, relative (64 ± n) |
| LEDs from your software | pads: channel 1, notes 36–51 (velocity = brightness); every LED directly: channel 3, CC = LED number |
| Sequencer | SHIFT + STEP; pads = steps, SELECT + pad = track, Group A–H = pattern, PLAY / RESTART |

Details (all button and LED numbers, sequencer, SysEx format): [docs/MIDI_BELEGUNG.md](docs/MIDI_BELEGUNG.md) (German).

## For developers
| Folder | Content |
|---|---|
| `firmware/` | the firmware in C (SDCC): `main.c`, self-unpacking start code `stub.asm`, `build.sh` → `firmware/build/mk1_midi.iic` (included, SHA-256 `26d0c16d…`) |
| `tools/mk1eeprom.py`, `tools/mk1pack.py` | image check, packing, EEPROM read/write over libusb (Linux, with safety switches) |
| `tools/mk1io/` | access for the installer: Windows via WinUSB, Mac via libusb |
| `tools/reedit/` | Re:Edit MK1 (small local server + web UI) |
| `installer/` | installer and build scripts (Windows: PyInstaller, Mac: standalone Python + DMG) |
| `tests/` | tests without a device (`python -I -m unittest discover -s tests`); `simtest_v7.py` runs the firmware in the ucsim 8051 simulator |
| `docs/` | MIDI assignment, hardware map of the MK1 (German) |

GitHub Actions builds both installers (`.github/workflows/release.yml`). Build by hand: `installer/build_windows.ps1`
(Windows), `python3 installer/make_mac_app.py && sh installer/build_mac_dmg.sh` (macOS).

## Please report your tests
Please open an [issue](../../issues/new/choose) for every test, also a successful one: device, system, what you did,
what happened. **Do not attach backups (`*.mk1backup`).**

## License
MIT (see [LICENSE](LICENSE)) for the code of this project. Third-party parts in the finished programs:
[installer/THIRD_PARTY_NOTICES.txt](installer/THIRD_PARTY_NOTICES.txt). "Native Instruments" and "Maschine" are
trademarks of Native Instruments. This project is not affiliated with Native Instruments.

---

<a id="deutsch"></a>
## Deutsch

Eine neue Firmware gibt der Maschine MK1 zwei Dinge:

**1. Einen eingebauten Step-Sequencer.** Beats direkt am Gerät programmieren:
16 Spuren, 16 Schritte, 8 Patterns, Tempo und Swing an den Reglern, alles auf den beiden Displays. Ohne
Maschine-Software und ohne Sequencer-App: an iPad, Mac oder PC angesteckt spielt die MK1 ihre Patterns als MIDI-Noten
in jede App, die aus MIDI Klang macht (Drum-App, Synth, DAW).

**2. Einen treiberlosen, frei belegbaren USB-MIDI-Controller**, class compliant (iPad, Mac, Windows und wahrscheinlich
Linux und Android). Mit Re:Edit MK1, einem grafischen Editor, bestimmst du, was jedes Pad, jede Taste und jeder
Regler sendet. Die Belegung wird in der MK1 selbst gespeichert.

| Gerät | Stand |
|---|---|
| iPad | **getestet** an meinem eigenen Gerät: die MK1 meldet sich ohne Treiber als Standard-USB-MIDI-Gerät „Maschine MK1“; Pads, Tasten, Regler und Step-Sequencer gehen. Getestet mit einem früheren Stand der Firmware; der aktuelle Stand (Firmware 7 mit Re:Edit-Belegung) ist am iPad noch nicht geprüft. |
| Windows (10/11) | **getestet** (Windows 11, ohne NI-Treiber): MIDI, LEDs, Displays, Sequencer, Re:Edit MK1 liest und schreibt die Belegung. |
| Mac | MIDI: sollte gehen, die MK1 ist ein Standard-USB-MIDI-Gerät. **Noch nicht getestet.** |
| Linux, Android | sollte als Standard-USB-MIDI-Gerät gehen. **Noch nicht getestet.** Android braucht USB-Host (OTG). Rückmeldungen willkommen. |
| **Installer** | **Windows 11: an meiner eigenen MK1 getestet** (28.12.2026): Prüfen und Backup, zurück zu NIs Firmware, von dort zu Re:Connect, als MIDI-Gerät freigeben. Auch mit installiertem NI-Treiber 3.0.1 getestet, von „Installation starten“ bis „Fertig“ in einem Zug. **Nicht getestet: die Rettung nach abgebrochenem Schreiben**, Windows 10 und der Mac-Installer. Bitte [Bevor du anfängst](#bevor-du-anfängst) lesen. |

> **Privates Hobbyprojekt ohne kommerziellen Hintergrund. Kein Produkt von Native Instruments.
> Benutzung auf eigene Gefahr, ohne jede Gewährleistung.** Aktuelle Version: **1.0 Beta 3**, ein öffentlicher Testlauf.

### Der eingebaute Step-Sequencer
Die originale MK1 war nur eine Fernbedienung für NIs Maschine-Software: ohne sie konnte sie nichts. Mit
Maschine MK1 - Re:Connect läuft der Sequencer **in der MK1 selbst**. Er schickt die Noten an das, woran du sie ansteckst (zum
Beispiel eine Drum-App am iPad, eine DAW oder einen Hardware-Synth über einen USB-Host), und er läuft weiter, während du in den
Controller-Modus zurückschaltest.

| Was | Wie |
|---|---|
| Sequencer ↔ Controller umschalten | **SHIFT + STEP** |
| Schritte setzen | Pads 1–16 = Schritte 1–16 der gewählten Spur (an/aus) |
| Spur wählen (16 Spuren = 16 Pads/Sounds) | **SELECT + Pad** oder STEP < / STEP > |
| Spur löschen · Spur stumm | **ERASE + Pad** · **MUTE + Pad** |
| 8 Patterns | **Group A–H** (beim Abspielen: Wechsel am Taktende) |
| Start/Stopp · ab Schritt 1 | **PLAY** · **RESTART** |
| Tempo · Swing | Tempo-Regler 40–250 BPM · Swing-Regler 0–50 % |
| Synchron | folgt der MIDI-Clock deiner App (Start/Stopp/Weiter); ohne Clock läuft er selbst |

Spur *n* spielt Note 35 + *n* auf Kanal 1, genau wie Pad *n* – jede Drum-App mit der üblichen Anordnung (Note 36 =
erstes Pad) geht sofort. Die Pads zeigen die Schritte der Spur, der laufende Schritt leuchtet hell, die Group-Tasten
zeigen das Pattern. Links im Display stehen Pattern, Spur, Note, Tempo, Swing und PLAY/STOP, rechts die 16 Schritte
mit Laufmarke.

Am Gerät und am iPad getestet. Die Patterns liegen im Arbeitsspeicher der MK1: beim Abstecken sind sie weg.

![Re:Edit MK1 auf Deutsch](grafik/reedit_mk1.png)

### Warum dieses Projekt?
Ich bin kein Programmierer und kein IT-Fachmann. Ich lege seit vielen Jahren auf, habe meine Geräte immer geliebt, und
es hat mich traurig gemacht, dass manche Geräte irgendwann einfach nicht mehr nutzbar sind. Es ist sehr schade, gutes
Equipment verstauben zu sehen, bis es im Müll landet.

So entstand die Idee zum **Re:Connect-Projekt**: alter DJ- und Musik-Hardware neues Leben einhauchen. Nach dem
Traktor Kontrol Z2 ([Z2-Re:Connect](https://github.com/AdTurntables/Z2-ReConnect)) und dem Traktor Kontrol F1
([F1-Re:Connect](https://github.com/AdTurntables/F1-ReConnect)) ist die Maschine MK1 das dritte Gerät.

### Was die MK1 mit Re:Connect kann
- **Eingebauter Step-Sequencer** (siehe oben), ohne Maschine-Software und ohne Sequencer-App
- Standard-USB-MIDI (class compliant), keine Treiber nötig. Name: „Maschine MK1“
- 16 Pads mit Velocity, 41 Tasten, 8 Regler plus Volume, Tempo und Swing (endlos, relativ oder absolut)
- Jedes Bedienelement frei belegbar mit Re:Edit MK1: Note, CC oder Programmwechsel, Kanal 1–16, Taster oder
  Umschalter; Regler relativ (64 ± n), absolut (0–127) oder Zweierkomplement; feste Velocity oder Pad-Empfindlichkeit
- LEDs: Tasten leuchten beim Drücken, Pads mit ihrer Velocity; deine Software kann jede LED per MIDI setzen
- Beide Displays arbeiten selbstständig: letztes Pad mit Note und Velocity, letzte Taste, Volume/Tempo/Swing, die
  letzte MIDI-Nachricht deiner Software, K1–K8 als Balken
- Nicht enthalten: Aftertouch und MIDI über die DIN-Buchsen (nur USB)
- Startbild „Maschine | Re:Connect“ beim Einstecken
- Die Firmware ist komplett neu und eigen (C für den 8051 im Cypress FX2LP der MK1). Sie enthält keinen Code von
  Native Instruments.

### Download
Unter **[Releases](../../releases)**:

| Datei | Wofür |
|---|---|
| `Maschine-MK1-ReConnect-1.0.0-beta3-Windows.exe` | **Installer für Windows**: spielt die Firmware auf die MK1 und richtet den Editor **Re:Edit MK1** auf dem Rechner ein |
| `Maschine-MK1-ReConnect-1.0.0-beta3-Mac.dmg` | **Folgt später, noch nicht im Release.** Installer für macOS (Apple Silicon + Intel): dasselbe, als App **Maschine MK1 - Re-Connect Installer** |
| `SHA256SUMS.txt` | Prüfsummen der Dateien |

Es gibt kein eigenes Setup: du lädst nur den Installer. Er erledigt alles in einem Durchgang.

### Bevor du anfängst
Die MK1 hat ihre Firmware in einem kleinen Speicherchip (EEPROM, 8 KB). Der Installer ersetzt sie durch Maschine MK1 - Re:Connect.
Er sichert vorher **immer** den kompletten alten Inhalt (Backup in `Dokumente/ReConnect-MK1-Backup`), liest zweimal,
schreibt, liest zurück und vergleicht. Weicht etwas ab, spielt er das Backup automatisch zurück.

**Welcher Rechner für welchen Schritt:**

| Was | Windows | Mac |
|---|---|---|
| Erstes Aufspielen (MK1 hat noch NIs Firmware) | ja | ja (experimentell) |
| Aktualisieren oder zurück zu NIs Firmware | ja | ja (experimentell) |
| Rettung nach abgebrochenem Schreiben | ja | ja (experimentell) |
| Die MK1 danach benutzen (MIDI, Re:Edit MK1) | ja | ja |

**Windows:** Der Installer erreicht die MK1 über **WinUSB**, einen Treiber, der zu Windows gehört. Er weist ihn der MK1 für
die Installation zu und löst ihn danach von selbst wieder; Windows fragt normalerweise einmal nach Adminrechten. Es wird
nichts weiter heruntergeladen, NIs Treiber ist nicht nötig. Ist NIs Treiber für die MK1 installiert, übernimmt er sie bei
jedem Einstecken und würde die neue Firmware blockieren („Gerätefehler Code 10“). Der Installer fragt deshalb und entfernt
dann NIs Treiberpaket für die MK1. Für die Maschine-Software musst du NIs Treiber später neu installieren. Endet der
Installer mit einem Fehler oder schließt du ihn mittendrin, macht „Erweitert“ > „USB-Zugriff zurückstellen“ die Zuweisung
rückgängig. **Mac:** Der Installer spricht die MK1 über libusb an, ohne Treiber.

Bevor etwas geschrieben wird, startet der Installer die neue Firmware nur im Arbeitsspeicher der MK1. Läuft sie dort nicht,
wird nichts geschrieben.

Bitte beachten:
- Mit Maschine MK1 - Re:Connect läuft die MK1 nicht mehr mit NIs Maschine-Software. Zurück geht es jederzeit mit dem Backup.
- Die MK1 direkt anschließen (kein Hub). **Während des Schreibens (etwa 20 Sekunden) nie abziehen, den Rechner nicht
  ausschalten und nicht schlafen lassen.** Nach einem Abbruch startet die MK1 nicht mehr, und der Rückweg unten ist ungetestet.
- **Backups können NIs Firmware enthalten. Behalte sie für dich, gib sie nicht weiter.**
- MK1 mit NIs Firmware 13 sind getestet. Es gibt auch MK1 mit Firmware 18: Der Installer nimmt sie an. An einer davon lief
  die neue Firmware aus dem Arbeitsspeicher ohne Probleme, das Installieren über Firmware 18 ist aber noch nicht erprobt. Er sagt es vor dem Schreiben und bietet eine Probe ohne Schreiben an: „Nein“ wählen, die MK1 angesteckt
  lassen und Pads, Tasten, Regler und Displays prüfen. Nach dem Abziehen ist die MK1 wie
  vorher. Wurde NIs Treiber entfernt, für die Maschine-Software neu installieren.
- Abgebrochenes Schreiben: die MK1 angesteckt lassen, den Installer neu starten und „Erweitert“ > „Backup zurückspielen“ nehmen. Wurde sie
  abgezogen, meldet sie sich als leerer Cypress-Chip (USB `04b4:8613`); der Installer kann sie dann auf demselben Weg
  wieder starten. Diese Rettung ist am Gerät noch nicht erprobt.

### Installation
**Windows**
1. Maschine und Controller Editor schließen, MK1 direkt anstecken.
2. `Maschine-MK1-ReConnect-1.0.0-beta3-Windows.exe` starten. Windows SmartScreen warnt eventuell, weil das Programm nicht
   signiert ist: „Weitere Informationen“ → „Trotzdem ausführen“.
3. Sprache wählen, Hinweis lesen, **Installation starten** drücken und die Windows-Frage bestätigen. Ist NIs Treiber
   installiert, fragt der Installer zuerst, ob er ihn entfernen darf, und sagt dir dann, wann du die MK1 ab- und wieder
   anstecken sollst. Windows will wegen NIs altem Treiber eventuell neu starten. Während der Installation bitte nicht; das
   hat Zeit bis danach.
4. Der Installer prüft die MK1, legt das Backup an und fragt, bevor er schreibt. Währenddessen das Kabel stecken lassen. Er
   legt auch **Re:Edit MK1** auf den Rechner (Startmenü, Desktop, Eintrag unter Apps zum Entfernen).
5. Wenn er es sagt, die MK1 ab- und wieder anstecken. Der Installer merkt das und zeigt „Fertig, deine MK1 läuft“.

Die Einzelschritte und „Backup zurückspielen“ liegen unter **Erweitert**.

Klappt etwas nicht? **Diagnose kopieren** auf der Seite „Installieren“ legt einen kurzen Bericht in die Zwischenablage (ohne
Seriennummer, ohne Inhalt der MK1). Bitte in ein [Issue](../../issues/new/choose) einfügen.

**macOS**
1. DMG öffnen und **Maschine MK1 - Re-Connect Installer** starten. Er ist nicht von Apple beglaubigt: auf älteren macOS
   Rechtsklick → Öffnen → Öffnen; ab macOS 15 die Meldung schließen, dann Systemeinstellungen → Datenschutz &
   Sicherheit → „Dennoch öffnen“.
2. MK1 direkt anschließen, Maschine-Software schließen. Zugriff auf „Dokumente“ erlauben, falls gefragt (Backup).
3. **Installation starten**, die Frage vor dem Schreiben bestätigen, dann die MK1 neu einstecken. Re-Edit MK1 kommt nach „Programme“.

**iPad / iPhone:** nach dem Aufspielen die MK1 mit Apples Kamera-Adapter (Lightning) oder einem USB-C-Adapter
anschließen. Meldet das iPad, dass das Gerät zu viel Strom braucht: einen Adapter mit eigenem Stromanschluss (USB-C-Adapter
mit Strom, Lightning-auf-USB-3-Kamera-Adapter) oder einen USB-Hub mit Netzteil verwenden.

### Re:Edit MK1
Der Editor zeigt die MK1 als Bild. Bedienelement anklicken und einstellen, was es sendet. **Von der MK1 lesen** und
**In die MK1 schreiben** laufen über die normale MIDI-Verbindung (SysEx), ohne Treiber und ohne Installer; geschrieben
wird nur der 160 Byte große Belegungsbereich, nie die Firmware. Der **Live-Test** lässt im Bild aufleuchten, was du am
Gerät drückst. Vorlagen: Standard, Regler absolut, Drums auf Kanal 10, Tasten als CC. Dateien: `*.mk1.reedit.json`.
Braucht Google Chrome, Microsoft Edge oder Brave (Web MIDI mit SysEx). Deutsch und Englisch.

### Standardbelegung
| Element | MIDI |
|---|---|
| Pads 1–16 | Kanal 1, Noten 36–51 (Pad 1 unten links), Velocity |
| Tasten | Kanal 2, eine Note je Taste (Tabelle in [docs/MIDI_BELEGUNG.md](docs/MIDI_BELEGUNG.md)) |
| Regler K1–K8, Volume, Tempo, Swing | Kanal 1, CC 20–30, relativ (64 ± n) |
| LEDs von deiner Software | Pads: Kanal 1, Noten 36–51 (Velocity = Helligkeit); jede LED direkt: Kanal 3, CC = LED-Nummer |
| Sequencer | SHIFT + STEP; Pads = Schritte, SELECT + Pad = Spur, Group A–H = Pattern, PLAY / RESTART |

Alle Einzelheiten (Tasten- und LED-Nummern, Sequencer, SysEx-Format): [docs/MIDI_BELEGUNG.md](docs/MIDI_BELEGUNG.md).

### Tests melden
Bitte zu jedem Test ein [Issue](../../issues/new/choose) anlegen, auch wenn alles geklappt hat: Gerät, System, was du
gemacht hast, was passiert ist. **Keine Backups (`*.mk1backup`) anhängen.**

### Lizenz
MIT (siehe [LICENSE](LICENSE)) für den Code dieses Projekts. Fremde Bestandteile in den fertigen Programmen:
[installer/THIRD_PARTY_NOTICES.txt](installer/THIRD_PARTY_NOTICES.txt). „Native Instruments“ und „Maschine“ sind Marken
von Native Instruments. Dieses Projekt steht in keiner Verbindung zu Native Instruments.
