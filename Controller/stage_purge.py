"""MH-100 stage purge controller (Arduino UNO R4 Minima, firmware/stage_purge) over USB serial.

Line protocol, ASCII, 115200 baud. Every line in both directions ends with " *HH\\n", HH being the CRC-8
(polynomial 0x07, initial 0) of the text before " *". The controller answers each command with one line, except
"EVT? n", which returns the queued events after sequence number n and then an END line.

    ID?            ID model=MH100-STAGE-PURGE fw=1.0.0 serial=... commissioned=0|1
    READ           DATA t_ms=... seq=... mode=... (see FIELDS)
    EVT? n         EVT seq=.. t_ms=.. kind=.. detail=...   (repeated)   END last=.. lost=..
    MODE OFF|MANUAL|AUTO, ACK, END_WARMUP, COMMISSION, DECOMMISSION, CFG name=value
                   OK <what was done>  or  ERR <reason>
    CFG?           CFG name=value name=value ...

The board counts milliseconds from its own power-up (t_ms). This driver maps that onto the Windows host clock
(QueryPerformanceCounter, read with time.perf_counter) by tracking the smallest receive-minus-device offset, so each
sample carries an estimated acquisition time on the host clock and the receipt time separately.
Run this file to print one read-only snapshot.
"""
from __future__ import annotations

import math
import time
from collections import deque

import purge_logic as pl
from serialport import DeviceError, SerialPort, Transport, find_port

# Fill in after the board is first plugged in: Device Manager > Ports > Arduino UNO R4 > Details > Device instance
# path, with "\" as written there. Until then the port is chosen by hand on the Stage Purge page.
USB_KEY = r"USB\VID_2341&PID_0069\UNSET"
BAUD = 115200
MODEL = "MH100-STAGE-PURGE"
OFFSET_WINDOW = 60  # samples used for the device-to-host clock offset

# DATA field -> (reading key, kind). kind: f float, i int, s text
FIELDS = {
    "t_ms": ("device_ms", "i"), "seq": ("sample_seq", "i"), "mode": ("mode", "s"), "phase": ("phase", "s"),
    "valve": ("valve_cmd", "i"), "faults": ("fault_mask", "i"), "dry": ("dry", "i"),
    "flow": ("flow_slpm", "f"), "flow_st": ("flow_status", "s"), "flow_v": ("flow_volts", "f"),
    "s1": ("block_c", "f"), "s1_st": ("block_status", "s"),
    "s2": ("s2_c", "f"), "s2_st": ("s2_status", "s"), "s3": ("s3_c", "f"), "s3_st": ("s3_status", "s"),
    "air_t": ("air_c", "f"), "air_rh": ("air_rh_pct", "f"), "air_st": ("air_status", "s"),
    "room_t": ("room_c", "f"), "room_rh": ("room_rh_pct", "f"), "room_st": ("room_status", "s"),
    "dew": ("dew_c", "f"), "frost": ("frost_c", "f"), "room_dew": ("room_dew_c", "f"),
    "margin": ("margin_k", "f"), "probe": ("margin_probe_index", "i"), "unc": ("margin_unc_k", "f"),
    "flowok": ("flow_confirmed", "i"), "host_lost": ("host_lost", "i"), "comm": ("commissioned", "i"),
    "endwarm": ("end_warmup_needed", "i"), "evt": ("last_event_seq", "i"),
}
PROBES = ("none", "block surface", "surface 2", "surface 3")
STATUS_OF = {"flow_status": ("flow_slpm",), "block_status": ("block_c",), "s2_status": ("s2_c",),
             "s3_status": ("s3_c",), "air_status": ("air_c", "air_rh_pct"), "room_status": ("room_c", "room_rh_pct")}


