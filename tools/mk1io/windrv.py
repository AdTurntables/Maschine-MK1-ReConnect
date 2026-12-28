"""Windows: angesteckte MK1 finden und den WinUSB-Treiber von Windows zuweisen bzw. wieder loesen.

Warum nicht ueber NIs Treiber (so war es in Beta 1): gbxusb.sys 3.0.1 gibt Antworten auf Befehl 0 (I2C) nie an das
Programm zurueck (Disassemblat, Issue 1). WinUSB (winusb.inf/winusb.sys) gehoert zu Windows und ist signiert; er wird nur
diesem einen Geraet zugewiesen. Es wird nichts heruntergeladen und kein eigener Treiber installiert.

Zuweisen (Adminrechte): alten Treiber loesen (DIIDFLAG_INSTALLNULLDRIVER, leert auch die Geraeteklasse), dann aus
winusb.inf "WinUsb Device" waehlen und mit DiInstallDevice setzen. Vorher kommt unsere Interface-GUID in die Geraete-
Einstellungen; sie ist auch das Kennzeichen, dass die Zuweisung von uns stammt - nur solche werden wieder geloest.

Am Geraet gesehen (28.12.2026, Windows 11): Windows vergibt den Treiber neu, sobald sich die Hardware-ID aendert, also
auch nur bcdDevice (REV_). Eine Zuweisung bei FW 17 ist nach dem Neueinstecken (FW 13) weg, eine bei FW 13 nach dem
RAM-Laden der eigenen Firmware (0x0010). Darum weist mk1_installer.usb_do nach dem Laden noch einmal zu.
"""
import ctypes
import glob
import os
import re
import subprocess
import time
import winreg
from ctypes import wintypes

VID, PID = 0x17CC, 0x0808
CY_VID, CY_PID = 0x04B4, 0x8613                 # FX2LP ohne gueltiges EEPROM
GUID = "{8A3C6E0B-5B0E-4C0B-9D57-6D6B31524543}"  # unsere Interface-GUID
ENUM = r"SYSTEM\CurrentControlSet\Enum"
_INSTANZ = re.compile(r"USB\\VID_(17CC&PID_0808|04B4&PID_8613)\\[^\\/\"]+", re.IGNORECASE)
_INF_USB = re.compile(r"VID_17CC&PID_0808", re.IGNORECASE)
_INF_ID = re.compile(r"VID_17CC&PID_0808|NIUSB_ENUM\\NIGBX_AVS", re.IGNORECASE)   # gbxusb.inf und gbxavs.inf
_HKLM = winreg.HKEY_LOCAL_MACHINE
_P = ctypes.c_void_p
_INVALID = ctypes.c_void_p(-1).value


class _GUID(ctypes.Structure):
    _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]


class _DEVINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("ClassGuid", _GUID), ("DevInst", wintypes.DWORD), ("Reserved", _P)]


class _PARAMS(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("Flags", wintypes.DWORD), ("FlagsEx", wintypes.DWORD),
                ("hwnd", wintypes.HWND), ("handler", _P), ("context", _P), ("queue", _P), ("reserved1", _P),
                ("reserved2", wintypes.DWORD), ("DriverPath", wintypes.WCHAR * 260)]


class _DRVINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.DWORD), ("DriverType", wintypes.DWORD), ("Reserved", _P),
                ("Description", wintypes.WCHAR * 256), ("MfgName", wintypes.WCHAR * 256),
                ("ProviderName", wintypes.WCHAR * 256), ("DriverDate", wintypes.FILETIME),
                ("DriverVersion", ctypes.c_ulonglong)]


def _dll(name, protos):
    d = ctypes.WinDLL(name, use_last_error=True)
    for fn, res, args in protos:
        f = getattr(d, fn)
        f.restype, f.argtypes = res, args
    return d


