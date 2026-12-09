"""Instrument Setup: data-source drafts, server-side validation and normalization.

Two source modes exist in this step and nothing else:

  SIMULATION  - the app's own generator (adapters/simulation.py); streamed over the existing WebSocket.
  CSV_IMPORT  - a finite, operator-supplied CSV file; served as historical samples over REST.

Every source is reduced to ONE normalized sample contract (see `NORMALIZED_FIELDS`):

  source_mode, config_revision, seq, elapsed_s, source_timestamp_utc, delivered_unix_s,
  rail_temperature_c (degC), upstream_pressure_bar (bar), pressure_basis, kind

Principles
----------
* Validation happens here, on the server, and is the same function for "test" and "save".
* Nothing is corrected or converted implicitly: units are converted exactly as declared, a gauge
  pressure is never silently treated as absolute, an unknown basis is preserved as "unknown", and
  calibration references are recorded verbatim (no correction is ever applied by this app).
* Imported source timestamps (`source_timestamp_utc`) are kept separate from delivery time
  (`delivered_unix_s`), which only the streaming path sets.
* This module never writes a command or setpoint to any instrument.
"""
from __future__ import annotations

import csv
import hashlib
import io
import math
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from pydantic import BaseModel, Field

MAX_CSV_BYTES = 5 * 1024 * 1024
MAX_ERRORS_REPORTED = 50
PREVIEW_ROWS = 10

NORMALIZED_FIELDS = (
    "source_mode", "config_revision", "seq", "elapsed_s", "source_timestamp_utc", "delivered_unix_s",
    "rail_temperature_c", "upstream_pressure_bar", "pressure_basis", "kind",
)

TEMPERATURE_UNITS = {"degC": ("°C", lambda v: v), "K": ("K", lambda v: v - 273.15),
                     "degF": ("°F", lambda v: (v - 32.0) * 5.0 / 9.0)}
PRESSURE_UNITS_TO_BAR = {"bar": 1.0, "mbar": 1e-3, "kPa": 1e-2, "MPa": 10.0, "Pa": 1e-5, "psi": 0.0689475729}
ELAPSED_UNITS_TO_S = {"s": 1.0, "min": 60.0, "h": 3600.0}
CHANNEL_KEYS = ("rail_temperature", "upstream_pressure")


# ---------------------------------------------------------------------------
# Draft (request) models
# ---------------------------------------------------------------------------

class CsvSpec(BaseModel):
    filename: str = ""
    content: str = ""
    time_column: str | None = None
    time_kind: Literal["elapsed", "timestamp"] = "elapsed"
    elapsed_unit: Literal["s", "min", "h"] = "s"
    timezone: str | None = None           # required when timestamps carry no UTC offset
    temperature_column: str | None = None
    temperature_unit: Literal["degC", "K", "degF"] | None = None
    pressure_column: str | None = None
    pressure_unit: Literal["bar", "mbar", "kPa", "MPa", "Pa", "psi"] | None = None
    pressure_basis: Literal["absolute", "gauge", "unknown"] = "unknown"


class ChannelCalibration(BaseModel):
    reference: str = ""                    # certificate / record identifier, free text, stored verbatim
    status: Literal["corrected", "not_corrected", "unknown"] = "unknown"   # are the readings already corrected?


class SourceDraft(BaseModel):
    mode: Literal["SIMULATION", "CSV_IMPORT", "LAB_CONTROLLER"]
    csv: CsvSpec | None = None
    calibration: dict[str, ChannelCalibration] = Field(default_factory=dict)
    idempotency_key: str | None = None


class InspectRequest(BaseModel):
    filename: str = ""
    content: str = ""


# ---------------------------------------------------------------------------
# Result structures
# ---------------------------------------------------------------------------

def _issue(level: str, code: str, message: str, *, row: int | None = None, line: int | None = None,
           column: str | None = None, value: Any = None) -> dict:
    return {"level": level, "code": code, "message": message, "row": row, "line": line, "column": column,
            "value": None if value is None else str(value)[:80]}


