"""Sections 6-10 of the engineering report: T1 vs T2 loads, subcooling feasibility, TEC review, mechanics, unvalidated list."""
from __future__ import annotations

import math

import numpy as np

from mh100.calculations import (cartridge_paths as cp, cooling_budget as cb, equilibrium as eq, fluid_temperature as ft, hot_side as hs, isolation_supports as iso, mechanical as mech,
                                subcooling_budget as sb, tec_model as tm)
from . import engineering_report as R
from .eng_doc import Doc

BAR = 1e5
EST = "EXPERIMENTALLY-UNVALIDATED"
T_AMB = 295.15
MARGIN = 1.5


def load_rows():
    """Cold-side load by mechanism (W), T1 and T2, rail 5 and 2 degC, purge 0.2 sL/min; plus the legacy (superseded) 4-spacer accounting."""
    P = R.P
    rows = []
    for t_c in (5.0, 2.0):
        tk = t_c + 273.15
        b = cb.breakdown(tk, 0.2, P, topology="T1")
        car = cp.carrier_paths(P, T_AMB - tk)
        for topo in ("T1", "T2"):
            r = {"case": f"{topo} {t_c:g} °C", "topology": topo, "T_rail_C": t_c,
                 "conduction gas gaps": b["conduction_gas_gaps_W"], "conduction supports/leads": b["conduction_supports_W"],
                 "T2 carriers": car["TOTAL_W"] if topo == "T2" else 0.0, "convection": b["convection_W"], "radiation": b["radiation_W"], "purge enthalpy": b["purge_enthalpy_W"], "process heat": b["process_W"]}
            r["total"] = sum(v for k, v in r.items() if k not in ("case", "topology", "T_rail_C"))
            if topo == "T2":
                r["carrier conduction (adjusters + air gap)"] = car["adjusters_W"] + car["gas_gap_W"]
                r["carrier exposed faces (upper bound)"] = car["exposed_W"]
            r["hot_side_support_leak_W (hot plate +2 K)"] = cb.breakdown(tk, 0.2, P, topology="T1", t_hot_excess=2.0)["hot_side_support_leak_W"] if topo == "T1" else 0.0
            rows.append(r)
    leg = cb.breakdown(278.15, 0.2, P, s=iso.Supports(fastener_material="stainless"), topology="T2")
    legp = cb.breakdown(278.15, 0.2, P, s=iso.Supports(fastener_material="peek"), topology="T2")
    return rows, leg["TOTAL_W"], legp["TOTAL_W"]


