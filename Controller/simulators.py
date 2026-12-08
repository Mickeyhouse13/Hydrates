"""Fake devices that speak the wire protocols, for testing without hardware."""
from __future__ import annotations

import struct

import flow_meter as fm
import temp_controller as tc
from serialport import Transport


class _Sim(Transport):
    def __init__(self):
        self._rx = b""
        self._tx = b""
        self.sent: list[bytes] = []

    def write(self, data: bytes, char_delay: float = 0.0) -> None:
        self._rx += data
        while b"\r" in self._rx:
            line, self._rx = self._rx.split(b"\r", 1)
            line = line.strip(b"\n")
            self.sent.append(line)
            self._tx += self.reply(line.decode("ascii"))

    def read_some(self) -> bytes:
        out, self._tx = self._tx, b""
        return out

    def flush_input(self) -> None:
        self._tx = b""

    def reply(self, line: str) -> bytes:
        raise NotImplementedError


class SimTemperatureController(_Sim):
    def __init__(self):
        super().__init__()
        values = {"temperature": 2000, "power": 0, "desired": 2000, "alarms": 0, "input2": 0,
                  "set_type": 0, "control_type": 1, "output": 0, "setpoint": 2000,
                  "band": 250, "integral": 500, "derivative": 0, "units": 1}
        self.reg = {tc.READ[name]: value for name, value in values.items()}
        self._write_to_read = {code: tc.READ[name] for name, code in tc.WRITE.items() if name in tc.READ}

    def reply(self, line: str) -> bytes:
        body, check = line[1:-2], line[-2:]
        if check != tc.checksum(body):
            return f"*XXXXXXXX{tc.checksum('XXXXXXXX')}^".encode()
        command, value = body[2:4], int(body[4:], 16)
        value -= (1 << 32) if value >= 1 << 31 else 0
        if command in self._write_to_read:
            self.reg[self._write_to_read[command]] = value
            if command == tc.WRITE["setpoint"]:
                self.reg[tc.READ["desired"]] = value
        elif command != tc.WRITE["alarm_reset"]:
            value = self.reg[command]
        data = f"{value & 0xFFFFFFFF:08x}"
        return f"*{data}{tc.checksum(data)}^".encode()


class SimSyringePump(_Sim):
    def __init__(self):
        super().__init__()
        self.settings = {"diameter": "14.5670 mm", "svolume": "10 ml", "force": "100%",
                         "irate": "0.25 ml/min", "wrate": "0.25 ml/min",
                         "tvolume": "Target volume not set", "ttime": "Target time not set"}
        self.prompt = ":"

    def reply(self, line: str) -> bytes:
        name, _, args = line.partition(" ")
        text = ""
        if name in self.settings:
            if args:
                unit = "%" if name == "force" else " mm" if name == "diameter" else ""
                self.settings[name] = args + unit
            else:
                text = self.settings[name]
        elif name == "ver":
            text = "PHD ULTRA SIM"
        elif name == "status":
            flag = {":": "i", ">": "I", "<": "W"}[self.prompt]
            text = f"{4166666666 if self.prompt != ':' else 0} 0 0 {flag}....."
        elif name in ("irun", "wrun", "stop"):
            self.prompt = {"irun": ">", "wrun": "<", "stop": ":"}[name]
        elif name == "ctvolume":
            self.settings["tvolume"] = "Target volume not set"
        elif name == "cttime":
            self.settings["ttime"] = "Target time not set"
        elif name not in ("", "cvolume", "ctime"):
            text = "Command error: \r\n   Unknown command"
        body = f"\n{text}\r" if text else ""
        return f"{body}\n{self.prompt}".encode()


class SimFlowMeter(_Sim):
    def __init__(self):
        super().__init__()
        values = {"setpoint_raw": 0, "control_mode": 0, "capacity": 5.0, "fluid": "H2O",
                  "unit": "g/h", "flow": 0.0, "setpoint": 0.0, "temperature": 21.5,
                  "counter": 1.25, "counter_unit": "g", "counter_mode": 0, "model": "SIM-ML120",
                  "serial": "SIM0001", "density": 998.0}
        self.reg = {fm.PARAMS[n][:2]: [fm.PARAMS[n][2], v] for n, v in values.items()}

    def reply(self, line: str) -> bytes:
        data = bytes.fromhex(line[1:])[1:]
        command, process, index = data[1], data[2], data[3]
        key = (process, index & 0x1F)
        kind = index & 0x60
        if command == 0x01:
            raw = data[4:]
            self.reg[key][1] = (struct.unpack(">f", raw)[0] if kind == fm.FLOAT
                                else int.from_bytes(raw, "big"))
            if key == fm.PARAMS["setpoint"][:2]:
                self.reg[fm.PARAMS["flow"][:2]][1] = self.reg[key][1]
            return fm.frame(bytes([fm.NODE, 0x00, 0x00, 0x00]))
        value = self.reg[key][1]
        if kind == fm.FLOAT:
            packed = struct.pack(">f", value)
        elif kind == fm.STRING:
            packed = b"\0" + value.encode() + b"\0"
        else:
            packed = value.to_bytes(2 if kind == fm.INT else 1, "big")
        return fm.frame(bytes([fm.NODE, 0x02, process, index]) + packed)