NO_PRESSURE_SOURCE = ("No verified reactor-pressure source is connected, so equilibrium, subcooling and pressure "
                      "comparisons are unavailable. The Lab Controller's cold-block temperature (MP-2444) is shown on "
                      "Overview and Thermal & Pressure; it is not used as rail temperature.")


def equilibrium_gate(pressure_basis: str) -> dict:
    """Phase-equilibrium maths is only allowed on an absolute pressure basis; nothing is assumed."""
    if pressure_basis == "absolute":
        return {"usable": True, "reason": "Pressure basis declared absolute."}
    if pressure_basis == "gauge":
        return {"usable": False, "reason": "Pressure declared gauge. Equilibrium needs absolute pressure and no atmospheric "
                                           "offset is applied implicitly."}
    return {"usable": False, "reason": "Pressure basis is unknown, so equilibrium and subcooling are not calculated."}


@dataclass
class ValidationResult:
    ok: bool
    issues: list[dict]
    samples: list[dict]
    summary: dict
    headers: list[str]
    config: dict | None            # normalized, storable configuration document (None when not ok)

    def as_dict(self, preview: int = PREVIEW_ROWS) -> dict:
        half = preview // 2
        shown = self.samples if len(self.samples) <= preview else self.samples[:half] + self.samples[-half:]
        return {"ok": self.ok, "issues": self.issues, "summary": self.summary, "headers": self.headers,
                "preview": shown, "preview_truncated": len(self.samples) > preview,
                "last_sample": self.samples[-1] if self.samples else None, "config": self.config}


# ---------------------------------------------------------------------------
# CSV reading
# ---------------------------------------------------------------------------

def _decode_rows(content: str) -> tuple[list[str], list[tuple[int, list[str]]], str]:
    """Return (headers, [(file_line_number, cells)], delimiter). Blank lines are skipped, a BOM is dropped."""
    text = content.lstrip("﻿")
    first = next((ln for ln in text.splitlines() if ln.strip()), "")
    delimiter = max((",", ";", "\t"), key=lambda d: first.count(d)) if first else ","
    reader = csv.reader(io.StringIO(text), delimiter=delimiter)
    headers: list[str] = []
    rows: list[tuple[int, list[str]]] = []
    for cells in reader:
        if not cells or all(not c.strip() for c in cells):
            continue
        if not headers:
            headers = [c.strip() for c in cells]
            continue
        rows.append((reader.line_num, cells))
    return headers, rows, delimiter


def _suggest(guess) -> dict:
    """Column hints only; units and pressure basis are never guessed."""
    t = guess("time", "stamp", "date", "elapsed", exact=("t_s", "t_min", "t_h", "t_sec", "t"))
    temp = guess("temp", "rail", "t_rail", exact=("t_k", "t_c", "t_f", "t_degc", "t_degf"), skip=(t,))
    pres = guess("press", "p_up", "bar", "psi", "mpa", "kpa", exact=("p", "p_k", "p_pa"), skip=(t, temp))
    return {"time_column": t, "temperature_column": temp, "pressure_column": pres}


def inspect_csv(filename: str, content: str) -> dict:
    """Headers + a sample of rows + a suggested mapping, so the operator can map columns."""
    if len(content.encode("utf-8", "ignore")) > MAX_CSV_BYTES:
        return {"ok": False, "issues": [_issue("error", "file_too_large", f"File exceeds {MAX_CSV_BYTES // (1024 * 1024)} MB.")]}
    headers, rows, delimiter = _decode_rows(content)
    if not headers:
        return {"ok": False, "issues": [_issue("error", "empty_file", "The file has no header row.")]}
    low = {h: h.lower() for h in headers}

    def guess(*needles: str, exact: tuple[str, ...] = (), skip: tuple = ()) -> str | None:
        hit = next((h for h, l in low.items() if h not in skip and (l in exact or any(n in l for n in needles))), None)
        return hit

    return {
        "ok": True, "issues": [], "filename": filename, "delimiter": delimiter, "headers": headers,
        "n_rows": len(rows), "sample_rows": [cells for _, cells in rows[:5]],
        "sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
        "suggested": _suggest(guess),
    }


