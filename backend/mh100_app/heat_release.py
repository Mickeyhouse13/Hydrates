"""Heat-release onset: hydrate formation detected from the warming of a probe on the capillary wall.

Hydrate formation is exothermic. The design thermal model (thermal_network.fluid_rail_offset) puts the warming of the fluid
at about 0.1 K (paste contact) to 1 K (dry contact) for the 3.9 mW upper-bound heat, far above the 0.01 K resolution of the
TE controller's input 2. The cold block cannot show it (the controller holds it), and the controller's drive changes in
steps of 0.2 % of full output, far coarser than milliwatts.

Signal: r(t) = T_wall - T_block. Subtracting the block temperature removes the controller's own fluctuations, so what is left
is the capillary's thermal state relative to the stage. Detection runs only during holds (constant setpoint, block settled),
so a setpoint change is never mistaken for heat release.

Per hold: the baseline is the median of r over the first part of the hold and the noise its robust spread. A one-sided CUSUM
on the standardised excess z = (r - baseline)/noise, S = max(0, S + z - 0.5), raises an alarm at S > 8 (a shift of one noise
width is flagged within ~16 readings; false alarms on pure noise are rare over a run). The onset is where that excursion
began: the last time S was zero before the alarm. Reported with it: the peak warming, its time, the warming integral (K s,
proportional to the heat once the probe's thermal conductance is calibrated, for example with a known heater pulse) and the
detection limit of the hold (3 noise widths). A hold without an alarm reports that limit, so "no event" says how small an
event could have been missed."""
from __future__ import annotations

import numpy as np

from .run_series import RunSeries, on_grid
from .thermal_id import SETPOINT, TEMPERATURE, SETPOINT_CHANGE_K

WALL = "capillary_wall_c"
SETTLE_BAND_K = 0.2         # block within this of the setpoint counts as settled
MIN_HOLD_S = 60.0
BASELINE_S = (30.0, 120.0)  # baseline window: at least 30 s, at most 120 s, else the first quarter of the hold
CUSUM_K, CUSUM_H = 0.5, 8.0
NOISE_FLOOR_K = 0.003       # input 2 reads in 0.01 K steps: never assume less noise than its quantisation (0.01/sqrt(12))


def holds(t, block, sp) -> list[tuple[int, int]]:
    """Index ranges where the setpoint is constant and the block has settled to it."""
    out, i, n = [], 0, len(t)
    while i < n:
        j = i
        while j + 1 < n and abs(sp[j + 1] - sp[i]) <= SETPOINT_CHANGE_K:
            j += 1
        seg = np.arange(i, j + 1)
        settled = seg[np.abs(block[seg] - sp[i]) <= SETTLE_BAND_K]
        if len(settled):
            a = settled[0]
            if t[j] - t[a] >= MIN_HOLD_S:
                out.append((int(a), int(j + 1)))
        i = j + 1
    return out


