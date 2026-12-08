# Maschine MK1 – Hardware-Landkarte aus FW 17 (Cypress FX2LP)

Quelle: NI-Firmware FW 17 aus den Treiberpaketen, disassembliert (`work/mk1_fw17.asm`). Adressen = Code-Adressen in FW 17.
„belegt“ = direkt im Code gelesen; „vermutet“ = Schluss daraus, am Gerät zu prüfen.

## Chip und Speicher
- Cypress **FX2LP CY7C68013A** (belegt: XDATA-Variablen bei 0x3800–0x39FF → 16 KB RAM; FX2-Register E600–E7FF).
- Firmware läuft komplett im RAM 0x0000–0x3FFF (Code + Daten gemeinsam). Code endet bei 0x13D0.
- Belegt in FW 17: 0x3800–0x38C7 MIDI-Empfangsring (200 B), 0x38C9–0x38CB Ringzeiger/Sendeflag, 0x38CC–0x38E8 Daten vom Zweit-Chip,
  0x38E9–0x38EE alte Tastenwerte, 0x38EF–0x38F6 I²C-Sendepuffer, 0x38F7–0x39F5 LED-Puffer der Startanimation.

## Ports (Richtung aus `00D2`: OEA=0x88, OEC=OED=OEE=0xFF)
| Pin | Funktion | Beleg |
|---|---|---|
| PA1 | INT1# – Zweit-Chip hat neue Daten | PORTACFG.1 gesetzt (`0EB2`), ISR `0EA6` setzt Flag |
| PA3 | Ausgang, Zweck offen | OEA |
| PA7 | Display-Reset (low → high beim Start) | `11E1` |
| Port C (8 Bit) | Display-Datenbus | `1182` |
| Port B/D | FIFO-Datenbus FD[15:0] (Pads, 16 Bit) | IFCONFIG=0xCB, EP4FIFOCFG WORDWIDE |
| IOE.0 | LED-SPI Chip-Select (aktiv hoch) | `0E0F` |
| IOE.1 | LED-SPI Takt (Daten bei steigender Flanke) | `0DA6` |
| IOE.2 | LED-SPI Daten (MSB zuerst) | `0DA6` |
| IOE.3 | beim Start auf 1 (Display-Versorgung/Licht?) | `11E1` → `0DA2` |
| IOE.4 | Display A0 (Befehl/Daten), aus Flag-Bit 0 | `1182` |
| IOE.5 | Display-Schreibimpuls (low→high) | `1182` |
| IOE.6 | beim Start auf 1 | `11E1` → `0D7A` |
| IOE.7 | Display-Auswahl, aus Flag-Bit 1 (0 → IOE.7=1) | `1182` |
| UART0 (RXD0/TXD0) | DIN-MIDI In/Out, 31250 Bd über Timer 2 (RCAP2=0xFFD0) | `0BC7` |
| SCL/SDA | I²C: Boot-EEPROM (vermutet 0x51) + Zweit-Chip 0x23 | `0A4E`…`0BBD` |

## USB-Deskriptoren (Klartext ab 0x0120)
- Gerät: USB 2.0, Klasse FF/FF/FF, EP0 64, VID 17CC, PID 0808, **bcdDevice 0x0011**, Strings 1/2/5 (Hersteller/Produkt/Serie).
- Konfiguration HS (0x013C) und FS (0x0182): 1 Interface, Bus-Power, **400 mA**.
  - Alt 0: EP01 OUT, EP81 IN (Bulk).
  - Alt 1: EP01 OUT, EP81 IN, **EP84 IN** (Pads), **EP08 OUT** (Displays).
- Strings: „Native Instruments“, „Maschine Controller“, „Highspeed“, „Fullspeed“, Seriennummer `SN-XXXXXXXXXXXXX`
  (Platzhalter, wird vom Treiber vor dem Upload durch die echte Seriennummer ersetzt).
- Endpunkt-Konfiguration (`06F2`, `1048`, `11E1`): EP1 IN/OUT Bulk 64; EP4 IN Bulk 512 doppelt; EP8 OUT Bulk 512 doppelt;
  **EP2 und EP6 abgeschaltet** (frei für MIDI-Endpunkte).

