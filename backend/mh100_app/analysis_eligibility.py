"""Analysis eligibility: the single rule for which results a run supports, used by Run Review, the analysis tabs, study cohorts
and exports alike. Computed from the run's saved records each time; never stored as a verdict of its own.

Three results are judged independently, so a run can qualify for one and not another:

  detectable_onset         a reviewed onset (an interval between the last usable negative and first positive observation, or
                           a right-censor at the last usable observation, explicitly confirmed). Needs usable evidence and a
                           Run Review verdict under the current rules. Pressure and temperature are NOT required.
  front_propagation_rate   a saved front fit with a compatible pixel calibration, timestamped frames, an operator-defined
                           capillary axis and a usable fit interval. Does not need the induction time.
  measured_subcooling      verified absolute reactor pressure (recorded, or read by eye from a gauge that qualifies: gauge.py),
                           a temperature labelled by where it is measured, continuous
                           coverage of both over the analysis window, and a gas-specific equilibrium model with its version.

Two more entries are derived from those: induction_statistics (a detectable onset, a protocol-defined time zero and measured
subcooling: what reviewed kinetics comparisons use) and planning_estimate (declared pressure and modelled values, carried
with their provenance and never presented as measurements).

Each entry has a status (eligible, not_eligible or needs_review), reason codes with a plain explanation and the evidence
they point to, and the rule version. Being ready to record (run readiness, studies.py) is a separate question.

Study cohorts default to completed, reviewed runs from experimental sources; simulated runs stay visibly labelled and can be
included for testing. ISCO pump pressure is its own channel and is never reactor pressure."""
from __future__ import annotations

import statistics

from fastapi import APIRouter

from . import portal_api as pa

router = APIRouter(prefix="/api/portal")

RULE_VERSION = "eligibility-3"       # 3: pressure read by eye from a qualifying gauge counts as measured
REVIEW_OUTCOME = "hydrate onset"
EXPERIMENTAL_SOURCES = {"LAB_CONTROLLER": "Lab Controller", "CSV_IMPORT": "Imported instrument data"}
COMPLETED = "ended"
LABELS = {
    "detectable_onset": "Detectable onset",
    "front_propagation_rate": "Front propagation rate",
    "measured_subcooling": "Measured subcooling and matched-condition kinetics",
    "induction_statistics": "Induction-time statistics (reviewed)",
    "planning_estimate": "Planning estimate (declared or modelled inputs)",
}
OUTCOMES = ("detectable_onset", "front_propagation_rate", "measured_subcooling")


def _r(code: str, text: str, evidence: list[dict] | None = None) -> dict:
    return {"code": code, "text": text, "evidence": evidence or []}


def _item(key: str, status: str, reasons: list[dict], **extra) -> dict:
    return {"analysis": key, "label": LABELS[key], "status": status, "eligible": status == "eligible",
            "codes": [r["code"] for r in reasons], "reasons": reasons, "rule_version": RULE_VERSION, **extra}


def _status(reasons: list[dict], needs_review: bool = False) -> str:
    return "needs_review" if needs_review else "not_eligible" if reasons else "eligible"


def explain(item: dict) -> str:
    """The plain-language reason an entry is not eligible, as one line (for exclusion lists)."""
    return "; ".join(r["text"] for r in item["reasons"]) or item["status"].replace("_", " ")


def _evidence_state(exp) -> dict:
    """Usable vs unusable evidence: spectra that could not be read, and spectra or frames without an acquisition time."""
    ev = pa._evidence(exp.id)
    spectra = [e for e in ev if e["kind"] == "raman"]
    frames = [e for e in ev if e["kind"] == "image"]
    from . import raman_peaks as rp
    tr = rp.run_tracking(exp.id) or {"rows": []}
    unreadable = [r["evidence_id"] for r in tr["rows"] if "error" in (r.get("peaks") or {})]
    untimed_s = [e["id"] for e in spectra if not e.get("acquired_utc")]
    untimed_f = [e["id"] for e in frames if not e.get("acquired_utc")]
    usable_s = [r for r in tr["rows"] if r.get("acquired_unix_s") is not None and "error" not in (r.get("peaks") or {})]
    usable_f = [e for e in frames if e.get("acquired_utc")]
    return {"spectra": len(spectra), "frames": len(frames), "usable_spectra": len(usable_s), "usable_frames": len(usable_f),
            "unreadable_spectra": unreadable, "spectra_without_time": untimed_s, "frames_without_time": untimed_f,
            "front_marks_timed": sum(1 for e in usable_f for o in e["observations"] if o["kind"] == "front_position")}


