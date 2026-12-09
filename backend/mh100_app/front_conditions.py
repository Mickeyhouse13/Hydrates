"""Step 7: the conditions during a measured front-propagation fit (pure; reads stored records, never an instrument).

window()      the fit interval placed on the run's own time axis, ONLY from frames the operator explicitly aligned to the run
conditions()  measured pressure and temperature, flow read-backs and telemetry coverage inside that window, plus subcooling when allowed
comparison()  one row per saved analysis (rate, conditions, calibration, source frames) for the cross-run comparison and its CSV

Subcooling is calculated only when the run's pressure basis is declared absolute (source_config.equilibrium_gate) and the repository's
equilibrium model returns a temperature for the measured pressure. The temperature is labelled: the rail sensor reading (measured at the
rail, not in the fluid) or the fluid ESTIMATE (rail + the unvalidated Phase 7 offset, 0.34 +/- 0.08 K). The reported spread is the spread of
the per-sample subcooling over the interval (plus the offset estimate for the fluid basis); sensor accuracy and the equilibrium model's own
uncertainty are NOT included, and the output says so."""
from __future__ import annotations

import csv
import io
import math
import statistics
import urllib.parse

from . import physics
from .source_config import equilibrium_gate

ALIGN_TOLERANCE_S = 1.0            # alignment offsets must agree with the acquisition-time differences to within this
FULL_COVERAGE = 0.9                # display label only ("full" vs "partial"); it never gates a number
RAIL_LABEL = "rail temperature: measured by the rail sensor, not in the fluid"
FLUID_LABEL = "fluid temperature: ESTIMATED as rail + 0.34 K (Phase 7 offset model, unvalidated)"
EQ_REFERENCE = "hydrate equilibrium temperature at the mean measured pressure: repository primary model (Klauda-Sandler via P2F, else its cached curve)"
SUBCOOLING_NOTE = ("Spread = standard deviation of the per-sample subcooling over the window (fluid basis: combined with the 0.08 K offset estimate). "
                   "Sensor accuracy and the equilibrium model's own uncertainty are not included.")


def _stats(vals: list[float]) -> dict:
    n = len(vals)
    return {"n": n, "mean": statistics.fmean(vals), "min": min(vals), "max": max(vals), "sd": statistics.stdev(vals) if n > 1 else 0.0}


def window(result: dict, evidence_by_id: dict[str, dict], key: str) -> dict:
    """The span of run time the fitted frames cover. Needs every fitted frame explicitly aligned on one axis, consistently."""
    fit = [p for p in result.get("points", []) if p.get("in_fit")]
    reasons: list[str] = []
    if not fit:
        return {"available": False, "reasons": ["The analysis has no fitted frames."]}
    rows = []
    for p in fit:
        al = (evidence_by_id.get(p["evidence_id"]) or {}).get("alignment")
        if not al or al.get("x") is None:
            reasons.append(f"Frame {p['evidence_id']} is not explicitly aligned to the run's time axis.")
        else:
            rows.append((p["t_s"], float(al["x"]), al["time_basis"]))
    if reasons:
        return {"available": False, "reasons": reasons}
    kinds = {r[2] for r in rows}
    if len(kinds) > 1:
        return {"available": False, "reasons": ["The fitted frames are aligned on different time axes."]}
    rows.sort()
    t0, x0 = rows[0][0], rows[0][1]
    worst = max(abs((x - x0) - (t - t0)) for t, x, _ in rows)
    if worst > ALIGN_TOLERANCE_S:
        return {"available": False, "reasons": [f"The frames' alignment to the run disagrees with their acquisition times by up to {worst:.1f} s "
                                                f"(limit {ALIGN_TOLERANCE_S:.0f} s), so the interval cannot be placed on the run timeline."]}
    xs = [x for _, x, _ in rows]
    kind = rows[0][2]
    basis = "timestamp" if kind == "source_timestamp" else "elapsed"
    lo, hi = min(xs), max(xs)
    q = {"run": key, "basis": basis, "from": f"{lo:.3f}", "to": f"{hi:.3f}"}
    return {"available": True, "reasons": [], "time_basis": kind, "basis": basis, "x_from": lo, "x_to": hi, "duration_s": hi - lo,
            "frame_ids": [p["evidence_id"] for p in fit], "max_alignment_disagreement_s": worst,
            "chart_link": "/thermal?" + urllib.parse.urlencode(q), "unit": "epoch seconds (UTC)" if basis == "timestamp" else "seconds since run start"}


