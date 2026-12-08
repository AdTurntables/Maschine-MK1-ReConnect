"""Tests für tools/mk1eeprom.py gegen einen simulierten 24xx64 hinter der eigenen Firmware (ohne Gerät, ohne NI-Daten).

Aufruf: python -I tests/test_mk1eeprom.py   (braucht firmware/build/mk1_midi.iic)
"""
import hashlib
import os
import random
import sys
import unittest

HIER = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HIER, '..', 'tools'))
import mk1eeprom as M  # noqa: E402
import mk1pack as P  # noqa: E402

FW = os.path.join(HIER, '..', 'firmware', 'build', 'mk1_midi.iic')
SERIE = 'SN-test1234     '


class Abbruch(Exception):
    pass


class SimEEPROM:
    """Simuliert ctrl_transfer der eigenen Firmware: 0x58 (I2C schreiben), 0x59 (lesen), 0x5C (letztes Ergebnis)."""

    def __init__(self, inhalt, wp=False, abbruch_nach_seiten=None, zyklus=2):
        self.m = bytearray(inhalt); self.ptr = 0; self.letzt = 0; self.wp = wp
        self.busy = 0; self.zyklus = zyklus; self.seiten = 0; self.abbruch = abbruch_nach_seiten
        self.schreibvorgaenge = 0

    def ctrl_transfer(self, rt, rq, wv, wi, data, timeout=None):
        if rq == 0x58:
            data = bytes(data)
            if wv != 0x51 or self.busy:
                if self.busy:
                    self.busy -= 1
                self.letzt = 0
                return len(data)
            self.letzt = 1
            if len(data) >= 2:
                self.ptr = ((data[0] << 8) | data[1]) % M.GROESSE
            if len(data) > 2:
                if self.abbruch is not None and self.seiten >= self.abbruch:
                    raise Abbruch('Stecker gezogen')
                basis = self.ptr - self.ptr % M.SEITE
                off = self.ptr % M.SEITE
                for b in data[2:]:
                    if not self.wp:
                        self.m[basis + off] = b
                    off = (off + 1) % M.SEITE           # Seitenumbruch wie beim echten 24xx
                self.seiten += 1; self.schreibvorgaenge += 1
                self.busy = self.zyklus                 # während des Schreibzyklus: NACK
            return len(data)
        if rq == 0x5C:
            return bytes([self.letzt])
        if rq == 0x59:
            if wv != 0x51 or self.busy:
                return b''
            out = bytes(self.m[(self.ptr + i) % M.GROESSE] for i in range(data))
            self.ptr = (self.ptr + data) % M.GROESSE
            return out
        raise AssertionError('unerwarteter Request %#x' % rq)


