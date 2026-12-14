"""Run Control (Step 2): one lab run ties together a protocol run, an experiment record and the Instrument Setup
revision the run is bound to.

Canonical run ID = the protocol run id (``protocol_runs.id``). The experiment record keeps its own id and is linked
through ``run_contexts.experiment_id`` (and the existing ``protocol_runs.experiment_id``); both are exposed next to the run id.

SCOPE: simulation and imported-data review only. Nothing here writes a command or setpoint to any instrument, and every
mutating action re-checks on the server that the application is in SIMULATION mode. "Pause" pauses the run WORKFLOW only:
the telemetry connection, the source stream and any recording are unaffected. Three clocks stay separate: the protocol
step times (monotonic, from the protocol runner), the run elapsed time (server wall clock, here) and the P-T plan clock
(client side, P-T Trajectory page).

Lifecycle (enforced here): not_started -> running <-> paused -> ended; any non-terminal run becomes ``interrupted`` (read-only)
after a server restart, because live protocol objects never survive a restart (see protocol_api).
"""
from __future__ import annotations

import json
import logging
import threading
import time
import uuid
from datetime import datetime, timezone
from typing import TYPE_CHECKING, Any

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from mh100.protocols import definitions as defs
from mh100.protocols import runner as rn

from .run_names import serial_of
from . import protocol_api
from . import source_config as sc
from . import pt_stages
from . import run_timing
from .lab_bridge import bridge_folder, instrument_descriptions
from .models import ExperimentCreate, Mode

if TYPE_CHECKING:
    from .storage import Storage
    from .telemetry import TelemetryBus

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/lab-runs")

_storage: "Storage | None" = None
_bus: "TelemetryBus | None" = None
_lock = threading.RLock()

NOT_STARTED, RUNNING, PAUSED, ENDED, INTERRUPTED = "not_started", "running", "paused", "ended", "interrupted"
LIVE_STATES = (RUNNING, PAUSED)
OPEN_STATES = (NOT_STARTED, RUNNING, PAUSED)
ALLOWED_MODES = (Mode.SIMULATION,)
SOURCE_LABELS = {"SIMULATION": "Simulation", "CSV_IMPORT": "Imported data (review session)",
                 "LAB_CONTROLLER": "Lab Controller"}

# Operator-confirmed items; the automatic items are evaluated from server state on every read.
MANUAL_ITEMS = {
    "calibration_reviewed": "Calibration references reviewed (or recorded as unknown)",
    "configuration_reviewed": "Gas, liquid and capillary / stage configuration reviewed",
    "scope_acknowledged": "Monitoring only: this run never commands the instrument",
}


def configure(bus: "TelemetryBus", storage: "Storage"):
    """Bind the router. Runs left open by a previous process become ``interrupted`` (read-only), once."""
    global _bus, _storage
    _bus, _storage = bus, storage
    bus.frame_hook = on_frame
    _alarm_state.clear()
    for ctx in storage.list_run_contexts():
        if ctx["status"] in OPEN_STATES:
            storage.update_run_context(ctx["run_id"], status=INTERRUPTED, ended_utc=_now())
            storage.add_run_event(_event(ctx["run_id"], "interrupted",
                                         {"reason": "server restarted; live run objects do not survive a restart. "
                                                    "Start a new run to continue.", "previous_status": ctx["status"]},
                                         dedupe_key="interrupted"))
            if ctx.get("experiment_id"):
                exp = storage.get_experiment(ctx["experiment_id"])
                if exp is not None and exp.status in ("running", "recording"):
                    storage.update_experiment(ctx["experiment_id"], status="stopped")


_alarm_state: dict[str, float] = {}


def on_frame(eid: str, frame: dict) -> None:
    """After each recorded frame: TE alarm changes, then purge controller events and feed gaps (run_timing)."""
    try:
        watch_alarms(eid, frame)
    except Exception:
        logger.exception("alarm watcher failed")
    ctx = next((c for c in _st().list_run_contexts() if c.get("experiment_id") == eid and c["status"] in LIVE_STATES), None)
    if ctx is not None:
        run_timing.on_frame(eid, frame, ctx["run_id"], _st().add_run_event)
        pt_stages.on_frame(ctx["run_id"], frame, _st().add_run_event)


def watch_alarms(eid: str, frame: dict) -> None:
    """While a run records, a change in the TE controller's alarm count becomes a persisted run event ("alarm" when alarms
    appear or grow, "alarm_cleared" when they clear), with the controller's own alarm text when the bridge reports it."""
    s = (frame.get("values") or {}).get("te_alarm_count") or {}
    if s.get("quality") != "ok" or s.get("value") is None:
        return
    n = float(s["value"])
    before = _alarm_state.get(eid)
    _alarm_state[eid] = n
    if before == n or (before is None and n == 0):
        return
    ctx = next((c for c in _st().list_run_contexts() if c.get("experiment_id") == eid), None)
    if ctx is None:
        return
    folder = bridge_folder()
    text = ((instrument_descriptions(folder).get("temperature") or {}).get("details") or {}).get("Alarms") if folder else None
    kind = "alarm_cleared" if n == 0 else "alarm"
    _st().add_run_event(_event(ctx["run_id"], kind, {
        "count": int(n), "previous_count": int(before) if before is not None else None,
        "alarms": text if text and text != "none" else None, "source": "TE controller",
        "sample_unix_s": frame.get("sampled_wall_unix_s")}))


