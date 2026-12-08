"""Figure Studio for saved runs: a figure spec picks series (run + recorded channel), states each series' time alignment EXPLICITLY
(an offset in seconds on the run's own elapsed axis), and renders from the saved run record. A saved figure keeps the spec, the source of
each run, and a hash of the data it produced, so it can be re-rendered and checked, and its plotted data exported as CSV.
Nothing is smoothed or interpolated; a series with no recorded values for a channel is refused, not filled."""
from __future__ import annotations

import csv
import hashlib
import io
import math

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse, Response

from . import portal_api as pa
from .evidence_api import _run_or_404

router = APIRouter(prefix="/api/portal")

FIELDS = {"rail_temperature_c": ("Rail temperature (thermocouple location)", "°C"), "upstream_pressure_bar": ("Upstream pressure", "bar"),
          "flow_h2o_ul_min": ("Water flow read-back", "µL/min"), "flow_ch4_sccm": ("Methane flow read-back", "sccm")}
MAX_SERIES = 8
CSV_COLUMNS = ["series", "run_id", "source_mode", "t_original_s", "offset_s", "t_aligned_s", "value", "unit"]


class SpecError(ValueError):
    def __init__(self, code: str, msg: str, status: int = 422):
        super().__init__(msg)
        self.code, self.status = code, status


def _num(v, name: str) -> float:
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise SpecError("invalid_spec", f"{name} must be a number.") from None
    if not math.isfinite(f):
        raise SpecError("invalid_spec", f"{name} must be finite.")
    return f


def clean_spec(raw) -> dict:
    if not isinstance(raw, dict):
        raise SpecError("invalid_spec", "spec must be an object.")
    series = raw.get("series")
    if not isinstance(series, list) or not 1 <= len(series) <= MAX_SERIES:
        raise SpecError("invalid_spec", f"A figure needs 1 to {MAX_SERIES} series.")
    out = []
    for i, s in enumerate(series):
        if not isinstance(s, dict) or not s.get("run") or s.get("field") not in FIELDS:
            raise SpecError("invalid_spec", f"series {i + 1}: choose a run and one of {', '.join(FIELDS)}.")
        if s.get("offset_s") is None:
            raise SpecError("alignment_required", f"series {i + 1}: state its time offset in seconds (0 is allowed, but it must be stated).")
        lo = _num(s["t_from_s"], "t_from_s") if s.get("t_from_s") is not None else None
        hi = _num(s["t_to_s"], "t_to_s") if s.get("t_to_s") is not None else None
        if lo is not None and hi is not None and hi <= lo:
            raise SpecError("invalid_spec", f"series {i + 1}: t_to_s must be greater than t_from_s.")
        out.append({"run": str(s["run"]), "field": s["field"], "label": str(s.get("label") or "").strip()[:80] or f"{FIELDS[s['field']][0]} ({s['run']})",
                    "offset_s": _num(s["offset_s"], "offset_s"), "t_from_s": lo, "t_to_s": hi})
    return {"title": str(raw.get("title") or "").strip()[:120] or None, "series": out}


def render(spec: dict) -> dict:
    """Series data straight from each run's saved record. Returns {ok, ...} so a missing run does not hide the saved spec."""
    spec = clean_spec(spec)
    units = {FIELDS[s["field"]][1] for s in spec["series"]}
    if len(units) > 1:
        raise SpecError("mixed_units", "One figure has one y unit; series mix " + ", ".join(sorted(units)) + ". Make a figure per unit.")
    unit = units.pop()
    cache, out = {}, []
    for s in spec["series"]:
        if s["run"] not in cache:
            exp, ctx = pa._resolve(s["run"])
            if exp is None:
                raise SpecError("run_not_found", f"Run {s['run']!r} was not found.", 404)
            cache[s["run"]] = (exp, ctx, pa._telemetry(exp, ctx))
        exp, ctx, tele = cache[s["run"]]
        if not tele.get("available"):
            raise SpecError("telemetry_unavailable", f"Run {s['run']}: {tele.get('reason')}", 409)
        kind = tele["time_basis"]["kind"]
        pts, first = [], None
        for sm in tele["samples"]:
            x = pa._x_of(sm, kind)
            v = sm.get(s["field"])
            if x is None or v is None:
                continue
            first = x if first is None else first
            t = x - first if kind == "source_timestamp" else x
            if (s["t_from_s"] is not None and t < s["t_from_s"]) or (s["t_to_s"] is not None and t > s["t_to_s"]):
                continue
            pts.append((t, float(v)))
        if not pts:
            raise SpecError("no_data", f"Run {s['run']} recorded no {FIELDS[s['field']][0].lower()} values in the chosen interval.", 409)
        zero = ("run start (host clock)" if kind == "elapsed" else "first sample of the imported file (the file carries timestamps, not elapsed time)")
        run_id = ctx["run_id"] if ctx else exp.id
        out.append({**s, "run_id": run_id, "source_mode": tele.get("source_mode"), "source_revision": tele.get("bound_revision"), "unit": unit, "time_zero": zero,
                    "t_original_s": [p[0] for p in pts], "t_aligned_s": [p[0] + s["offset_s"] for p in pts], "values": [p[1] for p in pts], "n": len(pts)})
    return {"ok": True, "title": spec["title"], "x_label": "Time (s) on each run's own axis, shifted by the stated offset", "y_label": unit, "unit": unit, "series": out}