@unittest.skipUnless(os.path.exists(FW), 'firmware/build/mk1_midi.iic fehlt')
class Tests(unittest.TestCase):
    def setUp(self):
        r = random.Random(7)
        self.backup = bytes(r.randrange(256) for _ in range(M.GROESSE))     # künstliches „Original“
        self._orig_sha = M.ORIGINAL_SHA
        M.ORIGINAL_SHA = hashlib.sha256(self.backup).hexdigest()
        with open(FW, 'rb') as f:
            self.fw = f.read()
        self.img = M.bauen(self.fw, SERIE)
        self.log = []

    def tearDown(self):
        M.ORIGINAL_SHA = self._orig_sha

    def schreib(self, sim, img, sha=None):
        return M.schreiben(M.Mk1(sim), img, sha or M.sha(img), self.backup, log=self.log.append)

    # ---- Image-Prüfung
    def test_pruefen_ok(self):
        b = M.pruefen(self.img)
        self.assertTrue(any('bcdDevice 0x0010' in z for z in b))
        self.assertTrue(any('100 kHz' in z for z in b))
        self.assertLessEqual(len(self.img), M.GROESSE)

    def test_pruefen_platzhalter(self):
        with self.assertRaises(M.Fehler):
            M.pruefen(self.fw)

    def test_pruefen_bcd_zu_hoch(self):
        prog = bytearray(P.firmware(self.img)); i, _ = M.device_deskriptor(prog); prog[i + 12] = 0x11
        img = P.umpacken(self.img, prog)            # gepacktes Image: Änderung in der Firmware, dann neu packen
        with self.assertRaisesRegex(M.Fehler, 'bcdDevice'):
            M.pruefen(img)

    def test_pruefen_ohne_i2ctl(self):
        prog = bytearray(P.firmware(self.img)); k = bytes(prog).find(bytes([0x90, 0xE6, 0x7A, 0xE4, 0xF0])); prog[k + 3] = 0x74
        img = P.umpacken(self.img, prog)
        with self.assertRaisesRegex(M.Fehler, 'I2CTL'):
            M.pruefen(img)

    def test_pruefen_ende_fehlt(self):
        with self.assertRaises(M.Fehler):
            M.pruefen(self.img[:-5])

    def test_pruefen_daten_hinter_ende(self):
        with self.assertRaises(M.Fehler):
            M.pruefen(self.img + b'\x00')

    def test_bauen_serie_laenge(self):
        with self.assertRaises(M.Fehler):
            M.bauen(self.fw, 'SN-kurz')

    # ---- Schreiben
    def test_original_nach_eigen_und_zurueck(self):
        sim = SimEEPROM(self.backup)
        self.schreib(sim, self.img)
        self.assertEqual(bytes(sim.m[:len(self.img)]), self.img)
        n = (len(self.img) + 31) // 32 * 32
        self.assertEqual(bytes(sim.m[len(self.img):n]), b'\xFF' * (n - len(self.img)))
        self.assertEqual(bytes(sim.m[n:]), self.backup[n:])                # Rest unberührt
        self.schreib(sim, self.backup)                                     # Rückweg
        self.assertEqual(bytes(sim.m), self.backup)

    def test_eigen_ueber_eigen(self):
        sim = SimEEPROM(self.backup)
        self.schreib(sim, self.img)
        self.schreib(sim, self.img)                                        # vorher = eigenes Image → erlaubt
        self.assertEqual(bytes(sim.m[:len(self.img)]), self.img)

    def test_belegung_uebersteht_update(self):
        """ab v7: Re:Edit-Belegung 0x1F60..0x1FFF bleibt beim Schreiben der Firmware erhalten"""
        sim = SimEEPROM(self.backup)
        self.schreib(sim, self.img)
        beleg = bytes(range(160))
        sim.m[M.BELEGUNG:] = beleg
        self.schreib(sim, self.img)
        self.assertEqual(bytes(sim.m[M.BELEGUNG:]), beleg)
        self.assertLessEqual(len(self.img), M.BELEGUNG)

    def test_image_zu_gross_fuer_belegung(self):
        sim = SimEEPROM(self.backup)
        gross = self.img[:-1] + b'\x00' * (M.BELEGUNG + 1 - len(self.img)) + self.img[-1:]
        with self.assertRaisesRegex(M.Fehler, 'Belegungsbereich'):
            self.schreib(sim, gross)
        self.assertEqual(sim.schreibvorgaenge, 0)

    def test_falscher_sha(self):
        sim = SimEEPROM(self.backup)
        with self.assertRaisesRegex(M.Fehler, 'SHA'):
            self.schreib(sim, self.img, sha='0' * 64)
        self.assertEqual(sim.schreibvorgaenge, 0)

    def test_backup_falsch(self):
        sim = SimEEPROM(self.backup)
        with self.assertRaisesRegex(M.Fehler, 'Backup'):
            M.schreiben(M.Mk1(sim), self.img, M.sha(self.img), self.backup[:-1] + b'\x00', log=self.log.append)
        self.assertEqual(sim.schreibvorgaenge, 0)

    def test_unbekannter_inhalt(self):
        sim = SimEEPROM(bytes(M.GROESSE))
        with self.assertRaisesRegex(M.Fehler, 'unbekannt'):
            self.schreib(sim, self.img)
        self.assertEqual(sim.schreibvorgaenge, 0)

    def test_schreibschutz(self):
        sim = SimEEPROM(self.backup, wp=True)
        with self.assertRaisesRegex(M.Fehler, 'Seite 0x0000'):
            self.schreib(sim, self.img)
        self.assertEqual(bytes(sim.m), self.backup)                        # nichts verändert

    def test_abbruch_mittendrin_bleibt_rettbar(self):
        for nach in (1, 2, 50, 150):
            sim = SimEEPROM(self.backup, abbruch_nach_seiten=nach)
            with self.assertRaises(Abbruch):
                self.schreib(sim, self.img)
            self.assertEqual(sim.m[0], 0xFF, 'nach %d Seiten: Seite 0 muss ungültig sein' % nach)

    def test_nach_abbruch_rueckweg_und_neu(self):
        for ziel in ('backup', 'eigen'):
            sim = SimEEPROM(self.backup, abbruch_nach_seiten=40)
            with self.assertRaises(Abbruch):
                self.schreib(sim, self.img)
            sim.abbruch = None                                             # Gerät gerettet (RAM-Firmware), neu versuchen
            if ziel == 'backup':
                self.schreib(sim, self.backup)
                self.assertEqual(bytes(sim.m), self.backup)
            else:
                self.schreib(sim, self.img)
                self.assertEqual(bytes(sim.m[:len(self.img)]), self.img)

    def test_ack_polling_langer_zyklus(self):
        sim = SimEEPROM(self.backup, zyklus=6)
        self.schreib(sim, self.img)
        self.assertEqual(bytes(sim.m[:len(self.img)]), self.img)

    def test_nur_geaenderte_seiten(self):
        sim = SimEEPROM(self.backup)
        self.schreib(sim, self.img)
        vorher = sim.schreibvorgaenge
        self.schreib(sim, self.img)
        self.assertEqual(sim.schreibvorgaenge - vorher, 2)                 # nur Seite 0 (ungültig + gültig)

    def test_cli_ohne_freigabe(self):
        sys.argv = ['mk1eeprom.py', 'schreiben', FW, '--sha', '0' * 64]
        with self.assertRaises(SystemExit) as e:
            M.main()
        self.assertIn('freigegeben', str(e.exception.code))


class AlteFormate(unittest.TestCase):
    """Ein EEPROM mit älterem eigenem Image (Packformat A, v3) muss als „bekannt“ gelten, sonst bricht das Schreiben ab."""
    V3 = os.path.join(HIER, '..', 'original', 'mk1_eeprom_eigen_v3.iic')

    @unittest.skipUnless(os.path.exists(V3), 'v3-Image nicht vorhanden')
    def test_v3_format_a_erkannt(self):
        img = open(self.V3, 'rb').read()
        M.pruefen(img)
        self.assertEqual(len(P.firmware(img)), 10220)

    @unittest.skipUnless(os.path.exists(V3), 'v3-Image nicht vorhanden')
    def test_v3_im_eeprom_vorher_bekannt(self):
        v3 = open(self.V3, 'rb').read()
        eeprom = v3 + bytes([0xFF]) * (M.GROESSE - len(v3))     # so liest schreiben() den Inhalt vorher
        _, ende = M.c2_saetze(eeprom)
        self.assertEqual(ende, len(v3))
        M.pruefen(eeprom[:ende])


if __name__ == '__main__':
    unittest.main(verbosity=2)
