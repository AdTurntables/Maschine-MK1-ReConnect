"""Re:Edit MK1 - Belegungstabelle der eigenen Maschine-MK1-Firmware (ab v7): Format, Standardbelegung, JSON <-> Bytes,
Pruefung, SysEx-Nachrichten.

Die Tabelle (160 Byte) steht im Boot-EEPROM ab 0x1F60 (hinter der Firmware, die hoechstens 8032 Byte gross sein darf).
Die Firmware liest sie beim Start (firmware/main.c, cfg_laden); stimmen Kennung oder Pruefsumme nicht, gilt die
Standardbelegung - dieselbe wie default_mapping() hier (tests/simtest_v7.py vergleicht beides im Simulator).

  0   'M'          1  Version 1      2  feste Velocity (0 = Anschlag)   3  Empfindlichkeit: Druck fuer Velocity 127 / 32
  4   LED an (0..63)                 5  LED Ruhe (0..63)                6  Display-Licht (0..63)
  7   Kanal der Roh-LED-CCs (1..16, 0 = aus)
  8   58 Elemente je 2 Byte [Typ | Umschalter<<2 | (Kanal-1)<<4, Nummer]: 0..41 Tasten (Index = Tastenbit), 42..57 Pads 1..16
      Typ 0 aus, 1 Note, 2 CC, 3 Programmwechsel
  124 11 Regler je 2 Byte [Art | (Kanal-1)<<4, CC]: K1..K8, Volume, Tempo, Swing; Art 0 aus, 1 relativ (64 +/- n),
      2 absolut (0..127, die Firmware zaehlt mit), 3 relativ Zweierkomplement (1.. vor, 127.. zurueck)
  146..158 frei (0)   159 Pruefbyte: Summe aller 160 Byte = 0 (mod 256)

SysEx (Editor <-> Firmware, ueber dieselbe USB-MIDI-Verbindung): F0 7D 4D 31 <Befehl> <Seite> [64 Halbbytes] F7
  Befehl 1 = Seite (0..4 zu je 32 Byte) schreiben, 2 = lesen; die Firmware antwortet auf beide mit Befehl 2 und dem Inhalt,
  den sie danach aus dem EEPROM liest. 7D = Herstellerkennung fuer nicht-kommerzielle Nutzung, 4D 31 = "M1".
"""
import copy

CFG_ADR = 0x1F60
CFG_N = 160
SEITEN = 5
SEITE = 32
MAX_IMAGE = CFG_ADR            # Firmware-Image hoechstens so gross
MAGIC, VERSION = 0x4D, 1
C_VEL, C_EMPF, C_LED_AN, C_LED_AUS, C_DISP, C_ROH, C_EL, C_KNOB = 2, 3, 4, 5, 6, 7, 8, 124
N_TASTEN, N_PADS, N_REGLER = 42, 16, 11
SYSEX_KOPF = (0xF0, 0x7D, 0x4D, 0x31)

TYPEN = {"aus": 0, "note": 1, "cc": 2, "pc": 3}
TYP_NAMEN = {v: k for k, v in TYPEN.items()}
ARTEN = {"aus": 0, "relativ": 1, "absolut": 2, "relativ2": 3}
ART_NAMEN = {v: k for k, v in ARTEN.items()}

# Tastenbit -> (Schluessel, Anzeigename); Bit 8 ist keine Taste (am Geraet geprueft 05./06.12.2026, docs/MIDI_BELEGUNG.md)
TASTEN = {
    0: ("mute", "MUTE"), 1: ("solo", "SOLO"), 2: ("select", "SELECT"), 3: ("duplicate", "DUPLICATE"),
    4: ("navigate", "NAVIGATE"), 5: ("pad_mode", "PAD MODE"), 6: ("pattern", "PATTERN"), 7: ("scene", "SCENE"),
    9: ("rec", "REC"), 10: ("erase", "ERASE"), 11: ("shift", "SHIFT"), 12: ("grid", "GRID"),
    13: ("step_rechts", "STEP ▶"), 14: ("step_links", "◀ STEP"), 15: ("restart", "RESTART"),
    16: ("group_e", "Group E"), 17: ("group_f", "Group F"), 18: ("group_g", "Group G"), 19: ("group_h", "Group H"),
    20: ("group_d", "Group D"), 21: ("group_c", "Group C"), 22: ("group_b", "Group B"), 23: ("group_a", "Group A"),
    24: ("control", "CONTROL"), 25: ("browse", "BROWSE"), 26: ("pfeil_links", "◀ (oben)"), 27: ("snap", "SNAP"),
    28: ("autowrite", "AUTOWRITE"), 29: ("pfeil_rechts", "▶ (oben)"), 30: ("sampling", "SAMPLING"), 31: ("step", "STEP"),
    40: ("note_repeat", "NOTE REPEAT"), 41: ("play", "PLAY"),
}
for _b in range(32, 40):                                   # Tasten über den Displays: Bit 39 = links (1) ... 32 = rechts (8)
    TASTEN[_b] = ("display%d" % (40 - _b), "Display-Taste %d" % (40 - _b))
