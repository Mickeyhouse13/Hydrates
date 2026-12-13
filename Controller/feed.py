"""Fixed-name CSV feeds that the web app reads. Column names are the web app's channel ids.

The GUI owns the serial ports; the web app only reads these files
(backend/mh100_app/adapters/controller_feed.py). Rows are written only while a device is connected,
so a reading goes stale in the web app when the GUI stops. Beside each CSV, <name>.json describes the
instrument: identity, port, connection state and the text settings that are not numeric channels.

Timing columns on every row, all from this computer unless named otherwise:
  time         when the reply arrived (wall clock, ISO 8601 with offset)
  host_qpc_s   the same moment on the Windows performance counter (time.perf_counter: QueryPerformanceCounter,
               monotonic, shared by every process on this PC), so the web app can put all instruments on one run clock
  read_seq     counts the readings of this feed from 1, so a repeated row is never taken for a new reading
The TE controller, pump and flow meter do not report a clock of their own. The stage purge controller does:
  device_ms    its acquisition time on its own clock (ms since it powered up)
  acq_qpc_s    that time mapped onto host_qpc_s (stage_purge.ClockMap); clock_unc_ms bounds the mapping error
Its events (commands, valve changes, first confirmed flow, faults) go one per line to <name>_events.jsonl.
"""
from __future__ import annotations

import csv
import json
import math
import os
import re
import time
from datetime import datetime
from pathlib import Path

import purge_logic


_RATE = re.compile(r"\s*([\d.]+)\s*([pnum])l/(s|sec|min|hr|h)\b", re.IGNORECASE)
_UL = {"p": 1e-6, "n": 1e-3, "u": 1.0, "m": 1e3}
_PER_MIN = {"s": 60.0, "sec": 60.0, "min": 1.0, "h": 1 / 60, "hr": 1 / 60}


def rate_ul_min(text: str | None) -> float | None:
    """The pump's configured-rate reply (e.g. "0.25 ml/min") in µL/min."""
    found = _RATE.match(text or "")
    return float(found[1]) * _UL[found[2].lower()] * _PER_MIN[found[3].lower()] if found else None


def temperature_row(data: dict) -> dict | None:
    if data["units"] != "°C":
        return None  # the web channels are in °C
    alarms = data["alarms"]
    return {"te_control_temp_c": None if "open sensor 1" in alarms else data["temperature"],
            "te_setpoint_c": data["setpoint"], "te_output_on": int(data["output_on"]),
            "te_output_power_pct": round(data["power_pct"], 2), "te_alarm_count": 0 if alarms == "none"
            else len(alarms.split(", ")),
            # input 2: the capillary-wall probe when one is fitted; an open input is reported missing, never as a value
            "capillary_wall_c": None if "open sensor 2" in alarms or not isinstance(data.get("input2"), (int, float))
            or not -50 < data["input2"] < 80 else data["input2"]}


def pump_row(data: dict) -> dict:
    """Signed rate and volume (+ infuse, - withdraw); state 0 idle, 1 infusing, 2 withdrawing, 3 stalled."""
    sign = 1 if data["direction"] == "infuse" else -1
    state = 3 if data["stalled"] else (1 if sign > 0 else 2) if data["running"] else 0
    return {"pump_rate_h2o_ul_min": sign * data["rate_ul_min"] if data["running"] else 0.0,
            "pump_volume_ul": sign * data["volume_ul"] if data["volume_ul"] else 0.0,
            "pump_state_code": state, "pump_elapsed_s": data["elapsed_s"],
            "pump_infuse_rate_set_ul_min": rate_ul_min(data.get("infuse_rate"))}


def flow_row(data: dict) -> dict:
    water_g_per_h = data["unit"] == "g/h" and data["fluid"].upper() == "H2O"
    return {"bronkhorst_water_mass_flow": data["flow"] if water_g_per_h else None,
            "bronkhorst_temperature_c": data["temperature"]}


def interlock_row(status: dict) -> dict:
    """The software interlock (interlock.py), as if it were an instrument. Blank when it is not being evaluated."""
    on = status["running"]
    return {"interlock_armed": int(status["armed"]) if on else None, "interlock_tripped": int(status["tripped"]) if on else None,
            "interlock_alarm_count": len(status["alarms"]) if on else None}


# Text read-backs for the instrument description: label -> key in the driver's reading.
DETAILS = {
    "temperature": {"Alarms": "alarms", "Setpoint source": "set_type", "Control type": "control_type",
                    "Units": "units"},
    "pump": {"Motor state": "state", "Infuse rate set": "infuse_rate", "Target time": "target_time",
             "Target volume": "target_volume", "Syringe diameter": "diameter"},
    "flow": {"Model": "model", "Serial": "serial", "Fluid": "fluid", "Unit": "unit",
             "Setpoint source": "control_mode_name"},
    "purge": {"Mode": "mode", "Auto phase": "phase", "Faults": "fault_text", "Smallest margin set by": "margin_probe",
              "Auto commissioned": "commissioned", "Host link lost": "host_lost",
              "End of warm-up purge needs the operator": "end_warmup_needed"},
    "interlock": {"State": "state_text", "First cause": "first_cause", "Over a limit": "alarm_text",
                  "Not protected": "unprotected_text", "Problem": "problem"},
}