def _coverage(xs: list[float], lo: float, hi: float) -> dict:
    span = hi - lo
    if not xs:
        return {"status": "none", "n_samples": 0, "window_s": span, "fraction": 0.0, "max_gap_s": span, "start_gap_s": span, "end_gap_s": span}
    xs = sorted(xs)
    gaps = [b - a for a, b in zip(xs, xs[1:])]
    covered = xs[-1] - xs[0]
    frac = min(1.0, covered / span) if span > 0 else 1.0
    return {"status": "full" if frac >= FULL_COVERAGE else "partial", "n_samples": len(xs), "window_s": span, "fraction": frac,
            "max_gap_s": max(gaps) if gaps else None, "start_gap_s": xs[0] - lo, "end_gap_s": hi - xs[-1]}


def run_gas(exp, ctx: dict | None = None) -> str | None:
    """The guest gas a run recorded (run meta first, else the experiment's sample)."""
    g = ((ctx or {}).get("meta") or {}).get("gas")
    return g or (getattr(exp, "sample", None) or {}).get("gas")


def conditions(win: dict, tele: dict, x_of, gas: str | None = None) -> dict:
    """tele = the run's telemetry record (portal_api._telemetry); x_of(sample, kind) gives a sample's place on the run axis."""
    if not win["available"]:
        return {"available": False, "reasons": win["reasons"], "window": win}
    if not tele.get("available"):
        return {"available": False, "reasons": [tele.get("reason") or "The run's telemetry is not available."], "window": win}
    kind = tele["time_basis"]["kind"]
    if kind != win["time_basis"]:
        return {"available": False, "window": win, "reasons": [f"The frames are aligned on the {win['time_basis']} axis but the run's telemetry is on the {kind} axis."]}
    lo, hi = win["x_from"], win["x_to"]
    inside = [(x, s) for s in tele["samples"] if (x := x_of(s, kind)) is not None and lo - 1e-9 <= x <= hi + 1e-9]
    cov = _coverage([x for x, _ in inside], lo, hi)
    out = {"available": True, "reasons": [], "window": win, "coverage": cov, "pressure_basis": tele["pressure_basis"], "source_mode": tele["source_mode"],
           "bound_revision": tele["bound_revision"], "pressure": None, "temperature": None, "flow": None, "subcooling": None}
    if not inside:
        out["reasons"].append("No telemetry samples fall inside the interval.")
        out["subcooling"] = {"available": False, "reasons": ["No telemetry samples fall inside the interval."]}
        out["flow"] = {"available": False, "reason": "No telemetry samples fall inside the interval."}
        return out
    samples = [s for _, s in inside]
    ps = [(s["upstream_pressure_bar"], s["rail_temperature_c"]) for s in samples if s["upstream_pressure_bar"] is not None and s["rail_temperature_c"] is not None]
    out["pressure"] = {**_stats([p for p, _ in ps]), "unit": "bar", "basis": tele["pressure_basis"], "channel": "upstream pressure"}
    out["temperature"] = {**_stats([t for _, t in ps]), "unit": "degC", "label": RAIL_LABEL, "kinds": sorted({str(s.get("kind")) for s in samples if s.get("kind")})}
    fl = {}
    for name, field, unit in (("water", "flow_h2o_ul_min", "uL/min"), ("methane", "flow_ch4_sccm", "sccm")):
        v = [s[field] for s in samples if s.get(field) is not None]
        if v:
            fl[name] = {**_stats(v), "unit": unit}
    out["flow"] = ({"available": True, **fl} if fl else {"available": False, "reason": "No flow read-backs were recorded with this run's samples."})
    out["subcooling"] = subcooling(ps, tele["pressure_basis"], gas)
    return out


