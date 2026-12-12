"""Run Analysis for hydrate front propagation (Step 6). Reads saved front marks (Step 5) and saves analyses; never touches an instrument.

POST .../front-analyses/compute   preview (nothing stored)
POST .../front-analyses           save: the server recomputes from the inputs, so a stored result always matches its inputs
GET  .../front-analyses           every saved analysis of the run, oldest first
Viewers cannot POST (access middleware)."""
from __future__ import annotations

import json
import platform

from fastapi import APIRouter, Body
from fastapi import Query
from fastapi.responses import JSONResponse, Response

from . import front_analysis as fa
from . import front_conditions as fc
from . import analysis_eligibility as ae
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


def _conditions(a: dict, exp, ctx, key: str, evidence: list[dict] | None = None, tele: dict | None = None) -> dict:
    ev = {e["id"]: e for e in (evidence if evidence is not None else pa._evidence(exp.id))}
    win = fc.window(a["payload"]["result"], ev, key)
    return fc.conditions(win, tele if tele is not None else pa._telemetry(exp, ctx), pa._x_of, fc.run_gas(exp, ctx))


def view(a: dict, key: str, cond: dict | None = None) -> dict:
    return {"conditions": cond, **{"id": a["id"], "run_id": a["run_id"], "experiment_id": a["experiment_id"], "created_utc": a["created_utc"], "actor": a["actor"],
            "request_id": a["request_id"], **a["payload"], "open_link": f"/hydrate?view=run-analysis&run={key}&analysis={a['id']}"}}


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
    return JSONResponse({"analysis": view(row, rk, _conditions(row, exp, ctx, rk)), "duplicate": not created}, status_code=201 if created else 200)


@router.get("/runs/{key}/front-analyses")
async def list_analyses(key: str):
    exp, ctx = pa._resolve(key)
    if exp is None:
        return pa._not_found(key)
    rk = ctx["run_id"] if ctx else exp.id
    ev, tele = pa._evidence(exp.id), pa._telemetry(exp, ctx)
    return {"run_id": ctx["run_id"] if ctx else None, "experiment_id": exp.id,
            "analyses": [view(a, rk, _conditions(a, exp, ctx, rk, ev, tele)) for a in pa._st().list_front_analyses(exp.id)]}


def _compare_rows(basis: str, flow: dict, source: str | None = None) -> list[dict]:
    """One row per saved analysis of every run, newest last. Telemetry and evidence are read once per experiment."""
    cache: dict[str, tuple] = {}
    elig: dict[str, dict] = {}
    rows = []
    for a in pa._st().list_all_front_analyses():
        eid = a["experiment_id"]
        if eid not in cache:
            exp = pa._st().get_experiment(eid)
            ctx = pa._st().get_run_context_by_experiment(eid) if exp else None
            cache[eid] = (exp, ctx, pa._evidence(eid) if exp else [], pa._telemetry(exp, ctx) if exp else None)
        exp, ctx, ev, tele = cache[eid]
        if exp is None:
            continue
        key = ctx["run_id"] if ctx else exp.id
        row = fc.row(a, _conditions(a, exp, ctx, key, ev, tele), key, pa._evidence_link, basis, flow,
                     (tele or {}).get("source_mode") or (ctx or {}).get("source_mode") or exp.mode.value, source)
        if eid not in elig:                                           # the shared rule (analysis_eligibility), once per run
            el = ae.assess(exp, ctx, key)[0]
            fr = next(i for i in el["analyses"] if i["analysis"] == "front_propagation_rate")
            elig[eid] = {"rule_version": el["rule_version"], "front_propagation_rate": {k: fr.get(k) for k in ("status", "codes", "analysis_id")},
                         "front_reasons": [r["text"] for r in fr["reasons"]], "cohort": el["cohort"]["codes"]}
        row["eligibility"] = {**elig[eid], "judged_analysis": elig[eid]["front_propagation_rate"]["analysis_id"] == a["id"]}
        rows.append(row)
    return rows


def _compare_args(subcooling_basis, water_min, water_max, methane_min, methane_max, source=None):
    basis = "fluid_estimate" if subcooling_basis == "fluid_estimate" else "rail"      # rail (measured) is the default; the fluid estimate is opt-in
    return basis, source if source in ("SIMULATION", "CSV_IMPORT") else None, {"water_min": fc._rng(water_min), "water_max": fc._rng(water_max), "methane_min": fc._rng(methane_min), "methane_max": fc._rng(methane_max)}


@router.get("/front-analyses/compare")
async def compare(subcooling_basis: str = Query("rail"), water_min: str | None = None, water_max: str | None = None,
                  methane_min: str | None = None, methane_max: str | None = None, source: str | None = None):
    """Saved analyses of every run side by side: physical rate against subcooling. Pixel-rate and condition-less analyses stay listed but are not plotted."""
    basis, src, flow = _compare_args(subcooling_basis, water_min, water_max, methane_min, methane_max, source)
    rows = _compare_rows(basis, flow, src)
    return {"subcooling_basis": basis, "source_filter": src, "flow_filter": flow, "rows": rows, "n_plotted": sum(1 for r in rows if r["plotted"]), "n_total": len(rows),
            "note": "Only analyses with a physical (um/s) rate and an established subcooling are plotted. Rates in px/s are never plotted."}


@router.get("/front-analyses/compare.csv")
async def compare_csv(subcooling_basis: str = Query("rail"), water_min: str | None = None, water_max: str | None = None,
                      methane_min: str | None = None, methane_max: str | None = None, source: str | None = None):
    basis, src, flow = _compare_args(subcooling_basis, water_min, water_max, methane_min, methane_max, source)
    return Response(fc.comparison_csv(_compare_rows(basis, flow, src)), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="front_rate_vs_subcooling.csv"'})