def sec_loads(d: Doc):
    P = R.P
    rows, leg_st, leg_peek = load_rows()
    R.plot_loads([r for r in rows if r["T_rail_C"] == 5.0])
    R._csv("eng_t1_t2_breakdown.csv", [{k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()} for r in rows])
    d.h(2, "6. T1 versus T2: complete heat-load breakdown")
    d.p("T1 = rail on TEC on hot plate on PEEK spacers on base (Phase 4/5 CAD). T2 = rail carried on a PEEK cartridge (ball-end adjusters on a kinematic seat) with a spring-floated liquid cold plate (Phase 6 CAD). "
        "Loads from `cooling_budget.breakdown` (enclosure model: Churchill–Chu natural convection, laminar flat-plate forced convection, gas-gap conduction through lid and window, linearised radiation, purge enthalpy, 6 mm closed-cell insulation k = 0.036 W/m·K) plus `cartridge_paths` for T2. "
        "All inputs of that model (shell k, emissivity, leak rate, insulation grade) are ASSUMED; the correlations are textbook (Churchill & Chu 1975 for the vertical plate; Incropera & DeWitt for the flat plate); their use at these length scales is a limitation.")
    d.p("![loads](../outputs/plots/eng_t1_t2_loads.png)")
    hdr = ["mechanism [W]", "T1 5 °C", "T2 5 °C", "T1 2 °C", "T2 2 °C"]
    keys = [("conduction through lid/window gas gaps (frame top, cover)", "conduction gas gaps"), ("conduction through supports/leads (PT100 leads)", "conduction supports/leads"),
            ("T2 carriers: adjusters + 4 mm air gap (conduction)", "carrier conduction (adjusters + air gap)"), ("T2 carriers: exposed faces (convection, isothermal upper bound)", "carrier exposed faces (upper bound)"),
            ("convection (frame edges, insulated stack)", "convection"), ("radiation", "radiation"), ("purge enthalpy (0.2 sL/min)", "purge enthalpy"), ("process heat (hydrate bound + feed sensible)", "process heat"), ("**total cold-side load**", "total")]
    tbl = []
    for lab, k in keys:
        tbl.append([lab] + [f"{next(r for r in rows if r['case'] == c).get(k, 0.0):.3f}" if k in next(r for r in rows if r['case'] == c) else "—" for c in ("T1 5 °C", "T2 5 °C", "T1 2 °C", "T2 2 °C")])
    d.table(hdr, tbl)
    d.p(f"**Superseded** (Phase 4c/4d accounting, kept for traceability): counting four 5×5×5 mm PEEK spacers with stainless/PEEK screws as a cold-node load gave {leg_st:.2f} / {leg_peek:.2f} W at 5 °C; "
        "in T1 those spacers sit under the *hot* plate and are a hot-side loss, not cold load. They are valid only for a rail carried on spacers in parallel with the TEC (the old 'T2').")
    d.p(f"T2 minus T1 = {next(r for r in rows if r['case']=='T2 5 °C')['T2 carriers']:.3f} W (+{100*next(r for r in rows if r['case']=='T2 5 °C')['T2 carriers']/next(r for r in rows if r['case']=='T1 5 °C')['total']:.0f} %) at 5 °C. With stainless adjusters it would be +{cp.stainless_adjuster_penalty(P):.2f} W: the adjuster material is a first-order choice.")
    # hot side
    t_c = 2.0 + 273.15
    q = MARGIN * next(r for r in rows if r["case"] == "T2 2 °C")["total"]
    mod = tm.PHASE7_CANDIDATES[0]
    op = tm.operating_point(mod, 1, q, t_c, 293.15, r_if_cold=0.4, r_plate_to_coolant=0.25, r_if_hot=0.4)
    d.p("**Hot-side loads** (Rev A design load = 1.5 × the 2 °C budget; reference single 15×15 module, UNSELECTED, 20 °C coolant; rated-parameter model, §8):")
    d.table(["item", "T1", "T2"], [
        ["heat rejected Q_h = Q_c + P_el", f"{op['Qh_W']:.2f} W (same module)", f"{op['Qh_W']:.2f} W"],
        ["TEC electrical power P_el", f"{op['P_el_W']:.2f} W", f"{op['P_el_W']:.2f} W"],
        ["hot plate → base leak through spacers/gas (hot plate +2 K / +4 K above base)", f"{cb.breakdown(278.15,0.2,P,topology='T1',t_hot_excess=2.0)['hot_side_support_leak_W']:.3f} / {cb.breakdown(278.15,0.2,P,topology='T1',t_hot_excess=4.0)['hot_side_support_leak_W']:.3f} W", "0 (plate floats on springs, warm-to-warm)"],
        ["hot-side path", f"copper strap {hs.strap_resistance(0.025, 20e-3*4.5e-3):.2f} K/W to an external sink ({op['Qh_W']*hs.strap_resistance(0.025, 20e-3*4.5e-3):.1f} K rise before the contact resistance)", f"liquid cold plate; coolant rise {op['Qh_W']/(25e-6/60*998*4180):.2f} K at 25 mL/min"]])
    # alignment
    f1, f2 = cp.focus_drop_um(P, "T1", dT_hot_above_base=2.0), cp.focus_drop_um(P, "T2")
    d10, d50 = iso.depth_of_focus_um(532, 0.25), iso.depth_of_focus_um(532, 0.65)
    c = cp.carrier_paths(P)
    d.calc("6.1 Mechanical alignment effects",
           ["ANALYTICALLY-CALCULATED", "ASSUMED", EST],
           "Δz = Σ α_i L_i ΔT_i  (focus drop on cooling);  DOF = n λ / NA² ;  RSS = √Σ t_i² (tolerance chain);  k = E A / L",
           "linear thermal expansion; wave-optics axial scale (Born & Wolf); Python: `cartridge_paths.py`, `isolation_supports.py`. CTE and E of PEEK, copper, ceramic are textbook values (ASSUMED); tolerance chains are ASSUMED.",
           "linear temperature profile along the PEEK adjuster (mean ΔT = 8.5 K), rail fully at rail temperature; T1 hot plate at +2 K; creep, moisture uptake and PEEK grade ignored.",
           [("α", "linear expansion coefficient", "1/K"), ("L", "length in the load path", "m"), ("ΔT", "mean temperature change", "K"), ("NA", "numerical aperture", "—")],
           [f"T2: PEEK adjusters L ≈ {np.mean([(P.z_rail_top - P.cart_adjuster_top_gap - a[3]) for a in P.cart_adjusters]):.1f} mm, α 47e-6, mean ΔT 8.5 K, + copper rail 4 mm α 16.5e-6 ΔT 17 K  →  Δz = {f2:.2f} µm",
            f"T1: rail 4 mm Cu (17 K) + TEC 3.5 mm ceramic (8.5 K) + hot plate/spacers (+2 K)  →  Δz = {f1:.2f} µm",
            f"DOF(532 nm): 10× (NA 0.25) = {d10:.2f} µm ;  50× (NA 0.65) = {d50:.2f} µm (manufacturer 0.65 µm)",
            f"set-up repeatability RSS (ASSUMED chains): T1 {cp.chain_rss_um(cp.T1_CHAIN_UM):.0f} µm ; T2 {cp.chain_rss_um(cp.T2_CHAIN_UM):.1f} µm",
            f"three PEEK adjusters in parallel: k = 3 E A/L = {3*iso.E_PEEK*math.pi/4*(P.cart_adjuster_d*1e-3)**2/15e-3*1e-6:.2f} N/µm → 0.5 N compresses {0.5/(3*iso.E_PEEK*math.pi/4*(P.cart_adjuster_d*1e-3)**2/15e-3)*1e6:.2f} µm"],
           f"focus drop on a 17 K cool-down: T1 {f1:.1f} µm, T2 {f2:.1f} µm ({f2/d10:.2f} DOF at 10×, {f2/d50:.1f} DOF at 50×); set-up repeatability T1 ≈ {cp.chain_rss_um(cp.T1_CHAIN_UM):.0f} µm vs T2 ≈ {cp.chain_rss_um(cp.T2_CHAIN_UM):.0f} µm (prediction).",
           "The repeatability numbers are tolerance-chain *predictions* from assumed tolerances (TEC thickness ±0.1 mm, interface ±0.05 mm; ball-seat 3 µm, thread backlash 10 µm); T2 is not experimentally proven. PEEK creep under the cartridge weight is not assessed.",
           "None (no measurement).",
           "Refocus is required after cool-down in both architectures and is mandatory at 50×. T2 buys set-up repeatability at the price of +0.09 W of cold load and 5 µm more focus drop: it is a choice for the optical datum, not a thermal improvement.")
    return rows


