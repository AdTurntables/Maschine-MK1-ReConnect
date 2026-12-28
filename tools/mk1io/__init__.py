"""Zugriff auf das EEPROM der Maschine MK1 fuer den Installer - auf jedem System derselbe Ablauf (usbio.open_dev):
laeuft die eigene Firmware (bcdDevice 0x0010), direkt ueber ihre Vendor-Requests 0x58/0x59/0x5C, sonst wird sie vorher
per 0xA0 in den RAM geladen. Nur der USB-Zugang ist verschieden:

  Windows       WinUSB, der Treiber von Windows (mk1io.windrv weist ihn zu, mk1io.winusb spricht mit ihm)
  macOS/Linux   libusb (pyusb), kein Treiber noetig
"""
