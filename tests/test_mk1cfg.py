"""Tests für tools/reedit/mk1cfg.py (Belegungsformat der MK1-Firmware ab v7). Läuft ohne Gerät: python3 -m unittest tests.test_mk1cfg"""
import glob
import json
import os
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, '..', 'tools', 'reedit'))
import mk1cfg as C  # noqa: E402


class Format(unittest.TestCase):
    def test_standard_bytes(self):
        b = C.to_bytes(C.default_mapping())
        self.assertEqual(len(b), 160)
        self.assertEqual(b[:8], bytes([0x4D, 1, 0, 100, 63, 0, 63, 3]))
        self.assertEqual(sum(b) & 0xFF, 0)
        self.assertEqual(b[C.C_EL:C.C_EL + 4], bytes([0x11, 0, 0x11, 1]))          # MUTE, SOLO: Kanal 2 Note 0/1
        self.assertEqual(b[C.C_EL + 16:C.C_EL + 18], bytes([0x11, 8]))             # Bit 8 (keine Taste) wie Firmware
        self.assertEqual(b[C.C_EL + 84:C.C_EL + 86], bytes([0x01, 36]))            # Pad 1: Kanal 1 Note 36
        self.assertEqual(b[C.C_KNOB:C.C_KNOB + 2], bytes([0x01, 20]))              # K1: relativ CC 20
        self.assertEqual(b[C.C_KNOB + 20:C.C_KNOB + 22], bytes([0x01, 30]))        # Swing: CC 30
        self.assertEqual(b[146:159], bytes(13))

    def test_hin_und_zurueck(self):
        m = C.default_mapping()
        m["tasten"]["play"] = {"typ": "cc", "kanal": 16, "nummer": 127, "umschalter": True}
        m["pads"]["pad16"] = {"typ": "pc", "kanal": 10, "nummer": 5, "umschalter": False}
        m["regler"]["swing"] = {"art": "absolut", "kanal": 7, "cc": 74}
        m["regler"]["k3"] = {"art": "relativ2", "kanal": 1, "cc": 3}
        m["velocity_fest"], m["led_ruhe"], m["roh_led_kanal"] = 100, 8, 0
        b = C.to_bytes(m)
        self.assertEqual(b[C.C_EL + 2 * 41:C.C_EL + 2 * 41 + 2], bytes([0xF6, 127]))
        n = C.from_bytes(b)
        for k in ("tasten", "pads", "regler", "velocity_fest", "led_ruhe", "roh_led_kanal"):
            self.assertEqual(n[k], m[k], k)
        self.assertEqual(C.to_bytes(n), b)

    def test_pruefsumme_und_kennung(self):
        b = bytearray(C.to_bytes(C.default_mapping()))
        self.assertIsNone(C.pruefen(bytes(b)))
        b[20] ^= 1
        self.assertIn('Prüfsumme', C.pruefen(bytes(b)))
        with self.assertRaises(C.BelegungsFehler):
            C.from_bytes(bytes(b))
        self.assertIn('Kennung', C.pruefen(b'\xff' * 160))

    def test_fehler(self):
        for aendern in (lambda m: m["tasten"]["mute"].update(kanal=17),
                        lambda m: m["pads"]["pad1"].update(nummer=128),
                        lambda m: m["pads"]["pad1"].update(typ="sysex"),
                        lambda m: m["regler"]["k1"].update(art="schnell"),
                        lambda m: m["tasten"].update(gibtsnicht={"typ": "note"}),
                        lambda m: m.update(led_an=64),
                        lambda m: m["tasten"]["mute"].update(umschalter=1)):
            m = C.default_mapping()
            aendern(m)
            with self.assertRaises(C.BelegungsFehler):
                C.to_bytes(m)

    def test_fehlende_teile_standard(self):
        self.assertEqual(C.to_bytes({"name": "leer"}), C.to_bytes(C.default_mapping()))

    def test_elemente_vollstaendig(self):
        self.assertEqual(len(C.TASTEN), 41)                    # 41 Tasten (Bit 0..41 ohne 8)
        self.assertNotIn(8, C.TASTEN)
        self.assertEqual(len(set(k for k, _ in C.TASTEN.values())), 41)
        self.assertEqual(len(C.TAST_LED), 42)
        self.assertEqual(C.TAST_LED[23], 39)                   # Group A
        self.assertEqual(C.TAST_LED[40], 56)                   # NOTE REPEAT

    def test_doppelte(self):
        m = C.default_mapping()
        self.assertEqual(C.doppelte(m), [])
        m["pads"]["pad2"]["nummer"] = 36
        self.assertEqual(C.doppelte(m), [["pad1", "pad2"]])

    def test_sysex(self):
        b = C.to_bytes(C.default_mapping())
        for s in range(5):
            msg = C.sysex_schreiben(b, s)
            self.assertEqual(len(msg), 71)
            self.assertTrue(all(x < 0x80 for x in msg[1:-1]))
            antwort = list(msg); antwort[4] = 2
            self.assertEqual(C.sysex_antwort(antwort), (s, b[s * 32:(s + 1) * 32]))
        self.assertEqual(C.sysex_lesen(3), [0xF0, 0x7D, 0x4D, 0x31, 2, 3, 0xF7])
        self.assertIsNone(C.sysex_antwort([0xF0, 0x7D, 0x4D, 0x31, 2, 5] + [0] * 64 + [0xF7]))

    def test_vorlagen(self):
        pfade = glob.glob(os.path.join(HIER, '..', 'tools', 'reedit', 'vorlagen', '*.json'))
        self.assertGreaterEqual(len(pfade), 3)
        for p in pfade:
            with open(p, encoding='utf-8') as f:
                v = json.load(f)
            C.to_bytes(v["belegung"])
            self.assertTrue(v.get("name") and v.get("name_en"), p)


if __name__ == '__main__':
    unittest.main()
