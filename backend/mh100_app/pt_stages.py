"""Cooling-and-hold runs (protocol E): the measured check behind each stage, and the run's stage-marked P-T record.

Live: ``on_frame`` keeps the recent readings of the running stage. ``live_check`` compares them with the plan, and run_control
refuses to confirm a stage, or to enter a pressure-dependent one, while the check says it cannot. Nothing here commands an
instrument; in SIMULATION only, ``plan_at`` also tells the simulated stage which path to follow.

Record: ``record`` rebuilds, from the saved samples and run events alone, the measured path, when each stage started and ended,
when the path entered the region where hydrate is thermodynamically favored (a model statement), and the reviewed hydrate
observation (an evidence statement). The two are always separate. A pressure that was not measured is reported as unavailable,
never replaced by the planned one or by the pump's pressure.
"""
from __future__ import annotations

import collections
import csv
import io
import time

import numpy as np

FRESH_S = 10.0          # an older latest reading is stale; also the longest gap allowed inside a stabilization window
ARRIVED_S = 10.0        # cooling is finished after this long at the hold temperature
ENTER_N = 3             # consecutive samples inside the region before the crossing is reported (noise at the boundary)
MAX_TRACE = 1500
CHECKED = ("stabilize", "cool", "hold")
NO_PRESSURE = "No verified absolute reactor pressure is recorded with this run. Pump pressure is not reactor pressure and is not used."

_live: dict[str, dict] = {}


# -- the plan ---------------------------------------------------------------------------------------------------------

def settings_of(ctx: dict | None) -> dict | None:
    return (((ctx or {}).get("template_snapshot") or {}).get("template") or {}).get("settings")


def needs_pressure(role: str, st: dict) -> bool:
    return role in CHECKED and not st.get("bench")


def planned_t(role: str, st: dict, in_stage_s: float) -> float | None:
    if role in ("baseline", "stabilize"):
        return st["start_c"]
    if role == "cool":
        return max(st["hold_c"], st["start_c"] - st["cooling_k_per_min"] * max(in_stage_s, 0.0) / 60.0)
    return st["hold_c"] if role == "hold" else None


# -- the live check ---------------------------------------------------------------------------------------------------

def _channel(samples, k: int, now: float, target: float, tol: float) -> dict:
    t, v = next(((s[0], s[k]) for s in reversed(samples) if s[k] is not None), (None, None))
    age = None if t is None else max(now - t, 0.0)
    state = "missing" if t is None else "stale" if age > FRESH_S else "ok"
    dev = None if v is None else v - target
    return {"state": state, "value": v, "age_s": age, "target": target, "tolerance": tol, "deviation": dev,
            "within": state == "ok" and abs(dev) <= tol}


def _window(samples, k: int, a: float, now: float, target: float, tol: float) -> str | None:
    """Why the readings in [a, now] do not all hold the target without a gap, or None when they do."""
    pts = [(s[0], s[k]) for s in samples if s[k] is not None and a <= s[0] <= now]
    if not pts:
        return "no valid reading in the window"
    edges = [a, *(p[0] for p in pts), now]
    if max(y - x for x, y in zip(edges, edges[1:])) > FRESH_S:
        return f"a gap longer than {FRESH_S:g} s in the window"
    out = sum(1 for _, v in pts if abs(v - target) > tol)
    return f"{out} of {len(pts)} readings in the window outside ±{tol:g}" if out else None


