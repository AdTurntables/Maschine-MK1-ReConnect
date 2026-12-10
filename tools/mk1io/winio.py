"""Windows: die MK1 ueber NIs Treiber "Maschine Controller" (gbxusb.sys 3.0.1) ansprechen - ohne Treibertausch,
ohne Adminrechte. Vorbild: tools/f1dfu/f1/winio.py aus Re:Connect F1 (gleiche NI-Treiberfamilie "Caiaq").

Belegt aus gbxusb.sys (x64, Ghidra, work/gbx; ANALYSE.md "Installer"):
  * Interface-GUID {619701DB-4776-4127-BAB5-D84B8644E530} (CreateDeviceInterface im Device::init)
  * IOCTL 0x80892018 (METHOD_BUFFERED) = Caiaq::USBDevice::ioctlUSBMessage: Eingabe = caiaq-Befehl ab dem
    Befehlsbyte, erlaubt sind die Befehle der Maske 0x1903 (0, 1, 8, 0x0B, 0x0C). Bei Befehl 0/1 wartet der Treiber
    auf die Antwort von EP 0x81 und gibt sie im Ausgabepuffer zurueck ([Befehl][Daten]).
  * Der Treiber laedt beim Einstecken FW 17 in den RAM, wenn bcdDevice < 0x11 ist - aber erst, nachdem seine
    prepareHardware genau ein Interface mit EP 0x81/0x01 gefunden hat. Das gilt nur fuer NIs Firmware (FW 13) im
    EEPROM. Mit Maschine MK1 - Re:Connect (USB-MIDI, bcdDevice 0x0010) bricht er ab (Code 10, am Geraet gesehen 07.12.2026):
    unter Windows laesst sich also nur eine MK1 mit NIs Firmware beschreiben, Update/Rueckweg nur ueber libusb (Mac).
[V] Am Geraet noch nicht geprueft (GUID und Antwortformat aus dem Code gelesen). Deshalb sucht interface_paths()
auch unter allen anderen Interface-Klassen nach Pfaden der MK1, und open_control() nimmt nur einen Pfad, der auf
GET_DEVICE_INFO mit FW 17 antwortet.
"""
import ctypes
import os
import winreg
from ctypes import wintypes

GUID = "{619701DB-4776-4127-BAB5-D84B8644E530}"
IOCTL_MSG = 0x80892018
VID, PID = 0x17CC, 0x0808
CY_VID, CY_PID = 0x04B4, 0x8613
SERVICE = "gbxusb_svc"

_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_k32.CreateFileW.restype = wintypes.HANDLE
_k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, ctypes.c_void_p,
                             wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_k32.DeviceIoControl.argtypes = [wintypes.HANDLE, wintypes.DWORD, ctypes.c_void_p, wintypes.DWORD,
                                 ctypes.c_void_p, wintypes.DWORD, ctypes.POINTER(wintypes.DWORD), ctypes.c_void_p]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]
_INVALID = wintypes.HANDLE(-1).value
_CLASSES = r"SYSTEM\CurrentControlSet\Control\DeviceClasses"


def _subkeys(root, path):
    out = []
    try:
        with winreg.OpenKey(root, path) as k:
            i = 0
            while True:
                try:
                    out.append(winreg.EnumKey(k, i))
                except OSError:
                    break
                i += 1
    except OSError:
        pass
    return out


def interface_paths():
    """Interface-Pfade der MK1: zuerst unter NIs GUID, dann alle anderen Klassen mit vid_17cc&pid_0808 (ohne MI_)."""
    out = []
    for name in _subkeys(winreg.HKEY_LOCAL_MACHINE, _CLASSES + "\\" + GUID):
        if not _ni_service(name):              # alter Eintrag aus der Zeit mit NI-Treiber
            continue
        out.append("\\\\?\\" + name[4:])
    for cls in _subkeys(winreg.HKEY_LOCAL_MACHINE, _CLASSES):
        if cls.lower() == GUID.lower():
            continue
        for name in _subkeys(winreg.HKEY_LOCAL_MACHINE, _CLASSES + "\\" + cls):
            low = name.lower()
            if "vid_17cc&pid_0808" in low and "&mi_" not in low and _ni_service(name):
                p = "\\\\?\\" + name[4:]
                if p not in out:
                    out.append(p)
    return out


