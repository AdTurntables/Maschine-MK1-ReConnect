"""Tests fuer installer/mk1_installer.py und tools/mk1io ohne Geraet und ohne NI-Dateien.

Simuliert wird ein 24xx64 hinter der eigenen Firmware (Vendor-Requests, SimEEPROM aus test_mk1eeprom), fuer Windows dazu
die Geraeteliste und der Treiberwechsel. Das "NI-Image" ist ein selbst gebautes C2-Image
mit einem Device-Deskriptor wie bei FW 13 (Klasse FF, bcdDevice 0x000D) - kein NI-Code.

Aufruf: python -I -m unittest tests.test_installer   (im Projektordner; braucht firmware/build/mk1_midi.iic)
"""
import contextlib
import io
import os
import shutil
import struct
import subprocess
import sys
import tempfile
import threading
import types
import unittest
from unittest import mock

HIER = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HIER)
for p in (os.path.join(ROOT, "tools"), os.path.join(ROOT, "installer"), HIER):
    if p not in sys.path:
        sys.path.insert(0, p)

import mk1eeprom  # noqa: E402
import mk1_installer as zi  # noqa: E402
from mk1io import transport, usbio  # noqa: E402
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


class Weg(BaseException):
    """Programm beendet/Rechner aus: danach laeuft kein Aufraeumen mehr."""


class Sim(SimEEPROM):
    """24xx64 hinter der eigenen Firmware, dazu Stoerungen: kaputt = {Seite: Anzahl falscher Schreibvorgaenge},
    usb_fehler = Nummern der USB-Anfragen, die mit OSError scheitern, ab_hier_tot = ab dieser Nummer alle."""

    def __init__(self, inhalt, kaputt=None, usb_fehler=(), ab_hier_tot=None):
        super().__init__(inhalt, zyklus=0)
        self.kaputt, self.usb_fehler, self.tot, self.n = dict(kaputt or {}), set(usb_fehler), ab_hier_tot, 0

    @property
    def writes(self):
        return self.schreibvorgaenge

    aus = None                                           # Strom/Programm weg nach so vielen Schreibvorgaengen

    def ctrl_transfer(self, rt, rq, wv, wi, data, timeout=None):
        self.n += 1
        if self.aus is not None and self.schreibvorgaenge >= self.aus:
            raise Weg()
        if self.n in self.usb_fehler or (self.tot is not None and self.n >= self.tot):
            raise OSError(121, "USB-Fehler")
        r = super().ctrl_transfer(rt, rq, wv, wi, data, timeout)
        if rq == 0x58 and len(data) > 2:
            seite = data[0] << 8 | data[1]
            if self.kaputt.get(seite, 0):
                self.kaputt[seite] -= 1
                self.m[seite] ^= 1
        return r


def opener_vendor(sim):
    return lambda: transport.Verbindung(mk1eeprom.Mk1(sim), "Simulation eigene Firmware")