def _st() -> "Storage":
    assert _storage is not None, "run_control.configure() was not called"
    return _storage


def _b() -> "TelemetryBus":
    assert _bus is not None, "run_control.configure() was not called"
    return _bus


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _event(run_id: str, kind: str, detail: dict | None = None, *, step_index: int | None = None,
           dedupe_key: str | None = None) -> dict:
    return {"run_id": run_id, "ts_utc": _now(), "kind": kind, "step_index": step_index,
            "detail": detail or {}, "dedupe_key": dedupe_key}


def _err(code: str, message: str, status: int = 409, **extra) -> JSONResponse:
    return JSONResponse({"error": message, "code": code, **extra}, status_code=status)


def _parse(ts: str | None) -> datetime | None:
    return datetime.fromisoformat(ts) if ts else None


# ---------------------------------------------------------------------------
# State assembly
# ---------------------------------------------------------------------------

def _elapsed_s(ctx: dict) -> float | None:
    started = _parse(ctx.get("started_utc"))
    if started is None:
        return None
    end = _parse(ctx.get("ended_utc")) or datetime.now(timezone.utc)
    paused_total = float(ctx.get("paused_total_s") or 0)
    if ctx["status"] == PAUSED and ctx.get("paused_utc"):
        paused_total += (datetime.now(timezone.utc) - _parse(ctx["paused_utc"])).total_seconds()
    return max(0.0, (end - started).total_seconds() - paused_total)


def _source_block(ctx: dict) -> dict:
    snap = ctx["source_snapshot"]
    active = _st().get_active_source_config()
    active_rev = active["revision"] if active else None
    cfg = snap["config"]
    return {
        "bound_revision": ctx["source_revision"], "mode": ctx["source_mode"],
        "filename": (cfg.get("source") or {}).get("filename"),
        "pressure_basis": cfg.get("pressure_basis"),
        "timestamp_basis": cfg.get("timestamp_basis"),
        "calibration": cfg.get("calibration", {}),
        "channel_mapping": cfg.get("channel_mapping"),
        "n_samples": snap.get("n_samples"),
        "config_hash": snap.get("config_hash"),
        "active_revision": active_rev,
        "mismatch": active_rev != ctx["source_revision"],
        "label": SOURCE_LABELS.get(ctx["source_mode"], ctx["source_mode"]),
    }


def _mode_allowed() -> bool:
    """Run records only read. LIVE is allowed when the readings come through the desktop controller's feeds."""
    return _b().mode in ALLOWED_MODES or (_b().mode == Mode.LIVE and bool(bridge_folder()))


def _checklist(ctx: dict, src: dict) -> list[dict]:
    mode_ok = _mode_allowed()
    conf = ctx["checklist"]
    items: list[dict] = [
        {"id": "protocol", "label": "Protocol template and steps are saved with this run", "auto": True, "ok": True},
        {"id": "source", "auto": True, "ok": not src["mismatch"] and src["active_revision"] is not None,
         "label": f"Saved source revision {ctx['source_revision']} is the active source",
         "reason": None if not src["mismatch"] else
         (f"Instrument Setup now has revision {src['active_revision']} active" if src["active_revision"] is not None
          else "No source is active")},
        {"id": "mode", "label": "Application only reads; no instrument commands", "auto": True, "ok": mode_ok,
         "reason": None if mode_ok else f"Application mode is {_b().mode.value}; run actions are disabled"},
    ]
    for key, label in MANUAL_ITEMS.items():
        c = conf.get(key) or {}
        items.append({"id": key, "label": label, "auto": False, "ok": bool(c.get("confirmed")),
                      "confirmed_utc": c.get("confirmed_utc")})
    return items


def _actions(ctx: dict, checklist: list[dict], src: dict) -> dict:
    s = ctx["status"]
    mode_ok = _mode_allowed()
    all_ok = all(i["ok"] for i in checklist)
    other = [c for c in _st().list_run_contexts() if c["run_id"] != ctx["run_id"] and c["status"] in LIVE_STATES]
    reasons: dict[str, str | None] = {}
    can_start = s == NOT_STARTED and all_ok and mode_ok and not other
    reasons["start"] = None if can_start else (
        "Only a run that has not started can start" if s != NOT_STARTED else
        "Complete the checklist first" if not all_ok else
        "Application mode does not allow run actions" if not mode_ok else
        f"Run {other[0]['run_id']} is already active" if other else None)
    can_pause = s == RUNNING and mode_ok
    can_resume = s == PAUSED and mode_ok and not src["mismatch"]
    return {
        "confirm_checklist": s == NOT_STARTED,
        "start": can_start, "pause": can_pause, "resume": can_resume,
        "finish": s in LIVE_STATES and mode_ok,
        "step_actions": s == RUNNING and mode_ok,
        "notes": s in LIVE_STATES and mode_ok,
        "reasons": reasons,
    }