def assess(role: str, st: dict, samples, stage_start: float, now: float) -> dict:
    """samples: (time, temperature or None, absolute reactor pressure or None), oldest first, one entry per real reading."""
    press = needs_pressure(role, st)
    in_stage = max(now - stage_start, 0.0)
    final = st["start_c"] if role in ("baseline", "stabilize") else st["hold_c"]
    temp = _channel(samples, 1, now, final, st["t_tol_k"])
    plan = planned_t(role, st, in_stage)
    temp["planned_now"] = plan
    temp["from_plan"] = None if temp["value"] is None or plan is None else temp["value"] - plan
    pres = _channel(samples, 2, now, st["pressure_bar"], st["p_tol_bar"]) if press else None
    why: list[str] = []
    out = {"role": role, "in_stage_s": in_stage, "bench": bool(st.get("bench")), "temperature": temp, "pressure": pres,
           "pressure_required": press, "need_s": None, "reasons": why, "early_end_allowed": False}
    if role not in CHECKED:
        return {**out, "met": True}
    if temp["state"] != "ok":
        why.append(f"Temperature is {temp['state']}.")
    if pres is not None and pres["state"] != "ok":
        why.append(f"Reactor pressure is {pres['state']}." + (f" {NO_PRESSURE}" if pres["state"] == "missing" else ""))
    data_ok = not why
    if role == "hold":
        out["need_s"] = need = st["hold_min"] * 60.0
        if in_stage < need:
            why.append(f"The hold has run {in_stage / 60:.1f} of {st['hold_min']:g} min.")
            out["early_end_allowed"] = data_ok
        return {**out, "met": not why}
    out["need_s"] = need = st["window_s"] if role == "stabilize" else min(ARRIVED_S, st["window_s"])
    if data_ok and in_stage < need:
        why.append(f"The {need:g} s window is not complete yet.")
    elif data_ok:
        checks = [("Temperature", 1, final, st["t_tol_k"])] + ([("Reactor pressure", 2, st["pressure_bar"], st["p_tol_bar"])] if press else [])
        for name, k, target, tol in checks:
            bad = _window(samples, k, now - need, now, target, tol)
            if bad:
                why.append(f"{name}: {bad}.")
    return {**out, "met": not why}


def begin(ctx: dict, wall: float | None = None) -> None:
    st = settings_of(ctx)
    if st is not None:
        _live[ctx["run_id"]] = {"st": st, "roles": [s.get("role") or "" for s in ctx["template_snapshot"]["steps"]], "index": 0,
                                "start": wall or time.time(), "met": False, "samples": collections.deque(),
                                "basis": ctx["source_snapshot"]["config"].get("pressure_basis"), "mode": ctx["source_mode"]}


def stage_started(run_id: str, index: int, wall: float | None = None) -> None:
    live = _live.get(run_id)
    if live is not None:
        live.update(index=index, start=wall or time.time(), met=False)


def end(run_id: str) -> None:
    _live.pop(run_id, None)


def _reading(s: dict | None) -> tuple[float | None, float | None]:
    """(time, value) of one channel, counted once: a repeated feed reading is not a new one."""
    if not s or s.get("quality") != "ok" or not isinstance(s.get("value"), (int, float)) or s.get("repeat"):
        return None, None
    return s.get("source_unix_s") or s.get("received_unix_s"), float(s["value"])


def on_frame(run_id: str, frame: dict, add_event) -> None:
    live = _live.get(run_id)
    wall = frame.get("sampled_wall_unix_s")
    if live is None or not isinstance(wall, (int, float)):
        return
    values = frame.get("values") or {}
    tt, t = _reading(values.get("te_control_temp_c" if live["mode"] == "LAB_CONTROLLER" else "t_rail_c"))
    pt, p = _reading(values.get("p_up_bar"))
    if live["basis"] != "absolute":
        p = None                                       # a gauge or unknown basis cannot be compared with absolute targets
    if t is not None:
        live["samples"].append((tt or wall, t, None))
    if p is not None:
        live["samples"].append((pt or wall, None, p))
    keep = live["st"]["window_s"] + 3 * FRESH_S
    while live["samples"] and live["samples"][0][0] < wall - keep:
        live["samples"].popleft()
    role = live["roles"][live["index"]]
    if role not in CHECKED:
        return
    c = assess(role, live["st"], live["samples"], live["start"], wall)
    if c["met"] != live["met"] and (c["met"] or role == "stabilize"):
        live["met"] = c["met"]
        add_event({"run_id": run_id, "ts_utc": _iso(wall), "kind": "stage_criteria_met" if c["met"] else "stage_criteria_lost",
                   "step_index": live["index"], "dedupe_key": None,
                   "detail": {"role": role, "temperature_c": c["temperature"]["value"],
                              "pressure_bar_abs": (c["pressure"] or {}).get("value"), "reasons": c["reasons"]}})