def feasibility_grid(dist_sd):
    P = R.P
    m = eq.CachedCurve()
    mod = tm.PHASE7_CANDIDATES[0]
    rr = tm.Module.rating_check(mod)[1]
    out = []
    for p in (30, 35, 40, 45, 50, 60, 70, 80):
        teq = m.t_eq(p * BAR)
        for ds in (1, 2, 3, 4, 5):
            tf = teq - ds
            rail_w = ft.solve_rail_setpoint(lambda t: ft.offset_wedge(P, 2e-6, t_fluid_k=t)["offset_K"], tf)
            rail_4 = ft.solve_rail_setpoint(lambda t: ft.offset_phase4(P, t_fluid_k=t)["offset_K"], tf)
            res = {}
            for tag, tr in (("wedge", rail_w), ("phase4", rail_4)):
                q = MARGIN * (cb.breakdown(tr, 0.2, P, topology="T1")["TOTAL_W"] + cp.carrier_paths(P, T_AMB - tr)["TOTAL_W"])
                op = tm.operating_point(mod, 1, q, tr, 293.15, r_if_cold=0.4, r_plate_to_coolant=0.25, r_if_hot=0.4)
                res[tag] = (q, op["feasible"], (op["capacity_ratio"] / (1 + max(rr, 0.10))) if op["feasible"] else 0.0, op.get("P_el_W", float("nan")), op.get("Qh_W", float("nan")))
            u = sb.uncertainty_budget(p, dist_sd, axial_span_k=0.09, t_rail_c=rail_w - 273.15)
            out.append({"P_bar": p, "dsub": ds, "T_eq_C": teq - 273.15, "T_fluid_C": tf - 273.15, "rail_C_wedge": rail_w - 273.15, "rail_C_phase4": rail_4 - 273.15, "ice": tf < 273.15,
                        "load_W_wedge": res["wedge"][0], "tec_ok_wedge": res["wedge"][1], "cap_ratio_wedge": res["wedge"][2], "P_el_W_wedge": res["wedge"][3], "Qh_W_wedge": res["wedge"][4],
                        "load_W_phase4": res["phase4"][0], "tec_ok_phase4": res["phase4"][1], "cap_ratio_phase4": res["phase4"][2], "U_k2_K": 2 * u["RSS"], "resolved": (2 * u["RSS"]) < ds})
    return out


