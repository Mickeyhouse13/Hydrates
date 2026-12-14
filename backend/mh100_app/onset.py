"""Hydrate onset from a run's saved Raman spectra (CO₂ hydrate; continuous gas flow, so pressure is a condition, not a signal).

What the lab's spectra allow, and therefore how this works:
- A spectrum covers EITHER the CO₂ window (~1100-1500 cm⁻¹) OR the O-H window (~2800-4200 cm⁻¹), so each indicator stands on its
  own and agreement is judged over time within one location.
- The O-H bonded ratio I(3150)/I(3400) depends strongly on where the spot is (0.6-8.5 for plain water across one capillary), so
  it is only compared with earlier spectra from the SAME location ("track"): a depth-scan position, or the LabSpec Site folder
  a single spectrum was auto-saved to.
- The CO₂ Fermi dyad is classified by its absolute position: gas-like (~1285 / 1388 cm⁻¹) or aqueous/hydrate (~1275 / 1381).
  Dissolved and enclathrated CO₂ overlap there, so a dyad shift alone is reported as a candidate, never as hydrate.
- Ice also orders the water network (3150 cm⁻¹ band): below 0 °C an O-H onset is flagged "ice possible".

Indicators per track:
  oh_ratio  bonded ratio, robust z against the track's baseline: z = (r - median) / max(1.4826·MAD, 15 % of the median).
            The 15 % floor is the spot repeatability expected at one location; it stops a quiet baseline from making noise
            look like a step.
  oh_peak   a resolved band at 3080-3200 cm⁻¹ (S/N ≥ 5): corroborates oh_ratio.
  co2       the dyad state changing from gas-like to aqueous/hydrate.
Baseline: spectra taken before the run entered the hydrate stability zone (T ≤ T_eq at its pressure); if there are none, the
first spectra of the track (flagged). Onset: the first spectrum whose indicator is past threshold and stays past it for the
next PERSIST spectra of that indicator in the track. The true onset lies between the last spectrum without the signature and
that one: the "bracket", reported as is (interval-censored), which is what induction-time statistics need.

Without a review, a run with no automatic onset is CENSORED at its last spectrum (automatic, unreviewed). Operator reviews
(confirm / set / reject / no_onset / inconclusive) are kept with who and when and are never overwritten by a recomputation.
Rejecting a candidate is not a verified no-onset interval: a rejected run is INCONCLUSIVE unless the review also names the last
usable observation, through which no onset was seen; only then is it censored, there.

Measured vs planning: equilibrium, the induction clock and subcooling are MEASURED only with verified absolute reactor pressure
(a recorded pressure on an absolute basis) and a defined temperature basis. A pressure declared in the run's template still
gives an estimate, kept apart under ``planning_estimate`` and never used for measured subcooling, induction statistics or
pressure-conditioned comparisons. An optical or Raman onset can be reviewed with those channels missing."""
from __future__ import annotations

import json
import math
import statistics
from datetime import datetime, timezone

import numpy as np
from fastapi import APIRouter, Body

from . import portal_api as pa
from . import raman_peaks as rp
from .capillaries import coating_label
from .identity import current_actor

router = APIRouter(prefix="/api/onset")

METHOD = "raman-onset-v1"
Z_ON = 4.0                  # robust z past which the O-H ratio counts as changed
PERSIST = 2                 # further spectra of the same indicator in the track that must agree
MIN_BASELINE = 3            # baseline spectra needed before a z-score means anything
OH_FLOOR_REL = 0.15         # noise floor of the O-H ratio: 15 % of the baseline median
OH_PEAK_SNR = 5.0
OH_PEAK_RANGE = (3080.0, 3200.0)
CO2_SPLIT_LOWER = 1280.0    # between gas (~1285) and aqueous/hydrate (~1275) lower dyad bands
CO2_SPLIT_UPPER = 1384.5    # between gas (~1388) and aqueous/hydrate (~1381) upper dyad bands


def _iso(t: float | None) -> str | None:
    return datetime.fromtimestamp(t, timezone.utc).isoformat() if t is not None else None


def _r(v, d=3):
    return None if v is None or not math.isfinite(v) else round(float(v), d)


# -- indicators per spectrum ----------------------------------------------------------------------------------------

def oh_ratio(peaks: dict) -> float | None:
    oh = peaks.get("oh") or {}
    v = oh.get("bonded_ratio") if oh.get("measured") else None
    return float(v) if isinstance(v, (int, float)) and math.isfinite(v) and v > 0 else None


def oh_peak(peaks: dict) -> bool | None:
    oh = peaks.get("oh") or {}
    if not oh.get("measured"):
        return None
    pos, snr = oh.get("bonded_peak_cm1"), oh.get("bonded_peak_snr")
    return bool(pos is not None and snr is not None and OH_PEAK_RANGE[0] <= pos <= OH_PEAK_RANGE[1] and snr >= OH_PEAK_SNR)


def co2_state(peaks: dict) -> str | None:
    """'gas' | 'aqueous_or_hydrate' | 'between' | None (no CO₂ window, or no clear dyad)."""
    c = peaks.get("co2") or {}
    if not (c.get("measured") and c.get("found")):
        return None
    lo, up = c["lower"]["position_cm1"], c["upper"]["position_cm1"]
    if lo >= CO2_SPLIT_LOWER and up >= CO2_SPLIT_UPPER:
        return "gas"
    if lo < CO2_SPLIT_LOWER and up < CO2_SPLIT_UPPER:
        return "aqueous_or_hydrate"
    return "between"


# -- tracks ---------------------------------------------------------------------------------------------------------

STAGE_TOL_UM = 5.0          # single spectra within this of each other (on every stage axis) count as one location


def track_of(row: dict) -> tuple[str, str]:
    """(key, label) of the location a spectrum belongs to: a scan position; else the LabSpec Site folder and the stage
    position LabSpec recorded (rounded to STAGE_TOL_UM); else the run."""
    s = row.get("scan")
    if s and s.get("position") is not None:
        unit = "µm" if s.get("position_unit") == "um" else (s.get("position_unit") or "")
        return f"scan:{s.get('axis') or 'pos'}:{float(s['position']):.3f}", f"{s.get('axis') or 'position'} {s['position']:g} {unit}".strip()
    key, label = [], []
    if row.get("site"):
        key.append(f"site:{row['site']}")
        label.append(f"LabSpec site {row['site']}")
    st = row.get("stage_um") or {}
    if st:
        snap = {a: round(v / STAGE_TOL_UM) * STAGE_TOL_UM for a, v in sorted(st.items())}
        key.append("stage:" + ",".join(f"{a}{v:g}" for a, v in snap.items()))
        label.append("stage " + ", ".join(f"{a.upper()} {st[a]:g}" for a in sorted(st)) + " µm")
    if key:
        return "|".join(key), " · ".join(label)
    return "run", "all single spectra of the run (no LabSpec site or stage position recorded)"