def live_check(run_id: str, index: int | None = None, now: float | None = None) -> dict | None:
    """The current stage's check, or, for ``index``, what that stage would need on entering it now."""
    live = _live.get(run_id)
    if live is None:
        return None
    now = now or time.time()
    i = live["index"] if index is None else index
    return {"index": i, **assess(live["roles"][i], live["st"], live["samples"], live["start"] if i == live["index"] else now, now)}


def entry_refusal(run_id: str, index: int) -> str | None:
    """Why a stage cannot be entered now (its pressure is missing or stale), or None."""
    c = live_check(run_id, index)
    if c is None or not c["pressure_required"] or c["pressure"]["state"] == "ok":
        return None
    state = c["pressure"]["state"]
    return (f"Reactor pressure is {state}, and this stage depends on it. " + (NO_PRESSURE + " " if state == "missing" else "")
            + "For a temperature-only rehearsal, create an unpressurized bench test.")


def plan_at(run_id: str, now: float) -> tuple[float, float] | None:
    """(temperature, pressure) the plan asks for now: the path the SIMULATED stage follows. Never sent to an instrument."""
    live = _live.get(run_id)
    if live is None:
        return None
    t = planned_t(live["roles"][live["index"]], live["st"], now - live["start"])
    return (live["st"]["hold_c"] if t is None else t), live["st"]["pressure_bar"] or 1.013


# -- the saved record -------------------------------------------------------------------------------------------------

def _iso(unix_s: float | None) -> str | None:
    from .portal_api import _utc
    return _utc(unix_s)


def curve(gas: str | None) -> dict | None:
    """The gas's own equilibrium curve over its model's range. None for a gas with no curve."""
    from . import physics
    key = physics.equilibrium_key(gas)
    if key is None:
        return None
    m = physics._model() if key == "CH4" else physics._gas_model(key)
    pts = [(physics.t_eq_c(float(x), key), float(x)) for x in np.linspace(m.p_min / 1e5, m.p_max / 1e5, 80)]
    pts = [q for q in pts if q[0] is not None]
    return {"gas": key, "t_c": [q[0] for q in pts], "p_bar": [q[1] for q in pts], "model": physics.equilibrium_model(key)}


def _points(exp, ctx) -> tuple[list[tuple], dict, float | None]:
    """(time, T or None, P or None), time in s since run start (imported data: since its first sample); why a channel is missing;
    and the unix time of zero."""
    from . import portal_api as pa
    tele = pa._telemetry(exp, ctx)
    lab, imported = tele["source_mode"] == "LAB_CONTROLLER", tele["source_mode"] == "CSV_IMPORT"
    ms = pa._parse_ms(ctx.get("started_utc"))
    zero = None if ms is None else ms / 1000
    if not tele.get("available"):
        return [], {"temperature": tele.get("reason"), "pressure": tele.get("reason")}, zero
    absolute = tele.get("pressure_basis") == "absolute"
    if imported:
        first = next((s["source_timestamp_utc"] for s in tele["samples"] if s.get("source_timestamp_utc")), None)
        zero = pa._parse_ms(first) / 1000 if first else None

    def lab_value(s: dict, channel: str):
        c = (s.get("channels") or {}).get(channel) or {}
        return c.get("value") if c.get("quality") == "ok" and not c.get("repeat") else None

    out = []
    for s in tele["samples"]:
        stamp = pa._parse_ms(s.get("source_timestamp_utc")) if imported else None
        x = s.get("t_run_s") if not imported else stamp / 1000 - zero if stamp is not None and zero is not None else s.get("t_s")
        if x is None:
            continue
        t, p = (lab_value(s, "te_control_temp_c"), lab_value(s, "p_up_bar")) if lab else (s.get("rail_temperature_c"), s.get("upstream_pressure_bar"))
        p = p if absolute else None
        if t is not None or p is not None:
            out.append((float(x), t, p))
    out.sort(key=lambda r: r[0])
    return out, {"temperature": None if any(r[1] is not None for r in out) else "No temperature was recorded with this run.",
                 "pressure": None if any(r[2] is not None for r in out) else NO_PRESSURE if absolute or lab else
                 f"The recorded pressure's basis is {tele.get('pressure_basis') or 'unknown'}, not absolute, so it is not plotted."}, zero