def sec_feasibility(d: Doc, dist_sd):
    grid = feasibility_grid(dist_sd)
    R._csv("eng_subcooling_feasibility.csv", [{k: (round(v, 4) if isinstance(v, float) else v) for k, v in r.items()} for r in grid])
    R.plot_subcool_map(grid)
    d.h(2, "7. Can the cold rail deliver 1–5 K of actual subcooling over 30–80 bar?")
    d.p("Method: T_fluid,target = T_eq(P) − ΔT_sub; rail setpoint = T_fluid,target − ΔT_offset(T_fluid) (fixed-point, §5); cold-side load from §6 × 1.5 margin; reference single 15×15 module (UNSELECTED, rated-parameter model derated by its own Qmax error, §8) at 20 °C coolant; "
        "uncertainty from the budget of Phase 7 (equilibrium model RMS 0.18 K, pressure reading, controller 0.10 K ASSUMED, PT100 class A, offset Monte Carlo sd, axial non-uniformity). Offsets: wedge mean (0.36 K) and the Phase 4 uniform-film model (2.19 K).")
    d.p("![subcooling map](../outputs/plots/eng_subcooling_rail_map.png)")
    hdr = ["P [bar]", "T_eq [°C]"] + [f"{s} K: rail °C (wedge | Phase 4)" for s in (1, 2, 3, 4, 5)]
    rows = []
    for p in (30, 35, 40, 45, 50, 60, 70, 80):
        r0 = next(r for r in grid if r["P_bar"] == p and r["dsub"] == 1)
        cells = []
        for s in (1, 2, 3, 4, 5):
            r = next(r for r in grid if r["P_bar"] == p and r["dsub"] == s)
            flag = "ICE " if r["ice"] else ""
            if not (r["tec_ok_wedge"] and r["cap_ratio_wedge"] >= 1.5):
                flag += "TEC "
            cells.append(f"{flag}{r['rail_C_wedge']:.1f} \\| {r['rail_C_phase4']:.1f}")
        rows.append([p, f"{r0['T_eq_C']:.2f}"] + cells)
    d.table(hdr, rows)
    ok = [r for r in grid if not r["ice"] and r["tec_ok_wedge"] and r["cap_ratio_wedge"] >= 1.5]
    worst_cap = min(r["cap_ratio_wedge"] for r in grid if r["tec_ok_wedge"])
    worst_cap4 = min(r["cap_ratio_phase4"] for r in grid if r["tec_ok_phase4"])
    ures = [(r["P_bar"], r["dsub"], r["U_k2_K"]) for r in grid if r["dsub"] == 1]
    d.bullets([
        f"**Thermodynamically/thermally achievable:** {len(ok)} of {len(grid)} (P, ΔT_sub) points are reachable with the fluid ≥ 0 °C and a module capacity ≥ 1.5× the (derated) load; the worst derated capacity ratio over the whole map is {worst_cap:.1f}× (wedge offset) and {worst_cap4:.1f}× (Phase 4 offset). The cold rail is *not* the limit.",
        "**The limit is ice:** points marked ICE put the liquid water below 0 °C (rail below 0 °C whenever the fluid target is below ≈ 0.3 °C): 1 / 2 / 3 / 4 / 5 K need ≥ 29.3 / 32.0 / 35.3 / 39.0 / 43.0 bar. Whether supercooled water in a 100 µm bore survives (Chen reached −2.5 °C in a silicon channel) is not established for this apparatus.",
        f"**The limit on what can be *claimed* is the uncertainty:** expanded subcooling uncertainty (k = 2) is ±{min(u[2] for u in ures):.2f} to ±{max(u[2] for u in ures):.2f} K. A 1 K point is therefore not resolved (±0.5 K), 2 K only barely; 3–5 K are meaningful. The dominant terms are the equilibrium model (0.18 K), the pressure reading (0.07–0.21 K) and the controller (0.10 K, ASSUMED).",
        "**Offset model matters for the setpoint, not for feasibility:** the Phase 4 uniform-film offset (2.19 K) lowers every rail setpoint by ≈ 1.8 K relative to the wedge offset (0.36 K): the real setpoint cannot be fixed before the offset is calibrated in situ.",
        "Condensation: the lowest rail temperature in the map is a few °C below 0 °C; the design purge dew point (−20 °C at 0.2 sL/min, §Phase 6) leaves a margin only if the vent/seal design of Phase 7 is built; the enclosure is currently unsealed."])