_B, _D, _S = wintypes.BOOL, wintypes.DWORD, wintypes.LPCWSTR
_setup = _dll("setupapi", [
    ("SetupDiCreateDeviceInfoList", _P, [_P, wintypes.HWND]),
    ("SetupDiDestroyDeviceInfoList", _B, [_P]),
    ("SetupDiOpenDeviceInfoW", _B, [_P, _S, wintypes.HWND, _D, _P]),
    ("SetupDiGetDeviceInstallParamsW", _B, [_P, _P, _P]),
    ("SetupDiSetDeviceInstallParamsW", _B, [_P, _P, _P]),
    ("SetupDiBuildDriverInfoList", _B, [_P, _P, _D]),
    ("SetupDiEnumDriverInfoW", _B, [_P, _P, _D, _D, _P]),
    ("SetupDiOpenDevRegKey", _P, [_P, _P, _D, _D, _D, _D]),
    ("SetupDiCreateDevRegKeyW", _P, [_P, _P, _D, _D, _D, _P, _S]),
])
_newdev = _dll("newdev", [
    ("DiInstallDevice", _B, [wintypes.HWND, _P, _P, _P, _D, _P]),
    ("DiUninstallDevice", _B, [wintypes.HWND, _P, _P, _D, _P]),
])
_cfg = _dll("cfgmgr32", [
    ("CM_Get_Device_ID_List_SizeW", _D, [_P, _S, _D]),
    ("CM_Get_Device_ID_ListW", _D, [_S, _P, _D, _D]),
    ("CM_Locate_DevNodeW", _D, [_P, _S, _D]),
    ("CM_Get_DevNode_Status", _D, [_P, _P, _D, _D]),
    ("CM_Reenumerate_DevNode", _D, [_D, _D]),
])

DIF_ENUMSINGLEINF, DIFX_ALLOWEXCLUDED, SPDIT_CLASSDRIVER = 0x00010000, 0x00000800, 1
DIIDFLAG_INSTALLNULLDRIVER = 0x00000004
DICS_FLAG_GLOBAL, DIREG_DEV, KEY_RW = 1, 1, 0x20019 | 0x20006
CM_ENUMERATOR, CM_PRESENT = 0x1, 0x100
DN_HAS_PROBLEM = 0x400


class DrvError(OSError):
    pass


def _need(ok, what):
    if not ok:
        e = ctypes.get_last_error()
        raise DrvError(e, "%s: Windows error %d (0x%08X)" % (what, e, e & 0xFFFFFFFF))


# --------------------------------------------------------------------------------------------- Geraete finden
def decode_rev(rev):
    """Windows schreibt bcdDevice mit Zeichen ab '0' weiter ('REV_000;' = 0x000B)."""
    return int("".join("%x" % (ord(c) - 48) for c in rev), 16)


def _ids(flags):
    n = wintypes.ULONG(0)
    if _cfg.CM_Get_Device_ID_List_SizeW(ctypes.byref(n), "USB", flags) or not n.value:
        return []
    buf = ctypes.create_unicode_buffer(n.value + 64)
    if _cfg.CM_Get_Device_ID_ListW("USB", buf, len(buf), flags):
        return []
    return [s for s in buf[:].split("\0") if s]


def _reg(path, name):
    try:
        with winreg.OpenKey(_HKLM, path) as k:
            return winreg.QueryValueEx(k, name)[0]
    except OSError:
        return None


class Dev:
    """Eine MK1 (oder leere FX2) aus Sicht von Windows."""

    def __init__(self, instance):
        self.instance = instance
        key = ENUM + "\\" + instance
        up = instance.upper()
        self.blank = "VID_04B4" in up
        self.service = str(_reg(key, "Service") or "").lower()
        self.bcd = None
        for h in _reg(key, "HardwareID") or []:
            m = re.search(r"&REV_(.{4})", h, re.IGNORECASE)
            if m:
                try:
                    self.bcd = decode_rev(m.group(1))
                except ValueError:
                    pass
                break
        g = _reg(key + r"\Device Parameters", "DeviceInterfaceGUIDs") or []
        self.guids = [g] if isinstance(g, str) else list(g)
        self.problem = self._problem()

    def _problem(self):
        node, st, pr = wintypes.DWORD(0), wintypes.ULONG(0), wintypes.ULONG(0)
        if _cfg.CM_Locate_DevNodeW(ctypes.byref(node), self.instance, 0):
            return None
        if _cfg.CM_Get_DevNode_Status(ctypes.byref(st), ctypes.byref(pr), node.value, 0):
            return None
        return pr.value if st.value & DN_HAS_PROBLEM else 0

    @property
    def winusb(self):
        return self.service == "winusb"

    @property
    def ready(self):
        """WinUSB samt Interface-GUID: nur so laesst sich das Geraet oeffnen."""
        return self.winusb and bool(self.guids)

    @property
    def ours(self):
        return self.winusb and GUID.lower() in [g.lower() for g in self.guids]


def devices(present=True):
    """[Dev] aller MK1 und leeren FX2 (nur die Geraete selbst, nicht ihre Interfaces MI_xx)."""
    flags = CM_ENUMERATOR | (CM_PRESENT if present else 0)
    return [Dev(i) for i in _ids(flags) if _INSTANZ.fullmatch(i)]