def ja(prompt, key=None):
    return {"disclaimer": zi.DISCLAIMER_WORD, "confirm": zi.t("yes_word"), "frage": zi.t("yes_word")}.get(key, "")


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

    def test_seriennummer_und_bcd(self):
        img = ni_image()
        self.assertEqual(zi.serial_from(img), SERIE)
        self.assertEqual(zi.descriptor_bcd(img), 0x000D)
        self.assertIsNone(zi.serial_from(open(os.path.join(ROOT, *zi.FIRMWARE_REL), "rb").read()))

    def test_ni_pruefen_installieren_zurueck(self):
        ni = ni_image()
        sim = Sim(ni)
        inst = self.inst(opener_vendor(sim))
        kind, _text, raw = inst.check()
        self.assertEqual((kind, raw), ("ni", ni))
        self.assertEqual(open(inst.last_backup, "rb").read(), ni)
        self.assertIs(inst.install(), True)
        ziel = inst.target(SERIE)
        self.assertEqual(bytes(sim.m[:len(ziel)]), ziel)
        self.assertEqual(bytes(sim.m[0x1F60:]), ni[0x1F60:])           # Belegungsbereich unberuehrt
        self.assertEqual(inst.check()[0], "ziel")
        n = sim.schreibvorgaenge
        self.assertIs(inst.install(), True)                            # schon drauf: nichts schreiben
        self.assertEqual(sim.schreibvorgaenge, n)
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
        sim = Sim(inhalt)
        inst = self.inst(opener_vendor(sim))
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
        sim = Sim(bytes(range(256)) * 32)
        inst = self.inst(opener_vendor(sim))
        self.assertEqual(inst.check()[0], "unbekannt")
        self.assertIs(inst.install(), False)
        self.assertEqual(sim.schreibvorgaenge, 0)

    def test_ni_versionen(self):
        """FW 13 (eigene MK1) und FW 18 (Issue 1) sind NI, alles andere ab 0x10 bleibt gesperrt."""
        inst = self.inst(None)
        for bcd, art in ((0x000D, "ni"), (0x0012, "ni"), (0x0010, "unbekannt"), (0x0011, "unbekannt"), (0x0013, "unbekannt"),
                         (0x0112, "unbekannt")):
            self.assertEqual(inst.classify(ni_image(bcd=bcd))[0], art, hex(bcd))
        self.assertEqual(inst.classify(ni_image("XX-test1234     ", 0x0012))[0], "unbekannt")
        kein_c2 = b"\xC0" + ni_image(bcd=0x0012)[1:]
        self.assertEqual(inst.classify(kein_c2)[0], "unbekannt")

    def test_unbekannt_nennt_den_grund_ohne_seriennummer(self):
        inst = self.inst(None)
        zi.LANG = 1
        text = inst.classify(ni_image(bcd=0x0013))[1]
        self.assertIn("header C2, version 19, serial number found", text)
        self.assertNotIn("test1234", text)
        self.assertIn("header 55, version -, serial number missing", inst.classify(b"\x55" * 8192)[1])

    def test_ni_18_installieren_und_zurueck(self):
        ni = ni_image(bcd=0x0012)
        sim = Sim(ni)
        inst = self.inst(opener_vendor(sim))
        with contextlib.redirect_stdout(io.StringIO()) as o:
            self.assertEqual(inst.check()[0], "ni")
        self.assertIn(zi.t("ni_neu", 18), o.getvalue())
        inst.ask = lambda _p, key=None: self.fail("gefragt ohne Hinweis") if zi.t("ni_neu", 18) not in o.getvalue() else ja(_p, key)
        inst.ask.keyed = True
        with contextlib.redirect_stdout(io.StringIO()) as o:    # auch ohne Pruefen davor: Hinweis vor der Schreibfrage
            self.assertIs(inst.install(), True)
        self.assertEqual((inst.check()[0], inst.hinweis, zi.serial_from(bytes(sim.m))), ("ziel", "", SERIE))
        backup = [p for p in inst.backups() if open(p, "rb").read() == ni][0]
        self.assertIs(inst.restore(backup), True)
        self.assertEqual(bytes(sim.m), ni)

    def test_hinweis_nur_bei_ungetesteter_version(self):
        for inhalt, hinweis in ((ni_image(), ""), (ni_image(bcd=0x0012), zi.t("ni_neu", 18)), (b"\xFF" * 8192, "")):
            self.assertEqual(zi.hinweis_version(inhalt), hinweis)

    def test_abgebrochen_wird_repariert(self):
        ni = bytearray(ni_image())
        ni[:32] = b"\xFF" * 32
        sim = Sim(ni)
        inst = self.inst(opener_vendor(sim))
        self.assertEqual(inst.check()[0], "abgebrochen")
        self.assertIs(inst.install(), True)
        self.assertEqual(inst.check()[0], "ziel")

    def test_ablehnen_ohne_bestaetigung(self):
        sim = Sim(ni_image())
        inst = self.inst(opener_vendor(sim), ask=lambda prompt: "nein")
        self.assertIs(inst.install(), False)
        self.assertEqual(sim.schreibvorgaenge, 0)

    def test_fehler_spielt_backup_zurueck(self):
        ni = ni_image()
        sim = Sim(ni, kaputt={0x0400: 4})          # Seite 0x400 laesst sich viermal nicht richtig schreiben
        inst = self.inst(opener_vendor(sim))
        self.assertIs(inst.install(), False)
        self.assertEqual(bytes(sim.m), ni)               # automatisch zurueck

    def test_backup_anderer_mk1_abgelehnt(self):
        sim = Sim(ni_image("SN-andere0001   "))
        inst = self.inst(opener_vendor(sim))
        p = os.path.join(self.tmp, "fremd.mk1backup")
        with open(p, "wb") as fh:
            fh.write(ni_image())
        self.assertIs(inst.restore(p), False)
        self.assertEqual(sim.schreibvorgaenge, 0)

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
        sim = Sim(ni_image())
        answers = iter(["3", zi.DISCLAIMER_WORD, "JA", "5", ""])
        code = zi.main(["--lang", "de", "--backup-dir", self.tmp], opener=opener_vendor(sim),
                       ask=lambda prompt: next(answers))
        self.assertEqual(code, 0)
        inst = self.inst(opener_vendor(sim))
        self.assertEqual(inst.check()[0], "ziel")

    # ---- Stoerungen beim Schreiben
    def unterbrochen(self, serie_kaputt=None):
        """(sim, inst, backup): MK1 nach abgebrochenem Schreiben, wahlweise mit beschaedigter Seriennummer."""
        sim = Sim(ni_image())
        inst = self.inst(opener_vendor(sim))
        backup = inst.backup()
        sim.aus = sim.schreibvorgaenge + 5
        with self.assertRaises(Weg):
            inst.install()
        sim.aus = None
        if serie_kaputt is not None:
            i = bytes(sim.m).index(SERIE.encode("utf-16-le"))
            sim.m[i:i + 32] = serie_kaputt
        return sim, inst, backup

    def test_seriennummer_beim_schreiben_beschaedigt(self):
        """Falsche, aber lesbare Seriennummer: Rueckweg und eigenes Backup bleiben moeglich, Installieren uebernimmt
        sie nicht."""
        sim, inst, backup = self.unterbrochen("SN-tdst9999".ljust(16).encode("utf-16-le"))
        vorher = sim.schreibvorgaenge
        self.assertIs(inst.install(), False)
        self.assertEqual(sim.schreibvorgaenge, vorher)
        self.assertIs(inst.restore(backup), True)
        self.assertEqual(bytes(sim.m), ni_image())

    def test_fremde_seriennummer_nur_mit_bestaetigung(self):
        def nein(prompt, key=None):
            return "" if key == "frage" else ja(prompt, key)
        nein.keyed = True
        for kaputt, weg in ((b"\xff" * 32, "install"), ("SN-tdst9999".ljust(16).encode("utf-16-le"), "restore")):
            sim, inst, backup = self.unterbrochen(kaputt)
            inst.ask, vorher = nein, sim.schreibvorgaenge
            self.assertIs(inst.install() if weg == "install" else inst.restore(backup), False)
            self.assertEqual(sim.schreibvorgaenge, vorher)

    def test_unerwarteter_fehler_loest_rueckweg_aus(self):
        sim = Sim(ni_image())
        inst, echt = self.inst(opener_vendor(sim)), []
        write = inst.write

        def kaputt(mk1, ziel, now):
            if not echt:
                echt.append(1)
                sim.m[0:32] = b"\xff" * 32
                raise IndexError("leer")
            return write(mk1, ziel, now)
        inst.write = kaputt
        self.assertIs(inst.install(), False)
        self.assertEqual(bytes(sim.m), ni_image())
        self.assertFalse(inst.writing)

    def test_beschaedigtes_backup_wird_abgelehnt(self):
        sim = Sim(ni_image())
        inst = self.inst(opener_vendor(sim))
        backup = inst.backup()
        raw = bytearray(zi._read(backup))
        raw[0x40] ^= 0xFF
        for name, txt in ((backup, False), (os.path.join(self.tmp, "kopie.mk1backup"), True)):
            if txt:
                shutil.copy(backup + ".txt", name + ".txt")
            with open(name, "wb") as fh:
                fh.write(raw)
            vorher = sim.schreibvorgaenge
            self.assertIs(inst.restore(name), False)
            self.assertEqual(sim.schreibvorgaenge, vorher)

    def test_kabel_ab_unter_windows(self):
        """Nach dem Abziehen kommt der Chip leer und ohne WinUSB zurueck: Hinweis auf den USB-Zugriff."""
        sim, auf = Sim(ni_image(), ab_hier_tot=1200), []

        def opener():
            auf.append(1)
            if len(auf) > 1:
                raise transport.BrauchtTreiber(None)
            return opener_vendor(sim)()
        inst = self.inst(opener)
        with contextlib.redirect_stdout(io.StringIO()) as o, mock.patch.object(mk1eeprom.time, "sleep"):
            self.assertIs(inst.install(), False)
        self.assertTrue(inst.need_usb)
        self.assertIn(zi.t("rescue_usb", inst.last_backup), o.getvalue())

    def test_einzelne_usb_fehler_werden_wiederholt(self):
        sim = Sim(ni_image(), usb_fehler=(400, 1200, 1210, 1500, 2000))
        inst = self.inst(opener_vendor(sim))
        self.assertIs(inst.install(), True)
        self.assertEqual(inst.check()[0], "ziel")

    def test_verbindung_weg_dann_neu_verbunden(self):
        """USB faellt mitten im Schreiben aus; nach dem Neuverbinden kommt der alte Stand zurueck."""
        ni = ni_image()
        sim, auf = Sim(ni, ab_hier_tot=1200), []

        def opener():
            auf.append(1)
            if len(auf) > 1:
                sim.tot = None
            return opener_vendor(sim)()
        with mock.patch.object(mk1eeprom.time, "sleep"):
            self.assertIs(self.inst(opener).install(), False)
        self.assertEqual(len(auf), 2)
        self.assertEqual(bytes(sim.m), ni)

    def test_abbruch_an_jeder_stelle_reparierbar(self):
        """Stecker gezogen nach n Seiten: Installieren (Seriennummer aus dem Backup) und Zurueckspielen gehen immer."""
        ni = ni_image()
        for n in list(range(1, 250, 7)) + [248, 249, 250]:
            for weg in ("install", "restore"):
                sim = Sim(ni)
                inst = self.inst(opener_vendor(sim))
                backup = inst.backup()
                sim.aus = sim.schreibvorgaenge + n
                with self.assertRaises(Weg):
                    inst.install()
                sim.aus = None
                self.assertEqual(sim.m[0], 0xFF)
                self.assertFalse(inst.writing)
                if weg == "install":
                    self.assertIs(inst.install(), True, n)
                    self.assertEqual(inst.check()[0], "ziel")
                    self.assertEqual(zi.serial_from(bytes(sim.m)), SERIE)
                else:
                    self.assertIs(inst.restore(backup), True, n)
                    self.assertEqual(bytes(sim.m), ni)

    def test_serie_nur_wenn_eindeutig(self):
        inst = self.inst(None)
        inst.save_backup(ni_image())
        self.assertEqual(inst._serie_aus_backup(), SERIE)
        inst.save_backup(ni_image("SN-andere0001   "))
        self.assertIsNone(inst._serie_aus_backup())

    def test_zurueckspielen_uebersteht_fehler(self):
        ni = ni_image()
        sim = Sim(ni)
        inst = self.inst(opener_vendor(sim))
        backup = inst.backup()
        inst.install()
        sim.kaputt = {0x0400: 4}                         # 1. Durchgang scheitert, 2. klappt
        self.assertIs(inst.restore(backup), True)
        self.assertEqual(bytes(sim.m), ni)

    def test_inhalt_seit_pruefung_anders(self):
        sim = Sim(ni_image())
        inst = self.inst(opener_vendor(sim))
        self.assertIs(inst.install(expect_kind="eigen"), False)
        self.assertEqual(sim.schreibvorgaenge, 0)


