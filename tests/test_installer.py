"""Tests fuer installer/mk1_installer.py und tools/mk1io ohne Geraet und ohne NI-Dateien.

Simuliert wird ein 24xx64 hinter NIs FW 17 (I2C-Durchreiche ueber den NI-Treiber, Windows-Weg) und hinter der eigenen
Firmware (Vendor-Requests, Mac-Weg, SimEEPROM aus test_mk1eeprom). Das "NI-Image" ist ein selbst gebautes C2-Image
mit einem Device-Deskriptor wie bei FW 13 (Klasse FF, bcdDevice 0x000D) - kein NI-Code.

Aufruf: python -I -m unittest tests.test_installer   (im Projektordner; braucht firmware/build/mk1_midi.iic)
"""
import os
import shutil
import struct
import sys
import tempfile
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HIER)
for p in (os.path.join(ROOT, "tools"), os.path.join(ROOT, "installer"), HIER):
    if p not in sys.path:
        sys.path.insert(0, p)

import mk1eeprom  # noqa: E402
import mk1_installer as zi  # noqa: E402
from mk1io import fw17, transport  # noqa: E402
from test_mk1eeprom import SimEEPROM  # noqa: E402

SERIE = "SN-test1234     "


def ni_image(serie=SERIE, bcd=0x000D, rest=0xFF):
    """C2-Image wie NIs FW 13 aufgebaut (Deskriptor Klasse FF), aber ohne NI-Code; auf 8 KB aufgefuellt."""
    desk = bytes([18, 1, 0, 2, 0xFF, 0xFF, 0xFF, 64, 0xCC, 0x17, 0x08, 0x08, bcd & 0xFF, bcd >> 8, 1, 2, 3, 1])
    sdesk = bytes([2 + 32, 3]) + serie.encode("utf-16-le")
    code = bytes((i * 37 + 11) & 0xFF for i in range(700))
    recs = b""
    for adr, data in ((0x0000, code[:500]), (0x0500, desk + sdesk + code[500:])):
        recs += struct.pack(">HH", len(data), adr) + data
    img = b"\xC2" + b"\x00" * 6 + b"\x40" + recs + b"\x80\x01\xE6\x00\x00"
    return img + bytes([rest]) * (mk1eeprom.GROESSE - len(img))


class SimFw17:
    """24xx64 an I2C 0x51 hinter NIs FW 17: send([00][Adr][Len][NoStop][Daten]) -> [00][Status][Daten]."""

    def __init__(self, inhalt, kaputt=None):
        self.m = bytearray(inhalt)
        self.ptr = 0
        self.kaputt = dict(kaputt or {})                # Seitenadresse -> Anzahl fehlerhafter Schreibvorgaenge
        self.writes = 0

    def send(self, msg):
        msg = bytes(msg)
        if msg[0] == 1:
            return bytes([1, 0x11, 0x00, 2, 0x0B]) + bytes(59)
        assert msg[0] == 0
        adr, n = msg[1], msg[2]
        if adr >> 1 != 0x51:
            return bytes([0, 1])
        if adr & 1:
            data = bytes(self.m[(self.ptr + i) % len(self.m)] for i in range(n))
            self.ptr = (self.ptr + n) % len(self.m)
            return bytes([0, 0]) + data
        data = msg[4:4 + n]
        assert len(data) == n
        if n >= 2:
            self.ptr = (data[0] << 8 | data[1]) % len(self.m)
        payload = data[2:]
        if payload:
            seite = self.ptr // 32 * 32
            self.writes += 1
            bad = self.kaputt.get(seite, 0)
            for i, b in enumerate(payload):           # Seitenpuffer: innerhalb der Seite umlaufend
                a = seite + (self.ptr - seite + i) % 32
                self.m[a] = b ^ (0x01 if bad else 0)
            if bad:
                self.kaputt[seite] = bad - 1
        return bytes([0, 0])


def opener_fw17(sim):
    return lambda: transport.Verbindung(fw17.Fw17Mk1(sim.send, sleep=lambda s: None), "Simulation FW 17")


