"""Reactor pressure read by eye from a gauge and typed in during a run.

Gauges are registered once (gauges.json in the data folder). A reading is a run event with the server's time, the operator, the value
as typed, the gauge as it was described then, and the absolute pressure worked out from it. Readings are never edited: a wrong one is
withdrawn with a reason, and both events stay in the run's record.

Readings count as measured reactor pressure only when the gauge has a stated accuracy and calibration and reads the reactor itself
(no closed valve or regulator in between). Whether they cover an analysis window is judged separately (coverage): nothing is
interpolated, and a reading says nothing about the minutes between it and the next."""
from __future__ import annotations

import csv
import io
import json
import math
import re
import statistics
import threading
from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from .identity import current_actor

router = APIRouter()
_lock = threading.Lock()

READING, WITHDRAWN = "gauge_reading", "gauge_reading_withdrawn"
INTERVAL_S = 600.0                  # a reminder every 10 minutes and at each protocol step
GAP_S = 900.0                       # longest time between two readings that still counts as covered
EDGE_S = GAP_S / 2                  # a reading must lie this close to each end of the window
STANDARD_ATM_BAR = 1.01325
ASSUMED_ATM_SIGMA_BAR = 0.03        # ordinary spread of barometric pressure, when no barometer reading was entered
PSI = 0.0689475729
UNITS = {"psig": (PSI, True), "bar g": (1.0, True), "psia": (PSI, False), "bar a": (1.0, False)}       # (bar per unit, gauge?)
LABEL = "Reactor pressure, gauge read by eye"
_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.\-]{0,39}$")


def _st():
    from .run_control import _st as st
    return st()


def _path():
    return _st().base / "gauges.json"


def _load() -> list[dict]:
    try:
        return list(json.loads(_path().read_text(encoding="utf-8")).get("gauges") or [])
    except (OSError, ValueError):
        return []


def _save(items: list[dict]) -> None:
    tmp = _path().with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"gauges": items}, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(_path())


def _err(code: str, message: str, status: int = 422) -> JSONResponse:
    return JSONResponse({"error": message, "code": code}, status_code=status)


def _number(v) -> float | None:
    if isinstance(v, bool) or v in (None, ""):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


def disqualified(g: dict) -> list[str]:
    """Why a gauge's readings are kept for reference only (empty when they can count as measured reactor pressure)."""
    out = []
    if not g.get("reads_reactor"):
        out.append("it is not confirmed to read the reactor itself, with nothing closed in between")
    if not g.get("accuracy"):
        out.append("no accuracy is stated")
    if not g.get("calibration_reference"):
        out.append("no calibration is stated")
    return out


def _clean(body: dict) -> tuple[dict | None, str | None]:
    unit = body.get("unit")
    if unit not in UNITS:
        return None, f"The unit must be one of {', '.join(UNITS)}."
    out: dict = {"unit": unit, "reads_reactor": body.get("reads_reactor") is True}
    for key, label in (("range_max", "full scale"), ("division", "smallest division")):
        v = _number(body.get(key))
        if v is None or v <= 0:
            return None, f"Give the gauge's {label}, above zero, in {unit}."
        out[key] = v
    acc = _number(body.get("accuracy"))
    if body.get("accuracy") not in (None, "") and (acc is None or acc <= 0):
        return None, f"The accuracy must be above zero, in {unit}."
    out["accuracy"] = acc
    if out["division"] >= out["range_max"]:
        return None, "The smallest division must be smaller than the full scale."
    for key in ("location", "calibration_reference", "calibrated_on", "notes"):
        out[key] = str(body.get(key) or "").strip()[:300] or None
    if not out["location"]:
        return None, "Say where the gauge is."
    return out, None


def _view(g: dict) -> dict:
    return {**g, "reference_only": disqualified(g)}


@router.get("/api/gauges")
async def list_gauges():
    return {"gauges": [_view(g) for g in sorted(_load(), key=lambda g: g["id"].lower())], "units": list(UNITS)}


@router.post("/api/gauges")
async def add_gauge(body: dict = Body(...)):
    return _store(str(body.get("id") or "").strip(), body, new=True)


@router.put("/api/gauges/{gid}")
async def edit_gauge(gid: str, body: dict = Body(...)):
    """Readings already logged keep the description they were logged with."""
    return _store(gid, body, new=False)


def _store(gid: str, body: dict, *, new: bool):
    if not _ID.match(gid):
        return _err("invalid_id", "Give the gauge a name of up to 40 letters, digits, spaces, '.', '_' or '-' (for example its serial number).")
    rec, why = _clean(body)
    if rec is None:
        return _err("invalid_gauge", why)
    with _lock:
        items = _load()
        at = next((i for i, g in enumerate(items) if g["id"].lower() == gid.lower()), None)
        if new and at is not None:
            return _err("duplicate_id", f"A gauge called {gid} is already registered.", 409)
        if not new and at is None:
            return _err("not_found", f"No gauge called {gid}.", 404)
        stamp = {"saved_utc": datetime.now(timezone.utc).isoformat(), "saved_by": current_actor()}
        rec = {"id": gid if new else items[at]["id"], **rec, **stamp}
        items = items + [rec] if new else [rec if i == at else g for i, g in enumerate(items)]
        _save(items)
    return {"gauge": _view(rec)}