def build_state(ctx: dict) -> dict:
    from . import gauge
    b = _b()
    events = _st().list_run_events(ctx["run_id"])
    src = _source_block(ctx)
    checklist = _checklist(ctx, src)
    proto = protocol_api._run_state(ctx["run_id"])
    eid = ctx.get("experiment_id")
    recording = bool(b.recording and eid and b.experiment_id == eid)
    return {
        "run_id": ctx["run_id"], "experiment_id": eid, "name": ctx["name"], "meta": ctx["meta"],
        "serial": serial_of(ctx), "status": ctx["status"],
        "created_utc": ctx["created_utc"], "started_utc": ctx.get("started_utc"), "ended_utc": ctx.get("ended_utc"),
        "elapsed_s": _elapsed_s(ctx),
        "template": ctx["template_snapshot"]["template"], "template_params": ctx["template_snapshot"].get("params", {}),
        "protocol": proto, "current_index": (proto or {}).get("current_index"),
        "source": src, "checklist": checklist, "actions": _actions(ctx, checklist, src),
        "recording": {"active": recording, "fault": b.recording_fault if recording else None,
                      "foreign_samples_skipped": b.foreign_samples_skipped if recording else 0},
        "app_mode": b.mode.value,
        "scope": {"allowed_modes": [m.value for m in ALLOWED_MODES], "hardware_commands": False,
                  "note": "Records and reviews data; sends no instrument commands. Pause pauses the run workflow; "
                          "connection and sample availability are separate."},
        # protocol E only: the measured check of the current stage, while the run records
        "stage_check": pt_stages.live_check(ctx["run_id"]) if ctx["status"] in LIVE_STATES else None,
        "events": events,
        "gauge": gauge.state(ctx, events),                     # readings typed in from a pressure gauge, and when one is due
        "read_only": ctx["status"] in (ENDED, INTERRUPTED),
        "review_summary": _review_summary(ctx["source_revision"]) if ctx["source_mode"] == "CSV_IMPORT" and ctx.get("started_utc") else None,
    }


def _review_summary(revision: int) -> dict | None:
    """What an imported-data review session looked at. An imported run records no new samples, so the evidence is the
    immutable saved revision itself plus this summary of it (original timestamps, never delivery times)."""
    if _storage is None:
        return None
    rows = _storage.load_source_samples(revision)
    if not rows:
        return {"source_revision": revision, "n_samples": 0}
    temps = [r["rail_temperature_c"] for r in rows if r.get("rail_temperature_c") is not None]
    press = [r["upstream_pressure_bar"] for r in rows if r.get("upstream_pressure_bar") is not None]
    stamps = [r["source_timestamp_utc"] for r in rows if r.get("source_timestamp_utc")]
    return {"source_revision": revision, "n_samples": len(rows),
            "first_source_timestamp_utc": stamps[0] if stamps else None, "last_source_timestamp_utc": stamps[-1] if stamps else None,
            "first_elapsed_s": rows[0].get("elapsed_s"), "last_elapsed_s": rows[-1].get("elapsed_s"),
            "rail_temperature_c": {"min": min(temps), "max": max(temps)} if temps else None,
            "upstream_pressure_bar": {"min": min(press), "max": max(press)} if press else None,
            "records_new_samples": False}


def summary_for(run_id: str) -> dict | None:
    """Small metadata block for exports (protocol export JSON/CSV/summary)."""
    if _storage is None:
        return None
    ctx = _storage.get_run_context(run_id)
    if ctx is None:
        return None
    cfg = ctx["source_snapshot"]["config"]
    return {"run_id": ctx["run_id"], "experiment_id": ctx.get("experiment_id"), "name": ctx["name"], "status": ctx["status"],
            "source_revision": ctx["source_revision"], "source_mode": ctx["source_mode"],
            "source_filename": (cfg.get("source") or {}).get("filename"), "pressure_basis": cfg.get("pressure_basis"),
            "started_utc": ctx.get("started_utc"), "ended_utc": ctx.get("ended_utc"),
            "review_summary": _review_summary(ctx["source_revision"]) if ctx["source_mode"] == "CSV_IMPORT" and ctx.get("started_utc") else None}


# ---------------------------------------------------------------------------
# Guards shared by the mutating endpoints
# ---------------------------------------------------------------------------

def _load(run_id: str):
    ctx = _st().get_run_context(run_id)
    if ctx is None:
        return None, _err("run_not_found", f"run {run_id} not found", 404)
    return ctx, None


def _mode_guard() -> JSONResponse | None:
    if not _mode_allowed():
        return _err("hardware_mode_not_supported",
                    f"Run actions are available only in SIMULATION mode (application is in {_b().mode.value}). "
                    "This workflow never commands an instrument.", 403)
    return None


def _live_run(run_id: str) -> rn.ProtocolRun | None:
    return protocol_api._runs.get(run_id)


def _ok(ctx_id: str, duplicate: bool = False) -> dict:
    return {"run": build_state(_st().get_run_context(ctx_id)), "duplicate": duplicate}