class UsbGeraet:
    """MK1 am USB: NI-Firmware oder leerer Chip; nach dem RAM-Laden (0xE600 = 0) laeuft die eigene Firmware."""

    def __init__(self, vid, pid, bcd, eeprom=b"", serie=SERIE):
        self.idVendor, self.idProduct, self.bcdDevice, self.iSerialNumber = vid, pid, bcd, 3
        self.sim, self.serie, self.ram = SimEEPROM(eeprom or ni_image()), serie, {}
        self.neu = None

    def serial(self):
        return self.serie

    def close(self):
        pass

    def ctrl_transfer(self, rt, rq, wv, wi, data, timeout=None):
        if rq == 0xA0:
            if wv == 0xE600 and bytes(data) == b"\0":
                self.neu = True
            self.ram[wv] = bytes(data)
            return len(data)
        assert self.bcdDevice == 0x0010, "EEPROM-Anfrage ohne eigene Firmware"
        return self.sim.ctrl_transfer(rt, rq, wv, wi, data, timeout)


class DrvSim:
    """windrv: angesteckte Geraete, Treiberwechsel, Treiberpakete - so, wie Windows 11 es am Geraet gemacht hat
    (28.12.2026): Die Zuweisung haengt an der Hardware-ID samt bcdDevice; meldet sich die MK1 mit anderer bcdDevice, waehlt
    Windows neu (NIs Paket, sonst usbccgp fuer die eigene Firmware, sonst nichts). NIs laufender Treiber laesst sich nicht
    anhalten. NIs Treiber startet FW 17, sobald er eine MK1 mit FW 13 bekommt."""
    VID = 0x17CC
    guid, neustart, klemmt = True, False, ()

    def __init__(self, geraete, service="winusb", pakete=()):
        self.g, self.service, self.pakete, self.log = geraete, service, list(pakete), []

    def _neu(self, g):
        """Neue Hardware-ID: Windows waehlt den Treiber neu."""
        self.guid = False
        if "gbxusb.inf" in self.pakete:
            self.service = "gbxusb_svc"
            if g.bcdDevice == 0x000D:
                g.bcdDevice = 0x0011
        else:
            self.service = "usbccgp" if g.bcdDevice == 0x0010 else ""

    def einstecken(self, rom=0x000D):
        """Abziehen und wieder anstecken: die MK1 startet aus dem EEPROM."""
        g = self.g[0]
        if g.bcdDevice != rom or "gbxusb.inf" in self.pakete:
            g.bcdDevice = rom
            self._neu(g)

    def devices(self, present=True):
        out = []
        for g in self.g:
            if g.neu:
                g.neu, g.idVendor, g.idProduct, g.bcdDevice = None, 0x17CC, 0x0808, 0x0010
                self._neu(g)
            w = self.service == "winusb"
            out.append(types.SimpleNamespace(g=g, service=self.service, problem=0 if self.service else 28, instance="USB\\VID_17CC&PID_0808\\X", winusb=w, ready=w and self.guid,
                                             ours=w and self.guid, blank=g.idVendor == 0x04B4, bcd=g.bcdDevice))
        return out

    def assign_winusb(self, inst):
        self.log.append("winusb")
        klebt = self.service == "gbxusb_svc"             # NIs Treiber lehnt das Anhalten ab
        self.service, self.guid = "winusb", True
        return self.neustart or klebt

    def release(self, inst):
        self.log.append("los")
        self.service = ""

    def driver_packages(self, nur_usb=False):
        return [(p, "1") for p in self.pakete if not (nur_usb and p == "gbxavs.inf")]

    def delete_package(self, p):
        if p in self.klemmt:
            raise OSError(5, "pnputil " + p)
        self.pakete.remove(p)
        self.log.append(p)
        return p == "gbxusb.inf" and self.service == "gbxusb_svc"

    def rescan(self):
        self.log.append("suchen")
        if self.g and self.service == "":               # nach dem Loesen meldet Windows das Geraet neu an
            self._neu(self.g[0])