def _robust(vals: list[float]) -> tuple[float, float]:
    med = statistics.median(vals)
    mad = statistics.median(abs(v - med) for v in vals) * 1.4826
    return med, max(mad, OH_FLOOR_REL * abs(med), 1e-9)


def _first_persistent(flags: list[bool]) -> int | None:
    """Index of the first True that is followed by PERSIST more Trues (in this indicator's own sequence)."""
    for i in range(len(flags) - PERSIST):
        if all(flags[i:i + PERSIST + 1]):
            return i
    return None


def _baseline_split(points: list[dict], t_enter: float | None) -> tuple[int, str]:
    """How many leading points form the baseline, and how it was chosen."""
    if t_enter is not None:
        before = sum(1 for p in points if p["t"] is not None and p["t"] < t_enter)
        if before >= MIN_BASELINE:
            return before, "spectra taken before the run entered the hydrate stability zone"
    return MIN_BASELINE, "the first spectra of this location (none were taken before the stability zone, so these may already be in it)"


# Settings that change the O-H ratio by themselves: spectra that differ in any of them are never compared.
OH_SPLIT_SETTINGS = ("objective", "grating", "laser", "hole_um", "range_cm1", "dark_correction", "ics_correction", "denoise")
REPORTED_SETTINGS = OH_SPLIT_SETTINGS + ("nd_filter", "acq_time_s", "accumulations", "spike_filter")


def oh_config(row: dict) -> tuple:
    s = row.get("settings") or {}
    return tuple((k, round(s[k]) if k == "hole_um" and isinstance(s.get(k), (int, float)) else s.get(k)) for k in OH_SPLIT_SETTINGS)


def _cfg_diff(a: tuple | dict, b: tuple | dict) -> list[dict]:
    a, b = dict(a), dict(b)
    return [{"setting": k, "from": a.get(k), "to": b.get(k)} for k in b if a.get(k) != b.get(k)]


def _oh_segment(pts: list[dict], t_enter: float | None) -> dict:
    """The O-H analysis of spectra taken with the same settings at one location."""
    if len(pts) < MIN_BASELINE + PERSIST + 1:
        return {"status": f"too few O-H spectra at this location ({len(pts)}; {MIN_BASELINE + PERSIST + 1} needed)",
                "series": [{"t": p["t"], "evidence_id": p["id"], "ratio": _r(p["v"]), "z": None, "peak": p["peak"], "baseline": False} for p in pts]}
    nb, why = _baseline_split(pts, t_enter)
    med, scale = _robust([p["v"] for p in pts[:nb]])
    z = [(p["v"] - med) / scale for p in pts]
    out: dict = {"baseline_n": nb, "baseline": why, "baseline_median": _r(med), "noise_scale": _r(scale),
                 "status": "no change past threshold",
                 "series": [{"t": p["t"], "evidence_id": p["id"], "ratio": _r(p["v"]), "z": _r(zz, 2), "peak": p["peak"],
                             "baseline": j < nb} for j, (p, zz) in enumerate(zip(pts, z))]}
    k = _first_persistent([zz >= Z_ON for zz in z[nb:]])
    if k is not None:
        i = nb + k
        later_peak = any(p["peak"] for p in pts[i:])
        base_peak = any(p["peak"] for p in pts[:nb])
        out["onset"] = {"index": i, "evidence_id": pts[i]["id"], "t": pts[i]["t"], "z": _r(z[i], 2), "ratio": _r(pts[i]["v"]),
                        "bracket_from_t": pts[i - 1]["t"], "bracket_from_id": pts[i - 1]["id"],
                        "peak_corroborates": bool(later_peak and not base_peak)}
        out["status"] = "onset"
    return out


def settings_changes(rows: list[dict]) -> list[dict]:
    """Each change of a reported setting between consecutive spectra at one location (the O-H and CO2 windows alternating
    is not a change: the spectral range is compared only between spectra of the same window)."""
    out = []
    last: dict[tuple, dict] = {}
    for r in sorted(rows, key=lambda r: r.get("acquired_unix_s") or 0):
        s = r.get("settings")
        if not s:
            continue
        window = "oh" if oh_ratio(r["peaks"]) is not None else "co2" if (r["peaks"].get("co2") or {}).get("measured") else "other"
        key = (track_of(r)[0], window)
        cur = {k: (round(s[k]) if k == "hole_um" and isinstance(s.get(k), (int, float)) else s.get(k)) for k in REPORTED_SETTINGS}
        if key in last:
            diff = _cfg_diff(last[key], cur)
            if diff:
                out.append({"location": track_of(r)[1], "window": window, "t": r["acquired_unix_s"], "utc": _iso(r["acquired_unix_s"]),
                            "evidence_id": r["evidence_id"], "changes": diff,
                            "splits_oh": window == "oh" and any(d["setting"] in OH_SPLIT_SETTINGS for d in diff)})
        last[key] = cur
    return out


