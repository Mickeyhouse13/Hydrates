"""Reactor Map: the run's stage revision plus where the viewing window, Raman spot and sensors were, linked to saved evidence.
Locations are operator-entered (not surveyed) and append-only: a correction is a new entry that names the one it supersedes.

Observations are placed on the stage axis only when the record supports it: a mark on a frame needs a field of view entered on
that axis for that frame (or for one the operator declared to share its spatial reference), a verified pixel scale and the stated
direction of the image. A spectrum is placed only by a Raman spot entry that names it. Everything else is listed as unknown, with
the reason; no coordinate is ever guessed."""
from __future__ import annotations

import math

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from . import portal_api as pa
from .channels import CHANNELS
from .evidence_api import _fail, _run_or_404
from .evidence_import import ImportError_
from .run_names import serial_of
from .stage_geometry import AXIS_REFERENCE

router = APIRouter(prefix="/api/portal")

LOCATION_KINDS = ("viewing_window", "raman_spot", "sensor")
IMAGE_DIRECTIONS = {"with_flow": 1.0, "against_flow": -1.0}             # image x axis along the capillary, left to right
MARKS = {"front_position": "Hydrate front mark", "candidate_onset": "Candidate onset mark"}
# sensors that sit on the stage or reactor (a pump's own pressure gauge, flow meters and setpoints have no place on this map)
STAGE_SENSORS = ("p_up_bar", "p_down_bar", "t_rail_c", "te_control_temp_c", "capillary_wall_c", "stage_block_surface_c", "stage_surface_2_c", "stage_surface_3_c")
FLAT_SENSORS = {"rail_temperature_c": "t_rail_c", "upstream_pressure_bar": "p_up_bar"}     # imported and simulated runs


def run_geometry(rev: dict | None) -> dict:
    """The stage geometry of the revision the run used: as stored with the run, or measured now from the stage files when they are
    still exactly that revision. Never the geometry of a different revision."""
    if not rev:
        return {"available": False, "reason": "This run did not use a stage configuration, so it has no stage geometry.", "features": []}
    if (rev.get("geometry") or {}).get("available"):
        return {**rev["geometry"], "source": "stored with the run when it was created"}
    from .stage_api import current_revision
    now = current_revision()
    if now["id"] == rev.get("id"):
        return {**now["geometry"], "source": f"measured now from the stage files, which are still revision {rev['id']}"}
    return {"available": False, "features": [], "current_revision": now["id"],
            "reason": f"The stage files have changed since this run (the run used {rev.get('id')}; the files are now {now['id']}), and the run "
                      "did not store its geometry, so no geometry is drawn rather than the wrong revision's."}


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
            "actor": row["actor"], **row["payload"], "on_axis": row["payload"].get("reference") == AXIS_REFERENCE}


def _size_from_frame(item: dict | None) -> dict | None:
    """The true size of a frame's field of view: its pixel dimensions times its verified pixel scale."""
    cal, dim = (item or {}).get("calibration"), (item or {}).get("dimensions")
    if not cal or not dim or not cal.get("um_per_px"):
        return None
    k = cal["um_per_px"] / 1000
    return {"width_mm": round(dim["width_px"] * k, 4), "height_mm": round(dim["height_px"] * k, 4),
            "size_basis": f"{dim['width_px']} × {dim['height_px']} px at {cal['um_per_px']:g} µm/px ({cal['reference']})"}


def observations(exp, evidence: list[dict], locations: list[dict]) -> list[dict]:
    """Every front and onset mark and every spectrum of the run, with its position on the stage axis or why that is unknown."""
    active = [l for l in locations if not l["superseded"]]
    windows = [l for l in active if l["kind"] == "viewing_window" and l["evidence_id"]]
    spots = [l for l in active if l["kind"] == "raman_spot" and l["evidence_id"]]
    shared = [{p["evidence_id"] for p in a["payload"]["result"]["points"]} for a in pa._st().list_front_analyses(exp.id)
              if a["payload"]["result"].get("shared_reference_declared")]

    def window_of(fid: str):
        own = [w for w in windows if w["evidence_id"] == fid]
        if own:
            return own[-1], "its own field of view entry"
        via = [w for w in windows if any(fid in g and w["evidence_id"] in g for g in shared)]
        return (via[-1], "a frame declared to share the same spatial reference") if via else (None, None)

    out = []
    for e in evidence:
        if e["kind"] == "image":
            for o in e["observations"]:
                if o["kind"] not in MARKS or o["data"].get("x_px") is None:
                    continue
                w, via = window_of(e["id"])
                cal, dim = e.get("calibration"), e.get("dimensions")
                sign = IMAGE_DIRECTIONS.get((w or {}).get("image_direction") or "")
                why = ("no field of view is entered for this frame" if w is None else
                       f"its field of view was measured from {w['reference']}, not from the stage axis" if not w["on_axis"] else
                       "the direction of the image along the capillary is not stated" if sign is None else
                       "the frame has no verified pixel scale" if not cal or not dim else None)
                rec = {"id": f"mark-{o['id']}", "kind": o["kind"], "label": MARKS[o["kind"]], "evidence_id": e["id"], "open_link": e["open_link"],
                       "acquired_utc": e["acquired_utc"], "x_mm": None, "uncertainty_mm": None, "reason": why, "basis": None}
                if why is None:
                    off = (o["data"]["x_px"] - dim["width_px"] / 2) * cal["um_per_px"] / 1000
                    rec["x_mm"] = round(w["x_mm"] + sign * off, 4)
                    if w.get("uncertainty_mm") is not None:              # without the entry's own uncertainty there is none to state
                        rec["uncertainty_mm"] = round(math.hypot(w["uncertainty_mm"], off * cal["um_per_px_sigma"] / cal["um_per_px"]), 3)
                    rec["basis"] = f"field of view “{w['label']}” ({via}), pixel scale and stated image direction"
                out.append(rec)
        elif e["kind"] == "raman":
            spot = next((l for l in reversed(spots) if l["evidence_id"] == e["id"]), None)
            ok = spot is not None and spot["on_axis"]
            out.append({"id": f"spectrum-{e['id']}", "kind": "spectrum", "label": "Raman spectrum", "evidence_id": e["id"], "open_link": e["open_link"],
                        "acquired_utc": e["acquired_utc"], "x_mm": spot["x_mm"] if ok else None, "uncertainty_mm": spot["uncertainty_mm"] if ok else None,
                        "basis": f"Raman spot “{spot['label']}”" if ok else None,
                        "reason": None if ok else f"its Raman spot was measured from {spot['reference']}, not from the stage axis" if spot else
                        "no Raman spot entry names this spectrum" + (f" (recorded location text: {e['sample_location']})" if e.get("sample_location") else "")})
    return out


