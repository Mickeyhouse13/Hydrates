"""Run Review: the reviewer's verdict on each outcome of a run, made against the run's own evidence on one time axis.

A run's outcomes come from its study plan (each with the evidence it requires); a run outside any study has one outcome,
"hydrate onset". For each outcome the reviewer records one of four verdicts, always with a reason and at least one link to
the underlying evidence (a spectrum, a microscope frame, a run event or a moment in the telemetry):

  onset_confirmed  the outcome was observed. The record names the first positive observation, how it was detected (Raman-
                   supported, an optical candidate, or a front first seen entering the field of view), the reviewer's
                   confidence and method, and the last usable NEGATIVE observation before it when there is one: the onset
                   lies between the two (interval-censored). Without a named negative the lower bound is unknown and stays so.
  no_onset         explicitly confirmed not observed through the last usable observation, which is named: right-censored there
  inconclusive     the evidence cannot decide it, with its category (frost or fog, visibility loss, missing frames, ambiguous
                   spectra, timing uncertainty, other)
  invalid          the run cannot answer it, with the analyses it affects (detectable onset, front propagation rate, measured
                   subcooling); the run stays available for the others

Rejecting an automatic candidate is its own review action (``candidate_rejected``): it records why the candidate is not an
onset, but it is not an outcome. The run is not counted as right-censored until a separate no-onset verdict says so.

Reviews are appended, never edited: the latest outcome verdict is the current one and every record stays as history, with who
and when and its revision number. Records made under the earlier rules (rule version 1) stay readable; where they lack what
the current rules require they are shown as "needs review". The automatic onset (onset.py) is shown as a suggestion only; a review never changes it and it never changes a
review.

Everything is placed on one clock: absolute UTC (unix seconds). Spectra and frames use their acquisition time (or, when
that is all there is, the time their file arrived, which is flagged); telemetry uses its source timestamp, or run start plus
its run time."""
from __future__ import annotations

import json
from datetime import datetime, timezone

from fastapi import APIRouter, Body

from . import portal_api as pa
from .identity import current_actor

router = APIRouter(prefix="/api/run-review")

VERDICTS = {
    "onset_confirmed": "Onset confirmed",
    "no_onset": "No onset through the last usable observation",
    "inconclusive": "Inconclusive",
    "invalid": "Invalid for this outcome",
}
ACTIONS = {"candidate_rejected": "Automatic candidate rejected (not an outcome)"}
RULE_VERSION = 2
DETECTION = {"raman": "Raman-supported detection", "optical_candidate": "Optical candidate (microscope, not Raman-confirmed)",
             "front_entered_fov": "Front first seen entering the field of view (formed elsewhere: lower bound unknown)"}
CONFIDENCE = {"high": "High", "moderate": "Moderate", "low": "Low"}
INCONCLUSIVE = {"frost_or_fog": "Frost or fog on the view", "visibility_loss": "Loss of visibility", "missing_frames": "Missing frames",
                "ambiguous_spectra": "Ambiguous spectra", "timing_uncertain": "Uncertain timing", "other": "Other"}
AFFECTS = {"detectable_onset": "Detectable onset", "front_propagation_rate": "Front propagation rate",
           "measured_subcooling": "Measured subcooling and matched-condition kinetics"}
DEFAULT_OUTCOMES = [{"name": "hydrate onset", "evidence": ["raman_spectra", "temperature_record"]}]
LINK_KINDS = ("spectrum", "frame", "event", "moment")
MAX_POINTS = 1500
TEMPERATURE = {"LAB_CONTROLLER": ("te_control_temp_c", "Copper cold-block temperature (TE MP-2444)")}
PRESSURE = {"LAB_CONTROLLER": ("p_up_bar", "Reactor pressure, upstream")}


def _iso(t: float | None) -> str | None:
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec="milliseconds") if isinstance(t, (int, float)) else None


def _unix(iso: str | None) -> float | None:
    ms = pa._parse_ms(iso)
    return ms / 1000 if ms is not None else None


def _path(exp):
    return pa._st()._exp_dir(exp.id) / "outcome_reviews.json"


