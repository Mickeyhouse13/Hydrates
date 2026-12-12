"""Formation Kinetics: induction-time comparisons built only from reviewed outcomes.

Each run enters through its Run Review verdict on one outcome (default "hydrate onset"), never through the automatic onset:

  onset_confirmed  an event, interval-censored between the bracket the reviewer's verdict stored
  no_onset         right-censored at the reviewer's last usable observation
  inconclusive     excluded, with the reviewer's reason
  invalid          excluded, with the reviewer's reason
  (no verdict)     excluded: not reviewed

Which runs enter is decided by analysis_eligibility (one rule shared with Run Review and exports). Time zero is the
protocol-defined time zero from the run's study plan (entry into the hydrate stability zone for a run outside a study). Runs are grouped by any of gas, coating, capillary and cycle, and split by hold subcooling and
pressure so that groups compared with each other share the same driving force and pressure. The survival statistics themselves
(Kaplan-Meier, log-rank, exponential and Weibull fits) are onset.induction_statistics, unchanged."""
from __future__ import annotations

import csv
import io
import statistics

from fastapi import APIRouter
from fastapi.responses import Response

from . import onset as on
from .capillaries import coating_label
from . import portal_api as pa
from . import raman_peaks as rp
from . import run_review as rv
from . import analysis_eligibility as ae

router = APIRouter(prefix="/api/kinetics")

VERDICT_EXCLUDED = {"inconclusive": "reviewer: inconclusive", "invalid": "reviewer: invalid for this outcome"}


