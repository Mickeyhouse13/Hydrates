"""Fixed-name CSV feeds that the web app reads. Column names are the web app's channel ids.

The GUI owns the serial ports; the web app only reads these files
(backend/mh100_app/adapters/controller_feed.py). Rows are written only while a device is connected,
so a reading goes stale in the web app when the GUI stops.
"""
from __future__ import annotations

import csv
from datetime import datetime
from pathlib import Path


def temperature_row(data: dict) -> dict | None:
    if data["units"] != "°C":
        return None  # the web channels are in °C
    return {"te_control_temp_c": data["temperature"], "te_setpoint_c": data["setpoint"]}


def pump_row(data: dict) -> dict:
    """Signed rate and volume (+ infuse, - withdraw); state 0 idle, 1 infusing, 2 withdrawing, 3 stalled."""
    sign = 1 if data["direction"] == "infuse" else -1
    state = 3 if data["stalled"] else (1 if sign > 0 else 2) if data["running"] else 0
    return {"pump_rate_h2o_ul_min": sign * data["rate_ul_min"] if data["running"] else 0.0,
            "pump_volume_ul": sign * data["volume_ul"] if data["volume_ul"] else 0.0,
            "pump_state_code": state, "pump_elapsed_s": data["elapsed_s"]}


def flow_row(data: dict) -> dict:
    water_g_per_h = data["unit"] == "g/h" and data["fluid"].upper() == "H2O"
    return {"bronkhorst_water_mass_flow": data["flow"] if water_g_per_h else None,
            "bronkhorst_temperature_c": data["temperature"]}


class Feed:
    def __init__(self, path: Path, to_row):
        self.path = path
        self.to_row = to_row
        self._file = None
        self._writer = None

    def write(self, data: dict) -> None:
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
        if self._file:
            self._file.close()
        self._file = self._writer = None