def time_zero(exp, ctx, cond: dict) -> dict:
    """The protocol-defined time zero: the study plan's rule, or entry into the stability zone for a run outside a study."""
    from . import run_review as rv
    st = ((ctx or {}).get("meta") or {}).get("study")
    tz = ((st or {}).get("plan") or {}).get("time_zero") or {"rule": "stability_zone_entry", "step_id": None}
    rule, t, why = tz["rule"], None, None
    out = {"rule": rule, "step_id": tz.get("step_id"),
           "defined_by": f"study plan {st['id']} revision {st['revision']}" if st else "default for a run outside a study"}
    if rule == "run_start":
        t = rv._unix((ctx or {}).get("started_utc"))
        why = None if t is not None else "the run has no recorded start"
    elif rule == "step_start":
        steps = [s.get("id") for s in ((ctx or {}).get("template_snapshot") or {}).get("steps") or []]
        sid = tz.get("step_id")
        if sid not in steps:
            why = f"the run's protocol has no step {sid}"
        else:
            idx = steps.index(sid)
            if idx == 0:
                t = rv._unix((ctx or {}).get("started_utc"))
            else:
                hit = [e for e in pa._st().list_run_events(ctx["run_id"]) if e["kind"] == "step_changed" and e.get("step_index") == idx]
                t = rv._unix(hit[0]["ts_utc"]) if hit else None
            why = None if t is not None else f"the run never reached step {sid}"
    else:
        t = cond.get("t_enter")
        if not cond.get("measured"):
            out["planning_estimate_utc"] = rv._iso(t)
            t, why = None, ("time zero is entry into the stability zone, which needs measured subcooling: "
                            + "; ".join(cond.get("planning_only_reasons") or []))
        elif t is None:
            why = "; ".join(cond.get("reasons") or ["the run never entered the hydrate stability zone"])
    return {**out, "available": t is not None and why is None, "t": t, "utc": rv._iso(t), "reason": why}


