#!/usr/bin/env python3
"""EEPROM-Werkzeug für die Maschine MK1 (Phase 3). Läuft in WSL mit pyusb; die Logik ist ohne Gerät testbar (tests/).

Zugriff auf das Boot-EEPROM (24xx64, 8 KB, I2C 0x51, 2-Byte-Adresse, 32-Byte-Seiten) über die EIGENE Firmware im RAM
(Vendor-Requests 0x58 I2C schreiben, 0x59 I2C lesen, 0x5C Ergebnis des letzten Schreibens) – kein NI-Code.

  pruefen <image.iic>                    Image prüfen (C2, Größe, VID/PID, bcdDevice < 0x11, Seriennummer, Ende-Satz)
  bauen <fw.iic> <aus.iic> [--serie S]   Firmware-Image mit Seriennummer (Standard: vom Gerät) zum Schreiben vorbereiten
  lesen <aus.bin>                        EEPROM zweimal lesen (8 KB), nur wenn beide Lesungen gleich sind speichern
  schreiben <image> --sha <SHA-256> --schreiben-freigegeben
                                         EEPROM schreiben – NUR mit ausdrücklicher Freigabe für genau dieses Image.
                                         Erlaubt sind: geprüftes eigenes Image oder das Original-Backup (Rückweg).
  retten <fw.iic> --serie S              Gerät mit ungültigem EEPROM (meldet sich als Cypress 04B4:8613) per 0xA0 mit der
                                         eigenen Firmware im RAM starten (danach z. B. Original zurückschreiben)

Schreib-Reihenfolge (absichtlich): 1) Seite 0 ungültig (0xFF) → bricht danach etwas ab, startet die FX2 als leerer
Cypress-Chip und ist per RAM-Laden zu retten; 2) Seiten 1..n schreiben und prüfen; 3) Seite 0 zuletzt; 4) alles zurücklesen.
"""
import argparse
import hashlib
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import mk1pack  # noqa: E402

VID, PID = 0x17CC, 0x0808
CY_VID, CY_PID = 0x04B4, 0x8613          # FX2LP ohne gültiges EEPROM
EE_ADR = 0x51
GROESSE = 8192
SEITE = 32
PLATZHALTER = 'SN-XXXXXXXXXXXXX'
BELEGUNG = 0x1F60                        # ab Firmware v7: Re:Edit-Belegung 0x1F60..0x1FFF (tools/reedit/mk1cfg.py) – nie überschreiben
ORIGINAL_SHA = '955afb6f2ffee0be55f23d150ef148f8033910a7dc086c91252a4ab8db99bad5'   # original/mk1_eeprom_8k_original.bin
HIER = os.path.dirname(os.path.abspath(__file__))
BACKUP = os.path.join(HIER, '..', 'original', 'mk1_eeprom_8k_original.bin')


class Fehler(Exception):
    pass


def sha(b):
    return hashlib.sha256(bytes(b)).hexdigest()


# ---------------------------------------------------------------- Image prüfen
def c2_saetze(img):
    """Liefert [(adresse, daten)] und die Länge bis einschließlich Ende-Satz; wirft Fehler bei Unstimmigkeiten."""
    if len(img) < 8 or img[0] != 0xC2:
        raise Fehler('kein C2-Image')
    o, out = 8, []
    while True:
        if o + 4 > len(img):
            raise Fehler('kein Ende-Satz')
        ln = (img[o] << 8) | img[o + 1]
        adr = (img[o + 2] << 8) | img[o + 3]
        if ln & 0x8000:
            if ln != 0x8001 or adr != 0xE600 or o + 5 > len(img) or img[o + 4] != 0x00:
                raise Fehler('Ende-Satz ungültig')
            return out, o + 5
        ln &= 0x3FF
        if ln == 0 or o + 4 + ln > len(img):
            raise Fehler('Satz bei %d ungültig' % o)
        if adr + ln > 0x4000:
            raise Fehler('Satz %#06x+%d reicht über das RAM-Ende 0x4000' % (adr, ln))
        out.append((adr, bytes(img[o + 4:o + 4 + ln])))
        o += 4 + ln


def device_deskriptor(img):
    i = bytes(img).find(bytes([18, 1, 0x00, 0x02, 0, 0, 0, 64, VID & 0xFF, VID >> 8, PID & 0xFF, PID >> 8]))
    if i < 0:
        raise Fehler('Device-Deskriptor 17CC:0808 nicht im Image')
    return i, img[i + 12] | (img[i + 13] << 8)


