# Re:Edit MK1 – MIDI-Editor für die Maschine MK1 (eigene Firmware ab v7)

Gleicher Stil wie Re:Edit für den Traktor Kontrol F1, aber nur mit dem, was die MK1 kann: 16 Pads, 41 Tasten,
8 Regler + Volume/Tempo/Swing (endlos), einfarbige LEDs (nur Helligkeit), Display-Licht.

Aussehen: Entwurf „Studio-Konsole“ aus Figma. Die Gerätezeichnung in `app.js` nutzt die Maße des Figma-Rahmens
(678 × 601); das gebürstete Gehäuse ist `ui/mk1_gehaeuse.webp`.

## Starten
- **Als Programm:** der Installer legt `ReEditMK1.exe` (Windows) bzw. „Re-Edit MK1.app“ (Mac) auf den Rechner –
  startet den Server und ein Chrome-/Edge-/Brave-Fenster im App-Modus, endet mit dem Fenster. Nur den Editor bauen:
  `py -3 tools/reedit/baue_exe.py` → `dist/ReEditMK1.exe` (PyInstaller; Zwischendateien in `work/tmp/reedit_exe`).
- Mit Python auf dem Rechner direkt: `python3 reedit.py` (öffnet Chrome/Edge im App-Modus; `--browser` = normaler Browser,
  `--kein-browser` = nur Server bis Strg+C). Adresse: http://127.0.0.1:8643/ (F1-Re:Edit: 8642).
- Unter Windows darf NIs Treiber die MK1 nicht festhalten (mit Maschine MK1 - Re:Connect ist sie ein normales MIDI-Gerät). Andere Programme, die den MIDI-Port
  „Maschine MK1“ offen haben, vorher schließen (Windows lässt nur ein Programm pro Port zu).
- Beim ersten „MK1 verbinden“ fragt der Browser, ob die Seite MIDI-Geräte steuern darf (SysEx) – erlauben, sonst geht
  Lesen/Schreiben nicht (der Live-Test schon).

## Bedienen
- Element im Bild anklicken → rechts einstellen (Nachrichtentyp, Kanal, Note/CC, Verhalten). Überfahren zeigt Name und
  Belegung; „Note der Auswahl“ zeigt die Belegung als Schild auf dem gewählten Element. Klick daneben / Esc → Übersicht
  (Name, Pads, Licht, Vorlagen, Doppelte). Unten rechts: Gerätestand (gleich wie MK1 / nicht übertragen).
- **Einfach / Experte:** Experte zeigt zusätzlich Tastennummern, LED-Nummern, Roh-LED-Kanal, Zweierkomplement-Regler,
  Übersichtstabelle und die 160-Byte-Tabelle.
- **Tasten/Pads:** Note, CC, Programmwechsel oder aus; Kanal 1–16; Taster oder Umschalter.
- **Regler:** relativ (64 ± n), absolut (0–127, die MK1 zählt mit), relativ Zweierkomplement, aus; CC und Kanal.
- **Global:** feste Velocity oder Anschlag, Empfindlichkeit, LED-Helligkeit „an“ und „Ruhe“, Display-Licht, Roh-LED-Kanal.
- **Live-Test:** „MK1 verbinden“ – was am Gerät passiert, leuchtet im Bild mit; die Displays im Bild zeigen dasselbe wie
  die Live-Anzeige der MK1. Nachrichten, die nicht zur Belegung passen, stehen im Protokoll.
- **Speichern/Öffnen:** `*.mk1.reedit.json`. Die letzte Belegung bleibt auch im Browser gespeichert.

## Lesen und Schreiben
- **Von der MK1 lesen:** fragt die 5 Seiten (je 32 Byte) per SysEx ab, nur lesen.
- **In die MK1 schreiben:** schreibt die 160 Byte in den Belegungsbereich **0x1F60–0x1FFF des EEPROM** (hinter der
  Firmware) und prüft jede Seite mit dem, was die MK1 danach zurückliest. Die Firmware selbst wird nie verändert.
  Wirkt sofort; Ruhelicht und Display-Licht nach dem nächsten Einstecken. Zurück: Vorlage „Standard“ schreiben.
- Stimmt die Prüfsumme im EEPROM nicht (oder wurde nie etwas geschrieben), nimmt die Firmware die Standardbelegung.

## Dateien
| Datei | Inhalt |
|---|---|
| `mk1cfg.py` | Format der Tabelle, Standardbelegung, Prüfung, SysEx (eine Quelle für Editor, Tests und Simulator) |
| `reedit.py` | Server (nur 127.0.0.1; Schreib-Anfragen nur von der eigenen Seite) |
| `ui/` | Oberfläche: `index.html`, `style.css` (Konzept 01, dunkel), `i18n.js` (DE/EN), `app.js`, `mk1_gehaeuse.webp` |
| `ui/fonts/` | Schrift Inter 500/600/700 mit Lizenz `OFL-Inter.txt` (SIL OFL 1.1, frei weitergebbar) |
| `baue_exe.py` | baut `dist/ReEditMK1.exe` (PyInstaller, eine Datei, ui/ und vorlagen/ als Daten) |
| `vorlagen/` | mitgelieferte Belegungen – erzeugt mit `vorlagen_bauen.py` |
| `../../tests/test_mk1cfg.py`, `test_reedit_server.py` | Tests ohne Gerät; `simtest_v7.py` prüft die Firmware-Seite im Simulator |

Protokoll und Tabellenaufbau: `docs/MIDI_BELEGUNG.md` (Abschnitt „Belegung ab v7“) und Kopf von `mk1cfg.py`.
