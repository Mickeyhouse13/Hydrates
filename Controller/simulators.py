"""Fake devices that speak the wire protocols, for testing without hardware."""
from __future__ import annotations

import math
import random
import struct
import time

import flow_meter as fm
import purge_logic as pl
import stage_purge as sp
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
        values = {"temperature": 2000, "power": 0, "desired": 2000, "alarms": 0, "input2": 2030,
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


class SimThermalStage(SimTemperatureController):
    """The TE controller on a stage that behaves: the block follows the setpoint, and drifts to the room with the output off.
    The capillary-wall probe (input 2) reads a little above it. Below t_eq_c hydrate forms at random, at a constant rate
    (mean waiting time nucleation_mean_s), and warms the probe for a few minutes; above it, it melts. Formation is not possible
    again until the block has been above t_eq_c for melt_needed_s.

    virtual=True: time is the attribute `now`, moved by the caller; otherwise the real clock."""
    ROOM_C = 22.0
    OFFSET_K, RELEASE_K, RISE_S, FADE_S, NOISE_K = 0.3, 0.07, 8.0, 180.0, 0.004

    def __init__(self, virtual: bool = False, seed: int | None = None, nucleation_mean_s: float = 60.0, t_eq_c: float = 8.0,
                 tau_s: float = 12.0, melt_needed_s: float = 10.0):
        super().__init__()
        self.virtual, self.now = virtual, 0.0
        self.rng = random.Random(seed)
        self.mean_s, self.t_eq_c, self.tau_s, self.melt_needed_s = nucleation_mean_s, t_eq_c, tau_s, melt_needed_s
        self.block_c = self.ROOM_C
        self.hydrate_at: float | None = None   # when it formed
        self.due: float | None = None          # when it will
        self.melting_since: float | None = None
        self.formed: list[float] = []          # every true formation time, for checking a detector
        self.last_s = self._time()

    def _time(self) -> float:
        return self.now if self.virtual else time.monotonic()

    def _advance(self) -> None:
        now = self._time()
        dt, self.last_s = now - self.last_s, now
        on = self.reg[tc.READ["output"]] == 1
        setpoint = self.reg[tc.READ["setpoint"]] / 100
        self.block_c += ((setpoint if on else self.ROOM_C) - self.block_c) * (1 - math.exp(-dt / (self.tau_s if on else 60.0)))
        if self.block_c > self.t_eq_c:
            self.due = None
            self.melting_since = now if self.melting_since is None else self.melting_since
            if now - self.melting_since >= self.melt_needed_s:
                self.hydrate_at = None
        else:
            self.melting_since = None
            if self.hydrate_at is None and self.due is None:
                self.due = now + self.rng.expovariate(1.0 / self.mean_s)
            if self.due is not None and now >= self.due:
                self.hydrate_at, self.due = self.due, None
                self.formed.append(self.hydrate_at)
        warming = 0.0
        if self.hydrate_at is not None:
            age = now - self.hydrate_at
            warming = self.RELEASE_K * (1 - math.exp(-age / self.RISE_S)) * math.exp(-age / self.FADE_S)
        noise = lambda: self.rng.gauss(0.0, self.NOISE_K)
        power = (setpoint - self.ROOM_C) * 2.0 + (setpoint - self.block_c) * 10.0 if on else 0.0
        self.reg.update({tc.READ["temperature"]: round((self.block_c + noise()) * 100),
                         tc.READ["input2"]: round((self.block_c + self.OFFSET_K + warming + noise()) * 100),
                         tc.READ["power"]: round(max(-100.0, min(100.0, power)) * 5.11)})

    def reply(self, line: str) -> bytes:
        if line[3:5] == tc.READ["temperature"]:   # the first register of every reading
            self._advance()
        return super().reply(line)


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


class SimStagePurge(_Sim):
    """The stage purge firmware in Python: the same protocol and the reference logic (purge_logic), with a simple
    stage: the block follows block_target, the cover air dries while dry air flows and re-humidifies from the room
    when it stops. Set restrictor_slpm = 0 for a closed needle valve, add names to `fail` ("s1", "air", "flow",
    "room") for a dead probe, and call restart() for a power cycle. `clock` gives seconds."""

    ROOM_C, ROOM_RH, DRY_HPA = 22.0, 45.0, 0.13  # the dry-air line at about -40 degC dew point
    _shared: dict = {}  # survives restart(), like the board's EEPROM

    def __init__(self, clock=time.monotonic, room_fitted: bool = False):
        super().__init__()
        self.clock = clock
        self.t0 = clock()
        self.block_c = self.block_target = 21.0
        self.restrictor_slpm = 0.8
        self.flow = 0.0
        self.e_cover = pl.vapour_pressure_hpa(self.ROOM_C, self.ROOM_RH)
        self.fail: set = set()
        self.eeprom = {"config": {**pl.defaults(), "room_fitted": int(room_fitted)}, "commissioned": False}
        self._boot()

    def _boot(self) -> None:
        self.logic = pl.PurgeLogic(config=dict(self.eeprom["config"]), commissioned=self.eeprom["commissioned"])
        self.boot_s = self.clock()
        self.seq = self.sample_seq = 0
        self.ring: list = []
        self.lost = 0
        self.last_step_ms = None
        self.logic.boot(self._ms())
        self._collect()
        self._step()

    def restart(self) -> None:
        """Power cycle: the valve drops closed, settings and commissioning survive."""
        self.flow = 0.0
        self._boot()

    def _ms(self) -> int:
        return int((self.clock() - self.boot_s) * 1000)

    def _collect(self) -> None:
        for item in self.logic.events:
            self.seq += 1
            self.ring.append({"seq": self.seq, **item})
            if len(self.ring) > 32:
                self.ring.pop(0)
                self.lost += 1
        self.logic.events.clear()

    def _physics(self, dt: float) -> None:
        self.block_c += (self.block_target - self.block_c) * (1 - math.exp(-dt / 60.0))
        target_flow = self.restrictor_slpm if self.logic.valve else 0.0
        self.flow += (target_flow - self.flow) * (1 - math.exp(-dt / 1.0))
        e_room = pl.vapour_pressure_hpa(self.ROOM_C, self.ROOM_RH)
        if self.flow > 0.05:
            tau = 60.0 * 0.8 / self.flow
            self.e_cover += (self.DRY_HPA - self.e_cover) * (1 - math.exp(-dt / tau))
        else:
            self.e_cover += (e_room - self.e_cover) * (1 - math.exp(-dt / 300.0))

    def _readings(self):
        air_c = self.ROOM_C + (self.block_c - self.ROOM_C) * 0.2
        air_rh = min(100.0, self.e_cover / pl.saturation_hpa(air_c) * 100.0)
        surfaces = [pl.Reading(self.block_c, "ok"), pl.Reading(status="absent"), pl.Reading(status="absent")]
        cfg = self.logic.config
        for i in range(1, cfg["surfaces_fitted"]):
            surfaces[i] = pl.Reading(self.block_c + 0.4 * i, "ok")
        air = pl.Reading(air_c, "ok", air_rh)
        room = pl.Reading(self.ROOM_C, "ok", self.ROOM_RH) if cfg["room_fitted"] else pl.Reading(status="absent")
        flow = pl.Reading(self.flow, "ok")
        for name, reading in (("s1", surfaces[0]), ("air", air), ("room", room), ("flow", flow)):
            if name in self.fail and reading.status != "absent":
                reading.value, reading.rh, reading.status = math.nan, math.nan, "fail"
        return surfaces, air, room, flow

    def _step(self) -> None:
        now = self._ms()
        if self.last_step_ms is not None and now - self.last_step_ms < 1000:
            return
        while self.last_step_ms is not None and now - self.last_step_ms >= 2000:  # catch up a second at a time
            self.last_step_ms += 1000
            self._physics(1.0)
            self.logic.step(self.last_step_ms, *self._readings())
        dt = 1.0 if self.last_step_ms is None else (now - self.last_step_ms) / 1000.0
        self._physics(dt)
        self.surfaces, self.air, self.room, self.flow_reading = self._readings()
        self.logic.step(now, self.surfaces, self.air, self.room, self.flow_reading)
        self.last_step_ms = now
        self.sample_seq += 1
        self._collect()

    def write(self, data: bytes, char_delay: float = 0.0) -> None:
        self._rx += data
        while b"\n" in self._rx:
            raw, self._rx = self._rx.split(b"\n", 1)
            self.sent.append(raw)
            try:
                text = sp.decode(raw)
            except Exception:
                self._tx += sp.encode("ERR crc")
                continue
            self._step()
            self.logic.host_contact(self._ms())
            for line in self.reply_lines(text):
                self._tx += sp.encode(line)
            self._collect()

    def reply_lines(self, text: str) -> list[str]:
        name, _, arg = text.partition(" ")
        logic = self.logic
        if name == "ID?":
            return [f"ID model={sp.MODEL} fw=sim-1.0.0 serial=SIM-PURGE-1 commissioned={int(logic.commissioned)}"]
        if name == "READ":
            return [self._data()]
        if name == "EVT?":
            after = int(arg or 0)
            newer = [e for e in self.ring if e["seq"] > after][:16]
            out = [f"EVT seq={e['seq']} t_ms={e['t_ms']} kind={e['kind']} detail={e['detail']}" for e in newer]
            last = newer[-1]["seq"] if newer else self.seq
            lost, self.lost = self.lost, 0
            return [*out, f"END last={last} lost={lost}"]
        if name == "CFG?":
            return ["CFG " + " ".join(f"{k}={v:g}" for k, v in logic.config.items())]
        ok, message = logic.command(self._ms(), name, arg)
        self.eeprom["config"] = dict(logic.config)
        self.eeprom["commissioned"] = logic.commissioned
        return [f"OK {message}" if ok else f"ERR {message}"]

    def _data(self) -> str:
        o = self.logic.out

        def num(value, digits=2):
            return "nan" if value is None or (isinstance(value, float) and math.isnan(value)) else f"{value:.{digits}f}"

        s = self.surfaces
        parts = {
            "t_ms": self.last_step_ms, "seq": self.sample_seq, "mode": o["mode"], "phase": o["phase"],
            "valve": o["valve"], "faults": o["faults"], "dry": o["dry"],
            "flow": num(self.flow_reading.value, 3), "flow_st": self.flow_reading.status,
            "flow_v": num(1.0 + self.flow_reading.value / 10.0 * 4.0, 3) if self.flow_reading.ok else "nan",
            "s1": num(s[0].value), "s1_st": s[0].status, "s2": num(s[1].value), "s2_st": s[1].status,
            "s3": num(s[2].value), "s3_st": s[2].status,
            "air_t": num(self.air.value), "air_rh": num(self.air.rh), "air_st": self.air.status,
            "room_t": num(self.room.value), "room_rh": num(self.room.rh), "room_st": self.room.status,
            "dew": num(o["dew"]), "frost": num(o["frost"]), "room_dew": num(o["room_dew"]),
            "margin": num(o["margin"]), "probe": o["margin_probe"], "unc": num(o["margin_unc"]),
            "flowok": o["flow_confirmed"], "host_lost": o["host_lost"], "comm": o["commissioned"],
            "endwarm": o["end_warmup_needed"], "evt": self.seq,
        }
        return "DATA " + " ".join(f"{k}={v}" for k, v in parts.items())
