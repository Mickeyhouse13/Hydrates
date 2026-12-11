"""Run Review: the reviewer's verdict on each outcome of a run, made against the run's own evidence on one time axis.

A run's outcomes come from its study plan (each with the evidence it requires); a run outside any study has one outcome,
"hydrate onset". For each outcome the reviewer records one of four verdicts, always with a reason and at least one link to
the underlying evidence (a spectrum, a microscope frame, a run event or a moment in the telemetry):

  onset_confirmed  the outcome was observed; the first observation showing it is named, and the true onset lies between the
                   previous observation of the same kind and that one (interval-censored, as induction statistics need)
  no_onset         not observed through the last usable observation, which is named: the run is right-censored there
  inconclusive     the evidence cannot decide it (e.g. ice possible, a gap across the window, poor spectra)
  invalid          the run cannot answer this outcome at all (e.g. wrong capillary, leak, broken probe)

Reviews are appended, never edited: the latest one is the current verdict and the earlier ones stay as history, with who
and when. The automatic onset (onset.py) is shown as a suggestion only; a review never changes it and it never changes a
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
    out["temperature"].update({"label": tl, "points": _reduce(sorted(temps))})
    out["pressure"].update({"label": pl if press else None, "points": _reduce(sorted(press)),
                            **({} if press else {"reason": "No reactor pressure was recorded with this run."})})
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
            out.append({"id": f"run:{e['id']}", "t": _unix(e["ts_utc"]), "utc": e["ts_utc"], "kind": e["kind"],
                        "label": e["kind"].replace("_", " "), "step_index": e.get("step_index")})
    for a in pa._st().list_annotations(exp.id):
        ts = a.get("created_utc")
        out.append({"id": f"note:{a['id']}", "t": _unix(ts), "utc": ts, "kind": a["kind"],
                    "label": (a.get("text") or "")[:120] or a["kind"]})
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


def status_of(outcomes: list[dict], reviews: list[dict]) -> str:
    names = {o["name"] for o in outcomes}
    done = {r["outcome"] for r in reviews if r["outcome"] in names}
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
        o["current"] = mine[-1] if mine else None
        o["history"] = mine
    times = [p[0] for s in (series["temperature"], series["pressure"]) for p in s["points"]] + \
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
            "automatic": _automatic(key), "outcomes": outcomes, "verdicts": VERDICTS,
            "review_status": status_of(outcomes, reviews)}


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
    if verdict not in VERDICTS:
        return pa._err("invalid_verdict", f"The verdict must be one of: {', '.join(VERDICTS)}.", 422)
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
           "study": (((ctx or {}).get("meta") or {}).get("study") or {}).get("id")}
    if verdict in ("onset_confirmed", "no_onset"):
        field = "onset_observation" if verdict == "onset_confirmed" else "last_usable_observation"
        obs, why = _observation(exp, body.get(field))
        if obs is None:
            return pa._err(f"{field}_required", ("The first observation showing the onset: " if verdict == "onset_confirmed"
                                                  else "The last usable observation: ") + why, 422)
        if obs["t"] is None:
            return pa._err("no_time", "That observation has no time, so it cannot place the outcome.", 422)
        rec[field] = {"kind": obs["kind"], "id": obs["id"], "t": obs["t"], "utc": obs["utc"],
                      "arrival_time_only": obs["arrival_time_only"]}
        if verdict == "onset_confirmed":
            rec["bracket"] = {"from_t": obs["previous_t"], "from_utc": _iso(obs["previous_t"]), "to_t": obs["t"], "to_utc": obs["utc"],
                              "note": "between the previous observation of the same kind and this one" if obs["previous_t"] is not None
                              else "no earlier observation of this kind: the onset is at or before this one"}
        else:
            rec["censored_at"] = {"t": obs["t"], "utc": obs["utc"]}
    reviews = _load(exp)
    reviews.append(rec)
    p = _path(exp)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(reviews, indent=1, ensure_ascii=False), encoding="utf-8")
    tmp.replace(p)
    return bundle(key)
