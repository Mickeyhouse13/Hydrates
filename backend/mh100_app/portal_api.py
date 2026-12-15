"""Experimental Portal (Step 3): review, annotate and export a run.

READ-ONLY with respect to instruments. Nothing in this module reaches an adapter, writes a command or a setpoint, or starts a
recording; opening a record, previewing evidence and downloading a package only read stored files. The only writes are operator
annotations (notes and review flags), saved with server timestamps and independent of the run lifecycle.

A record is addressed by its canonical run id (a Run Control lab run) or by its experiment id (any record, including legacy
experiments that have no run). Everything shown for an older run comes from that record's own saved linkage -- the source snapshot
bound at creation, its immutable saved revision files, its protocol snapshot -- never from the source that is active now.
"""
from __future__ import annotations

import csv
import io
import hashlib
import json
import urllib.parse
import logging
import pathlib
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Body, Query
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse

from .run_names import serial_of
from . import gauge
from . import run_timing
from . import run_control

if TYPE_CHECKING:
    from .storage import Storage
    from .telemetry import TelemetryBus

logger = logging.getLogger("mh100.portal")
router = APIRouter(prefix="/api/portal")

_storage: "Storage | None" = None
_bus: "TelemetryBus | None" = None

PAGE_DEFAULT = 500          # table rows per page
PAGE_MAX = 5000
CHART_POINTS = 2000         # drawn points; longer records are reduced with a min/max envelope per bucket
EVIDENCE_DIRS = {"images": "image", "raman": "raman"}


def configure(bus: "TelemetryBus", storage: "Storage"):
    global _bus, _storage
    _bus, _storage = bus, storage


def _st() -> "Storage":
    assert _storage is not None
    return _storage


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _iso(unix_s: float | None) -> str | None:
    if unix_s is None:
        return None
    try:
        return datetime.fromtimestamp(float(unix_s), timezone.utc).isoformat()
    except (TypeError, ValueError, OverflowError, OSError):
        return None


def _parse_ms(ts: str | None) -> float | None:
    if not ts:
        return None
    try:
        return datetime.fromisoformat(ts.replace("Z", "+00:00")).timestamp() * 1000
    except ValueError:
        return None


def _err(code: str, message: str, status: int = 404, **extra) -> JSONResponse:
    return JSONResponse({"error": message, "code": code, **extra}, status_code=status)


# ---------------------------------------------------------------------------
# Resolving a record
# ---------------------------------------------------------------------------

def _resolve(key: str):
    """key = canonical run id OR experiment id -> (experiment, run context | None); (None, None) when unknown."""
    ctx = _st().get_run_context(key)
    if ctx is not None:
        exp = _st().get_experiment(ctx["experiment_id"]) if ctx.get("experiment_id") else None
        return exp, ctx
    exp = _st().get_experiment(key)
    if exp is None:
        if str(key).upper().startswith("MH100-"):                       # a run serial number (run_names.py)
            from .run_names import serial_of
            ctxs = _st().list_run_contexts()
            c = next((c for c in ctxs if serial_of(c, ctxs) == str(key).upper()), None)
            if c is not None:
                return (_st().get_experiment(c["experiment_id"]) if c.get("experiment_id") else None), c
        return None, None
    return exp, _st().get_run_context_by_experiment(exp.id)


def _not_found(key: str) -> JSONResponse:
    return _err("record_not_found", f"No run or experiment record {key!r}")


# ---------------------------------------------------------------------------
# Evidence (existing files only; never touches an adapter)
# ---------------------------------------------------------------------------

CHART_LINK_HALF_WINDOW_S = 30.0
IMAGE_SUFFIXES = (".png", ".jpg")


def _evidence_link(key: str, tab_item: str) -> str:
    """App route that reopens this exact frame or spectrum in the portal's Evidence tab."""
    return f"/experiments/{key}?" + urllib.parse.urlencode({"tab": "evidence", "item": tab_item})


def _alignment_chart_link(key: str, alignment: dict | None, item: str) -> str | None:
    """A chart link exists only when the operator stored an explicit alignment (the same run, basis and window as notes use)."""
    if not alignment or alignment.get("x") is None:
        return None
    x = float(alignment["x"])
    q = {"run": key, "basis": "timestamp" if alignment["time_basis"] == "source_timestamp" else "elapsed",
         "from": f"{x - CHART_LINK_HALF_WINDOW_S:.3f}", "to": f"{x + CHART_LINK_HALF_WINDOW_S:.3f}", "evidence": item}
    return "/thermal?" + urllib.parse.urlencode(q)


def _processed_results(root: pathlib.Path, sub: str, stem: str) -> list[dict]:
    out = []
    d = root / sub
    for meta in sorted(d.glob(f"{stem}.processed.*.json")):
        m = _read_sidecar(meta)
        data = meta.with_suffix(".csv")
        if m is None or not data.is_file():
            continue
        out.append({"id": f"{sub}/{data.name}", "file": f"{sub}/{data.name}", "method": m.get("method"), "created_utc": m.get("created_utc"),
                    "actor": m.get("actor"), "input_sha256": m.get("input_sha256"), "peak_suggestions": m.get("suggested_peaks") or []})
    return out


def _read_sidecar(path: pathlib.Path) -> dict | None:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _evidence(eid: str) -> list[dict]:
    root = _st()._exp_dir(eid)
    exp, ctx = _resolve(eid)
    key = ctx["run_id"] if ctx else eid
    obs_by_item: dict[str, list[dict]] = {}
    for o in _st().list_observations(eid):
        obs_by_item.setdefault(o["evidence_id"], []).append(o)
    out: list[dict] = []
    for sub, kind in EVIDENCE_DIRS.items():
        d = root / sub
        if not d.is_dir():
            continue
        for data in sorted(p for p in d.iterdir() if p.is_file() and p.suffix in IMAGE_SUFFIXES + (".csv",) and not p.is_symlink()
                           and ".processed." not in p.name and ".original." not in p.name and not p.name.startswith(".")):
            sidecar = data.with_suffix(".json")
            meta: dict[str, Any] | None = None
            meta_problem = None
            if sidecar.is_file():
                try:
                    meta = json.loads(sidecar.read_text(encoding="utf-8"))
                except (OSError, ValueError):
                    meta_problem = "metadata file is unreadable"
            else:
                meta_problem = "no provenance sidecar was saved with this file"
            meta = meta or {}
            fm = meta.get("frame_metadata") or {}
            acquired = meta.get("acquired_unix_s")
            acquired_basis = meta.get("acquisition_timestamp_source")
            if acquired is None:
                if kind == "raman" and meta.get("source_file_mtime_unix_s") is not None:
                    acquired, acquired_basis = meta["source_file_mtime_unix_s"], meta.get("timestamp_source") or "source_file_mtime"
                elif kind == "image" and fm.get("file_mtime_unix_s") is not None:
                    acquired, acquired_basis = fm["file_mtime_unix_s"], "source_file_mtime"
            requested_by = meta.get("requested_by")
            hw = meta.get("hardware_synchronized") is True
            item_id = f"{sub}/{data.name}"
            alignment = meta.get("alignment")
            imported = meta.get("origin") == "import"
            orig = meta.get("original_file")
            out.append({
                "id": item_id, "kind": kind, "file": item_id, "media": {".png": "image/png", ".jpg": "image/jpeg"}.get(data.suffix, "text/csv"),
                "size_bytes": data.stat().st_size,
                "captured_utc": _iso(meta.get("capture_wall_unix_s")), "t_s": meta.get("t_s"),
                "acquired_utc": _iso(acquired), "acquisition_timestamp_source": acquired_basis,
                "arrival_time_only": acquired_basis in ARRIVAL_ONLY,
                "source": meta.get("source") or fm.get("source"), "data_kind": meta.get("kind") or fm.get("kind"), "mode": meta.get("mode"),
                "requested_by": "operator" if str(requested_by or "").startswith("operator") else (requested_by or None),
                "synchronization": "hardware_synchronized" if hw else "not_hardware_synchronized",
                "clock_basis": meta.get("clock_basis"),
                "pixel_scale_calibrated": meta.get("pixel_scale_calibrated") if kind == "image" else None,
                "provenance": "recorded" if not meta_problem else "missing", "provenance_note": meta_problem,
                # Step 5: imported (saved) evidence. Absent on captures and legacy files, which stay readable unchanged.
                "origin": "import" if imported else "capture",
                "run_id": meta.get("run_id") if imported else (ctx["run_id"] if ctx else None), "experiment_id": eid,
                "imported_utc": _iso(meta.get("imported_unix_s")), "imported_by": meta.get("imported_by"),
                "original_file": (f"{sub}/{pathlib.PurePosixPath(orig).name}" if orig else (item_id if imported else None)),
                "original_filename": (meta.get("import") or {}).get("filename"), "sha256": (meta.get("import") or {}).get("sha256"),
                "time_basis": meta.get("time_basis") or ("unaligned" if imported else None),
                "alignment": alignment,
                "dimensions": meta.get("dimensions"),
                "calibration": (meta.get("calibration") if imported else None),
                "source_note": meta.get("source_note"),
                "spectrum": ({k: meta.get(k) for k in ("n_points", "x_unit", "y_unit", "delimiter", "order", "units_stated", "units_assumed")}
                             if kind == "raman" and imported else None),
                "instrument_metadata": meta.get("instrument_metadata"), "sample_location": meta.get("sample_location"),
                "header_acquired_text": meta.get("header_acquired_text"),
                "processing": _processed_results(root, sub, data.stem) if kind == "raman" else [],
                "observations": [_observation_view(o, key) for o in obs_by_item.get(item_id, [])],
                "open_link": _evidence_link(key, item_id), "chart_link": _alignment_chart_link(key, alignment, item_id),
            })
    return out


