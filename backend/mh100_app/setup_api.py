"""Instrument Setup API: inspect a CSV, test a draft source, save/activate a configuration revision, serve normalized samples.

MONITORING ONLY. Nothing here writes a command or setpoint to hardware; "test" never changes the active
configuration; "save" is validate -> store revision -> activate in one transaction.
"""
from __future__ import annotations

import logging
import time
from typing import TYPE_CHECKING

from fastapi import APIRouter, Body, Query
from fastapi.responses import JSONResponse

from . import source_config as sc
from .adapters.controller_feed import FEED_CHANNELS
from .lab_bridge import bridge_folder, instrument_descriptions, read_route, request_desktop, route_folder
from .models import Mode
from .telemetry import ActiveSource

if TYPE_CHECKING:
    from .storage import Storage
    from .telemetry import TelemetryBus

logger = logging.getLogger("mh100.setup")
router = APIRouter()

_bus: "TelemetryBus | None" = None
_storage: "Storage | None" = None


def configure(bus: "TelemetryBus", storage: "Storage") -> None:
    """Bind the router and restore the active revision (so a restart or reload keeps the same source)."""
    global _bus, _storage
    _bus, _storage = bus, storage
    bus.source_config = None
    try:
        active = storage.get_active_source_config()
    except Exception:
        logger.exception("could not read the active source configuration")
        active = None
    # Bridged to the desktop controller: it is the source unless the operator imported a file.
    if bridge_folder() and bus.mode == Mode.LIVE and (not active or active["config"]["mode"] == "SIMULATION"):
        try:
            cfg = sc.lab_controller_config(sc.SourceDraft(mode="LAB_CONTROLLER"))
            active = storage.save_source_config(cfg, sc.content_hash(cfg), None, None, None)
        except Exception:
            logger.exception("could not activate the Lab Controller source")
    if active:
        bus.source_config = _active_source(active)


def _active_source(row: dict) -> ActiveSource:
    return ActiveSource(revision=row["revision"], mode=row["config"]["mode"],
                        pressure_basis=row["config"].get("pressure_basis", "unknown"))


def _summary(row: dict | None) -> dict | None:
    if not row:
        return None
    return {"revision": row["revision"], "created_utc": row["created_utc"], "activated_utc": row.get("activated_utc"),
            "mode": row["mode"], "n_samples": row["n_samples"], "config": row["config"]}


async def _simulation_preview(n: int = 8) -> list[dict]:
    """A short preview from a PRIVATE generator instance: never touches the running bus or the active source."""
    from .adapters.simulation import Scenario, SimSensors
    sim = SimSensors(Scenario(seed=0))
    await sim.connect()
    out = []
    for i in range(n):
        t = i * 0.5
        frame = {"t_s": t, "sampled_wall_unix_s": None,
                 "values": {k: v.model_dump(mode="json") for k, v in (await sim.read(t)).items()}}
        s = sc.normalize_sim_frame(frame, 0)
        if s:
            s["config_revision"] = None
            out.append(s)
    return out


async def _evaluate(draft: sc.SourceDraft) -> tuple[sc.ValidationResult, list[dict] | None]:
    """Shared by test and save. Returns (validation result, samples to persist or None)."""
    if draft.mode == "SIMULATION":
        if _bus is None or _bus.mode != Mode.SIMULATION:
            return sc.ValidationResult(False, [sc._issue("error", "simulation_unavailable",
                                                         "The Simulation source needs the app running in SIMULATION mode.")],
                                       [], {}, [], None), None
        preview = await _simulation_preview()
        cfg = sc.simulation_config(draft)
        summary = {"n_rows": None, "n_valid": len(preview), "n_invalid_rows": 0, "n_missing_values": 0,
                   "first_source_timestamp_utc": None, "last_source_timestamp_utc": None,
                   "first_elapsed_s": preview[0]["elapsed_s"] if preview else None,
                   "last_elapsed_s": preview[-1]["elapsed_s"] if preview else None, "streaming": True}
        return sc.ValidationResult(True, [], preview, summary, [], cfg), None
    if draft.mode == "LAB_CONTROLLER":
        if _bus is None or _bus.mode != Mode.LIVE or not bridge_folder():
            return sc.ValidationResult(False, [sc._issue("error", "controller_unavailable",
                                                         "The Lab Controller source needs the app started by Lab Controller.")],
                                       [], {}, [], None), None
        return sc.ValidationResult(True, [], [], {"streaming": True}, [], sc.lab_controller_config(draft)), None
    if draft.csv is None:
        return sc.ValidationResult(False, [sc._issue("error", "no_file", "No CSV file has been chosen.")], [], {}, [], None), None
    res = sc.validate_csv(draft)
    return res, (res.samples if res.ok else None)


