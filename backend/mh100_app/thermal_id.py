"""Thermal identification of the cooling stage from recorded runs (read-only: uses what was logged, sends nothing).

Every setpoint change in a recording is a step test of the temperature loop. From the stage (cold-block) temperature, the
setpoint and, when it was recorded, the controller's drive (output power %, or TEC current), this module gives:

* Closed-loop step metrics per step: dead time, time to 63 %, 10-90 % rise, overshoot, settling time and steady error.
* An open-loop plant model fitted to all recorded data where the drive varies:
      tau * dT/dt = (T_free - T) + K * u(t - theta)
  tau = plant time constant, K = temperature change per unit drive (negative when more drive cools), T_free = the stage's
  temperature with no drive, theta = transport delay. Fitted by least squares on dT/dt with theta scanned; R^2 reported.
* Heat-leak line: the steady drive needed to hold each setpoint. Its slope is the stage's heat leak in drive units per kelvin and
  its zero-drive intercept is the free-running temperature, a cross-check on T_free from the plant fit.

The stage sensor is the controller's own (MP-2444 thermistor in the copper cold block): results describe the cold block, not the
fluid. Drive is in the controller's units (% of output, or A); converting to watts needs the module's electrical and thermal
characteristics, which are not recorded."""
from __future__ import annotations

import math

import numpy as np

from .run_series import RunSeries, Series, on_grid

TEMPERATURE = ("te_control_temp_c", "t_rail_c")
SETPOINT = ("te_setpoint_c", "t_rail_setpoint_c")
DRIVE = (("te_output_power_pct", "%"), ("tec_current_a", "A"))
MIN_STEP_K = 0.5            # smaller setpoint changes are not analysed as steps
MIN_SEGMENT_S = 30.0
SETPOINT_CHANGE_K = 0.05


def _noise(v: np.ndarray) -> float:
    """Reading noise from successive differences (robust; independent of slow trends)."""
    d = np.diff(v)
    if len(d) < 3:
        return 0.0
    return float(1.4826 * np.median(np.abs(d - np.median(d))) / math.sqrt(2))


def _first(t, mask):
    idx = np.flatnonzero(mask)
    return float(t[idx[0]]) if len(idx) else None


def segments(t: np.ndarray, sp: np.ndarray) -> list[tuple[int, int]]:
    """Index ranges [i0, i1) of constant setpoint."""
    if len(t) == 0:
        return []
    cuts = [0] + [i for i in range(1, len(sp)) if abs(sp[i] - sp[i - 1]) > SETPOINT_CHANGE_K] + [len(t)]
    return [(a, b) for a, b in zip(cuts[:-1], cuts[1:]) if b - a >= 5 and t[b - 1] - t[a] >= MIN_SEGMENT_S]