def reviewed_rows(outcome: str = "hydrate onset", study: str | None = None, include_simulated: bool = False) -> tuple[list[dict], list[dict]]:
    """(rows in the shape onset.induction_statistics takes, runs excluded before the statistics with their reason).

    Inclusion is the run's analysis eligibility (analysis_eligibility.assess), the same rule Run Review and exports show: the
    default cohort (completed, reviewed, experimental source) and an eligible induction-time result. Simulated runs enter only
    when ``include_simulated`` is set, and stay labelled."""
    rows, excluded = [], []
    for c in pa._st().list_run_contexts():
        rid = c["run_id"]
        exp, ctx = pa._resolve(rid)
        if exp is None:
            continue
        st = ((ctx or {}).get("meta") or {}).get("study")
        if study and (st or {}).get("id", "none") != study:
            continue
        outs = [o["name"] for o in rv._outcomes(ctx)]
        base = {"run_id": rid, "name": (ctx or {}).get("name") or exp.title, "study": st["id"] if st else None,
                "study_group": st["group"] if st else None, "source_mode": (ctx or {}).get("source_mode")}
        if outcome not in outs:
            excluded.append({**base, "reason": f"the run has no outcome called {outcome!r}", "codes": ["NO_SUCH_OUTCOME"]})
            continue
        el, got = ae.assess(exp, ctx, rid)
        base.update({"simulated": el["source"]["simulated"], "eligibility_rule": el["rule_version"]})
        cohort = [r for r in el["cohort"]["reasons"] if not (include_simulated and r["code"] == "SIMULATED_SOURCE")
                  and r["code"] != "OUTCOME_NEEDS_REVIEW"]          # the outcome's own, more specific reasons follow
        item = next(i for i in el["analyses"] if i["analysis"] == "induction_statistics")
        v = got["verdict"]
        who = {"verdict": v["verdict"], "reviewed_by": v.get("actor"), "reviewed_utc": v["utc"]} if v else {}
        if not item["eligible"] or cohort:
            reasons = cohort + [r for r in item["reasons"] if r["text"] not in {x["text"] for x in cohort}]
            excluded.append({**base, **who, "reason": "; ".join(r["text"] for r in reasons), "codes": [r["code"] for r in reasons],
                             "status": item["status"]})
            continue
        o, cond, temps, tz = got["onset"], dict(got["cond"]), got["temps"], got["time_zero"]
        cond["t_enter"] = tz["t"]                                    # the protocol-defined time zero
        cond["already_inside_at_start"] = bool(cond.get("already_inside_at_start")) and tz["rule"] == "stability_zone_entry"
        if v["verdict"] == "onset_confirmed":
            br = v["bracket"]
            final = {"source": "run_review", "found": True, "t": br["to_t"], "bracket_from_t": br["from_t"],
                     "evidence_id": v["onset_observation"]["id"], "confidence": v.get("confidence")}
            last_t = None
        else:
            final = {"source": "run_review", "found": False}
            last_t = v["censored_at"]["t"]
        on._timing(final, cond, temps, last_t, o["confinement"])
        cap = o["capillary"]
        bracket = final.get("induction_bracket_s")
        if final.get("found") and v["bracket"]["from_t"] is None and bracket:
            bracket = [0.0, bracket[1]]                              # lower bound unknown: anywhere after time zero
        rows.append({**base, "coating": cap["coating_label"], "capillary": cap.get("registry_id") or cap.get("label"),
                     "cycle": cap.get("cycle"), "gas": cond["gas"], "pressure_bar": on._r(cond["pressure"]["bar_abs"], 2),
                     "pressure_source": cond["pressure"]["source"], "t_eq_c": on._r(cond["t_eq_c"], 2),
                     "pressure_verified": True, "measured": True, "planning_only_reasons": [], "outcome": final.get("outcome"),
                     "found": final["found"], "censored": final.get("censored"), "source": "run_review", "review": v["verdict"],
                     "verdict": v["verdict"], "reason": v["reason"], "reviewed_by": v.get("actor"), "reviewed_utc": v["utc"],
                     "review_revision": v.get("revision"), "detection": v.get("detection"), "confidence": v.get("confidence"),
                     "lower_bound": (v.get("bracket") or {}).get("lower_bound"),
                     "evidence_links": v["links"], "onset_utc": final.get("utc"),
                     "induction_s": final.get("induction_s"), "induction_bracket_s": bracket,
                     "bracket_width_s": on._r(bracket[1] - bracket[0], 1) if bracket else None,
                     "observed_without_onset_s": final.get("observed_without_onset_s"),
                     "hold_subcooling_k": final.get("hold_subcooling_k"), "subcooling_k": final.get("subcooling_k"),
                     "induction_note": final.get("induction_note"), "t_enter_utc": tz["utc"], "time_zero": tz,
                     "inner_diameter_um": cap.get("inner_diameter_um"), "water_length_mm": cap.get("water_length_mm"),
                     "automatic_found": o["auto"]["found"], "zone_reasons": cond.get("reasons") or [],
                     "equilibrium_model": next(i for i in el["analyses"] if i["analysis"] == "measured_subcooling")["equilibrium_model"]})
    return rows, excluded