def driver_packages(nur_usb=False):
    """[(oemNN.inf, Version)] installierter Treiberpakete fuer die MK1 (NIs Treiber, auch Zadig). nur_usb: nur die, die
    das USB-Geraet selbst uebernehmen (gbxusb.inf), nicht NIs Beipack gbxavs.inf."""
    out = []
    root = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "INF")
    for p in sorted(glob.glob(os.path.join(root, "oem*.inf"))):
        try:
            with open(p, "rb") as fh:
                raw = fh.read()
        except OSError:
            continue
        txt = raw.decode("utf-16", "replace") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("latin-1")
        if (_INF_USB if nur_usb else _INF_ID).search(txt):
            m = re.search(r"^\s*DriverVer\s*=\s*(.+?)\s*$", txt, re.IGNORECASE | re.MULTILINE)
            out.append((os.path.basename(p), m.group(1) if m else "?"))
    return out


# --------------------------------------------------------------------------------------------- Treiber setzen/loesen
class _Info:
    """SetupAPI-Geraeteliste mit genau einem Geraet."""

    def __init__(self, instance):
        if not _INSTANZ.fullmatch(instance):
            raise DrvError(87, "not an MK1: %r" % instance)
        self.h = _setup.SetupDiCreateDeviceInfoList(None, None)
        _need(self.h not in (None, _INVALID), "SetupDiCreateDeviceInfoList")
        self.d = _DEVINFO()
        self.d.cbSize = ctypes.sizeof(self.d)
        try:
            _need(_setup.SetupDiOpenDeviceInfoW(self.h, instance, None, 0, ctypes.byref(self.d)), "SetupDiOpenDeviceInfo")
        except DrvError:
            self.__exit__()
            raise

    def __enter__(self):
        return self

    def __exit__(self, *a):
        _setup.SetupDiDestroyDeviceInfoList(self.h)

    def install(self, drv, flags=0):
        """True = der alte Treiber laeuft noch (Geraet war in Benutzung): neu einstecken oder Neustart noetig."""
        reboot = wintypes.BOOL(0)
        _need(_newdev.DiInstallDevice(None, self.h, ctypes.byref(self.d), ctypes.byref(drv) if drv else None, flags,
                                      ctypes.byref(reboot)), "DiInstallDevice")
        return bool(reboot.value)

    def set_guid(self):
        """Unsere Interface-GUID in "Device Parameters" eintragen (verschwindet mit dem Geraete-Eintrag wieder)."""
        k = _setup.SetupDiCreateDevRegKeyW(self.h, ctypes.byref(self.d), DICS_FLAG_GLOBAL, 0, DIREG_DEV, None, None)
        if k in (None, _INVALID):
            k = _setup.SetupDiOpenDevRegKey(self.h, ctypes.byref(self.d), DICS_FLAG_GLOBAL, 0, DIREG_DEV, KEY_RW)
        _need(k not in (None, _INVALID), "SetupDiOpenDevRegKey")
        try:
            winreg.SetValueEx(k, "DeviceInterfaceGUIDs", 0, winreg.REG_MULTI_SZ, [GUID])
        finally:
            winreg.CloseKey(k)

    def winusb_driver(self):
        p = _PARAMS()
        p.cbSize = ctypes.sizeof(p)
        _need(_setup.SetupDiGetDeviceInstallParamsW(self.h, ctypes.byref(self.d), ctypes.byref(p)),
              "SetupDiGetDeviceInstallParams")
        p.Flags |= DIF_ENUMSINGLEINF
        p.FlagsEx |= DIFX_ALLOWEXCLUDED
        p.DriverPath = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "INF", "winusb.inf")
        _need(_setup.SetupDiSetDeviceInstallParamsW(self.h, ctypes.byref(self.d), ctypes.byref(p)),
              "SetupDiSetDeviceInstallParams")
        _need(_setup.SetupDiBuildDriverInfoList(self.h, ctypes.byref(self.d), SPDIT_CLASSDRIVER),
              "SetupDiBuildDriverInfoList")
        first, i = None, 0
        while True:
            r = _DRVINFO()
            r.cbSize = ctypes.sizeof(r)
            if not _setup.SetupDiEnumDriverInfoW(self.h, ctypes.byref(self.d), SPDIT_CLASSDRIVER, i, ctypes.byref(r)):
                break
            if r.Description.lower() == "winusb device":
                return r
            first, i = first or r, i + 1
        # Beschreibung ist uebersetzbar; der erste Eintrag der INF ist "WinUsb Device"
        if first is None:
            raise DrvError(1168, "winusb.inf: no driver entry")
        return first