# ---------------------------------------------------------------------------
# Parsing helpers
# ---------------------------------------------------------------------------

def _finite_float(text: str) -> float | None:
    s = text.strip()
    if not s:
        return None
    try:
        v = float(s)
    except ValueError:
        return None
    return v if math.isfinite(v) else None


def resolve_timezone(name: str | None):
    """'UTC', an IANA name ('Africa/Kampala') or a fixed offset ('+03:00'). Returns tzinfo or None if invalid."""
    if not name:
        return None
    n = name.strip()
    if n.upper() in ("UTC", "Z"):
        return timezone.utc
    if n[0] in "+-" and len(n) in (5, 6):
        try:
            sign = -1 if n[0] == "-" else 1
            hh, mm = n[1:].replace(":", "")[:2], n[1:].replace(":", "")[2:4]
            return timezone(sign * timedelta(hours=int(hh), minutes=int(mm)))
        except ValueError:
            return None
    try:
        return ZoneInfo(n)
    except (ZoneInfoNotFoundError, ValueError):
        return None


def _parse_timestamp(text: str, default_tz) -> tuple[datetime | None, str | None]:
    """Returns (aware UTC datetime, error). A naive timestamp uses default_tz (which must be provided)."""
    s = text.strip()
    if not s:
        return None, "empty timestamp"
    try:
        dt = datetime.fromisoformat(s)
    except ValueError:
        return None, "not an ISO 8601 timestamp"
    if dt.tzinfo is None:
        if default_tz is None:
            return None, "no UTC offset and no timezone selected"
        dt = dt.replace(tzinfo=default_tz)
    return dt.astimezone(timezone.utc), None


# ---------------------------------------------------------------------------
# Validation + normalization
# ---------------------------------------------------------------------------