PURGE_MODES = {name: i for i, name in enumerate(purge_logic.MODES)}
PURGE_PHASES = {name: i for i, name in enumerate(purge_logic.PHASES)}


def _finite(value):
    return value if isinstance(value, (int, float)) and math.isfinite(value) else None


def purge_row(data: dict) -> dict:
    """Stage humidity channels. A probe that is not reading fresh is left blank (the driver blanks it), never
    carried forward. Codes: mode 0 OFF 1 MANUAL 2 AUTO; phase in purge_logic.PHASES order; fault mask bits in
    purge_logic.FAULTS order."""
    return {"stage_block_surface_c": _finite(data.get("block_c")), "stage_surface_2_c": _finite(data.get("s2_c")),
            "stage_surface_3_c": _finite(data.get("s3_c")), "enclosure_air_c": _finite(data.get("air_c")),
            "enclosure_rh_pct": _finite(data.get("air_rh_pct")), "enclosure_dewpoint_c": _finite(data.get("dew_c")),
            "enclosure_frostpoint_c": _finite(data.get("frost_c")), "room_air_c": _finite(data.get("room_c")),
            "room_rh_pct": _finite(data.get("room_rh_pct")), "room_dewpoint_c": _finite(data.get("room_dew_c")),
            "stage_min_margin_k": _finite(data.get("margin_k")),
            "stage_margin_unc_k": _finite(data.get("margin_unc_k")),
            "stage_margin_probe": data.get("margin_probe_index"),
            "purge_slpm": _finite(data.get("flow_slpm")), "purge_valve_cmd": data.get("valve_cmd"),
            "purge_flow_confirmed": data.get("flow_confirmed"), "purge_mode_code": PURGE_MODES.get(data.get("mode")),
            "purge_phase_code": PURGE_PHASES.get(data.get("phase")), "purge_fault_mask": data.get("fault_mask"),
            "purge_fault_count": len(data.get("faults") or ()), "purge_dry": data.get("dry"),
            "purge_host_lost": data.get("host_lost"), "device_ms": data.get("device_ms"),
            "acq_qpc_s": _finite(data.get("acq_qpc_s")), "clock_unc_ms": _finite(data.get("clock_unc_ms"))}


class Feed:
    def __init__(self, path: Path, to_row):
        self.path = path
        self.to_row = to_row
        self.events_path = path.with_name(f"{path.stem}_events.jsonl")
        self._file = None
        self._writer = None
        self._info = {"connected": False, "identity": "", "port": "", "details": {}}
        self._written = None
        self.read_seq = 0

    def describe(self, **info) -> None:
        """Update the instrument description; the file is rewritten only when something changed."""
        self._info.update(info)
        text = json.dumps(self._info, ensure_ascii=False)
        if text == self._written:
            return
        self.path.parent.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".json.tmp")
        temporary.write_text(text, encoding="utf-8")
        try:
            os.replace(temporary, self.path.with_suffix(".json"))
        except PermissionError:
            return  # the reader has it open this instant; the next reading retries
        self._written = text

    def write(self, data: dict) -> None:
        labels = DETAILS.get(self.path.stem, {})
        self.describe(connected=True, details={k: data[v] for k, v in labels.items() if data.get(v) is not None})
        for item in data.get("events") or ():
            self.event(item)
        row = self.to_row(data)
        if row is None:
            return
        self.read_seq += 1
        wall = data.get("host_wall_unix_s") or time.time()
        row = {"time": datetime.fromtimestamp(wall).astimezone().isoformat(timespec="milliseconds"), **row,
               "host_qpc_s": f"{data.get('host_qpc_s') or time.perf_counter():.6f}", "read_seq": self.read_seq}
        if self._file is None:
            self._open(list(row))
        self._writer.writerow(row)
        self._file.flush()

    def event(self, item: dict) -> None:
        """One instrument or operator event, appended as a JSON line."""
        self.events_path.parent.mkdir(parents=True, exist_ok=True)
        with open(self.events_path, "a", encoding="utf-8") as handle:
            handle.write(json.dumps(item, ensure_ascii=False) + "\n")

    def _open(self, columns: list) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        header = ",".join(columns)
        if self.path.exists() and self.path.stat().st_size:
            with open(self.path, encoding="utf-8") as handle:
                if handle.readline().strip() != header:  # columns changed: keep the old file aside
                    handle.close()
                    self.path.rename(self.path.with_name(
                        f"{self.path.stem}_{datetime.now():%Y%m%d_%H%M%S}{self.path.suffix}"))
        new = not self.path.exists() or not self.path.stat().st_size
        self._file = open(self.path, "a", newline="", encoding="utf-8")
        self._writer = csv.DictWriter(self._file, columns)
        if new:
            self._writer.writeheader()

    def close(self) -> None:
        if self._info["connected"]:
            self.describe(connected=False)
        if self._file:
            self._file.close()
        self._file = self._writer = None