def _ni_service(name):
    """Haengt das Geraet hinter diesem Interface-Namen an NIs Treiber? Nur dann bekommt es unsere IOCTLs
    (sonst z. B. usbccgp bei eigener Firmware)."""
    parts = name.split("#")
    if len(parts) < 4:
        return False
    key = r"SYSTEM\CurrentControlSet\Enum\USB" + "\\" + parts[1] + "\\" + parts[2]
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key) as k:
            return str(winreg.QueryValueEx(k, "Service")[0]).lower() == SERVICE.lower()
    except OSError:
        return False


def serial_from_path(path):
    """Instanz-ID aus dem Pfad \\\\?\\USB#VID_17CC&PID_0808#<Seriennummer>#{GUID} (Windows: ohne Leerzeichen am Ende)."""
    parts = path.split("#")
    return parts[2] if len(parts) >= 4 else None


class Transport:
    def __init__(self, path):
        h = _k32.CreateFileW(path, 0xC0000000, 3, None, 3, 0, None)
        if h == _INVALID or h is None:
            raise OSError(ctypes.get_last_error(), "MK1 nicht erreichbar: " + path)
        self.path, self.h = path, h

    def send(self, msg, outlen=64):
        ib = ctypes.create_string_buffer(bytes(msg), len(msg))
        ob = ctypes.create_string_buffer(outlen)
        ret = wintypes.DWORD(0)
        ok = _k32.DeviceIoControl(self.h, IOCTL_MSG, ib, len(msg), ob, outlen, ctypes.byref(ret), None)
        if not ok:
            raise OSError(ctypes.get_last_error(), "DeviceIoControl %#x fehlgeschlagen" % IOCTL_MSG)
        return ob.raw[:ret.value]

    def close(self):
        if self.h:
            _k32.CloseHandle(self.h)
            self.h = None

    def __enter__(self):
        return self

    def __exit__(self, *a):
        self.close()


def open_control(log=None):
    """(Transport, FW-Version) der ersten MK1, die ueber NIs Treiber antwortet, oder (None, None)."""
    from . import fw17
    for p in interface_paths():
        try:
            t = Transport(p)
        except OSError:
            continue
        try:
            ver = fw17.Fw17Mk1(t.send).info()
        except OSError as e:
            if log:
                log("  %s: %s" % (p, e))
            t.close()
            continue
        if ver == 0x11:
            return t, ver
        if log:
            log("  %s: FW-Version %r statt 17" % (p, ver))
        t.close()
    return None, None


def driver_installed():
    """Ist NIs Treiber "Maschine Controller" (Dienst gbxusb_svc) auf diesem Rechner eingerichtet?"""
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Services" + "\\" + SERVICE):
            pass
    except OSError:
        return False
    # Nach dem Entfernen des Treiberpakets bleibt der Dienst-Eintrag stehen, gbxusb.sys ist aber weg
    root = os.environ.get("SystemRoot", r"C:\Windows")
    return os.path.isfile(os.path.join(root, "System32", "drivers", "gbxusb.sys"))


def decode_rev(rev):
    """Windows schreibt bcdDevice mit Zeichen ab '0' weiter ('REV_000;' = 0x000B)."""
    return int("".join("%x" % (ord(c) - 48) for c in rev), 16)


def seen_devices():
    """[(VID, PID, bcdDevice, Instanz)] aller je an diesem Rechner gesehenen MK1 (auch leere FX2 04B4:8613)."""
    out = []
    for vid, pid in ((VID, PID), (CY_VID, CY_PID)):
        key = r"SYSTEM\CurrentControlSet\Enum\USB\VID_%04X&PID_%04X" % (vid, pid)
        for inst in _subkeys(winreg.HKEY_LOCAL_MACHINE, key):
            try:
                with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, key + "\\" + inst) as ki:
                    ids, _ = winreg.QueryValueEx(ki, "HardwareID")
            except OSError:
                continue
            for hid in ids:
                if "&REV_" in hid:
                    out.append((vid, pid, decode_rev(hid.split("&REV_")[1][:4]), inst))
                    break
    return out