def _persist_protocol(run: rn.ProtocolRun, ctx: dict):
    protocol_api._persist(run, ctx["template_snapshot"].get("params", {}))


# ---------------------------------------------------------------------------
# Endpoints
# ---------------------------------------------------------------------------

@router.get("")
async def list_lab_runs():
    ctxs_all = _st().list_run_contexts()
    return {"runs": [{"run_id": c["run_id"], "serial": serial_of(c, ctxs_all), "name": c["name"], "status": c["status"], "experiment_id": c.get("experiment_id"),
                      "source_revision": c["source_revision"], "source_mode": c["source_mode"], "created_utc": c["created_utc"]}
                     for c in ctxs_all]}


@router.get("/active")
async def active_lab_run():
    """The most recent run that is not finished (the run context Overview and P-T Trajectory follow), else null."""
    for c in _st().list_run_contexts():
        if c["status"] in OPEN_STATES:
            return {"run": build_state(c)}
    return {"run": None}


@router.get("/{run_id}")
async def get_lab_run(run_id: str):
    ctx, err = _load(run_id)
    if err:
        return err
    return {"run": build_state(ctx)}


@router.post("")
async def create_lab_run(body: dict = Body(...)):
    guard = _mode_guard()
    if guard:
        return guard
    name = str(body.get("name") or "").strip()
    if not name:
        return _err("name_required", "Run name is required", 422)
    template_id = body.get("template_id")
    if not template_id:
        return _err("template_required", "template_id is required", 422)
    key = body.get("idempotency_key") or None
    meta = {"gas": str(body.get("gas") or "").strip(), "liquid": str(body.get("liquid") or "").strip(),
            "capillary": body.get("capillary") if isinstance(body.get("capillary"), dict) else {},
            "operator": str(body.get("operator") or "").strip()}
    wl = body.get("water_length_mm")
    if wl not in (None, ""):
        try:
            wl = float(wl)
        except (TypeError, ValueError):
            wl = -1.0
        if not 0 < wl <= 5000:
            return _err("water_length_invalid", "The water-filled length must be a number of mm between 0 and 5000.", 422)
        meta["water_length_mm"] = wl            # with the inner diameter, gives the water volume and wetted wall area
    reg_id = str(meta["capillary"].get("registry_id") or "").strip()
    if reg_id:                                   # a registered capillary: record its coating as it is today
        from .capillaries import snapshot
        snap = snapshot(reg_id)
        if snap is None:
            return _err("capillary_unknown", f"No registered capillary called {reg_id}. Register it first.", 422)
        meta["capillary"] = snap
    params = {k: v for k, v in (body.get("params") or {}).items() if k != "gas"}
    # Guest gas: picks the equilibrium curve the template targets use. Unknown gases are refused; a run that names
    # no gas keeps the old CH4 behaviour and says so.
    from mh100.calculations.equilibrium import gas_key
    if meta["gas"]:
        gk = gas_key(meta["gas"])
        if gk is None:
            return _err("gas_unknown", f"No hydrate equilibrium curve for gas {meta['gas']!r}. Choose CO2 or CH4.", 422)
    else:
        gk = "CH4"
        meta["gas_assumed"] = True
    meta["gas_key"] = gk
    # Study plan: the run joins one group and keeps the plan as it is now (with its revision). Optional: a run without
    # one is exploratory, recorded the same way but never used in a quantitative comparison.
    study = body.get("study") if isinstance(body.get("study"), dict) else None
    if study and study.get("id"):
        from .studies import snapshot as study_snapshot
        snap, why = study_snapshot(str(study["id"]), str(study.get("group") or ""))
        if snap is None:
            return _err("study_invalid", why, 422)
        meta["study"] = snap
    # Stage revision: the exact Rev B file set this run used, frozen into the run record at creation.
    want_stage = body.get("stage_revision") or None
    if meta["capillary"].get("kind") == "stage" and not want_stage:
        return _err("stage_revision_required", "A stage run must record the stage revision it uses.", 422)
    if want_stage:
        from .stage_api import current_revision
        rev = current_revision()
        if want_stage != rev["id"]:
            return _err("stage_revision_changed", f"The stage files are now revision {rev['id']}, not {want_stage}. Review and retry.", 409)
        meta["stage_revision"] = {**rev, "captured_utc": _now()}
    with _lock:
        if key:
            prior = _st().get_run_context_by_key(key)
            if prior:
                return _ok(prior["run_id"], duplicate=True)
        active = _st().get_active_source_config()
        if active is None:
            return _err("source_missing", "No saved source is active. Save a source in Instrument Setup first.", 409)
        if active["config"]["mode"] == "SIMULATION" and _b().mode != Mode.SIMULATION:
            return _err("source_invalid", "The active simulation source is not usable in this application mode.", 409)
        try:
            template = defs.build(template_id, gas=gk, **params)
        except (ValueError, TypeError) as e:
            return _err("template_invalid", str(e), 422)

        run_id = str(uuid.uuid4())[:8]
        created = _now()
        from .run_names import next_for
        meta["serial"] = next_for(_st().list_run_contexts(), created)       # MH100-YYYYMMDD-HHMMSSZ-NNNN, fixed from now on
        run = rn.ProtocolRun(template, run_id=run_id)
        snap_state = run.to_dict()
        template_snapshot = {"template": snap_state["template"], "params": params, "gas": gk, "steps": snap_state["steps"]}
        cfg = active["config"]
        instruments = instrument_descriptions(bridge_folder()) if active["mode"] == "LAB_CONTROLLER" else None
        source_snapshot = {**({"instruments": instruments} if instruments is not None else {}),
                           "revision": active["revision"], "created_utc": active["created_utc"],
                           "activated_utc": active.get("activated_utc"), "config": cfg,
                           "n_samples": active.get("n_samples"), "config_hash": sc.content_hash(cfg)}
        checklist = {k: {"confirmed": False, "confirmed_utc": None} for k in MANUAL_ITEMS}
        exp = _st().create_experiment(ExperimentCreate(
            title=name, operator=meta["operator"], notes=f"Run {meta['serial']} ({run_id})",
            sample={"gas": meta["gas"], "liquid": meta["liquid"]},
            conditions={"run_id": run_id, "run_serial": meta["serial"], "protocol": template.id, "protocol_version": template.version,
                        **({"study_id": meta["study"]["id"], "study_group": meta["study"]["group"],
                            "study_revision": meta["study"]["revision"]} if meta.get("study") else {}),
                        "capillary": meta["capillary"], **({"stage_revision": meta["stage_revision"]["id"]} if meta.get("stage_revision") else {}), **params},
            data_sources={"run_id": run_id, "source_mode": active["mode"], "source_revision": active["revision"],
                          "source_filename": (cfg.get("source") or {}).get("filename"),
                          "pressure_basis": cfg.get("pressure_basis")}), _b().mode)
        run.experiment_id = exp.id
        ctx = {"run_id": run_id, "experiment_id": exp.id, "name": name, "meta": meta, "template_snapshot": template_snapshot,
               "source_revision": active["revision"], "source_mode": active["mode"], "source_snapshot": source_snapshot,
               "checklist": checklist, "status": NOT_STARTED, "created_utc": created, "idempotency_key": key}
        try:
            _st().insert_run_context(ctx, _event(run_id, "created", {
                "template": template.id, "template_version": template.version, "source_revision": active["revision"],
                "source_mode": active["mode"], "experiment_id": exp.id}, dedupe_key="created"))
            protocol_api._runs[run_id] = run
            protocol_api._persist(run, params)
        except Exception:
            logger.exception("creating run %s failed; rolling back", run_id)
            protocol_api._runs.pop(run_id, None)
            _st().delete_run_context(run_id)
            _st().delete_protocol_run(run_id)
            _st().delete_experiment(exp.id)
            return _err("create_failed", "The run could not be created. Nothing was saved.", 500)
        return _ok(run_id)