@router.post("/api/setup/inspect")
async def inspect(req: sc.InspectRequest):
    return sc.inspect_csv(req.filename, req.content)


@router.post("/api/setup/test")
async def test_source(draft: sc.SourceDraft):
    res, _ = await _evaluate(draft)
    return res.as_dict()


@router.post("/api/setup/config")
async def save_config(draft: sc.SourceDraft):
    """Validate, store a new immutable revision and activate it atomically."""
    assert _storage is not None and _bus is not None
    # Repeat submission of the same draft (same key) -> the revision it already created, never a second one.
    if draft.idempotency_key:
        prior = _storage.find_source_config_by_key(draft.idempotency_key)
        if prior:
            active = _storage.get_active_source_config()
            return {"saved": True, "created": False, "duplicate_of": "idempotency_key",
                    "revision": prior["revision"], "active": _summary(active)}
    res, samples = await _evaluate(draft)
    if not res.ok or res.config is None:
        return JSONResponse({"saved": False, "ok": False, "issues": res.issues, "summary": res.summary}, status_code=422)
    chash = sc.content_hash(res.config)
    active = _storage.get_active_source_config()
    if active:
        prev = sc.content_hash(active["config"])
        if prev == chash:      # identical to what is already active: no new revision
            return {"saved": True, "created": False, "duplicate_of": "active_configuration",
                    "revision": active["revision"], "active": _summary(active)}
    try:
        row = _storage.save_source_config(res.config, chash, draft.idempotency_key, samples,
                                          draft.csv.content if draft.mode == "CSV_IMPORT" and draft.csv else None)
    except Exception:
        logger.exception("saving the source configuration failed; previous revision stays active")
        return JSONResponse({"saved": False, "ok": False,
                             "issues": [sc._issue("error", "save_failed", "Saving failed. The previous configuration is still active.")]},
                            status_code=500)
    _bus.source_config = _active_source(row)         # atomic replace: later frames carry the new revision
    return {"saved": True, "created": True, "revision": row["revision"], "active": _summary(row)}


@router.get("/api/lab/instruments")
async def lab_instruments():
    """The desktop controller's own description of each instrument it holds (identity, port, state, text settings)."""
    folder = bridge_folder()
    return {"bridged": bool(folder), "instruments": instrument_descriptions(folder) if folder else {}}