def detect_hold(t: np.ndarray, r: np.ndarray) -> dict:
    """CUSUM onset in one hold; t in run seconds, r = wall - block."""
    dur = t[-1] - t[0]
    base_s = min(max(BASELINE_S[0], dur / 4), BASELINE_S[1])
    nb = int(np.searchsorted(t, t[0] + base_s))
    out = {"from_s": round(float(t[0]), 1), "to_s": round(float(t[-1]), 1), "baseline_s": round(base_s, 1)}
    if nb < 10 or len(t) - nb < 10:
        return {**out, "analysed": False, "reason": "Hold too short for a baseline and a search window."}
    base = r[:nb]
    mu = float(np.median(base))
    sigma = max(float(1.4826 * np.median(np.abs(base - mu))), NOISE_FLOOR_K)
    out.update({"analysed": True, "baseline_k": round(mu, 4), "noise_k": round(sigma, 4), "detection_limit_k": round(3 * sigma, 4)})
    z = (r - mu) / sigma
    s, last_zero, alarm = 0.0, nb, None
    for i in range(nb, len(r)):
        s = max(0.0, s + z[i] - CUSUM_K)
        if s == 0.0:
            last_zero = i
        elif s > CUSUM_H:
            alarm = i
            break
    if alarm is None:
        return {**out, "event": None}
    onset = min(last_zero + 1, alarm)
    excess = r[onset:] - mu
    back = np.flatnonzero(excess < sigma)                 # end: excess back within one noise width after the peak
    peak_i = int(np.argmax(excess))
    after = back[back > peak_i]
    end = onset + (int(after[0]) if len(after) else len(excess) - 1)
    seg = slice(onset, end + 1)
    area = float(np.trapezoid(np.clip(r[seg] - mu, 0, None), t[seg])) if end > onset else 0.0
    peak = float(excess[peak_i])
    return {**out, "event": {"onset_s": round(float(t[onset]), 1), "after_hold_start_s": round(float(t[onset] - t[0]), 1),
                             "alarm_s": round(float(t[alarm]), 1),
                             "peak_k": round(peak, 4), "peak_s": round(float(t[onset + peak_i]), 1), "snr": round(peak / sigma, 1),
                             "end_s": round(float(t[end]), 1), "ended": bool(len(after)),
                             "area_k_s": round(area, 3)}}


def analyse(rs: RunSeries) -> dict:
    out = {"run_id": rs.run_id, "source_mode": rs.source_mode, "available": False, "probe_channel": WALL}
    if not rs.available:
        return {**out, "reason": rs.reason}
    _, ws = rs.get(WALL)
    if ws is None:
        return {**out, "reason": "No capillary-wall probe readings in this run. Fit a thermistor on the capillary at the viewing spot "
                                 "on the TE controller's input 2; its readings are then recorded as 'Capillary wall temperature'."}
    bname, bs = rs.get(*TEMPERATURE)
    sname, ss = rs.get(*SETPOINT)
    if bs is None or ss is None:
        return {**out, "reason": "The run recorded the probe but not the stage temperature and setpoint it is compared with."}
    block, sp = on_grid(ws, bs), on_grid(ws, ss)
    ok = np.isfinite(block) & np.isfinite(sp)
    t, wall, block, sp = ws.t_s[ok], ws.v[ok], block[ok], sp[ok]
    r = wall - block
    results = [detect_hold(t[a:b], r[a:b]) for a, b in holds(t, block, sp)]
    events = [h["event"] for h in results if h.get("event")]
    analysed = [h for h in results if h.get("analysed")]
    first = events[0] if events else None
    return {**out, "available": True, "simulated": rs.kinds.get(WALL) == "simulated",
            "reference_channel": bname, "setpoint_channel": sname, "n_samples": int(len(t)),
            "holds": results, "n_holds": len(results), "n_analysed": len(analysed),
            "onset_s": first["onset_s"] if first else None, "first_event": first, "n_events": len(events),
            "detection_limit_k": round(max(h["detection_limit_k"] for h in analysed), 4) if analysed else None,
            "series": _reduced(t, r),
            "method": "CUSUM on (capillary wall − cold block) during settled holds; onset = start of the excursion.",
            "heat_note": "Warming integral is in K·s. It becomes heat (J) once the probe's thermal conductance to the stage is "
                         "calibrated, for example with a known heater pulse; until then compare events within one probe mounting only.",
            "reason": None if analysed else "No settled hold of at least 60 s in this run, so nothing was analysed."}


def _reduced(t, r, n=600) -> list[list[float]]:
    """At most n points for the chart (min and max per bucket keep short warmings visible)."""
    if len(t) <= n:
        return [[round(float(a), 2), round(float(b), 4)] for a, b in zip(t, r)]
    out = []
    for idx in np.array_split(np.arange(len(t)), n // 2):
        i, j = idx[np.argmin(r[idx])], idx[np.argmax(r[idx])]
        for k in sorted((i, j)):
            out.append([round(float(t[k]), 2), round(float(r[k]), 4)])
    return out
