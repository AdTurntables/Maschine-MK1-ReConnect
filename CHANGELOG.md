# Changelog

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
