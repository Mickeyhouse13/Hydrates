"""Induction statistics of automated nucleation cycling (Controller/cycling.py), from a run's "cycling_result" events.

Each cycle watched for a formation after its baseline: "nucleated" at watched_s, "censored" (nothing formed in watched_s), or
"void" (hydrate formed before watching began; it carries no waiting time and is left out). Cycles of one program are analysed
together with mh100.calculations.survival:
- the Kaplan-Meier curve, and the constant rate with its exact interval;
- the Weibull shape, which tests that constant rate (k = 1). Leaving void cycles out is only unbiased when it holds;
- a log-rank comparison of the first and second half of the cycles. Cycles on one capillary are not independent draws if
  melting leaves something behind (the memory effect); a drift between the halves is its simplest sign."""
from __future__ import annotations

from collections import defaultdict

from mh100._lazy import lazy

survival = lazy("mh100.calculations.survival")
MIN_EVENTS = 3


def analyse(events: list[dict]) -> dict:
    groups = defaultdict(list)
    for e in events:
        data = (e.get("detail") or {}).get("data")
        if e.get("kind") == "cycling_result" and isinstance(data, dict) and data.get("outcome") in ("nucleated", "censored", "void"):
            groups[tuple(sorted((k, v) for k, v in (data.get("program") or {}).items() if k != "cycles"))].append(data)
    if not groups:
        return {"available": False, "reason": "No nucleation cycles were recorded in this run.", "groups": []}
    return {"available": True, "groups": [_group(dict(key), rows) for key, rows in groups.items()]}


def _group(program: dict, rows: list[dict]) -> dict:
    used = [r for r in rows if r["outcome"] != "void"]
    times, formed = [float(r["watched_s"]) for r in used], [r["outcome"] == "nucleated" for r in used]
    n = {k: sum(r["outcome"] == k for r in rows) for k in ("nucleated", "censored", "void")}
    target, t_eq = program.get("target_c"), program.get("t_eq_c")
    out = {"program": program, "n": n, "simulated": any(r.get("simulated") for r in rows),
           "subcooling_k": round(t_eq - target, 3) if target is not None and t_eq is not None else None,
           "subcooling_note": "From the equilibrium temperature the operator entered, and the cold block, not the fluid.",
           "cycles": rows, "survival": None, "rate": None, "weibull": None, "halves": None, "warnings": []}
    if n["void"] > 0.5 * len(rows):
        out["warnings"].append("More than half of the cycles formed before watching began: nucleation is too fast for this program. "
                               "Use a warmer target.")
    if not used:
        out["warnings"].append("Hydrate formed before watching began in every cycle: there is no waiting time to analyse.")
        return out
    exact = [(t, t) for t, f in zip(times, formed) if f]
    censored = [t for t, f in zip(times, formed) if not f]
    out["survival"] = survival.kaplan_meier(times, formed)
    out["rate"] = survival.exponential_mle(exact, censored)
    out["weibull"] = survival.weibull_mle([(max(a, 1e-3), max(b, 1e-3)) for a, b in exact], censored, min_events=MIN_EVENTS)
    half = len(used) // 2
    if sum(formed[:half]) >= MIN_EVENTS and sum(formed[half:]) >= MIN_EVENTS:
        out["halves"] = {"p": survival.log_rank({"first": (times[:half], formed[:half]), "second": (times[half:], formed[half:])})["p"]}
        if out["halves"]["p"] is not None and out["halves"]["p"] < 0.05:
            out["warnings"].append("The first and second half of the cycles differ: the cycles may not be independent (a memory effect, or a drift).")
    lo, hi = out["weibull"]["k_ci"]
    if lo is not None and hi is not None and not lo <= 1 <= hi:
        out["warnings"].append("The waiting times do not fit a constant rate (Weibull shape differs from 1): do not use the mean or the rate, "
                               "and void cycles may bias the curve.")
    if 0 < n["nucleated"] < 10:
        out["warnings"].append("Fewer than 10 formations: the interval is wide.")
    return out
