"""REST API for the Experimental Protocol Explorer.

Monitoring-only: every endpoint here does bookkeeping (step navigation, evidence,
operator confirmation, notes) against a ProtocolRun. None of them sends a command to
any instrument -- no pump start/stop, no TEC setpoint change, no BPR actuation. Operators
change physical conditions manually at the instrument / existing control software, then
record what happened here.

Live ProtocolRun objects are held in memory for the process lifetime (mirroring how
TelemetryBus is held in api.py); every mutation is also snapshotted to Storage so runs
survive a restart for listing/export, even though a fresh process reconstructs a run
only as a read-only dict (resuming a run after a restart requires starting a new run
that references the same experiment_id -- there is no hidden auto-resume).
"""
from __future__ import annotations

import csv
import io
import json
import time
import uuid
from typing import TYPE_CHECKING

from fastapi import APIRouter, Body, Query
from fastapi.responses import JSONResponse, PlainTextResponse, StreamingResponse

from mh100.protocols import analysis as ana
from mh100.protocols import comparison as comp
from mh100.protocols import definitions as defs
from mh100.protocols import runner as rn

if TYPE_CHECKING:
    from .storage import Storage

router = APIRouter(prefix="/api/protocols")

_runs: dict[str, rn.ProtocolRun] = {}
_storage: "Storage | None" = None


def configure(storage: "Storage"):
    global _storage
    _storage = storage
    _runs.clear()  # live run objects never survive a process restart; see module docstring


def _store() -> "Storage":
    assert _storage is not None, "protocol_api.configure(storage) was not called"
    return _storage


def _get_run(run_id: str) -> rn.ProtocolRun:
    run = _runs.get(run_id)
    if run is None:
        raise KeyError(run_id)
    return run


def _persist(run: rn.ProtocolRun, template_params: dict):
    _store().save_protocol_run(
        run.run_id, run.template.id, template_params, run.experiment_id, run.status.value, run.to_dict(),
    )


def _error(e: Exception, code: int = 400):
    return JSONResponse({"error": str(e)}, status_code=code)


# ---------------------------------------------------------------------------
# Templates
# ---------------------------------------------------------------------------

@router.get("/templates")
async def list_templates(gas: str = Query("CH4")):
    try:
        return {"templates": defs.list_templates(gas)}
    except ValueError as e:
        return _error(e, 422)


@router.get("/gases")
async def gases():
    """Per guest gas: pressure range, curve and its validation status, default pressure, templates that apply."""
    return {"gases": defs.gases()}


@router.get("/templates/{template_id}")
async def preview_template(
    template_id: str,
    pressure_bar: float | None = Query(None),
    gas: str = Query("CH4"),
    subcooling_k: float = Query(defs.DEFAULT_SUBCOOLING_K),
    id_um: float = Query(100.0),
    l_cool_mm: float = Query(50.0),
    n_replicates: int = Query(3),
    start_c: float | None = Query(None), cooling_k_per_min: float | None = Query(None), hold_min: float | None = Query(None),
    t_tol_k: float | None = Query(None), p_tol_bar: float | None = Query(None), window_s: float | None = Query(None),
    bench: bool = Query(False),
):
    """Preview a template's steps at a chosen condition, without creating a run."""
    try:
        kwargs: dict = {}
        tid = template_id.upper()
        if pressure_bar is None:
            pressure_bar = defs.DEFAULT_PRESSURE_BAR.get(defs._gas(gas), {}).get(tid, 60.8)
        if tid == "A":
            kwargs = {"pressure_bar": pressure_bar, "subcooling_k": subcooling_k}
        elif tid == "B":
            kwargs = {"pressure_bar": pressure_bar, "subcooling_k": subcooling_k, "id_um": id_um, "l_cool_mm": l_cool_mm}
        elif tid == "C":
            kwargs = {"pressure_bar": pressure_bar, "n_replicates": n_replicates}
        elif tid == "D":
            kwargs = {"pressure_bar": pressure_bar, "subcooling_k": subcooling_k}
        elif tid == "E":
            kwargs = {"pressure_bar": pressure_bar, "subcooling_k": subcooling_k, "start_c": start_c, "cooling_k_per_min": cooling_k_per_min,
                      "hold_min": hold_min, "t_tol_k": t_tol_k, "p_tol_bar": p_tol_bar, "window_s": window_s, "bench": bench}
        kwargs["gas"] = gas
        t = defs.build(tid, **kwargs)
    except ValueError as e:
        return _error(e)
    now = time.monotonic()
    return {
        "id": t.id, "name": t.name, "version": t.version, "reference": t.reference,
        "historical_reference": t.historical_reference, "validated_for_mh100": t.validated_for_mh100,
        "summary": t.summary, "safety_note": t.safety_note, "gas": t.gas, "t_eq_source": t.t_eq_source,
        "steps": [rn.StepRecord(step=s).to_dict(now) for s in t.steps],
        "params": kwargs, **({"settings": t.settings} if t.settings else {}),
    }


