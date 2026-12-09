"""Capillary registry: each capillary used in runs, with its inner-wall coating (bare glass or mesoporous silica such as
SBA-15 / SBA-16) and how it was made. A run takes a snapshot of its capillary when it is created, so editing the registry
later never rewrites what an older run used. The number of earlier runs in the same capillary is its cycle count (the
memory effect: hydrate that formed and dissociated before can leave the next nucleation easier).

Stored as one JSON file in the data folder: {"capillaries": [{...}, ...]}."""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timezone

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from .identity import current_actor

router = APIRouter(prefix="/api/capillaries")       # async routes: the run lookup uses SQLite, which must stay on the event loop thread
_lock = threading.Lock()

COATINGS = ("none", "SBA-15", "SBA-16", "other")
# numeric properties: (key, label, unit, lowest allowed, highest allowed)
NUMBERS = (("inner_diameter_um", "inner diameter", "µm", 1, 20000),
           ("coating_thickness_um", "coating thickness", "µm", 0, 1000),
           ("pore_size_nm", "pore size", "nm", 0.5, 100),
           ("bet_area_m2_g", "BET surface area", "m²/g", 1, 3000),
           ("contact_angle_deg", "water contact angle", "°", 0, 180))
TEXTS = ("coating_name", "coating_method", "prepared_on", "notes")
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.\-]{0,39}$")


def _path():
    from .run_control import _st
    return _st().base / "capillaries.json"


def _load() -> list[dict]:
    p = _path()
    if not p.is_file():
        return []
    try:
        return list(json.loads(p.read_text(encoding="utf-8")).get("capillaries") or [])
    except (OSError, ValueError):
        return []


def _save(items: list[dict]) -> None:
    p = _path()
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"capillaries": items}, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def _err(code: str, message: str, status: int = 422) -> JSONResponse:
    return JSONResponse({"error": message, "code": code}, status_code=status)


def _runs_using(cid: str) -> list[dict]:
    from .run_control import _st
    out = []
    for c in _st().list_run_contexts():
        cap = (c.get("meta") or {}).get("capillary") or {}
        if cap.get("registry_id") == cid:
            out.append(c)
    return sorted(out, key=lambda c: c.get("created_utc") or "")


def _clean(body: dict, existing: dict | None = None) -> tuple[dict | None, str | None]:
    """A validated record from a request body, or the reason it is refused."""
    out = dict(existing or {})
    coating = body.get("coating", out.get("coating"))
    if coating not in COATINGS:
        return None, f"coating must be one of {', '.join(COATINGS)}"
    out["coating"] = coating
    for k in TEXTS:
        if k in body:
            v = str(body.get(k) or "").strip()
            out[k] = v[:500] or None
    if coating == "other" and not out.get("coating_name"):
        return None, "name the coating (coating_name) when it is 'other'"
    if coating == "none":
        for k in ("coating_name", "coating_method"):
            out[k] = None
    for key, label, unit, lo, hi in NUMBERS:
        if key not in body:
            continue
        v = body.get(key)
        if v in (None, ""):
            out[key] = None
            continue
        try:
            v = float(v)
        except (TypeError, ValueError):
            return None, f"{label} must be a number in {unit}"
        if not lo <= v <= hi:
            return None, f"{label} must be between {lo} and {hi} {unit}"
        out[key] = v
    return out, None


def coating_label(cap: dict | None) -> str:
    """How a run's coating is shown and grouped: 'bare glass', 'SBA-15', 'SBA-16', the named other coating, or
    'coating not recorded' for runs made before the registry."""
    if not cap or not cap.get("registry_id"):
        return "coating not recorded"
    c = cap.get("coating")
    return "bare glass" if c == "none" else (cap.get("coating_name") or c) if c == "other" else c or "coating not recorded"


def snapshot(cid: str) -> dict | None:
    """What a new run records about its capillary: the registry entry as it is now, plus which use of it this run is."""
    item = next((c for c in _load() if c["id"] == cid), None)
    if item is None:
        return None
    return {"kind": "capillary", "label": item["id"], "registry_id": item["id"],
            **{k: item.get(k) for k in ("coating", "coating_name", "coating_method", "prepared_on", *(n[0] for n in NUMBERS))},
            "cycle": len(_runs_using(cid)) + 1, "snapshot_utc": datetime.now(timezone.utc).isoformat()}


def _with_use(item: dict) -> dict:
    runs = _runs_using(item["id"])
    return {**item, "runs": len(runs), "last_run": ({"run_id": runs[-1]["run_id"], "name": runs[-1].get("name"),
                                                     "created_utc": runs[-1].get("created_utc")} if runs else None),
            "label": coating_label({"registry_id": item["id"], **item})}


@router.get("")
async def list_capillaries():
    return {"capillaries": [_with_use(c) for c in sorted(_load(), key=lambda c: c["id"].lower())],
            "coatings": list(COATINGS), "numbers": [{"key": k, "label": l, "unit": u, "min": lo, "max": hi} for k, l, u, lo, hi in NUMBERS]}


@router.post("")
async def add_capillary(body: dict = Body(...)):
    cid = str(body.get("id") or "").strip()
    if not _ID.match(cid):
        return _err("invalid_id", "Give the capillary an id of up to 40 letters, digits, spaces, '.', '_' or '-' (e.g. SBA15-03).")
    with _lock:
        items = _load()
        if any(c["id"].lower() == cid.lower() for c in items):
            return _err("duplicate_id", f"A capillary called {cid} is already registered.", 409)
        rec, why = _clean(body)
        if rec is None:
            return _err("invalid_capillary", why)
        rec.update({"id": cid, "created_utc": datetime.now(timezone.utc).isoformat(), "created_by": current_actor()})
        items.append(rec)
        _save(items)
    return {"capillary": _with_use(rec)}


@router.put("/{cid}")
async def edit_capillary(cid: str, body: dict = Body(...)):
    with _lock:
        items = _load()
        i = next((k for k, c in enumerate(items) if c["id"] == cid), None)
        if i is None:
            return _err("not_found", f"No capillary called {cid}.", 404)
        rec, why = _clean(body, items[i])
        if rec is None:
            return _err("invalid_capillary", why)
        rec.update({"edited_utc": datetime.now(timezone.utc).isoformat(), "edited_by": current_actor()})
        items[i] = rec
        _save(items)
    return {"capillary": _with_use(rec), "note": "Runs already made keep the details they recorded."}