def _observation_view(o: dict, key: str) -> dict:
    return {"id": o["id"], "evidence_id": o["evidence_id"], "run_id": o["run_id"], "kind": o["kind"], "status": o["status"], "data": o["data"],
            "note": o["note"], "assignment": o["assignment"], "created_utc": o["created_utc"], "actor": o["actor"],
            "reviewed_utc": o["reviewed_utc"], "reviewed_by": o["reviewed_by"], "open_link": _evidence_link(key, o["evidence_id"])}


# ---------------------------------------------------------------------------
# Telemetry: the selected record's own samples
# ---------------------------------------------------------------------------

def _read_jsonl(path: pathlib.Path) -> list[dict]:
    rows = []
    for line in path.read_text(encoding="utf-8").splitlines():
        if line.strip():
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    return rows


def _flow(values: dict) -> dict:
    """Flow read-backs recorded with a sample (None when the channel was not recorded)."""
    out = {}
    for name, ch in (("flow_ch4_sccm", "q_ch4_sccm"), ("flow_h2o_ul_min", "q_h2o_ul_min")):
        v = (values or {}).get(ch)
        out[name] = v.get("value") if isinstance(v, dict) and isinstance(v.get("value"), (int, float)) else None
    return out


# A spectrum timed by when its file appeared (or was last written), not by LabSpec's own acquisition time.
ARRIVAL_ONLY = ("labspec_file_written", "source_file_mtime")


def _telemetry(exp, ctx: dict | None) -> dict:
    """Every sample of the record at full resolution (callers page or reduce it; the package keeps all of it)."""
    base = {"run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id if exp else None,
            "units": {"rail_temperature": "°C", "upstream_pressure": "bar"}, "samples": [], "n_samples": 0}
    if ctx is None:
        # Legacy record: whatever was recorded for that experiment, with the source stated as unknown.
        path = _st()._exp_dir(exp.id) / "telemetry_samples.jsonl"
        base.update({"source_mode": exp.mode.value, "label": f"Legacy record ({exp.mode.value}); no bound source revision",
                     "bound_revision": None, "pressure_basis": "unknown",
                     "time_basis": {"kind": "elapsed", "label": "Elapsed time since the telemetry bus started (host clock); no source timestamps"}})
        if not path.is_file():
            return {**base, "available": False, "reason": "No telemetry was recorded for this experiment."}
        samples = []
        for f in _read_jsonl(path):
            v = f.get("values") or {}
            t, p = v.get("t_rail_c"), v.get("p_up_bar")
            if not isinstance(t, dict) or not isinstance(p, dict) or t.get("value") is None or p.get("value") is None:
                continue
            samples.append({"t_s": f.get("t_s"), "t_run_s": None, "source_timestamp_utc": None,
                            "rail_temperature_c": t["value"], "upstream_pressure_bar": p["value"], "kind": t.get("kind"), **_flow(v)})
        return {**base, "available": True, "samples": samples, "n_samples": len(samples), "reason": None}

    cfg = ctx["source_snapshot"]["config"]
    basis = cfg.get("pressure_basis") or "unknown"
    mode = ctx["source_mode"]
    rev = ctx["source_revision"]
    base.update({"source_mode": mode, "bound_revision": rev, "pressure_basis": basis,
                 "label": run_control.SOURCE_LABELS.get(mode, mode)})
    if mode == "LAB_CONTROLLER":
        return _lab_telemetry(base, ctx, rev, cfg)
    if mode == "CSV_IMPORT":
        sdir = _st()._source_dir(rev)
        if not (sdir / "samples.json").is_file():
            return {**base, "available": False, "reason": f"The saved files of source revision {rev} are missing, so its samples cannot be shown.",
                    "time_basis": {"kind": "unknown", "label": "Unavailable"}}
        rows = _st().load_source_samples(rev)
        has_ts = any(r.get("source_timestamp_utc") for r in rows)
        samples = [{"t_s": r.get("elapsed_s"), "t_run_s": None, "source_timestamp_utc": r.get("source_timestamp_utc"),
                    "rail_temperature_c": r.get("rail_temperature_c"), "upstream_pressure_bar": r.get("upstream_pressure_bar"),
                    "kind": r.get("kind") or "imported"} for r in rows]
        tb = ({"kind": "source_timestamp", "label": "Original source timestamps from the imported file (UTC); preserved unchanged"} if has_ts else
              {"kind": "elapsed", "label": "Elapsed time from the imported file's own time column; the file carries no absolute timestamps"})
        return {**base, "available": True, "samples": samples, "n_samples": len(samples), "reason": None, "time_basis": tb,
                "review": True}

    # Simulation: only samples the run recorded, of its bound revision, inside its recorded window.
    eid = ctx.get("experiment_id")
    tb = {"kind": "elapsed", "label": "Elapsed time since run start (host clock). Simulated samples carry no source timestamps"}
    path = _st()._exp_dir(eid) / "telemetry_samples.jsonl" if eid else None
    start_ms, end_ms = _parse_ms(ctx.get("started_utc")), _parse_ms(ctx.get("ended_utc"))
    window = {"from_utc": ctx.get("started_utc"), "to_utc": ctx.get("ended_utc")}
    if path is None or not path.is_file():
        return {**base, "available": False, "time_basis": tb, "window": window,
                "reason": "This run recorded no samples (it was never started, or recording produced none)."}
    other_rev = outside = 0
    samples = []
    for f in _read_jsonl(path):
        if f.get("config_revision") != rev:
            other_rev += 1
            continue
        wall = f.get("sampled_wall_unix_s")
        ms = wall * 1000 if isinstance(wall, (int, float)) else None
        if start_ms is not None and (ms is None or ms < start_ms - 1) or end_ms is not None and (ms is None or ms > end_ms + 1):
            outside += 1
            continue
        n = f.get("normalized") or {}
        t, p = n.get("rail_temperature_c"), n.get("upstream_pressure_bar")
        if t is None or p is None:
            continue
        samples.append({"t_s": f.get("t_s"), "t_run_s": (ms - start_ms) / 1000 if ms is not None and start_ms is not None else None,
                        "source_timestamp_utc": None, "rail_temperature_c": t, "upstream_pressure_bar": p, "kind": n.get("kind") or "simulated",
                        **_flow(f.get("values"))})
    return {**base, "available": True, "samples": samples, "n_samples": len(samples), "reason": None, "time_basis": tb,
            "window": window, "excluded": {"other_revision": other_rev, "outside_window": outside}}


def _utc(unix_s) -> str | None:
    if not isinstance(unix_s, (int, float)):
        return None
    return datetime.fromtimestamp(unix_s, timezone.utc).isoformat(timespec="milliseconds")


def _lab_telemetry(base: dict, ctx: dict, rev: int, cfg: dict) -> dict:
    """Samples a Lab Controller run recorded: every feed channel with its quality, source and read time."""
    units = cfg.get("source_units") or {}
    base = {**base, "channel_units": units, "instruments": ctx["source_snapshot"].get("instruments") or {}}
    tb = {"kind": "elapsed", "label": "Elapsed time since run start; each reading keeps the time Lab Controller read it (UTC)"}
    window = {"from_utc": ctx.get("started_utc"), "to_utc": ctx.get("ended_utc")}
    eid = ctx.get("experiment_id")
    path = _st()._exp_dir(eid) / "telemetry_samples.jsonl" if eid else None
    if path is None or not path.is_file():
        return {**base, "available": False, "time_basis": tb, "window": window,
                "reason": "This run recorded no samples (it was never started, or recording produced none)."}
    start_ms, end_ms = _parse_ms(ctx.get("started_utc")), _parse_ms(ctx.get("ended_utc"))
    start_qpc = run_timing.started_qpc(_st().list_run_events(ctx["run_id"]))
    other_rev = outside = 0
    samples = []
    for f in _read_jsonl(path):
        if f.get("config_revision") != rev:
            other_rev += 1
            continue
        wall = f.get("sampled_wall_unix_s")
        ms = wall * 1000 if isinstance(wall, (int, float)) else None
        if start_ms is not None and (ms is None or ms < start_ms - 1) or end_ms is not None and (ms is None or ms > end_ms + 1):
            outside += 1
            continue
        values = f.get("values") or {}
        # repeat: the same reading an earlier frame already carried (counted once, never as a fresh sample)
        channels = {ch: {"value": s.get("value"), "quality": s.get("quality"), "source": s.get("source"),
                         "collected_utc": _utc(s.get("source_unix_s")), **run_timing.reading_times(s, start_qpc)}
                    for ch in units if (s := values.get(ch)) is not None}
        samples.append({"t_s": f.get("t_s"), "t_run_s": (ms - start_ms) / 1000 if ms is not None and start_ms is not None else None,
                        "sampled_utc": _utc(wall), "source_timestamp_utc": None, "rail_temperature_c": None, "upstream_pressure_bar": None,
                        "kind": "measured", "channels": channels})
    return {**base, "available": True, "samples": samples, "n_samples": len(samples), "reason": None, "time_basis": tb,
            "window": window, "excluded": {"other_revision": other_rev, "outside_window": outside},
            "run_clock": {"started_qpc_s": start_qpc, "kind": "host performance counter" if start_qpc is not None else None}}


