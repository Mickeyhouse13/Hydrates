"""Formation Kinetics: induction-time comparisons built only from reviewed outcomes.

Each run enters through its Run Review verdict on one outcome (default "hydrate onset"), never through the automatic onset:

  onset_confirmed  an event, interval-censored between the bracket the reviewer's verdict stored
  no_onset         right-censored at the reviewer's last usable observation
  inconclusive     excluded, with the reviewer's reason
  invalid          excluded, with the reviewer's reason
  (no verdict)     excluded: not reviewed

Time zero is entry into the hydrate stability zone (the recorded temperature first at or below T_eq at the run's pressure), as
for the automatic statistics. Runs are grouped by any of gas, coating, capillary and cycle, and split by hold subcooling and
pressure so that groups compared with each other share the same driving force and pressure. The survival statistics themselves
(Kaplan-Meier, log-rank, exponential and Weibull fits) are onset.induction_statistics, unchanged."""
from __future__ import annotations

from fastapi import APIRouter

from . import onset as on
from . import portal_api as pa
from . import raman_peaks as rp
from . import run_review as rv

router = APIRouter(prefix="/api/kinetics")

VERDICT_EXCLUDED = {"inconclusive": "reviewer: inconclusive", "invalid": "reviewer: invalid for this outcome"}


def reviewed_rows(outcome: str = "hydrate onset", study: str | None = None) -> tuple[list[dict], list[dict]]:
    """(rows in the shape onset.induction_statistics takes, runs excluded before the statistics with their reason)."""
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
                "study_group": st["group"] if st else None}
        if outcome not in outs:
            excluded.append({**base, "reason": f"the run has no outcome called {outcome!r}"})
            continue
        mine = [r for r in rv._load(exp) if r["outcome"] == outcome]
        if not mine:
            excluded.append({**base, "reason": "not reviewed"})
            continue
        v = mine[-1]
        if v["verdict"] in VERDICT_EXCLUDED:
            excluded.append({**base, "reason": f"{VERDICT_EXCLUDED[v['verdict']]}: {v['reason']}", "verdict": v["verdict"],
                             "reviewed_by": v.get("actor"), "reviewed_utc": v["utc"]})
            continue
        o = on.run_onset(rid)
        temps, _, _ = rp._temperature_series(exp, ctx)
        cond = o["conditions"]
        if v["verdict"] == "onset_confirmed":
            br = v["bracket"]
            final = {"source": "run_review", "found": True, "t": br["to_t"], "bracket_from_t": br["from_t"],
                     "evidence_id": v["onset_observation"]["id"], "confidence": "reviewed"}
            last_t = None
        else:
            final = {"source": "run_review", "found": False}
            last_t = v["censored_at"]["t"]
        on._timing(final, cond, temps, last_t, o["confinement"])
        cap = o["capillary"]
        bracket = final.get("induction_bracket_s")
        rows.append({**base, "coating": cap["coating_label"], "capillary": cap.get("registry_id") or cap.get("label"),
                     "cycle": cap.get("cycle"), "gas": cond["gas"], "pressure_bar": on._r(cond["pressure"]["bar_abs"], 2),
                     "pressure_source": cond["pressure"]["source"], "t_eq_c": on._r(cond["t_eq_c"], 2),
                     "pressure_verified": bool(cond["pressure"].get("verified")), "measured": cond.get("measured", False),
                     "planning_only_reasons": cond.get("planning_only_reasons") or [], "outcome": final.get("outcome"),
                     "planning_estimate": final.get("planning_estimate"),
                     "found": final["found"], "censored": final.get("censored"), "source": "run_review", "review": v["verdict"],
                     "verdict": v["verdict"], "reason": v["reason"], "reviewed_by": v.get("actor"), "reviewed_utc": v["utc"],
                     "evidence_links": v["links"], "onset_utc": final.get("utc"),
                     "induction_s": final.get("induction_s"), "induction_bracket_s": bracket,
                     "bracket_width_s": on._r(bracket[1] - bracket[0], 1) if bracket else None,
                     "observed_without_onset_s": final.get("observed_without_onset_s"),
                     "hold_subcooling_k": final.get("hold_subcooling_k"), "subcooling_k": final.get("subcooling_k"),
                     "induction_note": final.get("induction_note"), "t_enter_utc": cond.get("t_enter_utc"),
                     "inner_diameter_um": cap.get("inner_diameter_um"), "water_length_mm": cap.get("water_length_mm"),
                     "automatic_found": o["auto"]["found"], "zone_reasons": cond.get("reasons") or []})
    return rows, excluded


def comparison(gas: str = "CO2", group_by: str = "coating", subcooling_bin_k: float | None = 1.0, pressure_bin_bar: float | None = 2.0,
               outcome: str = "hydrate onset", study: str | None = None) -> dict:
    rows, before = reviewed_rows(outcome, study)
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
                                            "evidence_links", "t_enter_utc", "induction_note")} for m in members]
        g["bracket_width_s"] = {"max": max(widths), "median": sorted(widths)[len(widths) // 2]} if widths else None
        g["thermal_history"] = {"hold_subcooling_k": [min(dts), max(dts)] if dts else None,
                                "n_lower_bound": g["lower_bound_runs"]}
    return {**stats, "outcome": outcome, "study": study, "source": "Run Review verdicts only",
            "excluded": before + stats["excluded"], "n_reviewed_used": len(rows) - len(reasons),
            "notes": stats["notes"][:1] + [
                "Only reviewed verdicts enter: onset confirmed is an event, no onset is censored at the reviewer's last usable "
                "observation, and inconclusive, invalid or unreviewed runs are excluded and listed with their reason.",
                "Groups are split by hold subcooling and pressure, so a log-rank test only compares groups held at the same driving "
                "force and pressure.",
            ] + stats["notes"][2:]}


@router.get("/reviewed-comparison")
async def reviewed_comparison(gas: str = "CO2", group_by: str = "coating", subcooling_bin_k: float = 1.0, pressure_bin_bar: float = 2.0,
                              outcome: str = "hydrate onset", study: str = ""):
    fs = group_by.split(",")
    if not fs or any(f not in on.GROUP_FACTORS for f in fs):
        return pa._err("invalid_query", f"group_by is a comma list of: {', '.join(on.GROUP_FACTORS)}.", 422)
    return comparison(gas, group_by, subcooling_bin_k, pressure_bin_bar, outcome, study or None)