def unknowns(geo: dict, locations: list[dict], tele: dict) -> list[dict]:
    """What has no position on the stage axis for this run, so it is shown as unknown rather than left out."""
    on = [l for l in locations if not l["superseded"] and l["on_axis"]]
    feats = {f["id"] for f in geo.get("features") or []}
    out = []
    if not geo.get("available"):
        out.append({"what": "Cooled section and capillary", "reason": geo.get("reason") or "no stage geometry"})
    for kind, what in (("viewing_window", "Microscope field of view"), ("raman_spot", "Raman acquisition spot")):
        if not any(l["kind"] == kind for l in on):
            other = any(l["kind"] == kind and not l["superseded"] for l in locations)
            out.append({"what": what, "reason": "only entered from another reference point" if other else "not entered for this run"})
    placed = {l.get("channel") for l in on if l["kind"] == "sensor"} | ({"te_control_temp_c"} if "block_probe" in feats else set())
    seen: set[str] = set()
    for s in tele.get("samples") or []:
        seen |= {c for c, r in (s.get("channels") or {}).items() if r and r.get("quality") == "ok"}
        seen |= {c for f, c in FLAT_SENSORS.items() if s.get(f) is not None}
    for c in STAGE_SENSORS:
        if c in seen - placed and c in CHANNELS:
            out.append({"what": CHANNELS[c].label, "channel": c, "reason": "recorded in this run, but where the sensor sits is not entered"})
    return out


def map_record(exp, ctx) -> dict:
    rows = pa._st().list_reactor_locations(exp.id)
    sup = {r["supersedes"] for r in rows if r["supersedes"]}
    rev = ctx["meta"].get("stage_revision") if ctx else None
    geo = run_geometry(rev)
    locs = [view(r, sup) for r in rows]
    return {"run_id": ctx["run_id"] if ctx else None, "run_serial": serial_of(ctx) if ctx else None,
            "stage_revision": ({k: v for k, v in rev.items() if k not in ("files", "geometry")} if rev else None),
            "geometry": geo, "axis_reference": AXIS_REFERENCE,
            "coordinates": (f"One axis: {geo['axis']}. Operator-entered positions measured from the {AXIS_REFERENCE} are drawn on it; "
                            "positions measured from another reference are listed but not drawn.") if geo.get("available")
                           else "operator-entered positions in mm; each entry states its own reference point. Not surveyed.",
            "locations": locs, "observations": observations(exp, pa._evidence(exp.id), locs),
            "unknown": unknowns(geo, locs, pa._telemetry(exp, ctx))}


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
        reference = AXIS_REFERENCE if body.get("on_stage_axis") else str(body.get("reference") or "").strip()[:200]
        if not reference:
            raise ImportError_("reference_required", "State the reference point the position is measured from (for example 'inlet end of the channel').", 422)
        p = {"kind": kind, "label": label, "reference": reference, "x_mm": _f(body, "x_mm", required=True), "y_mm": _f(body, "y_mm"),
             "uncertainty_mm": _f(body, "uncertainty_mm", positive=True), "origin": "operator-entered"}
        if kind == "viewing_window":
            p["width_mm"], p["height_mm"] = _f(body, "width_mm", positive=True), _f(body, "height_mm", positive=True)
            p["size_basis"] = "operator-entered" if p["width_mm"] else None
            d = body.get("image_direction") or None
            if d is not None and d not in IMAGE_DIRECTIONS:
                raise ImportError_("invalid_location", f"image_direction must be one of {', '.join(IMAGE_DIRECTIONS)}, or left out when unknown.", 422)
            p["image_direction"] = d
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
            if kind == "viewing_window" and item["kind"] != "image":
                raise ImportError_("invalid_location", "A field of view is linked to a microscope frame, not to a spectrum.", 422)
            p["evidence_id"], p["open_link"] = ev, item["open_link"]
            if kind == "viewing_window" and p["width_mm"] is None:
                p.update(_size_from_frame(item) or {})                   # the actual field of view, from the frame itself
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