@router.get("/pressures/chen2017")
async def chen_pressures():
    """The 6 published Chen 2017 Table 1 pressures -- the only valid choices for Protocol A."""
    return {"pressures_bar": list(defs.CHEN_PRESSURE_POINTS_BAR)}


# ---------------------------------------------------------------------------
# Comparison
# ---------------------------------------------------------------------------

@router.get("/comparison")
async def comparison(
    pressure_bar: float = Query(60.8),
    subcooling_k: float = Query(3.0),
    id_um: float = Query(comp.MH100_ID_UM_DEFAULT),
    l_cool_mm: float = Query(comp.MH100_L_COOL_MM_DEFAULT),
    q_ch4_ul_min: float = Query(1.84),
    q_h2o_ul_min: float = Query(1.0),
):
    rows = comp.compare_as_dicts(
        pressure_bar, subcooling_k, id_um=id_um, l_cool_mm=l_cool_mm,
        q_ch4_ul_min=q_ch4_ul_min, q_h2o_ul_min=q_h2o_ul_min,
    )
    return {"rows": rows, "params": {
        "pressure_bar": pressure_bar, "subcooling_k": subcooling_k, "id_um": id_um,
        "l_cool_mm": l_cool_mm, "q_ch4_ul_min": q_ch4_ul_min, "q_h2o_ul_min": q_h2o_ul_min,
    }}


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------

@router.get("/runs")
async def list_runs():
    return {"runs": _store().list_protocol_runs()}


@router.post("/runs")
async def create_run(body: dict = Body(...)):
    template_id = body.get("template_id")
    if not template_id:
        return _error(ValueError("template_id is required"))
    experiment_id = body.get("experiment_id")
    kwargs = {k: v for k, v in body.items() if k not in ("template_id", "experiment_id")}
    try:
        t = defs.build(template_id, **kwargs)
    except (ValueError, TypeError) as e:
        return _error(e)
    run_id = str(uuid.uuid4())[:8]
    run = rn.ProtocolRun(t, run_id=run_id, experiment_id=experiment_id)
    _runs[run_id] = run
    _persist(run, kwargs)
    return {"run": run.to_dict()}


@router.get("/runs/{run_id}")
async def get_run(run_id: str):
    run = _runs.get(run_id)
    if run is not None:
        return {"run": run.to_dict()}
    state = _store().get_protocol_run_state(run_id)
    if state is None:
        return _error(KeyError(run_id), 404)
    return {"run": state, "note": "read-only snapshot from a previous process; start a new run to continue navigation"}


@router.delete("/runs/{run_id}")
async def delete_run(run_id: str):
    _runs.pop(run_id, None)
    _store().delete_protocol_run(run_id)
    return {"deleted": run_id}


def _mutate(run_id: str, fn):
    try:
        run = _get_run(run_id)
    except KeyError as e:
        return _error(e, 404)
    if run.template.settings:                # protocol E advances only through Run Control, which checks the readings
        return _error(ValueError("This run's stages are checked against its readings; use Run Control."), 409)
    try:
        fn(run)
    except rn.ProtocolRunError as e:
        return _error(e)
    _persist(run, {})
    return {"run": run.to_dict()}


@router.post("/runs/{run_id}/start")
async def start_run(run_id: str):
    return _mutate(run_id, lambda r: r.start())


@router.post("/runs/{run_id}/pause")
async def pause_run(run_id: str):
    return _mutate(run_id, lambda r: r.pause())