def subcooling(ps: list[tuple[float, float]], pressure_basis: str, gas: str | None = None) -> dict:
    gate = equilibrium_gate(pressure_basis)
    if not gate["usable"]:
        return {"available": False, "reasons": [gate["reason"]]}
    if physics.equilibrium_key(gas) is None:
        return {"available": False, "reasons": [f"There is no hydrate equilibrium curve for {gas} (available: CH4, CO2), so no subcooling is calculated."]}
    if not ps:
        return {"available": False, "reasons": ["No paired pressure and temperature samples in the interval."]}
    per = []
    for p, t in ps:
        teq = physics.t_eq_c(p, gas)
        if teq is None or not math.isfinite(teq):
            return {"available": False, "reasons": [f"The equilibrium model returns no temperature at {p:.2f} bar, so no equilibrium reference is established."]}
        per.append((teq, t))
    rail = [teq - t for teq, t in per]
    fluid = [teq - (t + physics.FLUID_OFFSET_K) for teq, t in per]
    sd_f = statistics.stdev(fluid) if len(fluid) > 1 else 0.0
    sd_r = statistics.stdev(rail) if len(rail) > 1 else 0.0
    return {"available": True, "reasons": [], "equilibrium_reference": physics.equilibrium_reference(gas), "gas": physics.equilibrium_key(gas), "t_eq_c_mean": statistics.fmean(t for t, _ in per),
            "note": SUBCOOLING_NOTE,
            "rail": {"basis": "rail", "label": RAIL_LABEL, "mean_k": statistics.fmean(rail), "spread_k": sd_r, "n": len(rail)},
            "fluid_estimate": {"basis": "fluid_estimate", "label": FLUID_LABEL, "mean_k": statistics.fmean(fluid),
                               "spread_k": math.hypot(sd_f, physics.FLUID_OFFSET_SIGMA_K), "n": len(fluid),
                               "offset_k": physics.FLUID_OFFSET_K, "offset_sigma_k": physics.FLUID_OFFSET_SIGMA_K}}


# ---------------------------------------------------------------------------------------------- comparison

COMPARE_COLUMNS = ["plotted", "exclusion_reason", "source_mode", "analysis_id", "run_id", "experiment_id", "created_utc", "interval_t_from_s", "interval_t_to_s",
                   "window_basis", "window_from", "window_to", "n_fit_points", "rate_um_s", "rate_sigma_total_um_s", "rate_ci95_halfwidth_um_s",
                   "rate_sigma_fit_um_s", "rate_sigma_calibration_um_s", "rate_px_s_not_plotted", "um_per_px", "um_per_px_sigma",
                   "calibration_reference", "subcooling_basis", "subcooling_k", "subcooling_spread_k", "equilibrium_reference", "pressure_mean_bar",
                   "pressure_basis", "rail_temperature_mean_c", "flow_water_ul_min", "flow_methane_sccm", "telemetry_samples", "telemetry_coverage",
                   "frame_ids", "frame_links", "chart_link", "analysis_link"]


def _rng(v):
    """A numeric filter bound from a query string value."""
    if v in (None, ""):
        return None
    try:
        f = float(v)
    except (TypeError, ValueError):
        return None
    return f if math.isfinite(f) else None


SOURCE_LABELS = {"SIMULATION": "Simulation", "CSV_IMPORT": "Imported data (review)"}


