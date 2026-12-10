# MIDI-Belegung der Firmware Maschine MK1 - Re:Connect (Firmware 7)

USB-MIDI (Audio Class 1.0), ein Kabel. Name am Rechner/iPad: **„Maschine MK1“**. bcdDevice 0x0010.

> **Ab Firmware v7** ist die Belegung frei einstellbar (Editor `tools/reedit/`, Abschnitt „Belegung ab v7“ unten).
> Die Tabellen hier beschreiben die **Standardbelegung** – die gilt, solange keine eigene Belegung gespeichert ist.

## Vom Gerät zum Host

| Element | MIDI | Werte |
|---|---|---|
| Pads 1–16 | Kanal 1, Note 36–51 (Pad 1 = 36, unten links) | Velocity 1–127 aus dem Druck-Spitzenwert der ersten ~3 ms; Note aus nach 30 ms unter Schwelle |
| Tasten (41) | Kanal 2, Note = Tastenbit (0–45) | Note an 127 / Note aus |
| Regler K1–K8 | Kanal 1, CC 20–27 | relativ: 64 + n (im Uhrzeigersinn positiv); erster Schritt nach Richtungswechsel braucht doppelten Weg (gegen Zittern) |
| Volume / Tempo / Swing | Kanal 1, CC 28 / 29 / 30 | relativ wie oben |

Group-Tasten (am Gerät geprüft): **A = 23, B = 22, C = 21, D = 20, E = 16, F = 17, G = 18, H = 19** (Kanal 2).
Alle Tasten (Kanal 2, Note = Bit; am Display abgelesen 05.12.2026):

| Taste | Bit | Taste | Bit | Taste | Bit |
|---|---|---|---|---|---|
| PLAY | 41 | MUTE | 0 | CONTROL | 24 |
| REC | 9 | SOLO | 1 | STEP | 31 |
| ERASE | 10 | SELECT | 2 | BROWSE | 25 |
| SHIFT | 11 | DUPLICATE | 3 | SAMPLING | 30 |
| GRID | 12 | NAVIGATE | 4 | SNAP | 27 |
| STEP > | 13 | PAD MODE | 5 | AUTOWRITE | 28 (vermutet) |
| STEP < | 14 | PATTERN | 6 | Pfeil oben links / rechts | 26 / 29 |
| RESTART | 15 | SCENE | 7 | NOTE REPEAT | 40 |

Tasten über den Displays von links nach rechts: 39, 38, 37, 36, 35, 34, 33, 32.

## Vom Host zum Gerät (LEDs)

| MIDI | Wirkung |
|---|---|
| Kanal 1, Note 36–51 | Pad-LED des Pads, Helligkeit = Velocity (0 / Note aus = aus) |
| Kanal 3, CC n | LED n direkt, Helligkeit = Wert (0–127) |

LED-Nummern (am Gerät geprüft):
- Pads: Pad 1–4 = LED 3,2,1,0 · Pad 5–8 = 7,6,5,4 · Pad 9–12 = 11,10,9,8 · Pad 13–16 = 15,14,13,12
- Group A–H = **LED 39, 38, 35, 34, 37, 36, 33, 32**
- LED 56 = Note Repeat, LED 57 = Display-Beleuchtung (beide Displays; am Gerät geprüft 05.12.)
- übrige Tasten (Bit -> LED, aus cabl, am Gerät geprüft 06.12.2026): MUTE 0→16, SOLO 1→17, SELECT 2→18, DUPLICATE 3→19,
  NAVIGATE 4→20, PAD MODE 5→21, PATTERN 6→22, SCENE 7→23, REC 9→28, ERASE 10→25, SHIFT 11→24, GRID 12→26, STEP > 13→27,
  STEP < 14→30, RESTART 15→31, CONTROL 24→47, BROWSE 25→45, Pfeil oben links 26→43, SNAP 27→41, AUTOWRITE 28→40,
  Pfeil oben rechts 29→42, SAMPLING 30→44, STEP 31→46, Display-Tasten Bit 32..39 → LED 48..55, PLAY 41→29

