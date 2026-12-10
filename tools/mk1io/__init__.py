"""Zugriff auf das EEPROM der Maschine MK1 fuer den Installer - je nach System ein anderer Weg, dieselbe Schnittstelle
(mk1eeprom.Mk1: ee_lesen, ee_seite):

  Windows  NIs Treiber "Maschine Controller" (gbxusb.sys) laedt bei jedem Einstecken NIs FW 17 in den RAM. Deren
           I2C-Durchreiche (caiaq-Befehl 0) erreicht man ohne Treibertausch und ohne Adminrechte ueber
           DeviceIoControl 0x80892018 (mk1io.winio, mk1io.fw17). Nur fuer eine MK1 mit NIs Firmware: mit
           Maschine MK1 - Re:Connect startet NIs Treiber nicht (Code 10).
  macOS    libusb (pyusb): laeuft die eigene Firmware (bcdDevice 0x0010), direkt ueber ihre Vendor-Requests
  Linux    0x58/0x59/0x5C; sonst wird sie vorher per 0xA0 in den RAM geladen (mk1io.usbio).
"""