@router.post("/runs/{run_id}/resume")
async def resume_run(run_id: str):
    return _mutate(run_id, lambda r: r.resume())


@router.post("/runs/{run_id}/end")
async def end_run(run_id: str, body: dict = Body(default={})):
    return _mutate(run_id, lambda r: r.end(final_notes=body.get("final_notes", "")))


@router.post("/runs/{run_id}/next")
async def next_step(run_id: str):
    return _mutate(run_id, lambda r: r.next())


@router.post("/runs/{run_id}/previous")
async def previous_step(run_id: str):
    return _mutate(run_id, lambda r: r.previous())


@router.post("/runs/{run_id}/goto")
async def goto_step(run_id: str, index: int = Query(...)):
    return _mutate(run_id, lambda r: r.goto(index))


@router.post("/runs/{run_id}/evidence")
async def attach_evidence(run_id: str, body: dict = Body(...)):
    key = body.get("evidence_key")
    payload = body.get("payload")
    step_index = body.get("step_index")
    if not key:
        return _error(ValueError("evidence_key is required"))
    return _mutate(run_id, lambda r: r.attach_evidence(key, payload, step_index=step_index))


@router.post("/runs/{run_id}/confirm")
async def confirm_step(run_id: str, body: dict = Body(...)):
    operator_confirmed = bool(body.get("operator_confirmed", False))
    notes = body.get("notes", "")
    deviations = body.get("deviations", "")
    step_index = body.get("step_index")
    return _mutate(run_id, lambda r: r.confirm_step(
        operator_confirmed=operator_confirmed, notes=notes, deviations=deviations, step_index=step_index,
    ))


@router.post("/runs/{run_id}/skip")
async def skip_step(run_id: str, body: dict = Body(...)):
    reason = body.get("reason", "")
    step_index = body.get("step_index")
    if not reason:
        return _error(ValueError("reason is required to skip a step"))
    return _mutate(run_id, lambda r: r.skip_step(reason=reason, step_index=step_index))


@router.post("/runs/{run_id}/note")
async def add_note(run_id: str, body: dict = Body(...)):
    note = body.get("note", "")
    step_index = body.get("step_index")
    if not note:
        return _error(ValueError("note is required"))
    return _mutate(run_id, lambda r: r.add_note(note, step_index=step_index))


def _run_state(run_id: str) -> dict | None:
    run = _runs.get(run_id)
    state = run.to_dict() if run is not None else _store().get_protocol_run_state(run_id)
    return state


def all_run_states(template_id: str | None = None) -> list[dict]:
    """Every run's state dict (live run objects preferred over stored snapshots of the
    same id), optionally filtered by template id. Used by the Kinetics & Figure Studio
    to aggregate evidence across many Protocol D runs -- never mutates a run."""
    ids = set(_runs.keys()) | {row["id"] for row in _store().list_protocol_runs()}
    out = []
    for rid in ids:
        state = _run_state(rid)
        if state is None:
            continue
        if template_id is not None and state["template"]["id"] != template_id:
            continue
        out.append(state)
    return out


def _lab_run(run_id: str) -> dict | None:
    """Run Control metadata (canonical run id, bound source revision, ...) when this protocol run belongs to a lab run."""
    from . import run_control
    return run_control.summary_for(run_id)


@router.get("/runs/{run_id}/export/json")
async def export_run(run_id: str):
    state = _run_state(run_id)
    if state is None:
        return _error(KeyError(run_id), 404)
    lab = _lab_run(run_id)
    return {**state, "lab_run": lab} if lab else state


