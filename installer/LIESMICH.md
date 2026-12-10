# Maschine MK1 - Re:Connect – Installer (Firmware + Editor)

Ein Programm pro System, wie bei Re:Connect F1: Es spielt die eigene Firmware (Firmware 7,
`firmware/build/mk1_midi.iic`, SHA-256 `26d0c16d…`) ins EEPROM der Maschine MK1 und richtet den Editor Re:Edit MK1
mit ein. Stand 1.0 Beta 1: gebaut und ohne Gerät geprüft, **an einer MK1 noch nicht getestet**.

| Ergebnis | Inhalt |
|---|---|
| `release/Maschine-MK1-ReConnect-<Version>-Windows.exe` | Installer (≈ 22,5 MB) mit `ReEditMK1.exe` darin |
| `release/Maschine-MK1-ReConnect-<Version>-Mac.dmg` | „Maschine MK1 - Re-Connect Installer.app“ (Apple Silicon + Intel) mit „Re-Edit MK1.app“ darin |
| `release/Maschine-MK1-ReConnect-<Version>-Mac.zip` | gleicher Inhalt wie die DMG (entsteht auch unter Windows), nicht im Release |

## Bauen

```
installer\build_windows.ps1                 Windows (python -m pip install pyinstaller pillow)
python3 installer/make_mac_app.py           Mac-App + ZIP, läuft auch unter Windows (--dirs: dist_mac/*.app)
sh installer/build_mac_dmg.sh               DMG, nur auf macOS
python installer/make_release.py            SHA256SUMS.txt über alles in release/
```

GitHub Actions baut beides (`.github/workflows/release.yml`); ein Tag `v*` legt einen Release-Entwurf an.
Die Mac-Bausteine (python-build-standalone 3.12, pyusb, libusb-package, importlib_resources) werden mit festen
SHA-256-Summen nach `installer/mac_vendor/` geladen (`--vendor-from ORDNER`: stattdessen kopieren).

Beide Bauten prüfen jede mitgegebene Datei und das fertige Programm gegen NIs Firmware (`ni_guard` in
`build_programs.py`: keine Dateien aus `original/`, `reference/`, `work/`, keine `*.bin`/`*.mk1backup`; liegen lokal
NI-Abbilder in `original/` bzw. `reference/`, zusätzlich kein SHA-256 und keine 48-Byte-Stücke daraus).

## Ablauf im Installer

Sprache → Willkommen → Hinweis (Haken) → **MK1 prüfen** (EEPROM 2× lesen, Backup nach `Dokumente/ReConnect-MK1-Backup`,
Erkennen: NI-Firmware / ältere eigene / schon Firmware 7 / abgebrochen / unbekannt) → **Installieren** (Rückfrage, dann
Seite 0 auf FF, geänderte Seiten, Seite 0 zuletzt, Rücklesen; bei Abweichung automatisch Backup zurück; Belegungsbereich
0x1F60–0x1FFF bleibt) → Fertig (Re:Edit MK1 öffnen). „Backup zurückspielen …“ nimmt nur Backups derselben MK1
(Seriennummer). Unbekannter Inhalt wird nie überschrieben.

Kommandozeile: `--cli [check|backup|install|restore DATEI|reedit]`, `--lang de|en`, `--backup-dir`, `--reedit-dir`,
`--no-intro`.

## Zugriff auf die MK1

| System | Weg |
|---|---|
| Windows | **NIs Treiber „Maschine Controller“ (gbxusb) nötig.** Er lädt beim Einstecken FW 17 in den RAM. Der Installer schickt per `DeviceIoControl(0x80892018)` EP1-Befehle an FW 17: I²C schreiben `[00][A2][Len≤61][NoStop][Daten]`, lesen `[00][A3][n][0]`. Ohne Treiber: klare Meldung, nichts passiert. **Geht nur für eine MK1 mit NIs Firmware** (Erstinstallation): mit Maschine MK1 - Re:Connect bricht gbxusb in `prepareHardware` ab (Code 10, 0xC000000D; er verlangt genau ein Interface mit EP 0x81/0x01), FW 17 wird nie geladen. Update/Rückweg einer MK1 mit Maschine MK1 - Re:Connect also nur am Mac. Re:Edit MK1 braucht die MK1 **ohne** NI-Treiber. |
| macOS | libusb, kein Treiber. Läuft schon Maschine MK1 - Re:Connect (bcdDevice 0x0010): Vendor-Requests 0x58/0x59/0x5C. Sonst wird Firmware 7 per A0 in den RAM geladen (mit der Seriennummer aus dem Gerät) und danach geschrieben. **Experimentell.** |

Grenze: Bricht das Schreiben ab, meldet sich die MK1 als 04B4:8613 (FX2 ohne Firmware) – retten geht am Mac
(„Backup zurückspielen“: A0-Laden, dann schreiben) oder unter Linux mit `tools/mk1eeprom.py retten`.

## Dateien

| Datei | Inhalt |
|---|---|
| `mk1_installer.py` | Logik + Kommandozeile, Texte DE/EN |
| `mk1_gui.py` | Fenster (tkinter), 6 Seiten, kleine MK1 als Intro |
| `reedit_install.py` | Re:Edit MK1 einrichten: Windows `%LOCALAPPDATA%\Programs\Maschine MK1 - Re-Connect` + Startmenü/Desktop + Eintrag unter Apps; Mac `/Applications` |
| `run_installer.py` | Starter im fertigen Programm (lädt alles andere von `<RES>`) |
| `build_programs.py`, `build_windows.ps1` | Bau Windows |
| `make_mac_app.py`, `build_mac_dmg.sh` | Bau Mac |
| `make_release.py`, `release_notes_*.md` | Release-Dateien, Prüfsummen, Text für GitHub |
| `THIRD_PARTY_NOTICES.txt`, `licenses/` | Fremde Bestandteile (Python, Tcl/Tk, pyusb, libusb, Inter, PyInstaller) |
| `../tools/mk1io/` | Zugriff: `winio.py` (gbxusb), `fw17.py` (I²C über FW 17), `usbio.py` (libusb), `transport.py` |
| `../tests/test_installer.py` | Tests mit simulierter MK1 (FW 17 und eigene Firmware), ohne NI-Daten |

## Geprüft (ohne Gerät)

- Tests grün (`python -I -m unittest discover -s tests`), Syntax gegen Python 3.12.
- Windows-EXE: `--cli check` meldet sauber, was am PC los ist (z. B. „MK1 hat schon Maschine MK1 - Re:Connect“, „NI-Treiber
  fehlt“), `--cli reedit` richtet Re:Edit MK1 ein, `ReEditMK1.exe` liefert die Oberfläche.
- Oberfläche mit simulierter MK1 alle Seiten durchlaufen (Prüfen → Backup → Schreiben → Rücklesen → Re:Edit eingerichtet).
- Mac-ZIP: Aufbau geprüft (Starter, plist, Python arm64/x86_64, libusb nur im Installer, tkinter nur im Installer);
  App-Start, DMG und Re-Edit MK1 in `/Applications` prüft GitHub Actions auf macOS.
- Am Gerät: NIs Treiber übernimmt eine MK1 mit Maschine MK1 - Re:Connect, startet aber nicht (Code 10) – der Installer meldet
  diesen Fall und schickt keine Befehle an fremde Treiber.

Offen: Test an einer MK1 mit NIs Firmware – Windows mit NI-Treiber (zuerst nur „Prüfen“), Mac ganz.
