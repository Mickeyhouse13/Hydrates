"""TE Technology TC-36-25 RS232 temperature controller (manual drawing #4637 Rev. K, Appendix C).

The manual lists 9600 baud; the unit on this bench answers at 115200.
Run this file to print one read-only snapshot.
"""
from __future__ import annotations

from serialport import DeviceError, SerialPort, Transport, find_port

USB_KEY = r"FTDIBUS\VID_0403+PID_6001+A7Z6BBECA\0000"
BAUD = 115200
SETPOINT_RANGE = (-20.0, 100.0)  # deg C, control range of the standard thermistor

READ = {"temperature": "01", "power": "02", "desired": "03", "alarms": "05", "input2": "06",
        "set_type": "42", "control_type": "44", "output": "46", "setpoint": "50",
        "band": "51", "integral": "52", "derivative": "53", "units": "4b"}
WRITE = {"setpoint": "1c", "band": "1d", "integral": "1e", "derivative": "1f",
         "set_type": "29", "control_type": "2b", "output": "2d", "alarm_reset": "33"}

ALARM_BITS = ("high", "low", "computer", "over-current", "open sensor 1", "open sensor 2",
              "low input voltage")
SET_TYPES = ("computer", "potentiometer", "0-5 V", "0-20 mA", "differential", "keypad")
CONTROL_TYPES = ("deadband", "PID", "computer")


def checksum(body: str) -> str:
    return format(sum(body.encode("ascii")) % 256, "02x")


def encode(command: str, value: int = 0, address: str = "00") -> bytes:
    body = f"{address}{command}{value & 0xFFFFFFFF:08x}"
    return f"*{body}{checksum(body)}\r".encode("ascii")


def decode(reply: bytes) -> int:
    text = reply.decode("ascii", "replace")
    start = text.rfind("*")
    data, check = text[start + 1:start + 9], text[start + 9:start + 11]
    if start < 0 or text[start + 11:start + 12] != "^" or check != checksum(data):
        raise DeviceError(f"bad reply {reply!r}")
    if data == "XXXXXXXX":
        raise DeviceError("controller rejected the checksum")
    value = int(data, 16)
    return value - (1 << 32) if value >= 1 << 31 else value


class TemperatureController:
    def __init__(self, transport: Transport):
        self.io = transport

    @classmethod
    def open(cls, port: str | None = None) -> "TemperatureController":
        port = port or find_port(USB_KEY)
        if not port:
            raise DeviceError("temperature controller not found")
        return cls(SerialPort(port, BAUD))

    def _transact(self, command: str, value: int = 0) -> int:
        self.io.flush_input()
        # The manual asks for about 1 ms between characters.
        self.io.write(encode(command, value), char_delay=0.001)
        return decode(self.io.read_until(lambda b: b.endswith(b"^")))

    def identify(self) -> str:
        self._transact(READ["temperature"])
        return "TE Technology TC-36-25"

    def read(self) -> dict:
        raw = {name: self._transact(code) for name, code in READ.items()}
        alarms = [name for bit, name in enumerate(ALARM_BITS) if raw["alarms"] & 1 << bit]
        return {
            "temperature": raw["temperature"] / 100,
            "input2": raw["input2"] / 100,
            "setpoint": raw["setpoint"] / 100,
            "desired": raw["desired"] / 100,
            "power_pct": raw["power"] / 511 * 100,
            "output_on": raw["output"] == 1,
            "alarms": ", ".join(alarms) or "none",
            "units": "°C" if raw["units"] == 1 else "°F",
            "set_type": _name(SET_TYPES, raw["set_type"]),
            "control_type": _name(CONTROL_TYPES, raw["control_type"]),
            "band": raw["band"] / 100,
            "integral": raw["integral"] / 100,
            "derivative": raw["derivative"] / 100,
        }

    def _write(self, name: str, value: int) -> None:
        echoed = self._transact(WRITE[name], value)
        if name != "alarm_reset" and echoed != value:
            raise DeviceError(f"{name}: sent {value}, controller echoed {echoed}")

    def set_temperature(self, celsius: float) -> None:
        low, high = SETPOINT_RANGE
        if not low <= celsius <= high:
            raise DeviceError(f"setpoint must be between {low} and {high} °C")
        if self._transact(READ["units"]) != 1:
            raise DeviceError("controller is in °F; switch it to °C first")
        self._write("setpoint", round(celsius * 100))

    def set_output(self, on: bool) -> None:
        self._write("output", int(on))

    def set_pid(self, band: float, integral: float, derivative: float) -> None:
        if min(band, integral, derivative) < 0:
            raise DeviceError("PID values cannot be negative")
        for name, value in (("band", band), ("integral", integral), ("derivative", derivative)):
            self._write(name, round(value * 100))

    def use_computer_setpoint(self) -> None:
        self._write("set_type", 0)

    def use_pid_control(self) -> None:
        self._write("control_type", 1)

    def reset_alarms(self) -> None:
        self._write("alarm_reset", 0)

    def close(self) -> None:
        self.io.close()


def _name(names: tuple, index: int) -> str:
    return names[index] if 0 <= index < len(names) else f"unknown ({index})"


if __name__ == "__main__":
    device = TemperatureController.open()
    try:
        for key, value in device.read().items():
            print(f"{key:14} {value}")
    finally:
        device.close()