def analyse_track(rows: list[dict], t_enter: float | None) -> dict:
    """The indicators of one location over time, and its onset if any."""
    out: dict = {"n_spectra": len(rows), "indicators": {}}
    # O-H ratio: a run of spectra with the same ratio-changing settings is analysed on its own (a "segment")
    pts = [{"t": r["acquired_unix_s"], "v": v, "id": r["evidence_id"], "peak": oh_peak(r["peaks"]), "cfg": oh_config(r)}
           for r in rows if (v := oh_ratio(r["peaks"])) is not None]
    segs: list[list[dict]] = []
    for p in pts:
        if not segs or segs[-1][-1]["cfg"] != p["cfg"]:
            segs.append([])
        segs[-1].append(p)
    oh: dict = {"n": len(pts), "series": [], "segments": []}
    results = [_oh_segment(seg, t_enter) for seg in segs]
    for si, (seg, res) in enumerate(zip(segs, results)):
        oh["segments"].append({"index": si, "n": len(seg), "from_t": seg[0]["t"], "to_t": seg[-1]["t"], "status": res["status"],
                               "settings": dict(seg[0]["cfg"]),
                               "changed": [] if si == 0 else _cfg_diff(segs[si - 1][0]["cfg"], seg[0]["cfg"]),
                               **{k: res.get(k) for k in ("baseline_n", "baseline", "baseline_median", "noise_scale")}})
        oh["series"] += [{**pt, "segment": si} for pt in res["series"]]
    hit = next(((si, r) for si, r in enumerate(results) if "onset" in r), None)
    main = hit[1] if hit else max(results, key=lambda r: r.get("baseline_n") or 0, default={})
    oh.update({k: main.get(k) for k in ("baseline_n", "baseline", "baseline_median", "noise_scale") if main.get(k) is not None})
    if hit:
        oh["onset"] = {**hit[1]["onset"], "segment": hit[0]}
        oh["status"] = "onset"
    elif not pts:
        oh["status"] = "too few O-H spectra at this location (0)"
    elif len(segs) == 1:
        oh["status"] = results[0]["status"]
    else:
        oh["status"] = (f"settings changed {len(segs) - 1}× at this location; no part shows a change past threshold"
                        if any(r["status"] == "no change past threshold" for r in results)
                        else f"settings changed {len(segs) - 1}× at this location, leaving too few O-H spectra with the same settings")
    out["indicators"]["oh_ratio"] = oh
    # CO2 dyad state
    cp = [{"t": r["acquired_unix_s"], "s": s, "id": r["evidence_id"]} for r in rows if (s := co2_state(r["peaks"])) is not None]
    co2 = {"n": len(cp), "series": [{"t": p["t"], "evidence_id": p["id"], "state": p["s"]} for p in cp]}
    started_gas = len(cp) >= 1 and cp[0]["s"] == "gas"
    k = _first_persistent([p["s"] == "aqueous_or_hydrate" for p in cp])
    if k is not None and k > 0 and started_gas:
        co2["onset"] = {"index": k, "evidence_id": cp[k]["id"], "t": cp[k]["t"], "bracket_from_t": cp[k - 1]["t"],
                        "bracket_from_id": cp[k - 1]["id"]}
        co2["status"] = "candidate: dyad moved to the aqueous/hydrate position (dissolved CO₂ looks the same)"
    else:
        co2["status"] = ("no CO₂ spectra at this location" if not cp else "dyad stayed gas-like" if all(p["s"] == "gas" for p in cp)
                         else "dyad not gas-like from the start, so no change can be placed" if not started_gas
                         else "no persistent change")
    out["indicators"]["co2"] = co2
    # the location's onset: the O-H change if there is one (CO₂ alone stays a candidate)
    if "onset" in oh:
        o = oh["onset"]
        corroborated = o["peak_corroborates"] or ("onset" in co2 and co2["onset"]["t"] is not None and o["t"] is not None
                                                  and co2["onset"]["t"] <= o["t"] + 1800)
        out["onset"] = {"t": o["t"], "evidence_id": o["evidence_id"], "bracket_from_t": o["bracket_from_t"],
                        "indicator": "oh_ratio", "confidence": "corroborated" if corroborated else "single indicator",
                        "corroborated_by": [n for n, ok in (("O-H band at 3080-3200 cm⁻¹ appeared", o["peak_corroborates"]),
                                                             ("CO₂ dyad moved to the aqueous/hydrate position", "onset" in co2)) if ok]}
    elif "onset" in co2:
        o = co2["onset"]
        out["onset"] = {"t": o["t"], "evidence_id": o["evidence_id"], "bracket_from_t": o["bracket_from_t"], "indicator": "co2",
                        "confidence": "candidate", "corroborated_by": []}
    return out


# -- conditions: stability zone, subcooling, confinement ---------------------------------------------------------------

def _pressure(exp, ctx) -> dict:
    """The run's pressure [bar abs] for the equilibrium. ``verified`` only for recorded reactor pressure on a declared absolute
    basis (median over the run), or readings of a qualifying gauge logged by eye (gauge.py, basis "gauge", never a continuous
    record); otherwise the pressure the run declared in its template, for planning only. ISCO pump pressure
    is its own channel and is never used here."""
    from .source_config import equilibrium_gate
    from .run_review import channel_points
    t = pa._telemetry(exp, ctx)
    gate = equilibrium_gate(t.get("pressure_basis") or "unknown")
    pts: list[tuple[float, float]] = []
    if t.get("available") and gate["usable"]:
        ch = "p_up_bar" if t.get("source_mode") == "LAB_CONTROLLER" else "upstream_pressure_bar"
        pts = [(w, v) for w, v in channel_points(exp, ctx, ch, t) if math.isfinite(v) and v > 0]
    if pts:
        return {"bar_abs": statistics.median(v for _, v in pts), "source": "measured reactor pressure, upstream, absolute (median over the run)",
                "n": len(pts), "verified": True, "basis": "measured", "reason": None, "points": pts}
    why = ("no reactor pressure was recorded with this run" if gate["usable"] or not t.get("available")
           else gate["reason"].rstrip("."))
    if ctx and ctx.get("run_id"):
        from . import gauge
        read, kept_for_reference = gauge.pressure(pa._st().list_run_events(ctx["run_id"]))
        if read:
            return read
        why = kept_for_reference or why
    p = ((ctx or {}).get("template_snapshot") or {}).get("params", {}).get("pressure_bar")
    if isinstance(p, (int, float)) and p > 0:
        return {"bar_abs": float(p), "source": "declared in the run's template (not measured): planning estimate only", "n": 0,
                "verified": False, "basis": "declared", "reason": why}
    return {"bar_abs": None, "source": "no measured or declared pressure", "n": 0, "verified": False, "basis": None, "reason": why}