class WindowsWegTests(unittest.TestCase):
    def setUp(self):
        self.fw = zi.load_firmware()

    def oeffnen(self, drv):
        f = transport._WinFinder(lambda _m: None, drv, lambda dev: dev.g)
        return transport.open_device(self.fw, lambda _m: None, lambda _s: None, finder=f)

    def test_keine_mk1(self):
        self.assertIsNone(self.oeffnen(DrvSim([])))

    def einrichten(self, drv, drop=None):
        """Knopf „USB-Zugriff einrichten“ (mit Entfernen, wenn NIs Paket stoert). (Ergebnis, Text)"""
        if drop is None:
            drop = bool(drv.pakete) and drv.g[0].bcdDevice != 0x0010
        with contextlib.redirect_stdout(io.StringIO()) as o:
            r = zi.usb_do(True, drv=drv, drop_ni=drop, sleep=lambda _s: None, connect=lambda: self.oeffnen(drv))
        return r, o.getvalue()

    def test_ni_firmware_wird_im_ram_ersetzt_und_gelesen(self):
        g = UsbGeraet(0x17CC, 0x0808, 0x000D)
        drv = DrvSim([g], "")
        self.assertIs(self.einrichten(drv)[0], True)
        self.assertEqual(drv.log, ["winusb", "winusb"])      # fuer FW 13 und noch einmal nach dem RAM-Laden
        v = self.oeffnen(drv)
        self.assertEqual(g.bcdDevice, 0x0010)
        self.assertIn(0xE600, g.ram)
        self.assertEqual(v.mk1.ee_lesen(), ni_image())
        self.assertEqual(g.sim.schreibvorgaenge, 0)

    def test_leerer_chip_wird_gerettet(self):
        drv = DrvSim([UsbGeraet(0x04B4, 0x8613, 0xA001)], "")
        self.assertIs(self.einrichten(drv)[0], True)
        v = self.oeffnen(drv)
        self.assertEqual(len(v.mk1.ee_lesen()), 8192)

    def test_ohne_winusb_klare_meldung(self):
        for service in ("gbxusb_svc", "usbccgp", ""):
            with self.assertRaises(transport.BrauchtTreiber):
                self.oeffnen(DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)], service))

    def test_fw17_erst_neu_einstecken(self):
        g = UsbGeraet(0x17CC, 0x0808, 0x0011)
        with self.assertRaises(transport.NeuEinstecken):
            self.oeffnen(DrvSim([g]))
        self.assertEqual(g.ram, {})                      # nicht angehalten (I2C-Falle)

    def test_zwei_geraete(self):
        with self.assertRaises(transport.ZuViele):
            self.oeffnen(DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D), UsbGeraet(0x17CC, 0x0808, 0x000D)]))

    def test_nach_dem_laden_fehlt_der_treiber(self):
        """Ohne Adminrechte geladen (z. B. nach neuem Einstecken): kurz warten, dann klare Meldung - nicht 20 s."""
        for g in (UsbGeraet(0x04B4, 0x8613, 0xA001), UsbGeraet(0x17CC, 0x0808, 0x000D)):
            drv, schlaf = DrvSim([g]), []
            f = transport._WinFinder(lambda _m: None, drv, lambda dev: dev.g)
            with self.assertRaises(transport.BrauchtTreiber) as c:
                transport.open_device(self.fw, lambda _m: None, schlaf.append, finder=f)
            self.assertEqual(c.exception.dev.bcd, 0x0010)
            self.assertLess(sum(schlaf), 7)
            self.assertIs(self.einrichten(drv)[0], True)
            self.assertIsNotNone(self.oeffnen(drv))

    def test_gleich_nach_dem_zuweisen_noch_nicht_bereit(self):
        for n, ok in ((5, True), (9, False)):
            drv, mal = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)], ""), []

            def connect():
                mal.append(1)
                if len(mal) <= n:
                    raise transport.NichtOffen(2, "weg")
                return self.oeffnen(drv)
            with contextlib.redirect_stdout(io.StringIO()):
                if ok:
                    self.assertIs(zi.usb_do(True, drv=drv, sleep=lambda _s: None, connect=connect), True)
                else:
                    with self.assertRaises(transport.NichtOffen):
                        zi.usb_do(True, drv=drv, sleep=lambda _s: None, connect=connect)

    def test_meldungen_im_installer(self):
        for e, key in ((transport.BrauchtTreiber(None), "need_usb"), (transport.NeuEinstecken(0, ""), "replug"),
                       (transport.ZuViele(0, ""), "too_many")):
            def opener(e=e):
                raise e
            i = zi.Installer(opener=opener, backup_dir=".")
            with self.assertRaises(zi.MK1Error) as c:
                i.check()
            self.assertEqual(str(c.exception), zi.t(key))
            self.assertEqual(i.need_usb, key == "need_usb")

    def test_nicht_zu_oeffnen_ist_eigene_meldung(self):
        def opener(_dev):
            raise OSError(2, "weg")
        f = transport._WinFinder(lambda _m: None, DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)]), opener)
        with self.assertRaises(transport.NichtOffen):
            f.first()

    def test_ram_start_darf_beim_letzten_befehl_abreissen(self):
        g = UsbGeraet(0x17CC, 0x0808, 0x000D)
        echt = g.ctrl_transfer

        def reisst(rt, rq, wv, wi, data, timeout=None):
            r = echt(rt, rq, wv, wi, data, timeout)
            if g.neu:
                raise OSError(31, "weg")
            return r
        g.ctrl_transfer = reisst
        drv = DrvSim([g], "")
        self.assertIs(self.einrichten(drv)[0], True)
        self.assertIsNotNone(self.oeffnen(drv))

    def test_mit_ni_treiber_wie_in_issue_1(self):
        """NIs Treiber installiert, FW 17 laeuft: einrichten (entfernt NIs Paket) -> neu einstecken -> einrichten -> lesen.
        Am Geraet war vorher eine Schleife, weil die Zuweisung den Wechsel der bcdDevice nicht uebersteht."""
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x0011)], "gbxusb_svc", ["gbxusb.inf", "gbxavs.inf"])
        inst = zi.Installer(opener=lambda: self.oeffnen(drv), backup_dir=".")
        with contextlib.redirect_stdout(io.StringIO()), mock.patch.object(zi, "ni_packages", lambda: bool(drv.pakete)):
            with self.assertRaises(zi.MK1Error) as c:
                inst._open()
            self.assertEqual(str(c.exception), zi.t("ni_back"))
            self.assertTrue(inst.need_usb and inst.ni_back)
            r, text = self.einrichten(drv)
            self.assertEqual((r, drv.pakete), (zi.REPLUG, []))
            self.assertIn(zi.t("usb_replug"), text)
            self.assertNotIn("winusb", drv.log)              # bei FW 17 waere die Zuweisung nur bis zum Einstecken da
            drv.einstecken()
            with self.assertRaises(zi.MK1Error):
                inst._open()
            self.assertTrue(inst.need_usb)
            self.assertFalse(inst.ni_back)
            self.assertIs(self.einrichten(drv)[0], True)
            self.assertEqual(inst._open().mk1.ee_lesen(), ni_image())

    def test_ni_treiber_bleibt_nur_mit_ansage(self):
        """Ohne --drop-ni wird bei laufendem NI-Treiber nichts geaendert."""
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x0011)], "gbxusb_svc", ["gbxusb.inf"])
        r, text = self.einrichten(drv, drop=False)
        self.assertIs(r, False)
        self.assertIn(zi.t("ni_first"), text)
        self.assertEqual((drv.log, drv.service), ([], "gbxusb_svc"))

    def test_eigene_firmware_haelt_die_zuweisung(self):
        """Firmware 7 im EEPROM: eine Zuweisung genuegt und uebersteht das Neueinstecken."""
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x0010)], "usbccgp")
        self.assertIs(self.einrichten(drv)[0], True)
        self.assertEqual(drv.log, ["winusb"])
        drv.einstecken(rom=0x0010)
        self.assertIsNotNone(self.oeffnen(drv))

    def test_nach_der_zweiten_zuweisung_noch_nicht_bereit(self):
        """Auch der eigenen Firmware Zeit lassen, beim Einrichten und beim ersten Lesen danach."""
        drv, mal = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)], ""), []

        def connect():
            if drv.g[0].bcdDevice == 0x0010 and drv.service == "winusb" and len(mal) < 2:
                mal.append(1)
                raise transport.NichtOffen(2, "weg")
            return self.oeffnen(drv)
        with contextlib.redirect_stdout(io.StringIO()):
            self.assertIs(zi.usb_do(True, drv=drv, sleep=lambda _s: None, connect=connect), True)
            mal.clear()
            inst = zi.Installer(opener=connect, backup_dir=".", sleep=lambda _s: None)
            self.assertIsNotNone(inst._open())
            self.assertFalse(inst.need_replug)

    def test_musikprogramm_haelt_die_mk1_fest(self):
        """Kein Kreis aus Neueinstecken: eigene Meldung, und nach dem Schliessen des Programms klappt es."""
        for start in (0x000D, 0x0010):
            drv, belegt = DrvSim([UsbGeraet(0x17CC, 0x0808, start)], "usbccgp" if start == 0x0010 else ""), [1]

            def connect():
                if belegt and drv.g[0].bcdDevice == 0x0010 and drv.service == "winusb":
                    raise transport.NichtOffen(2, "alter Treiber laeuft noch")
                return self.oeffnen(drv)
            for erwartet, key in ((False, "midi_zu"), (True, "usb_on_ok")):
                with contextlib.redirect_stdout(io.StringIO()) as o:
                    r = zi.usb_do(True, drv=drv, sleep=lambda _s: None, connect=connect)
                self.assertIs(r, erwartet)
                self.assertIn(zi.t(key), o.getvalue())
                belegt.clear()

    def test_nur_gbxavs_bleibt_haengen(self):
        """Das Beipack-Paket nimmt die MK1 nicht: weiter wie sonst, nicht Fehler."""
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x0011)], "gbxusb_svc", ["gbxusb.inf", "gbxavs.inf"])
        drv.klemmt = ("gbxavs.inf",)
        self.assertEqual(self.einrichten(drv)[0], zi.REPLUG)
        drv.einstecken()
        self.assertIs(self.einrichten(drv, drop=False)[0], True)

    def test_nicht_zu_oeffnen_heisst_auch_beim_retten_abziehen(self):
        inst = zi.Installer(opener=None, backup_dir=".")
        for usb, neu, key in ((True, False, "rescue_usb"), (False, True, "rescue_usb"), (False, False, "restore_bad")):
            inst.need_usb, inst.need_replug = usb, neu
            with contextlib.redirect_stdout(io.StringIO()) as o:
                inst._nicht_zurueck("X")
            self.assertIn(zi.t(key, "X"), o.getvalue())

    def test_ergebnis_neu_einstecken_kommt_an(self):
        with contextlib.redirect_stdout(io.StringIO()):
            for code, r in ((0, True), (3, zi.REPLUG), (1, False)) if sys.platform == "win32" else ():
                self.assertEqual(zi.usb_access(True, runner=lambda _e, _a, c=code: c), r)
            for r, code in ((True, 0), (zi.REPLUG, 3), (False, 1)):
                with mock.patch.object(zi, "usb_access", lambda *a, **k: r):
                    self.assertEqual(zi.main(["--cli", "usb-on"]), code)
                log = os.path.join(tempfile.gettempdir(), "mk1_usb_test_%d.txt" % code)
                with mock.patch.object(zi, "usb_do", lambda *a, **k: r):
                    self.assertEqual(zi.main(["--cli", "usb-on", "--log", log]), code)
                os.remove(log)

    def test_treiberwechsel_mit_stoerung(self):
        def do(*a, **k):
            with contextlib.redirect_stdout(io.StringIO()) as o:
                r = zi.usb_do(*a, **k)
            return r, o.getvalue()
        g = [UsbGeraet(0x17CC, 0x0808, 0x000D)]
        drv = DrvSim(g, pakete=["oem7.inf", "oem8.inf"])
        drv.klemmt = ("oem7.inf",)
        self.assertIs(do(False, drv=drv)[0], False)
        self.assertEqual(drv.log, ["oem8.inf", "los", "suchen"])     # geloest wird trotzdem
        drv = DrvSim(g, "gbxusb_svc")
        drv.neustart = True
        r, text = do(True, drv=drv)
        self.assertEqual(r, zi.REPLUG)
        self.assertIn(zi.t("usb_replug"), text)
        drv = DrvSim(g)
        drv.guid = False                                  # WinUSB von Hand gewaehlt, ohne Interface-GUID
        do(True, drv=drv, connect=lambda: self.oeffnen(drv), sleep=lambda _s: None)
        self.assertEqual(drv.log, ["winusb", "winusb"])

    def test_treiber_zuweisen_und_loesen(self):
        with contextlib.redirect_stdout(io.StringIO()):
            drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x0010)], "usbccgp", ["oem7.inf"])
            zi.usb_do(True, drv=drv, connect=lambda: self.oeffnen(drv))
            zi.usb_do(True, drv=drv, connect=lambda: self.oeffnen(drv))      # schon da: nichts tun
            self.assertEqual(drv.log, ["winusb"])
            zi.usb_do(False, keep_ni=True, drv=drv)
            self.assertEqual(drv.log, ["winusb", "los", "suchen"])
            drv.service, drv.guid, drv.log = "winusb", True, []
            zi.usb_do(False, drv=drv)
            self.assertEqual(drv.log, ["oem7.inf", "los", "suchen"])