def sec_tec(d: Doc):
    mods = tm.PHASE7_CANDIDATES
    tk = mods[3]
    chk = tm.figure_check(tk)
    R.plot_tec(chk)
    d.h(2, "8. TEC calculations: what the rated-point approximation can and cannot say")
    d.calc("8.1 Linear Peltier model from rated parameters",
           ["ANALYTICALLY-CALCULATED", "MANUFACTURER-SPECIFIED", EST],
           "α = V_max / T_h,r ;  R = (T_h,r − ΔT_max)/T_h,r · V_max/I_max ;  K = (T_h,r − ΔT_max)/(2 T_h,r ΔT_max) · V_max I_max\n"
           "Q_c = α I T_c − ½ I² R − K ΔT ;  V = α ΔT + I R ;  P = V I ;  Q_h = Q_c + P ;  COP = Q_c / P",
           "standard linear thermoelectric-cooler model (Rowe (ed.), CRC Handbook of Thermoelectrics, 1995; Lineykin & Ben-Yaakov, IEEE Trans. Ind. Appl. 43, 505 (2007)); rated points from the Tark datasheet (supplied by the owner) and the Same Sky product pages.",
           "α, R, K constant (independent of temperature); one hot-side temperature for the fit (27 °C); the datasheet 'module resistance' is an AC value and is NOT used (R comes from V_max/I_max); no thermal mass, no interface resistance inside the module.",
           [("α", "Seebeck coefficient of the module", "V/K"), ("R", "electrical resistance", "Ω"), ("K", "thermal conductance (open circuit)", "W/K"), ("T_h,r", "rating hot-side temperature", "K"), ("I_max, V_max, ΔT_max", "rated values", "A, V, K")],
           [f"Tark 56760-505 (27 °C): α = 13.9/300.15 = {tk.alpha:.4f} V/K ;  R = (300.15 − 70.5)/300.15 × 13.9/6.0 = {tk.r_ohm:.3f} Ω (datasheet AC value 2.17 Ω) ;  K = {tk.k_w_per_k:.4f} W/K",
            "identity check: Q_c(I_max, T_c = T_h − ΔT_max) = V I T_c/T_h (1 − ½ − ½) = 0  → by construction the model returns Q_c = 0 at the rated ΔT_max",
            f"Same Sky CP50141 (27 °C): α = {mods[0].alpha:.4f} V/K, R = {mods[0].r_ohm:.4f} Ω (datasheet 0.31 Ω), K = {mods[0].k_w_per_k:.4f} W/K"],
           "model Q_max (ΔT = 0, I = I_max) vs rated: " + "; ".join(f"{m.name.split(' (')[0]} {100*m.rating_check()[1]:+.0f} %" for m in mods),
           "Against the Tark datasheet figure (curve ends read by eye at I ≈ 6.7 A, ±1 W): " + "; ".join(f"ΔT {k} K: {v[2]:+.1f} W ({100*v[2]/v[1]:+.0f} %)" for k, v in chk.items()) + ". (Update: the manufacturer curves of the three Same Sky modules have since been extracted from the official PDFs, `docs/tec_selection_curves.md`; the rated-point results here are superseded for those modules and kept for traceability.)",
           "Datasheet figure for the Tark module only (graphic endpoints, not data). No measurement on this apparatus.",
           "The model is optimistic by 3–8 % (Tark) and 16–25 % at Q_max (Same Sky small modules); the correct operating point is at low current (I/I_max 0.12–0.3), where the linear model has not been checked against any curve. **No TEC is finalised.** (The Same Sky curves have since been extracted; a TEC still cannot be finalised until the hot-side heat rejection, the compression/mounting load path, the electrical supply and the controller are verified.) "
           f"What the model does support: a 40×40 module is 34–74× over-capacity for a ~0.9 W load and wastes power against its own back-conduction (K = {tk.k_w_per_k:.2f} W/K × 19 K ≈ {tk.k_w_per_k*19:.0f} W), whereas a single 15×15 module has K = {mods[0].k_w_per_k:.3f} W/K.")
    d.p("![TEC model check](../outputs/plots/eng_tec_model_check.png)")