def _conditions(exp, ctx, temps: list[tuple[float, float]], temperature_label: str | None = None) -> dict:
    from .physics import equilibrium_key, t_eq_c
    from .front_conditions import run_gas
    gas = run_gas(exp, ctx)
    p = _pressure(exp, ctx)
    basis = bool(temps) and bool(temperature_label)
    measured_why = [r for r, bad in ((f"pressure is not verified absolute reactor pressure: {p.get('reason') or 'not recorded'}", not p.get("verified")),
                                     ("the run has no defined temperature basis", not basis)) if bad]
    out = {"gas": equilibrium_key(gas), "gas_recorded": gas or None, "pressure": p, "t_eq_c": None, "t_enter": None, "reasons": [],
           "temperature_basis": temperature_label if basis else None,
           "measured": not measured_why, "planning_only_reasons": measured_why}
    if equilibrium_key(gas) is None:
        out["reasons"].append(f"no hydrate equilibrium curve for {gas}")
        return out
    if p["bar_abs"] is None:
        out["reasons"].append("the run has no measured or declared pressure")
        return out
    teq = t_eq_c(p["bar_abs"], gas)
    if teq is None:
        out["reasons"].append(f"the {equilibrium_key(gas)} equilibrium curve gives no temperature at {p['bar_abs']:.1f} bar")
        return out
    out["t_eq_c"] = teq
    if not temps:
        out["reasons"].append("the run has no temperature with an absolute time")
        return out
    inside = next((t for t, v in temps if v <= teq), None)
    out["t_enter"] = inside
    out["already_inside_at_start"] = inside is not None and inside == temps[0][0]
    if inside is None:
        out["reasons"].append(f"the recorded temperature never fell to T_eq = {teq:.2f} °C")
    return out


def _confinement(cap: dict | None, teq_c: float | None, gas: str | None) -> dict | None:
    if not cap or cap.get("coating") in (None, "none") or not cap.get("pore_size_nm") or teq_c is None or gas != "CO2":
        return None
    from mh100.calculations import confinement as cf, equilibrium as eq
    m = eq.co2_curve()
    try:
        return cf.pore_estimate(teq_c + 273.15, float(cap["pore_size_nm"]), cf.enthalpy_from_curve(m.T, m.P))
    except ValueError:
        return None


# -- reviews --------------------------------------------------------------------------------------------------------

def _review_path(exp):
    return pa._st()._exp_dir(exp.id) / "onset_reviews.json"


def _reviews(exp) -> list[dict]:
    p = _review_path(exp)
    try:
        return list(json.loads(p.read_text(encoding="utf-8")))
    except (OSError, ValueError):
        return []


# -- the run --------------------------------------------------------------------------------------------------------

def run_onset(key: str, keep_points: bool = False) -> dict | None:
    exp, ctx = pa._resolve(key)
    if exp is None:
        return None
    tr = rp.run_tracking(key, include_series=True)
    temps = tr.get("temperature_series") or []
    cond = _conditions(exp, ctx, temps, (tr.get("temperature") or {}).get("label"))
    t_enter = cond.get("t_enter")
    groups: dict[str, tuple[str, list[dict]]] = {}
    for r in tr["rows"]:
        if r.get("acquired_unix_s") is None or "error" in r["peaks"]:
            continue
        k, label = track_of(r)
        groups.setdefault(k, (label, []))[1].append(r)
    tracks = []
    for k, (label, rows) in groups.items():
        rows.sort(key=lambda r: r["acquired_unix_s"])
        tracks.append({"key": k, "label": label, **analyse_track(rows, t_enter)})
    tracks.sort(key=lambda t: (t["onset"]["t"] if "onset" in t else math.inf, t["key"]))
    last_t = max((r["acquired_unix_s"] for r in tr["rows"] if r.get("acquired_unix_s") is not None), default=None)
    cap = ((ctx or {}).get("meta") or {}).get("capillary") or {}
    confinement = _confinement(cap, cond.get("t_eq_c"), cond.get("gas"))
    hits = [t for t in tracks if "onset" in t and t["onset"]["indicator"] == "oh_ratio"]
    candidates = [t for t in tracks if "onset" in t and t["onset"]["indicator"] == "co2"]
    auto: dict = {"method": METHOD, "found": bool(hits)}
    if hits:
        first = hits[0]["onset"]
        temp, _ = rp._nearest(temps, first["t"])
        flags = []
        if temp is not None and temp < 0:
            flags.append("ice possible: the temperature was below 0 °C, and ice orders the O-H band the same way")
        if not hits[0]["indicators"]["oh_ratio"].get("baseline", "").startswith("spectra taken before"):
            flags.append("baseline from the first spectra of the location, which may already have been in the stability zone")
        conf = hits[0]["onset"]["confidence"]
        if len(hits) > 1 and conf == "single indicator":
            conf = "corroborated"                                          # a second location changed as well
        auto.update({"t": first["t"], "utc": _iso(first["t"]), "evidence_id": first["evidence_id"], "track": hits[0]["label"],
                     "bracket_from_utc": _iso(first["bracket_from_t"]), "bracket_from_t": first["bracket_from_t"],
                     "confidence": conf, "corroborated_by": first["corroborated_by"] + (["a second location"] if len(hits) > 1 else []),
                     "temperature_c": _r(temp, 2), "flags": flags,
                     "locations_with_onset": len(hits)})
    elif candidates:
        auto["candidate"] = {"utc": _iso(candidates[0]["onset"]["t"]), "evidence_id": candidates[0]["onset"]["evidence_id"],
                             "track": candidates[0]["label"], "note": "CO₂ dyad moved to the aqueous/hydrate position with no O-H change: "
                             "dissolved CO₂ looks the same, so this is not counted as hydrate"}
    changes = settings_changes([r for r in tr["rows"] if r.get("acquired_unix_s") is not None and "error" not in r["peaks"]])
    if hits and any(c["splits_oh"] and c["location"] == hits[0]["label"] for c in changes):
        auto["flags"].append("this location's settings changed during the run; the onset was found within one set of settings "
                             "and compared only with spectra taken with the same settings")
    reviews = _reviews(exp)
    review = reviews[-1] if reviews and reviews[-1].get("action") != "clear" else None
    final = _final(auto, review, tr["rows"])
    _timing(final, cond, temps, final.pop("_censor_t", last_t), confinement)
    return {"run_id": (ctx or {}).get("run_id"), "experiment_id": exp.id, "name": (ctx or {}).get("name") or exp.title,
            "capillary": {**{k: cap.get(k) for k in ("registry_id", "label", "coating", "coating_name", "pore_size_nm", "cycle",
                                                     "inner_diameter_um", "length_mm")},
                          "coating_label": coating_label(cap),
                          "water_length_mm": ((ctx or {}).get("meta") or {}).get("water_length_mm") or cap.get("length_mm")},
            "conditions": {**cond, "t_enter_utc": _iso(cond.get("t_enter")), "temperature_label": tr["temperature"]["label"],
                           "pressure": cond["pressure"] if keep_points else
                           {k: v for k, v in cond["pressure"].items() if k != "points"}},
            "confinement": confinement, "auto": auto, "review": review, "reviews": reviews, "final": final, "tracks": tracks,
            "settings_changes": changes,
            "thresholds": {"z_on": Z_ON, "persist": PERSIST, "min_baseline": MIN_BASELINE, "oh_floor_rel": OH_FLOOR_REL,
                           "oh_peak_snr": OH_PEAK_SNR, "co2_split_cm1": [CO2_SPLIT_LOWER, CO2_SPLIT_UPPER]},
            "last_spectrum_utc": _iso(last_t), "generated_utc": datetime.now(timezone.utc).isoformat()}