@router.get("/runs/{run_id}/export/csv")
async def export_run_csv(run_id: str):
    """One row per step: identity, status, timestamps, evidence (as JSON), notes/deviations.
    Raw telemetry stays in the per-experiment CSV from storage.append_telemetry -- this
    export is the protocol bookkeeping record, not a duplicate of the sensor history."""
    state = _run_state(run_id)
    if state is None:
        return _error(KeyError(run_id), 404)
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow([
        "run_id", "template_id", "experiment_id", "step_index", "step_id", "title", "status",
        "started_t_s", "completed_t_s", "elapsed_s", "operator_confirmed",
        "required_evidence", "evidence_json", "notes", "deviations",
        "source_revision", "source_mode", "pressure_basis",      # appended: empty for runs made outside Run Control
    ])
    lab = _lab_run(run_id) or {}
    for i, s in enumerate(state["steps"]):
        w.writerow([
            state["run_id"], state["template"]["id"], state["experiment_id"] or "", i, s["id"], s["title"], s["status"],
            s["started_t_s"], s["completed_t_s"], s["elapsed_s"], s["operator_confirmed"],
            ";".join(s["required_evidence"]), json.dumps(s["evidence"]), s["notes"], s["deviations"],
            lab.get("source_revision", ""), lab.get("source_mode", ""), lab.get("pressure_basis") or "",
        ])
    buf.seek(0)
    return StreamingResponse(
        iter([buf.getvalue()]), media_type="text/csv",
        headers={"Content-Disposition": f"attachment; filename={run_id}_protocol.csv"},
    )


@router.get("/runs/{run_id}/export/summary")
async def export_run_summary(run_id: str):
    """A short human-readable report: template identity/version/reference, overall
    status, and a per-step digest. The "experiment-summary" export format alongside
    the structured JSON/CSV exports."""
    state = _run_state(run_id)
    if state is None:
        return _error(KeyError(run_id), 404)
    tpl = state["template"]
    lines = [
        "MH-100 Experimental Protocol Run Summary",
        "=" * 42,
        f"Run ID: {state['run_id']}",
        f"Protocol: {tpl['id']} -- {tpl['name']} (v{tpl['version']})",
        f"Reference: {tpl['reference']}",
        f"Historical reference only: {'yes' if tpl['historical_reference'] else 'no'}",
        f"Validated for MH-100: {'yes' if tpl['validated_for_mh100'] else 'no'}",
        f"Experiment ID: {state['experiment_id'] or '(none linked)'}",
        *([f"Source: {lab['source_mode']} revision {lab['source_revision']}"
           f"{' (' + lab['source_filename'] + ')' if lab.get('source_filename') else ''}, pressure basis {lab.get('pressure_basis') or 'unknown'}"]
          if (lab := _lab_run(run_id)) else []),
        f"Run status: {state['status']}",
        f"Progress: {state['progress']['completed']}/{state['progress']['total']} steps",
        f"Safety note: {tpl['safety_note']}",
        "",
        f"Run notes: {state['run_notes'] or '(none)'}",
        "",
        "Steps:",
    ]
    for i, s in enumerate(state["steps"], 1):
        lines.append(f"  {i}. [{s['status'].upper()}] {s['title']}")
        if s["target"]:
            t = s["target"]
            bits = []
            if t["t_c"] is not None:
                bits.append(f"{t['t_c']:.2f} degC ({t['label']}, {t['t_eq_source'] or 'fixed target'})")
            if t["p_bar"] is not None:
                bits.append(f"{t['p_bar']:.1f} bar abs")
            if bits:
                lines.append(f"       target: {', '.join(bits)}")
        if s["evidence"]:
            lines.append(f"       evidence: {', '.join(sorted(s['evidence']))}")
        if s["notes"]:
            lines.append(f"       notes: {s['notes']}")
        if s["deviations"]:
            lines.append(f"       deviations: {s['deviations']}")
    text = "\n".join(lines) + "\n"
    return PlainTextResponse(
        text, headers={"Content-Disposition": f"attachment; filename={run_id}_summary.txt"},
    )


# ---------------------------------------------------------------------------
# Protocol C analysis — computed only on request, from recorded evidence
# ---------------------------------------------------------------------------

@router.get("/runs/{run_id}/equilibrium_analysis")
async def equilibrium_analysis(run_id: str):
    """Mean/uncertainty of T_eq from Protocol C's recorded replicate evidence, compared
    against the repository model and (if in range) the Chen 2017 table. Computed only
    when requested -- never silently inferred as part of step confirmation."""
    try:
        run = _get_run(run_id)
    except KeyError as e:
        return _error(e, 404)
    try:
        result = ana.equilibrium_from_replicates(run)
    except ana.AnalysisError as e:
        return _error(e)
    return {"analysis": result}