def validate_csv(draft: SourceDraft) -> ValidationResult:
    spec = draft.csv
    issues: list[dict] = []
    if spec is None or not spec.content.strip():
        return ValidationResult(False, [_issue("error", "no_file", "No CSV file has been chosen.")], [], {}, [], None)
    if len(spec.content.encode("utf-8", "ignore")) > MAX_CSV_BYTES:
        return ValidationResult(False, [_issue("error", "file_too_large", f"File exceeds {MAX_CSV_BYTES // (1024 * 1024)} MB.")],
                                [], {}, [], None)
    headers, rows, delimiter = _decode_rows(spec.content)
    if not headers:
        return ValidationResult(False, [_issue("error", "empty_file", "The file has no header row.")], [], {}, [], None)

    # --- configuration-level checks (required mappings, units, timezone) ---
    for label, col in (("timestamp / elapsed-time", spec.time_column), ("rail temperature", spec.temperature_column),
                       ("upstream pressure", spec.pressure_column)):
        if not col:
            issues.append(_issue("error", "mapping_missing", f"Map a column for {label}."))
        elif col not in headers:
            issues.append(_issue("error", "mapping_unknown_column", f"Column '{col}' ({label}) is not in the file.", column=col))
    cols = [c for c in (spec.time_column, spec.temperature_column, spec.pressure_column) if c]
    if len(set(cols)) != len(cols):
        issues.append(_issue("error", "mapping_duplicate", "The same column is mapped to more than one field."))
    if spec.temperature_unit is None:
        issues.append(_issue("error", "unit_missing", "Select the source temperature unit."))
    if spec.pressure_unit is None:
        issues.append(_issue("error", "unit_missing", "Select the source pressure unit."))
    tz = resolve_timezone(spec.timezone)
    if spec.timezone and tz is None:
        issues.append(_issue("error", "timezone_invalid", f"Unknown timezone '{spec.timezone}'."))
    if not rows:
        issues.append(_issue("error", "no_rows", "The file has a header but no data rows."))
    if any(i["level"] == "error" for i in issues):
        return ValidationResult(False, issues, [], {"n_rows": len(rows)}, headers, None)

    ti, ci, pi = headers.index(spec.time_column), headers.index(spec.temperature_column), headers.index(spec.pressure_column)
    t_fn = TEMPERATURE_UNITS[spec.temperature_unit][1]
    p_factor = PRESSURE_UNITS_TO_BAR[spec.pressure_unit]
    e_factor = ELAPSED_UNITS_TO_S[spec.elapsed_unit]

    samples: list[dict] = []
    n_missing = 0
    bad_rows: set[int] = set()
    n_errors = 0
    first_ts: datetime | None = None
    prev_time: float | None = None
    naive_needs_tz_reported = False

    def err(row_no, line, code, msg, col, val):
        nonlocal n_errors
        n_errors += 1
        bad_rows.add(row_no)
        if len(issues) < MAX_ERRORS_REPORTED:
            issues.append(_issue("error", code, msg, row=row_no, line=line, column=col, value=val))

    for row_no, (line, cells) in enumerate(rows, start=1):
        if len(cells) <= max(ti, ci, pi):
            n_missing += 1
            err(row_no, line, "row_short", f"Row has {len(cells)} cells; expected at least {max(ti, ci, pi) + 1}.", None, None)
            continue
        raw_t, raw_p, raw_time = cells[ci], cells[pi], cells[ti]
        t_val, p_val = _finite_float(raw_t), _finite_float(raw_p)
        row_ok = True
        if t_val is None:
            row_ok = False
            if not raw_t.strip():
                n_missing += 1
            err(row_no, line, "temperature_invalid",
                "Rail temperature is empty." if not raw_t.strip() else "Rail temperature is not a finite number.",
                spec.temperature_column, raw_t)
        if p_val is None:
            row_ok = False
            if not raw_p.strip():
                n_missing += 1
            err(row_no, line, "pressure_invalid",
                "Upstream pressure is empty." if not raw_p.strip() else "Upstream pressure is not a finite number.",
                spec.pressure_column, raw_p)

        elapsed_s: float | None = None
        ts_iso: str | None = None
        if spec.time_kind == "elapsed":
            ev = _finite_float(raw_time)
            if ev is None:
                row_ok = False
                if not raw_time.strip():
                    n_missing += 1
                err(row_no, line, "elapsed_invalid", "Elapsed time is not a finite number.", spec.time_column, raw_time)
            else:
                elapsed_s = ev * e_factor
                if elapsed_s < 0:
                    row_ok = False
                    err(row_no, line, "elapsed_negative", "Elapsed time is negative.", spec.time_column, raw_time)
                elif prev_time is not None and elapsed_s < prev_time:
                    row_ok = False
                    err(row_no, line, "time_backwards", "Elapsed time goes backwards.", spec.time_column, raw_time)
        else:
            dt, why = _parse_timestamp(raw_time, tz)
            if dt is None:
                row_ok = False
                if why and "timezone" in why:
                    if not naive_needs_tz_reported:
                        naive_needs_tz_reported = True
                        issues.insert(0, _issue("error", "timezone_required",
                                                "Timestamps have no UTC offset. Select the timezone they were recorded in.",
                                                column=spec.time_column))
                    n_errors += 1
                    bad_rows.add(row_no)
                else:
                    if not raw_time.strip():
                        n_missing += 1
                    err(row_no, line, "timestamp_invalid", f"Invalid timestamp: {why}.", spec.time_column, raw_time)
            else:
                if first_ts is None:
                    first_ts = dt
                elapsed_s = (dt - first_ts).total_seconds()
                ts_iso = dt.isoformat().replace("+00:00", "Z")
                if prev_time is not None and elapsed_s < prev_time:
                    row_ok = False
                    err(row_no, line, "time_backwards", "Timestamp is earlier than the previous row.", spec.time_column, raw_time)
        if not row_ok:
            continue
        temp_c = t_fn(t_val)
        p_bar = p_val * p_factor
        if spec.pressure_basis == "absolute" and p_bar < 0:
            err(row_no, line, "pressure_negative_absolute", "Absolute pressure cannot be negative.", spec.pressure_column, raw_p)
            continue
        prev_time = elapsed_s
        samples.append({
            "source_mode": "CSV_IMPORT", "config_revision": None, "seq": len(samples),
            "elapsed_s": elapsed_s, "source_timestamp_utc": ts_iso, "delivered_unix_s": None,
            "rail_temperature_c": temp_c, "upstream_pressure_bar": p_bar,
            "pressure_basis": spec.pressure_basis, "kind": "imported",
            "source_row": row_no, "raw": {"time": raw_time.strip(), "temperature": t_val, "pressure": p_val},
        })

    if n_errors > len(issues):
        issues.append(_issue("error", "more_errors", f"{n_errors - len([i for i in issues if i['level'] == 'error'])} more problems not listed."))
    warnings = _warnings(spec, samples)
    issues.extend(warnings)
    n_invalid = len(bad_rows)
    summary = {
        "n_rows": len(rows), "n_valid": len(samples), "n_invalid_rows": n_invalid, "n_missing_values": n_missing,
        "first_source_timestamp_utc": samples[0]["source_timestamp_utc"] if samples else None,
        "last_source_timestamp_utc": samples[-1]["source_timestamp_utc"] if samples else None,
        "first_elapsed_s": samples[0]["elapsed_s"] if samples else None,
        "last_elapsed_s": samples[-1]["elapsed_s"] if samples else None,
        "delimiter": delimiter,
    }
    has_error = any(i["level"] == "error" for i in issues) or n_invalid > 0 or not samples
    if not samples and not any(i["level"] == "error" for i in issues):
        issues.append(_issue("error", "no_valid_rows", "No valid rows."))
    config = None
    if not has_error:
        config = {
            "mode": "CSV_IMPORT", "source": {
                "filename": spec.filename, "sha256": hashlib.sha256(spec.content.encode("utf-8")).hexdigest(),
                "delimiter": delimiter, "headers": headers, "n_rows": len(rows),
            },
            "channel_mapping": {"time": spec.time_column, "rail_temperature": spec.temperature_column,
                                "upstream_pressure": spec.pressure_column},
            "source_units": {"temperature": spec.temperature_unit, "pressure": spec.pressure_unit,
                             "elapsed": spec.elapsed_unit if spec.time_kind == "elapsed" else None},
            "normalized_units": {"rail_temperature": "degC", "upstream_pressure": "bar"},
            "timestamp_basis": ({"kind": "elapsed", "unit": spec.elapsed_unit} if spec.time_kind == "elapsed" else
                                {"kind": "timestamp", "timezone_for_naive": spec.timezone, "stored_as": "UTC (ISO 8601)"}),
            "pressure_basis": spec.pressure_basis,
            "equilibrium_gate": equilibrium_gate(spec.pressure_basis),
            "calibration": calibration_record(draft.calibration),
            "n_samples": len(samples),
        }
    return ValidationResult(not has_error, issues, samples, summary, headers, config)