**Ohne Host (ab Firmware v5):** Jede Taste leuchtet, solange sie gedrückt ist; jedes Pad leuchtet beim Anschlag (Helligkeit =
Velocity). Beim Loslassen gilt wieder der Wert, den der Host zuletzt gesetzt hat (sonst aus). Im Sequenzer-Modus gehören
Pad- und Group-LEDs dem Sequenzer.

## Debug-Requests (Vendor, nur für Entwicklung)
Ab v7 nur noch: 0x56 I²C anhalten (vor Neuladen) · 0x58/0x59 I²C schreiben/lesen · 0x5C Ergebnis des letzten 0x58 (1 = ACK)
– das braucht `tools/mk1eeprom.py`. Entfallen in v7 (Platz für Belegung und SysEx): 0x51 (XDATA lesen) und 0x53 (Status);
damit gehen `tools/mk1midi.py chip/status` und `tools/mk1stress.py` (Statusteil) nur noch mit v6 oder älter.
Bis v6 zusätzlich: 0x51 XDATA lesen · 0x53 Status (13 Byte). Früher entfallen: 0x52, 0x54, 0x55, 0x57, 0x5A, 0x5B, 0x5D, 0x5E.
Werkzeuge: `tools/mk1midi.py` (WSL), `tools/win_midi_test.ps1`, `tools/win_led.ps1` (Windows, WinMM).

## Belegung ab v7 (Re:Edit MK1)
Die Firmware liest beim Start 160 Byte aus dem Boot-EEPROM ab **0x1F60** (hinter der Firmware; ein Image darf daher höchstens
8032 Byte groß sein, `tools/mk1eeprom.py` prüft das). Stimmen Kennung („M“, Version 1) oder Prüfsumme nicht, gilt die
Standardbelegung oben. Aufbau (Einzelheiten im Kopf von `tools/reedit/mk1cfg.py`):

| Byte | Inhalt |
|---|---|
| 0, 1 | „M“ (0x4D), Version 1 |
| 2 | feste Velocity (0 = Anschlag) |
| 3 | Empfindlichkeit: Druck für Velocity 127 / 32 (Standard 100) |
| 4, 5, 6 | Helligkeit „LED an“, „Ruhe“, Display-Licht (je 0–63) |
| 7 | Kanal der Roh-LED-CCs (1–16, 0 = aus; Standard 3) |
| 8–123 | 58 Elemente × 2 Byte `[Typ \| Umschalter<<2 \| (Kanal−1)<<4, Nummer]`: 0–41 Tasten (Index = Tastenbit), 42–57 Pads 1–16; Typ 0 aus, 1 Note, 2 CC, 3 Programmwechsel |
| 124–145 | 11 Regler × 2 Byte `[Art \| (Kanal−1)<<4, CC]`: K1–K8, Volume, Tempo, Swing; Art 0 aus, 1 relativ 64±n, 2 absolut 0–127, 3 Zweierkomplement |
| 146–158 | 0 |
| 159 | Prüfbyte: Summe aller 160 Byte = 0 (mod 256) |

Verhalten: Taster – Drücken Note an 127 / CC 127, Loslassen Note aus / CC 0 (Pads: Velocity). Umschalter – erster Druck an,
zweiter aus, Loslassen nichts. Programmwechsel nur beim Drücken. LEDs: Taste beim Drücken „LED an“, Pad Velocity/2, sonst „Ruhe“
bzw. der vom Host gesetzte Wert. **Rückmeldung vom Host:** dieselbe Nachricht (Note/CC, Kanal, Nummer) wie ein Element sie sendet
setzt dessen LED (Wert/2); auf dem Roh-LED-Kanal setzt CC n die LED n direkt. Sequenzer (SHIFT + STEP) unverändert.