def pruefen(img, mit_serie=True):
    """Prüft ein eigenes Firmware-Image fürs EEPROM. Gibt Liste von Klartext-Befunden zurück, wirft Fehler."""
    img = bytes(img)
    saetze, ende = c2_saetze(img)
    befund = ['C2-Image, %d Sätze, Ende-Satz bei Byte %d' % (len(saetze), ende - 5)]
    if ende != len(img):
        raise Fehler('Daten hinter dem Ende-Satz (%d Byte)' % (len(img) - ende))
    if len(img) > GROESSE:
        raise Fehler('Image %d Byte > EEPROM %d Byte' % (len(img), GROESSE))
    if img[7] & 0x01:
        raise Fehler('Konfig-Byte %#04x: DISCON gesetzt' % img[7])
    inhalt = img
    if mk1pack.ist_gepackt(img):                   # gepackt: wie der Entpacker beim Start auspacken und den Inhalt prüfen
        try:
            inhalt = mk1pack.entpacken(img)
        except (ValueError, IndexError) as e:
            raise Fehler('gepacktes Image lässt sich nicht entpacken: %s' % e)
        befund.append('gepackt, entpackt im Nachrechnen ohne Fehler')
    _, bcd = device_deskriptor(inhalt)
    if bcd >= 0x0011:
        raise Fehler('bcdDevice %#06x >= 0x0011 – NI-Treiber würde FW 17 nicht mehr laden' % bcd)
    befund.append('Device-Deskriptor 17CC:0808, bcdDevice %#06x (< 0x11: NI-Treiber lädt am Rechner weiter FW 17)' % bcd)
    if mit_serie:
        if PLATZHALTER.encode('utf-16le') in img:
            raise Fehler('Seriennummer-Platzhalter noch im Image – erst "bauen"')
        befund.append('Seriennummer eingesetzt')
    # 100 kHz: main.c setzt I2CTL (0xE67A) = 0 → Befehlsfolge MOV DPTR,#E67A; CLR A; MOVX @DPTR,A
    if bytes([0x90, 0xE6, 0x7A, 0xE4, 0xF0]) not in inhalt:
        raise Fehler('kein "I2CTL = 0" im Code gefunden – bei 400 kHz blockiert der Zweit-Chip den Bus')
    befund.append('I2CTL = 0 (100 kHz) im Code')
    befund.append('Größe %d Byte (%d Seiten), SHA-256 %s' % (len(img), (len(img) + SEITE - 1) // SEITE, sha(img)))
    return befund


def bauen(fw, serie):
    fw = bytearray(fw)
    if len(serie) != len(PLATZHALTER):
        raise Fehler('Seriennummer %r hat nicht %d Zeichen' % (serie, len(PLATZHALTER)))
    ph = PLATZHALTER.encode('utf-16le')
    if fw.count(ph) != 1:
        raise Fehler('Platzhalter nicht genau einmal im Image')
    i = fw.find(ph)
    fw[i:i + len(ph)] = serie.encode('utf-16le')
    pruefen(fw)
    return bytes(fw)


# ---------------------------------------------------------------- Gerätezugriff über die eigene Firmware
class Mk1:
    def __init__(self, dev):
        self.d = dev

    def i2c_schreiben(self, adr7, daten):
        self.d.ctrl_transfer(0x40, 0x58, adr7, 0, bytes(daten), timeout=3000)
        return bytes(self.d.ctrl_transfer(0xC0, 0x5C, 0, 0, 1, timeout=1000)) == b"\x01"

    def i2c_lesen(self, adr7, n):
        return bytes(self.d.ctrl_transfer(0xC0, 0x59, adr7, 0, n, timeout=3000))

    def ee_lesen(self, start=0, n=GROESSE, stueck=64):
        out = bytearray()
        while len(out) < n:
            a = start + len(out)
            k = min(stueck, n - len(out))
            grund = ''
            for v in range(5):                          # Adresse setzen + lesen darf beliebig wiederholt werden
                try:
                    if self.i2c_schreiben(EE_ADR, [a >> 8, a & 0xFF]):
                        b = self.i2c_lesen(EE_ADR, k)
                        if len(b) == k:
                            out += b
                            break
                except OSError as e:                    # einzelner USB-Fehler
                    grund = ' (%s)' % e
                    time.sleep(0.05 * v)
                time.sleep(0.01)
            else:
                raise Fehler('EEPROM-Lesen bei %#06x fehlgeschlagen%s' % (a, grund))
        return bytes(out)

    def ee_warten(self, ms=200):
        """ACK-Polling: EEPROM antwortet erst nach dem internen Schreibzyklus (max. 5 ms)."""
        ende = time.time() + ms / 1000
        while time.time() < ende:
            if self.i2c_schreiben(EE_ADR, []):
                return True
            time.sleep(0.001)
        return False

    def ee_seite(self, adr, daten):
        assert adr % SEITE == 0 and len(daten) == SEITE
        grund = 'Schreibschutz?'
        for v in range(4):                              # dieselbe Seite noch einmal zu schreiben ist unschaedlich
            try:
                if self.i2c_schreiben(EE_ADR, bytes([adr >> 8, adr & 0xFF]) + bytes(daten)) and self.ee_warten():
                    if self.ee_lesen(adr, SEITE, SEITE) == bytes(daten):
                        return
            except (OSError, Fehler) as e:
                grund = str(e)
                time.sleep(0.1 * v)
            time.sleep(0.02)
        raise Fehler('Seite %#06x ließ sich nicht schreiben/prüfen (%s)' % (adr, grund))


def ziel_bauen(img, alt):
    """Zielinhalt: Image, Rest der letzten Seite mit 0xFF; alles dahinter bleibt wie es ist (wird nicht geschrieben) –
    dort liegt ab v7 die Re:Edit-Belegung (BELEGUNG..0x1FFF), sie übersteht also ein Firmware-Update."""
    n = (len(img) + SEITE - 1) // SEITE * SEITE
    return bytes(img) + b'\xFF' * (n - len(img))


def schreiben(mk1, img, sha_freigabe, backup, log=print):
    img = bytes(img)
    if sha(img) != sha_freigabe:
        raise Fehler('SHA-256 des Images passt nicht zur Freigabe')
    if sha(backup) != ORIGINAL_SHA or len(backup) != GROESSE:
        raise Fehler('Original-Backup fehlt oder hat den falschen SHA-256')
    wiederherstellen = (img == backup)
    if not wiederherstellen:
        if len(img) > BELEGUNG:
            raise Fehler('Image %d Byte reicht in den Belegungsbereich ab %#06x (höchstens %d Byte)' % (len(img), BELEGUNG, BELEGUNG))
        for z in pruefen(img):
            log('  ' + z)
    log('EEPROM lesen (vorher) …')
    vorher = mk1.ee_lesen()
    if mk1.ee_lesen() != vorher:
        raise Fehler('zwei Lesungen vorher unterschiedlich – Abbruch')
    bekannt = vorher == backup
    if not bekannt:
        try:
            _, ende = c2_saetze(vorher)
            pruefen(vorher[:ende])
            bekannt = True
            log('vorher: eigenes Image (%d Byte)' % ende)
        except Fehler:
            pass
    else:
        log('vorher: Original (SHA passt zum Backup)')
    if not bekannt and vorher[:SEITE] == bytes([0xFF]) * SEITE:
        bekannt = True                                  # Seite 0 ungültig = abgebrochener Schreibvorgang (eigener Schritt 1)
        log('vorher: abgebrochener Schreibvorgang (Seite 0 ungültig) – wird überschrieben')
    if not bekannt:
        raise Fehler('EEPROM-Inhalt vorher unbekannt (SHA %s) – Abbruch' % sha(vorher))
    ziel = backup if wiederherstellen else ziel_bauen(img, vorher)
    seiten = [a for a in range(0, len(ziel), SEITE)]
    log('Schritt 1: Seite 0 ungültig machen (Rettung dann über 04B4:8613 möglich)')
    mk1.ee_seite(0, b'\xFF' * SEITE)
    log('Schritt 2: %d Seiten schreiben' % (len(seiten) - 1))
    for a in seiten[1:]:
        if vorher[a:a + SEITE] != ziel[a:a + SEITE]:
            mk1.ee_seite(a, ziel[a:a + SEITE])
    log('Schritt 3: Seite 0 schreiben')
    mk1.ee_seite(0, ziel[0:SEITE])
    log('Schritt 4: zurücklesen und vergleichen')
    nachher = mk1.ee_lesen()
    if nachher[:len(ziel)] != ziel:
        raise Fehler('Rücklesen weicht ab!')
    if wiederherstellen and nachher != backup:
        raise Fehler('Rücklesen weicht vom Backup ab!')
    log('fertig: EEPROM = %s (Rücklesen gleich)' % ('Original' if wiederherstellen else 'eigenes Image'))
    return nachher


# ---------------------------------------------------------------- Kommandozeile (Gerät)
def geraet():
    import usb.core
    d = usb.core.find(idVendor=VID, idProduct=PID)
    if d is None:
        raise Fehler('Gerät nicht gefunden')
    if d.bcdDevice != 0x0010:
        raise Fehler('es läuft nicht die eigene Firmware (bcdDevice %#06x) – erst mk1usb.py load … --eigenes' % d.bcdDevice)
    return d


def main():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    s = p.add_subparsers(dest='c', required=True)
    a = s.add_parser('pruefen'); a.add_argument('image')
    a = s.add_parser('bauen'); a.add_argument('fw'); a.add_argument('aus'); a.add_argument('--serie')
    a = s.add_parser('lesen'); a.add_argument('aus')
    a = s.add_parser('schreiben'); a.add_argument('image'); a.add_argument('--sha', required=True)
    a.add_argument('--schreiben-freigegeben', action='store_true'); a.add_argument('--backup', default=BACKUP)
    a = s.add_parser('retten'); a.add_argument('fw'); a.add_argument('--serie', required=True)
    x = p.parse_args()
    try:
        if x.c == 'pruefen':
            img = open(x.image, 'rb').read()
            try:
                for z in pruefen(img, mit_serie=PLATZHALTER.encode('utf-16le') not in img):
                    print('ok  ', z)
            except Fehler as e:
                if sha(img) == ORIGINAL_SHA:
                    print('ok   Original-Backup (SHA passt) – als Rückweg schreibbar')
                else:
                    raise e
        elif x.c == 'bauen':
            fw = open(x.fw, 'rb').read()
            serie = x.serie
            if serie is None:
                import usb.util
                d = geraet(); serie = usb.util.get_string(d, d.iSerialNumber)
            out = bauen(fw, serie)
            if os.path.exists(x.aus):
                raise Fehler('%s gibt es schon – nicht überschreiben' % x.aus)
            open(x.aus, 'wb').write(out)
            for z in pruefen(out):
                print('ok  ', z)
        elif x.c == 'lesen':
            m = Mk1(geraet())
            a1 = m.ee_lesen(); a2 = m.ee_lesen()
            if a1 != a2:
                raise Fehler('zwei Lesungen unterschiedlich')
            if os.path.exists(x.aus):
                raise Fehler('%s gibt es schon – nicht überschreiben' % x.aus)
            open(x.aus, 'wb').write(a1)
            print('%s: %d Byte, SHA-256 %s%s' % (x.aus, len(a1), sha(a1), '  (= Original-Backup)' if sha(a1) == ORIGINAL_SHA else ''))
        elif x.c == 'schreiben':
            if not x.schreiben_freigegeben:
                raise Fehler('Schreiben nur mit --schreiben-freigegeben (ausdrückliche Freigabe für genau dieses Image)')
            img = open(x.image, 'rb').read()
            schreiben(Mk1(geraet()), img, x.sha, open(x.backup, 'rb').read())
            print('Jetzt aus- und einstecken: das Gerät startet aus dem EEPROM.')
        elif x.c == 'retten':
            import usb.core
            d = usb.core.find(idVendor=CY_VID, idProduct=CY_PID) or usb.core.find(idVendor=VID, idProduct=PID)
            if d is None:
                raise Fehler('weder 04B4:8613 noch 17CC:0808 gefunden')
            img = bauen(open(x.fw, 'rb').read(), x.serie)
            saetze, _ = c2_saetze(img)
            d.ctrl_transfer(0x40, 0xA0, 0xE600, 0, b'\x01', timeout=2000)
            for adr, daten in saetze:
                for k in range(0, len(daten), 16):
                    d.ctrl_transfer(0x40, 0xA0, adr + k, 0, daten[k:k + 16], timeout=2000)
            d.ctrl_transfer(0x40, 0xA0, 0xE600, 0, b'\x00', timeout=2000)
            print('eigene Firmware im RAM gestartet – meldet sich gleich als 17CC:0808 (bcdDevice 0x0010)')
    except Fehler as e:
        sys.exit('FEHLER: %s' % e)


if __name__ == '__main__':
    main()
