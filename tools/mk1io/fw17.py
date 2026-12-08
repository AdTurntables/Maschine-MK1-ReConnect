"""EEPROM-Zugriff ueber die I2C-Durchreiche von NIs FW 17 (caiaq-Befehl 0, docs/HARDWARE_FX2.md).

  schreiben  [00][Adr<<1][Laenge][NoStop][Daten]   Antwort [00][Status]          (Status 0 = ACK)
  lesen      [00][Adr<<1 | 1][Laenge][0]            Antwort [00][Status][Daten]   (Laenge <= 61)
  Geraeteinfo [01]                                  Antwort [01][FW-Version lo][hi][...]

Die Nachricht geht unter Windows per DeviceIoControl an NIs Treiber gbxusb (mk1io.winio): der schickt sie an EP 0x01
und liefert die Antwort von EP 0x81 zurueck. send(msg) -> Antwort-Bytes ist alles, was diese Klasse braucht - deshalb
ist sie ohne Geraet testbar (tests/test_installer.py).

ACK-Polling geht ueber die Durchreiche nicht sauber (ein Schreiben ohne Daten ist in FW 17 nicht belegt): nach jeder
Seite wird die Schreibzeit des 24xx64 (hoechstens 5 ms) abgewartet; ee_seite liest die Seite danach ohnehin zurueck
und wiederholt sie bei einer Abweichung.
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import mk1eeprom  # noqa: E402

CMD_I2C, CMD_INFO = 0x00, 0x01
MAX_LESEN = 32                      # FW 17 kann bis 61 Byte; 32 = eine EEPROM-Seite
SCHREIBZEIT = 0.008                 # s; 24xx64: max. 5 ms


class Fw17Fehler(OSError):
    pass


def msg_schreiben(adr7, daten, nostop=False):
    daten = bytes(daten)
    if len(daten) > 61:
        raise ValueError("I2C-Schreiben > 61 Byte")
    return bytes([CMD_I2C, (adr7 << 1) & 0xFE, len(daten), 1 if nostop else 0]) + daten


def msg_lesen(adr7, n):
    if not 0 < n <= 61:
        raise ValueError("I2C-Lesen: 1..61 Byte")
    return bytes([CMD_I2C, ((adr7 << 1) | 1) & 0xFF, n, 0])


class Fw17Mk1(mk1eeprom.Mk1):
    """mk1eeprom.Mk1 ueber FW 17. send(bytes) -> bytes (Antwort beginnt mit dem Befehlsbyte)."""

    def __init__(self, send, sleep=time.sleep):
        super().__init__(None)
        self.send, self.sleep = send, sleep

    def _antwort(self, msg):
        r = bytes(self.send(msg))
        if len(r) < 2 or r[0] != msg[0]:
            raise Fw17Fehler(0, "unerwartete Antwort von FW 17: %s" % r[:8].hex(" "))
        return r

    def info(self):
        """FW-Version aus GET_DEVICE_INFO (FW 17 -> 0x11)."""
        r = self._antwort(bytes([CMD_INFO]))
        return r[1] | (r[2] << 8) if len(r) >= 3 else None

    def i2c_schreiben(self, adr7, daten):
        if not daten:                                   # "ACK-Polling": nur die Schreibzeit abwarten
            self.sleep(SCHREIBZEIT)
            return True
        return self._antwort(msg_schreiben(adr7, daten))[1] == 0

    def i2c_lesen(self, adr7, n):
        r = self._antwort(msg_lesen(adr7, n))
        return r[2:2 + n] if r[1] == 0 else b""

    def ee_lesen(self, start=0, n=mk1eeprom.GROESSE, stueck=MAX_LESEN):
        return super().ee_lesen(start, n, min(stueck, MAX_LESEN))
