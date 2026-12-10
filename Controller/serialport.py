"""Minimal Windows serial port (stdlib only) and USB-ID based port discovery."""
from __future__ import annotations

import ctypes
import time
import winreg
from ctypes import wintypes


class DeviceError(Exception):
    pass


class Transport:
    """Anything with write() and read_some(); drivers build on read_until()."""

    def write(self, data: bytes, char_delay: float = 0.0) -> None:
        raise NotImplementedError

    def read_some(self) -> bytes:
        raise NotImplementedError

    def flush_input(self) -> None:
        pass

    def close(self) -> None:
        pass

    def read_until(self, done, timeout: float = 1.0) -> bytes:
        buf = b""
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            buf += self.read_some()
            if buf and done(buf):
                return buf
        raise DeviceError(f"timeout waiting for reply (got {buf!r})")


class _Timeouts(ctypes.Structure):
    _fields_ = [(name, wintypes.DWORD) for name in (
        "ReadIntervalTimeout", "ReadTotalTimeoutMultiplier", "ReadTotalTimeoutConstant",
        "WriteTotalTimeoutMultiplier", "WriteTotalTimeoutConstant")]


_k32 = ctypes.WinDLL("kernel32", use_last_error=True)
_PTR = ctypes.c_void_p
_k32.CreateFileW.restype = wintypes.HANDLE
_k32.CreateFileW.argtypes = [wintypes.LPCWSTR, wintypes.DWORD, wintypes.DWORD, _PTR,
                             wintypes.DWORD, wintypes.DWORD, wintypes.HANDLE]
_k32.GetCommState.argtypes = [wintypes.HANDLE, _PTR]
_k32.SetCommState.argtypes = [wintypes.HANDLE, _PTR]
_k32.BuildCommDCBW.argtypes = [wintypes.LPCWSTR, _PTR]
_k32.SetCommTimeouts.argtypes = [wintypes.HANDLE, _PTR]
_k32.ReadFile.argtypes = [wintypes.HANDLE, _PTR, wintypes.DWORD, _PTR, _PTR]
_k32.WriteFile.argtypes = [wintypes.HANDLE, _PTR, wintypes.DWORD, _PTR, _PTR]
_k32.PurgeComm.argtypes = [wintypes.HANDLE, wintypes.DWORD]
_k32.CloseHandle.argtypes = [wintypes.HANDLE]


class SerialPort(Transport):
    """8N1, no flow control."""

    def __init__(self, port: str, baud: int, dtr: bool = False):
        self.port = port
        handle = _k32.CreateFileW(rf"\\.\{port}", 0xC0000000, 0, None, 3, 0, None)
        if handle in (None, wintypes.HANDLE(-1).value):
            raise DeviceError(f"cannot open {port}: {ctypes.WinError(ctypes.get_last_error()).strerror}")
        self._handle = handle
        try:
            dcb = ctypes.create_string_buffer(64)
            ctypes.c_uint32.from_buffer(dcb).value = 28  # DCBlength
            self._check(_k32.GetCommState(handle, dcb))
            self._check(_k32.BuildCommDCBW(f"baud={baud} parity=N data=8 stop=1 dtr={'on' if dtr else 'off'} rts=off", dcb))
            self._check(_k32.SetCommState(handle, dcb))
            # Return as soon as any byte arrives, else after 20 ms.
            timeouts = _Timeouts(0xFFFFFFFF, 0xFFFFFFFF, 20, 0, 500)
            self._check(_k32.SetCommTimeouts(handle, ctypes.byref(timeouts)))
        except DeviceError:
            self.close()
            raise

    def _check(self, ok: int) -> None:
        if not ok:
            raise DeviceError(f"{self.port}: {ctypes.WinError(ctypes.get_last_error()).strerror}")

    def _write(self, data: bytes) -> None:
        done = wintypes.DWORD()
        self._check(_k32.WriteFile(self._handle, data, len(data), ctypes.byref(done), None))
        if done.value != len(data):
            raise DeviceError(f"{self.port}: write timed out")

    def write(self, data: bytes, char_delay: float = 0.0) -> None:
        if not char_delay:
            self._write(data)
            return
        for i in range(len(data)):
            self._write(data[i:i + 1])
            time.sleep(char_delay)

    def read_some(self) -> bytes:
        buf = ctypes.create_string_buffer(256)
        done = wintypes.DWORD()
        self._check(_k32.ReadFile(self._handle, buf, len(buf), ctypes.byref(done), None))
        return buf.raw[:done.value]

    def flush_input(self) -> None:
        _k32.PurgeComm(self._handle, 0x0008)  # PURGE_RXCLEAR

    def close(self) -> None:
        if self._handle is not None:
            _k32.CloseHandle(self._handle)
            self._handle = None


def list_ports() -> list[str]:
    try:
        key = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"HARDWARE\DEVICEMAP\SERIALCOMM")
    except OSError:
        return []
    with key:
        ports = [winreg.EnumValue(key, i)[1] for i in range(winreg.QueryInfoKey(key)[1])]
    return sorted(ports, key=lambda p: (len(p), p))


def find_port(usb_key: str) -> str | None:
    """COM port of a device given its registry path under Enum, if it is plugged in."""
    path = rf"SYSTEM\CurrentControlSet\Enum\{usb_key}\Device Parameters"
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, path) as key:
            port = winreg.QueryValueEx(key, "PortName")[0]
    except OSError:
        return None
    return port if port in list_ports() else None
