"""Phase 7: fluid temperature and hydrate subcooling (with uncertainty), rail axial profile, TEC candidates with traceable ratings, hot-side heat rejection,
humidity layouts (vents and seals), Raman wavelength compatibility.

Run:  PYTHONPATH=src python -m mh100.validation.phase7_report      (CAD environment: part counts via phase6_report helpers are not needed here)
Everything marked ASSUMED is a parameter, not a measurement of this apparatus.
"""
from __future__ import annotations

import csv
import math
import pathlib

import numpy as np

from mh100.calculations import (cartridge_paths as cp, cooling_budget as cb, equilibrium as eq, fluid_temperature as ft, moisture_balance as mb, raman_wavelengths as rw,
                                rail_profile as rpf, seal_leak as sl, subcooling_budget as sb, tec_model as tm)
from mh100.cad.parameters import Params

OUT = pathlib.Path(__file__).resolve().parents[3] / "outputs" / "calculations"
P = Params.for_objective("10x")
T_AMB = 295.15
BAR = 1e5
MARGIN = 1.5


def _write(name, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def _r(v, n=3):
    return round(v, n) if isinstance(v, float) else v


# ------------------------------------------------------------------ 1. offset trace and sensitivity
def offset_trace():
    geo = ft.geometry(P)
    ph = ft.offset_phase4(P)
    w = ft.offset_wedge(P, 2e-6)
    rows = [
        {"model": "common", "term": "r_i / r_si / r_f", "value": f"{geo['r_i']*1e6:.1f} / {geo['r_si']*1e6:.1f} / {geo['r_f']*1e6:.1f}", "units": "um", "source": "Params: ID 100, silica 333, finished 363 (provisional)"},
        {"model": "common", "term": "q'_amb = h_amb pi r_f (T_amb - T_fluid)", "value": _r(ph["q_amb_W_m"], 4), "units": "W/m", "source": "h_amb 10 W/m2K ASSUMED, T_amb 22 C, T_fluid 4.55 C"},
        {"model": "common", "term": "q'_hyd = P_hydrate / L_cooled", "value": _r(ph["q_hyd_W_m"], 4), "units": "W/m", "source": "3.89 mW upper bound / 50 mm"},
        {"model": "common", "term": "R'_water = 1/(pi Nu k_w)", "value": _r(ft.r_water(geo), 4), "units": "K.m/W", "source": "Nu 4.36 laminar, k 0.6 W/m.K (not in the Phase 4 model)"},
        {"model": "common", "term": "a_w = ln(r_si/r_i)/k_si + ln(r_f/r_si)/k_AF", "value": _r(ft.a_wall(geo), 4), "units": "K.m/W per rad", "source": "k_si 1.4, k_AF 0.15 ASSUMED"},
        {"model": "PHASE4 uniform film", "term": "R'_wall = a_w/(2 pi phi), phi = 60/360", "value": _r(ph["R_wall"], 3), "units": "K.m/W", "source": "tn.r_wall (1-D, divided by the arc fraction)"},
        {"model": "PHASE4 uniform film", "term": "R'_contact = gap/(k_gas r_f theta), gap 50 um, theta 60 deg", "value": _r(ph["R_contact"], 3), "units": "K.m/W", "source": "gap = the 55 um groove SIDE clearance used as if it were the film under the capillary"},
        {"model": "PHASE4 uniform film", "term": "dT_offset = q' (R'_wall + R'_contact)", "value": _r(ph["offset_K"], 3), "units": "K", "source": "reproduces the reported 2.2 K; contact = 89 % of the resistance"},
        {"model": "WEDGE (delta0 = 2 um)", "term": "G' = integral dtheta / (a_w + h(theta)/(k r_f)), h = wedge+walls", "value": _r(w["G_contact"], 4), "units": "W/m.K", "source": "capillary on the flat groove bottom, minimum gap delta0, side clearance 55 um"},
        {"model": "WEDGE (delta0 = 2 um)", "term": "R'_total = R'_water + 1/G'", "value": _r(w["R_total"], 3), "units": "K.m/W", "source": ""},
        {"model": "WEDGE (delta0 = 2 um)", "term": "dT_offset", "value": _r(w["offset_K"], 3), "units": "K", "source": "wall resistance, not the gas gap, now dominates; delta0 and seating are unmeasured"},
    ]
    _write("fluid_offset_trace.csv", rows)
    return rows


def offset_sensitivity():
    rows = []
    ph = ft.offset_phase4(P)
    for d0 in (0.3e-6, 1e-6, 2e-6, 5e-6, 10e-6, 25e-6, 55e-6):
        w = ft.offset_wedge(P, d0)
        rows.append({"group": "contact: capillary-to-groove-bottom minimum gap", "parameter": f"delta0 = {d0*1e6:g} um" + (" (floating, = CAD clearance)" if d0 == 55e-6 else ""), "offset_K": _r(w["offset_K"]), "R_total_Km_per_W": _r(w["R_total"])})
    for xs in (0.0, 0.03e-3, 0.055e-3):
        rows.append({"group": "contact: lateral seating against a groove wall", "parameter": f"shift {xs*1e6:g} um (delta0 2 um)", "offset_K": _r(ft.offset_wedge(P, 2e-6, xs)["offset_K"])})
    for gap in (10e-6, 25e-6, 50e-6, 100e-6):
        rows.append({"group": "PHASE4 model: film thickness", "parameter": f"gap {gap*1e6:g} um, arc 60 deg", "offset_K": _r(ft.offset_phase4(P, gap_m=gap)["offset_K"])})
    for arc in (30, 60, 90, 120):
        rows.append({"group": "PHASE4 model: contact arc", "parameter": f"arc {arc} deg, gap 50 um", "offset_K": _r(ft.offset_phase4(P, arc_deg=arc)["offset_K"])})
    for kaf in (0.10, 0.15, 0.25):
        rows.append({"group": "wall coating conductivity", "parameter": f"k_AF {kaf} W/m.K (wedge, delta0 2 um)", "offset_K": _r(ft.offset_wedge(P, 2e-6, k_af=kaf)["offset_K"])})
    for h in (5.0, 10.0, 15.0, 30.0):
        rows.append({"group": "ambient gain: h_amb", "parameter": f"h_amb {h} W/m2K (wedge)", "offset_K": _r(ft.offset_wedge(P, 2e-6, h_amb=h)["offset_K"])})
    for tf in (273.15, 277.7, 283.15, 288.15):
        rows.append({"group": "cooling temperature (fluid)", "parameter": f"T_fluid {tf-273.15:.1f} C (wedge; ambient gain grows as the fluid is colder)", "offset_K": _r(ft.offset_wedge(P, 2e-6, t_fluid_k=tf)["offset_K"])})
    for pbar in (30, 50, 80):
        rows.append({"group": "pressure", "parameter": f"{pbar} bar", "offset_K": _r(ft.offset_wedge(P, 2e-6)["offset_K"]), "note": "no pressure term in the offset: gap gas is purge N2 near 1 atm, water properties change <1 %; pressure acts through T_eq(P)"})
    for q in (1, 5, 20, 50, 100):
        for label, rt in (("PHASE4", ph["R_total"]), ("WEDGE", ft.offset_wedge(P, 2e-6)["R_total"])):
            lth = ft.thermal_length_m(q, rt)
            x = np.array([0.005, 0.010, 0.025, 0.050])
            e = ft.fluid_minus_rail_along(x, q, rt, ph["offset_K"] if label == "PHASE4" else ft.offset_wedge(P, 2e-6)["offset_K"], 17.0)
            rows.append({"group": "flow rate: thermal entrance (inlet at ambient, 17 K above the rail)", "parameter": f"{q} uL/min {label}", "thermal_length_mm": _r(lth * 1e3, 2),
                         "fluid_minus_rail_at_5_10_25_50mm_K": " / ".join(f"{v:.2f}" for v in e)})
    for strip, thick, joint in ((1.0, 1.0, "bonded"), (2.0, 1.0, "bonded"), (3.0, 1.0, "bonded"), (2.0, 0.5, "bonded"), (2.0, 2.0, "bonded"), (2.0, 1.0, "dry 5 um air")):
        kw = {"joint_t_um": 5.0, "joint_k": 0.0245} if joint.startswith("dry") else {}
        s = ft.offset_sapphire(P, strip_mm=strip, thick_mm=thick, **kw)
        rows.append({"group": "sapphire insert geometry (polished flat, delta0 0.3 um)", "parameter": f"strip {strip} mm x {thick} mm, joint {joint}", "offset_K": _r(s["offset_K"]),
                     "R_sapphire": _r(s["R_sapphire"], 4), "R_joint": _r(s["R_joint"], 4)})
    d = ft.offset_distribution(P, 2000)
    rows.append({"group": "Monte Carlo (WEDGE, ASSUMED input distributions)", "parameter": "delta0 lognormal(median 2 um, s 0.8), seating U, k_AF U(0.10,0.25), h_amb U(5,15)",
                 "offset_K": f"mean {d.mean():.3f}, sd {d.std():.3f}, P5 {np.percentile(d,5):.3f}, P50 {np.percentile(d,50):.3f}, P95 {np.percentile(d,95):.3f}"})
    _write("fluid_offset_sensitivity.csv", rows)
    return rows, d


# ------------------------------------------------------------------ 2. subcooling
def subcooling_table(d):
    m = eq.CachedCurve()
    stats = sb.model_error_stats()
    bias = stats["boettger2016"]["mean_K"]                           # model T_eq above Boettger by this much
    off_mean, off_sd = float(d.mean()), float(d.std())
    rows = []
    for pbar in (30, 35, 40, 45, 50, 60, 70, 80):
        teq = m.t_eq(pbar * BAR)
        for dsub in (1, 2, 3, 4, 5):
            tf = teq - dsub
            t_rail_w = ft.solve_rail_setpoint(lambda t: ft.offset_wedge(P, 2e-6, t_fluid_k=t)["offset_K"], tf)
            t_rail_4 = ft.solve_rail_setpoint(lambda t: ft.offset_phase4(P, t_fluid_k=t)["offset_K"], tf)
            # if the rail is simply set to the target fluid temperature, the real subcooling falls short by the offset
            sub_if_rail_set_to_target_wedge = dsub - ft.offset_wedge(P, 2e-6, t_fluid_k=tf)["offset_K"]
            sub_if_rail_set_to_target_phase4 = dsub - ft.offset_phase4(P, t_fluid_k=tf)["offset_K"]
            u = sb.uncertainty_budget(pbar, off_sd, axial_span_k=0.09, t_rail_c=t_rail_w - 273.15)
            rows.append({"P_bar": pbar, "T_eq_C": _r(teq - 273.15, 2), "target_subcooling_K": dsub, "T_fluid_target_C": _r(tf - 273.15, 2),
                         "rail_setpoint_C_wedge": _r(t_rail_w - 273.15, 2), "rail_setpoint_C_phase4": _r(t_rail_4 - 273.15, 2),
                         "subcooling_if_rail_set_to_target_wedge_K": _r(sub_if_rail_set_to_target_wedge, 2), "subcooling_if_rail_set_to_target_phase4_K": _r(sub_if_rail_set_to_target_phase4, 2),
                         "fluid_below_0C_ice_risk": tf < 273.15, "rail_below_0C": t_rail_w < 273.15,
                         "u_total_1sigma_K": _r(u["RSS"], 3), "U_expanded_k2_K": _r(2 * u["RSS"], 3),
                         "subcooling_bias_corrected_for_Boettger_K": _r(dsub - bias, 2),
                         "dTeq_dP_K_per_bar": _r(sb.dteq_dp_k_per_bar(pbar), 3), **{f"u[{k}]": _r(v, 3) for k, v in u.items() if k != "RSS"}})
    _write("subcooling_vs_pressure.csv", rows)
    # achievable range with the fluid held above 0 C
    ach = []
    for dsub in (1, 2, 3, 4, 5):
        lo = next((pb for pb in np.arange(28, 95.01, 0.25) if m.t_eq(pb * BAR) - dsub >= 273.15), None)
        ach.append({"target_subcooling_K": dsub, "min_pressure_bar_for_fluid_above_0C": None if lo is None else float(lo)})
    _write("subcooling_achievable_range.csv", ach)
    return rows, ach, stats


# ------------------------------------------------------------------ 3. rail profile
def rail_options():
    rows = []
    for label, qe in (("capillary-only ends (T1-like)", cp.end_loads(P, include_carriers=False)), ("with T2 carrier heat (isothermal upper bound)", cp.end_loads(P, include_carriers=True))):
        for span in (None, 0.045, 0.030, 0.015):
            x, T = rpf.profile(module_span_m=span, q_dist_w=0.40, q_end_w=qe)
            s = rpf.summary(x, T)
            rows.append({"end_load": label, "q_end_per_end_mW": _r(qe * 1e3, 2), "module_span_mm": 60.0 if span is None else span * 1e3, **{k: _r(v, 4) for k, v in s.items()}})
    rows.append({"end_load": "check: full-length analytic Q_end L/(4 k A)", "q_end_per_end_mW": 43.2, "end_minus_centre_K": _r(rpf.analytic_full_length(0.0432), 4)})
    _write("rail_axial_profile.csv", rows)
    return rows


# ------------------------------------------------------------------ 4. TEC candidates
def _cold_load(t_rail_k):
    b1 = cb.breakdown(t_rail_k, 0.2, P, topology="T1")
    car = cp.carrier_paths(P, T_AMB - t_rail_k)
    return b1["TOTAL_W"] + car["TOTAL_W"]


def tec_matrix():
    m = eq.CachedCurve()
    cases = []
    for label, pbar, dsub in (("A  60 bar, 3 K", 60, 3), ("B  45 bar, 5 K", 45, 5), ("C  30 bar, 1 K (ice-limited)", 30, 1), ("D  80 bar, 1 K", 80, 1)):
        tf = m.t_eq(pbar * BAR) - dsub
        t_rail = ft.solve_rail_setpoint(lambda t: ft.offset_wedge(P, 2e-6, t_fluid_k=t)["offset_K"], tf)
        cases.append((label, t_rail, MARGIN * _cold_load(t_rail)))
    rows = []
    for mod in tm.PHASE7_CANDIDATES:
        area_mm2 = mod.size_mm[0] * mod.size_mm[1]
        rif = 0.10 * 900.0 / area_mm2
        rr = tm.Module.rating_check(mod)
        for label, t_rail, q in cases:
            for t_cool in (15.0, 20.0, 25.0):
                r = tm.operating_point(mod, 1, q, t_rail, t_cool + 273.15, r_if_cold=rif, r_plate_to_coolant=0.25, r_if_hot=rif)
                row = {"module": mod.name, "size_mm": f"{mod.size_mm[0]}x{mod.size_mm[1]}x{mod.size_mm[2]}", "status": mod.status, "case": label, "rail_C": _r(t_rail - 273.15, 2), "design_Qc_W": _r(q, 3),
                       "coolant_C": t_cool, "model_Qmax_error_pct": _r(100 * rr[1], 1)}
                if r["feasible"]:
                    row.update({"I_A": _r(r["I_A"]), "I_over_Imax": _r(r["I_over_Imax"]), "V_V": _r(r["V_total_V"], 2), "P_el_W": _r(r["P_el_W"]), "COP": _r(r["COP"], 2), "Qh_W": _r(r["Qh_W"], 2),
                                "dT_module_K": _r(r["dT_K"], 1), "capacity_at_Imax_over_load": _r(r["capacity_ratio"], 1),
                                "capacity_over_load_derated_by_model_Qmax_error": _r(r["capacity_ratio"] / (1.0 + max(rr[1], 0.10)), 1)})
                else:
                    row["I_A"] = "infeasible"
                row["source"] = mod.source
                rows.append(row)
    _write("tec_phase7_matrix.csv", rows)
    chk = tm.figure_check(tm.PHASE7_CANDIDATES[3])
    v = [{"dT_K": dt, "figure_Qc_W_(read by eye, +/-1 W)": q, "linear_model_Qc_W": _r(mq, 1), "model_minus_figure_W": _r(dq, 1), "model_minus_figure_pct": _r(100 * dq / q, 1)} for dt, (mq, q, dq) in chk.items()]
    _write("tec_model_vs_tark_figure.csv", v)
    return rows, v, cases


# ------------------------------------------------------------------ 5. hot side
def hot_side(rows_tec):
    out = []
    best = [r for r in rows_tec if r.get("module") == "Same Sky CP50141" and r.get("coolant_C") == 20.0 and r.get("I_A") != "infeasible"]
    qh = max(r["Qh_W"] for r in best) if best else float("nan")
    pel = max(r["P_el_W"] for r in best) if best else float("nan")
    out.append({"item": "reference single 15x15 module (CP50141, UNSELECTED) worst case over A-D at 20 C coolant", "value": f"P_el {pel:.2f} W, Qh {qh:.2f} W"})
    for ml in (10, 25, 50, 100):
        mdot = ml * 1e-6 / 60 * 998
        out.append({"item": f"coolant rise at {ml} mL/min for Qh {qh:.2f} W", "value": f"{qh/(mdot*4180):.2f} K"})
    out += [
        {"item": "Koolance PLT-UN40F cold plate (manufacturer page)", "value": "40 x 40 mm cooling area, Cu body/brass top/Ni plating, EPDM O-ring, G 1/4 BSPP ports, bracket for 60-88 mm diagonal holes",
         "note": "https://koolance.com/cold-plate-40mm-plt-un40f ; thickness NOT listed on the page (diagram in its Files tab)"},
        {"item": "Koolance PLT-UN40F thermal resistance", "value": "0.044 K/W at 5 L/min, 0.07 kgf/cm2 (1 psi) at 5 L/min", "note": "published ONLY at 5 L/min; at 25-100 mL/min the plate-to-coolant resistance is UNKNOWN (expect much higher): needs measurement or a vendor curve"},
        {"item": "fit to the Rev A stack", "value": "40 mm plate under a 15 mm module: oversize footprint; 40 x 40 vs the 60 x 30 plate envelope and 62 mm inner width: fits in Y, G 1/4 BSPP port hardware is large for a ~2 W heat load",
         "note": "geometry check only; no CAD part added"},
        {"item": "resistance budget", "value": f"hot-face rise <= 5 K at Qh {qh:.2f} W -> total R_hot <= {5.0/qh:.1f} K/W (interface + plate-to-coolant): satisfied by 0.044 K/W only if the quoted flow is used; at low flow this is the item to measure"},
        {"item": "other vendors", "value": "searches did not return a Lytron / Wakefield-Vette / ATS 40 mm mini-channel plate datasheet; ATS-CP-1004 is 162 x 172 mm (too large): NOT evaluated", "note": "open item"},
    ]
    _write("hot_side_options.csv", out)
    return out


# ------------------------------------------------------------------ 6. humidity layouts
def humidity_layouts():
    per = sl.perimeter_m(P)
    od = P.finished_od * 1e-3
    q = 0.2
    wall_l = 2e-3
    rows = []

    def unsealed_penetrations():
        paths = []
        a_notch = 4e-3 * 3.9e-3 - math.pi / 4 * od**2
        for tag in ("inlet", "outlet"):
            paths.append({"name": f"notch {tag} open", "area_m2": a_notch, "length_m": wall_l, "conductance": a_notch**2 / (32 * mb.MU_N2 * wall_l)})
        for i in (1, 2):
            a = math.pi / 4 * ((P.coolant_line_d + 2 * P.penetration_clearance * 1e0) ** 2 - P.coolant_line_d**2) * 1e-6
            paths.append({"name": f"coolant hole {i} open", "area_m2": a, "length_m": wall_l, "conductance": a**2 / (32 * mb.MU_N2 * wall_l)})
        a = (max(P.tec_lead_x) - min(P.tec_lead_x) + 4.0) * 4.0 * 1e-6 - 2 * math.pi / 4 * (P.tec_lead_d * 1e-3) ** 2
        paths.append({"name": "TEC lead slot open", "area_m2": a, "length_m": wall_l, "conductance": a**2 / (32 * mb.MU_N2 * wall_l)})
        for i in (1, 2, 3):
            a = math.pi / 4 * ((P.pt100_wire_d + 2 * P.penetration_clearance) ** 2 - P.pt100_wire_d**2) * 1e-6
            paths.append({"name": f"PT100 hole {i} open", "area_m2": a, "length_m": wall_l, "conductance": a**2 / (32 * mb.MU_N2 * wall_l)})
        return paths

    def sealed(c_um, lid_um):
        paths = [mb.slit_path("lid gap", lid_um * 1e-6, per, wall_l)]
        for tag in ("inlet", "outlet"):
            paths.append(mb.annulus_path(f"notch plug {tag}", od, c_um * 1e-6, 3e-3))
        paths.append(mb.annulus_path("coolant line seals", P.coolant_line_d * 1e-3, c_um * 1e-6, 3e-3))
        paths.append(mb.annulus_path("coolant line seals 2", P.coolant_line_d * 1e-3, c_um * 1e-6, 3e-3))
        paths.append(mb.annulus_path("TEC leads", P.tec_lead_d * 1e-3, c_um * 1e-6, 3e-3))
        paths.append(mb.annulus_path("TEC leads 2", P.tec_lead_d * 1e-3, c_um * 1e-6, 3e-3))
        for i in (1, 2, 3):
            paths.append(mb.annulus_path(f"PT100 grommet {i}", P.pt100_wire_d * 1e-3, c_um * 1e-6, 3e-3))
        return paths

    def add(label, paths, vent_c=0.0, dp_cap=50.0):
        s = mb.layout_state(paths, q, vent_conductance=vent_c, dp_max_pa=dp_cap)
        rows.append({"layout": label, "open_area_mm2": _r(sum(p["area_m2"] for p in paths) * 1e6, 1), "dp_Pa": _r(s["dp_Pa"], 3), "dp_capped_at": dp_cap if s["dp_capped"] else "",
                     "dew_point_C": _r(s["dew_point_C"], 1), "Pe_min": _r(s["Pe_min"], 3), "worst_path": min(s["Pe"], key=s["Pe"].get),
                     "vent_share_of_purge": _r(s["vent_flow_fraction"], 3), "assumptions": f"0.2 sL/min, 22 C 50 % RH, purge 5 ppmv, wall path 2 mm (plugs/seals 3 mm), D {mb.D_H2O:.1e}"})

    add("L0 as modelled: notches and all penetrations OPEN, lid gap not counted", unsealed_penetrations())
    for lid in (30, 100, 300):
        for c in (10, 30, 100):
            add(f"L1 sealed, no vent: lid gap {lid} um, plug/grommet radial clearance {c} um", sealed(c, lid))
    for dp in (5.0, 20.0, 50.0):                                   # tight seals (lid 30 um, 30 um clearances) overpressurise without a vent; the vent holds dp
        v = mb.vent_conductance_for_dp(q, dp, leak_conductance=sum(p["conductance"] for p in sealed(30, 30)))
        add(f"L2 tight seals (lid 30 um, clearance 30 um) + restrictor vent holding {dp:g} Pa (C_vent {v:.2e} m3/s/Pa)", sealed(30, 30), vent_c=v, dp_cap=dp * 3)
    for c in (10, 30, 100):
        v = mb.vent_conductance_for_dp(q, 20.0, leak_conductance=sum(p["conductance"] for p in sealed(c, 30)))
        add(f"L3 vent holding 20 Pa, seal clearance {c} um, lid 30 um (C_vent {v:.2e})", sealed(c, 30), vent_c=v, dp_cap=60.0)
    for lid in (100, 300):
        v = mb.vent_conductance_for_dp(q, 20.0, leak_conductance=sum(p["conductance"] for p in sealed(30, lid)))
        add(f"L3 vent holding 20 Pa, lid gap {lid} um, clearance 30 um (leaks alone give dp below 20 Pa: no vent possible)", sealed(30, lid), vent_c=v, dp_cap=60.0)
    rows.append({"layout": "design rule", "note": "Pe of a path = c^2 dp/(12 mu D); with the vent holding dp, every path carries outflow. Minimum gap for Pe>=5: "
                 + ", ".join(f"{dp:g} Pa -> {math.sqrt(60*mb.MU_N2*mb.D_H2O/dp)*1e6:.0f} um" for dp in (5, 20, 50))
                 + ". Total leak conductance must stay below Q/dp: "
                 + f"{(q*1e-3/60*295.15/273.15)/20:.1e} m3/s/Pa at 20 Pa. All penetrations in the CAD are currently unsealed."})
    _write("humidity_layouts.csv", rows)
    return rows


def wavelengths():
    rows = rw.table()
    _write("raman_wavelength_compatibility.csv", rows)
    return rows


def main():
    offset_trace()
    _, d = offset_sensitivity()
    subcooling_table(d)
    rail_options()
    rows, _, _ = tec_matrix()
    hot_side(rows)
    humidity_layouts()
    wavelengths()
    print("written to", OUT)


if __name__ == "__main__":
    main()