def step_metrics(t: np.ndarray, temp: np.ndarray, sp: float, noise: float, drive: np.ndarray | None) -> dict | None:
    """Closed-loop response of one constant-setpoint segment that starts away from its setpoint."""
    t = t - t[0]
    t_start = float(np.median(temp[: max(2, min(5, len(temp) // 10))]))
    step = sp - t_start
    if abs(step) < MIN_STEP_K:
        return None
    frac = (temp - t_start) / step                       # 0 at the start, 1 at the setpoint
    band = max(0.1, 3 * noise)
    dead = _first(t, frac >= max(0.05, 2 * noise / abs(step)))
    t10, t63, t90 = _first(t, frac >= 0.1), _first(t, frac >= 0.632), _first(t, frac >= 0.9)
    overshoot = max(0.0, float(np.max(frac) - 1.0)) * 100
    outside = np.flatnonzero(np.abs(temp - sp) > band)
    settled = outside[-1] + 1 < len(t) if len(outside) else True
    settle_t = (float(t[outside[-1] + 1]) if len(outside) else 0.0) if settled else None
    tail = slice(int(len(t) * 0.8), None)
    tail_ok = settle_t is not None and t[int(len(t) * 0.8)] >= settle_t
    steady_drive = float(np.nanmean(drive[tail])) if drive is not None and tail_ok and np.isfinite(drive[tail]).any() else None
    return {"setpoint_c": round(sp, 3), "start_c": round(t_start, 3), "step_k": round(step, 3), "duration_s": round(float(t[-1]), 1),
            "dead_time_s": None if dead is None else round(dead, 1),
            "t63_s": None if t63 is None else round(t63, 1),
            "rise_10_90_s": None if t10 is None or t90 is None else round(t90 - t10, 1),
            "overshoot_pct": round(overshoot, 1), "settling_band_k": round(band, 3),
            "settling_s": None if settle_t is None else round(settle_t, 1),
            "steady_error_k": round(float(np.mean(temp[tail]) - sp), 3) if tail_ok else None,
            "steady_drive": None if steady_drive is None else round(steady_drive, 3),
            "settled": settle_t is not None}


def fit_plant(t: np.ndarray, temp: np.ndarray, drive: np.ndarray, max_delay_s: float = 30.0) -> dict | None:
    """Least-squares fit of tau*dT/dt = (T_free - T) + K*u(t - theta) on a uniform resampling of the record."""
    ok = np.isfinite(temp) & np.isfinite(drive)
    if ok.sum() < 30:
        return None
    t, temp, drive = t[ok], temp[ok], drive[ok]
    dt = float(np.median(np.diff(t)))
    if not dt > 0:
        return None
    grid = np.arange(t[0], t[-1], dt)
    keep = np.ones(len(grid), bool)
    i = np.clip(np.searchsorted(t, grid), 1, len(t) - 1)
    keep &= (t[i] - t[i - 1]) <= 5 * dt                   # not across recording gaps
    T = np.interp(grid, t, temp)
    U = np.interp(grid, t, drive)
    if np.std(U) < 1e-6 or np.std(T) < 1e-6:
        return None
    # smooth before differentiating: a short centred moving average (5 samples)
    k = 5 if len(T) > 20 else 1
    Ts = np.convolve(T, np.ones(k) / k, mode="same")
    dTdt = np.gradient(Ts, dt)
    best = None
    for d in range(0, int(max_delay_s / dt) + 1):
        y = dTdt[d + k: len(T) - k]
        X = np.c_[Ts[d + k: len(T) - k], U[k: len(T) - k - d], np.ones(len(y))]
        m = keep[d + k: len(T) - k] & keep[k: len(T) - k - d]
        if m.sum() < 20:
            break
        coef, *_ = np.linalg.lstsq(X[m], y[m], rcond=None)
        res = y[m] - X[m] @ coef
        ss = float(np.sum((y[m] - y[m].mean()) ** 2))
        r2 = 1 - float(np.sum(res ** 2)) / ss if ss > 0 else 0.0
        if best is None or r2 > best[0]:
            best = (r2, d, coef, int(m.sum()), X[m], res)
    if best is None:
        return None
    r2, d, (a, b, c), n, X, res = best
    r2, a, b, c = float(r2), float(a), float(b), float(c)
    # Identifiability: when the drive is (almost) a fixed linear function of the temperature, as with a purely proportional
    # response or one clean exponential step, the plant and the loop cannot be told apart and the fit, however good its R^2,
    # is not unique. Measured by how much of the drive the temperature alone explains.
    xu = np.c_[X[:, 0], np.ones(len(X))]
    cu, *_ = np.linalg.lstsq(xu, X[:, 1], rcond=None)
    su = float(np.sum((X[:, 1] - X[:, 1].mean()) ** 2))
    collinear = 1 - float(np.sum((X[:, 1] - xu @ cu) ** 2)) / su if su > 0 else 1.0
    try:
        cov = np.linalg.inv(X.T @ X) * float(res @ res) / max(n - 3, 1)
        rel_se_tau = float(math.sqrt(cov[0, 0]) / abs(a))          # se(tau)/tau = se(a)/|a|
    except np.linalg.LinAlgError:
        rel_se_tau = math.inf
    base = {"r2": round(r2, 3), "n_points": n, "sample_interval_s": round(dt, 2), "drive_explained_by_temperature": round(collinear, 4),
            "tau_rel_se": round(rel_se_tau, 3) if math.isfinite(rel_se_tau) else None}
    if collinear > 0.99:
        return {**base, "usable": False,
                "reason": "The drive moved in lockstep with the temperature in this record (temperature explains "
                          f"{collinear:.1%} of it), so the stage and its controller cannot be told apart. Records with several "
                          "setpoint steps under PID integral action, or a drive step with the loop open, can be identified."}
    if not a < 0:
        return {**base, "usable": False, "reason": "The fit gave no stable time constant (the record has too little excitation)."}
    tau = -1.0 / a
    reason = ("R² below 0.5: the model explains too little of the record to be trusted." if r2 < 0.5 else
              "The time constant is poorly determined (standard error above 20 %)." if rel_se_tau > 0.2 else None)
    return {**base, "usable": reason is None, "tau_s": round(tau, 1), "gain_k_per_unit": round(b * tau, 4), "t_free_c": round(c * tau, 2),
            "delay_s": round(d * dt, 1), "reason": reason,
            "note": "Standard error assumes independent residuals; successive readings are correlated, so it is a lower bound."}


def heat_leak(steps: list[dict]) -> dict | None:
    pts = [(s["setpoint_c"], s["steady_drive"]) for s in steps if s.get("steady_drive") is not None]
    sps = {round(p[0], 1) for p in pts}
    if len(sps) < 2:
        return {"usable": False, "n_setpoints": len(sps),
                "reason": "Needs settled holds at two or more setpoints."}
    x, y = np.array([p[0] for p in pts]), np.array([p[1] for p in pts])
    slope, icpt = np.polyfit(x, y, 1)
    return {"usable": True, "n_setpoints": len(sps), "points": [{"setpoint_c": float(a), "drive": float(b)} for a, b in pts],
            "drive_per_k": round(float(slope), 4), "zero_drive_c": round(float(-icpt / slope), 2) if slope else None}


def identify(rs: RunSeries) -> dict:
    out = {"run_id": rs.run_id, "source_mode": rs.source_mode, "available": False}
    if not rs.available:
        return {**out, "reason": rs.reason}
    tname, ts = rs.get(*TEMPERATURE)
    sname, ss = rs.get(*SETPOINT)
    if ts is None or ss is None:
        return {**out, "reason": "This run recorded no stage temperature and setpoint together."}
    dname, dunit, ds = None, None, None
    for name, unit in DRIVE:
        n, s = rs.get(name)
        if s is not None:
            dname, dunit, ds = n, unit, s
            break
    sp = on_grid(ts, ss)
    drive = on_grid(ts, ds) if ds is not None else None
    good = np.isfinite(sp)
    t, temp, sp = ts.t_s[good], ts.v[good], sp[good]
    drive = drive[good] if drive is not None else None
    noise = _noise(temp)
    steps = []
    for a, b in segments(t, sp):
        m = step_metrics(t[a:b], temp[a:b], float(np.median(sp[a:b])), noise, None if drive is None else drive[a:b])
        if m is not None:
            m["at_s"] = round(float(t[a]), 1)
            steps.append(m)
    # also hold periods (no step) give steady drive for the heat-leak line
    holds = []
    for a, b in segments(t, sp):
        s0 = float(np.median(sp[a:b]))
        if drive is not None and abs(float(np.median(temp[a:a + 5])) - s0) < MIN_STEP_K:
            tail = slice(a + int((b - a) * 0.5), b)
            if np.all(np.abs(temp[tail] - s0) <= max(0.1, 3 * noise)) and np.isfinite(drive[tail]).any():
                holds.append({"setpoint_c": round(s0, 3), "steady_drive": round(float(np.nanmean(drive[tail])), 3)})
    plant = fit_plant(t, temp, drive) if drive is not None else None
    vals = lambda key: [s[key] for s in steps if s.get(key) is not None]
    summary = {k: (round(float(np.median(vals(k))), 2) if vals(k) else None)
               for k in ("dead_time_s", "t63_s", "rise_10_90_s", "overshoot_pct", "settling_s")}
    simulated = rs.kinds.get(tname) == "simulated"
    return {**out, "available": True, "simulated": simulated,
            "channels": {"temperature": tname, "setpoint": sname, "drive": dname, "drive_unit": dunit},
            "sensor_note": ("Copper cold-block temperature (MP-2444 thermistor): the stage, not the fluid."
                            if tname == "te_control_temp_c" else "Rail temperature channel."),
            "noise_k": round(noise, 4), "n_samples": int(len(t)), "steps": steps, "holds": holds, "step_summary": summary,
            "plant": plant if drive is not None else {"usable": False, "reason": "No controller drive (output power or current) was recorded."},
            "heat_leak": heat_leak(steps + holds) if drive is not None else {"usable": False, "reason": "No controller drive was recorded."},
            "design_comparison": {"available": False,
                                  "note": "The design thermal model gives steady fluid-to-rail offsets, not the loop's dynamics, so there is "
                                          "no designed time constant to compare with. These measured values are the reference for it."},
            "reason": None if steps or (plant and plant.get("usable")) else
            "No setpoint step of at least 0.5 K and no fit-able drive variation in this run."}


def identify_runs(keys: list[str]) -> dict:
    """Identification of several runs and their combined numbers (medians over runs with a usable result)."""
    from .run_series import load
    results = [identify(load(k)) for k in keys]
    usable = [r for r in results if r.get("available")]
    plants = [r["plant"] for r in usable if (r.get("plant") or {}).get("usable")]
    med = lambda xs: round(float(np.median(xs)), 3) if xs else None
    steps = [s for r in usable for s in r.get("steps", [])]
    return {"n_runs": len(keys), "n_with_data": len(usable), "n_steps": len(steps),
            "combined": {"plant_tau_s": med([p["tau_s"] for p in plants]), "plant_gain": med([p["gain_k_per_unit"] for p in plants]),
                         "t_free_c": med([p["t_free_c"] for p in plants]), "delay_s": med([p["delay_s"] for p in plants]),
                         "n_plant_fits": len(plants),
                         "t63_s": med([s["t63_s"] for s in steps if s.get("t63_s") is not None]),
                         "settling_s": med([s["settling_s"] for s in steps if s.get("settling_s") is not None]),
                         "overshoot_pct": med([s["overshoot_pct"] for s in steps])},
            "heat_leak": heat_leak(steps + [h for r in usable for h in r.get("holds", [])]), "runs": results}