def _warnings(spec: CsvSpec, samples: list[dict]) -> list[dict]:
    out: list[dict] = []
    if spec.pressure_basis == "unknown":
        out.append(_issue("warning", "pressure_basis_unknown",
                          "Pressure basis is unknown. Readings are kept, but equilibrium and subcooling stay disabled."))
    elif spec.pressure_basis == "gauge":
        out.append(_issue("warning", "pressure_basis_gauge",
                          "Pressure is gauge. No atmospheric offset is applied, so equilibrium stays disabled."))
    if samples:
        temps = [s["rail_temperature_c"] for s in samples]
        if min(temps) < -60 or max(temps) > 150:
            out.append(_issue("warning", "temperature_range", f"Temperatures span {min(temps):.1f} to {max(temps):.1f} °C. Check the unit."))
        press = [s["upstream_pressure_bar"] for s in samples]
        if max(press) > 1000:
            out.append(_issue("warning", "pressure_range", f"Pressures reach {max(press):.0f} bar. Check the unit."))
        times = [s["elapsed_s"] for s in samples]
        if len(times) > 1 and len(set(times)) < len(times):
            out.append(_issue("warning", "duplicate_times", "Some rows share the same time."))
    return out


def calibration_record(cal: dict[str, ChannelCalibration]) -> dict:
    """Stored verbatim. This app applies no calibration correction of any kind."""
    return {k: {"reference": (cal[k].reference if k in cal else ""), "status": (cal[k].status if k in cal else "unknown"),
                "correction_applied_by_app": False} for k in CHANNEL_KEYS}