def _stages(ctx: dict, events: list[dict], zero: float | None, last_s: float) -> list[dict]:
    from .portal_api import _parse_ms
    imported = ctx["source_mode"] == "CSV_IMPORT"
    rel = lambda e: None if zero is None else (_parse_ms(e["ts_utc"]) or 0) / 1000 - zero
    out = [{"index": i, "number": i + 1, "id": s["id"], "title": s["title"], "role": s.get("role") or "", "target": s.get("target"),
            "start_s": None, "end_s": None, "criteria_met_s": None, "advanced_s": None, "status": "not reached", "confirmed_by": None,
            "note": None} for i, s in enumerate(ctx["template_snapshot"]["steps"])]
    finished = None
    for e in events:
        k, d, i = e["kind"], e.get("detail") or {}, e.get("step_index")
        if imported:                                                   # its stages are marked on the record, not timed by the wall clock
            if k == "stage_mark":
                out[i]["start_s"], out[i]["status"] = float(d["t_s"]), "marked"
        elif k == "started":
            out[0]["start_s"] = 0.0
        elif k == "step_changed" and d.get("action") == "next" and out[d["to"]]["start_s"] is None:
            out[d["to"]]["start_s"] = rel(e)
        elif k in ("finished", "interrupted"):
            finished = rel(e) if k == "finished" else last_s           # an interruption is logged at the restart, long after the last sample
        elif k == "stage_criteria_met" and out[i]["criteria_met_s"] is None:
            out[i]["criteria_met_s"] = rel(e)
        elif k in ("step_confirmed", "step_skipped"):
            out[i].update(status="confirmed" if k == "step_confirmed" else "skipped", confirmed_by=e.get("actor"), advanced_s=rel(e),
                          note=d.get("reason") or d.get("deviations") or d.get("notes") or None)
    started = [s for s in out if s["start_s"] is not None]
    for a, b in zip(started, [*started[1:], None]):
        a["end_s"] = b["start_s"] if b else finished
        if a["status"] == "not reached":
            a["status"] = "open" if finished is None else "not confirmed"
    return out


def _gap_limit(pts, k: int) -> float:
    """The longest normal spacing of a channel: the freshness limit, or three sample intervals for a slower log."""
    ts = [r[0] for r in pts if r[k] is not None]
    return max(FRESH_S, 3 * float(np.median(np.diff(ts)))) if len(ts) > 2 else FRESH_S


def _at(pts, k: int, t: float, limit: float) -> float | None:
    best = min((r for r in pts if r[k] is not None), key=lambda r: abs(r[0] - t), default=None)
    return best[k] if best is not None and abs(best[0] - t) <= limit else None


def _gaps(pts, k: int, a: float, b: float, limit: float) -> list[list[float]]:
    """Spans in [a, b] with no valid reading for longer than the limit."""
    edges = [a, *(r[0] for r in pts if r[k] is not None and a <= r[0] <= b), b]
    return [[round(x, 1), round(y, 1)] for x, y in zip(edges, edges[1:]) if y - x > limit]


def _region(pts, gas: str, bench: bool, no_pressure: str | None, eq: dict | None) -> dict:
    """When the measured path entered the model's hydrate region, judged sample by sample at each sample's own pressure."""
    base = {"t_s": None, "state": "unavailable", "reason": None}
    if bench:
        return {**base, "reason": "Unpressurized bench test: there is no hydrate region to enter."}
    if no_pressure:
        return {**base, "reason": no_pressure}
    both = [r for r in pts if r[1] is not None and r[2] is not None]
    if eq is None or not both:
        return {**base, "reason": f"No hydrate equilibrium curve for {gas}." if eq is None else "No sample holds both temperature and pressure."}
    teq = np.interp([r[2] for r in both], eq["p_bar"], eq["t_c"], left=np.nan, right=np.nan)
    if np.all(np.isnan(teq)):
        return {**base, "reason": f"Every recorded pressure is outside the model's range ({eq['p_bar'][0]:.0f}-{eq['p_bar'][-1]:.0f} bar abs)."}
    inside = [bool(r[1] <= x) for r, x in zip(both, teq)]               # a pressure outside the model's range (NaN) is never "inside"
    for i in range(len(inside) - ENTER_N + 1):
        if all(inside[i:i + ENTER_N]):
            return {**base, "state": "entered", "t_s": both[i][0], "t_c": both[i][1], "p_bar": both[i][2], "already_inside_at_start": i == 0}
    return {**base, "state": "not entered", "reason": "The measured path did not enter the region."}