**SysEx** (über dieselbe USB-MIDI-Verbindung): `F0 7D 4D 31 <Befehl> <Seite 0–4> [64 Halbbytes] F7`
- Befehl 1 = Seite (32 Byte, als 64 Halbbytes hoch/niedrig) ins EEPROM 0x1F60 + 32·Seite schreiben, danach aus dem EEPROM neu laden
  (wirkt sofort; Ruhelicht und Display-Licht beim nächsten Start).
- Befehl 2 = Seite lesen. Auf beide antwortet die Firmware mit Befehl 2, der Seite und den 64 Halbbytes, die danach im EEPROM stehen
  (71 Byte). Seiten ≥ 5, falsche Kennung oder falsche Länge: keine Antwort, nichts geschrieben.
- 7D = Herstellerkennung „nicht-kommerziell“, 4D 31 = „M1“. Am Simulator geprüft (`tests/simtest_v7.py`) und am Gerät mit Re:Edit MK1 (Lesen und Schreiben).

## Displays (Live-Anzeige, am Gerät geprüft 05.12.2026)
Die Firmware schaltet beide Displays selbst ein (kein Host nötig), heller Grund, dunkle Schrift, Beleuchtung LED 57.
Nach dem Einstecken steht 2,5 s links „MASCHINE“, rechts „RE:CONNECT“ (eigene Schrift `tools/eigenschrift.py`, während der USB-Neuanmeldung), danach die Live-Anzeige.

Links (große Schrift, 21 × 4 Zeichen):
```
PAD  13  NOTE  48      zuletzt gespieltes Pad und seine Note
VEL 112  TASTE  23     dessen Velocity, zuletzt gedrückte Taste (Tastenbit)
VOL 64 TMP 64 SW 64    Volume / Tempo / Swing
MIDI EIN B2 39 7F      letzte MIDI-Nachricht vom Host
```
Rechts (kleine Schrift): K1–K8 als Balken mit Zahl darüber. Die Regler senden relativ; die Anzeige zählt
selbst 0–127 (Start 64), das ist kein Wert, den der Host kennt.

## Sequenzer (am Gerät geprüft 05.12.2026)
16 Spuren × 16 Schritte, 8 Patterns (A–H), nur im RAM (beim Ausstecken weg). Spur n spielt Note 35+n auf Kanal 1
(wie Pad n, Velocity 100, Gate ½ Schritt). Der Sequenzer läuft auch im Controller-Modus weiter.

| Bedienung | Wirkung (im Sequenzer-Modus) |
|---|---|
| SHIFT + STEP | Controller-Modus ↔ Sequenzer-Modus (geht in beiden Modi) |
| Pad 1–16 | Schritt 1–16 der gewählten Spur an/aus |
| SELECT + Pad | Spur wählen (spielt die Note einmal an) · STEP < / > = Spur −/+ |
| ERASE + Pad | Spur löschen |
| MUTE + Pad | Spur stumm/laut (Anzeige „M“) |
| Group A–H | Pattern A–H (läuft er, Wechsel am Taktende) |
| PLAY / RESTART | Start/Stopp / von Schritt 1 |
| Tempo-Regler / Swing-Regler | 40–250 BPM / Swing 0–50 % (im Sequenzer-Modus kein CC 29/30) |
| MIDI-Clock vom Host | F8/FA/FB/FC haben Vorrang („EXT“), 250 ms ohne Clock → eigener Takt |

Im Sequenzer-Modus gehen Pads und Tasten nicht als MIDI raus (K1–K8 und Volume schon); beim Umschalten kommt für
Noten 36–51 ein Note-aus. LEDs: Pads zeigen die Schritte der Spur (laufender Schritt hell), Group A–H das Pattern.
Displays: links Pattern, Spur/Note, Tempo/Swing, PLAY/STOP und Schritt; rechts die 16 Schritte mit Laufmarke.