def convert(value: float, g: dict, barometric_bar: float | None) -> dict:
    """The absolute pressure and its uncertainty: stated accuracy, half a division of reading error and the barometric pressure,
    combined as the root of the sum of squares."""
    per, relative = UNITS[g["unit"]]
    atm = (STANDARD_ATM_BAR if barometric_bar is None else barometric_bar) if relative else 0.0
    sigma = [(g.get("accuracy") or 0.0) * per, g["division"] / 2 * per]
    if relative and barometric_bar is None:
        sigma.append(ASSUMED_ATM_SIGMA_BAR)
    return {"bar_abs": round(value * per + atm, 4), "uncertainty_bar": round(math.sqrt(sum(s * s for s in sigma)), 4),
            "barometric_bar": atm if relative else None, "barometric_assumed": relative and barometric_bar is None}


@router.post("/api/lab-runs/{run_id}/gauge-readings")
async def log_reading(run_id: str, body: dict = Body(...)):
    from . import run_control as rc
    if guard := rc._mode_guard():
        return guard
    with rc._lock:
        ctx, err = rc._load(run_id)
        if err:
            return err
        if ctx["status"] not in rc.LIVE_STATES:
            return _err("invalid_transition", f"The run is {ctx['status'].replace('_', ' ')}; gauge readings are logged while a run records.", 409)
        if ctx["source_mode"] == "CSV_IMPORT":
            return _err("imported_run", "An imported record has its own times, so a gauge read now cannot be placed on it.", 409)
        g = next((g for g in _load() if g["id"] == body.get("gauge_id")), None)
        if g is None:
            return _err("unknown_gauge", "Choose a registered gauge.")
        value, atm = _number(body.get("value")), _number(body.get("barometric_bar"))
        if value is None or not 0 <= value <= g["range_max"]:
            return _err("invalid_reading", f"The reading must be a number from 0 to the gauge's full scale ({g['range_max']:g} {g['unit']}).")
        if body.get("barometric_bar") not in (None, "") and (atm is None or not 0.8 <= atm <= 1.1):
            return _err("invalid_barometer", "The barometric pressure must be between 0.8 and 1.1 bar.")
        rid = body.get("request_id")
        read_by = str(body.get("read_by") or current_actor() or ctx["meta"].get("operator") or "").strip()[:80] or None
        fresh = _st().add_run_event(rc._event(run_id, READING, {
            "value": value, "unit": g["unit"], **convert(value, g, atm), "gauge": {k: v for k, v in g.items() if k not in ("saved_utc", "saved_by", "notes")},
            "read_by": read_by, "time_basis": "when the reading was logged in the app"}, dedupe_key=f"gauge:{rid}" if rid else None))
        return rc._ok(run_id, duplicate=not fresh)


@router.post("/api/lab-runs/{run_id}/gauge-readings/{event_id}/withdraw")
async def withdraw_reading(run_id: str, event_id: int, body: dict = Body(...)):
    from . import run_control as rc
    if guard := rc._mode_guard():
        return guard
    reason = str(body.get("reason") or "").strip()[:300]
    if not reason:
        return _err("reason_required", "Say why the reading is withdrawn.")
    with rc._lock:
        ctx, err = rc._load(run_id)
        if err:
            return err
        if not any(e["id"] == event_id and e["kind"] == READING for e in _st().list_run_events(run_id)):
            return _err("not_found", "This run has no such gauge reading.", 404)
        fresh = _st().add_run_event(rc._event(run_id, WITHDRAWN, {"reading": event_id, "reason": reason}, dedupe_key=f"gauge-withdrawn:{event_id}"))
        return rc._ok(run_id, duplicate=not fresh)


def readings(events: list[dict], withdrawn: bool = False) -> list[dict]:
    """The run's gauge readings in time order, without withdrawn ones unless asked for."""
    from .run_review import _unix
    gone = {e["detail"]["reading"]: e["detail"]["reason"] for e in events if e["kind"] == WITHDRAWN}
    out = [{"id": e["id"], "t": _unix(e["ts_utc"]), "utc": e["ts_utc"], "actor": e.get("actor"), "withdrawn": gone.get(e["id"]),
            "reference_only": disqualified(e["detail"]["gauge"]), **e["detail"]} for e in events if e["kind"] == READING]
    return sorted((r for r in out if withdrawn or r["withdrawn"] is None), key=lambda r: r["t"])


