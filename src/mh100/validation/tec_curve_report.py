"""TEC performance from the MANUFACTURER CURVES (Same Sky CP50141 / CP35147 / CP20151): cross-check, operating points, layouts, control, load reconciliation, ranking.

Run:  PYTHONPATH=src python -m mh100.validation.tec_curve_report
Inputs: config/tec_curves/*.csv (extracted by tools/extract_tec_curves.py from the official PDFs). Writes outputs/calculations/tec_curve_*.csv, outputs/plots/tec_*.png and docs/tec_selection_curves.md.
No TEC is selected here: this is a performance comparison. ASSUMED inputs are named where used.
"""
from __future__ import annotations

import csv
import json
import math
import pathlib

import numpy as np

from mh100.calculations import (cartridge_paths as cp, cooling_budget as cb, enclosure_thermal as et, equilibrium as eq, fluid_temperature as ft, rail_profile as rpf, tec_curves as tcv, tec_model as tm)
from mh100.cad.parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUTC, PLOTS, DOCS = ROOT / "outputs" / "calculations", ROOT / "outputs" / "plots", ROOT / "docs"
P = Params.for_objective("10x")
BAR, T_AMB, MARGIN = 1e5, 295.15, 1.5
R_IF_PER_MODULE = 0.4        # K/W per 15x15 mm module interface (cold and hot side), ASSUMED (scaled from 0.1 K/W for 30x30)
R_PLATE = 0.10               # K/W plate-to-coolant conduction/spreading excluding the coolant temperature rise, ASSUMED
C_COLD = 20.0                # J/K cold mass (rail 9.9 + frame/cover ~5 + PEEK carriers/sensors ~5), ASSUMED
MODULE_PITCH_MM = 15.0       # modules abutting along the rail
Q_END_W = 0.043              # concentrated end gain per rail end (T2 carriers, isothermal upper bound), as in the Phase 7 rail model
VISIBLE_SPAN_LIMIT_K = 0.05  # axial variation allowed across the visible 27 mm (5 % of a 1 K subcooling step): a CRITERION chosen here, not a standard