def data_csv(fig: dict) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(CSV_COLUMNS)
    for s in fig["series"]:
        for t0, ta, v in zip(s["t_original_s"], s["t_aligned_s"], s["values"]):
            w.writerow([s["label"], s["run_id"], s["source_mode"], repr(t0), s["offset_s"], repr(ta), repr(v), s["unit"]])
    return buf.getvalue().encode()


def _view(row: dict) -> dict:
    return {"id": row["id"], "created_utc": row["created_utc"], "actor": row["actor"], **row["payload"]}


def _fail(e: SpecError) -> JSONResponse:
    return JSONResponse({"error": str(e), "code": e.code}, status_code=e.status)


def _sources(fig: dict) -> list[dict]:
    seen, out = set(), []
    for s in fig["series"]:
        k = (s["run_id"], s["source_mode"], s["source_revision"])
        if k not in seen:
            seen.add(k)
            out.append({"run_id": k[0], "source_mode": k[1], "source_revision": k[2]})
    return out


@router.get("/figure-fields")
async def fields():
    return {"fields": [{"field": k, "label": v[0], "unit": v[1]} for k, v in FIELDS.items()]}


@router.post("/runs/{key}/figures/preview")
async def preview(key: str, body: dict = Body(...)):
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    try:
        return {"figure": render(body.get("spec")), "saved": False}
    except SpecError as e:
        return _fail(e)


@router.post("/runs/{key}/figures")
async def save(key: str, body: dict = Body(...)):
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    try:
        spec = clean_spec(body.get("spec"))
        fig = render(spec)
    except SpecError as e:
        return _fail(e)
    payload = {"spec": spec, "sources": _sources(fig), "data_sha256": hashlib.sha256(data_csv(fig)).hexdigest(), "n_points": sum(s["n"] for s in fig["series"]),
               "unit": fig["unit"]}
    row, created = pa._st().add_figure_spec(exp.id, ctx["run_id"] if ctx else None, payload, str(body.get("request_id") or "") or None)
    return JSONResponse({"figure": _view(row), "duplicate": not created}, status_code=201 if created else 200)


@router.get("/runs/{key}/figures")
async def list_figures(key: str):
    exp, ctx, bad = _run_or_404(key)
    if bad:
        return bad
    return {"run_id": ctx["run_id"] if ctx else None, "figures": [_view(r) for r in pa._st().list_figure_specs(exp.id)]}


def _saved(key: str, fid: int):
    exp, ctx, bad = _run_or_404(key)
    if bad:
        return None, bad
    row = next((r for r in pa._st().list_figure_specs(exp.id) if r["id"] == fid), None)
    if row is None:
        return None, JSONResponse({"error": f"No saved figure {fid} on this run.", "code": "figure_not_found"}, status_code=404)
    return row, None


@router.get("/runs/{key}/figures/{fid}")
async def reopen(key: str, fid: int):
    """Re-render a saved figure from the saved run records and say whether the data still matches what was saved."""
    row, bad = _saved(key, fid)
    if bad:
        return bad
    try:
        fig = render(row["payload"]["spec"])
    except SpecError as e:
        return JSONResponse({"figure": _view(row), "rendered": None, "error": str(e), "code": e.code}, status_code=200)
    same = hashlib.sha256(data_csv(fig)).hexdigest() == row["payload"]["data_sha256"]
    return {"figure": _view(row), "rendered": fig, "matches_saved": same}


@router.get("/runs/{key}/figures/{fid}/data.csv")
async def data(key: str, fid: int):
    row, bad = _saved(key, fid)
    if bad:
        return bad
    try:
        body = data_csv(render(row["payload"]["spec"]))
    except SpecError as e:
        return _fail(e)
    return Response(body, media_type="text/csv", headers={"Content-Disposition": f'attachment; filename="figure_{fid}_data.csv"'})
