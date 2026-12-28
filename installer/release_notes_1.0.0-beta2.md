**Maschine MK1 - Re:Connect 1.0 Beta 2**

**Changes since Beta 1**
- **Windows: the installer now finds the MK1.** Beta 1 always reported "No MK1 found".
- Windows now uses the built-in WinUSB driver instead of NI's driver, which does not return the data the installer needs.
  NI's driver is no longer required. Updates, going back to NI's firmware and the rescue after an interrupted write are now
  possible on Windows too.
- The new firmware is started in working memory first; only if it runs there can anything be written.
- Safer writing: single USB errors are repeated, writing back a backup is retried as well, the window cannot be closed while writing,
  and after an interrupted write the serial number is taken from the backup.
- **One button:** "Start installation" does everything in one go: access, check, backup, writing after you confirm, release as
  MIDI device and a final check. Windows normally asks for administrator rights only once. The single steps are under "Advanced".
- Clear messages for each situation and a "Copy diagnosis" button.

**Änderungen seit Beta 1**
- **Windows: Der Installer findet die MK1 jetzt.** Beta 1 meldete immer „Keine MK1 gefunden“.
- Windows nutzt jetzt den eingebauten Treiber WinUSB statt NIs Treiber, der dem Installer die nötigen Daten nicht liefert.
  NIs Treiber wird nicht mehr gebraucht. Aktualisieren, zurück zu NIs Firmware und die Rettung nach abgebrochenem Schreiben
  gehen damit auch unter Windows.
- Die neue Firmware startet zuerst im Arbeitsspeicher; nur wenn sie dort läuft, kann geschrieben werden.
- Sichereres Schreiben: einzelne USB-Fehler werden wiederholt, auch das Zurückspielen eines Backups, das Fenster lässt sich
  beim Schreiben nicht schließen, und nach einem Abbruch kommt die Seriennummer aus dem Backup.
- **Ein Knopf:** „Installation starten“ erledigt alles in einem Zug: Zugriff, Prüfen, Backup, Schreiben nach deiner
  Bestätigung, Freigeben als MIDI-Gerät und Nachsehen. Windows fragt normalerweise nur einmal nach Adminrechten. Die
  Einzelschritte liegen unter „Erweitert“.
- Klare Meldung für jeden Fall und ein Knopf „Diagnose kopieren“.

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
| `Maschine-MK1-ReConnect-1.0.0-beta2-Windows.exe` | Installer for Windows (with Re:Edit MK1) / Installer für Windows (mit Re:Edit MK1) |
| `Maschine-MK1-ReConnect-1.0.0-beta2-Mac.dmg` | Installer for macOS, Apple Silicon + Intel / Installer für macOS |
| `SHA256SUMS.txt` | checksums / Prüfsummen |

**Please read the README first / Bitte zuerst das README lesen** – especially / besonders „Before you start / Bevor du anfängst“:
- Windows asks for administrator rights, normally only once for the whole installation.
  Windows fragt nach Adminrechten, normalerweise nur einmal für die ganze Installation.
- Tested on one MK1 with Windows 11: check, backup, back to NI's firmware, install, release as MIDI device. Also
  tested with NI's driver 3.0.1 installed. Not tested: rescue after an interrupted write, Windows 10, the Mac installer.
  An einer MK1 mit Windows 11 getestet: prüfen, Backup, zurück zu NIs Firmware, installieren, als MIDI-Gerät freigeben. Auch
  mit installiertem NI-Treiber 3.0.1 getestet. Nicht getestet: Rettung nach abgebrochenem Schreiben,
  Windows 10, Mac-Installer.
- **Never unplug the MK1 or switch off the computer while writing (about 20 seconds). / Beim Schreiben (etwa 20 Sekunden) nie
  die MK1 abziehen oder den Rechner ausschalten.**
- Not signed / nicht signiert: Windows SmartScreen „More info → Run anyway“, macOS „Open Anyway“.

Private hobby project, not affiliated with Native Instruments, no warranty. Use at your own risk.
Privates Hobbyprojekt, keine Verbindung zu Native Instruments, ohne Gewährleistung. Benutzung auf eigene Gefahr.
Please report every test as an issue – also a successful one. / Bitte jeden Test als Issue melden – auch einen erfolgreichen.
