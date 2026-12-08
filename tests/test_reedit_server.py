"""Tests für tools/reedit/reedit.py (Server des MK1-Editors): Prüfen, SysEx, Lesen, Schutz gegen fremde Seiten.
Läuft ohne Gerät: python3 -m unittest tests.test_reedit_server"""
import json
import os
import sys
import threading
import unittest
import urllib.error
import urllib.request

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, '..', 'tools', 'reedit'))
import mk1cfg as C  # noqa: E402
import reedit as R  # noqa: E402


class Funktionen(unittest.TestCase):
    def test_pruefen(self):
        j = R.pruefen(C.default_mapping())
        self.assertTrue(j["ok"])
        self.assertEqual(len(j["tabelle"]), 320)
        self.assertEqual(len(j["sysex"]), 5)
        self.assertTrue(all(len(m) == 71 and m[4] == 1 for m in j["sysex"]))
        self.assertEqual(j["doppelte"], [])

    def test_aus_bytes(self):
        b = C.to_bytes(C.default_mapping())
        self.assertEqual(R.aus_bytes({"tabelle": b.hex()})["belegung"]["pads"]["pad1"]["nummer"], 36)
        leer = R.aus_bytes({"tabelle": "FF" * 160})
        self.assertFalse(leer["ok"]); self.assertTrue(leer["leer"])
        alt = bytes.fromhex("89 83 88 82 e0 a3 a9 83") + bytes(152)          # Reste der NI-Firmware hinter v6
        self.assertTrue(R.aus_bytes({"tabelle": alt.hex()})["leer"])
        kaputt = bytearray(b); kaputt[30] ^= 4
        self.assertFalse(R.aus_bytes({"tabelle": kaputt.hex()})["leer"])
        self.assertFalse(R.aus_bytes({"tabelle": "zz"})["ok"])

    def test_vorlagen_gueltig(self):
        v = R.vorlagen()
        self.assertGreaterEqual(len(v), 4)
        self.assertFalse([x for x in v if "fehler" in x])


class Http(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = R.ThreadingHTTPServer(("127.0.0.1", 0), R.Handler)
        cls.url = "http://127.0.0.1:%d" % cls.srv.server_address[1]
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def post(self, pfad, d, kopf=True):
        h = {"Content-Type": "application/json"}
        if kopf:
            h["X-ReEdit"] = "1"
        req = urllib.request.Request(self.url + pfad, json.dumps(d).encode(), h)
        try:
            with urllib.request.urlopen(req, timeout=5) as r:
                return r.status, json.loads(r.read())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read())

    def test_seite_und_api(self):
        with urllib.request.urlopen(self.url + "/", timeout=5) as r:
            self.assertIn(b"Re:Edit", r.read())
        with urllib.request.urlopen(self.url + "/api/default", timeout=5) as r:
            self.assertEqual(json.loads(r.read())["format"], "mk1-reedit")

    def test_post_nur_eigene_seite(self):
        self.assertEqual(self.post("/api/pruefen", C.default_mapping(), kopf=False)[0], 403)
        code, j = self.post("/api/pruefen", C.default_mapping())
        self.assertEqual(code, 200); self.assertTrue(j["ok"])

    def test_fehler_als_text(self):
        m = C.default_mapping(); m["pads"]["pad1"]["kanal"] = 17
        code, j = self.post("/api/pruefen", m)
        self.assertEqual(code, 200); self.assertFalse(j["ok"]); self.assertIn("kanal", j["fehler"])

    def test_kein_pfad_ausserhalb(self):
        for p in ("/../reedit.py", "/%2e%2e/reedit.py"):
            try:
                with urllib.request.urlopen(self.url + p, timeout=5) as r:
                    self.assertNotIn(b"ThreadingHTTPServer", r.read())
            except urllib.error.HTTPError as e:
                self.assertEqual(e.code, 404)


if __name__ == '__main__':
    unittest.main()