def _final(auto: dict, review: dict | None, rows: list[dict]) -> dict:
    """The onset the run is reported with: the operator's review when there is one, else the automatic result. ``outcome`` is
    onset, censored or inconclusive; a censored result carries the time it is censored at in ``_censor_t`` (popped by the caller)."""
    if review is None:
        if auto["found"]:
            return {"source": "automatic", "found": True, "outcome": "onset", "reviewed": False, "t": auto["t"],
                    "bracket_from_t": auto["bracket_from_t"], "evidence_id": auto["evidence_id"], "confidence": auto["confidence"]}
        return {"source": "automatic", "found": False, "outcome": "censored", "reviewed": False,
                "censor_basis": "last spectrum of the run (automatic, not reviewed)"}
    base = {"source": "operator", "action": review["action"], "by": review.get("actor"), "at": review.get("utc"), "note": review.get("note"),
            "reviewed": True}
    if review["action"] in ("reject", "no_onset", "inconclusive"):
        through = review.get("last_usable_t")
        if review["action"] != "inconclusive" and through is not None:
            return {**base, "found": False, "outcome": "censored", "_censor_t": through,
                    "last_usable_evidence_id": review.get("last_usable_evidence_id"),
                    "censor_basis": "no onset through the last usable observation the reviewer named"}
        why = ("the candidate was rejected, but no verified no-onset interval was given (name the last usable observation to censor the run)"
               if review["action"] == "reject" else "the reviewer marked the evidence inconclusive")
        return {**base, "found": False, "outcome": "inconclusive", "inconclusive_reason": why}
    if review["action"] == "confirm":
        stale = not auto["found"] or auto.get("evidence_id") != review.get("evidence_id")
        return {**base, "found": True, "outcome": "onset", "t": review.get("t"), "bracket_from_t": review.get("bracket_from_t"),
                "evidence_id": review.get("evidence_id"), "confidence": "confirmed",
                **({"stale": "the automatic result has changed since this was confirmed"} if stale else {})}
    # set: the operator names the first spectrum showing hydrate; the bracket starts at the run's spectrum just before it
    times = sorted((r["acquired_unix_s"], r["evidence_id"]) for r in rows if r.get("acquired_unix_s") is not None)
    t = review.get("t")
    prev = max((tt for tt, _ in times if tt < t), default=None) if t is not None else None
    return {**base, "found": True, "outcome": "onset", "t": t, "bracket_from_t": prev, "evidence_id": review.get("evidence_id"),
            "confidence": "operator set"}


DERIVED = ("hold_subcooling_k", "induction_s", "induction_bracket_s", "induction_note", "subcooling_k", "subcooling_vs_pore_k",
           "observed_without_onset_s")


def _timing(final: dict, cond: dict, temps, last_t: float | None, confinement: dict | None) -> None:
    """Induction time (from entering the stability zone) and subcooling at onset, added to the final result in place. Measured
    only on verified absolute reactor pressure and a defined temperature basis; otherwise moved to ``planning_estimate``."""
    _timing_raw(final, cond, temps, last_t, confinement)
    if cond.get("measured", True):
        return
    est = {k: final.pop(k) for k in DERIVED if k in final}
    if est:
        final["planning_estimate"] = {**est, "pressure_bar": cond["pressure"]["bar_abs"], "pressure_source": cond["pressure"]["source"],
                                      "why_not_measured": cond.get("planning_only_reasons") or []}


def _timing_raw(final: dict, cond: dict, temps, last_t: float | None, confinement: dict | None) -> None:
    t_enter, teq = cond.get("t_enter"), cond.get("t_eq_c")
    final.setdefault("outcome", "onset" if final.get("found") else "censored")
    final["utc"] = _iso(final.get("t"))
    final["bracket_from_utc"] = _iso(final.get("bracket_from_t"))
    if t_enter is not None and teq is not None:
        end = final.get("t") if final.get("found") else last_t
        held = [] if final["outcome"] == "inconclusive" else [teq - v for t, v in temps if t >= t_enter and (end is None or t <= end)]
        if held:
            final["hold_subcooling_k"] = _r(float(np.median(held)), 2)
    if final.get("found"):
        t = final["t"]
        if t_enter is not None:
            hi = t - t_enter
            lo = final["bracket_from_t"] - t_enter if final.get("bracket_from_t") is not None else None
            final["induction_s"] = _r(hi, 1)
            final["induction_bracket_s"] = [_r(max(lo, 0.0), 1) if lo is not None else 0.0, _r(hi, 1)]
            if cond.get("already_inside_at_start"):
                final["induction_note"] = "the run was already inside the stability zone when its temperature record starts: a lower bound"
        temp, _ = rp._nearest(temps, t)
        if temp is not None and teq is not None:
            final["temperature_c"] = _r(temp, 2)
            final["subcooling_k"] = _r(teq - temp, 2)
            if confinement:
                final["subcooling_vs_pore_k"] = _r(teq - confinement["shift_k"] - temp, 2)
        final["censored"] = False
    elif final["outcome"] == "inconclusive":
        final["censored"] = False
    else:
        final["censored"] = True
        final["censored_at_utc"] = _iso(last_t)
        if t_enter is not None and last_t is not None:
            final["observed_without_onset_s"] = _r(max(last_t - t_enter, 0.0), 1)