@router.post("/{run_id}/checklist")
async def confirm_checklist(run_id: str, body: dict = Body(...)):
    item, confirmed = body.get("item"), bool(body.get("confirmed", True))
    if item not in MANUAL_ITEMS:
        return _err("unknown_item", f"unknown checklist item {item!r}", 422)
    with _lock:
        ctx, err = _load(run_id)
        if err:
            return err
        if ctx["status"] != NOT_STARTED:
            return _err("not_editable", f"checklist can only change before the run starts (run is {ctx['status']})")
        cur = ctx["checklist"].get(item) or {}
        if bool(cur.get("confirmed")) == confirmed:
            return _ok(run_id, duplicate=True)
        ctx["checklist"][item] = {"confirmed": confirmed, "confirmed_utc": _now() if confirmed else None}
        _st().update_run_context(run_id, checklist_json=json.dumps(ctx["checklist"]))
        _st().add_run_event(_event(run_id, "checklist", {"item": item, "confirmed": confirmed, "label": MANUAL_ITEMS[item]}))
        return _ok(run_id)


@router.post("/{run_id}/start")
async def start_lab_run(run_id: str):
    guard = _mode_guard()
    if guard:
        return guard
    with _lock:
        ctx, err = _load(run_id)
        if err:
            return err
        if ctx["status"] in LIVE_STATES:
            return _ok(run_id, duplicate=True)             # a retried Start never starts twice
        if ctx["status"] != NOT_STARTED:
            return _err("invalid_transition", f"run is {ctx['status']} and cannot be started")
        run = _live_run(run_id)
        if run is None:
            return _err("run_not_live", "This run's live protocol object is gone (server restart). Create a new run.")
        src = _source_block(ctx)
        if src["mismatch"]:
            return _err("source_mismatch", f"Run is bound to source revision {ctx['source_revision']} but revision "
                        f"{src['active_revision']} is active. Re-activate that revision or create a new run.", 409)
        missing = [i["id"] for i in _checklist(ctx, src) if not i["ok"]]
        if missing:
            return _err("checklist_incomplete", "Complete the pre-run checklist first.", 409, missing=missing)
        if [c for c in _st().list_run_contexts() if c["run_id"] != run_id and c["status"] in LIVE_STATES]:
            return _err("another_run_active", "Another run is active. Finish it first.", 409)
        b = _b()
        record = ctx["source_mode"] in ("SIMULATION", "LAB_CONTROLLER")
        if record and b.recording:
            return _err("another_recording", "An experiment is already recording.", 409)
        eid = ctx["experiment_id"]
        t = time.monotonic() - b.t0
        try:
            run.start()
            _persist_protocol(run, ctx)
            _st().update_experiment(eid, status="running", started_t_s=t)
            _st().update_run_context(run_id, status=RUNNING, started_utc=_now())
            _st().add_run_event(_event(run_id, "started", {
                "source_revision": ctx["source_revision"], "source_mode": ctx["source_mode"],
                "review_session": not record, **(run_timing.begin(eid) if record else {})}, dedupe_key="started"))
        except Exception:
            logger.exception("starting run %s failed", run_id)
            return _err("start_failed", "The run could not be started.", 500)
        if record:                                           # live stream: archive samples of THIS revision only
            b.experiment_id = eid
            b.recording_revision = ctx["source_revision"]
            b.foreign_samples_skipped = 0
            b.recording_fault = None
            b.recording = True
            pt_stages.begin(ctx)
            if ctx["source_mode"] == "SIMULATION" and pt_stages.settings_of(ctx):
                _simulate(lambda: pt_stages.plan_at(run_id, time.time()))
        return _ok(run_id)