def crc8(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte
        for _ in range(8):
            crc = ((crc << 1) ^ 0x07) & 0xFF if crc & 0x80 else (crc << 1) & 0xFF
    return crc


def encode(text: str) -> bytes:
    body = text.encode("ascii")
    return body + b" *" + f"{crc8(body):02X}".encode() + b"\n"


def decode(line: bytes) -> str:
    text = line.decode("ascii", "replace").strip()
    body, sep, check = text.rpartition(" *")
    if not sep or len(check) != 2 or f"{crc8(body.encode('ascii', 'replace')):02X}" != check.upper():
        raise DeviceError(f"bad line {line!r}")
    return body


def fields(text: str) -> dict:
    """'KIND a=1 b=x detail=rest of line' -> {'a': '1', 'b': 'x', 'detail': 'rest of line'}"""
    out = {}
    rest = text.partition(" ")[2]
    while rest:
        if rest.startswith("detail="):
            out["detail"] = rest[7:]
            break
        item, _, rest = rest.partition(" ")
        key, _, value = item.partition("=")
        out[key] = value
    return out


def parse_data(text: str) -> dict:
    raw = fields(text)
    reading = {}
    for key, (name, kind) in FIELDS.items():
        value = raw.get(key)
        if value is None:
            reading[name] = None
        elif kind == "s":
            reading[name] = value
        else:
            number = float(value)  # "nan" is a valid float
            reading[name] = None if math.isnan(number) else int(number) if kind == "i" else number
    return reading


class ClockMap:
    """Device milliseconds -> host perf_counter seconds. The smallest (receipt - device) offset seen recently is the
    one with the least transport delay; its spread is the timing uncertainty."""

    def __init__(self, window: int = OFFSET_WINDOW):
        self.offsets: deque = deque(maxlen=window)
        self.last_device_ms: int | None = None

    def add(self, device_ms: int, received_s: float) -> None:
        if self.last_device_ms is not None and device_ms < self.last_device_ms:
            self.offsets.clear()  # the board restarted: its clock started again from zero
        self.last_device_ms = device_ms
        self.offsets.append(received_s - device_ms / 1000.0)

    def to_host(self, device_ms: int) -> float | None:
        return device_ms / 1000.0 + min(self.offsets) if self.offsets else None

    def uncertainty_ms(self) -> float | None:
        """Spread of the offsets: an upper bound on how far an acquisition time can be from the true one."""
        return (max(self.offsets) - min(self.offsets)) * 1000.0 if len(self.offsets) > 1 else None


class StagePurge:
    def __init__(self, transport: Transport, clock=time.perf_counter, wall=time.time):
        self.io = transport
        self.clock, self.wall = clock, wall
        self.map = ClockMap()
        self.after_seq = 0
        self.config: dict = {}
        self.identity: dict = {}

    @classmethod
    def open(cls, port: str | None = None) -> "StagePurge":
        port = port or find_port(USB_KEY)
        if not port:
            raise DeviceError("stage purge controller not found: choose its COM port")
        return cls(SerialPort(port, BAUD, dtr=True))  # the UNO R4's USB serial only sends while DTR is set

    def close(self) -> None:
        self.io.close()

    def _lines(self, command: str, until=lambda line: True, timeout: float = 1.0) -> list[str]:
        self.io.flush_input()
        self.io.write(encode(command))
        buf, out = b"", []
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            buf += self.io.read_some()
            while b"\n" in buf:
                raw, buf = buf.split(b"\n", 1)
                if raw.strip():
                    out.append(decode(raw))
                    if until(out[-1]):
                        return out
        raise DeviceError(f"{command}: no complete reply (got {out!r} {buf!r})")

    def _ask(self, command: str) -> str:
        reply = self._lines(command)[-1]
        if reply.startswith("ERR"):
            raise DeviceError(f"{command}: {reply[4:]}")
        return reply

    def identify(self) -> str:
        reply = self._ask("ID?")
        self.identity = fields(reply)
        if self.identity.get("model") != MODEL:
            raise DeviceError(f"not a stage purge controller: {reply}")
        self.read_config()
        return f"{MODEL} fw {self.identity.get('fw')} serial {self.identity.get('serial')}"

    def read_config(self) -> dict:
        raw = fields(self._ask("CFG?"))
        self.config = {k: pl.check_config(k, float(v)) for k, v in raw.items() if k in pl.CONFIG}
        return self.config

    def read(self) -> dict:
        sent = self.clock()
        reply = self._ask("READ")
        received, received_wall = self.clock(), self.wall()
        if not reply.startswith("DATA "):
            raise DeviceError(f"READ: unexpected {reply}")
        data = parse_data(reply)
        for status, values in STATUS_OF.items():
            if data.get(status) != "ok":  # a stale probe repeats its last value: never pass that on as a reading
                for key in values:
                    data[key] = None
        self.map.add(data["device_ms"], received)
        data["host_qpc_s"] = received
        data["host_wall_unix_s"] = received_wall
        data["acq_qpc_s"] = self.map.to_host(data["device_ms"])
        data["round_trip_ms"] = (received - sent) * 1000.0
        data["clock_unc_ms"] = self.map.uncertainty_ms()
        data["faults"] = pl.fault_names(data["fault_mask"] or 0)
        data["fault_text"] = "; ".join(pl.FAULT_TEXT[f] for f in data["faults"]) or "none"
        data["margin_probe"] = PROBES[data["margin_probe_index"] or 0]
        data["config"] = dict(self.config)
        last = data.get("last_event_seq") or 0
        if last < self.after_seq:
            self.after_seq = 0  # the board restarted and numbers its events from 1 again
        data["events"] = self.events() if last != self.after_seq else []
        return data

    def events(self) -> list[dict]:
        """Events after the last one fetched, each with the device time, its host-clock estimate and receipt time."""
        lines = self._lines(f"EVT? {self.after_seq}", until=lambda line: line.startswith(("END", "ERR")))
        received, received_wall = self.clock(), self.wall()
        if lines[-1].startswith("ERR"):
            raise DeviceError(f"EVT?: {lines[-1][4:]}")
        end = fields(lines[-1])
        out = []
        for line in lines[:-1]:
            item = fields(line)
            device_ms = int(item["t_ms"])
            acq = self.map.to_host(device_ms)
            out.append({"seq": int(item["seq"]), "kind": item["kind"], "detail": item.get("detail", ""),
                        "device_ms": device_ms, "acq_qpc_s": acq,
                        "acq_wall_unix_s": None if acq is None else received_wall - (received - acq),
                        "received_qpc_s": received, "received_wall_unix_s": received_wall})
        last = int(end.get("last", self.after_seq))
        lost = int(end.get("lost", 0))
        if lost:
            out.append({"seq": None, "kind": "events_lost", "detail": f"{lost} events overwritten before they were read",
                        "device_ms": None, "acq_qpc_s": None, "acq_wall_unix_s": None,
                        "received_qpc_s": received, "received_wall_unix_s": received_wall})
        self.after_seq = last
        return out

    # Commands. Each raises DeviceError when the controller refuses.
    def set_mode(self, mode: str) -> None:
        self._ask(f"MODE {mode}")

    def close_valve(self) -> None:
        self.set_mode("OFF")

    def acknowledge(self) -> None:
        self._ask("ACK")

    def end_warmup(self) -> None:
        self._ask("END_WARMUP")

    def commission(self, on: bool) -> None:
        self._ask("COMMISSION" if on else "DECOMMISSION")

    def set_config(self, name: str, value: float) -> None:
        value = pl.check_config(name, value)
        self._ask(f"CFG {name}={value:g}")
        self.read_config()


if __name__ == "__main__":
    device = StagePurge.open()
    try:
        print(device.identify())
        for key, value in device.read().items():
            print(f"{key:20} {value}")
    finally:
        device.close()