@unittest.skipUnless(sys.platform == "win32", "nur Windows")
class WindrvTests(unittest.TestCase):
    def test_nur_lesende_abfragen(self):
        from mk1io import windrv
        self.assertEqual((windrv.decode_rev("0011"), windrv.decode_rev("000=")), (0x11, 0x0D))
        windrv.devices()
        windrv.devices(present=False)
        windrv.driver_packages()
        self.assertIn("installer", zi.diagnose())

    def test_liste_aus_windows(self):
        """Wie Windows die Geraete nennt (echte Schreibweise) - nur die MK1 selbst, nicht MI_xx, nicht fremde."""
        from mk1io import windrv
        ids = ["USB\\VID_17CC&PID_0808\\SN-TEST_____", "USB\\VID_17CC&PID_0808&MI_00\\7&1&0&0000",
               "USB\\VID_17CC&PID_1120\\FD058ACA", "USB\\VID_04B4&PID_8613\\6&1&0&4"]
        with mock.patch.object(windrv, "_ids", lambda _f: ids):
            self.assertEqual([d.instance for d in windrv.devices()], [ids[0], ids[3]])

    def test_strukturen(self):
        from mk1io import windrv, winusb
        import ctypes
        if ctypes.sizeof(ctypes.c_void_p) == 8:
            self.assertEqual([ctypes.sizeof(x) for x in (windrv._DEVINFO, windrv._PARAMS, windrv._DRVINFO)],
                             [32, 584, 1568])
        self.assertEqual(ctypes.sizeof(winusb._SETUP), 8)

    def test_fremdes_geraet_abgelehnt(self):
        from mk1io import windrv
        for inst in ("USB\\VID_17CC&PID_1120\\X", "USB\\VID_17CC&PID_0808&MI_00\\X", "HID\\X"):
            with self.assertRaises(windrv.DrvError):
                windrv.release(inst)
        with self.assertRaises(windrv.DrvError):
            windrv.delete_package("winusb.inf")

    def test_neustart_wird_gemeldet(self):
        """DiInstallDevice meldet "Neustart noetig" nur ueber den letzten Parameter."""
        from mk1io import windrv

        def fertig(*a):
            a[-1]._obj.value = 1
            return True
        info = types.SimpleNamespace(h=None, d=windrv._DEVINFO())
        with mock.patch.object(windrv, "_newdev", types.SimpleNamespace(DiInstallDevice=fertig)):
            self.assertIs(windrv._Info.install(info, None), True)

    def test_ablehnen_der_adminabfrage(self):
        def nein(_exe, _args):
            raise OSError(1223, "abgelehnt")
        with contextlib.redirect_stdout(io.StringIO()) as o:
            self.assertFalse(zi.usb_access(True, runner=nein))
        self.assertIn(zi.t("usb_denied"), o.getvalue())


