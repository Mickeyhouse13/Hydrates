"""Harvard Apparatus PHD ULTRA syringe pump (user's guide 5419-002, "Pump Chain Commands").

Run this file to print one read-only snapshot.
"""
from __future__ import annotations

import re

from serialport import DeviceError, SerialPort, Transport, find_port

USB_KEY = r"USB\VID_1FE9&PID_1103\D401073"
BAUD = 115200  # USB virtual port, the value is not critical

RATE_UNITS = {"ul/min": "u/m", "ml/min": "m/m", "ul/hr": "u/h", "ml/hr": "m/h", "nl/min": "n/m"}
VOLUME_UNITS = ("ul", "ml", "nl")
PROMPTS = {":": "idle", ">": "infusing", "<": "withdrawing", "*": "STALLED", "T*": "target reached"}
# Anchored to a line start so a partial "00:02:00" is not taken for the idle prompt.
# Assumes pump address 0 (no address prefix).
_PROMPT = re.compile(rb"(?:^|\r)\n(T\*|[:><*])$")
_FL_PER_UL = 1e9


def number(value: float) -> str:
    if value <= 0:
        raise DeviceError("value must be greater than zero")
    return f"{value:.6f}".rstrip("0").rstrip(".")


class SyringePump:
    def __init__(self, transport: Transport):
        self.io = transport

    @classmethod
    def open(cls, port: str | None = None) -> "SyringePump":
        port = port or find_port(USB_KEY)
        if not port:
            raise DeviceError("syringe pump not found")
        return cls(SerialPort(port, BAUD))

    def _transact(self, command: str) -> tuple[str, str]:
        self.io.flush_input()
        self.io.write(f"{command}\r".encode("ascii"))
        reply = self.io.read_until(lambda b: _PROMPT.search(b) is not None)
        match = _PROMPT.search(reply)
        text = reply[:match.start()].decode("ascii", "replace").strip()
        return text, match.group(1).decode()

    def command(self, command: str) -> str:
        text, _ = self._transact(command)
        if "Command error" in text or "Argument error" in text:
            raise DeviceError(f"{command!r}: {' '.join(text.split())}")
        return text

    def _optional(self, command: str) -> str | None:
        """None when the pump's current mode does not offer the command."""
        try:
            return self.command(command)
        except DeviceError as error:
            if "Command error" in str(error):
                return None
            raise

    def identify(self) -> str:
        # A bare CR clears partial input and re-establishes comms after touchscreen use.
        self._transact("")
        return self.command("ver")

    def read(self) -> dict:
        text, prompt = self._transact("status")
        fields = text.split()
        if len(fields) != 4:
            raise DeviceError(f"unexpected status reply {text!r}")
        rate, millis, volume, flags = fields
        return {
            "state": PROMPTS[prompt],
            "running": flags[0] in "IW",
            "direction": "infuse" if flags[0] in "iI" else "withdraw",
            "stalled": flags[2] == "S",
            "target_reached": flags[5] == "T",
            # The pump reports the set rate even when idle.
            "rate_ul_min": int(rate) * 60 / _FL_PER_UL if flags[0] in "IW" else 0.0,
            "elapsed_s": int(millis) / 1000,
            "volume_ul": int(volume) / _FL_PER_UL,
            "diameter": self._optional("diameter"),
            "syringe_volume": self._optional("svolume"),
            "force": self._optional("force"),
            "infuse_rate": self._optional("irate"),
            "withdraw_rate": self._optional("wrate"),
            "target_volume": self._optional("tvolume"),
            "target_time": self._optional("ttime"),
        }

    # Settings
    def set_diameter(self, mm: float) -> None:
        self.command(f"diameter {number(mm)}")

    def set_syringe_volume(self, value: float, unit: str) -> None:
        if unit not in ("ul", "ml"):
            raise DeviceError("syringe volume must be in ul or ml")
        self.command(f"svolume {number(value)} {unit}")

    def set_force(self, percent: float) -> None:
        if not 1 <= percent <= 100:
            raise DeviceError("force must be 1-100 %")
        self.command(f"force {int(percent)}")

    def set_rate(self, direction: str, value: float, unit: str) -> None:
        command = {"infuse": "irate", "withdraw": "wrate"}[direction]
        self.command(f"{command} {number(value)} {RATE_UNITS[unit]}")

    def set_target_volume(self, value: float, unit: str) -> None:
        if unit not in VOLUME_UNITS:
            raise DeviceError(f"unknown volume unit {unit!r}")
        self.command(f"tvolume {number(value)} {unit}")

    def set_target_time(self, seconds: float) -> None:
        self.command(f"ttime {number(seconds)}")

    def clear_target(self) -> None:
        self.command("ctvolume")
        self.command("cttime")

    def clear_counters(self) -> None:
        self.command("cvolume")
        self.command("ctime")

    # Motion
    def infuse(self) -> None:
        self.command("irun")

    def withdraw(self) -> None:
        self.command("wrun")

    def stop(self) -> None:
        self.command("stop")

    def close(self) -> None:
        self.io.close()


if __name__ == "__main__":
    device = SyringePump.open()
    try:
        print(device.identify())
        for key, value in device.read().items():
            print(f"{key:16} {value}")
    finally:
        device.close()