def _csv(name, rows):
    OUTC.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(OUTC / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def _r(v, n=3):
    return round(v, n) if isinstance(v, float) else v


def cases():
    """Design cases A-D of Phase 7 (rail setpoint for the wedge offset) with the cold-side budget at that rail temperature."""
    m = eq.CachedCurve()
    out = []
    for label, pbar, dsub in (("A 60 bar, 3 K", 60, 3), ("B 45 bar, 5 K", 45, 5), ("C 30 bar, 1 K (ice-limited)", 30, 1), ("D 80 bar, 1 K", 80, 1)):
        tf = m.t_eq(pbar * BAR) - dsub
        tr = ft.solve_rail_setpoint(lambda t: ft.offset_wedge(P, 2e-6, t_fluid_k=t)["offset_K"], tf)
        budget = cb.breakdown(tr, 0.2, P, topology="T1")["TOTAL_W"] + cp.carrier_paths(P, T_AMB - tr)["TOTAL_W"]
        out.append({"case": label, "P_bar": pbar, "dsub": dsub, "T_rail_K": tr, "budget_W": budget, "design_W": MARGIN * budget})
    return out


# ------------------------------------------------------------------------------------------ 1. cross-check against the ratings
def crosscheck():
    rows = []
    rep = json.loads((ROOT / "config" / "tec_curves" / "extraction_report.json").read_text(encoding="utf-8"))
    for name in tcv.MODULES:
        m = tcv.Module(name)
        rt = m.rating
        for th in (27, 50):
            qmax_c = m.q_direct(th, rt["imax"], 0.0)
            end = m.curves[th]["Q"][rt["imax"]][-1][0]
            dev_q = qmax_c - rt["qmax"][th]
            dev_t = end - rt["dtmax"][th]
            note = ""
            if abs(dev_t) > 1.0:
                note = f"curve reaches Q = 0 at {end:.1f} K, the rating table says {rt['dtmax'][th]:.0f} K (table: measured in vacuum at 1.3 Pa): NOT reconciled, both reported"
            if abs(dev_q) > 0.1:
                note += f"; curve Q(Imax, 0) = {qmax_c:.3f} W vs rated {rt['qmax'][th]} W"
            v_end = m.curves[th]["V"][rt["imax"]][-1][1]
            rows.append({"module": name, "Th_C": th, "curve_Q_at_Imax_dT0_W": _r(qmax_c), "rated_Qmax_W": rt["qmax"][th], "dev_Q_W": _r(dev_q), "curve_dT_at_Q0_Imax_K": _r(end, 2), "rated_dTmax_K": rt["dtmax"][th],
                         "dev_dT_K": _r(dev_t, 2), "curve_V_at_Imax_end_V": _r(v_end), "rated_Vmax_V_(27C_only)": rt["vmax"] if th == 27 else "", "dev_V_V": _r(v_end - rt["vmax"]) if th == 27 else "",
                         "calibration_uncertainty_Q_W": rep["modules"][name]["panels"][str(th)]["uncertainty_estimate"]["Q_W"], "calibration_uncertainty_dT_K": rep["modules"][name]["panels"][str(th)]["uncertainty_estimate"]["dT_K"],
                         "note": note})
    _csv("tec_curve_crosscheck.csv", rows)
    return rows


def model_comparison(cs):
    """How different model assumptions change the required current and electrical power: data-driven (manufacturer curves), constant-parameter fit to the curves, rated-point (Phase 7)."""
    rows = []
    for name in tcv.MODULES:
        m = tcv.Module(name)
        old = next(x for x in tm.PHASE7_CANDIDATES if x.name.endswith(name))
        for c in cs:
            q = c["design_W"]
            tc = c["T_rail_K"] - q * R_IF_PER_MODULE
            th_c = 20.0 + 0.1
            th = th_c + 273.15
            dt = th - tc
            sol = m.solve_current_data(q, dt, th_c)
            i_old = tm.solve_current(old, q, tc, th)
            i_fit = m.solve_current(q, tc, th)
            row = {"module": name, "case": c["case"], "load_W": _r(q), "dT_K": _r(dt, 2)}
            if sol:
                i, ex = sol
                row.update({"I_curves_A": _r(i), "V_curves_V": _r(m.v_model(i, dt, th_c)), "P_curves_W": _r(i * m.v_model(i, dt, th_c)), "below_lowest_drawn_curve": ex,
                            "extrapolation_spread_W": _r(m.extrapolation_spread(27, dt, i) or 0.0)})
            if i_fit:
                row.update({"I_constant_param_fit_A": _r(i_fit), "P_constant_param_fit_W": _r(i_fit * m.voltage(i_fit, tc, th))})
            if i_old:
                row.update({"I_rated_point_A": _r(i_old), "P_rated_point_W": _r(i_old * old.voltage(i_old, tc, th))})
            rows.append(row)
    _csv("tec_curve_model_comparison.csv", rows)
    fit = []
    for name in tcv.MODULES:
        m = tcv.Module(name)
        for th in (27, 50):
            f = m.fit(th)
            fit.append({"module": name, "Th_C": th, "alpha_V_per_K": _r(f.alpha, 5), "R_ohm": _r(f.r_ohm, 4), "K_W_per_K": _r(f.k_w_per_k, 4), "rms_resid_Q_W": _r(f.rms_q), "max_resid_Q_W": _r(f.max_q), "rms_resid_V_V": _r(f.rms_v),
                        "max_resid_V_V": _r(f.max_v), "note": "constant-parameter model does NOT reproduce the manufacturer curves (residuals up to 0.4 W / 0.2 V); used for comparison only"})
    _csv("tec_curve_fit_residuals.csv", fit)
    return rows, fit


# ------------------------------------------------------------------------------------------ 2. operating points
def operate(m, n, q_load, t_rail_k, t_cool_c, flow_ml_min=50.0, r_plate=R_PLATE, r_if=R_IF_PER_MODULE):
    """N modules in thermal parallel and electrical series. Hot-face temperature from the coolant circuit: T_in + Qh (R_if/N + R_plate + 1/(2 m cp))."""
    mdot_cp = flow_ml_min * 1e-6 / 60.0 * 998.0 * 4180.0
    r_hot = r_if / n + r_plate + 1.0 / (2 * mdot_cp)
    th_c = t_cool_c + 0.5
    for _ in range(40):
        tc = t_rail_k - q_load * (r_if / n)
        th = th_c + 273.15
        dt = th - tc
        sol = m.solve_current_data(q_load / n, dt, th_c)
        if sol is None:
            return {"feasible": False, "Th_C": th_c, "dT_K": dt}
        i, extrap = sol
        v = m.v_model(i, dt, th_c)
        p_el = n * v * i
        qh = q_load + p_el
        th_new = t_cool_c + qh * r_hot
        if abs(th_new - th_c) < 1e-6:
            break
        th_c = th_new
    imax = m.rating["imax"]
    dq_di = (m.q_model(i + 0.01, dt, th_c) - m.q_model(max(i - 0.01, 1e-3), dt, th_c)) / (i + 0.01 - max(i - 0.01, 1e-3))
    dq_ddt = (m.q_model(i, dt + 0.5, th_c) - m.q_model(i, dt - 0.5, th_c)) / 1.0
    g_load = q_load / max(T_AMB - t_rail_k, 1.0)
    denom = n * (-dq_ddt) + g_load
    return {"feasible": True, "I_A": i, "I_over_Imax": i / imax, "V_total_V": n * v, "P_el_W": p_el, "COP": q_load / p_el if p_el > 0 else float("inf"), "Qh_W": qh, "Th_C": th_c, "dT_K": dt,
            "capacity_ratio": n * m.q_model(imax, dt, th_c) / q_load, "extrapolated": extrap, "control_K_per_mA": abs(n * dq_di / denom) * 1e-3, "tau_s": C_COLD / denom, "T_cold_face_K": tc,
            "extrap_spread_W": (m.extrapolation_spread(27, dt, i) or 0.0) if extrap else 0.0}


def axial(n, budget_w):
    x, T = rpf.profile(module_span_m=n * MODULE_PITCH_MM * 1e-3, q_dist_w=max(budget_w - 2 * Q_END_W, 0.05), q_end_w=Q_END_W)
    return rpf.summary(x, T)


def rail_geometry(cs):
    """Visible-length axial variation versus rail thickness and module count (the variation scales as 1/(k A)); the rail is 12 mm wide, copper k = 390 W/m·K."""
    rows = []
    budget = cs[1]["budget_W"]
    for t_mm in (4.0, 6.0, 8.0):
        for n in (1, 2, 3, 4):
            x, T = rpf.profile(module_span_m=n * MODULE_PITCH_MM * 1e-3, thick_m=t_mm * 1e-3, q_dist_w=max(budget - 2 * Q_END_W, 0.05), q_end_w=Q_END_W)
            s = rpf.summary(x, T)
            rows.append({"rail_thickness_mm": t_mm, "n_modules": n, "span_mm": n * MODULE_PITCH_MM, "visible_span_K": _r(s["visible_span_K"], 4), "end_minus_centre_K": _r(s["end_minus_centre_K"], 4),
                         "sensor_pm22mm_minus_centre_K": _r(s["sensor_minus_centre_K"], 4), "meets_0p05K": s["visible_span_K"] <= VISIBLE_SPAN_LIMIT_K})
    _csv("tec_curve_rail_geometry.csv", rows)
    return rows


def cooldown_s(m, n, case, t_cool_c=20.0):
    """Time to pull the cold mass from ambient to the rail setpoint with the modules at Imax (curve capacity), load following the rail temperature."""
    t, dt_s, tk = 0.0, 0.5, T_AMB
    imax = m.rating["imax"]
    th_c = t_cool_c + 3.0
    while tk > case["T_rail_K"] + 0.05 and t < 3600:
        dT = th_c + 273.15 - (tk - 0.0)
        q = n * (m.q_model(imax, max(dT, 0.0), th_c) or 0.0)
        load = case["budget_W"] * (T_AMB - tk) / (T_AMB - case["T_rail_K"])
        net = q - load
        if net <= 0:
            return None
        tk -= net / C_COLD * dt_s
        t += dt_s
    return t


def operating_tables(cs):
    rows = []
    for name in tcv.MODULES:
        m = tcv.Module(name)
        for n in (1, 2, 3, 4):
            ax = axial(n, cs[1]["budget_W"])
            for c in cs:
                for t_cool in (15.0, 20.0, 25.0):
                    for flow in (25.0, 50.0, 100.0):
                        r = operate(m, n, c["design_W"], c["T_rail_K"], t_cool, flow)
                        row = {"module": name, "n_modules": n, "span_mm": n * MODULE_PITCH_MM, "case": c["case"], "design_load_W": _r(c["design_W"]), "T_rail_C": _r(c["T_rail_K"] - 273.15, 2), "coolant_C": t_cool, "flow_mL_min": flow,
                               "visible_span_K": _r(ax["visible_span_K"], 4), "end_minus_centre_K": _r(ax["end_minus_centre_K"], 4)}
                        if r["feasible"]:
                            row.update({k: _r(r[k]) for k in ("I_A", "I_over_Imax", "V_total_V", "P_el_W", "COP", "Qh_W", "Th_C", "dT_K", "capacity_ratio", "control_K_per_mA", "tau_s", "extrap_spread_W")})
                            row["I_below_lowest_drawn_curve"] = r["extrapolated"]
                        else:
                            row["I_A"] = "infeasible"
                        rows.append(row)
    _csv("tec_curve_operating_points.csv", rows)
    return rows


# ------------------------------------------------------------------------------------------ 3. load reconciliation
def load_reconciliation():
    rows = []
    for t_c in (2.0, 5.0):
        tk = t_c + 273.15
        def total(a=None, purge=0.2, extra=0.0, pp=None):
            pp = pp or P
            b = cb.breakdown(tk, purge, pp, a, topology="T1") if a is not None else cb.breakdown(tk, purge, pp, topology="T1")
            return b["TOTAL_W"] + cp.carrier_paths(P, T_AMB - tk)["TOTAL_W"] + extra
        base = total()
        variants = [("base (Phase 6/7 budget, T2)", base),
                    ("frame thermally isolated (frame_cold_fraction 0.25)", total(et.EnclosureAssumptions(frame_cold_fraction=0.25))),
                    ("insulation k 0.030 W/m·K", total(et.EnclosureAssumptions(insulation_k=0.030))),
                    ("insulation k 0.050 W/m·K", total(et.EnclosureAssumptions(insulation_k=0.050))),
                    ("shell k 0.1 W/m·K", total(et.EnclosureAssumptions(k_wall=0.1))),
                    ("shell k 0.4 W/m·K", total(et.EnclosureAssumptions(k_wall=0.4))),
                    ("outside emissivity 0.5", total(et.EnclosureAssumptions(eps_out=0.5))),
                    ("frame-to-lid gas gap 0.3 mm (instead of 0.5 mm)", total(pp=P.replace(enclosure_lid_gap=0.3))),
                    ("frame-to-lid gas gap 1.0 mm", total(pp=P.replace(enclosure_lid_gap=1.0))),
                    ("purge 0 sL/min", total(purge=0.0)), ("purge 0.5 sL/min", total(purge=0.5)),
                    ("stainless instead of PEEK adjusters (+0.36 W)", total(extra=cp.stainless_adjuster_penalty(P) - cp.carrier_paths(P)["adjusters_W"])),
                    ("carrier exposed faces at half the isothermal bound", total(extra=-0.5 * cp.carrier_paths(P, T_AMB - tk)["exposed_W"]))]
        for lab, v in variants:
            rows.append({"T_rail_C": t_c, "variant": lab, "load_W": _r(v), "ratio_to_base": _r(v / base), "ratio_to_1p5x_budget": _r(v / (MARGIN * base))})
    _csv("tec_load_reconciliation.csv", rows)
    return rows


# ------------------------------------------------------------------------------------------ 4. ranking
def rank(op_rows, cs):
    cand = {}
    for r in op_rows:
        if r["coolant_C"] != 20.0 or r["flow_mL_min"] != 50.0:
            continue
        k = (r["module"], r["n_modules"])
        d = cand.setdefault(k, {"module": r["module"], "n": r["n_modules"], "rows": []})
        d["rows"].append(r)
    out = []
    for (name, n), d in cand.items():
        rows = d["rows"]
        if any(r["I_A"] == "infeasible" for r in rows):
            out.append({"module": name, "n_modules": n, "gate": "FAIL: infeasible in a case"})
            continue
        m = tcv.Module(name)
        rt = m.rating
        cap = min(r["capacity_ratio"] for r in rows)
        iim = max(r["I_over_Imax"] for r in rows)
        span = rows[0]["visible_span_K"]
        pel = max(r["P_el_W"] for r in rows)
        cop = min(r["COP"] for r in rows)
        qh = max(r["Qh_W"] for r in rows)
        ctrl = max(r["control_K_per_mA"] for r in rows)
        tau = max(r["tau_s"] for r in rows)
        force = n * tcv.compression_force_n(name)
        vmax = max(r["V_total_V"] for r in rows)
        imaxop = max(r["I_A"] for r in rows)
        gates = []
        if cap < 2.0:
            gates.append(f"capacity margin {cap:.1f} < 2")
        if span > VISIBLE_SPAN_LIMIT_K:
            gates.append(f"visible axial span {span:.3f} K > {VISIBLE_SPAN_LIMIT_K} K")
        if iim > 0.75:
            gates.append(f"I/Imax {iim:.2f} > 0.75")
        out.append({"module": name, "n_modules": n, "span_mm": n * MODULE_PITCH_MM, "gate": "PASS" if not gates else "FAIL: " + "; ".join(gates), "min_capacity_ratio": _r(cap, 2), "max_I_over_Imax": _r(iim, 2),
                    "visible_axial_span_K": _r(span, 4), "worst_control_sensitivity_K_per_mA": _r(ctrl, 4), "max_P_el_W": _r(pel, 3), "min_COP": _r(cop, 2), "max_Qh_W": _r(qh, 2), "max_tau_s": _r(tau, 0),
                    "compression_force_N_at_1MPa": force, "op_V_max": _r(vmax, 2), "op_I_max_A": _r(imaxop, 2), "rated_full_V": _r(n * rt["vmax"], 2), "rated_full_I_A": rt["imax"],
                    "thickness_mm": rt["size_mm"][2], "thickness_tol_mm": rt["tol_mm"][2]})
    # composite score among PASS: uniformity 0.30, control 0.25, mounting 0.20, power/COP 0.10, hot-side heat 0.05, data traceability 0.10 (same for all: curves available)
    passed = [o for o in out if o["gate"] == "PASS"]
    def norm(key, o, low_good=True):
        vals = [p[key] for p in passed]
        lo, hi = min(vals), max(vals)
        x = 0.5 if hi == lo else (o[key] - lo) / (hi - lo)
        return 1 - x if low_good else x
    for scheme, w in (("controlled (uniformity 0.30, control 0.25, mounting 0.20, power 0.10, heat 0.05, data 0.10)", {"visible_axial_span_K": 0.30, "worst_control_sensitivity_K_per_mA": 0.25, "compression_force_N_at_1MPa": 0.20, "max_P_el_W": 0.10, "max_Qh_W": 0.05}),
                      ("power-weighted (power 0.5, heat 0.2, control 0.1, uniformity 0.1, mounting 0.1)", {"max_P_el_W": 0.5, "max_Qh_W": 0.2, "worst_control_sensitivity_K_per_mA": 0.1, "visible_axial_span_K": 0.1, "compression_force_N_at_1MPa": 0.1})):
        for o in passed:
            o["score " + scheme.split(" (")[0]] = _r(sum(wt * norm(k, o) for k, wt in w.items()) + (0.10 if scheme.startswith("controlled") else 0.0), 3)
    key = "score controlled"
    for o in sorted(passed, key=lambda o: -o[key]):
        pass
    ranked = sorted(passed, key=lambda o: -o[key])
    for i, o in enumerate(ranked, 1):
        o["rank_controlled"] = i
    pw = sorted(passed, key=lambda o: -o["score power-weighted"])
    for i, o in enumerate(pw, 1):
        o["rank_power_weighted"] = i
    _csv("tec_curve_ranking.csv", sorted(out, key=lambda o: (o["gate"] != "PASS", o.get("rank_controlled", 99))))
    return out, ranked


def plot_curves(xc):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(1, 3, figsize=(14, 3.8))
    for a, name in zip(ax, tcv.MODULES):
        m = tcv.Module(name)
        for cur in m.currents:
            pts = m.curves[27]["Q"][cur]
            a.plot([p[0] for p in pts], [p[1] for p in pts], "-o", ms=3, label=f"{cur:g} A")
        a.plot([0, m.rating["dtmax"][27]], [m.rating["qmax"][27], 0], "k*", ms=9, label="rated Qmax / ΔTmax")
        a.set_title(f"{name}, Th = 27 °C: extracted vertices", fontsize=9)
        a.set_xlabel("ΔT = Th − Tc [K]"); a.set_ylabel("Q pumped [W]"); a.set_ylim(bottom=-0.3); a.legend(fontsize=7)
    fig.tight_layout(); fig.savefig(PLOTS / "tec_curves_overlay.png", dpi=150); plt.close(fig)


def main():
    from . import tec_curve_doc
    cs = cases()
    xc = crosscheck()
    mc, fit = model_comparison(cs)
    ops = operating_tables(cs)
    lr = load_reconciliation()
    out, ranked = rank(ops, cs)
    plot_curves(xc)
    cd = []
    for name in tcv.MODULES:
        m = tcv.Module(name)
        for n in (1, 2, 3, 4):
            for c in cs:
                cd.append({"module": name, "n_modules": n, "case": c["case"], "cooldown_s_at_Imax_20C_coolant": _r(cooldown_s(m, n, c) or float("nan"), 0)})
    _csv("tec_curve_cooldown.csv", cd)
    rg = rail_geometry(cs)
    (DOCS / "tec_selection_curves.md").write_text(tec_curve_doc.build(cs, xc, mc, fit, ops, lr, out, ranked, cd, rg), encoding="utf-8")
    print("written: outputs/calculations/tec_curve_*.csv, docs/tec_selection_curves.md")


if __name__ == "__main__":
    main()