def row(a: dict, cond: dict, key: str, ev_link, basis: str, flow_filter: dict, source_mode: str | None = None, source_filter: str | None = None) -> dict:
    """a = saved analysis row (storage), cond = conditions(); basis = 'fluid_estimate' | 'rail'. Pure; decides whether the point is plotted and why not."""
    r = a["payload"]["result"]
    ph, fit = r["physical"], r["fit"]
    win = cond.get("window") or {}
    sub = (cond.get("subcooling") or {})
    sel = sub.get(basis) if sub.get("available") else None
    fl = cond.get("flow") or {}
    why: list[str] = []
    if not (ph and ph.get("available")):
        why.append("no physical rate (" + "; ".join((ph or {}).get("reasons") or ["no fit"]) + ")")
    if not cond.get("available"):
        why.append("conditions unavailable (" + "; ".join(cond.get("reasons") or []) + ")")
    elif sel is None:
        why.append("subcooling not established (" + "; ".join(sub.get("reasons") or ["no data"]) + ")")
    for name, lo_k, hi_k in (("water", "water_min", "water_max"), ("methane", "methane_min", "methane_max")):
        lo, hi = flow_filter.get(lo_k), flow_filter.get(hi_k)
        if lo is None and hi is None:
            continue
        v = (fl.get(name) or {}).get("mean") if fl.get("available") else None
        if v is None:
            why.append(f"no {name} flow reading to compare")
        elif (lo is not None and v < lo) or (hi is not None and v > hi):
            why.append(f"{name} flow {v:.4g} outside the chosen comparison range")
    if source_filter and source_mode != source_filter:
        why.append(f"source {SOURCE_LABELS.get(source_mode or '', source_mode or 'unknown')} is not the selected source")
    pts = [p for p in r["points"] if p["in_fit"]]
    frame_ids = [p["evidence_id"] for p in pts]
    cov = cond.get("coverage") or {}
    pr, tm = cond.get("pressure") or {}, cond.get("temperature") or {}
    return {
        "plotted": not why, "exclusion_reason": " | ".join(why) or None,
        "source_mode": source_mode, "source_label": SOURCE_LABELS.get(source_mode or "", source_mode or "unknown"),
        "analysis_id": a["id"], "run_id": a["run_id"], "experiment_id": a["experiment_id"], "created_utc": a["created_utc"],
        "interval": r["interval"], "window": {k: win.get(k) for k in ("basis", "x_from", "x_to")} if win.get("available") else None,
        "n_fit_points": fit.get("n") if fit and fit.get("available") else None,
        "rate_um_s": ph.get("v_um_s") if ph and ph.get("available") else None,
        "rate_sigma_total_um_s": ph.get("sigma_total_um_s") if ph and ph.get("available") else None,
        "rate_ci95_halfwidth_um_s": ph.get("ci95_halfwidth_um_s") if ph and ph.get("available") else None,
        "rate_sigma_fit_um_s": ph.get("sigma_fit_um_s") if ph and ph.get("available") else None,
        "rate_sigma_calibration_um_s": ph.get("sigma_cal_um_s") if ph and ph.get("available") else None,
        "rate_px_s": fit.get("v_px_s") if fit and fit.get("available") else None,
        "um_per_px": ph.get("um_per_px") if ph and ph.get("available") else None,
        "um_per_px_sigma": ph.get("um_per_px_sigma") if ph and ph.get("available") else None,
        "calibration_reference": ph.get("calibration_reference") if ph and ph.get("available") else None,
        "subcooling_basis": basis if sel else None, "subcooling_k": sel["mean_k"] if sel else None, "subcooling_spread_k": sel["spread_k"] if sel else None,
        "subcooling_label": sel["label"] if sel else None, "equilibrium_reference": sub.get("equilibrium_reference") if sel else None,
        "pressure_mean_bar": pr.get("mean"), "pressure_basis": cond.get("pressure_basis"), "rail_temperature_mean_c": tm.get("mean"),
        "flow_water_ul_min": (fl.get("water") or {}).get("mean") if fl.get("available") else None,
        "flow_methane_sccm": (fl.get("methane") or {}).get("mean") if fl.get("available") else None,
        "telemetry_samples": cov.get("n_samples"), "telemetry_coverage": cov.get("fraction"),
        "frame_ids": frame_ids, "frame_links": [ev_link(key, i) for i in frame_ids],
        "chart_link": win.get("chart_link") if win.get("available") else None,
        "analysis_link": f"/hydrate?view=run-analysis&run={key}&analysis={a['id']}", "key": key,
    }


def comparison_csv(rows: list[dict]) -> bytes:
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(COMPARE_COLUMNS)

    def f(v):
        return "" if v is None else (repr(v) if isinstance(v, float) else v)
    for r in rows:
        iv, win = r["interval"], r["window"] or {}
        w.writerow([("yes" if r["plotted"] else "no"), r["exclusion_reason"] or "", r["source_mode"] or "", r["analysis_id"], r["run_id"] or "", r["experiment_id"], r["created_utc"],
                    f(iv.get("t_from_s")), f(iv.get("t_to_s")), win.get("basis") or "", f(win.get("x_from")), f(win.get("x_to")), f(r["n_fit_points"]),
                    f(r["rate_um_s"]), f(r["rate_sigma_total_um_s"]), f(r["rate_ci95_halfwidth_um_s"]), f(r["rate_sigma_fit_um_s"]),
                    f(r["rate_sigma_calibration_um_s"]), f(r["rate_px_s"]), f(r["um_per_px"]), f(r["um_per_px_sigma"]), r["calibration_reference"] or "",
                    r["subcooling_basis"] or "", f(r["subcooling_k"]), f(r["subcooling_spread_k"]), r["equilibrium_reference"] or "",
                    f(r["pressure_mean_bar"]), r["pressure_basis"] or "", f(r["rail_temperature_mean_c"]), f(r["flow_water_ul_min"]), f(r["flow_methane_sccm"]),
                    f(r["telemetry_samples"]), f(r["telemetry_coverage"]), ";".join(r["frame_ids"]), ";".join(r["frame_links"]), r["chart_link"] or "",
                    r["analysis_link"]])
    return buf.getvalue().encode("utf-8")