def state(ctx: dict, events: list[dict]) -> dict | None:
    """For the run page: every reading, and when the next is due. Nothing is due on a run that does not use a gauge."""
    from .run_control import RUNNING
    from .run_review import _iso, _unix
    if ctx["source_mode"] == "CSV_IMPORT":
        return None
    rows = readings(events, withdrawn=True)
    kept = [r for r in rows if r["withdrawn"] is None]
    due = why = None
    if ctx["status"] == RUNNING and (kept or ctx["source_mode"] == "LAB_CONTROLLER" and _load()):
        if not kept:
            due, why = _unix(ctx["started_utc"]), "the run has started"
        else:
            last = kept[-1]["t"]
            step = next((_unix(e["ts_utc"]) for e in events if e["kind"] == "step_changed" and _unix(e["ts_utc"]) > last), None)
            due, why = (step, "the protocol moved to a new step") if step else (last + INTERVAL_S, f"one is due every {INTERVAL_S / 60:g} min")
    return {"readings": [{k: v for k, v in r.items() if k != "t"} for r in rows], "due_utc": _iso(due), "due_because": why, "interval_s": INTERVAL_S}


def pressure(events: list[dict]) -> tuple[dict | None, str | None]:
    """(the run's measured pressure from its gauge, or None; why the readings do not count)."""
    rows = readings(events)
    if not rows:
        return None, None
    why = sorted({w for r in rows for w in r["reference_only"]})
    if why:
        return None, f"the run's {len(rows)} gauge reading{'s are' if len(rows) > 1 else ' is'} for reference only: " + "; ".join(why)
    if len(rows) < 2:
        return None, "only one gauge reading was logged"
    names = sorted({r["gauge"]["id"] for r in rows})
    return {"bar_abs": statistics.median(r["bar_abs"] for r in rows), "n": len(rows), "verified": True, "basis": "gauge", "reason": None,
            "source": f"reactor pressure read by eye from gauge {', '.join(names)}, absolute (median of {len(rows)} readings)",
            "points": [(r["t"], r["bar_abs"]) for r in rows], "uncertainty_bar": max(r["uncertainty_bar"] for r in rows)}, None


def coverage(points: list, lo: float | None, hi: float | None) -> dict:
    """Whether readings cover [lo, hi]: one within EDGE_S of each end, and no more than GAP_S between readings."""
    if lo is None or hi is None or hi <= lo:
        return {"assessed": False, "ok": False, "reason": "no analysis window", "gaps": []}
    ts = [t for t, _ in points if lo - EDGE_S <= t <= hi + EDGE_S]
    holes = [(a, b) for a, b in zip(ts, ts[1:]) if b - a > GAP_S]
    if not ts:
        holes = [(lo, hi)]
    else:
        holes = ([(lo, ts[0])] if ts[0] - lo > EDGE_S else []) + holes + ([(ts[-1], hi)] if hi - ts[-1] > EDGE_S else [])
    longest = max([b - a for a, b in zip(ts, ts[1:])] + [b - a for a, b in holes], default=0.0)
    return {"assessed": True, "ok": not holes, "n": len(ts), "max_gap_s": round(longest, 1), "gap_limit_s": GAP_S,
            "gaps": [{"from_t": a, "to_t": b, "s": round(b - a, 1)} for a, b in holes]}


def subcooling_uncertainty(p: dict, inside: list[float], t_eq) -> dict | None:
    """What the pressure's uncertainty does to T_eq [K]: the gauge's own, plus how far any reading in the window lies from the
    pressure used. Only the pressure's share: temperature and the equilibrium model are not in it."""
    used = p["bar_abs"]
    total = math.hypot(p["uncertainty_bar"], max((abs(v - used) for v in inside), default=0.0))
    ends = [t_eq(used - total), t_eq(used + total)]
    mid = t_eq(used)
    if mid is None or all(e is None for e in ends):
        return None
    return {"pressure_bar": round(total, 3), "subcooling_k": round(max(abs(e - mid) for e in ends if e is not None), 2),
            "basis": "gauge accuracy, half a division, barometric pressure and the spread of the readings; pressure's share only"}


def to_csv(events: list[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["reading", "logged_utc", "read_by", "gauge", "value", "unit", "pressure_bar_abs", "uncertainty_bar", "barometric_bar",
                "barometric_assumed", "counts_as_measured", "reference_only_because", "withdrawn_because"])
    for r in readings(events, withdrawn=True):
        ok = not r["reference_only"] and r["withdrawn"] is None
        w.writerow([r["id"], r["utc"], r["read_by"] or "", r["gauge"]["id"], r["value"], r["unit"], r["bar_abs"], r["uncertainty_bar"],
                    "" if r["barometric_bar"] is None else r["barometric_bar"], "yes" if r["barometric_assumed"] else "no", "yes" if ok else "no",
                    "; ".join(r["reference_only"]), r["withdrawn"] or ""])
    return buf.getvalue().encode("utf-8")
