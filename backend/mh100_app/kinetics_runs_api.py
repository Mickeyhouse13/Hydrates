"""Formation Kinetics from saved runs: fit v = K * dT^n (the repository's own mh100_fit) to the physical growth rates of SELECTED saved
front analyses. The save stores a snapshot of every input row (run, interval, time origin, source, pressure, subcooling, rate and its
uncertainty), the fitted parameters with uncertainty, and the residuals, under the run it is saved from. The server recomputes on save."""
from __future__ import annotations

import math
import platform

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from mh100.kinetics import mh100_fit as kfit

from . import front_analysis_api as fapi
from . import portal_api as pa
from .evidence_api import _run_or_404

router = APIRouter(prefix="/api/portal")


def _err(code: str, msg: str, status: int = 422):
    return JSONResponse({"error": msg, "code": code}, status_code=status)


def _compute(body: dict) -> tuple[dict | None, JSONResponse | None]:
    ids = body.get("analysis_ids")
    if not isinstance(ids, list) or not ids or not all(isinstance(i, int) for i in ids) or len(set(ids)) != len(ids):
        return None, _err("invalid_selection", "analysis_ids must be a list of distinct saved analysis ids.")
    basis = "fluid_estimate" if body.get("subcooling_basis") == "fluid_estimate" else "rail"
    try:
        tol = float(body.get("pressure_tol_bar", 2.0))
    except (TypeError, ValueError):
        return None, _err("invalid_selection", "pressure_tol_bar must be a number.")
    if not (math.isfinite(tol) and tol >= 0):
        return None, _err("invalid_selection", "pressure_tol_bar must be a non-negative number.")
    saved = {a["id"]: a for a in pa._st().list_all_front_analyses()}
    missing = [i for i in ids if i not in saved]
    if missing:
        return None, _err("analysis_not_found", f"No saved analysis with id {missing}.", 404)
    rows = {r["analysis_id"]: r for r in fapi._compare_rows(basis, {}, None) if r["analysis_id"] in ids}
    out_rows, excluded = [], []
    for i in ids:
        r = rows[i]
        if not r["plotted"]:
            excluded.append({"analysis_id": i, "reason": r["exclusion_reason"]})
            continue
        out_rows.append({"analysis_id": i, "run_id": r["run_id"], "interval": r["interval"], "time_origin": saved[i]["payload"]["result"].get("time_zero"),
                         "window": r["window"], "source_mode": r["source_mode"], "pressure_mean_bar": r["pressure_mean_bar"], "pressure_basis": r["pressure_basis"],
                         "subcooling_k": r["subcooling_k"], "subcooling_basis": r["subcooling_basis"], "subcooling_spread_k": r["subcooling_spread_k"],
                         "rate_um_s": r["rate_um_s"], "rate_sigma_total_um_s": r["rate_sigma_total_um_s"], "calibration_reference": r["calibration_reference"]})
    if excluded:
        return None, JSONResponse({"error": "Some selected analyses cannot be fitted: " + "; ".join(f"#{e['analysis_id']}: {e['reason']}" for e in excluded),
                                   "code": "analysis_not_fittable", "excluded": excluded}, status_code=422)
    ps = [r["pressure_mean_bar"] for r in out_rows if r["pressure_mean_bar"] is not None]
    if len(ps) != len(out_rows) or max(ps) - min(ps) > tol:
        return None, _err("pressure_range", f"The fit is for ONE pressure: selected analyses span {min(ps):.2f}–{max(ps):.2f} bar (limit {tol} bar)." if ps else "Pressure is unknown for a selected analysis.")
    try:
        fit = kfit.fit_power_law([{"subcooling_k": r["subcooling_k"], "v_um_s": r["rate_um_s"], "sigma_v_um_s": r["rate_sigma_total_um_s"]} for r in out_rows])
    except kfit.FitError as e:
        return None, _err("fit_failed", str(e))
    for r, p in zip(out_rows, fit["points"]):
        r["predicted_um_s"], r["residual_um_s"] = p["predicted_v_um_s"], p["residual_um_s"]
    return {"model": "v = K * dT^n", "response": "front growth rate (um/s), physical units only",
            "x": f"subcooling ({basis}) from the run's own telemetry over each analysis window", "pressure_tol_bar": tol,
            "pressure_range_bar": [min(ps), max(ps)], "inputs": out_rows,
            "result": {k: fit[k] for k in ("K", "n", "sigma_K", "sigma_n", "r_squared", "n_points", "used_measurement_uncertainty", "source")},
            "label": "empirical fit to MH-100 measurements, not a mechanistic model", "software": {"python": platform.python_version()}}, None


@router.post("/runs/{key}/kinetics-fits/compute")
async def compute(key: str, body: dict = Body(...)):
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    out, e = _compute(body)
    return e or {"fit": out, "saved": False}


@router.post("/runs/{key}/kinetics-fits")
async def save(key: str, body: dict = Body(...)):
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    out, e = _compute(body)
    if e:
        return e
    row, created = pa._st().add_kinetics_fit(exp.id, ctx["run_id"] if ctx else None, out, str(body.get("request_id") or "") or None)
    return JSONResponse({"fit": {"id": row["id"], "created_utc": row["created_utc"], "actor": row["actor"], **row["payload"]}, "duplicate": not created},
                        status_code=201 if created else 200)


@router.get("/runs/{key}/kinetics-fits")
async def list_fits(key: str):
    exp, ctx, bad = _run_or_404(key)
    if bad:
        return bad
    return {"run_id": ctx["run_id"] if ctx else None,
            "fits": [{"id": r["id"], "created_utc": r["created_utc"], "actor": r["actor"], **r["payload"]} for r in pa._st().list_kinetics_fits(exp.id)]}