TASTE_BIT = {k: b for b, (k, _) in TASTEN.items()}
PADS = ["pad%d" % (i + 1) for i in range(N_PADS)]          # Pad 1 = unten links
REGLER = ["k1", "k2", "k3", "k4", "k5", "k6", "k7", "k8", "volume", "tempo", "swing"]
REGLER_NAMEN = ["K1", "K2", "K3", "K4", "K5", "K6", "K7", "K8", "Volume", "Tempo", "Swing"]

# LED je Tastenbit (firmware tast_led) und Pad (pad_led) - fuer die Lichtvorschau und Roh-LEDs
TAST_LED = [16, 17, 18, 19, 20, 21, 22, 23, None, 28, 25, 24, 26, 27, 30, 31,
            37, 36, 33, 32, 34, 35, 38, 39, 47, 45, 43, 41, 40, 42, 44, 46,
            48, 49, 50, 51, 52, 53, 54, 55, 56, 29]
PAD_LED = [3, 2, 1, 0, 7, 6, 5, 4, 11, 10, 9, 8, 15, 14, 13, 12]


def default_mapping():
    """Standardbelegung = was die Firmware ohne gueltige Tabelle tut (wie bis v6)."""
    return {
        "format": "mk1-reedit", "version": VERSION,
        "name": "Standard", "beschreibung": "Belegung ab Werk der Re:Connect-Firmware",
        "velocity_fest": 0, "empfindlichkeit": 100,
        "led_an": 63, "led_ruhe": 0, "display_licht": 63, "roh_led_kanal": 3,
        "tasten": {k: {"typ": "note", "kanal": 2, "nummer": b, "umschalter": False} for b, (k, _) in sorted(TASTEN.items())},
        "pads": {p: {"typ": "note", "kanal": 1, "nummer": 36 + i, "umschalter": False} for i, p in enumerate(PADS)},
        "regler": {r: {"art": "relativ", "kanal": 1, "cc": 20 + i} for i, r in enumerate(REGLER)},
    }


class BelegungsFehler(ValueError):
    pass


def _int(v, lo, hi, wo):
    if isinstance(v, bool) or not isinstance(v, int) or not lo <= v <= hi:
        raise BelegungsFehler("%s: %r liegt nicht in %d..%d" % (wo, v, lo, hi))
    return v


def _element(e, wo):
    if not isinstance(e, dict):
        raise BelegungsFehler("%s: Eintrag fehlt" % wo)
    typ = e.get("typ", "aus")
    if typ not in TYPEN:
        raise BelegungsFehler("%s: unbekannter Typ %r" % (wo, typ))
    kanal = _int(e.get("kanal", 1), 1, 16, wo + ".kanal")
    nummer = _int(e.get("nummer", 0), 0, 127, wo + ".nummer")
    um = e.get("umschalter", False)
    if not isinstance(um, bool):
        raise BelegungsFehler("%s.umschalter: ja/nein erwartet" % wo)
    return [TYPEN[typ] | (4 if um else 0) | ((kanal - 1) << 4), nummer]


def _regler(e, wo):
    if not isinstance(e, dict):
        raise BelegungsFehler("%s: Eintrag fehlt" % wo)
    art = e.get("art", "aus")
    if art not in ARTEN:
        raise BelegungsFehler("%s: unbekannte Art %r" % (wo, art))
    kanal = _int(e.get("kanal", 1), 1, 16, wo + ".kanal")
    cc = _int(e.get("cc", 0), 0, 127, wo + ".cc")
    return [ARTEN[art] | ((kanal - 1) << 4), cc]


def to_bytes(m):
    """Belegung (dict) -> 160 Byte mit Pruefbyte. Fehlende Elemente = Standard. Wirft BelegungsFehler."""
    std = default_mapping()
    b = bytearray(CFG_N)
    b[0], b[1] = MAGIC, VERSION
    b[C_VEL] = _int(m.get("velocity_fest", 0), 0, 127, "velocity_fest")
    b[C_EMPF] = _int(m.get("empfindlichkeit", 100), 1, 255, "empfindlichkeit")
    b[C_LED_AN] = _int(m.get("led_an", 63), 0, 63, "led_an")
    b[C_LED_AUS] = _int(m.get("led_ruhe", 0), 0, 63, "led_ruhe")
    b[C_DISP] = _int(m.get("display_licht", 63), 0, 63, "display_licht")
    b[C_ROH] = _int(m.get("roh_led_kanal", 3), 0, 16, "roh_led_kanal")
    tasten, pads, regler = m.get("tasten", {}), m.get("pads", {}), m.get("regler", {})
    for k in list(tasten) + list(pads) + list(regler):
        if k not in TASTE_BIT and k not in PADS and k not in REGLER:
            raise BelegungsFehler("unbekanntes Element %r" % k)
    for bit in range(N_TASTEN):
        if bit in TASTEN:
            k = TASTEN[bit][0]
            e = _element(tasten.get(k, std["tasten"][k]), "tasten." + k)
        else:
            e = [0x11, bit]                                  # Bit 8: keine Taste, wie die Firmware-Standardbelegung
        b[C_EL + 2 * bit:C_EL + 2 * bit + 2] = bytes(e)
    for i, p in enumerate(PADS):
        b[C_EL + 2 * (N_TASTEN + i):C_EL + 2 * (N_TASTEN + i) + 2] = bytes(_element(pads.get(p, std["pads"][p]), "pads." + p))
    for i, r in enumerate(REGLER):
        b[C_KNOB + 2 * i:C_KNOB + 2 * i + 2] = bytes(_regler(regler.get(r, std["regler"][r]), "regler." + r))
    b[CFG_N - 1] = (-sum(b[:CFG_N - 1])) & 0xFF
    return bytes(b)


