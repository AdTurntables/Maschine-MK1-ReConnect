# Changelog

## 1.0 Beta 3 (v1.0.0-beta3)

**English**
- **MK1s with NI's firmware 18 are recognized.** Beta 2 stopped with "unknown content" and wrote nothing. On one such MK1
  (Windows 10) the new firmware already ran from working memory: MIDI, displays and sequencer work. Writing it to such an MK1 is
  not tested yet; the installer says so before writing and offers a trial without writing.
- If the content is unknown, the message and the copied diagnosis now say why (without serial number or firmware).
- Known limits: the pads send velocity but no aftertouch, and the DIN MIDI sockets are not used (MIDI over USB only).

**Deutsch**
- **MK1 mit NIs Firmware 18 werden erkannt.** Beta 2 brach mit „unbekannter Inhalt“ ab und schrieb nichts. An einer solchen
  MK1 (Windows 10) lief die neue Firmware schon aus dem Arbeitsspeicher: MIDI, Displays und Sequencer gehen. Das Schreiben ist an
  so einer MK1 noch nicht getestet; der Installer sagt das vorher und bietet eine Probe ohne Schreiben an.
- Ist der Inhalt unbekannt, nennen Meldung und kopierte Diagnose jetzt den Grund (ohne Seriennummer und Firmware).
- Bekannte Grenzen: Die Pads senden Velocity, aber kein Aftertouch, und die DIN-MIDI-Buchsen werden nicht genutzt (MIDI nur über USB).

## 1.0 Beta 2 (v1.0.0-beta2)

**English**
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

**Deutsch**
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

## 1.0 Beta 1 (v1.0.0-beta1) – first public test run

**English**
- **Built-in step sequencer in the MK1** (SHIFT + STEP): 16 tracks × 16 steps, 8 patterns (Group A–H), tempo
  40–250 BPM and swing on the knobs, mute/erase per track, follows MIDI clock, shown on both displays. Runs inside the
  MK1 – no Maschine software or sequencer app needed.
- **Driver-free, class-compliant USB-MIDI controller**: firmware Maschine MK1 - Re:Connect (firmware 7) for the Native Instruments Maschine (MK1), standard USB-MIDI without drivers,
  16 pads with velocity, 41 buttons, 11 endless knobs, all LEDs, both displays as a live view, step sequencer
  (SHIFT + STEP, 16 tracks × 16 steps, 8 patterns, MIDI clock), start screen. Completely new firmware for the Cypress
  FX2LP, no code from Native Instruments.
- Every control freely assignable (note, CC, program change, channel, momentary/toggle; knobs relative, absolute or
  two's complement); the assignment is stored in the MK1 (160 bytes behind the firmware) and written over MIDI (SysEx).
- Re:Edit MK1: graphical editor for the assignment, German and English, templates, live test (Chrome/Edge/Brave),
  reading from and writing to the MK1.
- Maschine MK1 - Re:Connect Installer: checks the MK1, always makes a backup, writes, reads back and compares, restores the backup
  automatically on a mismatch, writes back a backup (also NI's firmware). Windows via NI's driver (first install only),
  Mac via libusb (experimental). Not yet tested on a device.
- One download per system, no separate setup: the installer also puts Re:Edit MK1 on the computer (Windows: Start
  menu, desktop, entry under Apps for removal; Mac: Applications). Mac app (Apple Silicon + Intel) as DMG.

**Deutsch**
- **Eingebauter Step-Sequencer in der MK1** (SHIFT + STEP): 16 Spuren × 16 Schritte, 8 Patterns (Group A–H),
  Tempo 40–250 BPM und Swing an den Reglern, Stumm/Löschen je Spur, folgt MIDI-Clock, Anzeige auf beiden Displays.
  Läuft in der MK1 selbst – ohne Maschine-Software und ohne Sequencer-App.
- **Treiberloser, class-compliant USB-MIDI-Controller**: Firmware Maschine MK1 - Re:Connect (Firmware 7) für die Native Instruments Maschine (MK1), Standard-USB-MIDI ohne Treiber,
  16 Pads mit Velocity, 41 Tasten, 11 Endlos-Regler, alle LEDs, beide Displays als Live-Anzeige, Step-Sequencer
  (SHIFT + STEP, 16 Spuren × 16 Schritte, 8 Patterns, MIDI-Clock), Startbild. Komplett neue Firmware für den Cypress
  FX2LP, kein Code von Native Instruments.
- Jedes Bedienelement frei belegbar (Note, CC, Programmwechsel, Kanal, Taster/Umschalter; Regler relativ, absolut oder
  Zweierkomplement); die Belegung steht in der MK1 (160 Byte hinter der Firmware) und wird per MIDI (SysEx) geschrieben.
- Re:Edit MK1: grafischer Editor für die Belegung, Deutsch und Englisch, Vorlagen, Live-Test (Chrome/Edge/Brave),
  Lesen aus der und Schreiben in die MK1.
- Maschine MK1 - Re:Connect Installer: prüft die MK1, legt immer ein Backup an, schreibt, liest zurück und vergleicht, spielt bei
  Abweichung automatisch das Backup zurück, spielt Backups zurück (auch NIs Firmware). Windows über NIs Treiber (nur
  Erstinstallation), Mac über libusb (experimentell). Am Gerät noch nicht getestet.
- Ein Download pro System, kein eigenes Setup: der Installer legt Re:Edit MK1 mit auf den Rechner (Windows: Startmenü,
  Desktop, Eintrag unter Apps zum Entfernen; Mac: Programme). Mac-App (Apple Silicon + Intel) als DMG.