def assign_winusb(instance, sleep=time.sleep):
    """WinUSB zuweisen (Adminrechte). Schlaegt es fehl, bekommt das Geraet seinen normalen Treiber zurueck.
    True = Windows konnte den alten Treiber nicht anhalten: erst nach dem Neueinstecken bzw. Neustart wirksam."""
    with _Info(instance) as i:
        reboot = i.install(None, DIIDFLAG_INSTALLNULLDRIVER)
    sleep(0.7)
    try:
        with _Info(instance) as i:
            i.set_guid()
            return i.install(i.winusb_driver()) or reboot
    except OSError:
        try:
            release(instance)
        except OSError:
            pass                                        # der erste Fehler ist der wichtige
        rescan()
        raise


def release(instance):
    """Zuweisung loesen: Geraete-Eintrag entfernen. Beim naechsten Anstecken waehlt Windows den Treiber neu.
    True = Windows braucht dafuer einen Neustart."""
    reboot = wintypes.BOOL(0)
    with _Info(instance) as i:
        _need(_newdev.DiUninstallDevice(None, i.h, ctypes.byref(i.d), 0, ctypes.byref(reboot)), "DiUninstallDevice")
    return bool(reboot.value)


def rescan():
    node = wintypes.DWORD(0)
    if not _cfg.CM_Locate_DevNodeW(ctypes.byref(node), None, 0):
        _cfg.CM_Reenumerate_DevNode(node.value, 0)


def delete_package(inf):
    if not re.fullmatch(r"oem\d+\.inf", inf, re.IGNORECASE):
        raise DrvError(87, "not a driver package: %r" % inf)
    exe = os.path.join(os.environ.get("SystemRoot", r"C:\Windows"), "System32", "pnputil.exe")
    r = subprocess.run([exe, "/delete-driver", inf, "/uninstall", "/force"], capture_output=True,
                       creationflags=0x08000000)
    if r.returncode not in (0, 3010):               # 3010 = Neustart noetig
        raise DrvError(r.returncode, "pnputil %s: %s" % (inf, r.stdout.decode("mbcs", "replace").strip()))
    return r.returncode == 3010


# --------------------------------------------------------------------------------------------- Adminrechte
def is_admin():
    return bool(ctypes.windll.shell32.IsUserAnAdmin())


class _SEI(ctypes.Structure):
    _fields_ = [("cbSize", _D), ("fMask", wintypes.ULONG), ("hwnd", wintypes.HWND), ("lpVerb", _S), ("lpFile", _S),
                ("lpParameters", _S), ("lpDirectory", _S), ("nShow", ctypes.c_int), ("hInstApp", _P), ("lpIDList", _P),
                ("lpClass", _S), ("hkeyClass", _P), ("dwHotKey", _D), ("hIcon", _P), ("hProcess", wintypes.HANDLE)]


def _k32():
    return _dll("kernel32", [("WaitForSingleObject", _D, [wintypes.HANDLE, _D]),
                             ("GetExitCodeProcess", _B, [wintypes.HANDLE, _P]), ("CloseHandle", _B, [wintypes.HANDLE])])


class Prozess:
    """Gestartetes Programm (Handle von ShellExecuteEx)."""

    def __init__(self, handle):
        self.handle, self.k = handle, _k32()

    def laeuft(self):
        return bool(self.k.WaitForSingleObject(self.handle, 0))

    def close(self):
        if self.handle:
            self.k.CloseHandle(self.handle)
            self.handle = None


def start_elevated(exe, args):
    """Startet exe mit Adminrechten (Windows fragt nach), ohne zu warten. DrvError 1223 = abgelehnt."""
    s = _SEI()
    s.cbSize = ctypes.sizeof(s)
    s.fMask = 0x00000040 | 0x00000100               # NOCLOSEPROCESS | NOASYNC
    s.lpVerb, s.lpFile, s.lpParameters, s.nShow = "runas", exe, subprocess.list2cmdline(args), 0
    shell = _dll("shell32", [("ShellExecuteExW", _B, [_P])])
    _need(shell.ShellExecuteExW(ctypes.byref(s)), "ShellExecuteEx")
    return Prozess(s.hProcess)


def run_elevated(exe, args, timeout=180):
    """Wie start_elevated, wartet aber auf das Ende. Exitcode."""
    p = start_elevated(exe, args)
    try:
        if p.k.WaitForSingleObject(p.handle, int(timeout * 1000)):
            raise DrvError(1460, "timeout")
        code = wintypes.DWORD(0)
        _need(p.k.GetExitCodeProcess(p.handle, ctypes.byref(code)), "GetExitCodeProcess")
        return code.value
    finally:
        p.close()