def _simulate(path) -> None:
    """Let the SIMULATED stage follow a planned path (None: its own scenario again). Real adapters have no such hook."""
    b = _b()
    scenario = getattr(b.sensors, "s", None)
    if b.mode == Mode.SIMULATION and hasattr(scenario, "follow"):
        scenario.follow(path)


def _transition(run_id: str, *, expect: tuple[str, ...], to: str, kind: str, fn, extra=None):
    with _lock:
        ctx, err = _load(run_id)
        if err:
            return err
        if ctx["status"] == to:
            return _ok(run_id, duplicate=True)
        if ctx["status"] not in expect:
            return _err("invalid_transition", f"run is {ctx['status']}; cannot {kind}")
        run = _live_run(run_id)
        if run is None:
            return _err("run_not_live", "This run's live protocol object is gone (server restart).")
        try:
            fn(run, ctx)
        except rn.ProtocolRunError as e:
            return _err("invalid_transition", str(e))
        _persist_protocol(run, ctx)
        return None


@router.post("/{run_id}/pause")
async def pause_lab_run(run_id: str):
    guard = _mode_guard()
    if guard:
        return guard
    res = _transition(run_id, expect=(RUNNING,), to=PAUSED, kind="pause", fn=lambda r, c: r.pause())
    if res is not None:
        return res
    with _lock:
        _st().update_run_context(run_id, status=PAUSED, paused_utc=_now())
        _st().add_run_event(_event(run_id, "paused", {"scope": "run workflow only; connection and samples are unaffected"}))
    return _ok(run_id)


@router.post("/{run_id}/resume")
async def resume_lab_run(run_id: str):
    guard = _mode_guard()
    if guard:
        return guard
    with _lock:
        ctx, err = _load(run_id)
        if err:
            return err
        if ctx["status"] == PAUSED and _source_block(ctx)["mismatch"]:
            return _err("source_mismatch", "The active source is no longer this run's bound revision; resume is blocked.")
    res = _transition(run_id, expect=(PAUSED,), to=RUNNING, kind="resume", fn=lambda r, c: r.resume())
    if res is not None:
        return res
    with _lock:
        ctx = _st().get_run_context(run_id)
        paused_for = (datetime.now(timezone.utc) - _parse(ctx["paused_utc"])).total_seconds() if ctx.get("paused_utc") else 0
        _st().update_run_context(run_id, status=RUNNING, paused_utc=None,
                                 paused_total_s=float(ctx.get("paused_total_s") or 0) + paused_for)
        _st().add_run_event(_event(run_id, "resumed", {"paused_for_s": round(paused_for, 3)}))
    return _ok(run_id)


@router.post("/{run_id}/finish")
async def finish_lab_run(run_id: str, body: dict = Body(default={})):
    guard = _mode_guard()
    if guard:
        return guard
    final_notes = str(body.get("final_notes") or "").strip()
    with _lock:
        ctx, err = _load(run_id)
        if err:
            return err
        if ctx["status"] == ENDED:
            return _ok(run_id, duplicate=True)
        if ctx["status"] not in LIVE_STATES:
            return _err("invalid_transition", f"run is {ctx['status']}; only a started run can be finished")
        run = _live_run(run_id)
        if run is None:
            return _err("run_not_live", "This run's live protocol object is gone (server restart).")
        b = _b()
        eid = ctx["experiment_id"]
        t = time.monotonic() - b.t0
        run.end(final_notes=final_notes)
        _persist_protocol(run, ctx)
        if b.recording and b.experiment_id == eid:
            b.recording = False
            b.experiment_id = None
        run_timing.end(eid)
        if pt_stages.settings_of(ctx):
            pt_stages.end(run_id)
            _simulate(None)
        if b.recording_revision is not None and not b.recording:
            b.recording_revision = None
        _st().update_experiment(eid, status="stopped", stopped_t_s=t)
        now = _now()
        paused_total = float(ctx.get("paused_total_s") or 0)
        if ctx["status"] == PAUSED and ctx.get("paused_utc"):
            paused_total += (_parse(now) - _parse(ctx["paused_utc"])).total_seconds()
        _st().update_run_context(run_id, status=ENDED, ended_utc=now, paused_utc=None, paused_total_s=paused_total)
        detail = {"final_notes": final_notes, "experiment_id": eid}
        if ctx["source_mode"] == "CSV_IMPORT":
            detail["review_summary"] = _review_summary(ctx["source_revision"])
        _st().add_run_event(_event(run_id, "finished", detail, dedupe_key="finished"))
        return _ok(run_id)