def _reduce(samples: list[dict], max_points: int) -> list[dict]:
    """Chart reduction that keeps what matters: per bucket the first sample plus the min and max of each channel, in time order.
    The table and the package always use the full-resolution samples; nothing here is stored or exported."""
    n = len(samples)
    if n <= max_points:
        return samples
    buckets = max(1, max_points // 5)
    size = -(-n // buckets)
    keep: set[int] = set()
    for b in range(0, n, size):
        idx = range(b, min(b + size, n))
        keep.add(b)
        for field in ("rail_temperature_c", "upstream_pressure_bar"):
            vals = [(samples[i][field], i) for i in idx if samples[i][field] is not None]
            if vals:
                keep.add(min(vals)[1])
                keep.add(max(vals)[1])
    return [samples[i] for i in sorted(keep)]


def _telemetry_page(exp, ctx: dict | None, offset: int, limit: int, chart_points: int) -> dict:
    t = _telemetry(exp, ctx)
    allv = t["samples"]
    chart = _reduce(allv, chart_points)
    return {**t, "samples": allv[offset:offset + limit], "offset": offset, "chart": chart,
            "downsampled": len(chart) < len(allv), "chart_points": len(chart)}


def _coverage(tele: dict) -> dict:
    """Per channel of a saved run: how many samples hold a valid reading, when the first and last were read, and every gap
    (a span between two valid readings with invalid readings or no samples in between, plus any span at the start or end
    of the run window without one). Times are run time (s since start) and UTC, so each gap can be opened at its moment."""
    base = {"run_id": tele.get("run_id"), "source_mode": tele.get("source_mode"), "window": tele.get("window")}
    if not tele.get("available"):
        return {**base, "available": False, "reason": tele.get("reason"), "channels": [], "frame_gaps": []}
    samples = [s for s in tele["samples"] if s.get("t_run_s") is not None]
    win = tele.get("window") or {}
    start_ms, end_ms = _parse_ms(win.get("from_utc")), _parse_ms(win.get("to_utc"))
    start = start_ms / 1000 if start_ms is not None else None
    duration = (end_ms - start_ms) / 1000 if start_ms is not None and end_ms is not None else (samples[-1]["t_run_s"] if samples else 0.0)
    times = [s["t_run_s"] for s in samples]
    dts = sorted(b - a for a, b in zip(times, times[1:]) if b > a)
    median = dts[len(dts) // 2] if dts else None
    limit = max(3 * (median or 1.0), 3.0)
    at = lambda t: _utc(start + t) if start is not None else None

    def span(a: float, b: float, reason: str) -> dict:
        return {"from_s": round(a, 3), "to_s": round(b, 3), "duration_s": round(b - a, 3), "from_utc": at(a), "to_utc": at(b), "reason": reason}

    frame_gaps = [span(a, b, "no sample") for a, b in zip(times, times[1:]) if b - a > limit]
    if tele.get("source_mode") == "LAB_CONTROLLER":
        units = tele.get("channel_units") or {}
        reading = lambda s, ch: (s.get("channels") or {}).get(ch)
    else:
        units = {"rail_temperature_c": tele["units"]["rail_temperature"], "upstream_pressure_bar": tele["units"]["upstream_pressure"]}
        reading = lambda s, ch: None if s.get(ch) is None else {"value": s[ch], "quality": "ok", "collected_utc": None}
    channels = []
    for ch, unit in units.items():
        ok_t, counts, gaps, last_ok, bad = [], {"ok": 0, "stale": 0, "missing": 0, "other": 0}, [], None, set()
        first = last = None
        for s in samples:
            r = reading(s, ch)
            if (r or {}).get("repeat"):
                continue
            q = (r or {}).get("quality") or "missing"
            valid = q == "ok" and (r or {}).get("value") is not None
            counts["ok" if valid else q if q in counts else "other"] += 1
            t = s["t_run_s"]
            if not valid:
                bad.add(q)
                continue
            if last_ok is None and (bad or t > limit):
                gaps.append(span(0.0, t, " / ".join(sorted(bad)) if bad else "no valid reading at the start"))
            elif last_ok is not None and (bad or t - last_ok > limit):
                gaps.append(span(last_ok, t, " / ".join(sorted(bad)) if bad else "no sample"))
            bad, last_ok = set(), t
            first = first or {"t_run_s": t, "collected_utc": (r or {}).get("collected_utc")}
            last = {"t_run_s": t, "collected_utc": (r or {}).get("collected_utc"), "value": r["value"]}
        if last_ok is None:
            gaps.append(span(0.0, duration, "no valid reading in the run"))
        elif bad or duration - last_ok > limit:
            gaps.append(span(last_ok, max(duration, last_ok), " / ".join(sorted(bad)) if bad else "no valid reading at the end"))
        n = len(samples)
        channels.append({"channel": ch, "unit": unit, "n_samples": n, "n_valid": counts["ok"], "n_stale": counts["stale"],
                         "n_missing": counts["missing"], "n_other": counts["other"],
                         "coverage_pct": round(100 * counts["ok"] / n, 1) if n else 0.0, "first_valid": first, "last_valid": last, "gaps": gaps})
    return {**base, "available": True, "started_unix": start, "duration_s": round(duration, 3), "n_samples": len(samples),
            "median_interval_s": median, "gap_threshold_s": round(limit, 3), "frame_gaps": frame_gaps, "channels": channels}


def _lab_channels_csv(tele: dict) -> bytes:
    """One row per reading of a Lab Controller run: run time, the frame's wall time, the channel with its unit, the value,
    its quality, the time Lab Controller read it and where it came from. Nothing is interpolated or filled in."""
    units = tele.get("channel_units") or {}
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["t_run_s", "sampled_utc", "channel", "unit", "value", "quality", "collected_utc", "source"])
    for s in tele["samples"]:
        for ch, r in (s.get("channels") or {}).items():
            if r.get("repeat"):
                continue
            w.writerow(["" if s.get("t_run_s") is None else s["t_run_s"], s.get("sampled_utc") or "", ch, units.get(ch, ""),
                        "" if r.get("value") is None else r["value"], r.get("quality") or "", r.get("collected_utc") or "", r.get("source") or ""])
    return buf.getvalue().encode("utf-8")


def _telemetry_status(exp, ctx: dict | None) -> str | None:
    """None when the record's samples exist on disk, else the reason they cannot be shown. Reads no sample data."""
    if ctx is None:
        return None if (_st()._exp_dir(exp.id) / "telemetry_samples.jsonl").is_file() else "No telemetry was recorded for this experiment."
    if ctx["source_mode"] == "CSV_IMPORT":
        rev = ctx["source_revision"]
        return None if (_st()._source_dir(rev) / "samples.json").is_file() else \
            f"The saved files of source revision {rev} are missing, so its samples cannot be shown."
    eid = ctx.get("experiment_id")
    path = _st()._exp_dir(eid) / "telemetry_samples.jsonl" if eid else None
    return None if path is not None and path.is_file() else "This run recorded no samples (it was never started, or recording produced none)."


# ---------------------------------------------------------------------------
# Review summary of an imported-data run
# ---------------------------------------------------------------------------

def _review_summary(ctx: dict | None, events: list[dict]) -> dict | None:
    """None for a record that is not an imported-data review. Missing is NOT the same as zero samples."""
    if ctx is None or ctx["source_mode"] != "CSV_IMPORT":
        return None
    for e in reversed(events):
        if e["kind"] == "finished" and (e.get("detail") or {}).get("review_summary"):
            return {"available": True, "stored": True, **e["detail"]["review_summary"]}
    if not ctx.get("started_utc"):
        return {"available": False, "reason": "The review session was never started."}
    if not (_st()._source_dir(ctx["source_revision"]) / "samples.json").is_file():
        return {"available": False, "reason": f"No review summary was stored and the files of source revision {ctx['source_revision']} are missing."}
    rs = run_control._review_summary(ctx["source_revision"])
    return {"available": True, "stored": False, **(rs or {})}


# ---------------------------------------------------------------------------
# Timeline and annotations
# ---------------------------------------------------------------------------

def _monitor_link(a: dict, key: str) -> str:
    """App route that reopens the chart interval the annotation was made on (same run, basis and window)."""
    q = {"run": key, "basis": "timestamp" if a["time_basis"] == "source_timestamp" else "elapsed",
         "from": f"{a['x_from']:.3f}", "to": f"{a['x_to']:.3f}", "note": str(a["id"])}
    path = {"pt": "/pt-trajectory", "overview": "/"}.get(a["chart"], "/thermal")
    return path + "?" + urllib.parse.urlencode(q)


def _annotation_view(a: dict, key: str) -> dict:
    out = {"id": a["id"], "kind": a["kind"], "text": a["text"], "flag_type": a["flag_type"], "created_utc": a["created_utc"],
           "resolved_utc": a["resolved_utc"], "open": a["kind"] == "flag" and a["resolved_utc"] is None, "actor": a.get("actor")}
    if a.get("chart"):
        out["monitor"] = {"run_id": a["run_id"], "source_revision": a["source_revision"], "chart": a["chart"], "channel": a["channel"],
                          "time_basis": a["time_basis"], "selection": a["selection"], "x_from": a["x_from"], "x_to": a["x_to"],
                          "link": _monitor_link(a, key)}
    return out


def _annotations(eid: str) -> list[dict]:
    exp, ctx = _resolve(eid)
    key = ctx["run_id"] if ctx else eid
    return [_annotation_view(a, key) for a in _st().list_annotations(eid)]


def _timeline(exp, ctx: dict | None, steps: list[dict] | None) -> list[dict]:
    items: list[dict] = []
    events = _st().list_run_events(ctx["run_id"]) if ctx else []
    last_ts_for_step: dict[int, str] = {}
    for e in events:
        d = e.get("detail") or {}
        items.append({"ts_utc": e["ts_utc"], "source": "run", "kind": e["kind"], "step_index": e.get("step_index"), "detail": d, "actor": e.get("actor")})
        if e.get("step_index") is not None:
            last_ts_for_step[e["step_index"]] = e["ts_utc"]
    for i, st in enumerate(steps or []):
        dev = (st.get("deviations") or "").strip()
        if dev:
            items.append({"ts_utc": last_ts_for_step.get(i) or (ctx or {}).get("ended_utc") or (ctx or {}).get("started_utc"),
                          "source": "run", "kind": "deviation", "step_index": i, "detail": {"title": st.get("title"), "deviation": dev}})
    if exp is not None:
        for r in _st().db.execute("SELECT t_s,label,detail,channel FROM events WHERE experiment_id=? ORDER BY id", (exp.id,)).fetchall():
            items.append({"ts_utc": None, "source": "experiment", "kind": "experiment_event", "step_index": None,
                          "detail": {"label": r["label"], "detail": r["detail"], "channel": r["channel"], "t_s": r["t_s"]}})
        for a in _annotations(exp.id):
            items.append({"ts_utc": a["created_utc"], "source": "review",
                          "kind": "review_flag" if a["kind"] == "flag" else "monitor_note" if a.get("monitor") else "review_note",
                          "step_index": None, "detail": {"id": a["id"], "text": a["text"], "flag_type": a["flag_type"], "open": a["open"],
                                                         "resolved_utc": a["resolved_utc"], "monitor": a.get("monitor")}, "actor": a.get("actor")})
            if a["resolved_utc"]:
                items.append({"ts_utc": a["resolved_utc"], "source": "review", "kind": "review_flag_resolved", "step_index": None,
                              "detail": {"id": a["id"], "text": a["text"]}})
        for e in _evidence(exp.id):
            if e["origin"] != "import" and e["kind"] == "raman" and (e["acquired_utc"] or e["captured_utc"]):
                items.append({"ts_utc": e["acquired_utc"] or e["captured_utc"], "source": "evidence", "kind": "spectrum_acquired",
                              "step_index": None, "detail": {
                                  "file": e["file"], "acquired_utc": e["acquired_utc"], "captured_utc": e["captured_utc"],
                                  "time_basis": "arrival time only" if e["arrival_time_only"] else e["acquisition_timestamp_source"],
                                  "arrival_time_only": e["arrival_time_only"]}})
            if e["origin"] == "import":
                items.append({"ts_utc": e["imported_utc"], "source": "review", "kind": "evidence_imported", "step_index": None, "actor": e["imported_by"],
                              "detail": {"file": e["file"], "evidence_kind": e["kind"], "source": e["source"], "acquired_utc": e["acquired_utc"],
                                         "imported_utc": e["imported_utc"], "time_basis": e["time_basis"], "open_link": e["open_link"],
                                         "chart_link": e["chart_link"]}})
            for o in e["observations"]:
                items.append({"ts_utc": o["created_utc"], "source": "review", "kind": "evidence_observation", "step_index": None, "actor": o["actor"],
                              "detail": {"id": o["id"], "file": e["file"], "observation": o["kind"], "status": o["status"], "data": o["data"],
                                         "note": o["note"], "assignment": o["assignment"], "open_link": o["open_link"], "chart_link": e["chart_link"]}})
        for h in _tracking(exp.id)["history"]:
            items.append({"ts_utc": h["created_utc"], "source": "review", "kind": "plan_tracking_started", "step_index": None,
                          "detail": {"plan_name": h["plan_name"], "plan_revision": h["plan_revision"], "tol_t": h["tol_t"], "tol_p": h["tol_p"],
                                     "origin_kind": h["origin_kind"], "origin_x": h["origin_x"], "time_basis": h["time_basis"]}, "actor": h.get("actor")})
            if h["stopped_utc"]:
                items.append({"ts_utc": h["stopped_utc"], "source": "review", "kind": "plan_tracking_stopped", "step_index": None,
                              "detail": {"plan_revision": h["plan_revision"]}})
    # chronological; entries with no wall timestamp (legacy experiment events) keep their recorded order after dated ones
    dated = sorted((i for i in items if i["ts_utc"]), key=lambda i: i["ts_utc"])
    return dated + [i for i in items if not i["ts_utc"]]


# ---------------------------------------------------------------------------
# Detail assembly
# ---------------------------------------------------------------------------

def _protocol_steps(ctx: dict | None) -> list[dict]:
    if ctx is None:
        return []
    state = run_control.protocol_api._run_state(ctx["run_id"])         # saved/live step records of THIS run
    steps = (state or {}).get("steps")
    return steps if steps else ctx["template_snapshot"].get("steps", [])


def _evidence_counts(eid: str) -> dict:
    """Counts by file name only (no sidecar is parsed), so listing many records stays cheap."""
    root = _st()._exp_dir(eid)

    def n(sub: str, suffixes: tuple[str, ...]) -> int:
        d = root / sub
        return sum(1 for p in d.iterdir() if p.suffix in suffixes and p.is_file() and not p.is_symlink() and ".processed." not in p.name
                   and not p.name.startswith(".")) if d.is_dir() else 0
    return {"images": n("images", IMAGE_SUFFIXES), "raman": n("raman", (".csv",))}


def _detail(exp, ctx: dict | None) -> dict:
    eid = exp.id if exp else None
    events = _st().list_run_events(ctx["run_id"]) if ctx else []
    steps = _protocol_steps(ctx)
    ann = _annotations(eid) if eid else []
    tm = ctx["template_snapshot"]["template"] if ctx else None
    cfg = ctx["source_snapshot"]["config"] if ctx else None
    active = _st().get_active_source_config()
    active_rev = active["revision"] if active else None
    run_status = ctx["status"] if ctx else None
    ev = _evidence(eid) if eid else []
    missing: list[dict] = []
    if ctx is None:
        missing.append({"item": "run_context", "reason": "Legacy record: it has no Run Control linkage, so the protocol snapshot, bound source revision and run timing were never saved."})
    if exp is None:
        missing.append({"item": "experiment_record", "reason": "The linked experiment record no longer exists."})
    why_no_telemetry = _telemetry_status(exp, ctx) if exp is not None else None
    if why_no_telemetry:
        missing.append({"item": "telemetry", "reason": why_no_telemetry})
    if not ev:
        missing.append({"item": "evidence", "reason": "No microscope images or Raman spectra are saved with this record."})
    for e in ev:
        if e["provenance"] == "missing":
            missing.append({"item": f"evidence:{e['file']}", "reason": e["provenance_note"]})
    sample = exp.sample if exp else {}
    return {
        "key": ctx["run_id"] if ctx else eid, "run_id": ctx["run_id"] if ctx else None, "experiment_id": eid,
        "serial": serial_of(ctx) if ctx else None,
        "title": ctx["name"] if ctx else (exp.title if exp else None),
        "legacy": ctx is None,
        # frozen at run creation: which Rev B file set (ids + hashes) this run used; None for runs that never recorded one
        "stage_revision": (ctx["meta"].get("stage_revision") if ctx else None),
        "header": {
            "source_mode": ctx["source_mode"] if ctx else (exp.mode.value if exp else None),
            "source_label": (run_control.SOURCE_LABELS.get(ctx["source_mode"], ctx["source_mode"]) if ctx
                             else f"Legacy record ({exp.mode.value})" if exp else None),
            "bound_revision": ctx["source_revision"] if ctx else None,
            "run_status": run_status, "experiment_status": exp.status if exp else None,
            "status": run_status or (exp.status if exp else None),
        },
        "review": {"needs_review": any(a["open"] for a in ann), "open_flags": sum(1 for a in ann if a["open"]), "notes": sum(1 for a in ann if a["kind"] == "note")},
        "summary": {
            "protocol": ({"id": tm["id"], "name": tm["name"], "version": tm.get("version"), "summary": tm.get("summary"),
                          "historical_reference": tm.get("historical_reference"), "params": ctx["template_snapshot"].get("params", {}),
                          "steps": [{"index": i, "id": s.get("id"), "title": s.get("title"), "status": s.get("status"),
                                     "operator_confirmed": s.get("operator_confirmed"), "deviations": s.get("deviations") or "",
                                     "notes": s.get("notes") or "",
                                     # a step still open when the run ended has no fixed duration (the runner keeps counting)
                                     "elapsed_s": s.get("elapsed_s") if s.get("status") in ("completed", "skipped") else None}
                                    for i, s in enumerate(steps)]} if tm else None),
            "setup": ({"revision": ctx["source_revision"], "mode": ctx["source_mode"], "filename": (cfg.get("source") or {}).get("filename"),
                       "pressure_basis": cfg.get("pressure_basis") or "unknown", "timestamp_basis": cfg.get("timestamp_basis"),
                       "channel_mapping": cfg.get("channel_mapping"), "n_samples": ctx["source_snapshot"].get("n_samples"),
                       "config_hash": ctx["source_snapshot"].get("config_hash"), "active_revision": active_rev,
                       "differs_from_current_setup": active_rev is not None and active_rev != ctx["source_revision"]} if cfg is not None else None),
            "calibration": ((cfg or {}).get("calibration") or (exp.calibration if exp else {}) or {}),
            "meta": ({"gas": ctx["meta"].get("gas"), "liquid": ctx["meta"].get("liquid"), "capillary": ctx["meta"].get("capillary"),
                      "operator": ctx["meta"].get("operator") or (exp.operator if exp else None)} if ctx else
                     {"gas": None, "liquid": None, "capillary": None, "operator": exp.operator if exp else None}),
            "timing": {"created_utc": ctx["created_utc"] if ctx else (exp.created_utc if exp else None),
                       "started_utc": ctx.get("started_utc") if ctx else None, "ended_utc": ctx.get("ended_utc") if ctx else None,
                       "paused_total_s": ctx.get("paused_total_s") if ctx else None,
                       "elapsed_s": run_control._elapsed_s(ctx) if ctx else None},
            "experiment": ({"id": exp.id, "title": exp.title, "mode": exp.mode.value, "status": exp.status, "operator": exp.operator,
                            "notes": exp.notes, "sample": exp.sample, "conditions": exp.conditions, "data_sources": exp.data_sources}
                           if exp else None),
            "review_summary": _review_summary(ctx, events),
        },
        "evidence_counts": _evidence_counts(eid) if eid else {"images": 0, "raman": 0},
        "annotations": ann,
        "missing": missing,
        "scope": {"hardware_commands": False, "note": "The portal reviews records and saves annotations. It never commands an instrument."},
    }


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("/runs")
async def list_records(q: str = "", source: str = "", status: str = "", study: str = "", review: str = "", capillary: str = "",
                       coating: str = "", cycle: str = "", eligibility: bool = False):
    """One row per experiment record; lab runs carry their canonical run id, legacy records carry none. ``study`` keeps one
    study's runs (``none`` keeps exploratory runs); ``review`` keeps one review status (not_reviewed, partly_reviewed,
    reviewed, needs_review); ``capillary``, ``coating`` (its label, e.g. 'bare glass') and ``cycle`` keep runs on that
    capillary, coating or reuse cycle. With ``eligibility`` each row carries the status of each result under the shared rule
    (analysis_eligibility), and the reply a cohort summary."""
    from .run_review import review_status
    from .capillaries import coating_label
    from . import analysis_eligibility as ae
    q = q.strip().lower()
    all_ctx = _st().list_run_contexts()
    ctxs = {c["experiment_id"]: c for c in all_ctx if c.get("experiment_id")}
    rows = []
    for exp in _st().list_experiments():
        ctx = ctxs.get(exp.id)
        row_source = ctx["source_mode"] if ctx else "LEGACY"
        row_status = ctx["status"] if ctx else exp.status
        title = ctx["name"] if ctx else exp.title
        serial = serial_of(ctx, all_ctx) if ctx else None
        if q and q not in " ".join(str(x or "") for x in (ctx["run_id"] if ctx else "", serial, exp.id, title, exp.title)).lower():
            continue
        if source and source != row_source:
            continue
        if status and status != row_status:
            continue
        st = ((ctx or {}).get("meta") or {}).get("study")
        if study and (st or {}).get("id", "none") != study:
            continue
        rstatus = review_status(exp, ctx)
        if review and review != rstatus:
            continue
        cap = ((ctx or {}).get("meta") or {}).get("capillary") or {}
        cap_id = cap.get("registry_id") or cap.get("label") or None
        cap_row = {"id": cap_id, "coating": coating_label(cap), "cycle": cap.get("cycle"), "kind": cap.get("kind")}
        if capillary and capillary != (cap_id or "none"):
            continue
        if coating and coating != cap_row["coating"]:
            continue
        if cycle and str(cap_row["cycle"] or "none") != cycle:
            continue
        elig = None
        if eligibility:
            e = ae.assess(exp, ctx, ctx["run_id"] if ctx else exp.id)[0]
            elig = {"rule_version": e["rule_version"], "cohort": e["cohort"]["included"], "cohort_codes": e["cohort"]["codes"],
                    "simulated": e["source"]["simulated"],
                    "results": {i["analysis"]: {"status": i["status"], "codes": i["codes"], "first_reason": i["reasons"][0]["text"] if i["reasons"] else None}
                                for i in e["analyses"] if i["analysis"] in ae.OUTCOMES}}
        ann = _st().list_annotations(exp.id)
        tm = ctx["template_snapshot"]["template"] if ctx else None
        rows.append({
            "key": ctx["run_id"] if ctx else exp.id, "run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id,
            "serial": serial, "title": title, "date_utc": ctx["created_utc"] if ctx else exp.created_utc,
            "protocol": {"id": tm["id"], "name": tm["name"]} if tm else None,
            "source_mode": row_source, "source_revision": ctx["source_revision"] if ctx else None,
            "source_label": run_control.SOURCE_LABELS.get(row_source, f"Legacy ({exp.mode.value})"),
            "status": row_status, "legacy": ctx is None, "evidence": _evidence_counts(exp.id),
            "needs_review": any(a["kind"] == "flag" and a["resolved_utc"] is None for a in ann),
            "study": {"id": st["id"], "group": st["group"]} if st else None, "review_status": rstatus,
            "capillary": cap_row, **({"eligibility": elig} if eligibility else {})})
    out = {"runs": rows, "total": len(rows)}
    if eligibility:
        caps = {r["capillary"]["id"] or f"unrecorded:{r['key']}" for r in rows}
        out["summary"] = {"rule_version": ae.RULE_VERSION, "runs": len(rows), "capillaries": len(caps),
                          "in_cohort": sum(1 for r in rows if r["eligibility"]["cohort"]),
                          "results": {k: {st: sum(1 for r in rows if r["eligibility"]["results"][k]["status"] == st)
                                          for st in ("eligible", "not_eligible", "needs_review")} for k in ae.OUTCOMES}}
    return out


@router.get("/runs/{key}")
async def get_record(key: str):
    exp, ctx = _resolve(key)
    if exp is None and ctx is None:
        return _not_found(key)
    return {"record": _detail(exp, ctx)}


@router.get("/runs/{key}/temperature-log")
async def run_temperature_log(key: str):
    """Recorded TE-log readings (control-sensor temperature and setpoint) of this run, with source and receipt times."""
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    events = _te_log_rows(exp.id)
    rows = [e for e in events if e["event"] == "row"]
    gaps = [e for e in events if e["event"] == "gap"]
    return {"run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id, "n_rows": len(rows), "rows": rows, "gaps": gaps,
            "traces": {"control_temperature_c": "Copper cold-block temperature (TE MP-2444)", "setpoint_c": "Temperature setpoint"},
            "note": "MP-2444 thermistor in the copper cold block; not rail temperature."}


@router.get("/runs/{key}/telemetry")
async def get_telemetry(key: str, offset: int = Query(0, ge=0), limit: int = Query(PAGE_DEFAULT, ge=1, le=PAGE_MAX),
                        chart_points: int = Query(CHART_POINTS, ge=50, le=10000)):
    """One page of full-resolution samples (table) plus a reduced series for the chart; n_samples is the full count."""
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    return _telemetry_page(exp, ctx, offset, limit, chart_points)


@router.get("/runs/{key}/thermal-identification")
async def run_thermal_identification(key: str):
    """Step metrics, plant model and heat-leak line of the cooling stage, from what this run recorded (thermal_id.py)."""
    from . import run_series, thermal_id
    exp, _ = _resolve(key)
    if exp is None:
        return _not_found(key)
    return thermal_id.identify(run_series.load(key))


@router.get("/runs/{key}/heat-release")
async def run_heat_release(key: str):
    """Hydrate onset from the capillary-wall probe's warming during settled holds (heat_release.py)."""
    from . import heat_release, run_series
    exp, _ = _resolve(key)
    if exp is None:
        return _not_found(key)
    return heat_release.analyse(run_series.load(key))


@router.get("/runs/{key}/nucleation")
async def run_nucleation(key: str):
    """Survival statistics of the nucleation cycles recorded in this run (nucleation.py)."""
    from . import nucleation
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    return nucleation.analyse(_st().list_run_events(ctx["run_id"]) if ctx else [])


@router.get("/runs/{key}/pt-stages")
async def run_pt_stages(key: str):
    """Cooling-and-hold runs: the measured P-T path with its stages, the modeled region entry and the reviewed observation."""
    from . import pt_stages
    rec = pt_stages.record(key)
    return _not_found(key) if rec is None else rec


@router.get("/equilibrium")
async def equilibrium_curve(gas: str = ""):
    """The hydrate equilibrium curve of one guest gas, over its model's range only."""
    from . import pt_stages
    c = pt_stages.curve(gas)
    return _err("gas_unknown", f"No hydrate equilibrium curve for {gas!r}.") if c is None else c


@router.get("/thermal-identification")
async def all_thermal_identification(include_simulated: bool = False):
    """Thermal identification over every recorded run (each step of every run), combined. Simulated runs only on request."""
    from . import thermal_id
    keys = [c["run_id"] for c in _st().list_run_contexts()
            if c.get("started_utc") and (include_simulated or c.get("source_mode") != "SIMULATION")]
    out = thermal_id.identify_runs(keys)
    out["runs"] = [{k: r.get(k) for k in ("run_id", "available", "simulated", "channels", "step_summary", "plant", "reason")} | {"n_steps": len(r.get("steps") or [])}
                   for r in out["runs"]]
    return {**out, "include_simulated": include_simulated}


@router.get("/runs/{key}/coverage")
async def get_coverage(key: str):
    """Per-channel coverage of a saved run: valid readings, first and last valid reading, and every gap with its times."""
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    return _coverage(_telemetry(exp, ctx))


@router.get("/runs/{key}/evidence")
async def get_evidence(key: str):
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    return {"run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id, "evidence": _evidence(exp.id)}


@router.get("/runs/{key}/evidence/file")
async def get_evidence_file(key: str, path: str):
    """Stream one existing evidence file. Independent of any instrument connection; refuses anything outside images/ and raman/."""
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    root = _st()._exp_dir(exp.id).resolve()
    rel = pathlib.PurePosixPath(path)
    if rel.is_absolute() or ".." in rel.parts or len(rel.parts) != 2 or rel.parts[0] not in EVIDENCE_DIRS:
        return _err("invalid_path", "Only files directly inside images/ or raman/ can be opened.", 400)
    target = root / rel.parts[0] / rel.parts[1]
    if target.is_symlink() or not target.is_file() or target.resolve().parent.parent != root:
        return _err("file_missing", f"{path} is not saved with this record.")
    media = {".png": "image/png", ".jpg": "image/jpeg", ".csv": "text/csv", ".txt": "text/plain"}.get(target.suffix, "application/json")
    return FileResponse(target, media_type=media, headers={"Cache-Control": "no-store"})


@router.get("/runs/{key}/timeline")
async def get_timeline(key: str):
    exp, ctx = _resolve(key)
    if exp is None and ctx is None:
        return _not_found(key)
    return {"timeline": _timeline(exp, ctx, _protocol_steps(ctx))}


def _text(body: dict, field: str, limit: int = 4000) -> str | None:
    v = body.get(field)
    if not isinstance(v, str) or not v.strip() or len(v) > limit:
        return None
    return v.strip()


@router.post("/runs/{key}/notes")
async def add_note(key: str, body: dict = Body(...)):
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    text = _text(body, "text")
    if text is None:
        return _err("invalid_note", "A note needs some text (at most 4000 characters).", 422)
    row, created = _st().add_annotation(exp.id, ctx["run_id"] if ctx else None, "note", text, None, str(body.get("request_id") or "") or None)
    return {"annotation": _annotations_row(row), "duplicate": not created, "record": _detail(exp, ctx)}


@router.post("/runs/{key}/flags")
async def add_flag(key: str, body: dict = Body(...)):
    """Flag a gap (e.g. missing evidence). Does not touch the run lifecycle: an ended run stays ended."""
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    text = _text(body, "text")
    flag_type = str(body.get("flag_type") or "missing_evidence")
    if text is None:
        return _err("invalid_flag", "Describe the gap (at most 4000 characters).", 422)
    if flag_type not in ("missing_evidence", "data_gap", "other"):
        return _err("invalid_flag", "flag_type must be missing_evidence, data_gap or other.", 422)
    row, created = _st().add_annotation(exp.id, ctx["run_id"] if ctx else None, "flag", text, flag_type, str(body.get("request_id") or "") or None)
    return {"annotation": _annotations_row(row), "duplicate": not created, "record": _detail(exp, ctx)}


@router.post("/runs/{key}/flags/{flag_id}/resolve")
async def resolve_flag(key: str, flag_id: int):
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    row = _st().resolve_annotation(exp.id, flag_id)
    if row is None or row["kind"] != "flag":
        return _err("flag_not_found", f"No review flag {flag_id} on this record.")
    return {"annotation": _annotations_row(row), "record": _detail(exp, ctx)}


def _monitor_reduce(rows: list[tuple[float, dict]], max_points: int) -> list[tuple[float, dict]]:
    """Window reduction for monitoring charts: per bucket keep the first sample and the min and max of each channel."""
    n = len(rows)
    if n <= max_points:
        return rows
    size = -(-n // max(1, max_points // 5))
    keep: set[int] = set()
    for b in range(0, n, size):
        keep.add(b)
        for f in ("rail_temperature_c", "upstream_pressure_bar"):
            v = [(rows[i][1][f], i) for i in range(b, min(b + size, n)) if rows[i][1][f] is not None]
            if v:
                keep.update((min(v)[1], max(v)[1]))
    return [rows[i] for i in sorted(keep)]


@router.get("/runs/{key}/monitor-samples")
async def monitor_samples(key: str, x_from: float | None = Query(None, alias="from"), x_to: float | None = Query(None, alias="to"),
                          max_points: int = Query(6000, ge=100, le=20000)):
    """The run's own samples (bound revision, recorded window) for the monitoring pages, optionally limited to an x window
    (the same x the pages and annotations use) and reduced with a min/max envelope. Read-only."""
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    t = _telemetry(exp, ctx)
    if not t["available"]:
        return {**t, "samples": [], "n_window": 0, "reduced": False}
    kind = t["time_basis"]["kind"]
    rows = [(x, s) for s in t["samples"] if (x := _x_of(s, kind)) is not None]
    if x_from is not None:
        rows = [r for r in rows if r[0] >= x_from]
    if x_to is not None:
        rows = [r for r in rows if r[0] <= x_to]
    reduced = _monitor_reduce(rows, max_points)
    return {**t, "samples": [r[1] for r in reduced], "n_window": len(rows), "reduced": len(reduced) < len(rows)}


def _annotations_row(a: dict) -> dict:
    exp, ctx = _resolve(a["experiment_id"])
    return _annotation_view(a, ctx["run_id"] if ctx else a["experiment_id"])


def _x_of(s: dict, kind: str) -> float | None:
    """Position of a sample on the record's time axis: epoch seconds for source timestamps, else seconds since run start."""
    if kind == "source_timestamp":
        ts = s.get("source_timestamp_utc")
        if not ts:
            return None
        try:
            return datetime.fromisoformat(str(ts).replace("Z", "+00:00")).timestamp()
        except ValueError:
            return None
    v = s.get("t_run_s") if s.get("t_run_s") is not None else s.get("t_s")
    return float(v) if isinstance(v, (int, float)) else None


@router.post("/runs/{key}/monitoring-annotations")
async def add_monitoring_annotation(key: str, body: dict = Body(...)):
    """Operator note pinned to a point or interval of a monitoring chart. The selection is checked against the run's own
    samples (its bound revision and window); a repeated request_id returns the first write. Writes only to the app database."""
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    text = _text(body, "text")
    if text is None:
        return _err("invalid_note", "A note needs some text (at most 4000 characters).", 422)
    chart, channel = str(body.get("chart") or ""), str(body.get("channel") or "")
    if chart not in ("thermal", "pt", "overview") or channel not in ("temperature", "pressure", "both"):
        return _err("invalid_selection", "chart must be thermal, pt or overview and channel temperature, pressure or both.", 422)
    tele = _telemetry(exp, ctx)
    if not tele["available"] or tele["n_samples"] == 0:
        return _err("no_samples", "This run has no samples to annotate.", 409)
    kind = tele["time_basis"]["kind"]
    basis = "source_timestamp" if body.get("time_basis") in ("source_timestamp", "timestamp") else "elapsed"
    if basis != kind:
        return _err("time_basis_mismatch", f"This run's time axis is '{kind}'; the selection used '{basis}'.", 422)
    if ctx is not None and body.get("source_revision") not in (None, ctx["source_revision"]):
        return _err("revision_mismatch", f"This run is bound to source revision {ctx['source_revision']}.", 422)
    try:
        x0 = float(body.get("x_from"))
        x1 = float(body.get("x_to", body.get("x_from")))
    except (TypeError, ValueError):
        return _err("invalid_selection", "x_from and x_to must be numbers.", 422)
    if not (x0 == x0 and x1 == x1) or x1 < x0:
        return _err("invalid_selection", "The interval must run forward in time.", 422)
    xs = [x for x in (_x_of(s, kind) for s in tele["samples"]) if x is not None]
    if not xs:
        return _err("no_samples", "This run's samples carry no usable time.", 409)
    tol = 0.5
    if x0 < min(xs) - tol or x1 > max(xs) + tol:
        return _err("selection_outside_data", "The selection lies outside this run's recorded data.", 422)
    monitor = {"source_revision": tele["bound_revision"], "chart": chart, "channel": channel, "time_basis": basis,
               "selection": "point" if x0 == x1 else "interval", "x_from": x0, "x_to": x1}
    row, created = _st().add_annotation(exp.id, ctx["run_id"] if ctx else None, "note", text, None,
                                        str(body.get("request_id") or "") or None, monitor=monitor)
    return {"annotation": _annotations_row(row), "duplicate": not created, "record": _detail(exp, ctx)}


# ---------------------------------------------------------------------------
# Plan tracking: an explicit, stored comparison target for a run (never an instrument command)
# ---------------------------------------------------------------------------

def _tracking_view(r: dict) -> dict:
    return {"id": r["id"], "run_id": r["run_id"], "plan_revision": r["plan_revision"], "plan_name": r["plan_name"],
            "plan": json.loads(r["plan_json"]), "tol_t": r["tol_t"], "tol_p": r["tol_p"], "time_basis": r["time_basis"],
            "origin_x": r["origin_x"], "origin_kind": r["origin_kind"], "source_revision": r["source_revision"],
            "created_utc": r["created_utc"], "stopped_utc": r["stopped_utc"], "active": r["stopped_utc"] is None, "actor": r["actor"]}


def _tracking(eid: str) -> dict:
    hist = [_tracking_view(r) for r in _st().plan_tracking_history(eid)]
    cur = next((h for h in reversed(hist) if h["active"]), None)
    return {"tracking": cur, "history": hist}


def _clean_plan(raw) -> list[dict] | None:
    if not isinstance(raw, list) or not 1 <= len(raw) <= 60:
        return None
    out = []
    for i, st in enumerate(raw):
        if not isinstance(st, dict):
            return None
        try:
            v = {k: float(st[k]) for k in ("t0C", "t1C", "p0Bar", "p1Bar", "minutes")}
        except (KeyError, TypeError, ValueError):
            return None
        if not all(x == x and abs(x) < 1e6 for x in v.values()) or v["minutes"] <= 0:
            return None
        out.append({"id": str(st.get("id") or f"s{i + 1}")[:40], "name": str(st.get("name") or f"Step {i + 1}")[:80], **v})
    return out


@router.get("/runs/{key}/plan-tracking")
async def get_plan_tracking(key: str):
    exp, _ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    return _tracking(exp.id)


@router.post("/runs/{key}/plan-tracking")
async def start_plan_tracking(key: str, body: dict = Body(...)):
    """Operator explicitly tracks a plan for this run. Simulated runs use the run start as the plan origin; any run whose
    time axis comes from imported data needs an origin the operator aligned explicitly. Application database only."""
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    plan = _clean_plan(body.get("plan"))
    if plan is None:
        return _err("invalid_plan", "The plan needs 1-60 steps with numeric temperatures, pressures and a positive duration.", 422)
    try:
        tol_t, tol_p = float(body.get("tol_t")), float(body.get("tol_p"))
    except (TypeError, ValueError):
        return _err("invalid_tolerance", "Tolerances must be numbers.", 422)
    if not (0 < tol_t < 100 and 0 < tol_p < 1000):
        return _err("invalid_tolerance", "Tolerances must be positive and plausible.", 422)
    tele = _telemetry(exp, ctx)
    if not tele["available"] or tele["n_samples"] == 0:
        return _err("no_samples", "This run has no samples to compare with a plan.", 409)
    kind = tele["time_basis"]["kind"]
    basis = "source_timestamp" if body.get("time_basis") in ("source_timestamp", "timestamp") else "elapsed"
    if basis != kind:
        return _err("time_basis_mismatch", f"This run's time axis is '{kind}'; the plan origin used '{basis}'.", 422)
    if ctx is not None and body.get("source_revision") not in (None, ctx["source_revision"]):
        return _err("revision_mismatch", f"This run is bound to source revision {ctx['source_revision']}.", 422)
    simulated = tele.get("source_mode") == "SIMULATION" and kind == "elapsed"
    if body.get("origin_x") is None:
        if not simulated:
            return _err("origin_required", "This run's time comes from imported data: align the plan start to a recorded time first.", 422)
        origin, okind = 0.0, "run_start"
    else:
        try:
            origin = float(body["origin_x"])
        except (TypeError, ValueError):
            return _err("invalid_origin", "origin_x must be a number.", 422)
        xs = [x for x in (_x_of(s, kind) for s in tele["samples"]) if x is not None]
        if not xs or not (min(xs) - 0.5 <= origin <= max(xs) + 0.5):
            return _err("origin_outside_data", "The plan start must lie inside the run's recorded data.", 422)
        okind = "operator_aligned"
    canon = json.dumps({"plan": plan, "tol_t": tol_t, "tol_p": tol_p, "origin": origin, "basis": basis}, sort_keys=True)
    rec = {"plan_revision": hashlib.sha256(canon.encode()).hexdigest()[:10], "plan_name": str(body.get("plan_name") or "")[:80] or None,
           "plan_json": json.dumps(plan), "tol_t": tol_t, "tol_p": tol_p, "time_basis": basis, "origin_x": origin, "origin_kind": okind,
           "source_revision": tele["bound_revision"]}
    row, created = _st().start_plan_tracking(exp.id, ctx["run_id"] if ctx else None, rec, str(body.get("request_id") or "") or None)
    return {"tracking": _tracking_view(row), "duplicate": not created, **_tracking(exp.id)}


@router.delete("/runs/{key}/plan-tracking")
async def stop_plan_tracking(key: str):
    exp, _ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    _st().stop_plan_tracking(exp.id)
    return _tracking(exp.id)


# ---------------------------------------------------------------------------
# Run package (extends the existing evidence archive)
# ---------------------------------------------------------------------------


def _pump_readings_csv(eid: str) -> bytes | None:
    """Pump-REPORTED readings (Harvard PHD ULTRA `status`) recorded with the run, one row per sample tick, with the
    host receipt time and source. None when the run recorded no pump channel. Not an independent flow measurement."""
    path = _st()._exp_dir(eid) / "telemetry_samples.jsonl"
    if not path.is_file():
        return None
    from .adapters.phd_ultra import CH_ELAPSED, CH_RATE, CH_RECEIVED, CH_STATE, CH_VOLUME
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["t_s", "frame_wall_unix_s", "host_receipt_unix_s", "pump_reported_water_rate_ul_min", "pump_reported_volume_ul",
                "pump_state_code", "pump_state", "pump_elapsed_s", "quality", "source"])
    names = {0: "idle", 1: "infusing", 2: "withdrawing", 3: "stalled"}
    n = 0
    for f in _read_jsonl(path):
        v = f.get("values") or {}
        r = v.get(CH_RATE)
        if not isinstance(r, dict):
            continue
        g = lambda ch: (v.get(ch) or {}).get("value")
        code = g(CH_STATE)
        w.writerow([f.get("t_s", ""), f.get("sampled_wall_unix_s") or "", r.get("received_unix_s") or "", "" if r.get("value") is None else r["value"],
                    "" if g(CH_VOLUME) is None else g(CH_VOLUME), "" if code is None else code,
                    names.get(int(code), "") if code is not None else "", "" if g(CH_ELAPSED) is None else g(CH_ELAPSED),
                    r.get("quality", ""), r.get("source", "")])
        n += 1
    return buf.getvalue().encode("utf-8") if n else None


def _te_log_rows(eid: str | None) -> list[dict]:
    """Control-sensor temperature + setpoint rows recorded with the run (TE Technology log), deduplicated per source reading."""
    if not eid:
        return []
    path = _st()._exp_dir(eid) / "telemetry_samples.jsonl"
    if not path.is_file():
        return []
    from .adapters.te_log import log_events
    return log_events(_read_jsonl(path))


def _te_log_csv(rows: list[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    cols = ["event", "row_id", "t_s", "frame_wall_unix_s", "receipt_unix_s", "source_unix_s", "source_time_text", "control_temperature_c", "setpoint_c", "quality", "source", "note"]
    w.writerow(["event", "source_row_id", "t_s", "frame_wall_unix_s", "backend_receipt_unix_s", "source_log_unix_s", "source_log_timestamp_text",
                "control_sensor_temperature_c", "temperature_setpoint_c", "quality", "source", "note"])
    for r in rows:
        w.writerow(["" if r[c] is None else r[c] for c in cols])
    return buf.getvalue().encode("utf-8")


def package_extras(eid: str) -> dict[str, bytes]:
    """Files added to the experiment evidence archive: run manifest, run record, samples, timeline and notes."""
    exp, ctx = _resolve(eid)
    detail = _detail(exp, ctx)
    tele = _telemetry(exp, ctx)
    steps = _protocol_steps(ctx)
    timeline = _timeline(exp, ctx, steps)
    ann = _annotations(exp.id)
    included, missing = [], []
    out: dict[str, bytes] = {}

    def add(path: str, kind: str, payload: bytes):
        out[path] = payload
        included.append({"path": path, "kind": kind})

    add("run/run.json", "run_record", json.dumps(detail, indent=2, sort_keys=True, default=str).encode())
    add("run/timeline.json", "timeline", json.dumps(timeline, indent=2, default=str).encode())
    run_events = _st().list_run_events(ctx["run_id"]) if ctx else []
    if any(e["kind"] == gauge.READING for e in run_events):
        add("run/gauge_readings.csv", "gauge_readings", gauge.to_csv(run_events))
    add("run/notes.json", "notes_and_flags", json.dumps(ann, indent=2).encode())
    if _tracking(exp.id)["history"]:
        add("run/plan_tracking.json", "plan_tracking", json.dumps(_tracking(exp.id)["history"], indent=2).encode())
    if tele["available"]:
        buf = io.StringIO()
        w = csv.writer(buf)
        w.writerow(["source_timestamp_utc", "t_run_s", "elapsed_s", "rail_temperature_c", "upstream_pressure_bar", "pressure_basis", "kind",
                    "source_mode", "source_revision"])
        for s in tele["samples"]:
            w.writerow([s["source_timestamp_utc"] or "", "" if s["t_run_s"] is None else s["t_run_s"], "" if s["t_s"] is None else s["t_s"],
                        s["rail_temperature_c"], s["upstream_pressure_bar"], tele["pressure_basis"], s["kind"] or "", tele["source_mode"],
                        "" if tele["bound_revision"] is None else tele["bound_revision"]])
        add("run/samples.csv", "run_samples", buf.getvalue().encode("utf-8"))
        if tele.get("source_mode") == "LAB_CONTROLLER":
            add("run/lab_channels.csv", "lab_channel_readings", _lab_channels_csv(tele))
            events = _st().list_run_events(ctx["run_id"])
            start_ms = _parse_ms(ctx.get("started_utc"))
            add("run/timing.csv", "run_timing", run_timing.timing_csv(tele, events, start_ms / 1000 if start_ms else None))
            add("run/timing_summary.json", "run_timing_summary",
                json.dumps(run_timing.timing_summary(tele, events, _evidence(exp.id)), indent=2, default=str).encode())
        add("run/coverage.json", "channel_coverage", json.dumps(_coverage(tele), indent=2).encode())
    else:
        missing.append({"artifact": "run/samples.csv", "reason": tele["reason"]})
    from . import pt_stages
    if pt_stages.settings_of(ctx) is not None:
        add("run/pt_trajectory.csv", "pt_trajectory", pt_stages.trajectory_csv(pt_stages.record(exp.id, full=True)))
        add("run/pt_stages.json", "pt_stages", json.dumps(pt_stages.record(exp.id), indent=2, default=str).encode())
    te_rows = _te_log_rows(exp.id)
    if te_rows:
        add("run/temperature_log.csv", "te_temperature_setpoint_log", _te_log_csv(te_rows))
    pump_csv = _pump_readings_csv(exp.id)
    if pump_csv is not None:
        add("run/pump_readings.csv", "pump_reported_readings", pump_csv)
    ev = _evidence(exp.id)
    if not ev:
        missing.append({"artifact": "evidence/", "reason": "No microscope images or Raman spectra are saved with this record."})
    from . import front_analysis as _fa
    analyses = _st().list_front_analyses(exp.id)
    from . import front_conditions as _fc
    ev_by_id = {e["id"]: e for e in ev}
    run_key = ctx["run_id"] if ctx else exp.id
    conds = {a["id"]: _fc.conditions(_fc.window(a["payload"]["result"], ev_by_id, run_key), tele, _x_of, _fc.run_gas(exp, ctx)) for a in analyses}
    for a in analyses:
        add(f"run/front_propagation/analysis_{a['id']}.json", "front_propagation_analysis", json.dumps(_fa.summary(a) | {"points": a["payload"]["result"]["points"],
            "inputs": a["payload"]["inputs"], "conditions": conds[a["id"]]}, indent=2, default=str).encode())
        add(f"run/front_propagation/analysis_{a['id']}_points.csv", "front_propagation_points", _fa.points_csv(a))
    kf = _st().list_kinetics_fits(exp.id)
    if kf:
        add("run/kinetics_fits.json", "kinetics_fits", json.dumps([{"id": r["id"], "created_utc": r["created_utc"], "actor": r["actor"], **r["payload"]} for r in kf], indent=2, default=str).encode())
    est = _st().list_residence_estimates(exp.id)
    if est:
        add("run/residence_time_estimates.json", "residence_time_estimates",
            json.dumps([{"id": r["id"], "created_utc": r["created_utc"], "actor": r["actor"], **r["payload"]} for r in est], indent=2, default=str).encode())
    from . import figure_runs_api as _fr
    for r in _st().list_figure_specs(exp.id):
        try:
            fig = _fr.render(r["payload"]["spec"])
        except _fr.SpecError as e:                                        # e.g. a run the figure also uses is not on this computer
            fig = {"ok": False}
            missing.append({"artifact": f"run/figures/figure_{r['id']}_data.csv", "reason": str(e)})
        add(f"run/figures/figure_{r['id']}.json", "figure_spec", json.dumps({"id": r["id"], "created_utc": r["created_utc"], "actor": r["actor"], **r["payload"]}, indent=2, default=str).encode())
        if fig.get("ok"):
            add(f"run/figures/figure_{r['id']}_data.csv", "figure_data", _fr.data_csv(fig))
    from . import reactor_map_api as _rm
    rm = _rm.map_record(exp, ctx)
    if rm["locations"] or rm["stage_revision"]:
        add("run/reactor_map.json", "reactor_map", json.dumps(rm, indent=2, default=str).encode())
    from . import analysis_eligibility as _ae
    from . import onset as _on
    elig = _ae.run_eligibility(run_key)
    add("run/analysis_eligibility.json", "analysis_eligibility", json.dumps(elig, indent=2, default=str).encode())
    if ev:
        add("run/onset.json", "onset_result", json.dumps({k: v for k, v in _on.run_onset(run_key).items() if k != "tracks"},
                                                         indent=2, default=str).encode())
    obs_all = [o for e in ev for o in e["observations"]]
    if obs_all:
        add("run/evidence_observations.json", "evidence_observations", json.dumps(obs_all, indent=2, default=str).encode())
    for e in ev:
        included.append({"path": "evidence/" + e["file"], "kind": e["kind"], "synchronization": e["synchronization"],
                         "acquired_utc": e["acquired_utc"], "captured_utc": e["captured_utc"],
                         "evidence_id": e["id"], "origin": e["origin"], "source": e["source"], "imported_utc": e["imported_utc"],
                         "time_basis": e["time_basis"], "alignment": e["alignment"], "original_file": e["original_file"],
                         "sha256": e["sha256"], "processed_results": [r["file"] for r in e["processing"]],
                         "observations": [o["id"] for o in e["observations"]]})
        if e["provenance"] == "missing":
            missing.append({"artifact": "evidence/" + e["file"].rsplit(".", 1)[0] + ".json", "reason": e["provenance_note"]})
    if ctx is None:
        missing.append({"artifact": "protocol_snapshot", "reason": "Legacy record: no protocol snapshot or bound source revision was saved."})
    from . import home_workspace as _hw                                     # what a home workspace needs to take the run in
    add(_hw.RECORD, "stored_record", json.dumps(_hw.record(_st(), exp, ctx), indent=1, sort_keys=True).encode())
    for path, payload in _hw.source_files(_st(), ctx).items():
        add(path, "source_samples", payload)
    tm = detail["summary"]["protocol"]
    setup = detail["summary"]["setup"]
    manifest = {
        "format_version": _hw.PACKAGE_VERSION, "software": _hw.software(), "dependencies": _hw.dependencies(_st(), exp, ctx, _resolve),
        "generated_utc": _now(),
        "run_id": detail["run_id"], "experiment_id": detail["experiment_id"], "title": detail["title"], "legacy_record": detail["legacy"],
        "protocol": ({"id": tm["id"], "name": tm["name"], "version": tm["version"]} if tm else None),
        "source": ({"mode": setup["mode"], "bound_revision": setup["revision"], "pressure_basis": setup["pressure_basis"],
                    "config_hash": setup["config_hash"], "filename": setup["filename"]} if setup else
                   {"mode": detail["header"]["source_mode"], "bound_revision": None, "pressure_basis": "unknown"}),
        "time_basis": tele.get("time_basis"),
        "run_status": detail["header"]["run_status"], "timing": detail["summary"]["timing"],
        "plan_tracking": [{k: h[k] for k in ("plan_revision", "plan_name", "tol_t", "tol_p", "time_basis", "origin_x", "origin_kind", "created_utc", "stopped_utc", "actor")}
                          for h in _tracking(exp.id)["history"]],
        "monitoring_annotations": [{"id": a["id"], **a["monitor"]} for a in ann if a.get("monitor")],
        "front_propagation_analyses": [_fa.summary(a) | {"conditions": conds[a["id"]]} for a in analyses],
        "evidence_observations": [{k: o[k] for k in ("id", "evidence_id", "kind", "status", "created_utc", "actor")} for o in obs_all],
        "analysis_eligibility": [{k: i[k] for k in ("analysis", "status", "eligible", "codes", "reasons")} for i in elig["analyses"]],
        "eligibility_rule": elig["rule_version"],
        "review_summary": detail["summary"]["review_summary"], "needs_review": detail["review"]["needs_review"],
        "included_artifacts": included, "missing_artifacts": missing,
        "hardware_commands_issued": False,
        "note": "Read-only package of stored records. Opening or downloading it never commands an instrument.",
    }
    out["run/MH100_RUN_PACKAGE_MANIFEST.json"] = json.dumps(manifest, indent=2, sort_keys=True, default=str).encode()
    return out


@router.get("/runs/{key}/package")
async def download_package(key: str):
    exp, ctx = _resolve(key)
    if exp is None:
        return _not_found(key)
    if exp.status == "running" or (_bus is not None and _bus.recording and _bus.experiment_id == exp.id):
        return _err("still_recording", "Finish the run (stop recording) before downloading its package.", 409)
    try:
        stream = _st().export_complete_archive(exp.id, extra=package_extras(exp.id))
    except (OSError, RuntimeError, ValueError):
        logger.exception("run package for %s failed", exp.id)
        return _err("package_incomplete", "Package incomplete; verify data and storage.", 503)

    def iter_bytes():
        try:
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    return
                yield chunk
        finally:
            stream.close()

    name = ctx["run_id"] if ctx else exp.id
    return StreamingResponse(iter_bytes(), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="MH100_run_{name}_package.zip"'})