def coverage(points: list, lo: float | None, hi: float | None, floor_s: float = 3.0) -> dict:
    """Whether a channel covers [lo, hi] without a gap longer than max(3 x its median interval, floor_s), edges included."""
    if lo is None or hi is None or hi <= lo:
        return {"assessed": False, "ok": False, "reason": "no analysis window", "gaps": []}
    ts = [p[0] for p in points]
    d = sorted(b - a for a, b in zip(ts, ts[1:]))
    lim = max(3 * d[len(d) // 2], floor_s) if d else floor_s
    edges = [lo] + [t for t in ts if lo <= t <= hi] + [hi]
    steps = list(zip(edges, edges[1:]))
    holes = [[a, b] for a, b in steps if b - a > lim]
    return {"assessed": True, "ok": not holes, "n": len(edges) - 2, "max_gap_s": round(max((b - a for a, b in steps), default=0.0), 1),
            "gap_limit_s": round(lim, 1), "gaps": [{"from_t": a, "to_t": b, "s": round(b - a, 1)} for a, b in holes]}


def _moment(t: float, label: str) -> dict:
    from . import run_review as rv
    return {"kind": "moment", "t": t, "utc": rv._iso(t), "label": label}


def _onset(ev: dict, reviews: list[dict], outcome: str, scope: set, inv: dict | None, tz: dict) -> dict:
    from . import run_review as rv
    cur = rv.current(reviews, outcome)
    rejections = [r for r in reviews if r.get("outcome") == outcome and r.get("verdict") == "candidate_rejected"]
    reasons, review = [], False
    if ev["usable_spectra"] == 0 and ev["usable_frames"] == 0:
        bad = [{"kind": "spectrum", "id": i} for i in ev["unreadable_spectra"] + ev["spectra_without_time"]] + \
              [{"kind": "frame", "id": i} for i in ev["frames_without_time"]]
        text = ("no Raman spectra or microscope frames are saved with this run" if ev["spectra"] + ev["frames"] == 0 else
                f"no usable evidence: {len(ev['unreadable_spectra'])} spectra unreadable, "
                f"{len(ev['spectra_without_time']) + len(ev['frames_without_time'])} spectra or frames without an acquisition time")
        reasons.append(_r("NO_USABLE_EVIDENCE", text, bad))
    elif "detectable_onset" in scope and inv is not None and (cur is None or cur is inv or cur["utc"] <= inv["utc"]):
        reasons.append(_r("REVIEW_INVALID", f"Run Review: invalid for detectable onset: {inv['reason']}", inv.get("links")))
    elif cur is None:
        review = True
        if rejections:
            last = rejections[-1]
            reasons.append(_r("CANDIDATE_REJECTED_NO_OUTCOME",
                              f"an automatic candidate was rejected ({last['reason']}); a separate reviewed outcome is needed before the run "
                              "counts as onset or right-censored", last.get("links")))
        else:
            reasons.append(_r("NOT_REVIEWED", "not reviewed in Run Review"))
    elif rv.legacy_gaps(cur):
        review = True
        reasons.append(_r("LEGACY_REVIEW", "needs review: the verdict was recorded under earlier rules and lacks "
                          + "; ".join(rv.legacy_gaps(cur)), cur.get("links")))
    elif cur["verdict"] == "inconclusive":
        reasons.append(_r("REVIEW_INCONCLUSIVE", f"Run Review: inconclusive ({rv.INCONCLUSIVE.get(cur.get('category'), 'no category')}): "
                          f"{cur['reason']}", cur.get("links")))
    verdict = None
    if cur is not None:
        verdict = {k: cur.get(k) for k in ("verdict", "reason", "actor", "utc", "revision", "rule_version", "detection", "confidence",
                                           "method", "category", "affects", "bracket", "censored_at", "links")}
        verdict["detection_label"] = rv.DETECTION.get(cur.get("detection") or "")
    kind = None
    if not reasons and cur is not None and cur["verdict"] in ("onset_confirmed", "no_onset"):
        kind = "event" if cur["verdict"] == "onset_confirmed" else "right_censored"
    return _item("detectable_onset", _status(reasons, review), reasons, result=kind, verdict=verdict,
                 rejected_candidates=[{"id": (r.get("candidate_observation") or {}).get("id"), "reason": r["reason"],
                                       "category": r.get("category"), "actor": r.get("actor"), "utc": r["utc"]} for r in rejections],
                 induction_time={"available": tz["available"], "reason": tz["reason"], "time_zero_utc": tz["utc"], "rule": tz["rule"]})


def _front(exp, ev: dict, scope: set, inv: dict | None) -> dict:
    reasons = []
    if "front_propagation_rate" in scope:
        reasons.append(_r("REVIEW_INVALID", f"Run Review: invalid for front propagation: {inv['reason']}", inv.get("links")))
        return _item("front_propagation_rate", "not_eligible", reasons)
    saved = pa._st().list_front_analyses(exp.id)
    if not saved:
        reasons.append(_r("NO_FRONT_ANALYSIS", f"no saved front fit ({ev['front_marks_timed']} front marks on timestamped frames; at "
                          "least 3 are needed to fit one)"))
        return _item("front_propagation_rate", "not_eligible", reasons)
    a = max(saved, key=lambda x: x["id"])
    res = a["payload"]["result"]
    pts = res.get("points") or []
    refs = [{"kind": "frame", "id": p["evidence_id"]} for p in pts if p.get("in_fit")]
    if (res.get("axis") or {}).get("defined_by") != "operator_points":
        reasons.append(_r("AXIS_NOT_DEFINED", "the capillary axis was not defined on the frame (the image x axis was assumed)"))
    fit = res.get("fit") or {}
    if not fit.get("available"):
        untimed = [p for p in pts if "time" in str(p.get("exclusion_reason") or "")]
        reasons.append(_r("FIT_INTERVAL_UNUSABLE", fit.get("reason") or "no usable fit interval",
                          [{"kind": "frame", "id": p["evidence_id"]} for p in untimed]))
    ph = res.get("physical") or {}
    if fit.get("available") and not ph.get("available"):
        for why in ph.get("reasons") or []:
            code = ("CALIBRATION_INCOMPATIBLE" if "different pixel scales" in why else "CALIBRATION_MISSING" if "pixel scale" in why
                    else "SHARED_REFERENCE_NOT_DECLARED" if "spatial reference" in why else "PHYSICAL_RATE_UNAVAILABLE")
            reasons.append(_r(code, why[0].lower() + why[1:].rstrip("."), refs))
    extra = {"analysis_id": a["id"], "computed_utc": a["payload"].get("computed_utc"),
             "fit_interval": res.get("interval"), "n_points": fit.get("n"), "evidence": refs}
    if not reasons:
        extra["rate"] = {"v_um_s": ph["v_um_s"], "sigma_total_um_s": ph["sigma_total_um_s"], "ci95_halfwidth_um_s": ph["ci95_halfwidth_um_s"],
                         "uncertainty_basis": "fit scatter (1-sigma slope) combined with the pixel-scale uncertainty; 95% from Student t",
                         "calibration_reference": ph.get("calibration_reference"), "um_per_px": ph.get("um_per_px")}
    return _item("front_propagation_rate", _status(reasons), reasons, **extra)


def _measured(cond: dict, temps: list, scope: set, inv: dict | None, window: dict, temperature: dict) -> dict:
    from . import gauge
    from .physics import equilibrium_model, t_eq_c
    by_eye = cond["pressure"].get("basis") == "gauge"
    unc = None
    reasons = []
    if "measured_subcooling" in scope:
        reasons.append(_r("REVIEW_INVALID", f"Run Review: invalid for measured subcooling: {inv['reason']}", inv.get("links")))
    p = cond["pressure"]
    if not p.get("verified"):
        reasons.append(_r("PRESSURE_NOT_VERIFIED", f"pressure is not verified absolute reactor pressure: {p.get('reason') or 'not recorded'}"))
    if not cond.get("temperature_basis"):
        reasons.append(_r("TEMPERATURE_BASIS_UNDEFINED", "the run has no temperature with a defined measurement basis"))
    model = equilibrium_model(cond.get("gas_recorded") or cond.get("gas")) if cond.get("gas") else None
    if model is None:
        reasons.append(_r("NO_EQUILIBRIUM_MODEL", f"no hydrate equilibrium model for {cond.get('gas_recorded') or 'an unrecorded gas'}"))
    lo, hi = window.get("from_t"), window.get("to_t")
    cov = {}
    if (p.get("verified") or cond.get("temperature_basis")) and (lo is None or hi is None or hi <= lo):
        reasons.append(_r("WINDOW_UNDEFINED", "the analysis window is undefined (no time zero or run start before the reviewed result), "
                          "so coverage cannot be assessed"))
        lo = hi = None
    if p.get("verified"):
        pts = p.get("points") or []
        cov["pressure"] = gauge.coverage(pts, lo, hi) if by_eye else coverage(pts, lo, hi)
        inside = [v for t, v in pts if lo is not None and hi is not None and lo <= t <= hi]
        cov["pressure"]["median_bar_abs"] = round(statistics.median(inside), 3) if inside else None
        if by_eye and cond.get("gas"):
            unc = gauge.subcooling_uncertainty(p, inside, lambda bar: t_eq_c(bar, cond["gas"]))
        if cov["pressure"]["assessed"] and not cov["pressure"]["ok"]:
            holes = cov["pressure"]["gaps"]
            reasons.append(_r("PRESSURE_GAP_IN_WINDOW", (f"no gauge reading for {holes[0]['s'] / 60:.0f} min of the analysis window (one is needed within {gauge.EDGE_S / 60:g} min "
                                                         f"of each end and at least every {gauge.GAP_S / 60:g} min)" if holes and by_eye else
                                                         f"valid reactor pressure is missing for {holes[0]['s']:g} s inside the analysis window"
                                                         if holes else f"pressure coverage could not be assessed: {cov['pressure'].get('reason')}"),
                              [_moment(h["from_t"], "pressure gap starts") for h in holes[:3]]))
    if cond.get("temperature_basis"):
        cov["temperature"] = coverage(temps, lo, hi)
        if cov["temperature"]["assessed"] and not cov["temperature"]["ok"]:
            holes = cov["temperature"]["gaps"]
            reasons.append(_r("TEMPERATURE_GAP_IN_WINDOW", (f"the temperature record is missing for {holes[0]['s']:g} s inside the analysis window"
                                                            if holes else f"temperature coverage could not be assessed: {cov['temperature'].get('reason')}"),
                              [_moment(h["from_t"], "temperature gap starts") for h in holes[:3]]))
    if not reasons and cond.get("t_eq_c") is None:
        reasons.append(_r("EQUILIBRIUM_UNAVAILABLE", "; ".join(cond.get("reasons") or ["no equilibrium temperature"])))
    return _item("measured_subcooling", _status(reasons), reasons, window=window, coverage=cov, equilibrium_model=model,
                 pressure={"bar_abs": p.get("bar_abs"), "source": p.get("source"), "verified": bool(p.get("verified")), "basis": p.get("basis"),
                           "uncertainty": unc},
                 temperature=temperature, t_eq_c=cond.get("t_eq_c"))


def assess(exp, ctx, key: str) -> tuple[dict, dict]:
    """(the public eligibility, the computed pieces kinetics reuses: onset result, conditions, temperatures, time zero, verdict)."""
    from . import onset as on
    from . import raman_peaks as rp
    from . import run_review as rv
    o = on.run_onset(key, keep_points=True)
    cond = o["conditions"]
    temps, _, _ = rp._temperature_series(exp, ctx)
    ev = _evidence_state(exp)
    outs = [x["name"] for x in rv._outcomes(ctx)]
    outcome = REVIEW_OUTCOME if REVIEW_OUTCOME in outs else outs[0]
    reviews = rv._load(exp)
    scope, inv = rv.invalid_scope(reviews, outcome)
    tz = time_zero(exp, ctx, cond)
    cur = rv.current(reviews, outcome)

    # the analysis window: time zero (or run start) to the reviewed onset or censor (or the end of the record)
    first = [t for t in (rv._unix((ctx or {}).get("started_utc")), temps[0][0] if temps else None) if t is not None]
    start = tz["t"] if tz["available"] else (min(first) if first else None)
    end = None
    if cur and cur["verdict"] == "onset_confirmed":
        end = cur["bracket"]["to_t"]
    elif cur and cur["verdict"] == "no_onset":
        end = cur["censored_at"]["t"]
    end = end or rv._unix((ctx or {}).get("ended_utc")) or (temps[-1][0] if temps else None)
    window = {"from_t": start, "to_t": end, "from_utc": rv._iso(start), "to_utc": rv._iso(end),
              "basis": ("time zero" if tz["available"] else "run start (time zero unavailable)") + " to "
                       + ("the reviewed onset" if cur and cur["verdict"] == "onset_confirmed" else
                          "the reviewed censor" if cur and cur["verdict"] == "no_onset" else "the end of the record")}
    mode = (ctx or {}).get("source_mode") or exp.mode.value
    chan, label, location = rv.temperature_channel(mode)
    temperature = {"channel": chan, "label": cond.get("temperature_basis") or label, "location": location}

    onset_item = _onset(ev, reviews, outcome, scope, inv, tz)
    front_item = _front(exp, ev, scope, inv)
    meas_item = _measured(cond, temps, scope, inv, window, temperature)

    st_reasons = list(onset_item["reasons"])
    if onset_item["eligible"] and not tz["available"]:
        st_reasons.append(_r("INDUCTION_TIME_UNAVAILABLE", f"induction time is unavailable: {tz['reason']}"))
    st_reasons += [r for r in meas_item["reasons"] if r["code"] not in {x["code"] for x in st_reasons}]
    stats_item = _item("induction_statistics", _status(st_reasons, onset_item["status"] == "needs_review"), st_reasons,
                       time_zero=tz, verdict=onset_item["verdict"])

    p = cond["pressure"]
    pl = []
    if p.get("bar_abs") is None:
        pl.append(_r("NO_PRESSURE", "no measured or declared pressure"))
    if cond.get("gas") is None:
        pl.append(_r("NO_EQUILIBRIUM_MODEL", f"no hydrate equilibrium curve for {cond.get('gas_recorded') or 'an unrecorded gas'}"))
    planning = _item("planning_estimate", _status(pl), pl, basis="measured" if p.get("verified") else "declared",
                     inputs=[{"name": "pressure", "value_bar_abs": p.get("bar_abs"), "provenance": p.get("source")},
                             {"name": "temperature", "provenance": f"{temperature['label']}, measured at the {temperature['location']}; the "
                                                                   "fluid temperature itself is modelled, not measured"}])

    simulated = mode == "SIMULATION"
    status = (ctx or {}).get("status") or exp.status
    cr = []
    if simulated:
        cr.append(_r("SIMULATED_SOURCE", "simulated run: available for testing, not part of study results by default"))
    elif mode not in EXPERIMENTAL_SOURCES:
        cr.append(_r("NOT_EXPERIMENTAL_SOURCE", f"source {mode} is not an experimental source"))
    if status != COMPLETED:
        cr.append(_r("RUN_NOT_COMPLETED", f"the run is {status}, not completed"))
    if onset_item["status"] == "needs_review":
        cr.append(_r("OUTCOME_NEEDS_REVIEW", onset_item["reasons"][0]["text"] if onset_item["reasons"] else "needs review"))

    items = [onset_item, front_item, meas_item, stats_item, planning]
    out = {"rule_version": RULE_VERSION, "run_id": (ctx or {}).get("run_id"), "experiment_id": exp.id, "key": key,
           "source": {"mode": mode, "simulated": simulated, "label": "Simulation" if simulated else EXPERIMENTAL_SOURCES.get(mode, mode)},
           "run_status": status, "review_outcome": outcome, "time_zero": tz, "window": window,
           "cohort": {"included": not cr, "reasons": cr, "codes": [r["code"] for r in cr],
                      "rule": "study results default to completed, reviewed runs from experimental sources"},
           "analyses": items, "outcomes": [i for i in items if i["analysis"] in OUTCOMES],
           "eligible": [i["analysis"] for i in items if i["status"] == "eligible"],
           "not_eligible": [i["analysis"] for i in items if i["status"] == "not_eligible"],
           "needs_review": [i["analysis"] for i in items if i["status"] == "needs_review"],
           "evidence": ev, "onset_outcome": o["final"].get("outcome"),
           "note": "Computed from the run's saved records each time, by one rule used everywhere. A run is never dropped silently: "
                   "each result it does not support says why. Ready to record is a separate check made before the run."}
    o["conditions"] = {**cond, "pressure": {k: v for k, v in cond["pressure"].items() if k != "points"}}
    return out, {"onset": o, "cond": cond, "temps": temps, "time_zero": tz, "verdict": cur, "outcome": outcome}


def run_eligibility(key: str) -> dict | None:
    exp, ctx = pa._resolve(key)
    if exp is None:
        return None
    return assess(exp, ctx, key)[0]


@router.get("/runs/{key}/eligibility")
async def get_eligibility(key: str):
    out = run_eligibility(key)
    return out if out is not None else pa._not_found(key)
