"""Bronkhorst mini CORI-FLOW over ProPar ASCII, 38400 baud.

Parameter numbers are from "Operational instructions for digital multibus" 9.17.023.
Run this file to print one read-only snapshot.
"""
from __future__ import annotations

import struct

from serialport import DeviceError, SerialPort, Transport, find_port

USB_KEY = r"FTDIBUS\VID_0403+PID_6001+AH06UIQKA\0000"
BAUD = 38400
NODE = 0x80

CHAR, INT, FLOAT, STRING = 0x00, 0x20, 0x40, 0x60
# name: (process, parameter, type, string length)
PARAMS = {
    "setpoint_raw": (1, 1, INT, 0),
    "control_mode": (1, 4, CHAR, 0),
    "capacity": (1, 13, FLOAT, 0),
    "fluid": (1, 17, STRING, 10),
    "unit": (1, 31, STRING, 7),
    "flow": (33, 0, FLOAT, 0),
    "setpoint": (33, 3, FLOAT, 0),
    "temperature": (33, 7, FLOAT, 0),
    "counter": (104, 1, FLOAT, 0),
    "counter_unit": (104, 7, STRING, 4),
    "counter_mode": (104, 8, CHAR, 0),
    "model": (113, 2, STRING, 0),
    "serial": (113, 3, STRING, 0),
    "density": (116, 15, FLOAT, 0),
}
CONTROL_MODES = {0: "RS232 / bus setpoint", 1: "analog setpoint", 3: "valve closed",
                 8: "valve fully open", 12: "setpoint 0 %", 18: "RS232 setpoint", 22: "valve safe state"}


def frame(payload: bytes) -> bytes:
    return f":{len(payload):02X}{payload.hex().upper()}\r\n".encode("ascii")


def read_request(name: str) -> bytes:
    process, param, kind, length = PARAMS[name]
    payload = bytes([NODE, 0x04, process, kind | param, process, kind | param])
    if kind == STRING:
        payload += bytes([length])
    return frame(payload)


def write_request(name: str, value) -> bytes:
    process, param, kind, _ = PARAMS[name]
    packer = {CHAR: ">B", INT: ">H", FLOAT: ">f"}[kind]
    return frame(bytes([NODE, 0x01, process, kind | param]) + struct.pack(packer, value))


def unframe(reply: bytes) -> bytes:
    text = reply.decode("ascii", "replace").strip()
    try:
        if not text.startswith(":"):
            raise ValueError
        data = bytes.fromhex(text[1:])
    except ValueError:
        raise DeviceError(f"bad reply {reply!r}") from None
    if len(data) < 2 or data[0] != len(data) - 1:
        raise DeviceError(f"instrument error reply {text}")
    return data[1:]  # node, command, ...


def parse_value(name: str, body: bytes):
    process, param, kind, _ = PARAMS[name]
    if len(body) < 5 or body[1] != 0x02 or body[2] != process or body[3] != kind | param:
        raise DeviceError(f"unexpected reply for {name}: {body.hex()}")
    data = body[4:]
    if kind == STRING:
        length, chars = data[0], data[1:]
        chars = chars[:length] if length else chars.split(b"\0")[0]
        return chars.decode("latin-1").strip()
    if kind == FLOAT:
        return struct.unpack(">f", data[:4])[0]
    if kind == INT:
        return struct.unpack(">H", data[:2])[0]
    return data[0]


class FlowMeter:
    def __init__(self, transport: Transport):
        self.io = transport
        self._static: dict = {}

    @classmethod
    def open(cls, port: str | None = None) -> "FlowMeter":
        port = port or find_port(USB_KEY)
        if not port:
            raise DeviceError("flow meter not found")
        return cls(SerialPort(port, BAUD))

    def _transact(self, request: bytes) -> bytes:
        self.io.flush_input()
        self.io.write(request)
        return unframe(self.io.read_until(lambda b: b.endswith(b"\r\n")))

    def get(self, name: str):
        return parse_value(name, self._transact(read_request(name)))

    def set(self, name: str, value) -> None:
        body = self._transact(write_request(name, value))
        if len(body) < 3 or body[1] != 0x00 or body[2] != 0x00:
            raise DeviceError(f"write {name} refused: {body.hex()}")

    def identify(self) -> str:
        self._static = {n: self.get(n) for n in ("model", "serial", "fluid", "unit", "capacity")}
        return f"{self._static['model']} ({self._static['serial']})"

    def read(self) -> dict:
        if not self._static:
            self.identify()
        data = dict(self._static)
        for name in ("flow", "setpoint", "temperature", "density", "counter", "counter_unit",
                     "counter_mode", "control_mode"):
            try:
                data[name] = self.get(name)
            except DeviceError as error:
                if "reply" not in str(error) or "timeout" in str(error):
                    raise
                data[name] = None  # parameter not available on this instrument
        data["control_mode_name"] = CONTROL_MODES.get(data["control_mode"], str(data["control_mode"]))
        return data

    def set_setpoint(self, value: float) -> None:
        """Setpoint in the instrument's capacity unit. Only acts if a valve or pump is driven."""
        if not self._static:
            self.identify()
        if not 0 <= value <= self._static["capacity"]:
            raise DeviceError(f"setpoint must be 0-{self._static['capacity']:g} {self._static['unit']}")
        self.set("setpoint", value)

    def set_control_mode(self, mode: int) -> None:
        if mode not in (0, 3, 8, 12, 18):
            raise DeviceError(f"control mode {mode} is not allowed")
        self.set("control_mode", mode)

    def start_counter(self) -> None:
        self.set("counter_mode", 1)

    def stop_counter(self) -> None:
        self.set("counter_mode", 0)

    def reset_counter(self) -> None:
        self.set("counter", 0.0)

    def close(self) -> None:
        self.io.close()


if __name__ == "__main__":
    device = FlowMeter.open()
    try:
        print(device.identify())
        for key, value in device.read().items():
            print(f"{key:18} {value}")
    finally:
        device.close()
