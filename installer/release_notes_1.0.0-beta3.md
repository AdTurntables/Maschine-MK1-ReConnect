**Maschine MK1 - Re:Connect 1.0 Beta 3**

**Changes since Beta 2**
- **MK1s with NI's firmware 18 are recognized.** Beta 2 stopped with "unknown content" and wrote nothing. On one such MK1
  (Windows 10) the new firmware already ran from working memory: MIDI, displays and sequencer work. Writing it to such an MK1 is
  not tested yet; the installer says so before writing and offers a trial without writing.
- If the content is unknown, the message and the copied diagnosis now say why (without serial number or firmware).
- Known limits: the pads send velocity but no aftertouch, and the DIN MIDI sockets are not used (MIDI over USB only).

**Änderungen seit Beta 2**
- **MK1 mit NIs Firmware 18 werden erkannt.** Beta 2 brach mit „unbekannter Inhalt“ ab und schrieb nichts. An einer solchen
  MK1 (Windows 10) lief die neue Firmware schon aus dem Arbeitsspeicher: MIDI, Displays und Sequencer gehen. Das Schreiben ist an
  so einer MK1 noch nicht getestet; der Installer sagt das vorher und bietet eine Probe ohne Schreiben an.
- Ist der Inhalt unbekannt, nennen Meldung und kopierte Diagnose jetzt den Grund (ohne Seriennummer und Firmware).
- Bekannte Grenzen: Die Pads senden Velocity, aber kein Aftertouch, und die DIN-MIDI-Buchsen werden nicht genutzt (MIDI nur über USB).

Two things in one new firmware for the Maschine MK1:
**a built-in step sequencer** – 16 tracks × 16 steps, 8 patterns, tempo and swing on the knobs, shown on both displays,
running inside the MK1 (SHIFT + STEP) – and **a driver-free, freely assignable, class-compliant USB-MIDI controller**
(iPad, Mac, Windows, probably Linux and Android) with live displays and the Re:Edit MK1 editor.

Zwei Dinge in einer neuen Firmware für die Maschine MK1:
**ein eingebauter Step-Sequencer** – 16 Spuren × 16 Schritte, 8 Patterns, Tempo und Swing an den Reglern, Anzeige auf
beiden Displays, läuft in der MK1 selbst (SHIFT + STEP) – und **ein treiberloser, frei belegbarer, class-compliant
USB-MIDI-Controller** (iPad, Mac, Windows, wahrscheinlich Linux und Android) mit Live-Displays und dem Editor Re:Edit MK1.

| File / Datei | |
|---|---|
| `Maschine-MK1-ReConnect-1.0.0-beta3-Windows.exe` | Installer for Windows (with Re:Edit MK1) / Installer für Windows (mit Re:Edit MK1) |
| `SHA256SUMS.txt` | checksums / Prüfsummen |

Windows only for now, the Mac installer follows later. / Vorerst nur Windows, der Mac-Installer folgt später.

**Please read the README first / Bitte zuerst das README lesen** – especially / besonders „Before you start / Bevor du anfängst“:
- Windows asks for administrator rights, normally only once for the whole installation.
  Windows fragt nach Adminrechten, normalerweise nur einmal für die ganze Installation.
- Tested on one MK1 with Windows 11: check, backup, back to NI's firmware, install, release as MIDI device. Also
  tested with NI's driver 3.0.1 installed. Windows 10: check and backup reported as working, installing not yet. Not tested: rescue after an interrupted write, the Mac installer.
  An einer MK1 mit Windows 11 getestet: prüfen, Backup, zurück zu NIs Firmware, installieren, als MIDI-Gerät freigeben. Auch
  mit installiertem NI-Treiber 3.0.1 getestet. Windows 10: Prüfen und Backup laut Rückmeldung ok, Installieren noch offen.
  Nicht getestet: Rettung nach abgebrochenem Schreiben,
  Mac-Installer.
- **Never unplug the MK1 or switch off the computer while writing (about 20 seconds). / Beim Schreiben (etwa 20 Sekunden) nie
  die MK1 abziehen oder den Rechner ausschalten.**
- Not signed / nicht signiert: Windows SmartScreen „More info → Run anyway“.

Private hobby project, not affiliated with Native Instruments, no warranty. Use at your own risk.
Privates Hobbyprojekt, keine Verbindung zu Native Instruments, ohne Gewährleistung. Benutzung auf eigene Gefahr.
Please report every test as an issue – also a successful one. / Bitte jeden Test als Issue melden – auch einen erfolgreichen.
