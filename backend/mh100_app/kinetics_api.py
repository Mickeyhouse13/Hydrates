"""REST API for the Kinetics & Figure Studio.

Read-only computation over the repository's own equations/tables plus evidence already
recorded on Protocol Explorer runs (mh100.protocols.runner). Nothing here commands any
instrument, and nothing here computes a "measurement" that was not actually recorded as
evidence by an operator -- see mh100.kinetics for the provenance rules.
"""
from __future__ import annotations

from fastapi import APIRouter, Body, Query
from fastapi.responses import JSONResponse, Response

from mh100.imaging import analysis as ia
from mh100.kinetics import export as kexport
from mh100.kinetics import figures as kfig
from mh100.kinetics import mh100_fit as kfit
from mh100.kinetics import model as kmodel

from . import protocol_api as papi

router = APIRouter(prefix="/api/kinetics")

_MEDIA = {"csv": "text/csv", "svg": "image/svg+xml", "png": "image/png", "pdf": "application/pdf", "json": "application/json"}


def _error(e: Exception, code: int = 400):
    return JSONResponse({"error": str(e)}, status_code=code)


@router.get("/figures")
async def list_figures():
    return {"figures": kfig.list_figures()}


def _run_states_for(fig_id: str, run_ids: str | None) -> list[dict]:
    if run_ids:
        ids = [r for r in run_ids.split(",") if r]
        states = []
        for rid in ids:
            s = papi._run_state(rid)
            if s is not None:
                states.append(s)
        return states
    if fig_id in ("4", "5a", "5b", "8c"):
        return papi.all_run_states(template_id="D")
    return []


def _build_or_error(fig_id: str, pressure_bar: float, subcooling_k: float, run_ids: str | None):
    try:
        states = _run_states_for(fig_id, run_ids)
        return kfig.build(fig_id, pressure_bar=pressure_bar, subcooling_k=subcooling_k, run_states=states), None
    except (kfig.FigureError, kmodel.KineticsError) as e:
        return None, _error(e)


@router.get("/figures/{fig_id}")
async def get_figure(
    fig_id: str,
    pressure_bar: float = Query(60.8),
    subcooling_k: float = Query(3.0),
    run_ids: str | None = Query(None, description="comma-separated run ids; default = all Protocol D runs for figures that need them"),
):
    data, err = _build_or_error(fig_id, pressure_bar, subcooling_k, run_ids)
    if err is not None:
        return err
    return {"figure": data}


@router.get("/figures/{fig_id}/export/{fmt}")
async def export_figure(
    fig_id: str, fmt: str,
    pressure_bar: float = Query(60.8),
    subcooling_k: float = Query(3.0),
    run_ids: str | None = Query(None),
):
    if fmt not in kexport.SUPPORTED_FORMATS:
        return _error(ValueError(f"unsupported export format '{fmt}'; choices: {kexport.SUPPORTED_FORMATS}"))
    data, err = _build_or_error(fig_id, pressure_bar, subcooling_k, run_ids)
    if err is not None:
        return err
    try:
        if fmt == "csv":
            body, media = kexport.to_csv(data), _MEDIA["csv"]
        elif fmt == "json":
            return {"metadata": kexport.metadata(data)}
        else:
            body, media = kexport.to_image(data, fmt), _MEDIA[fmt]
    except kexport.ExportError as e:
        return _error(e)
    headers = {"Content-Disposition": f"attachment; filename=fig{fig_id}.{fmt}"}
    return Response(content=body, media_type=media, headers=headers)


# ---------------------------------------------------------------------------
# Front-tracking regression: turns an already-extracted (t_s, x_um) series into a
# velocity + uncertainty, ready to attach as a Protocol D video_analysis evidence
# payload. Never touches a camera or any hardware -- the series itself comes from
# existing lab acquisition software / mh100.imaging.analysis.track_front() output.
# ---------------------------------------------------------------------------

@router.post("/track")
async def track_velocity(body: dict = Body(...)):
    t_s = body.get("t_s")
    x_um = body.get("x_um")
    x_sigma_um = body.get("x_sigma_um")
    if not t_s or not x_um or len(t_s) != len(x_um):
        return _error(ValueError("t_s and x_um are required and must be the same non-empty length"))
    try:
        fit = ia.fit_velocity(t_s, x_um, x_sigma_um)
    except ValueError as e:
        return _error(e)
    return {
        "fit": fit,
        "evidence_payload": {
            "v_um_s": fit["v_um_s"], "sigma_v_um_s": fit["sigma_v_um_s"],
            "theil_sen_um_s": fit["theil_sen_um_s"], "track": {"t_s": t_s, "x_um": x_um},
            "method": "fit_velocity (OLS + Theil-Sen cross-check)",
        },
    }


@router.post("/mh100_fit")
async def mh100_model_fit(body: dict = Body(default={})):
    pressure_bar = body.get("pressure_bar", 60.8)
    run_ids = body.get("run_ids")
    points = body.get("points")
    try:
        if points:
            result = kfit.fit_power_law(points)
            result["pressure_bar"] = pressure_bar
        else:
            states = [papi._run_state(r) for r in run_ids] if run_ids else papi.all_run_states(template_id="D")
            states = [s for s in states if s is not None]
            result = kfig.mh100_model_fit(states, pressure_bar)
    except kfit.FitError as e:
        return _error(e)
    return {"fit": result}
