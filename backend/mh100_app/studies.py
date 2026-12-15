"""Study plans: the question a set of runs answers, decided before the runs are recorded.

A study names its research question, what is compared (the factor and its groups), which capillaries and coating batch
each group uses, which reuse cycles count, the planned hold, the rule that sets time zero, and the evidence each outcome
needs. A run joins one study group when it is created and keeps a snapshot of the plan as it was then (with the plan's
revision), so editing a study later never rewrites what an older run was planned under.

Two readiness levels follow from it (see ``analysis_readiness``):
- ready to record: the existing pre-run checklist (source, mode, operator confirmations). A run can always be recorded.
- ready for quantitative analysis: the run belongs to a study group, its capillary, batch and cycle match the plan, its
  time zero can be found, it was observed for the planned hold, it holds every piece of evidence its outcomes require,
  and its readings are measured (simulated runs never count). Each unmet item says why.

Stored as one JSON file in the data folder: {"studies": [{...}, ...]}, like the capillary registry."""
from __future__ import annotations

import json
import re
import threading
from datetime import datetime, timezone

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from .identity import current_actor

router = APIRouter(prefix="/api/studies")
_lock = threading.Lock()

_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9 _.\-]{0,39}$")
FACTORS = {"coating": "Coating", "gas": "Guest gas", "capillary": "Capillary", "cycle": "Reuse cycle",
           "subcooling": "Subcooling", "pressure": "Pressure", "other": "Other"}
TIME_ZERO = {
    "stability_zone_entry": "When the sample enters the hydrate stability zone (T ≤ T_eq at its pressure)",
    "step_start": "When a named protocol step starts (e.g. the hold at target subcooling)",
    "run_start": "When the run starts recording",
}
EVIDENCE = {
    "raman_spectra": "Raman spectra",
    "microscope_images": "Microscope images",
    "temperature_record": "Sample temperature record",
    "pressure_record": "Reactor pressure record (not the ISCO pump's own pressure)",
}
# Channels that count as each telemetry evidence kind. ISCO pump pressure is deliberately not reactor pressure.
TEMPERATURE_CHANNELS = ("stage_block_surface_c", "te_control_temp_c", "t_rail_c", "rail_temperature_c")
PRESSURE_CHANNELS = ("p_up_bar", "upstream_pressure_bar")
MEASURED_SOURCES = ("LAB_CONTROLLER", "CSV_IMPORT")


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def _path():
    from .run_control import _st
    return _st().base / "studies.json"


def _load() -> list[dict]:
    p = _path()
    if not p.is_file():
        return []
    try:
        return list(json.loads(p.read_text(encoding="utf-8")).get("studies") or [])
    except (OSError, ValueError):
        return []