def _hydrate(key: str, exp, ctx, zero: float | None, live: bool) -> dict:
    """What the evidence says, from Run Review. An automatic candidate is never called a detection."""
    from . import run_review as rr
    rel = lambda o: None if not o or o.get("t") is None or zero is None else o["t"] - zero
    base = {"state": "not reviewed", "last_negative_s": None, "first_positive_s": None}
    reviews = rr._load(exp)
    for o in rr._outcomes(ctx):
        r = rr.current(reviews, o["name"])
        if r is None:
            continue
        who = {"outcome": o["name"], "verdict": r["verdict"], "actor": r.get("actor"), "utc": r["utc"], "confidence": r.get("confidence")}
        if r["verdict"] == "onset_confirmed":
            pos, neg = r.get("onset_observation"), r.get("last_negative_observation")
            return {**base, **who, "state": "detected", "detection": rr.DETECTION.get(r.get("detection")), "first_positive": pos,
                    "last_negative": neg, "first_positive_s": rel(pos), "last_negative_s": rel(neg)}
        if r["verdict"] == "no_onset":
            last = r.get("last_usable_observation")
            return {**base, **who, "state": "not detected", "last_negative": last, "last_negative_s": rel(last)}
        return {**base, **who, "state": r["verdict"]}
    a = {} if live else rr._automatic(key) or {}
    if a.get("found"):
        return {**base, "candidate_s": rel(a), "candidate": {k: a.get(k) for k in ("utc", "evidence_id", "confidence")}}
    return base


def _evidence(exp, zero: float | None, stages: list[dict]) -> None:
    """The spectra and frames acquired during each stage. An item with no acquisition time belongs to no stage."""
    from . import portal_api as pa
    ev = [] if zero is None else sorted(((pa._parse_ms(e["acquired_utc"]) / 1000 - zero, e) for e in pa._evidence(exp.id) if e.get("acquired_utc")),
                                        key=lambda x: x[0])
    for s in stages:
        a, b = s["start_s"], s["end_s"]
        s["evidence"] = [{"id": e["id"], "kind": "spectrum" if e["kind"] == "raman" else "frame", "path": e["file"], "t_s": round(t, 1),
                          "arrival_time_only": bool(e.get("arrival_time_only"))}
                         for t, e in ev if a is not None and a <= t and (b is None or t < b)]


