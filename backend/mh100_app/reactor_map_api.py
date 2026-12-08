"""Reactor Map: the run's stage revision plus where the viewing window, Raman spot and sensors were, linked to saved evidence.
Locations are operator-entered (not surveyed) and append-only: a correction is a new entry that names the one it supersedes."""
from __future__ import annotations

import math

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from . import portal_api as pa
from .channels import CHANNELS
from .evidence_api import _fail, _run_or_404
from .evidence_import import ImportError_

router = APIRouter(prefix="/api/portal")

LOCATION_KINDS = ("viewing_window", "raman_spot", "sensor")


def _f(body: dict, name: str, *, required: bool = False, positive: bool = False) -> float | None:
    v = body.get(name)
    if v in (None, ""):
        if required:
            raise ImportError_("invalid_location", f"{name} is required.", 422)
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        raise ImportError_("invalid_location", f"{name} must be a number.", 422) from None
    if not math.isfinite(f) or abs(f) > 10000 or (positive and f <= 0):
        raise ImportError_("invalid_location", f"{name} must be a finite " + ("positive " if positive else "") + "number within 10 m.", 422)
    return f


def view(row: dict, superseded: set[int]) -> dict:
    return {"id": row["id"], "supersedes": row["supersedes"], "superseded": row["id"] in superseded, "created_utc": row["created_utc"],
            "actor": row["actor"], **row["payload"]}


def map_record(exp, ctx) -> dict:
    rows = pa._st().list_reactor_locations(exp.id)
    sup = {r["supersedes"] for r in rows if r["supersedes"]}
    return {"run_id": ctx["run_id"] if ctx else None,
            "stage_revision": (ctx["meta"].get("stage_revision") if ctx else None),
            "coordinates": "operator-entered positions in mm; each entry states its own reference point. Not surveyed.",
            "locations": [view(r, sup) for r in rows]}


@router.get("/runs/{key}/reactor-map")
async def get_reactor_map(key: str):
    exp, ctx, bad = _run_or_404(key)
    return bad or map_record(exp, ctx)


@router.post("/runs/{key}/reactor-map/locations")
async def add_location(key: str, body: dict = Body(...)):
    exp, ctx, bad = _run_or_404(key, body)
    if bad:
        return bad
    try:
        kind = str(body.get("kind") or "")
        if kind not in LOCATION_KINDS:
            raise ImportError_("invalid_location", f"kind must be one of {', '.join(LOCATION_KINDS)}.", 422)
        label = str(body.get("label") or "").strip()[:80]
        if not label:
            raise ImportError_("invalid_location", "A label is required (for example 'window A' or 'Raman spot 1').", 422)
        reference = str(body.get("reference") or "").strip()[:200]
        if not reference:
            raise ImportError_("reference_required", "State the reference point the position is measured from (for example 'inlet end of the channel').", 422)
        p = {"kind": kind, "label": label, "reference": reference, "x_mm": _f(body, "x_mm", required=True), "y_mm": _f(body, "y_mm"),
             "uncertainty_mm": _f(body, "uncertainty_mm", positive=True), "origin": "operator-entered"}
        if kind == "viewing_window":
            p["width_mm"], p["height_mm"] = _f(body, "width_mm", positive=True), _f(body, "height_mm", positive=True)
        elif kind == "raman_spot":
            p["spot_um"] = _f(body, "spot_um", positive=True)
        else:
            ch = str(body.get("channel") or "")
            if ch not in CHANNELS:
                raise ImportError_("invalid_location", "A sensor location needs a known channel id.", 422)
            p["channel"] = ch
        ev = body.get("evidence_id")
        if ev:
            item = next((e for e in pa._evidence(exp.id) if e["id"] == ev), None)
            if item is None:
                raise ImportError_("evidence_not_found", f"{ev!r} is not saved evidence of this run.", 404)
            p["evidence_id"], p["open_link"] = ev, item["open_link"]
        else:
            p["evidence_id"], p["open_link"] = None, None
        p["note"] = str(body.get("note") or "").strip()[:500] or None
        rev = ctx["meta"].get("stage_revision") if ctx else None
        p["stage_revision"] = rev["id"] if rev else None
        sup = body.get("supersedes")
        if sup is not None:
            sup = int(sup)
            if not any(r["id"] == sup for r in pa._st().list_reactor_locations(exp.id)):
                raise ImportError_("invalid_location", "supersedes must name an existing location of this run.", 422)
    except (ImportError_, ValueError) as e:
        return _fail(e) if isinstance(e, ImportError_) else _fail(ImportError_("invalid_location", "supersedes must be an id.", 422))
    row, created = pa._st().add_reactor_location(exp.id, ctx["run_id"] if ctx else None, p, sup, str(body.get("request_id") or "") or None)
    rows = pa._st().list_reactor_locations(exp.id)
    return JSONResponse({"location": view(row, {r["supersedes"] for r in rows if r["supersedes"]}), "duplicate": not created},
                        status_code=201 if created else 200)