def _save(items: list[dict]) -> None:
    p = _path()
    tmp = p.with_suffix(".json.tmp")
    tmp.write_text(json.dumps({"studies": items}, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)


def _err(code: str, message: str, status: int = 422) -> JSONResponse:
    return JSONResponse({"error": message, "code": code}, status_code=status)


def _text(v, limit: int = 1000) -> str | None:
    s = str(v or "").strip()
    return s[:limit] or None


def _clean(body: dict) -> tuple[dict | None, str | None]:
    """A validated plan from a request body, or the reason it is refused. Every field is given in full on each save."""
    out: dict = {}
    out["title"] = _text(body.get("title"), 120)
    if not out["title"]:
        return None, "Give the study a title."
    out["research_question"] = _text(body.get("research_question"))
    if not out["research_question"]:
        return None, "State the research question the study answers."
    comp = body.get("comparison") if isinstance(body.get("comparison"), dict) else {}
    factor = comp.get("factor")
    if factor not in FACTORS:
        return None, f"The compared factor must be one of: {', '.join(FACTORS)}."
    groups, seen = [], set()
    for g in comp.get("groups") or []:
        if not isinstance(g, dict):
            return None, "Each comparison group must be an object."
        label = _text(g.get("label"), 60)
        if not label:
            return None, "Each comparison group needs a label."
        if label.lower() in seen:
            return None, f"Two comparison groups are called {label!r}."
        seen.add(label.lower())
        caps = [str(c).strip() for c in (g.get("capillary_ids") or []) if str(c).strip()]
        groups.append({"label": label, "description": _text(g.get("description"), 300),
                       "capillary_ids": caps, "coating_batch": _text(g.get("coating_batch"), 120)})
    if not groups:
        return None, "Add at least one comparison group (e.g. bare glass and SBA-15)."
    out["comparison"] = {"factor": factor, "groups": groups, "held_constant": _text(comp.get("held_constant"), 500)}
    cyc = body.get("reuse_cycles") if isinstance(body.get("reuse_cycles"), dict) else {}
    try:
        lo = int(cyc.get("min") or 1)
        hi = int(cyc["max"]) if cyc.get("max") not in (None, "") else None
    except (TypeError, ValueError):
        return None, "Reuse cycles must be whole numbers (cycle 1 is a capillary's first run)."
    if lo < 1 or (hi is not None and hi < lo):
        return None, "Reuse cycles: the first counted cycle is 1 or more, and the last is not before the first."
    out["reuse_cycles"] = {"min": lo, "max": hi}
    hold = body.get("planned_hold_min")
    try:
        hold = float(hold)
    except (TypeError, ValueError):
        return None, "Give the planned hold in minutes."
    if not 0 < hold <= 10080:
        return None, "The planned hold must be between 0 and 10080 minutes (7 days)."
    out["planned_hold_min"] = hold
    tz = body.get("time_zero") if isinstance(body.get("time_zero"), dict) else {}
    rule = tz.get("rule")
    if rule not in TIME_ZERO:
        return None, f"The time-zero rule must be one of: {', '.join(TIME_ZERO)}."
    step_id = _text(tz.get("step_id"), 60) if rule == "step_start" else None
    if rule == "step_start" and not step_id:
        return None, "Name the protocol step whose start is time zero (e.g. b3_stabilize)."
    out["time_zero"] = {"rule": rule, "step_id": step_id}
    outcomes, seen = [], set()
    for o in body.get("outcomes") or []:
        if not isinstance(o, dict):
            return None, "Each outcome must be an object."
        name = _text(o.get("name"), 80)
        if not name:
            return None, "Each outcome needs a name (e.g. hydrate onset)."
        if name.lower() in seen:
            return None, f"Two outcomes are called {name!r}."
        seen.add(name.lower())
        ev = [e for e in (o.get("evidence") or []) if e in EVIDENCE]
        if not ev or len(ev) != len(o.get("evidence") or []):
            return None, f"Outcome {name!r}: choose its required evidence from {', '.join(EVIDENCE)}."
        outcomes.append({"name": name, "evidence": sorted(set(ev), key=list(EVIDENCE).index)})
    if not outcomes:
        return None, "Add at least one outcome and the evidence it requires."
    out["outcomes"] = outcomes
    out["notes"] = _text(body.get("notes"))
    return out, None


def _runs_in(sid: str) -> list[dict]:
    from .run_control import _st
    return [c for c in _st().list_run_contexts() if ((c.get("meta") or {}).get("study") or {}).get("id") == sid]


def _with_runs(item: dict) -> dict:
    runs = _runs_in(item["id"])
    per_group: dict[str, int] = {g["label"]: 0 for g in item["comparison"]["groups"]}
    for c in runs:
        g = c["meta"]["study"].get("group")
        per_group[g] = per_group.get(g, 0) + 1
    return {**item, "runs": len(runs), "runs_per_group": per_group}


def get(sid: str) -> dict | None:
    return next((s for s in _load() if s["id"] == sid), None)


def snapshot(sid: str, group: str) -> tuple[dict | None, str | None]:
    """What a new run records about its study: the plan as it is now, its revision, and the run's group."""
    s = get(sid)
    if s is None:
        return None, f"No study called {sid}."
    if s.get("closed_utc"):
        return None, f"Study {sid} is closed to new runs."
    g = next((x for x in s["comparison"]["groups"] if x["label"] == group), None)
    if g is None:
        return None, f"Study {sid} has no group called {group!r}."
    plan = {k: s[k] for k in ("title", "research_question", "comparison", "reuse_cycles", "planned_hold_min", "time_zero", "outcomes")}
    return {"id": s["id"], "revision": s["revision"], "group": group, "plan": plan, "snapshot_utc": _now()}, None


@router.get("")
async def list_studies():
    return {"studies": [_with_runs(s) for s in sorted(_load(), key=lambda s: s.get("created_utc") or "", reverse=True)],
            "factors": FACTORS, "time_zero_rules": TIME_ZERO, "evidence_kinds": EVIDENCE}


@router.post("")
async def add_study(body: dict = Body(...)):
    sid = str(body.get("id") or "").strip()
    if not _ID.match(sid):
        return _err("invalid_id", "Give the study an id of up to 40 letters, digits, spaces, '.', '_' or '-' (e.g. SBA15-vs-glass).")
    plan, why = _clean(body)
    if why:
        return _err("invalid_study", why)
    with _lock:
        items = _load()
        if any(s["id"].lower() == sid.lower() for s in items):
            return _err("duplicate_id", f"A study called {sid} already exists.", 409)
        item = {"id": sid, **plan, "revision": 1, "created_utc": _now(), "created_by": current_actor(), "updated_utc": None,
                "closed_utc": None}
        items.append(item)
        _save(items)
    return {"study": _with_runs(item)}


@router.put("/{sid}")
async def edit_study(sid: str, body: dict = Body(...)):
    """A new revision of the plan. Runs already in the study keep the revision they were created under."""
    plan, why = _clean(body)
    if why:
        return _err("invalid_study", why)
    with _lock:
        items = _load()
        i = next((n for n, s in enumerate(items) if s["id"] == sid), None)
        if i is None:
            return _err("not_found", f"No study called {sid}.", 404)
        cur = items[i]
        used = {c["meta"]["study"].get("group") for c in _runs_in(sid)}
        gone = used - {g["label"] for g in plan["comparison"]["groups"]}
        if gone:
            return _err("group_in_use", f"Runs already belong to group(s) {', '.join(sorted(gone))}; keep those groups.", 409)
        items[i] = {**cur, **plan, "revision": cur["revision"] + 1, "updated_utc": _now(), "updated_by": current_actor()}
        _save(items)
    return {"study": _with_runs(items[i])}


@router.post("/{sid}/close")
async def close_study(sid: str, body: dict = Body(default={})):
    """Closing stops new runs joining; reopening allows them again. Runs and the plan are kept either way."""
    with _lock:
        items = _load()
        i = next((n for n, s in enumerate(items) if s["id"] == sid), None)
        if i is None:
            return _err("not_found", f"No study called {sid}.", 404)
        items[i] = {**items[i], "closed_utc": None if body.get("reopen") else _now()}
        _save(items)
    return {"study": _with_runs(items[i])}


# ---------------------------------------------------------------------------
# Readiness for quantitative analysis
# ---------------------------------------------------------------------------

def recorded(tele: dict | None, ctx: dict) -> dict | None:
    """What a run's saved telemetry holds, for readiness: valid readings per channel and the observed duration. Imported
    files are judged on their own time column; recorded runs on their recording window."""
    if not tele or not tele.get("available"):
        return None
    valid: dict[str, int] = {}
    times = []
    for s in tele.get("samples") or []:
        chans = s.get("channels")
        if isinstance(chans, dict):                                   # Lab Controller: every reading has its quality
            for ch, r in chans.items():
                if (r or {}).get("quality") == "ok" and r.get("value") is not None and not r.get("repeat"):
                    valid[ch] = valid.get(ch, 0) + 1
        else:
            for ch in ("rail_temperature_c", "upstream_pressure_bar"):
                if s.get(ch) is not None:
                    valid[ch] = valid.get(ch, 0) + 1
        t = s.get("t_run_s") if s.get("t_run_s") is not None else s.get("t_s")
        if isinstance(t, (int, float)):
            times.append(t)
    duration = None
    if ctx.get("source_mode") == "CSV_IMPORT":
        duration = (max(times) - min(times)) if len(times) > 1 else None
    else:
        a, b = ctx.get("started_utc"), ctx.get("ended_utc")
        if a and b:
            duration = (datetime.fromisoformat(b) - datetime.fromisoformat(a)).total_seconds() - float(ctx.get("paused_total_s") or 0)
    return {"valid": valid, "duration_s": duration}


def _item(iid: str, label: str, state: str, reason: str | None = None) -> dict:
    return {"id": iid, "label": label, "state": state, "reason": reason}


def analysis_readiness(ctx: dict, *, events: list[dict] | None = None, evidence_counts: dict | None = None,
                       telemetry: dict | None = None) -> dict:
    """Whether a run can enter quantitative analysis, item by item. States: ok, missing (will not be met as recorded),
    pending (cannot be judged until the run has recorded or ended). Telemetry and evidence are passed in by the caller."""
    from . import gauge
    st = (ctx.get("meta") or {}).get("study")
    if not st:
        return {"ready": False, "study": None, "items": [_item(
            "study", "Part of a study plan", "missing",
            "Exploratory run: it was not created in a study group, so it is recorded but not used in quantitative comparisons.")]}
    plan, group_label = st["plan"], st["group"]
    group = next((g for g in plan["comparison"]["groups"] if g["label"] == group_label), {})
    status = ctx["status"]
    started, ended = ctx.get("started_utc") is not None, status in ("ended", "interrupted")
    items = [_item("study", "Part of a study plan", "ok", None)]

    src = ctx["source_mode"]
    items.append(_item("measured", "Measured readings (not simulation)", "ok" if src in MEASURED_SOURCES else "missing",
                       None if src in MEASURED_SOURCES else "Simulated readings are for practice and testing; they never enter a comparison."))

    cap = (ctx.get("meta") or {}).get("capillary") or {}
    if not cap.get("registry_id"):
        items.append(_item("capillary", "Registered capillary", "missing",
                           "The run's capillary is not in the registry, so its coating and reuse cycle are unknown."))
    else:
        allowed = group.get("capillary_ids") or []
        ok = not allowed or cap["registry_id"] in allowed
        items.append(_item("capillary", "Capillary planned for this group", "ok" if ok else "missing",
                           None if ok else f"{cap['registry_id']} is not one of the group's capillaries ({', '.join(allowed)})."))
        batch = group.get("coating_batch")
        if batch:
            got = cap.get("coating_batch")
            ok = (got or "").strip().lower() == batch.strip().lower()
            items.append(_item("coating_batch", f"Coating batch {batch}", "ok" if ok else "missing",
                               None if ok else f"The capillary records batch {got!r}." if got else
                               "The capillary's registry entry records no coating batch."))
        cyc, rc = cap.get("cycle"), plan["reuse_cycles"]
        ok = cyc is not None and cyc >= rc["min"] and (rc["max"] is None or cyc <= rc["max"])
        span = f"{rc['min']}–{rc['max']}" if rc["max"] is not None else f"{rc['min']} or later"
        items.append(_item("cycle", f"Reuse cycle within {span}", "ok" if ok else "missing",
                           None if ok else f"This is use {cyc} of the capillary." if cyc is not None else "The reuse cycle was not recorded."))

    tz = plan["time_zero"]
    if tz["rule"] == "step_start":
        steps = [s.get("id") for s in ctx["template_snapshot"].get("steps") or []]
        sid = tz["step_id"]
        if sid not in steps:
            items.append(_item("time_zero", f"Time zero: start of step {sid}", "missing",
                               f"The run's protocol ({ctx['template_snapshot']['template'].get('id')}) has no step {sid}."))
        else:
            idx = steps.index(sid)
            # the first step is entered when the run starts; later ones by a step change to that index
            seen = (idx == 0 and started) or any(e["kind"] == "step_changed" and e.get("step_index") == idx for e in events or [])
            items.append(_item("time_zero", f"Time zero: start of step {sid}", "ok" if seen else "pending" if not ended else "missing",
                               None if seen else "Recorded when the run reaches that step." if not ended else "The run never reached that step."))
    elif tz["rule"] == "stability_zone_entry":
        gas_ok = not (ctx.get("meta") or {}).get("gas_assumed")
        items.append(_item("time_zero", "Time zero: entry into the stability zone", "ok" if gas_ok else "missing",
                           None if gas_ok else "The run names no guest gas, so its equilibrium curve (and time zero) is assumed."))
    else:
        items.append(_item("time_zero", "Time zero: run start", "ok" if started else "pending",
                           None if started else "Set when the run starts."))

    need = plan["planned_hold_min"] * 60
    dur = (telemetry or {}).get("duration_s")
    if not ended:
        items.append(_item("hold", f"Observed for the planned hold ({plan['planned_hold_min']:g} min)", "pending",
                           "Judged when the run ends."))
    else:
        ok = dur is not None and dur >= need
        items.append(_item("hold", f"Observed for the planned hold ({plan['planned_hold_min']:g} min)", "ok" if ok else "missing",
                           None if ok else f"Recorded {dur / 60:.1f} min; a result without onset would be censored before the planned hold."
                           if dur is not None else "No recorded duration."))

    counts = evidence_counts or {}
    valid = (telemetry or {}).get("valid") or {}

    def have(kind: str) -> bool:
        if kind == "raman_spectra":
            return counts.get("raman", 0) > 0
        if kind == "microscope_images":
            return counts.get("images", 0) > 0
        if kind == "pressure_record" and gauge.pressure(events or [])[0]:
            return True                                                 # read by eye from a gauge that qualifies
        ids = TEMPERATURE_CHANNELS if kind == "temperature_record" else PRESSURE_CHANNELS
        return any(valid.get(c, 0) > 0 for c in ids)

    for o in plan["outcomes"]:
        for kind in o["evidence"]:
            ok = have(kind)
            items.append(_item(f"evidence:{o['name']}:{kind}", f"{o['name']}: {EVIDENCE[kind]}",
                               "ok" if ok else "pending" if not ended else "missing",
                               None if ok else "None recorded yet." if not ended else "None was recorded with this run."))
    ready = all(i["state"] == "ok" for i in items)
    return {"ready": ready, "study": {"id": st["id"], "revision": st["revision"], "group": group_label,
                                      "title": plan["title"]}, "items": items}