def record(key: str, full: bool = False) -> dict | None:
    from . import portal_api as pa
    from .run_review import temperature_channel
    exp, ctx = pa._resolve(key)
    if exp is None:
        return None
    st = settings_of(ctx)
    if st is None:
        return {"available": False, "reason": "This run does not use the cooling-and-hold protocol (E), so it has no measured stages."}
    pts, missing, zero = _points(exp, ctx)
    stages = _stages(ctx, pa._st().list_run_events(ctx["run_id"]), zero, pts[-1][0] if pts else 0.0)
    mode, live, bench = ctx["source_mode"], ctx["status"] in ("running", "paused"), bool(st.get("bench"))
    lt, lp = _gap_limit(pts, 1), _gap_limit(pts, 2)
    for s in stages:
        s.update(t_c=None, p_bar=None, gaps={"temperature": [], "pressure": []}, max_from_plan_k=None)
        a, b = s["start_s"], s["end_s"] if s["end_s"] is not None else (pts[-1][0] if pts else 0.0)
        if a is None:
            continue
        s["t_c"], s["p_bar"] = _at(pts, 1, a, lt), _at(pts, 2, a, lp)
        if b > a:
            s["gaps"] = {"temperature": _gaps(pts, 1, a, b, lt), "pressure": _gaps(pts, 2, a, b, lp) if needs_pressure(s["role"], st) else []}
        if s["role"] in CHECKED:
            s["max_from_plan_k"] = max((abs(r[1] - planned_t(s["role"], st, r[0] - a)) for r in pts if r[1] is not None and a <= r[0] < b), default=None)
    _evidence(exp, zero, stages)
    eq = None if bench else curve(st["gas"])
    step = 1 if full else max(1, -(-len(pts) // MAX_TRACE))
    trace = pts[::step] + ([pts[-1]] if pts and (len(pts) - 1) % step else [])
    _, label, location = temperature_channel(mode)
    started = [s for s in stages if s["start_s"] is not None]

    def planned(t: float) -> float | None:
        s = next((x for x in reversed(started) if x["start_s"] <= t), None)
        return planned_t(s["role"], st, t - s["start_s"]) if s else None
    return {"available": True, "run_id": ctx["run_id"], "status": ctx["status"], "live": live, "settings": st, "source_mode": mode,
            "simulated": mode == "SIMULATION", "can_mark": mode == "CSV_IMPORT" and ctx["status"] == "running", "zero_utc": _iso(zero),
            "time_basis": "seconds since the first imported sample" if mode == "CSV_IMPORT" else "seconds since run start",
            "time_zero_s": next((s["start_s"] for s in stages if s["role"] == "cool"), None),
            "temperature": {"label": label, "location": location, "missing": missing["temperature"]},
            "pressure": {"label": "Reactor pressure, upstream, absolute", "missing": missing["pressure"]},
            "trace": {"t_s": [r[0] for r in trace], "t_c": [r[1] for r in trace], "p_bar": [r[2] for r in trace],
                      "planned_c": [planned(r[0]) for r in trace], "n_samples": len(pts)},
            "stages": stages, "region": _region(pts, st["gas"], bench, missing["pressure"], eq),
            "hydrate": _hydrate(key, exp, ctx, zero, live), "equilibrium": eq}


def trajectory_csv(rec: dict) -> bytes:
    """Every sample of the path with its stage, the planned temperature and the model's T_eq. Blank means not measured."""
    st, eq, zero = rec["settings"], rec["equilibrium"], rec["time_zero_s"]
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["t_s", "t_from_cooling_start_s", "stage", "stage_id", "temperature_c", "planned_temperature_c", "reactor_pressure_bar_abs",
                "planned_pressure_bar_abs", "model_t_eq_c", "subcooling_k"])
    started = [s for s in rec["stages"] if s["start_s"] is not None]
    n = lambda v, d=4: "" if v is None or v != v else round(v, d)
    tr = rec["trace"]
    for t, tc, p, plan in zip(tr["t_s"], tr["t_c"], tr["p_bar"], tr["planned_c"]):
        s = next((x for x in reversed(started) if x["start_s"] <= t), None)
        teq = float(np.interp(p, eq["p_bar"], eq["t_c"], left=np.nan, right=np.nan)) if eq and p is not None else None
        w.writerow([n(t, 3), n(None if zero is None else t - zero, 3), s["number"] if s else "", s["id"] if s else "", n(tc),
                    n(plan), n(p),
                    n(st["pressure_bar"] if s and needs_pressure(s["role"], st) else None), n(teq), n(None if teq is None or tc is None else teq - tc)])
    return buf.getvalue().encode("utf-8")


def mark_refusal(rec: dict, index: int, t_s: float) -> str | None:
    """Why stage ``index`` of an imported run cannot start at ``t_s``: outside the data, or out of order with the other marks."""
    if not rec.get("can_mark"):
        return "Stage starts are marked by hand only on imported data, while its review session is running."
    if not 0 <= index < len(rec["stages"]):
        return f"There is no stage {index + 1}."
    ts = rec["trace"]["t_s"]
    if not ts or not ts[0] - 0.5 <= t_s <= ts[-1] + 0.5:
        return "That time is outside the imported data."
    for s in rec["stages"]:
        if s["start_s"] is not None and ((s["index"] < index and s["start_s"] >= t_s) or (s["index"] > index and s["start_s"] <= t_s)):
            return f"Stage {index + 1} would be out of order with stage {s['number']} ({s['title']})."
    return None