def opener_vendor(sim):
    return lambda: transport.Verbindung(mk1eeprom.Mk1(sim), "Simulation eigene Firmware")


def ja(prompt, key=None):
    return {"disclaimer": zi.DISCLAIMER_WORD, "confirm": zi.t("yes_word")}.get(key, "")


ja.keyed = True


class InstallerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        zi.LANG = 0
        self._stdout = sys.stdout
        sys.stdout = open(os.devnull, "w", encoding="utf-8")

    def tearDown(self):
        sys.stdout.close()
        sys.stdout = self._stdout
        shutil.rmtree(self.tmp, ignore_errors=True)

    def inst(self, opener, ask=ja):
        return zi.Installer(opener=opener, backup_dir=self.tmp, ask=ask, sleep=lambda s: None)

    def test_firmware_geprueft(self):
        fw = zi.load_firmware()
        self.assertEqual(zi.sha256(fw), zi.FIRMWARE_SHA)
        self.assertIn(mk1eeprom.PLATZHALTER.encode("utf-16-le"), fw)

    def test_nachrichten(self):
        self.assertEqual(fw17.msg_schreiben(0x51, b"\x1f\x60"), bytes([0, 0xA2, 2, 0, 0x1F, 0x60]))
        self.assertEqual(fw17.msg_lesen(0x51, 32), bytes([0, 0xA3, 32, 0]))
        with self.assertRaises(ValueError):
            fw17.msg_lesen(0x51, 62)

    def test_seriennummer_und_bcd(self):
        img = ni_image()
        self.assertEqual(zi.serial_from(img), SERIE)
        self.assertEqual(zi.descriptor_bcd(img), 0x000D)
        self.assertIsNone(zi.serial_from(open(os.path.join(ROOT, *zi.FIRMWARE_REL), "rb").read()))

    def test_ni_pruefen_installieren_zurueck(self):
        ni = ni_image()
        sim = SimFw17(ni)
        inst = self.inst(opener_fw17(sim))
        kind, _text, raw = inst.check()
        self.assertEqual((kind, raw), ("ni", ni))
        self.assertEqual(open(inst.last_backup, "rb").read(), ni)
        self.assertIs(inst.install(), True)
        ziel = inst.target(SERIE)
        self.assertEqual(bytes(sim.m[:len(ziel)]), ziel)
        self.assertEqual(bytes(sim.m[0x1F60:]), ni[0x1F60:])           # Belegungsbereich unberuehrt
        self.assertEqual(inst.check()[0], "ziel")
        n = sim.writes
        self.assertIs(inst.install(), True)                            # schon drauf: nichts schreiben
        self.assertEqual(sim.writes, n)
        backup = [p for p in inst.backups() if open(p, "rb").read() == ni][0]
        self.assertIs(inst.restore(backup), True)
        self.assertEqual(bytes(sim.m), ni)
        self.assertEqual(inst.check()[0], "ni")

    def test_update_behaelt_belegung(self):
        v6 = os.path.join(ROOT, "original", "mk1_eeprom_eigen_v6.iic")      # eigenes Image (keine NI-Daten)
        if not os.path.isfile(v6):
            self.skipTest("original/mk1_eeprom_eigen_v6.iic fehlt")
        alt = open(v6, "rb").read()
        serie = zi.serial_from(alt)
        inhalt = alt + bytes([0xFF]) * (0x1F60 - len(alt)) + bytes(range(160))     # mit eigener Belegung
        sim = SimFw17(inhalt)
        inst = self.inst(opener_fw17(sim))
        self.assertEqual(inst.check()[0], "eigen")
        self.assertIs(inst.install(), True)
        self.assertEqual(inst.check()[0], "ziel")
        self.assertEqual(zi.serial_from(bytes(sim.m)), serie)
        self.assertEqual(bytes(sim.m[0x1F60:]), bytes(range(160)))

    def test_echte_abbilder(self):
        """Lokale Abbilder (nur auf dem Entwicklerrechner, nie weitergeben): NIs FW 13, eigene v1-v7."""
        inst = self.inst(None)
        orig = os.path.join(ROOT, "original", "mk1_eeprom_8k_original.bin")
        if not os.path.isfile(orig):
            self.skipTest("original/ fehlt")
        with open(orig, "rb") as fh:
            self.assertEqual(inst.classify(fh.read())[0], "ni")
        for n in range(1, 8):
            with open(os.path.join(ROOT, "original", "mk1_eeprom_eigen_v%d.iic" % n), "rb") as fh:
                b = fh.read()
            self.assertEqual(inst.classify(b + b"\xFF" * (8192 - len(b)))[0], "ziel" if n == 7 else "eigen")

    def test_unbekannt_wird_nicht_beschrieben(self):
        sim = SimFw17(bytes(range(256)) * 32)
        inst = self.inst(opener_fw17(sim))
        self.assertEqual(inst.check()[0], "unbekannt")
        self.assertIs(inst.install(), False)
        self.assertEqual(sim.writes, 0)

    def test_abgebrochen_wird_repariert(self):
        ni = bytearray(ni_image())
        ni[:32] = b"\xFF" * 32
        sim = SimFw17(ni)
        inst = self.inst(opener_fw17(sim))
        self.assertEqual(inst.check()[0], "abgebrochen")
        self.assertIs(inst.install(), True)
        self.assertEqual(inst.check()[0], "ziel")

    def test_ablehnen_ohne_bestaetigung(self):
        sim = SimFw17(ni_image())
        inst = self.inst(opener_fw17(sim), ask=lambda prompt: "nein")
        self.assertIs(inst.install(), False)
        self.assertEqual(sim.writes, 0)

    def test_fehler_spielt_backup_zurueck(self):
        ni = ni_image()
        sim = SimFw17(ni, kaputt={0x0400: 3})          # Seite 0x400 laesst sich dreimal nicht richtig schreiben
        inst = self.inst(opener_fw17(sim))
        self.assertIs(inst.install(), False)
        self.assertEqual(bytes(sim.m), ni)               # automatisch zurueck

    def test_backup_anderer_mk1_abgelehnt(self):
        sim = SimFw17(ni_image("SN-andere0001   "))
        inst = self.inst(opener_fw17(sim))
        p = os.path.join(self.tmp, "fremd.mk1backup")
        with open(p, "wb") as fh:
            fh.write(ni_image())
        self.assertIs(inst.restore(p), False)
        self.assertEqual(sim.writes, 0)

    def test_mac_weg_eigene_firmware(self):
        ni = ni_image()
        sim = SimEEPROM(ni)
        inst = self.inst(opener_vendor(sim))
        self.assertEqual(inst.check()[0], "ni")
        self.assertIs(inst.install(), True)
        self.assertEqual(inst.check()[0], "ziel")

    def test_kein_geraet(self):
        inst = self.inst(lambda: None)
        with self.assertRaises(zi.MK1Error):
            inst.check()

    def test_cli(self):
        sim = SimFw17(ni_image())
        answers = iter(["3", zi.DISCLAIMER_WORD, "JA", "5", ""])
        code = zi.main(["--lang", "de", "--backup-dir", self.tmp], opener=opener_fw17(sim),
                       ask=lambda prompt: next(answers))
        self.assertEqual(code, 0)
        inst = self.inst(opener_fw17(sim))
        self.assertEqual(inst.check()[0], "ziel")


@unittest.skipUnless(sys.platform == "win32", "nur Windows")
class WinioTests(unittest.TestCase):
    def test_pfad_und_rev(self):
        from mk1io import winio
        p = "\\\\?\\USB#VID_17CC&PID_0808#SN-a7pcy592#{619701db-4776-4127-bab5-d84b8644e530}"
        self.assertEqual(winio.serial_from_path(p), "SN-a7pcy592")
        self.assertEqual(winio.decode_rev("0011"), 0x11)
        self.assertEqual(winio.decode_rev("000="), 0x0D)
        winio.interface_paths()                          # darf ohne MK1 nicht scheitern
        winio.seen_devices()


if __name__ == "__main__":
    unittest.main()