def simulation_config(draft: SourceDraft) -> dict:
    return {
        "mode": "SIMULATION",
        "source": {"generator": "mh100_app.adapters.simulation.SimSensors (default Scenario)", "filename": None},
        "channel_mapping": {"time": "frame elapsed time", "rail_temperature": "t_rail_c", "upstream_pressure": "p_up_bar"},
        "source_units": {"temperature": "degC", "pressure": "bar", "elapsed": "s"},
        "normalized_units": {"rail_temperature": "degC", "upstream_pressure": "bar"},
        "timestamp_basis": {"kind": "elapsed", "unit": "s"},
        "pressure_basis": "absolute",           # declared by the simulator's channel definition
        "equilibrium_gate": equilibrium_gate("absolute"),
        "calibration": calibration_record(draft.calibration),
    }


def lab_controller_config(draft: SourceDraft) -> dict:
    """Live readings from the desktop Lab Controller. No rail temperature or reactor pressure is among them, so the
    normalized T/P series stays empty and nothing is relabelled to fill it."""
    from .adapters.controller_feed import FEED_CHANNELS
    from .channels import CHANNELS
    units = {k: c.unit for k, c in CHANNELS.items()}
    return {
        "mode": "LAB_CONTROLLER",
        "source": {"generator": "Lab Controller instrument feeds", "filename": None},
        "channel_mapping": {name: list(ids) for name, ids in FEED_CHANNELS.items()},
        "source_units": {ch: units[ch] for ids in FEED_CHANNELS.values() for ch in ids},
        "normalized_units": {},
        "timestamp_basis": {"kind": "timestamp", "basis": "Lab Controller read time; the instruments report no clock"},
        "pressure_basis": "unknown",
        "equilibrium_gate": {**equilibrium_gate("unknown"), "reason": NO_PRESSURE_SOURCE},
        "calibration": calibration_record(draft.calibration),
    }


def normalize_sim_frame(frame: dict, revision: int, pressure_basis: str = "absolute") -> dict | None:
    """One streamed simulator frame -> normalized sample, or None when a required channel has no value."""
    vals = frame.get("values", {})
    t, p = vals.get("t_rail_c"), vals.get("p_up_bar")
    if not t or not p or t.get("value") is None or p.get("value") is None:
        return None
    return {
        "source_mode": "SIMULATION", "config_revision": revision, "seq": None, "elapsed_s": frame["t_s"],
        "source_timestamp_utc": None, "delivered_unix_s": frame.get("sampled_wall_unix_s"),
        "rail_temperature_c": float(t["value"]), "upstream_pressure_bar": float(p["value"]),
        "pressure_basis": pressure_basis, "kind": "simulated",
    }


def content_hash(config: dict) -> str:
    """Stable fingerprint of a configuration document (used to recognise a repeat of the active one)."""
    import json
    return hashlib.sha256(json.dumps(config, sort_keys=True, default=str).encode("utf-8")).hexdigest()