def sec_mechanical(d: Doc):
    P = R.P
    ri, ro = geo_ri(), geo_ro(P)
    proof = 100e3 * 6894.757
    rows = []
    for pb in (30, 50, 80, 200):
        pg = pb * BAR - 101325.0
        sh = mech.lame_hoop_inner(pg, ri, ro)
        sa = pg * ri**2 / (ro**2 - ri**2)
        rows.append([pb, f"{pg/1e6:.2f}", f"{sh/1e6:.1f}", f"{sa/1e6:.2f}", f"{proof/sh:.0f}", f"{pg*math.pi/4*(2*ri)**2:.3f}"])
    d.h(2, "9. Mechanical calculations")
    d.calc("9.1 Capillary stresses, thermal expansion, bending, self-weight (elastic only; NOT allowable stresses)",
           ["ANALYTICALLY-CALCULATED", "MANUFACTURER-SPECIFIED", "ASSUMED", EST],
           "Lamé (thick cylinder, internal pressure p, external 0): σ_θ(r_i) = p (r_o² + r_i²)/(r_o² − r_i²) ;  σ_z = p r_i²/(r_o² − r_i²) (closed end);\n"
           "bending of a tube to radius R: σ_b = E (D/2)/R ;  free expansion Δℓ = α ℓ ΔT ;  simply supported beam under self weight: δ = 5 w ℓ⁴ / (384 E I), I = π(D⁴ − d⁴)/64",
           "Timoshenko & Goodier, Theory of Elasticity (Lamé); Timoshenko, Strength of Materials (beam, bending). Silica E = 73 GPa, ρ = 2200 kg/m³, α = 0.55e-6/K are textbook values (UNSOURCED, ASSUMED). The Molex 100 kpsi (689.5 MPa) is a *proof test* of tensile strength, not an internal-pressure rating.",
           "elastic, isotropic silica tube r_i = 50 µm, r_o = 166.5 µm (the 15 µm coating is assumed to carry no load); gauge pressure acts inside, atmosphere outside; no stress concentration at ferrules; static fatigue of silica (strength falls with time under stress and humidity) is NOT included; no allowable stress is claimed.",
           [("p", "gauge pressure", "Pa"), ("r_i, r_o", "bore and silica radii", "m"), ("E", "Young's modulus", "Pa"), ("α", "expansion coefficient", "1/K"), ("w", "weight per length", "N/m")],
           [f"hoop factor (r_o² + r_i²)/(r_o² − r_i²) = ({ro**2*1e12:.1f} + {ri**2*1e12:.1f})/({ro**2*1e12:.1f} − {ri**2*1e12:.1f}) = {mech.lame_hoop_factor(ri, ro):.4f}",
            f"at 80 bar (gauge {80*BAR/1e6-0.101325:.2f} MPa): σ_θ = {mech.lame_hoop_inner(80*BAR-101325.0, ri, ro)/1e6:.2f} MPa ; σ_z = {(80*BAR-101325.0)*ri**2/(ro**2-ri**2)/1e6:.2f} MPa",
            f"bending: σ_b = 73e9 × {ro:.4e}/R → R = 25 / 50 / 100 / 200 mm gives {mech.bending_stress(2*ro, 0.025)/1e6:.0f} / {mech.bending_stress(2*ro, 0.05)/1e6:.0f} / {mech.bending_stress(2*ro, 0.1)/1e6:.0f} / {mech.bending_stress(2*ro, 0.2)/1e6:.0f} MPa ;  R where σ_b = 689.5 MPa: {mech.min_radius_for_stress(2*ro, proof)*1e3:.1f} mm",
            f"thermal: silica 200 mm × 17 K = {mech.free_expansion(mech.CTE_SILICA, 0.2, 17)*1e6:.2f} µm ; copper rail 60 mm × 17 K = {mech.free_expansion(mech.CTE_CU, 0.06, 17)*1e6:.1f} µm ; rail-vs-capillary over 50 mm = {mech.differential_expansion(0.05, 17, mech.CTE_CU, mech.CTE_SILICA)*1e6:.1f} µm (capillary slides)",
            f"self weight w = {mech.self_weight_per_length(2*ro, 2*ri):.3e} N/m ; mid-span deflection: 22 mm free span = {mech.simply_supported_mid_deflection_self_weight(2*ro, 2*ri, 0.022)*1e6:.2f} µm ; 104 mm post-to-post = {mech.simply_supported_mid_deflection_self_weight(2*ro, 2*ri, 0.104)*1e6:.0f} µm"],
           "hoop stress ≈ 1.2 p at the bore (≈ 9–10 MPa at 80 bar, 24 MPa at 200 bar), i.e. 1/70 and 1/29 of the 689.5 MPa proof stress; bending to 50 mm radius already costs 243 MPa; thermal strains are ≤ 20 µm and produce no meaningful stress because the capillary is free to slide in the groove.",
           "Hoop stress is linear in p (exact). Bending stress is linear in 1/R; with no verified minimum bend radius the capillary must be kept straight. The allowable pressure depends on defects, humidity and time (static fatigue) and on the ferrule/fitting, none of which is characterised.",
           "No pressure or burst test exists for this tubing; the supplier states none.",
           "The capillary body is not the pressure-limiting element at 30–80 bar by a wide elastic margin; the fitting/ferrule seal, the end load on the connection and the trapped-pressure case are. The capillary must be straight and unclamped in the cooled section.")
    d.table(["P [bar abs]", "gauge [MPa]", "σ_θ at bore [MPa]", "σ_z [MPa]", "proof stress / σ_θ", "bore end force [N]"], rows)
    d.p("**Pressure boundary and safety requirements still unresolved (no design exists):** fitting/ferrule dimensions and sealing method (Molex finished OD and sealing guidance outstanding); maximum permitted system pressure of the *assembled* line (the BPR's published 200 bar and the transducers' 207 bar are historical apparatus ratings, not this system's); "
        "the pressure relief and protection path for a hydrate plug that traps pressure (both ends blocked, thermal expansion of trapped liquid, rapid dissociation on warming); a shield or containment for a silica tube under pressure; and a dedicated differential-pressure measurement. "
        "These are safety requirements to be reviewed independently before any pressurised operation; nothing in this report authorises one.")
    d.p("Support displacement: three PEEK adjusters compress 0.1 µm under 0.5 N (§6.1); the capillary self-weight droop over the 22 mm free spans is 0.1 µm; the T2 focus drop is 7 µm; the rail's thermal expansion (17 µm over 60 mm) is absorbed by the sliding groove, not by the supports.")


