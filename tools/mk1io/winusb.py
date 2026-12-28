"""Windows: MK1 ueber winusb.dll (gehoert zu Windows). Bietet nur, was mk1eeprom.Mk1 und mk1io.usbio brauchen: die
Felder idVendor/idProduct/bcdDevice und ctrl_transfer() wie bei pyusb. Jede Anfrage hat eine Zeitgrenze."""
import ctypes
from ctypes import wintypes

from . import windrv

_P = ctypes.c_void_p
_INVALID = ctypes.c_void_p(-1).value


class _SETUP(ctypes.Structure):
    _pack_ = 1
    _fields_ = [("bmRequestType", ctypes.c_ubyte), ("bRequest", ctypes.c_ubyte), ("wValue", wintypes.WORD),
                ("wIndex", wintypes.WORD), ("wLength", wintypes.WORD)]


_k32 = windrv._dll("kernel32", [
    ("CreateFileW", _P, [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, _P, wintypes.DWORD, wintypes.DWORD, _P]),
    ("CloseHandle", wintypes.BOOL, [_P]),
])
_wu = windrv._dll("winusb", [
    ("WinUsb_Initialize", wintypes.BOOL, [_P, _P]),
    ("WinUsb_Free", wintypes.BOOL, [_P]),
    ("WinUsb_GetDescriptor", wintypes.BOOL, [_P, ctypes.c_ubyte, ctypes.c_ubyte, wintypes.WORD, _P, wintypes.ULONG, _P]),
    ("WinUsb_ControlTransfer", wintypes.BOOL, [_P, _SETUP, _P, wintypes.ULONG, _P, _P]),
    ("WinUsb_SetPipePolicy", wintypes.BOOL, [_P, ctypes.c_ubyte, wintypes.ULONG, wintypes.ULONG, _P]),
])
PIPE_TRANSFER_TIMEOUT = 0x03


def _need(ok, what):
    if not ok:
        e = ctypes.get_last_error()
        raise OSError(e, "%s: Windows error %d" % (what, e))


class Device:
    def __init__(self, dev):
        """dev: windrv.Dev mit WinUSB"""
        self.instance, self.h, self.u = dev.instance, None, None
        err = None
        for guid in dev.guids:
            path = "\\\\?\\" + dev.instance.replace("\\", "#") + "#" + guid
            h = _k32.CreateFileW(path, 0xC0000000, 3, None, 3, 0x40000000, None)      # OVERLAPPED: verlangt WinUSB
            if h in (None, _INVALID):
                err = ctypes.get_last_error()
                continue
            self.h = h
            break
        if self.h is None:
            raise OSError(err or 2, "MK1 (WinUSB) cannot be opened: Windows error %s" % (err or "no interface"))
        u = _P()
        try:
            _need(_wu.WinUsb_Initialize(self.h, ctypes.byref(u)), "WinUsb_Initialize")
            self.u = u
            d = self.descriptor(1, 0, 0, 18)
            if len(d) != 18:
                raise OSError(13, "device descriptor too short")
        except OSError:
            self.close()
            raise
        self.idVendor, self.idProduct = d[8] | d[9] << 8, d[10] | d[11] << 8
        self.bcdDevice, self.iSerialNumber = d[12] | d[13] << 8, d[16]

    def descriptor(self, typ, idx, lang, n):
        buf, got = ctypes.create_string_buffer(n), wintypes.ULONG(0)
        _need(_wu.WinUsb_GetDescriptor(self.u, typ, idx, lang, buf, n, ctypes.byref(got)), "WinUsb_GetDescriptor")
        return buf.raw[:got.value]

    def serial(self):
        if not self.iSerialNumber:
            return None
        try:
            return self.descriptor(3, self.iSerialNumber, 0x0409, 255)[2:].decode("utf-16-le", "replace")
        except OSError:
            return None

    def ctrl_transfer(self, rt, rq, value=0, index=0, data=None, timeout=1000):
        ms = wintypes.ULONG(int(timeout or 1000))
        _need(_wu.WinUsb_SetPipePolicy(self.u, 0, PIPE_TRANSFER_TIMEOUT, 4, ctypes.byref(ms)), "WinUsb_SetPipePolicy")
        got = wintypes.ULONG(0)
        n = int(data or 0) if rt & 0x80 else len(data or b"")
        buf = ctypes.create_string_buffer(max(n, 1)) if rt & 0x80 else ctypes.create_string_buffer(bytes(data or b""), max(n, 1))
        _need(_wu.WinUsb_ControlTransfer(self.u, _SETUP(rt, rq, value, index, n), buf, n, ctypes.byref(got), None),
              "WinUSB request 0x%02X" % rq)
        return buf.raw[:got.value] if rt & 0x80 else got.value

    def close(self):
        if self.u is not None:
            _wu.WinUsb_Free(self.u)
            self.u = None
        if self.h is not None:
            _k32.CloseHandle(self.h)
            self.h = None