# -- API ------------------------------------------------------------------------------------------------------------
# async routes that call synchronous code: the run lookup and evidence list use SQLite, which must stay on the event-loop thread

@router.get("/runs/{key}")
async def get_onset(key: str):
    out = run_onset(key)
    return out if out is not None else pa._not_found(key)


@router.post("/runs/{key}/review")
async def review_onset(key: str, body: dict = Body(...)):
    exp, ctx = pa._resolve(key)
    if exp is None:
        return pa._not_found(key)
    action = body.get("action")
    if action not in ("confirm", "reject", "set", "no_onset", "inconclusive", "clear"):
        return pa._err("invalid_review", "action must be confirm, reject, set, no_onset, inconclusive or clear.", 422)
    rec = {"action": action, "utc": datetime.now(timezone.utc).isoformat(), "actor": current_actor(),
           "note": (str(body.get("note") or "").strip()[:1000]) or None, "method": METHOD}
    if action == "confirm":
        cur = run_onset(key)
        if not cur["auto"]["found"]:
            return pa._err("nothing_to_confirm", "There is no automatic onset to confirm; set one instead.", 409)
        a = cur["auto"]
        rec.update({"evidence_id": a["evidence_id"], "t": a["t"], "bracket_from_t": a["bracket_from_t"]})
    elif action == "set":
        ev = next((e for e in pa._evidence(exp.id) if e["id"] == body.get("evidence_id") and e["kind"] == "raman"), None)
        if ev is None:
            return pa._err("evidence_not_found", "Name a Raman spectrum saved with this run as the first one showing hydrate.", 422)
        ms = pa._parse_ms(ev.get("acquired_utc"))
        if ms is None:
            return pa._err("no_time", "That spectrum has no acquisition time.", 422)
        rec.update({"evidence_id": ev["id"], "t": ms / 1000})
    if action in ("reject", "no_onset"):
        through = body.get("last_usable_evidence_id")
        if through:
            ev = next((e for e in pa._evidence(exp.id) if e["id"] == through), None)
            ms = pa._parse_ms(ev.get("acquired_utc")) if ev else None
            if ev is None or ms is None:
                return pa._err("evidence_not_found", "Name a spectrum or frame of this run, with an acquisition time, as the last usable observation.", 422)
            rec.update({"last_usable_evidence_id": ev["id"], "last_usable_t": ms / 1000})
        elif action == "no_onset":
            return pa._err("last_usable_required", "A verified no-onset interval needs the last usable observation (frost, a gap or unusable "
                           "spectra may end it before the last spectrum). Without one, mark the run inconclusive.", 422)
    if action in ("no_onset", "inconclusive") and not rec["note"]:
        return pa._err("reason_required", "Give the reason for this review.", 422)
    reviews = _reviews(exp)
    reviews.append(rec)
    p = _review_path(exp)
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(reviews, indent=1), encoding="utf-8")
    tmp.replace(p)
    return run_onset(key)


def _compare_rows() -> list[dict]:
    rows = []
    for c in pa._st().list_run_contexts():
        o = run_onset(c["run_id"])
        if o is None or not o["tracks"]:
            continue
        f = o["final"]
        rows.append({"run_id": o["run_id"], "name": o["name"], "created_utc": c.get("created_utc"), "coating": o["capillary"]["coating_label"],
                     "capillary": o["capillary"].get("registry_id") or o["capillary"].get("label"), "cycle": o["capillary"].get("cycle"),
                     "gas": o["conditions"]["gas"], "pressure_bar": _r(o["conditions"]["pressure"]["bar_abs"], 2),
                     "pressure_source": o["conditions"]["pressure"]["source"], "t_eq_c": _r(o["conditions"]["t_eq_c"], 2),
                     "pressure_verified": bool(o["conditions"]["pressure"].get("verified")), "measured": o["conditions"].get("measured", False),
                     "planning_only_reasons": o["conditions"].get("planning_only_reasons") or [], "outcome": f.get("outcome"),
                     "inconclusive_reason": f.get("inconclusive_reason"), "planning_estimate": f.get("planning_estimate"),
                     "found": f.get("found"), "source": f.get("source"), "confidence": f.get("confidence"), "censored": f.get("censored"),
                     "onset_utc": f.get("utc"), "induction_s": f.get("induction_s"), "induction_bracket_s": f.get("induction_bracket_s"),
                     "observed_without_onset_s": f.get("observed_without_onset_s"), "subcooling_k": f.get("subcooling_k"),
                     "subcooling_vs_pore_k": f.get("subcooling_vs_pore_k"), "flags": (o["auto"].get("flags") or []) if f.get("source") == "automatic" else [],
                     "hold_subcooling_k": f.get("hold_subcooling_k"), "induction_note": f.get("induction_note"),
                     "review": (o["review"] or {}).get("action"), "inner_diameter_um": o["capillary"].get("inner_diameter_um"),
                     "water_length_mm": o["capillary"].get("water_length_mm")})
    return rows


@router.get("/compare")
async def compare():
    """Every run with Raman spectra: coating, conditions, onset or censoring, induction time and subcooling at onset."""
    rows = _compare_rows()
    groups: dict[str, dict] = {}
    for r in rows:
        g = groups.setdefault(r["coating"], {"coating": r["coating"], "runs": 0, "with_onset": 0, "censored": 0, "induction_s": []})
        g["runs"] += 1
        g["with_onset" if r["found"] else "censored"] += 1
        if r["induction_s"] is not None:
            g["induction_s"].append(r["induction_s"])
    summary = [{**g, "median_induction_s": _r(float(np.median(g["induction_s"])), 1) if g["induction_s"] else None,
                "induction_s": None} for g in groups.values()]
    return {"runs": rows, "by_coating": sorted(summary, key=lambda g: g["coating"]), "method": METHOD,
            "note": "Medians use runs with an onset only; censored runs need survival statistics, not a median of the rest."}


# -- induction statistics across runs -------------------------------------------------------------------------------------

KM_ORDER = ("bare glass", "SBA-15", "SBA-16")


def _geometry(r: dict) -> tuple[float, float] | None:
    """(water volume [m^3], wetted wall area [m^2]) from the capillary inner diameter and the water-filled length."""
    d, L = r.get("inner_diameter_um"), r.get("water_length_mm")
    if not d or not L:
        return None
    rad, length = d * 1e-6 / 2, L * 1e-3
    return math.pi * rad * rad * length, 2 * math.pi * rad * length