def _series(frames: list[tuple[float, dict]], channels: list[str], max_points: int, times: tuple[str, ...] = ()) -> dict:
    """Chart points for the monitor pages. A reading that is not OK is a gap, and a gap survives thinning.

    times: channels whose collection time (when the instrument was read, not when the frame was taken) each point
    carries in "c", for a cursor that says when each reading was sampled. Only valid readings have one."""
    latest, last_valid = {}, {}
    rows = []
    for wall, values in frames:
        row = {}
        for ch in channels:
            s = values.get(ch) or {}
            ok = s.get("quality") == "ok" and s.get("value") is not None
            row[ch] = s.get("value") if ok else None
            collected = s.get("source_unix_s", s.get("collected_unix_s"))
            if ch in times:
                row[f"@{ch}"] = collected if ok else None
            latest[ch] = {"value": s.get("value"), "quality": s.get("quality", "missing"), "collected_unix_s": collected}
            if ok:
                last_valid[ch] = {"value": s.get("value"), "collected_unix_s": collected}
        rows.append((wall, row))
    size = max(1, -(-len(rows) // max_points))
    points = []
    for start in range(0, len(rows), size):
        bucket = rows[start:start + size]
        v = {ch: None if any(r[ch] is None for _, r in bucket) else bucket[-1][1][ch] for ch in channels}
        point = {"t": bucket[-1][0], "v": v}
        if times:
            point["c"] = {ch: bucket[-1][1].get(f"@{ch}") if v.get(ch) is not None else None for ch in times}
        points.append(point)
    return {"points": points, "latest": latest, "last_valid": last_valid}


@router.get("/api/lab/history")
async def lab_history(seconds: float = Query(900, gt=0, le=18000), run: str | None = None,
                      max_points: int = Query(600, ge=50, le=2000), times: str | None = None):
    """The Lab Controller channels over the last `seconds`, or over one saved run."""
    assert _bus is not None
    channels = [ch for ids in FEED_CHANNELS.values() for ch in ids]
    now = time.time()
    recorded = None
    if run:
        from . import portal_api, run_control
        exp, ctx = portal_api._resolve(run)
        if ctx is not None:
            # What recorded this run, as captured when it was created: never the instruments connected now.
            snap = ctx.get("source_snapshot") or {}
            recorded = {"run_id": ctx["run_id"], "source_mode": ctx.get("source_mode"),
                        "source_label": run_control.SOURCE_LABELS.get(ctx.get("source_mode"), ctx.get("source_mode")),
                        "captured_utc": ctx.get("created_utc"),
                        "instruments": {name: {k: v for k, v in (info or {}).items() if k not in ("connected", "stale", "last_update_unix_s")}
                                        for name, info in (snap.get("instruments") or {}).items() if info} if snap.get("instruments") else None}
        saved = portal_api._telemetry(exp, ctx) if exp is not None else {"samples": []}
        start = portal_api._parse_ms((ctx or {}).get("started_utc")) or 0
        frames = [(start / 1000 + (s.get("t_run_s") or 0), {
            ch: {**v, "collected_unix_s": (portal_api._parse_ms(v.get("collected_utc")) or 0) / 1000 or None}
            for ch, v in s.get("channels", {}).items()}) for s in saved["samples"]]
        now = frames[-1][0] if frames else now
    else:
        frames = [(f["sampled_wall_unix_s"], f["values"]) for f in _bus.ring.all()
                  if f.get("sampled_wall_unix_s", 0) >= now - seconds]
    return {"now": now, "run": run, **({"recorded": recorded} if run else {}), **_series(frames, channels, max_points, tuple(c for c in (times or "").split(",") if c in channels))}


@router.get("/api/lab/timing")
async def lab_timing(seconds: float = Query(300, gt=0, le=18000), run: str | None = None):
    """How often each Lab Controller channel was updated, how late its readings reached this app, and how well their
    times are known: over the last `seconds` live, or over one saved run. Each reading is counted once."""
    assert _bus is not None
    from . import run_timing
    channels = [ch for ids in FEED_CHANNELS.values() for ch in ids]
    if run:
        from . import portal_api
        exp, ctx = portal_api._resolve(run)
        if exp is None or ctx is None or ctx.get("source_mode") != "LAB_CONTROLLER":
            return JSONResponse({"error": "not a Lab Controller run"}, status_code=404)
        tele = portal_api._telemetry(exp, ctx)
        events = portal_api._st().list_run_events(ctx["run_id"])
        summary = run_timing.timing_summary(tele, events, portal_api._evidence(exp.id))
    else:
        now = time.time()
        tele = {"samples": [{"t_run_s": f.get("sampled_wall_unix_s"), "channels": {
            ch: {"value": s.get("value"), "quality": s.get("quality"), **run_timing.reading_times(s, 0.0)}
            for ch in channels if (s := (f.get("values") or {}).get(ch)) is not None}}
            for f in _bus.ring.all() if f.get("sampled_wall_unix_s", 0) >= now - seconds]}
        summary = run_timing.timing_summary(tele, [], None)
        summary["clock"]["note"] = None
    return {"run": run, "seconds": None if run else seconds, "channels": summary["channels"], "clock": summary["clock"],
            "uncertainty_note": summary["uncertainty_note"], "labspec": summary["labspec"] if run else None}


@router.get("/api/lab/ui")
async def lab_route():
    folder = route_folder()
    return read_route(folder) if folder else {}


@router.post("/api/lab/ui")
async def lab_request(body: dict = Body(...)):
    """Window navigation only (which page to show); nothing here reaches an instrument."""
    folder = route_folder()
    page, path = str(body.get("page") or ""), str(body.get("path") or "")
    if not folder or page not in ("route", "master", "temperature", "pump", "flow", "purge", "interlock"):
        return JSONResponse({"error": "not available"}, status_code=404)
    request_desktop(folder, page, path[:200])
    return {"ok": True}


@router.get("/api/setup/active")
async def get_active():
    assert _storage is not None
    return {"active": _summary(_storage.get_active_source_config())}


@router.get("/api/setup/revisions")
async def list_revisions():
    assert _storage is not None
    return {"revisions": [{"revision": r["revision"], "created_utc": r["created_utc"], "mode": r["mode"],
                           "n_samples": r["n_samples"]} for r in _storage.list_source_configs()]}


@router.get("/api/setup/samples")
async def get_samples(limit: int = Query(600, ge=1, le=100000)):
    """Normalized samples of the ACTIVE configuration only (never mixes sources or revisions)."""
    assert _storage is not None and _bus is not None
    active = _storage.get_active_source_config()
    if not active:
        return {"active_revision": None, "source_mode": None, "complete": False, "samples": []}
    rev, mode = active["revision"], active["config"]["mode"]
    if mode == "CSV_IMPORT":
        rows = _storage.load_source_samples(rev)
        for r in rows:
            r["config_revision"] = rev
        return {"active_revision": rev, "source_mode": mode, "complete": True, "total": len(rows), "samples": rows[-limit:]}
    frames = [f for f in _bus.ring.all() if f.get("config_revision") == rev and f.get("normalized")]
    return {"active_revision": rev, "source_mode": mode, "complete": False, "server_unix_s": time.time(),
            "samples": [f["normalized"] for f in frames[-limit:]]}