def pruefen(b):
    """None, wenn b eine gueltige Tabelle ist, sonst der Grund (Text)."""
    if len(b) != CFG_N:
        return "Länge %d statt %d" % (len(b), CFG_N)
    if b[0] != MAGIC or b[1] != VERSION:
        return "keine Re:Edit-Belegung (Kennung %02X %02X)" % (b[0], b[1])
    if sum(b) & 0xFF:
        return "Prüfsumme falsch"
    return None


def from_bytes(b):
    """160 Byte -> Belegung (dict). Wirft BelegungsFehler, wenn die Tabelle ungueltig ist."""
    grund = pruefen(b)
    if grund:
        raise BelegungsFehler(grund)
    m = default_mapping()
    m.update(name="Aus der MK1 gelesen", beschreibung="")
    m["velocity_fest"], m["empfindlichkeit"] = b[C_VEL], b[C_EMPF]
    m["led_an"], m["led_ruhe"], m["display_licht"], m["roh_led_kanal"] = b[C_LED_AN], b[C_LED_AUS], b[C_DISP], b[C_ROH]

    def el(i):
        t, n = b[C_EL + 2 * i], b[C_EL + 2 * i + 1]
        return {"typ": TYP_NAMEN[t & 3], "kanal": (t >> 4) + 1, "nummer": n & 0x7F, "umschalter": bool(t & 4)}
    for bit, (k, _) in TASTEN.items():
        m["tasten"][k] = el(bit)
    for i, p in enumerate(PADS):
        m["pads"][p] = el(N_TASTEN + i)
    for i, r in enumerate(REGLER):
        t, n = b[C_KNOB + 2 * i], b[C_KNOB + 2 * i + 1]
        m["regler"][r] = {"art": ART_NAMEN[t & 3], "kanal": (t >> 4) + 1, "cc": n & 0x7F}
    return m


def normalisieren(m):
    """Belegung pruefen und vollstaendig machen (fehlende Teile = Standard). Gibt eine neue Belegung zurueck."""
    neu = from_bytes(to_bytes(m))
    neu["name"] = str(m.get("name", "") or "")[:60]
    neu["beschreibung"] = str(m.get("beschreibung", "") or "")[:400]
    for k in ("name_en", "beschreibung_en"):
        if m.get(k):
            neu[k] = str(m[k])[:400]
    return neu


def doppelte(m):
    """Elemente mit gleicher Nachricht (Typ, Kanal, Nummer) -> Liste von Listen der Schluessel."""
    m = normalisieren(m)
    seen = {}
    for gruppe in ("tasten", "pads"):
        for k, e in m[gruppe].items():
            if e["typ"] != "aus":
                seen.setdefault((e["typ"], e["kanal"], e["nummer"]), []).append(k)
    for k, e in m["regler"].items():
        if e["art"] != "aus":
            seen.setdefault(("cc", e["kanal"], e["cc"]), []).append(k)
    return [v for v in seen.values() if len(v) > 1]


def sysex_schreiben(b, seite):
    """SysEx zum Schreiben der Seite (0..4) der Tabelle b."""
    d = b[seite * SEITE:(seite + 1) * SEITE]
    return list(SYSEX_KOPF) + [1, seite] + [x for v in d for x in (v >> 4, v & 15)] + [0xF7]


def sysex_lesen(seite):
    return list(SYSEX_KOPF) + [2, seite, 0xF7]


def sysex_antwort(msg):
    """Antwort der Firmware -> (seite, 32 Byte) oder None."""
    msg = list(msg)
    if len(msg) != 71 or tuple(msg[:4]) != SYSEX_KOPF or msg[4] != 2 or msg[5] >= SEITEN or msg[70] != 0xF7:
        return None
    n = msg[6:70]
    return msg[5], bytes((n[2 * i] << 4) | (n[2 * i + 1] & 15) for i in range(SEITE))


def kopie(m):
    return copy.deepcopy(m)
