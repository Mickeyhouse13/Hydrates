"""Analysis eligibility: which analyses a run qualifies for, and for each one it does not, exactly why.

A run never disappears from a comparison because it lacks something: it is listed here (and in the comparison's excluded list)
with the reason. Read-only; computed from the run's saved records each time, never stored as a verdict of its own.

  onset_review              a Raman or optical onset can be reviewed: needs usable spectra or frames with acquisition times.
                            Reactor pressure and temperature are NOT required for this.
  measured_subcooling       equilibrium, induction clock and subcooling as measurements: verified absolute reactor pressure
                            (recorded on an absolute basis) and a defined temperature basis.
  induction_statistics      reviewed survival statistics: a Run Review verdict that places the onset or censors the run at the
                            last usable observation (not inconclusive or invalid), on measured subcooling, inside the zone.
  pressure_comparison       pressure-conditioned comparisons across runs (pressure bins, rate against subcooling): verified
                            absolute reactor pressure and a defined temperature basis.
  front_propagation_rate    a front speed from front marks: 3+ marks on frames with acquisition times; a rate in µm/s needs a
                            saved analysis with a verified pixel scale and a declared shared spatial reference.
  planning_estimate         equilibrium from a measured or declared pressure, labelled as a planning estimate.
ISCO pump pressure is its own channel and is never reactor pressure."""
from __future__ import annotations

from fastapi import APIRouter

from . import portal_api as pa

router = APIRouter(prefix="/api/portal")

LABELS = {
    "onset_review": "Onset review (Raman or optical)",
    "measured_subcooling": "Measured subcooling and induction clock",
    "induction_statistics": "Induction-time statistics (reviewed)",
    "pressure_comparison": "Pressure-conditioned comparisons",
    "front_propagation_rate": "Front propagation rate",
    "planning_estimate": "Planning estimate (equilibrium from declared or measured pressure)",
}
REVIEW_OUTCOME = "hydrate onset"


def _item(key: str, eligible: bool, reasons: list[str], **extra) -> dict:
    return {"analysis": key, "label": LABELS[key], "eligible": eligible, "reasons": [] if eligible else reasons, **extra}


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


def run_eligibility(key: str) -> dict | None:
    exp, ctx = pa._resolve(key)
    if exp is None:
        return None
    from . import onset as on
    from . import run_review as rv
    o = on.run_onset(key)
    cond = o["conditions"]
    p = cond["pressure"]
    ev = _evidence_state(exp)
    items = []

    # onset review: evidence only
    why = []
    if ev["spectra"] == 0 and ev["frames"] == 0:
        why.append("no Raman spectra or microscope frames are saved with this run")
    elif ev["usable_spectra"] == 0 and ev["usable_frames"] == 0:
        if ev["unreadable_spectra"]:
            why.append(f"{len(ev['unreadable_spectra'])} spectra could not be read")
        if ev["spectra_without_time"] or ev["frames_without_time"]:
            why.append(f"{len(ev['spectra_without_time']) + len(ev['frames_without_time'])} spectra or frames have no acquisition time")
    items.append(_item("onset_review", not why, why or ["no usable evidence"],
                       notes=[f"{len(ev['unreadable_spectra'])} unreadable spectra are not used"] if ev["unreadable_spectra"] and not why else []))

    # measured subcooling
    measured_why = list(cond.get("planning_only_reasons") or [])
    if not measured_why and cond.get("t_eq_c") is None:
        measured_why += cond.get("reasons") or ["no equilibrium temperature"]
    items.append(_item("measured_subcooling", not measured_why, measured_why,
                       pressure={"bar_abs": p.get("bar_abs"), "source": p.get("source"), "verified": bool(p.get("verified"))},
                       temperature_basis=cond.get("temperature_basis")))

    # reviewed induction statistics (Run Review verdict)
    reviews = [r for r in rv._load(exp) if r.get("outcome") == REVIEW_OUTCOME]
    v = reviews[-1] if reviews else None
    stat_why = []
    if v is None:
        stat_why.append("not reviewed in Run Review")
    elif v["verdict"] in ("inconclusive", "invalid"):
        stat_why.append(f"Run Review verdict {rv.VERDICTS[v['verdict']].lower()}: {v['reason']}")
    stat_why += [r for r in measured_why if r not in stat_why]
    if not measured_why and cond.get("t_enter") is None:
        stat_why.append("the run never entered the hydrate stability zone, or its temperature is unknown")
    items.append(_item("induction_statistics", not stat_why, stat_why,
                       verdict=({"verdict": v["verdict"], "reason": v["reason"], "by": v.get("actor"), "utc": v["utc"]} if v else None)))

    # pressure-conditioned comparisons
    pc_why = list(cond.get("planning_only_reasons") or [])
    items.append(_item("pressure_comparison", not pc_why, pc_why))

    # front propagation
    analyses = pa._st().list_front_analyses(exp.id)
    physical = [a for a in analyses if (a["payload"]["result"].get("physical") or {}).get("available")]
    fr_why = [] if ev["front_marks_timed"] >= 3 else [f"{ev['front_marks_timed']} front marks on frames with acquisition times; at least 3 are needed"]
    unit_note = ("rate in µm/s (saved analysis with a verified pixel scale and shared reference)" if physical
                 else "rate in px/s only until an analysis with a verified pixel scale and a declared shared spatial reference is saved")
    items.append(_item("front_propagation_rate", not fr_why, fr_why, unit="um/s" if physical else "px/s", notes=[unit_note] if not fr_why else []))

    # planning estimate
    pl_why = []
    if p.get("bar_abs") is None:
        pl_why.append("no measured or declared pressure")
    if cond.get("gas") is None:
        pl_why.append(f"no hydrate equilibrium curve for {cond.get('gas_recorded') or 'an unrecorded gas'}")
    items.append(_item("planning_estimate", not pl_why, pl_why, basis="measured" if p.get("verified") else "declared"))

    return {"run_id": (ctx or {}).get("run_id"), "experiment_id": exp.id, "key": key,
            "eligible": [i["analysis"] for i in items if i["eligible"]],
            "not_eligible": [i["analysis"] for i in items if not i["eligible"]],
            "analyses": items, "evidence": ev, "onset_outcome": o["final"].get("outcome"),
            "note": "Eligibility is computed from the run's saved records each time. A run is never dropped silently: each analysis "
                    "it does not qualify for says why."}


@router.get("/runs/{key}/eligibility")
async def get_eligibility(key: str):
    out = run_eligibility(key)
    return out if out is not None else pa._not_found(key)