def _cnt_trend(points: list[dict], gas: str | None) -> dict | None:
    """ln(rate) against T_eq^4 / (T^3 dT^2) across subcooling bins: classical nucleation theory gives a straight line whose slope
    sets the effective interfacial energy (Clausius-Clapeyron driving force). Preliminary: needs 3+ bins with events."""
    pts = [p for p in points if p["rate"] and p["dt"] and p["dt"] > 0 and p["t_eq_k"]]
    if len(pts) < 3:
        return None
    x = np.array([p["t_eq_k"] ** 4 / ((p["t_eq_k"] - p["dt"]) ** 3 * p["dt"] ** 2) for p in pts])
    y = np.log([p["rate"] for p in pts])
    slope, icpt = np.polyfit(x, y, 1)
    r2 = float(np.corrcoef(x, y)[0, 1] ** 2)
    out = {"n_bins": len(pts), "slope_k": float(slope), "intercept": float(icpt), "r2": r2,
           "note": "preliminary: classical nucleation theory, Clausius-Clapeyron driving force, a rate per run (not per volume)"}
    if gas == "CH4" and slope < 0:
        from mh100.calculations import nucleation_hazard as nh
        out["sigma_eff_j_m2"] = float((-3 * nh.KB ** 3 * nh.DH_HYD ** 2 * slope / (16 * math.pi * nh.V_HYD ** 2 * nh.R_GAS ** 2)) ** (1 / 3))
    elif gas != "CH4":
        out["note"] += "; no interfacial energy is given for CO2 (the module's hydrate constants are for CH4 hydrate)"
    return out


GROUP_FACTORS = ("gas", "coating", "capillary", "cycle")


def _factor(r: dict, f: str) -> str:
    if f == "gas":
        return r.get("gas") or "gas not recorded"
    if f == "coating":
        return r["coating"]
    if f == "capillary":
        return r.get("capillary") or "capillary not recorded"
    return f"cycle {r.get('cycle') or 1}"