def geo_ri():
    return 50e-6


def geo_ro(P):
    return P.silica_od / 2 * 1e-3


def sec_unvalidated(d: Doc):
    d.h(2, "10. What remains unvalidated, and the measurement that would close it")
    d.table(["calculation / assumption", "why it is unvalidated", "measurement or evidence needed"], [
        ["fluid-to-rail offset (0.2 – 2.2 K)", "contact seating (film vs wedge), boundary heat gain (§5.4) and bore regime are assumed; no fluid-temperature measurement exists", "in-situ calibration: ice melting point and hydrate dissociation at known P with the rail PT100 logged; contact conductance test"],
        ["interfacial tension, slug-flow regime, bubble count, holdup, two-phase ΔP", "σ not sourced; the gas–liquid mixing tee is undesigned; the homogeneous estimate is not a bound", "σ(P, T) from literature or measurement; flow visualisation; differential pressure transducer"],
        ["equilibrium model bias (±0.18 K)", "P2F is +0.17 K above Böttger and −0.02 K against Chen; CSMGem unavailable", "own dissociation data on the final apparatus; CSMGem comparison"],
        ["TEC operating point", "curve-based results exist (docs/tec_selection_curves.md) but the design cases lie partly below the lowest drawn current and below the 27 °C curve set; the Tark curves remain graphic", "bench I–V–Q map at 0.2–1.5 A and T_h = 15–27 °C; bench test of the chosen module"],
        ["hot-side plate resistance at 25–100 mL/min", "only a 5 L/min value was found", "vendor curve or measurement"],
        ["T2 alignment benefit and PEEK creep", "tolerance chains assumed", "measured set-up repeatability after repeated cartridge exchange; creep test"],
        ["cold-side load budget", "h_amb, emissivity, shell k, insulation grade, leak rate assumed; correlations used at tiny length scales", "calorimetric cold-load measurement"],
        ["capillary pressure rating and fitting seal", "no supplier pressure/bend data; finished OD unconfirmed; static fatigue unknown", "Molex confirmation; qualified fittings; independently reviewed pressure test plan"],
        ["humidity/leak requirements", "D, RH, purge ppmv, leak paths assumed; penetrations unsealed", "leak test; moisture measurement"],
        ["silica E, ρ, α; Teflon AF k and ρ; PEEK E, α", "textbook values, unsourced", "datasheets for the actual grades"]])