def _load(exp) -> list[dict]:
    try:
        return list(json.loads(_path(exp).read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return []


def _outcomes(ctx: dict | None) -> list[dict]:
    st = ((ctx or {}).get("meta") or {}).get("study")
    return [dict(o) for o in st["plan"]["outcomes"]] if st else [dict(o) for o in DEFAULT_OUTCOMES]


def _reduce(points: list[tuple[float, float]]) -> list[list[float]]:
    if len(points) <= MAX_POINTS:
        return [[t, v] for t, v in points]
    step = len(points) / MAX_POINTS
    return [[points[int(i * step)][0], points[int(i * step)][1]] for i in range(MAX_POINTS)] + [[points[-1][0], points[-1][1]]]


EXTRA = (("block_temperature", "stage_block_surface_c", "Block surface temperature (stage PT1000)", "°C"),
         ("humidity", "enclosure_rh_pct", "Enclosure relative humidity", "%"),
         ("dew_point", "enclosure_dewpoint_c", "Enclosure dew point", "°C"),
         ("purge_flow", "purge_slpm", "Dry-air purge flow", "SLPM"))
PURGE_EVENTS = ("purge_valve", "purge_command", "purge_flow_confirmed", "purge_fault", "purge_fault_cleared", "purge_mode",
                "purge_ready_to_cool")


def gaps(points, floor_s: float = 3.0) -> list[list[float]]:
    """Gaps in a channel: an interval longer than max(3 x its median interval, floor_s) with no valid reading."""
    ts = [p[0] for p in points]
    if len(ts) < 3:
        return []
    d = sorted(b - a for a, b in zip(ts, ts[1:]))
    lim = max(3 * d[len(d) // 2], floor_s)
    return [[a, b] for a, b in zip(ts, ts[1:]) if b - a > lim]


def channel_points(exp, ctx, channel: str, t=None) -> list[tuple[float, float]]:
    """Every valid reading of one channel on the absolute clock, at full resolution (quality ok on Lab Controller runs)."""
    t = t or pa._telemetry(exp, ctx)
    if not t.get("available"):
        return []
    lab = t.get("source_mode") == "LAB_CONTROLLER"
    start = _unix((ctx or {}).get("started_utc"))
    out = []
    for s in t["samples"]:
        when = _unix(s.get("source_timestamp_utc")) if s.get("source_timestamp_utc") else (
            start + s["t_run_s"] if start is not None and s.get("t_run_s") is not None else None)
        if when is None:
            continue
        if lab:
            ch = (s.get("channels") or {}).get(channel) or {}
            v = ch.get("value") if ch.get("quality") == "ok" else None
        else:
            v = s.get(channel)
        if isinstance(v, (int, float)):
            out.append((when, float(v)))
    return sorted(out)


def temperature_channel(mode: str | None) -> tuple[str, str, str]:
    """(channel, label, measurement location) of the temperature a run's onset is judged against."""
    if mode == "LAB_CONTROLLER":
        return ("te_control_temp_c", "Copper cold-block temperature (TE MP-2444)",
                "TE controller sensor in the copper cold block, below the capillary (not the fluid)")
    return ("rail_temperature_c", "Rail temperature", "stage rail sensor (not the fluid)")


def _gauge_series(ctx, out: dict) -> None:
    """Pressure read by eye, when no sensor recorded it: separate readings (kind ``readings``), never a continuous trace."""
    from . import gauge
    rows = gauge.readings(pa._st().list_run_events(ctx["run_id"])) if ctx else []
    if rows:
        out["pressure"] = {"label": gauge.LABEL, "unit": "bar", "kind": "readings", "gaps": [], "points": [[r["t"], r["bar_abs"]] for r in rows],
                           "uncertainty_bar": max(r["uncertainty_bar"] for r in rows),
                           "reference_only": sorted({w for r in rows for w in r["reference_only"]})}


def _series(exp, ctx) -> dict:
    """Temperature and reactor pressure on the absolute clock. ISCO pump pressure is not reactor pressure and is not used."""
    t = pa._telemetry(exp, ctx)
    out = {"temperature": {"label": None, "unit": "°C", "points": []}, "pressure": {"label": None, "unit": "bar", "points": []},
           "available": bool(t.get("available")), "reason": t.get("reason")}
    if not t.get("available"):
        return out
    mode = t.get("source_mode")
    lab = mode == "LAB_CONTROLLER"
    start = _unix((ctx or {}).get("started_utc"))
    tc, tl = TEMPERATURE.get(mode, ("rail_temperature_c", "Rail temperature"))
    pc, pl = PRESSURE.get(mode, ("upstream_pressure_bar", "Reactor pressure, upstream"))
    temps, press = [], []
    for s in t["samples"]:
        when = _unix(s.get("source_timestamp_utc")) if s.get("source_timestamp_utc") else (
            start + s["t_run_s"] if start is not None and s.get("t_run_s") is not None else None)
        if when is None:
            continue
        if lab:
            ch = s.get("channels") or {}
            tv = (ch.get(tc) or {}).get("value") if (ch.get(tc) or {}).get("quality") == "ok" else None
            pv = (ch.get(pc) or {}).get("value") if (ch.get(pc) or {}).get("quality") == "ok" else None
        else:
            tv, pv = s.get(tc), s.get(pc)
        if isinstance(tv, (int, float)):
            temps.append((when, float(tv)))
        if isinstance(pv, (int, float)):
            press.append((when, float(pv)))
    temps, press = sorted(temps), sorted(press)
    out["temperature"].update({"label": tl, "points": _reduce(temps), "gaps": gaps(temps),
                               "location": temperature_channel(mode)[2]})
    out["pressure"].update({"label": pl if press else None, "points": _reduce(press), "gaps": gaps(press),
                            **({} if press else {"reason": "No reactor pressure was recorded with this run."})})
    if not press:
        _gauge_series(ctx, out)
    out["extra"] = []
    for key, ch, label, unit in EXTRA:                                 # shown when recorded: fog, frost and purge diagnosis
        pts = channel_points(exp, ctx, ch, t) if lab else []
        if pts:
            out["extra"].append({"key": key, "channel": ch, "label": label, "unit": unit, "points": _reduce(pts), "gaps": gaps(pts)})
    out["time_basis"] = ("Lab Controller host read time (UTC) of each reading" if lab
                         else "each sample's source timestamp, or run start plus its run time")
    return out


def _observations(exp) -> tuple[list[dict], list[dict]]:
    spectra, frames = [], []
    for e in pa._evidence(exp.id):
        t = _unix(e.get("acquired_utc"))
        item = {"id": e["id"], "t": t, "utc": e.get("acquired_utc"), "time_basis": e.get("acquisition_timestamp_source"),
                "arrival_time_only": bool(e.get("arrival_time_only")), "file": e["file"], "origin": e.get("origin"),
                "sample_location": e.get("sample_location")}
        (spectra if e["kind"] == "raman" else frames).append(item)
    key = lambda x: (x["t"] is None, x["t"] or 0)
    return sorted(spectra, key=key), sorted(frames, key=key)


def _events(exp, ctx) -> list[dict]:
    out = []
    if ctx:
        for e in pa._st().list_run_events(ctx["run_id"]):
            detail = e.get("detail") if isinstance(e.get("detail"), dict) else {}
            out.append({"id": f"run:{e['id']}", "t": _unix(e["ts_utc"]), "utc": e["ts_utc"], "kind": e["kind"],
                        "label": e["kind"].replace("_", " "), "step_index": e.get("step_index"),
                        "category": "purge" if e["kind"] in PURGE_EVENTS else "gap" if e["kind"] in ("data_gap", "data_resumed") else "run",
                        "time_basis": detail.get("time_basis") or "logged by the app when it happened"})
    for a in pa._st().list_annotations(exp.id):
        ts = a.get("created_utc")
        out.append({"id": f"note:{a['id']}", "t": _unix(ts), "utc": ts, "kind": a["kind"], "category": "note",
                    "label": (a.get("text") or "")[:120] or a["kind"], "time_basis": "when the note was written"})
    return sorted((e for e in out if e["t"] is not None), key=lambda e: e["t"])


def _automatic(key: str) -> dict | None:
    """The automatic onset, as a suggestion. None when the run has no spectra to judge from."""
    from .onset import run_onset
    try:
        r = run_onset(key)
    except Exception:                                                   # a suggestion must never break the review page
        return {"available": False, "reason": "The automatic onset could not be computed for this run."}
    if r is None or not r.get("tracks"):
        return {"available": False, "reason": "No Raman spectra with acquisition times to judge from."}
    a = r["auto"]
    if a.get("found"):
        return {"available": True, "found": True, "t": a["t"], "utc": a["utc"], "evidence_id": a["evidence_id"],
                "bracket_from_utc": a.get("bracket_from_utc"), "confidence": a.get("confidence"), "flags": a.get("flags") or []}
    return {"available": True, "found": False, "candidate": a.get("candidate"),
            "last_spectrum_utc": r.get("last_spectrum_utc")}


def is_outcome_verdict(r: dict) -> bool:
    return r.get("verdict") in VERDICTS


def current(reviews: list[dict], outcome: str) -> dict | None:
    """The current verdict on an outcome: its latest outcome verdict. A candidate rejection is not one, and neither is an invalid
    verdict scoped only to other analyses (front rate, measured subcooling): those restrict those analyses, not the onset."""
    mine = [r for r in reviews if r.get("outcome") == outcome and is_outcome_verdict(r)
            and not (r["verdict"] == "invalid" and r.get("affects") and "detectable_onset" not in r["affects"])]
    return mine[-1] if mine else None


def legacy_gaps(r: dict | None) -> list[str]:
    """What a verdict recorded under earlier rules lacks under the current ones (empty when it meets them)."""
    if r is None or (r.get("rule_version") or 1) >= RULE_VERSION:
        return []
    v, miss = r["verdict"], []
    if v == "onset_confirmed":
        miss += ["how the onset was detected", "the reviewer's confidence and method",
                 "the last usable negative observation (the lower bound was taken from the previous observation, unconfirmed)"]
    elif v == "no_onset":
        miss.append("an explicit confirmation of no onset through the last usable observation")
    elif v == "inconclusive":
        miss.append("the category of what made it inconclusive")
    elif v == "invalid":
        miss.append("which analyses the invalidity affects")
    return miss


def invalid_scope(reviews: list[dict], outcome: str) -> tuple[set[str], dict | None]:
    """The analyses the latest invalid verdict on this outcome affects (all of them for a record from before rule 2)."""
    inv = [r for r in reviews if r.get("outcome") == outcome and r.get("verdict") == "invalid"]
    if not inv:
        return set(), None
    r = inv[-1]
    return set(r.get("affects") or AFFECTS), r


def status_of(outcomes: list[dict], reviews: list[dict]) -> str:
    names = {o["name"] for o in outcomes}
    cur = {n: current(reviews, n) for n in names}
    done = {n for n, r in cur.items() if r is not None} | {r["outcome"] for r in reviews if r.get("verdict") == "invalid" and r.get("outcome") in names}
    if any(legacy_gaps(r) for r in cur.values()):
        return "needs_review"
    return "reviewed" if done == names else "partly_reviewed" if done else "not_reviewed"


def review_status(exp, ctx) -> str:
    return status_of(_outcomes(ctx), _load(exp))


def bundle(key: str) -> dict | None:
    exp, ctx = pa._resolve(key)
    if exp is None:
        return None
    spectra, frames = _observations(exp)
    series = _series(exp, ctx)
    events = _events(exp, ctx)
    reviews = _load(exp)
    outcomes = _outcomes(ctx)
    for o in outcomes:
        mine = [r for r in reviews if r["outcome"] == o["name"]]
        o["current"] = current(reviews, o["name"])
        o["needs_review"] = legacy_gaps(o["current"])
        o["rejections"] = [r for r in mine if r.get("verdict") == "candidate_rejected"]
        scope, inv = invalid_scope(reviews, o["name"])
        o["restrictions"] = {"affects": sorted(scope), "record": inv} if inv else None
        o["history"] = [{**r, "revision": r.get("revision") or i + 1} for i, r in enumerate(mine)]
    times = [p[0] for s in (series["temperature"], series["pressure"], *series.get("extra", [])) for p in s["points"]] + \
            [x["t"] for x in spectra + frames + events if x["t"] is not None]
    start, end = _unix((ctx or {}).get("started_utc")), _unix((ctx or {}).get("ended_utc"))
    lo = min([t for t in times + [start] if t is not None], default=None)
    hi = max([t for t in times + [end] if t is not None], default=None)
    st = ((ctx or {}).get("meta") or {}).get("study")
    return {"key": (ctx or {}).get("run_id") or exp.id, "run_id": (ctx or {}).get("run_id"), "experiment_id": exp.id,
            "name": (ctx or {}).get("name") or exp.title, "status": (ctx or {}).get("status") or exp.status,
            "study": {"id": st["id"], "group": st["group"], "revision": st["revision"], "title": st["plan"]["title"]} if st else None,
            "axis": {"from_t": lo, "to_t": hi, "from_utc": _iso(lo), "to_utc": _iso(hi), "run_start_t": start, "run_end_t": end,
                     "clock": "UTC. Spectra and frames at their acquisition time (or file arrival, where flagged); telemetry at its "
                              "source time, or run start plus its run time."},
            "series": series, "spectra": spectra, "frames": frames, "events": events,
            "automatic": _automatic(key), "outcomes": outcomes, "verdicts": VERDICTS, "actions": ACTIONS,
            "choices": {"detection": DETECTION, "confidence": CONFIDENCE, "inconclusive": INCONCLUSIVE, "affects": AFFECTS},
            "rule_version": RULE_VERSION,
            "sources": _sources(series, spectra, frames, events),
            "review_status": status_of(outcomes, reviews)}


def _sources(series: dict, spectra: list[dict], frames: list[dict], events: list[dict]) -> list[dict]:
    """The time basis of each evidence source, and how many of its items rest on each basis."""
    def basis_count(items):
        out: dict[str, int] = {}
        for x in items:
            b = "no acquisition time" if x["t"] is None else "file arrival time only" if x["arrival_time_only"] else (x.get("time_basis") or "acquisition time")
            out[b] = out.get(b, 0) + 1
        return [{"basis": k, "n": v} for k, v in out.items()]
    rows = [{"source": "telemetry", "label": "Telemetry", "bases": [{"basis": series.get("time_basis") or "not recorded", "n": len(series["temperature"]["points"])}],
             "gaps": len(series["temperature"].get("gaps") or []) + len(series["pressure"].get("gaps") or [])},
            {"source": "spectra", "label": "Raman spectra", "bases": basis_count(spectra)},
            {"source": "frames", "label": "Microscope frames", "bases": basis_count(frames)}]
    ev: dict[str, int] = {}
    for e in events:
        ev[e["time_basis"]] = ev.get(e["time_basis"], 0) + 1
    rows.append({"source": "events", "label": "Operator and run events", "bases": [{"basis": k, "n": v} for k, v in ev.items()]})
    return rows


@router.get("/runs/{key}")
async def get_review(key: str):
    out = bundle(key)
    return out if out is not None else pa._not_found(key)


def _observation(exp, ident: str | None) -> tuple[dict | None, str | None]:
    spectra, frames = _observations(exp)
    for kind, items in (("spectrum", spectra), ("frame", frames)):
        for i, item in enumerate(items):
            if item["id"] == ident:
                return {"kind": kind, **item, "previous_t": next((x["t"] for x in reversed(items[:i]) if x["t"] is not None), None)}, None
    return None, "Name a spectrum or microscope frame saved with this run."


@router.post("/runs/{key}/outcomes")
async def record_review(key: str, body: dict = Body(...)):
    exp, ctx = pa._resolve(key)
    if exp is None:
        return pa._not_found(key)
    outcome = str(body.get("outcome") or "")
    if outcome not in {o["name"] for o in _outcomes(ctx)}:
        return pa._err("unknown_outcome", f"This run has no outcome called {outcome!r}.", 422)
    verdict = body.get("verdict")
    if verdict not in VERDICTS and verdict not in ACTIONS:
        return pa._err("invalid_verdict", f"The verdict must be one of: {', '.join([*VERDICTS, *ACTIONS])}.", 422)
    reason = str(body.get("reason") or "").strip()
    if not reason:
        return pa._err("reason_required", "Give the reason for this verdict.", 422)
    spectra, frames = _observations(exp)
    ids = {"spectrum": {x["id"] for x in spectra}, "frame": {x["id"] for x in frames},
           "event": {e["id"] for e in _events(exp, ctx)}}
    links = []
    for ln in body.get("links") or []:
        kind = (ln or {}).get("kind")
        if kind not in LINK_KINDS:
            return pa._err("invalid_link", f"A link is to a {', '.join(LINK_KINDS)}.", 422)
        if kind == "moment":
            t = ln.get("t")
            if not isinstance(t, (int, float)):
                return pa._err("invalid_link", "A link to a moment needs its time.", 422)
            links.append({"kind": kind, "t": float(t), "utc": _iso(float(t)), "label": str(ln.get("label") or "")[:120] or None})
        else:
            if ln.get("id") not in ids[kind]:
                return pa._err("invalid_link", f"No {kind} {ln.get('id')!r} is saved with this run.", 422)
            links.append({"kind": kind, "id": ln["id"]})
    if not links:
        return pa._err("links_required", "Link the evidence the verdict rests on (a spectrum, frame, event or moment).", 422)
    rec = {"outcome": outcome, "verdict": verdict, "reason": reason[:2000], "links": links,
           "utc": datetime.now(timezone.utc).isoformat(), "actor": current_actor(),
           "study": (((ctx or {}).get("meta") or {}).get("study") or {}).get("id"), "rule_version": RULE_VERSION}

    def place(field: str, what: str):
        obs, why = _observation(exp, body.get(field))
        if obs is None:
            return None, pa._err(f"{field}_required", f"{what}: {why}", 422)
        if obs["t"] is None:
            return None, pa._err("no_time", "That observation has no time, so it cannot place the outcome.", 422)
        return {"kind": obs["kind"], "id": obs["id"], "t": obs["t"], "utc": obs["utc"], "arrival_time_only": obs["arrival_time_only"]}, None

    def link_obs(o: dict):
        kind = "spectrum" if o["kind"] == "spectrum" else "frame"
        if not any(ln.get("kind") == kind and ln.get("id") == o["id"] for ln in links):
            links.append({"kind": kind, "id": o["id"]})

    if verdict == "onset_confirmed":
        det, conf = body.get("detection"), body.get("confidence")
        method = str(body.get("method") or "").strip()
        if det not in DETECTION:
            return pa._err("detection_required", f"Say how the onset was detected: {', '.join(DETECTION)}.", 422)
        if conf not in CONFIDENCE:
            return pa._err("confidence_required", f"Give the confidence: {', '.join(CONFIDENCE)}.", 422)
        if not method:
            return pa._err("method_required", "Describe the method (e.g. O-H band ratio change in spectra; dark front in frames).", 422)
        pos, err = place("onset_observation", "The first positive observation")
        if err:
            return err
        neg = None
        if body.get("last_negative_observation"):
            neg, err = place("last_negative_observation", "The last usable negative observation")
            if err:
                return err
            if neg["t"] >= pos["t"]:
                return pa._err("negative_after_positive", "The last negative observation must come before the first positive one.", 422)
            link_obs(neg)
        link_obs(pos)
        rec.update({"detection": det, "confidence": conf, "method": method[:300], "onset_observation": pos,
                    "last_negative_observation": neg})
        rec["bracket"] = {"from_t": neg["t"] if neg else None, "from_utc": neg["utc"] if neg else None, "to_t": pos["t"], "to_utc": pos["utc"],
                          "lower_bound": "last usable negative observation" if neg else "unknown",
                          "note": "between the last usable negative observation and the first positive one" if neg
                          else "no usable negative observation was named: the lower bound is unknown (the onset is at or before this one)"}
        if det == "front_entered_fov":
            rec["bracket"]["note"] += "; the front formed outside the field of view, so this is when it arrived, not where it began"
    elif verdict == "no_onset":
        if body.get("confirm_no_onset") is not True:
            return pa._err("confirmation_required", "Confirm explicitly that no onset was seen through the last usable observation.", 422)
        last, err = place("last_usable_observation", "The last usable observation")
        if err:
            return err
        link_obs(last)
        rec.update({"confirmed_no_onset": True, "last_usable_observation": last,
                    "censored_at": {"t": last["t"], "utc": last["utc"], "evidence": {"kind": last["kind"], "id": last["id"]}}})
    elif verdict == "inconclusive":
        cat = body.get("category")
        if cat not in INCONCLUSIVE:
            return pa._err("category_required", f"Say what made it inconclusive: {', '.join(INCONCLUSIVE)}.", 422)
        rec["category"] = cat
    elif verdict == "invalid":
        aff = body.get("affects")
        if not isinstance(aff, list) or not aff or any(x not in AFFECTS for x in aff):
            return pa._err("affects_required", f"Name the analyses this makes invalid: {', '.join(AFFECTS)}.", 422)
        rec["affects"] = sorted(set(aff), key=list(AFFECTS).index)
    else:                                                               # candidate_rejected
        cand, err = place("candidate_observation", "The rejected candidate")
        if err:
            return err
        cat = body.get("category")
        if cat is not None and cat not in INCONCLUSIVE:
            return pa._err("invalid_category", f"The category is one of: {', '.join(INCONCLUSIVE)}.", 422)
        link_obs(cand)
        rec.update({"candidate_observation": cand, "category": cat,
                    "note": "A rejected candidate is not an outcome: the run is not right-censored until a no-onset verdict is recorded."})
    reviews = _load(exp)
    rec["revision"] = sum(1 for r in reviews if r.get("outcome") == outcome) + 1
    reviews.append(rec)
    p = _path(exp)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(reviews, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)
    return bundle(key)