def comparison(gas: str = "CO2", group_by: str = "coating", subcooling_bin_k: float | None = 1.0, pressure_bin_bar: float | None = 2.0,
               outcome: str = "hydrate onset", study: str | None = None, include_simulated: bool = False) -> dict:
    rows, before = reviewed_rows(outcome, study, include_simulated)
    stats = on.induction_statistics(rows, gas, group_by, subcooling_bin_k, "auto", pressure_bin_bar)
    by_id = {r["run_id"]: r for r in rows}
    reasons = {e["run_id"]: e["reason"] for e in stats["excluded"]}
    for e in stats["excluded"]:                                      # the statistics' own exclusions, made specific
        r = by_id.get(e["run_id"]) or {}
        if r.get("zone_reasons"):
            e["reason"] = "; ".join(r["zone_reasons"])
        e.update({k: r.get(k) for k in ("name", "study", "study_group", "verdict")})
    for g in stats["groups"]:
        members = [by_id[i] for i in g["run_ids"]]
        widths = [m["bracket_width_s"] for m in members if m.get("bracket_width_s") is not None]
        dts = [m["hold_subcooling_k"] for m in members if m.get("hold_subcooling_k") is not None]
        g["runs"] = [{k: m.get(k) for k in ("run_id", "name", "verdict", "reason", "reviewed_by", "reviewed_utc", "induction_s",
                                            "induction_bracket_s", "bracket_width_s", "observed_without_onset_s", "hold_subcooling_k",
                                            "pressure_bar", "pressure_source", "capillary", "cycle", "study", "study_group",
                                            "evidence_links", "t_enter_utc", "induction_note", "simulated", "detection",
                                            "confidence", "lower_bound", "review_revision")} for m in members]
        g["bracket_width_s"] = {"max": max(widths), "median": sorted(widths)[len(widths) // 2]} if widths else None
        g["thermal_history"] = {"hold_subcooling_k": [min(dts), max(dts)] if dts else None,
                                "n_lower_bound": g["lower_bound_runs"]}
        caps = [m.get("capillary") or f"unrecorded:{m['run_id']}" for m in members]
        g["n_capillaries"] = len(set(caps))
        g["repeated_capillaries"] = sorted({c for c in caps if caps.count(c) > 1 and not c.startswith("unrecorded:")})
        if g["repeated_capillaries"]:
            stats["guards"].append(f"{g['group']}: {len(members)} runs on {g['n_capillaries']} capillaries; repeated cycles on one capillary "
                                   "are related observations, so tests and fitted rates treat them as independent only as an exploratory approximation")
    return {**stats, "outcome": outcome, "study": study, "source": "Run Review verdicts only", "eligibility_rule": ae.RULE_VERSION,
            "include_simulated": include_simulated,
            "n_capillaries": len({m.get("capillary") or f"unrecorded:{m['run_id']}" for m in rows if m["run_id"] not in reasons}),
            "matching": {"declared": ["gas", "group factors: " + group_by] + (["study " + study] if study else []),
                         "measured": [f"hold subcooling within {subcooling_bin_k} K bins" if subcooling_bin_k else "hold subcooling not binned",
                                      f"reactor pressure within {pressure_bin_bar} bar bins" if pressure_bin_bar else "pressure not binned"]},
            "km_note": "The Kaplan-Meier curve places each reviewed onset at the middle of its interval: an approximation for display. "
                       "Onset intervals are kept as intervals in the exports and in the exponential and Weibull fits.",
            "cohort_rule": "completed, reviewed runs from experimental sources" + (", plus simulated runs (labelled)" if include_simulated else ""),
            "excluded": before + stats["excluded"], "n_reviewed_used": len(rows) - len(reasons),
            "notes": stats["notes"][:1] + [
                "Only reviewed verdicts enter: onset confirmed is an event, no onset is censored at the reviewer's last usable "
                "observation, and inconclusive, invalid or unreviewed runs are excluded and listed with their reason.",
                "Groups are split by hold subcooling and pressure, so a log-rank test only compares groups held at the same driving "
                "force and pressure.",
            ] + stats["notes"][2:]}


CSV_COLUMNS = ["group", "run_id", "name", "simulated", "capillary", "cycle", "study", "study_group", "verdict", "detection", "confidence",
               "review_revision", "reviewed_by", "reviewed_utc", "time_zero_utc", "onset_from_s", "onset_to_s", "lower_bound",
               "censored_at_s", "hold_subcooling_k", "pressure_bar", "pressure_source", "excluded_reason", "reason_codes"]


def comparison_csv(out: dict) -> str:
    """Every run of a reviewed comparison, one row each: onset intervals stay intervals (from, to), censored runs carry their
    censor time, and excluded runs carry their reason and codes."""
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\n")
    w.writerow([f"# reviewed induction-time comparison; outcome {out['outcome']}; rule {out['eligibility_rule']}; cohort {out['cohort_rule']}"])
    w.writerow(CSV_COLUMNS)
    for g in out["groups"]:
        for r in g["runs"]:
            b = r.get("induction_bracket_s") or [None, None]
            w.writerow([g["group"], r["run_id"], r.get("name"), bool(r.get("simulated")), r.get("capillary"), r.get("cycle"), r.get("study"),
                        r.get("study_group"), r.get("verdict"), r.get("detection"), r.get("confidence"), r.get("review_revision"),
                        r.get("reviewed_by"), r.get("reviewed_utc"), r.get("t_enter_utc"), b[0], b[1], r.get("lower_bound"),
                        r.get("observed_without_onset_s"), r.get("hold_subcooling_k"), r.get("pressure_bar"), r.get("pressure_source"), "", ""])
    for e in out["excluded"]:
        w.writerow(["excluded", e["run_id"], e.get("name"), bool(e.get("simulated")), "", "", e.get("study"), "", e.get("verdict"), "", "", "", "", "",
                    "", "", "", "", "", "", "", "", e["reason"], " ".join(e.get("codes") or [])])
    return buf.getvalue()


def _coating_class(label: str | None) -> str:
    if not label or label == "coating not recorded":
        return "not recorded"
    return "uncoated" if label == "bare glass" else "coated"


def compare_my_runs(gas: str = "CO2", study: str | None = None, subcooling_tolerance_k: float = 1.0, pressure_tolerance_bar: float = 2.0,
                    include_simulated: bool = False) -> dict:
    """Uncoated against coated: counts of runs and capillaries, reviewed onset outcomes, eligible front rates, the conditions
    each group was held at, and every run left out with its reason. Groups compared share hold subcooling and pressure within
    the tolerances given."""
    from . import front_analysis_api as fa
    onset = comparison(gas, "coating", subcooling_tolerance_k or None, pressure_tolerance_bar or None, study=study, include_simulated=include_simulated)
    classes: dict[str, dict] = {}
    def cls(name):
        return classes.setdefault(name, {"class": name, "coatings": set(), "runs": set(), "capillaries": set(), "events": 0, "censored": 0,
                                         "subcooling_k": [], "pressure_bar": [], "onset_groups": [], "front_rates": []})
    for g in onset["groups"]:
        c = cls(_coating_class(g.get("coating")))
        c["coatings"].add(g.get("coating") or "coating not recorded")
        c["onset_groups"].append({"group": g["group"], "n": g["n"], "events": g["events"], "censored": g["censored"],
                                  "median_s": g["km"]["median_s"], "median_range_s": g["km"]["median_range_s"],
                                  "subcooling_bin_k": g["subcooling_bin_k"], "pressure_bin_bar": g["pressure_bin_bar"],
                                  "n_capillaries": g["n_capillaries"]})
        c["events"] += g["events"]; c["censored"] += g["censored"]
        for r in g["runs"]:
            c["runs"].add(r["run_id"]); c["capillaries"].add(r.get("capillary") or f"unrecorded:{r['run_id']}")
            if r.get("hold_subcooling_k") is not None: c["subcooling_k"].append(r["hold_subcooling_k"])
            if r.get("pressure_bar") is not None: c["pressure_bar"].append(r["pressure_bar"])
    excluded = [{"run_id": e["run_id"], "name": e.get("name"), "result": "detectable onset", "reason": e["reason"], "codes": e.get("codes") or []}
                for e in onset["excluded"]]
    for row in fa._compare_rows("rail", {"water_min": None, "water_max": None, "methane_min": None, "methane_max": None}):
        el = row.get("eligibility") or {}
        if not el.get("judged_analysis"):
            continue
        key = row.get("run_id") or row["experiment_id"]
        exp, ctx = pa._resolve(key)
        cap = (((ctx or {}).get("meta") or {}).get("capillary")) or {}
        label = coating_label(cap)
        if el["front_propagation_rate"]["status"] != "eligible" or (el.get("cohort") and not (include_simulated and set(el["cohort"]) <= {"SIMULATED_SOURCE"})):
            reasons = el.get("front_reasons") or []
            excluded.append({"run_id": key, "name": (ctx or {}).get("name"), "result": "front propagation rate",
                             "reason": "; ".join(reasons) or "not in the study cohort (" + ", ".join(el.get("cohort") or []) + ")",
                             "codes": (el["front_propagation_rate"].get("codes") or []) + (el.get("cohort") or [])})
            continue
        c = cls(_coating_class(label))
        c["coatings"].add(label)
        c["front_rates"].append({"run_id": key, "analysis_id": row["analysis_id"], "rate_um_s": row.get("rate_um_s"),
                                 "sigma_um_s": row.get("rate_sigma_total_um_s"), "capillary": cap.get("registry_id") or cap.get("label")})
        c["capillaries"].add(cap.get("registry_id") or cap.get("label") or "unrecorded")
    out = []
    for name in ("uncoated", "coated", "not recorded"):
        if name not in classes:
            continue
        c = classes[name]
        rates = [f["rate_um_s"] for f in c["front_rates"] if f["rate_um_s"] is not None]
        out.append({"class": name, "coatings": sorted(c["coatings"]), "n_runs": len(c["runs"] | {f["run_id"] for f in c["front_rates"]}),
                    "n_capillaries": len(c["capillaries"]), "onset": {"events": c["events"], "censored": c["censored"], "groups": c["onset_groups"]},
                    "front_rate": {"n": len(rates), "mean_um_s": statistics.fmean(rates) if rates else None,
                                   "sd_um_s": statistics.stdev(rates) if len(rates) > 1 else None, "runs": c["front_rates"]},
                    "conditions": {"hold_subcooling_k": [min(c["subcooling_k"]), max(c["subcooling_k"])] if c["subcooling_k"] else None,
                                   "pressure_bar": [min(c["pressure_bar"]), max(c["pressure_bar"])] if c["pressure_bar"] else None}})
    return {"gas": gas, "study": study, "tolerances": {"subcooling_k": subcooling_tolerance_k, "pressure_bar": pressure_tolerance_bar},
            "include_simulated": include_simulated, "eligibility_rule": ae.RULE_VERSION, "cohort_rule": onset["cohort_rule"],
            "groups": out, "excluded": excluded, "log_rank": onset["log_rank"], "guards": onset["guards"], "km_note": onset["km_note"],
            "note": "Uncoated is bare glass; coated is any registered coating. Onset groups compared share hold subcooling and pressure "
                    "within the tolerances. Repeated cycles on one capillary are related observations: comparisons are exploratory "
                    "until the design has enough distinct capillaries."}


@router.get("/compare-my-runs")
async def compare_my_runs_api(gas: str = "CO2", study: str = "", subcooling_tolerance_k: float = 1.0, pressure_tolerance_bar: float = 2.0,
                              include_simulated: bool = False):
    return compare_my_runs(gas, study or None, subcooling_tolerance_k, pressure_tolerance_bar, include_simulated)


@router.get("/reviewed-comparison.csv")
async def reviewed_comparison_csv(gas: str = "CO2", group_by: str = "coating", subcooling_bin_k: float = 1.0, pressure_bin_bar: float = 2.0,
                                  outcome: str = "hydrate onset", study: str = "", include_simulated: bool = False):
    fs = group_by.split(",")
    if not fs or any(f not in on.GROUP_FACTORS for f in fs):
        return pa._err("invalid_query", f"group_by is a comma list of: {', '.join(on.GROUP_FACTORS)}.", 422)
    out = comparison(gas, group_by, subcooling_bin_k or None, pressure_bin_bar or None, outcome, study or None, include_simulated)
    return Response(comparison_csv(out), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="reviewed_induction_comparison.csv"'})


@router.get("/reviewed-comparison")
async def reviewed_comparison(gas: str = "CO2", group_by: str = "coating", subcooling_bin_k: float = 1.0, pressure_bin_bar: float = 2.0,
                              outcome: str = "hydrate onset", study: str = "", include_simulated: bool = False):
    fs = group_by.split(",")
    if not fs or any(f not in on.GROUP_FACTORS for f in fs):
        return pa._err("invalid_query", f"group_by is a comma list of: {', '.join(on.GROUP_FACTORS)}.", 422)
    return comparison(gas, group_by, subcooling_bin_k, pressure_bin_bar, outcome, study or None, include_simulated)