class GefuehrtTests(unittest.TestCase):
    """Installieren in einem Zug, mit einem Menschen, der genau dann umsteckt, wenn er dazu aufgefordert wird."""
    oeffnen = WindowsWegTests.oeffnen

    def setUp(self):
        self.fw, self.tmp = zi.load_firmware(), tempfile.mkdtemp()
        zi.LANG = 0

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def lauf(self, drv, freigabe=True, ni_weg=True, stop_bei=None, usb=None):
        g, weg = drv.g[0], []

        def rom():
            return 0x0010 if g.sim.m[:32] != b"\xff" * 32 and self.inst.classify(bytes(g.sim.m))[0] in ("ziel", "eigen") \
                else zi.descriptor_bcd(bytes(g.sim.m)) or 0x000D

        def meld(stufe):
            self.stufen.append(stufe)
            if stufe == stop_bei:
                lauf.stop.set()
            elif stufe.startswith("replug"):
                weg.append(drv.g.pop())
            elif stufe.startswith("anstecken"):
                drv.g.append(weg.pop())
                drv.einstecken(rom())

        def zugriff(on, keep_ni=False, drop_ni=False):
            self.rufe.append((on, keep_ni, drop_ni))
            return zi.usb_do(on, keep_ni, drv=drv, drop_ni=drop_ni, sleep=lambda _s: None, connect=lambda: self.oeffnen(drv))

        def frage(kind):
            self.gefragt.append((kind, g.sim.schreibvorgaenge))
            return freigabe() if callable(freigabe) else freigabe
        self.stufen, self.rufe, self.gefragt = [], [], []
        self.inst = zi.Installer(opener=lambda: self.oeffnen(drv), backup_dir=self.tmp, ask=ja if freigabe else (lambda *a: "-"),
                                 sleep=lambda _s: None)
        lauf = zi.Gefuehrt(self.inst, usb or zugriff, frage, meld, drv=drv, sleep=lambda _s: None)
        with contextlib.redirect_stdout(io.StringIO()) as o:
            r = lauf.run(ni_weg)
        self.text = o.getvalue()
        self.assertFalse(self.inst.gefuehrt)
        return r

    def art(self, drv):
        return self.inst.classify(bytes(drv.g[0].sim.m))[0]

    def test_mit_nis_treiber_in_einem_zug(self):
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x0011)], "gbxusb_svc", ["gbxusb.inf", "gbxavs.inf"])
        self.assertEqual(self.lauf(drv), "laeuft")
        self.assertEqual(self.stufen, ["zugriff", "replug", "anstecken", "zugriff", "pruefen", "schreiben", "freigeben", "replug2",
                                       "anstecken2"])
        self.assertEqual((self.art(drv), drv.service, drv.pakete), ("ziel", "usbccgp", []))
        self.assertEqual(self.gefragt, [("ni", 0)])         # gefragt, bevor die erste Seite geschrieben ist
        self.assertNotIn(zi.t("done_win"), self.text)

    def test_ohne_nis_treiber_nur_am_ende_umstecken(self):
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)], "")
        self.assertEqual(self.lauf(drv, ni_weg=False), "laeuft")
        self.assertEqual(self.stufen, ["zugriff", "pruefen", "schreiben", "freigeben", "replug2", "anstecken2"])

    def test_ni_18_in_einem_zug(self):
        """Issue 1: MK1 mit FW 18 im EEPROM, mit und ohne NIs Treiber (der laedt bei ihr nichts, weil 18 > 17)."""
        for dienst, pakete in (("gbxusb_svc", ["gbxusb.inf", "gbxavs.inf"]), ("", [])):
            g = UsbGeraet(0x17CC, 0x0808, 0x0012, ni_image(bcd=0x0012))
            drv = DrvSim([g], dienst, pakete)
            self.assertEqual(self.lauf(drv, ni_weg=bool(pakete)), "laeuft")
            self.assertEqual((self.art(drv), drv.service, drv.pakete, self.gefragt), ("ziel", "usbccgp", [], [("ni", 0)]))

    def test_ni_18_nein_laesst_die_firmware_im_ram_laufen(self):
        """Ausprobieren ohne Schreiben: nach dem Nein laeuft unsere Firmware am normalen Treiber weiter."""
        g = UsbGeraet(0x17CC, 0x0808, 0x0012, ni_image(bcd=0x0012))
        drv = DrvSim([g], "")
        self.assertEqual(self.lauf(drv, freigabe=False), "abbruch")
        self.assertEqual((g.sim.schreibvorgaenge, g.bcdDevice, drv.service), (0, 0x0010, "usbccgp"))
        self.assertIn(zi.t("ni_neu", 18), self.text)

    def test_nein_schreibt_nichts_und_loest_den_zugriff(self):
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)], "")
        self.assertEqual(self.lauf(drv, freigabe=False), "abbruch")
        self.assertEqual((drv.g[0].sim.schreibvorgaenge, self.rufe[-1]), (0, (False, True, False)))
        self.assertNotEqual(drv.service, "winusb")

    def test_ja_im_ablauf_ersetzt_nicht_die_freigabe_im_installer(self):
        """Wurde die Freigabe inzwischen entzogen (Fenster geschlossen), schreibt install() trotz des Ja nicht."""
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)], "")
        with mock.patch.dict(globals(), {"ja": lambda *a: "-"}):
            self.assertEqual(self.lauf(drv), "fehler")
        self.assertEqual(drv.g[0].sim.schreibvorgaenge, 0)

    def test_nis_treiber_nur_mit_zustimmung_entfernen(self):
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x0011)], "gbxusb_svc", ["gbxusb.inf"])
        self.assertEqual(self.lauf(drv, ni_weg=False), "fehler")
        self.assertEqual((drv.pakete, self.rufe), (["gbxusb.inf"], []))

    def test_nicht_weiter_warten(self):
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x0011)], "gbxusb_svc", ["gbxusb.inf"])
        self.assertEqual(self.lauf(drv, stop_bei="replug"), "abbruch")
        self.assertEqual(drv.g[0].sim.schreibvorgaenge, 0)
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)], "")
        self.assertEqual(self.lauf(drv, stop_bei="replug2"), "ungeprueft")
        self.assertEqual((self.art(drv), drv.service), ("ziel", "usbccgp"))

    def test_schon_installiert_schreibt_nicht(self):
        g = UsbGeraet(0x17CC, 0x0808, 0x0010)
        g.sim.m[:] = mk1eeprom.ziel_bauen(mk1eeprom.bauen(self.fw, zi.serial_from(bytes(g.sim.m))), bytes(g.sim.m)).ljust(8192, b"\xff")
        drv = DrvSim([g], "usbccgp")
        self.assertEqual(self.lauf(drv), "laeuft")
        self.assertEqual((g.sim.schreibvorgaenge, self.gefragt), (0, []))

    def test_unbekannter_inhalt(self):
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D, b"\x55" * 8192)], "")
        self.assertEqual(self.lauf(drv), "unbekannt")
        self.assertEqual((drv.g[0].sim.schreibvorgaenge, self.gefragt, self.rufe[-1][0]), (0, [], False))

    def test_freigeben_oder_zugriff_scheitert(self):
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)], "")

        def usb(on, **kw):
            return zi.usb_do(True, drv=drv, sleep=lambda _s: None, connect=lambda: self.oeffnen(drv)) if on else False
        self.assertEqual(self.lauf(drv, usb=usb), "frei_fehlt")
        self.assertEqual(self.art(drv), "ziel")
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)], "")
        self.assertEqual(self.lauf(drv, usb=lambda on, **kw: False), "fehler")
        self.assertEqual(self.lauf(drv, usb=lambda on, **kw: zi.REPLUG), "fehler")      # endet, kein Kreis
        self.assertEqual(self.stufen.count("replug"), 3)
        self.assertEqual(drv.g[0].sim.schreibvorgaenge, 0)

    def test_ohne_zustimmung_bleibt_auch_das_beipack(self):
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)], "", ["gbxavs.inf"])
        self.assertEqual(self.lauf(drv, ni_weg=False), "laeuft")
        self.assertEqual(drv.pakete, ["gbxavs.inf"])

    def test_nach_dem_umstecken_nicht_als_midi_da(self):
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)], "")
        with mock.patch.object(zi.Gefuehrt, "_midi", lambda s: False):
            self.assertEqual(self.lauf(drv), "nicht_gesehen")

    def test_abbrechen_kurz_vor_dem_weitermachen(self):
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x0011)], "gbxusb_svc", ["gbxusb.inf"])
        self.assertEqual(self.lauf(drv, stop_bei="anstecken"), "abbruch")
        self.assertEqual(self.gefragt, [])

    def test_umgesteckt_waehrend_der_frage(self):
        """Neu eingesteckt, waehrend gefragt wird: nichts geschrieben, und nicht als unterbrochenes Schreiben behandelt."""
        drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D)], "")
        with self.assertRaises(zi.MK1Error):
            self.lauf(drv, freigabe=lambda: drv.einstecken(0x000D) or True)
        self.assertEqual((drv.g[0].sim.schreibvorgaenge, self.inst.angefangen, self.inst.need_usb), (0, False, True))

    def test_mk1_nach_abbruch_nicht_mehr_da(self):
        inst = zi.Installer(opener=lambda: None, backup_dir=self.tmp, sleep=lambda _s: None)
        for gefuehrt in (True, False):
            inst.gefuehrt = gefuehrt
            with self.assertRaises(zi.MK1Error):
                inst._open()
            with contextlib.redirect_stdout(io.StringIO()) as o:
                inst._nicht_zurueck("X")
            key = "rescue_weg" if gefuehrt else "rescue_usb" if transport.is_windows() else "restore_bad"
            self.assertIn(zi.t(key, "X"), o.getvalue())

    def test_keine_oder_mehrere_mk1(self):
        for n in (0, 2):
            drv = DrvSim([UsbGeraet(0x17CC, 0x0808, 0x000D) for _ in range(n)], "")
            lauf = zi.Gefuehrt(zi.Installer(opener=None, backup_dir=self.tmp), lambda *a, **k: self.fail("Treiberwechsel"),
                               None, lambda _s: None, drv=drv, sleep=lambda _s: None)
            with self.assertRaises(zi.MK1Error):
                lauf.run(True)