# -- step workflow (wrappers over the existing protocol runner, with a server-timestamped log) -----------------

def _step_guard(run_id: str):
    guard = _mode_guard()
    if guard:
        return None, None, guard
    ctx, err = _load(run_id)
    if err:
        return None, None, err
    if ctx["status"] != RUNNING:
        return None, None, _err("invalid_transition", f"run is {ctx['status']}; step actions need a running run")
    run = _live_run(run_id)
    if run is None:
        return None, None, _err("run_not_live", "This run's live protocol object is gone (server restart).")
    return ctx, run, None


@router.post("/{run_id}/steps/confirm")
async def confirm_step(run_id: str, body: dict = Body(default={})):
    with _lock:
        ctx, run, err = _step_guard(run_id)
        if err:
            return err
        idx = body.get("step_index")
        idx = run.current_index if idx is None else int(idx)
        if not 0 <= idx < len(run.records):
            return _err("step_out_of_range", f"step index {idx} out of range", 422)
        rec = run.records[idx]
        if rec.status == rn.StepStatus.COMPLETED:
            return _ok(run_id, duplicate=True)                # retried confirmation
        evidence, check = dict(body.get("evidence") or {}), None
        if pt_stages.settings_of(ctx):                        # protocol E: the readings decide, not a ticked box
            if idx != run.current_index or rec.status == rn.StepStatus.PENDING:
                return _err("stage_not_current", "Only the stage in progress can be confirmed.", 422)
            check = pt_stages.live_check(run_id)
            evidence = {k: v for k, v in evidence.items() if k not in ("temperature_stable", "pressure_stable")}
            if check is None and ctx["source_mode"] != "CSV_IMPORT":
                return _err("no_live_check", "This run's readings are not being checked, so the stage cannot be confirmed.", 409)
            if check is None:                                 # imported data: its stages are marked on the record instead
                evidence.update({k: "judged from the imported record" for k in rec.missing_evidence() if k != "operator_confirmation"})
            else:
                ended_early = check["early_end_allowed"] and str(body.get("deviations") or "").strip()
                if not check["met"] and not ended_early:
                    return _err("criteria_not_met", " ".join(check["reasons"])
                                + (" To end the hold early, give the reason." if check["early_end_allowed"] else ""), 422)
                for name in ("temperature", "pressure"):
                    if check[name]:
                        evidence[f"{name}_stable"] = {k: check[name][k] for k in ("value", "target", "tolerance", "age_s")}
        try:
            for k, payload in evidence.items():
                run.attach_evidence(k, payload, step_index=idx)
            run.confirm_step(operator_confirmed=True, notes=str(body.get("notes") or ""),
                             deviations=str(body.get("deviations") or ""), step_index=idx)
        except rn.ProtocolRunError as e:
            return _err("step_not_confirmable", str(e), 422)
        _persist_protocol(run, ctx)
        _st().add_run_event(_event(run_id, "step_confirmed", {
            "step_id": rec.step.id, "title": rec.step.title, "evidence": sorted(rec.evidence),
            "notes": str(body.get("notes") or ""), "deviations": str(body.get("deviations") or ""),
            **({"check": check} if check else {})},
            step_index=idx, dedupe_key=f"step_confirmed:{idx}"))
        return _ok(run_id)


