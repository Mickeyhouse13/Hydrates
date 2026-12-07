"""Run Analysis for hydrate front propagation (Step 6). Reads saved front marks (Step 5) and saves analyses; never touches an instrument.

POST .../front-analyses/compute   preview (nothing stored)
POST .../front-analyses           save: the server recomputes from the inputs, so a stored result always matches its inputs
GET  .../front-analyses           every saved analysis of the run, oldest first
Viewers cannot POST (access middleware)."""
from __future__ import annotations

import json
import platform

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from . import front_analysis as fa
from . import portal_api as pa

router = APIRouter(prefix="/api/portal")


def _fail(e: fa.AnalysisError) -> JSONResponse:
    return JSONResponse({"error": e.message, "code": e.code}, status_code=e.status)


def _gather(exp, ctx, body: dict):
    ids = body.get("mark_ids")
    if not isinstance(ids, list) or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids):
        raise fa.AnalysisError("invalid_analysis", "mark_ids must be a list of front-position observation ids.")
    obs = {o["id"]: o for o in pa._st().list_observations(exp.id)}
    ev = {e["id"]: e for e in pa._evidence(exp.id)}

    def mark(oid, kind: str):
        o = obs.get(oid)
        if o is None or o["kind"] != kind:
            raise fa.AnalysisError("observation_not_found", f"Observation {oid} is not a {kind.replace('_', ' ')} mark of this run.", 404)
        e = ev.get(o["evidence_id"])
        if e is None or e["kind"] != "image" or not e.get("dimensions"):
            raise fa.AnalysisError("evidence_not_found", f"The frame of observation {oid} is not saved with this run.", 404)
        acq = e.get("acquired_utc")
        from datetime import datetime
        unix = datetime.fromisoformat(acq).timestamp() if acq else None
        return {"observation_id": oid, "evidence_id": e["id"], "file": e["file"], "x_px": o["data"]["x_px"], "y_px": o["data"]["y_px"],
                "width_px": e["dimensions"]["width_px"], "height_px": e["dimensions"]["height_px"], "acquired_unix_s": unix, "acquired_utc": acq,
                "calibration": e["calibration"]}
    marks = [mark(i, "front_position") for i in ids]
    onset = mark(body["onset_mark_id"], "candidate_onset") if body.get("onset_mark_id") is not None else None
    return marks, onset


def _run(key: str, body: dict):
    exp, ctx = pa._resolve(key)
    if exp is None:
        return None, None, None, pa._not_found(key)
    claimed = body.get("run_id")
    if claimed not in (None, "") and ctx is not None and claimed != ctx["run_id"]:
        return None, None, None, pa._err("run_mismatch", f"This analysis belongs to run {ctx['run_id']}, not {claimed}.", 422)
    try:
        marks, onset = _gather(exp, ctx, body)
        result = fa.compute(marks, onset, body.get("axis"), body.get("interval"), body.get("shared_reference") is True)
    except fa.AnalysisError as e:
        return None, None, None, _fail(e)
    return exp, ctx, result, None


def _inputs(body: dict) -> dict:
    return {"mark_ids": sorted(body["mark_ids"]), "onset_mark_id": body.get("onset_mark_id"), "axis": body.get("axis"), "interval": body.get("interval"),
            "shared_reference": body.get("shared_reference") is True, "note": (str(body.get("note") or "").strip()[:1000]) or None}


def view(a: dict, key: str) -> dict:
    return {"id": a["id"], "run_id": a["run_id"], "experiment_id": a["experiment_id"], "created_utc": a["created_utc"], "actor": a["actor"],
            "request_id": a["request_id"], **a["payload"], "open_link": f"/hydrate?view=run-analysis&run={key}&analysis={a['id']}"}


@router.post("/runs/{key}/front-analyses/compute")
async def compute(key: str, body: dict = Body(...)):
    exp, ctx, result, bad = _run(key, body)
    if bad:
        return bad
    return {"saved": False, "result": result, "run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id}


@router.post("/runs/{key}/front-analyses")
async def save(key: str, body: dict = Body(...)):
    exp, ctx, result, bad = _run(key, body)
    if bad:
        return bad
    request_id = str(body.get("request_id") or "") or None
    inputs = _inputs(body)
    payload = {"inputs": inputs, "result": result, "computed_utc": fa.now_iso(),
               "software": {"python": platform.python_version(), "method": result["fit"].get("method") if result["fit"] else None}}
    row, created = pa._st().add_front_analysis(exp.id, ctx["run_id"] if ctx else None, payload, request_id)
    if not created and row["payload"]["inputs"] != inputs:
        return pa._err("request_id_conflict", "This request_id was already used for a different analysis.", 409)
    rk = ctx["run_id"] if ctx else exp.id
    return JSONResponse({"analysis": view(row, rk), "duplicate": not created}, status_code=201 if created else 200)


@router.get("/runs/{key}/front-analyses")
async def list_analyses(key: str):
    exp, ctx = pa._resolve(key)
    if exp is None:
        return pa._not_found(key)
    rk = ctx["run_id"] if ctx else exp.id
    return {"run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id,
            "analyses": [view(a, rk) for a in pa._st().list_front_analyses(exp.id)]}