## EP1-Befehle (Verteiler `0757`, Sprungtabelle 0x07B7, Antwort beginnt mit dem Befehlsbyte)
| Byte | Bedeutung (caiaq-Name) | FW-17-Verhalten |
|---|---|---|
| 0x00 | I²C-Durchreiche | `[00][Adr][Len≤61][NoStop][Daten]`; Adr-Bit0=1 → lesen (`0AE4`), sonst schreiben (`0A95`). Antwort `[00][Status][Daten…]` |
| 0x01 | GET_DEVICE_INFO | `[01] 11 00 [Zweit-Chip-Version] 0B 00 3C 3C 00 00 00 00 01 01 02` (FW 17, 11 ERP, 60 Ein/60 Aus, 1 MIDI ein/aus) |
| 0x02 | READ_ERP | `[02]` + 22 Byte Encoder-Rohdaten |
| 0x04 | READ_IO | `[04]` + 6 Byte Tasten |
| 0x06 | MIDI_READ | `[06][Port 0][Len]` + Bytes aus dem DIN-Empfangsring |
| 0x07 | MIDI_WRITE | `[07][Port][Len][Bytes]` → UART |
| 0x08 | LCD | nur Quittung (Displays laufen über EP8) |
| 0x0B | AUTO_MSG | `[0B][digital][analog][erp]` – Auto-Meldungen Tasten/Encoder an EP1 IN; ERP-Rate geht als `[10 nn]` an den Zweit-Chip |
| 0x0C | DIMM_LEDS | `[0C][Bank][30 Werte]` → LED Index Bank+i (Bank 0 bzw. 0x1E) |
Linux-caiaq schickt beim Start `01` und `0B 01 0A 05`.

## Zweit-Chip an I²C 0x23 (belegt: `0E76`, `0EC7`, `0FC8`)
- Init: Schreiben `13 01 06 FF F2` an 0x46.
- Bei INT1: Lesen von 29 Byte (0x47) nach 0x38CC:
  - Byte 0–21: 11 Encoder als Rohwertpaare (ERP, zwei Schleifer je Encoder; Umrechnung im Host, Linux `decode_erp`),
    Zuordnung laut Linux: Paar (21,20)=Knopf 1 X … Volume (17,16), Tempo (11,10), Swing (5,4).
  - Byte 22–27: Tasten (48 Bit, 42 belegt; Bit 7 von Byte 27 meldet zusätzlich „Encoder geändert“).
  - Byte 28: Version des Zweit-Chips (geht in GET_DEVICE_INFO).
- Welcher Chip das ist (Mikrocontroller?), ist offen.

## Pads (belegt: Slave-FIFO-Konfiguration `1048`)
- IFCONFIG=0xCB (interner 48-MHz-Takt, asynchron, Slave-FIFO), EP4FIFOCFG=0x0D (AUTOIN, ZEROLENIN, 16 Bit), AUTOINLEN=64,
  FIFOPINPOLAR=0x3C, PINFLAGSAB=0xBD (FLAGA = EP4 voll, FLAGB = EP8 leer).
- Ein externer Baustein schreibt 16-Bit-Worte in den EP4-FIFO; die CPU sieht die Daten in FW 17 nie.
- Wortformat laut Linux-caiaq: obere 4 Bit = Pad-Nummer, untere 12 Bit = Druck. 64-Byte-Paket = 32 Worte (vermutlich 2 Durchläufe à 16 Pads).
- Für MIDI muss die eigene Firmware EP4 auf **manuelles IN** stellen (AUTOIN aus), die Pakete im Puffer lesen und verwerfen (INPKTEND mit SKIP).

## LEDs (belegt: `0E0F`, `0E2F`, `0E5F`)
- 58 LEDs, Index 0–57 (Linux-caiaq: Pads 0–15, Gruppe A–H, Transport usw.; Index 59 = Display-Licht in Bank 0x1E).
- Ein Wert je LED, vermutlich 0–63 Helligkeit. Übertragung: CS hoch, `[Index]`, `[Wert]`, CS tief.

## Displays (belegt: `1246`, `1182`, `11E1`)
- EP8-OUT-Paket: Byte 0 = Flags (Bit 0 → A0, Bit 1 → Display-Wahl), Byte 1/2 = Zähler, ab Byte 3 Daten.
- Daten gehen Byte für Byte auf Port C mit Schreibimpuls IOE.5. Controller-Typ der Displays offen (8080-Bus, 128×64).

## Sonstiges
- Unerwartete USB-Interrupts springen nach `099B` → trennt USB (DISCON) und hängt in einer Warteschleife.
- `0274`: Renumerierung (DISCON, 1,5 s warten, RENUM=1, DISCON=0).
- Startanimation: `10C1` mit Tabellen 0x12B0 (LED-Index, 0xF0 = keine) und 0x1340 (Startzeit), bis Flag 0x46 gesetzt.