@unittest.skipUnless(sys.platform == "win32", "Named Pipes")
class HelferTests(unittest.TestCase):
    class Proc:
        def __init__(self, p):
            self.p = p

        def laeuft(self):
            return self.p.poll() is None if hasattr(self.p, "poll") else self.p.is_alive()

        def close(self):
            pass

    def test_ein_start_fuer_alle_auftraege(self):
        starts, rufe = [], []

        def starter(exe, args):
            starts.append(args)
            f = threading.Thread(target=zi.helfer_dienst, args=(args[args.index("--pipe") + 1], args[args.index("--key") + 1]))
            f.start()
            starts.append(f)
            return self.Proc(f)

        def do(on, keep_ni=False, drop_ni=False):
            rufe.append((on, keep_ni, drop_ni))
            if len(rufe) == 3:
                raise OSError("kaputt")
            return zi.REPLUG if on else True
        h = zi.Helfer(starter, frist=15)
        with mock.patch.object(zi, "usb_do", do), mock.patch.object(zi.transport, "is_windows", lambda: True), \
                mock.patch.object(zi, "say", lambda *a: None), mock.patch("builtins.print", lambda *a, **k: None):
            self.assertEqual(zi.usb_access(True, drop_ni=True, helfer=h), zi.REPLUG)
            self.assertIs(zi.usb_access(False, True, helfer=h), True)
            self.assertIs(zi.usb_access(True, helfer=h), False)
            h.close()
        starts[1].join(10)
        self.assertFalse(starts[1].is_alive())              # endet mit dem Installer
        self.assertEqual((len(starts), rufe), (2, [(True, False, True), (False, True, False), (True, False, False)]))

    def test_helfer_endet_still_und_raeumt_auf(self):
        self.assertEqual(zi.helfer_dienst("\\\\.\\pipe\\mk1-gibt-es-nicht", "00" * 32), 1)
        h, fs, rufe = zi.Helfer(None, frist=15), [], []

        def starter(exe, args):
            fs.append(threading.Thread(target=zi.helfer_dienst, args=(args[args.index("--pipe") + 1], args[args.index("--key") + 1])))
            fs[0].start()
            return self.Proc(fs[0])
        h.starter = starter

        def auftrag(on, keep_ni, drop_ni):
            rufe.append((on, keep_ni, drop_ni))
            if on:
                h.ende = True                               # Fenster zu, waehrend zugewiesen wird
                c.close()
            return True, ""
        with mock.patch.object(zi, "usb_auftrag", auftrag):
            h._start()
            c = h.c
            c.send_bytes(b'{"on": true}')
            fs[0].join(10)
        self.assertFalse(fs[0].is_alive())
        self.assertEqual(rufe, [(True, False, False), (False, True, False)])
        h.c = None
        with contextlib.redirect_stdout(io.StringIO()):     # danach keine neue Nachfrage, auch nicht ueber den Ersatzweg
            self.assertIs(zi.usb_access(False, helfer=h, runner=lambda *a: self.fail("Adminabfrage")), False)
        self.assertEqual(len(fs), 1)

    def test_abgelehnt_und_nicht_erreichbar(self):
        def nein(exe, args):
            raise OSError(1223, "abgelehnt")
        einzeln = []

        def runner(exe, args):
            einzeln.append(args)
            return 0
        tot = threading.Thread(target=lambda: None)
        tot.start()
        tot.join()
        with contextlib.redirect_stdout(io.StringIO()) as o:
            self.assertIs(zi.usb_access(True, helfer=zi.Helfer(nein), runner=runner), False)
            self.assertEqual(einzeln, [])                   # abgelehnt heisst abgelehnt, nicht noch einmal fragen
            self.assertIs(zi.usb_access(True, helfer=zi.Helfer(lambda e, a: self.Proc(tot), 5), runner=runner), True)
        self.assertIn(zi.t("usb_denied"), o.getvalue())
        self.assertEqual(len(einzeln), 1)

    def test_echtes_programm_verbindet_sich_und_endet(self):
        """Eigener Prozess ohne Adminrechte und ohne Auftrag: Start, Verbindung, Ende. Beruehrt keine MK1."""
        ps = []

        def starter(exe, args):
            ps.append(subprocess.Popen([exe] + args, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
            return self.Proc(ps[0])
        h = zi.Helfer(starter, frist=30)
        h._start()
        self.assertIsNone(ps[0].poll())
        h.close()
        self.assertEqual(ps[0].wait(15), 0)


if __name__ == "__main__":
    unittest.main()