@router.post("/{run_id}/steps/{action}")
async def step_nav(run_id: str, action: str, body: dict = Body(default={})):
    if action not in ("next", "previous", "goto", "skip"):
        return _err("unknown_action", f"unknown step action {action!r}", 404)
    with _lock:
        ctx, run, err = _step_guard(run_id)
        if err:
            return err
        before = run.current_index
        staged = pt_stages.settings_of(ctx) is not None
        entering = action == "next" and before + 1 < len(run.records) and run.records[before + 1].status == rn.StepStatus.PENDING
        if staged and entering and run.current.status in (rn.StepStatus.COMPLETED, rn.StepStatus.SKIPPED):
            why = pt_stages.entry_refusal(run_id, before + 1)
            if why:
                return _err("pressure_unavailable", why, 422)
        if staged and action == "skip" and run.current.status != rn.StepStatus.ACTIVE:
            return _err("stage_not_current", "Only the stage in progress can be skipped.", 422)
        try:
            if action == "next":
                run.next()
            elif action == "previous":
                run.previous()
            elif action == "goto":
                run.goto(int(body.get("index")))
            else:
                reason = str(body.get("reason") or "").strip()
                if not reason:
                    return _err("reason_required", "A reason is required to skip a step", 422)
                run.skip_step(reason=reason)
        except (rn.ProtocolRunError, TypeError, ValueError) as e:
            return _err("step_action_rejected", str(e), 422)
        _persist_protocol(run, ctx)
        if action == "skip":
            rec = run.records[before]
            _st().add_run_event(_event(run_id, "step_skipped", {"step_id": rec.step.id, "reason": str(body.get("reason"))},
                                       step_index=before, dedupe_key=f"step_skipped:{before}"))
        else:
            _st().add_run_event(_event(run_id, "step_changed", {"from": before, "to": run.current_index, "action": action},
                                       step_index=run.current_index))
            if entering:
                pt_stages.stage_started(run_id, run.current_index)
        return _ok(run_id)


@router.post("/{run_id}/stage-marks")
async def mark_stage(run_id: str, body: dict = Body(...)):
    """Imported data only: the operator marks where a stage starts on the record. The latest mark of a stage counts."""
    with _lock:
        ctx, _run, err = _step_guard(run_id)
        if err:
            return err
        try:
            idx, t = int(body.get("step_index")), float(body.get("t_s"))
        except (TypeError, ValueError):
            return _err("invalid_mark", "A stage mark needs a stage and a time.", 422)
        rec = pt_stages.record(run_id) or {}
        why = pt_stages.mark_refusal(rec, idx, t)
        if why:
            return _err("mark_refused", why, 422)
        _st().add_run_event(_event(run_id, "stage_mark", {"t_s": t, "title": rec["stages"][idx]["title"], "time_basis": rec["time_basis"]},
                                   step_index=idx))
        return _ok(run_id)


@router.post("/{run_id}/notes")
async def add_note(run_id: str, body: dict = Body(...)):
    note = str(body.get("note") or "").strip()
    if not note:
        return _err("note_required", "note is required", 422)
    guard = _mode_guard()
    if guard:
        return guard
    with _lock:
        ctx, err = _load(run_id)
        if err:
            return err
        if ctx["status"] not in LIVE_STATES:
            return _err("invalid_transition", f"run is {ctx['status']}; notes need a started run")
        run = _live_run(run_id)
        if run is None:
            return _err("run_not_live", "This run's live protocol object is gone (server restart).")
        rid = body.get("request_id")
        idx = body.get("step_index")
        idx = run.current_index if idx is None else int(idx)
        fresh = _st().add_run_event(_event(run_id, "note", {"note": note}, step_index=idx,
                                           dedupe_key=f"note:{rid}" if rid else None))
        if not fresh:
            return _ok(run_id, duplicate=True)                # retried submission
        run.add_note(note, step_index=idx)
        _persist_protocol(run, ctx)
        return _ok(run_id)


@router.get("/{run_id}/readiness")
async def run_readiness(run_id: str):
    """Two separate answers: ready to record (the pre-run checklist) and ready for quantitative analysis (the study plan's
    requirements, judged against what the run actually recorded). Reads the run's saved samples, so it is fetched on its own
    rather than with every run poll."""
    ctx, err = _load(run_id)
    if err:
        return err
    from . import portal_api, studies
    events = _st().list_run_events(run_id)
    exp = _st().get_experiment(ctx["experiment_id"]) if ctx.get("experiment_id") else None
    counts = portal_api._evidence_counts(exp.id) if exp else {}
    tele = studies.recorded(portal_api._telemetry(exp, ctx), ctx) if exp and ctx.get("started_utc") else None
    checklist_ok = all(i["ok"] for i in _checklist(ctx, _source_block(ctx)))
    started = ctx.get("started_utc") is not None
    record = {"ready": started or checklist_ok, "recorded": started,
              "reason": None if started or checklist_ok else "Complete the pre-run checklist."}
    return {"run_id": run_id, "record": record,
            "analysis": studies.analysis_readiness(ctx, events=events, evidence_counts=counts, telemetry=tele)}


@router.get("/{run_id}/samples")
async def run_samples(run_id: str, limit: int = 600):
    """Normalized samples attributable to this run: ONLY those of the revision the run is bound to."""
    ctx, err = _load(run_id)
    if err:
        return err
    rev = ctx["source_revision"]
    active = _st().get_active_source_config()
    mismatch = (active["revision"] if active else None) != rev
    if ctx["source_mode"] == "CSV_IMPORT":
        rows = _st().load_source_samples(rev)
        for r in rows:
            r["config_revision"] = rev
        return {"run_id": run_id, "bound_revision": rev, "mismatch": mismatch, "complete": True, "samples": rows[-limit:]}
    frames = [f for f in _b().ring.all() if f.get("config_revision") == rev and f.get("normalized")]
    return {"run_id": run_id, "bound_revision": rev, "mismatch": mismatch, "complete": False,
            "samples": [f["normalized"] for f in frames[-limit:]]}
