"""Fixed-name CSV feeds that the web app reads. Column names are the web app's channel ids.

The GUI owns the serial ports; the web app only reads these files
(backend/mh100_app/adapters/controller_feed.py). Rows are written only while a device is connected,
so a reading goes stale in the web app when the GUI stops. Beside each CSV, <name>.json describes the
instrument: identity, port, connection state and the text settings that are not numeric channels.
The row `time` is when this program read the instrument; none of the three reports its own clock.
"""
from __future__ import annotations

import csv
import json
import os
import re
from datetime import datetime
from pathlib import Path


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
            else len(alarms.split(", "))}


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


# Text read-backs for the instrument description: label -> key in the driver's reading.
DETAILS = {
    "temperature": {"Alarms": "alarms", "Setpoint source": "set_type", "Control type": "control_type",
                    "Units": "units"},
    "pump": {"Motor state": "state", "Infuse rate set": "infuse_rate", "Target time": "target_time",
             "Target volume": "target_volume", "Syringe diameter": "diameter"},
    "flow": {"Model": "model", "Serial": "serial", "Fluid": "fluid", "Unit": "unit",
             "Setpoint source": "control_mode_name"},
}


class Feed:
    def __init__(self, path: Path, to_row):
        self.path = path
        self.to_row = to_row
        self._file = None
        self._writer = None
        self._info = {"connected": False, "identity": "", "port": "", "details": {}}
        self._written = None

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
        row = self.to_row(data)
        if row is None:
            return
        if self._file is None:
            self._open(["time", *row])
        self._writer.writerow({"time": datetime.now().astimezone().isoformat(timespec="milliseconds"), **row})
        self._file.flush()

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
