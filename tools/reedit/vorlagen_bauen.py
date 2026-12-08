#!/usr/bin/env python3
"""Erzeugt die mitgelieferten Vorlagen in tools/reedit/vorlagen/ aus mk1cfg (so sind sie immer gueltig).

Aufruf (WSL oder Windows-Python): python3 tools/reedit/vorlagen_bauen.py
"""
import json
import os

import mk1cfg as C

HIER = os.path.dirname(os.path.abspath(__file__))
ZIEL = os.path.join(HIER, "vorlagen")


def vorlage(datei, name, name_en, text, text_en, m):
    m["name"], m["name_en"], m["beschreibung"], m["beschreibung_en"] = name, name_en, text, text_en
    m = C.normalisieren(m)
    C.to_bytes(m)                                    # wirft, wenn etwas nicht passt
    v = {"name": name, "name_en": name_en, "beschreibung": text, "beschreibung_en": text_en, "belegung": m}
    with open(os.path.join(ZIEL, datei), "w", encoding="utf-8", newline="\n") as f:
        json.dump(v, f, ensure_ascii=False, indent=1)
        f.write("\n")
    print("  " + datei)


def main():
    os.makedirs(ZIEL, exist_ok=True)

    m = C.default_mapping()
    vorlage("01_standard.json", "Standard", "Standard",
            "Wie ab Werk: Pads Kanal 1 Note 36–51, Tasten Kanal 2 Note = Tastennummer, Regler relativ CC 20–30.",
            "Factory default: pads channel 1 notes 36–51, buttons channel 2 note = button number, knobs relative CC 20–30.", m)

    m = C.default_mapping()
    for r in m["regler"].values():
        r["art"] = "absolut"
    vorlage("02_regler_absolut.json", "Regler absolut", "Absolute knobs",
            "Wie Standard, aber die Regler senden 0–127 (für Apps, die keine relativen Regler kennen). Startwert 64.",
            "Like standard, but the knobs send 0–127 (for apps without relative knobs). Start value 64.", m)

    m = C.default_mapping()
    for p in m["pads"].values():
        p["kanal"] = 10
    gruppen = ["group_a", "group_b", "group_c", "group_d", "group_e", "group_f", "group_g", "group_h"]
    for i, g in enumerate(gruppen):
        m["tasten"][g] = {"typ": "pc", "kanal": 10, "nummer": i, "umschalter": False}
    m["velocity_fest"] = 0
    vorlage("03_drums_kanal10.json", "Drums auf Kanal 10", "Drums on channel 10",
            "Pads auf Kanal 10 (GM-Schlagzeug ab Note 36), Group A–H wählen Programm 0–7 auf Kanal 10.",
            "Pads on channel 10 (GM drums from note 36), Group A–H select program 0–7 on channel 10.", m)

    m = C.default_mapping()
    for b, (k, _) in sorted(C.TASTEN.items()):
        m["tasten"][k] = {"typ": "cc", "kanal": 2, "nummer": 64 + b, "umschalter": False}
    for k in ("mute", "solo", "autowrite", "snap", "note_repeat"):
        m["tasten"][k]["umschalter"] = True
    vorlage("04_tasten_als_cc.json", "Tasten als CC", "Buttons as CC",
            "Alle Tasten senden CC 64 + Tastennummer auf Kanal 2 (127/0) – gut zum MIDI-Lernen in Apps. "
            "MUTE, SOLO, SNAP, AUTOWRITE und NOTE REPEAT schalten um (an/aus).",
            "All buttons send CC 64 + button number on channel 2 (127/0) – handy for MIDI learn in apps. "
            "MUTE, SOLO, SNAP, AUTOWRITE and NOTE REPEAT toggle (on/off).", m)


if __name__ == "__main__":
    main()