def induction_statistics(rows: list[dict], gas: str | None = "CO2", group_by: str = "coating", subcooling_bin_k: float | None = 1.0,
                         include: str = "auto", pressure_bin_bar: float | None = None) -> dict:
    """Survival statistics of induction times by group. Events are interval-censored onsets [bracket start, onset spectrum];
    runs without hydrate are right-censored at their last spectrum. A rejected onset is a censored run, not a dropped one.

    ``group_by`` is ``coating``, ``coating_cycle``, or a comma list of GROUP_FACTORS. Runs are further split by hold subcooling
    (``subcooling_bin_k``) and, when given, by pressure (``pressure_bin_bar``), so groups compared with each other share the
    same driving force and pressure."""
    from mh100.calculations import survival as sv
    from mh100.calculations.equilibrium import gas_key
    from .physics import induction_planning_summary
    excluded, use = [], []
    want = gas_key(gas) if gas else None
    for r in rows:
        why = (f"gas is {r.get('gas') or 'not recorded'}, not {want}" if want and gas_key(r.get("gas")) != want
               else f"review outcome inconclusive: {r.get('inconclusive_reason') or r.get('reason') or 'no verified outcome'}"
               if r.get("outcome") == "inconclusive"
               else "measured subcooling unavailable (planning estimate only): " + "; ".join(r.get("planning_only_reasons") or [])
               if r.get("measured") is False
               else "no operator review" if include == "reviewed" and not r.get("review")
               else "the run never entered the stability zone, or its temperature is unknown"
               if not (r["found"] and r.get("induction_bracket_s")) and r.get("observed_without_onset_s") is None
               else None)
        (excluded.append({"run_id": r["run_id"], "reason": why}) if why else use.append(r))
    binw = subcooling_bin_k if subcooling_bin_k and subcooling_bin_k > 0 else None
    pbw = pressure_bin_bar if pressure_bin_bar and pressure_bin_bar > 0 else None
    factors = [f for f in group_by.split(",") if f in GROUP_FACTORS] if group_by not in ("coating", "coating_cycle") else None

    def gkey(r):
        if factors:
            name = " · ".join(_factor(r, f) for f in factors)
        else:
            name = r["coating"]
            if group_by == "coating_cycle":
                name += " · " + ("first use" if (r.get("cycle") or 1) <= 1 else "reused")
        dt = r.get("hold_subcooling_k")
        b = (math.floor(dt / binw) * binw if dt is not None else None) if binw else None
        p = r.get("pressure_bar")
        pb = (math.floor(p / pbw) * pbw if p is not None else None) if pbw else None
        return name, b, pb

    groups: dict[tuple, list[dict]] = {}
    for r in use:
        groups.setdefault(gkey(r), []).append(r)
    order = {c: i for i, c in enumerate(KM_ORDER)}
    out_groups, guards, cnt_pts = [], [], {}
    for (name, b, pb), rs in sorted(groups.items(), key=lambda kv: (kv[0][1] is None, kv[0][1] or 0, kv[0][2] is None, kv[0][2] or 0,
                                                                   order.get(kv[0][0].split(" · ")[0], 9), kv[0][0])):
        ev = [tuple(r["induction_bracket_s"]) for r in rs if r["found"] and r.get("induction_bracket_s")]
        cens = [r["observed_without_onset_s"] for r in rs if not r["found"] and r.get("observed_without_onset_s") is not None]
        times = [(lo + hi) / 2 for lo, hi in ev] + cens
        flags = [True] * len(ev) + [False] * len(cens)
        km = sv.kaplan_meier(times, flags)
        km_early = sv.kaplan_meier([lo for lo, _ in ev] + cens, flags)["median"]
        km_late = sv.kaplan_meier([hi for _, hi in ev] + cens, flags)["median"]
        ex = sv.exponential_mle(ev, cens)
        wb = sv.weibull_mle(ev, cens)
        geo = [g for r in rs if (g := _geometry(r))]
        j = {}
        if ex["lambda"] is not None and len(geo) == len(rs):
            v, a = float(np.mean([g[0] for g in geo])), float(np.mean([g[1] for g in geo]))
            j = {"j_v_m3_s": ex["lambda"] / v, "j_v_ci": [x / v for x in ex["lambda_ci"]],
                 "j_a_m2_s": ex["lambda"] / a, "j_a_ci": [x / a for x in ex["lambda_ci"]]}
        dts = [r["hold_subcooling_k"] for r in rs if r.get("hold_subcooling_k") is not None]
        plan = induction_planning_summary(ex["mean_s"]) if ex.get("mean_s") else {"available": False}
        ps = [r["pressure_bar"] for r in rs if r.get("pressure_bar") is not None]
        coatings = {r["coating"] for r in rs}
        g = {"group": name, "coating": coatings.pop() if len(coatings) == 1 else name.split(" · ")[0],
             "subcooling_bin_k": [b, b + binw] if b is not None else None,
             "pressure_bin_bar": [pb, pb + pbw] if pb is not None else None,
             "pressure_range_bar": [min(ps), max(ps)] if ps else None,
             "factors": {f: _factor(rs[0], f) for f in factors} if factors else None,
             "n": len(rs), "events": len(ev), "censored": len(cens), "run_ids": [r["run_id"] for r in rs],
             "km": {"steps": [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in st.items()} for st in km["steps"]],
                    "censored_times": km["censored_times"], "median_s": km["median"], "median_ci_s": km["median_ci"],
                    "median_range_s": [km_early, km_late]},
             "exponential": ex, "weibull": wb, **j,
             "n_without_length": len(rs) - len(geo), "subcooling_range_k": [min(dts), max(dts)] if dts else None,
             "lower_bound_runs": sum(1 for r in rs if r.get("induction_note")),
             "planning": {"runs_needed_for_20pct": plan.get("runs_needed"), "events_needed": plan.get("events_needed")} if plan.get("available") else None}
        if len(ev) < 3:
            guards.append(f"{name}: {len(ev)} event(s); rates and shapes from fewer than 3 events are very uncertain")
        if g["lower_bound_runs"]:
            guards.append(f"{name}: {g['lower_bound_runs']} run(s) were already in the stability zone when the temperature record starts "
                          "(their induction times are lower bounds)")
        if g["n_without_length"] and ex["lambda"] is not None:
            guards.append(f"{name}: {g['n_without_length']} run(s) have no water-filled length or inner diameter, so no rate per volume or area")
        out_groups.append(g)
        if ex["lambda"] is not None and dts:
            t_eq = float(np.median([r["t_eq_c"] for r in rs if r.get("t_eq_c") is not None] or [float("nan")])) + 273.15
            cnt_pts.setdefault(name, []).append({"rate": ex["lambda"], "dt": float(np.median(dts)), "t_eq_k": t_eq if math.isfinite(t_eq) else None})
    # log-rank: groups compared at the same driving force and pressure (within one subcooling bin and one pressure bin)
    tests = []
    lo_of = lambda v: v[0] if v else None
    cells = {(lo_of(g["subcooling_bin_k"]), lo_of(g["pressure_bin_bar"])) for g in out_groups}
    for b, pb in sorted(cells, key=lambda x: (x[0] is None, x[0] or 0, x[1] is None, x[1] or 0)):
        same = [g for g in out_groups if (lo_of(g["subcooling_bin_k"]), lo_of(g["pressure_bin_bar"])) == (b, pb) and g["n"] > 0]
        if len(same) < 2:
            continue

        def data(gr):
            rs = [r for r in use if r["run_id"] in gr["run_ids"]]
            ev = [(sum(r["induction_bracket_s"]) / 2, True) for r in rs if r["found"] and r.get("induction_bracket_s")]
            ce = [(r["observed_without_onset_s"], False) for r in rs if not r["found"] and r.get("observed_without_onset_s") is not None]
            return [t for t, _ in ev + ce], [e for _, e in ev + ce]

        overall = sv.log_rank({gr["group"]: data(gr) for gr in same})
        pairs = []
        if len(same) > 2:
            for i in range(len(same)):
                for k in range(i + 1, len(same)):
                    pr = sv.log_rank({same[i]["group"]: data(same[i]), same[k]["group"]: data(same[k])})
                    pairs.append({"groups": [same[i]["group"], same[k]["group"]], "chi2": pr["chi2"], "p": pr["p"]})
        tests.append({"subcooling_bin_k": [b, b + binw] if b is not None else None,
                      "pressure_bin_bar": [pb, pb + pbw] if pb is not None else None, **overall, "pairwise": pairs})
    gases = {gas_key(r.get("gas")) for r in use}
    if len(gases) > 1:
        guards.append("runs with different gases are mixed; choose one gas")
    if binw is None and len({g["subcooling_range_k"] and round(g["subcooling_range_k"][0]) for g in out_groups}) > 1:
        guards.append("no subcooling binning: groups held at different subcooling are compared directly")
    return {"gas": want, "group_by": group_by, "subcooling_bin_k": binw, "pressure_bin_bar": pbw, "include": include, "method": METHOD,
            "groups": out_groups, "log_rank": tests, "guards": guards, "excluded": excluded,
            "cnt_trend": {n: t for n, pts in cnt_pts.items() if (t := _cnt_trend(pts, want))},
            "notes": ["Onsets are interval-censored between the last spectrum without hydrate and the first with it; the Kaplan-Meier "
                      "curve places each at the middle of its bracket, and median_range_s gives the medians with every onset at the "
                      "start and at the end of its bracket.",
                      "A rejected candidate is not a no-onset observation: the run is censored only at the last usable observation the "
                      "reviewer named, otherwise it is inconclusive and listed as excluded with that reason.",
                      "Only runs with verified absolute reactor pressure and a defined temperature basis are used; a pressure declared in "
                      "the template gives a planning estimate only.",
                      "Rates assume independent runs: reusing a capillary without full dissociation carries a memory effect "
                      "(group by coating and cycle to see it)."]}


@router.get("/statistics")
async def onset_statistics(gas: str = "CO2", group_by: str = "coating", subcooling_bin_k: float = 1.0, include: str = "auto"):
    """Induction-time survival statistics by coating: Kaplan-Meier, log-rank, exponential and Weibull fits, rates per volume and
    per wall area, and how many more runs are needed."""
    if group_by not in ("coating", "coating_cycle") or include not in ("auto", "reviewed"):
        return pa._err("invalid_query", "group_by is coating or coating_cycle; include is auto or reviewed.", 422)
    return induction_statistics(_compare_rows(), gas, group_by, subcooling_bin_k, include)
