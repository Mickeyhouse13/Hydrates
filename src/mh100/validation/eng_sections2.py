"""Sections 4-5 of docs/engineering_calculations_rev_a.md: hydrate equilibrium/subcooling and the thermal-resistance network."""
from __future__ import annotations

import csv
import math

import CoolProp.CoolProp as CP
import numpy as np

from mh100.calculations import (cartridge_paths as cp, enclosure_thermal as et, equilibrium as eq, fluid_temperature as ft, fluids as fl, subcooling_budget as sb, thermal_network as tn)
from . import engineering_report as R
from .eng_doc import Doc, g

BAR = 1e5
EST = "EXPERIMENTALLY-UNVALIDATED"


def validation_stats():
    rows = list(csv.DictReader(open(R.OUTC / "equilibrium_validation_points.csv", encoding="utf-8")))
    out = {}
    for k in ("boettger2016", "chen2017_measured", "nist156_via_chen"):
        e = np.array([float(r["error_K"]) for r in rows if r["dataset"] == k])
        dp = np.array([float(r["dP_rel_pct"]) for r in rows if r["dataset"] == k])
        out[k] = {"n": len(e), "bias": e.mean(), "rmse": math.sqrt((e**2).mean()), "max": np.abs(e).max(), "dp_bias": dp.mean(), "dp_max": np.abs(dp).max()}
    return out


def sec_equilibrium(d: Doc, m):
    d.h(2, "4. Methane-hydrate equilibrium and subcooling")
    st = validation_stats()
    d.calc("4.1 Three-phase (L–H–V) equilibrium temperature T_eq(P): the implemented Klauda–Sandler model",
           ["LITERATURE-VERIFIED", "NUMERICALLY-SIMULATED"],
           "equilibrium: μ_w^H(T,P) = μ_w^L(T,P)   with   μ_w^H − μ_w^β = −RT Σ_i ν_i ln(1 + Σ_j C_ij f_j)   (van der Waals–Platteeuw)\n"
           "implemented as P2F-HydrateCalc `KlaudaSandler2003`, pure CH4 + pure water, structure I, absolute P; solved for T at given P; cached curve 28–95 bar at 0.5 bar spacing.",
           "van der Waals & Platteeuw, Adv. Chem. Phys. 2, 1 (1959); Klauda & Sandler, Ind. Eng. Chem. Res. 39, 3377 (2000), doi:10.1021/ie000322b (Kihara cell potentials fitted to hydrate data); software: Kunneman & Sum, SoftwareX (2025), doi:10.1016/j.softx.2025.102422, p2f-HydrateCalcLib 0.1.0.9.",
           "pure methane vapour (y = 1; real 'pure' methane has trace impurities), pure liquid water (no salts/inhibitors), no CH4 dissolved-gas effect beyond the model's internal treatment, ideal structure-I occupancy per the model; valid above the quadruple point (≈25.6 bar, T > 273.15 K).",
           [("T_eq", "equilibrium temperature", "K"), ("P", "absolute pressure", "Pa"), ("μ_w", "water chemical potential", "J/mol"), ("ν_i", "cavities of type i per water", "—"),
            ("C_ij", "Langmuir constant of guest j in cavity i", "1/Pa"), ("f_j", "guest fugacity", "Pa")],
           [f"the library solves the equality numerically; the implemented values at the worked pressures:",
            f"T_eq(30 bar) = {m.t_eq(30*BAR):.3f} K = {m.t_eq(30*BAR)-273.15:.2f} °C ;  T_eq(50 bar) = {m.t_eq(50*BAR):.3f} K = {m.t_eq(50*BAR)-273.15:.2f} °C ;  T_eq(80 bar) = {m.t_eq(80*BAR):.3f} K = {m.t_eq(80*BAR)-273.15:.2f} °C"],
           f"T_eq = {m.t_eq(30*BAR)-273.15:.2f} / {m.t_eq(50*BAR)-273.15:.2f} / {m.t_eq(80*BAR)-273.15:.2f} °C at 30 / 50 / 80 bar.",
           "Model error against experiment, §4.2. The solver is guarded (initial guesses below 273.15 K select the ice branch and return garbage in the raw library: rejected by the wrapper; three guesses agree within 1e-7 K).",
           "Compared in §4.2 with Böttger et al. (2016) and Chen et al. (2017).",
           "T_eq(P) fixes the absolute fluid temperature that corresponds to a chosen subcooling: 5 °C at 50 bar is only 1.57 K of subcooling, and above ≈ 43 bar is the only region where 5 K can be reached without taking the liquid below 0 °C.")
    d.p("**4.2 Validation against experiment** (`outputs/calculations/equilibrium_validation_points.csv`; error = T_model − T_experiment):")
    d.table(["dataset", "n", "bias [K]", "RMSE [K]", "max |error| [K]", "pressure-equivalent bias [%] (max)", "evidence class"], [
        ["Böttger, Kamps & Maurer 2016, Table 3 (σ_T 0.05 K, σ_p ~0.1 %), 29.45–88.95 bar", st["boettger2016"]["n"], f"{st['boettger2016']['bias']:+.3f}", f"{st['boettger2016']['rmse']:.3f}", f"{st['boettger2016']['max']:.3f}", f"{st['boettger2016']['dp_bias']:+.2f} ({st['boettger2016']['dp_max']:.2f})", "LITERATURE-VERIFIED (13 points transcribed from the paper)"],
        ["Chen, Pinho & Hartman 2017, Table 1 measured, 30.0–80.9 bar (±0.01 K repeatability)", st["chen2017_measured"]["n"], f"{st['chen2017_measured']['bias']:+.3f}", f"{st['chen2017_measured']['rmse']:.3f}", f"{st['chen2017_measured']['max']:.3f}", f"{st['chen2017_measured']['dp_bias']:+.2f} ({st['chen2017_measured']['dp_max']:.2f})", "LITERATURE-VERIFIED (6 points)"],
        ["NIST SRD #156 as printed in Chen Table 1", st["nist156_via_chen"]["n"], f"{st['nist156_via_chen']['bias']:+.3f}", f"{st['nist156_via_chen']['rmse']:.3f}", f"{st['nist156_via_chen']['max']:.3f}", f"{st['nist156_via_chen']['dp_bias']:+.2f} ({st['nist156_via_chen']['dp_max']:.2f})", "reference scatter"]])
    d.p("![equilibrium validation](../outputs/plots/eng_equilibrium_validation.png)")
    pp = [30, 40, 50, 60, 70, 80]
    cc = []
    for p in pp:
        t = m.t_eq(p * BAR)
        slope_model = sb.dteq_dp_k_per_bar(p)
        slope_cc = t**2 / (8031.3 * p * BAR) * BAR            # Böttger eq.(1): ln(p/MPa) = 30.35 − 8031.3/T  ->  dT/dp = T²/(8031.3 p)
        cc.append([p, f"{t-273.15:.2f}", f"{slope_model:.3f}", f"{slope_cc:.3f}", f"{100*(slope_model/slope_cc-1):+.1f} %"])
    d.p("**Independent slope check** (Clausius–Clapeyron form of Böttger's own fit, eq. (1): ln(p/MPa) = 30.35 − 8031.3/T, so dT/dP = T²/(8031.3 P)) against the model's numerical slope:")
    d.table(["P [bar]", "T_eq [°C]", "dT_eq/dP model [K/bar]", "from Böttger eq. (1) [K/bar]", "difference"], cc)
    d.p("The slopes agree within ±11 % (2 % at 50 bar). The residual follows the known offset between the model and Böttger's own fit (the model's pressure is 0.10 MPa lower on average, §4.2 / `equilibrium_validation.json`): "
        "it is a measure of how much the two descriptions of the same experimental boundary differ, not a second validation.")
    d.p(f"**Uncertainty.** The model is {st['boettger2016']['bias']:+.2f} K above Böttger (12 of 13 points have the same sign: a systematic offset) and {st['chen2017_measured']['bias']:+.2f} K against Chen (RMSE {st['chen2017_measured']['rmse']:.2f} K, max {st['chen2017_measured']['max']:.2f} K): "
        f"the two experiments themselves differ by 0.19 K mean (0.43 K max) and Chen differs from NIST by 0.38 K mean. The sign of any bias is therefore **not settled**; the combined T_eq model uncertainty is carried as ≈ 0.18 K (1σ), 18 % of a 1 K driving force. "
        "CSMGem was not available (licensed): no substitute is presented as CSMGem.")
    d.p("**4.3 Subcooling operating points.** ΔT_sub = T_eq(P) − T_fluid (a difference). Required *fluid* temperatures (°C), with * = below 0 °C (liquid-water ice/supercooling risk; Chen operated to −2.5 °C):")
    rows = []
    for p in (30, 35, 40, 45, 50, 60, 70, 80):
        t = m.t_eq(p * BAR)
        rows.append([p, f"{t-273.15:.2f}"] + [f"{t-s-273.15:.2f}" + ("*" if t - s < 273.15 else "") for s in (1, 2, 3, 4, 5)])
    d.table(["P [bar]", "T_eq [°C]", "1 K", "2 K", "3 K", "4 K", "5 K"], rows)
    d.p("The fluid must be ≥ 0 °C for 1 / 2 / 3 / 4 / 5 K at P ≥ 29.3 / 32.0 / 35.3 / 39.0 / 43.0 bar (`subcooling_achievable_range.csv`).")


def thermal_state():
    """Phase 4 network numbers from the implemented module AND from an explicit hand path (shared with the tests)."""
    P = R.P
    geo_ = ft.geometry(P)
    r_i, r_si, r_f = geo_["r_i"], geo_["r_si"], geo_["r_f"]
    a = tn.Assumptions()
    phi = a.phi
    t_f = 277.7
    s = {"r_i": r_i, "r_si": r_si, "r_f": r_f, "phi": phi, "k_si": a.k_si, "k_af": a.k_af, "k_gas": a.k_fill, "gap": a.gap, "arc": a.contact_arc_deg, "h_amb": a.h_amb, "t_amb": a.t_amb, "t_f": t_f}
    s["Rw_si"] = math.log(r_si / r_i) / (2 * math.pi * a.k_si)
    s["Rw_af"] = math.log(r_f / r_si) / (2 * math.pi * a.k_af)
    s["Rc"] = a.gap / (a.k_fill * r_f * math.radians(a.contact_arc_deg))
    s["Rwall"] = (s["Rw_si"] + s["Rw_af"]) / phi
    s["Rtot"] = s["Rwall"] + s["Rc"]
    s["Rwater"] = ft.r_water(geo_)
    s["q_amb"] = a.h_amb * math.pi * r_f * (a.t_amb - t_f)
    s["q_hyd"] = 3.89e-3 / R.L_COOL
    s["q"] = s["q_amb"] + s["q_hyd"]
    s["offset"] = s["q"] * s["Rtot"]
    s["lib"] = tn.fluid_rail_offset(geo_, a, t_f, hydrate_power_w=3.89e-3)["dT_total_K"]
    return s


def _offset(s, q, arc=None, gap=None, kg=None, kaf=None, ksi=None):
    arc = s["arc"] if arc is None else arc
    gap = s["gap"] if gap is None else gap
    kg = s["k_gas"] if kg is None else kg
    kaf = s["k_af"] if kaf is None else kaf
    ksi = s["k_si"] if ksi is None else ksi
    phi = arc / 360.0
    rw = (math.log(s["r_si"] / s["r_i"]) / (2 * math.pi * ksi) + math.log(s["r_f"] / s["r_si"]) / (2 * math.pi * kaf)) / phi
    rc = gap / (kg * s["r_f"] * math.radians(arc))
    return q * (rw + rc)


def churchill_chu_cylinder_h(D, T_s, T_inf):
    """Churchill & Chu (1975) horizontal cylinder, whole Ra range: Nu = (0.6 + 0.387 Ra^(1/6) / (1 + (0.559/Pr)^(9/16))^(8/27))², air properties at the film temperature."""
    tf = 0.5 * (T_s + T_inf)
    f = lambda q: CP.PropsSI(q, "T", tf, "P", 101325.0, "Air")
    rho, mu, k, cp = f("D"), f("V"), f("L"), f("C")
    nu, alpha, pr = mu / rho, k / (rho * cp), mu * cp / k
    ra = 9.80665 * (1 / tf) * abs(T_inf - T_s) * D**3 / (nu * alpha)
    nuss = (0.6 + 0.387 * ra ** (1 / 6) / (1 + (0.559 / pr) ** (9 / 16)) ** (8 / 27)) ** 2
    return nuss * k / D, ra, nuss


def sec_thermal(d: Doc):
    P = R.P
    s = thermal_state()
    rows = [("contact: N₂ film", s["q"] * s["Rc"]), ("silica wall", s["q"] * s["Rw_si"] / s["phi"]), ("fluoropolymer coating", s["q"] * s["Rw_af"] / s["phi"])]
    d.h(2, "5. Thermal-resistance network: why the fluid is warmer than the rail")
    net = {"Rc": s["Rc"], "Rtot": s["Rtot"], "Rw_si": s["Rw_si"] / s["phi"], "Rw_af": s["Rw_af"] / s["phi"], "Rwater": s["Rwater"], "q_amb": s["q_amb"], "q_hyd": s["q_hyd"], "q": s["q"], "h_amb": s["h_amb"], "phi": s["phi"], "offset": s["offset"]}
    R.plot_thermal_network(net)
    d.p("![thermal network - original assumed uniform-film scenario](../outputs/plots/eng_thermal_network.png)")
    d.p("*Figure 5.1a: the ORIGINAL assumed uniform-film scenario. The 2.19 K it gives is one assumption set, not a preferred or calibrated value; the wedge-contact scenario follows in Figure 5.1b.*")
    wrows = []
    for d0 in (0.3, 1, 2, 5, 10, 25, 55):
        w = ft.offset_wedge(P, d0 * 1e-6)
        wrows.append((d0, w["G_contact"], w["R_contact_wall"], w["R_water"], w["R_total"], w["offset_K"]))
    R.plot_wedge_network(wrows)
    d.p("![thermal network - wedge contact scenario](../outputs/plots/eng_wedge_network.png)")
    d.p("*Figure 5.1b: wedge-contact scenario (resistances shown for delta0 = 2 µm). Its predicted offset varies with the unmeasured gap; neither scenario is calibrated.*")
    d.calc("5.1 Radial network and the 2.19 K offset (Phase 4 uniform-film model)",
           ["ANALYTICALLY-CALCULATED", "ASSUMED", EST],
           "T_fluid − T_rail = q' (R'_contact + R'_wall) ;  R'_wall = [ln(r_si/r_i)/(2π k_si) + ln(r_f/r_si)/(2π k_AF)] / φ ;  R'_contact = gap / (k_N2 r_f θ) ;  φ = θ/360° ;\n"
           "q' = h_amb π r_f (T_amb − T_fluid) + P_hyd / L_cooled",
           "steady radial conduction in concentric cylinders (Incropera & DeWitt, Fundamentals of Heat and Mass Transfer, cylinder wall); thin-gap conduction across a film; code: `thermal_network.fluid_rail_offset`.",
           "(1) the capillary touches the rail over a 60° arc through a **uniform 50 µm nitrogen film** (the groove side clearance reused as the film under the capillary); (2) heat reaches the bore wall only through that arc (1-D radial paths divided by φ = 1/6, no circumferential spreading); "
           "(3) the bore fluid is isothermal (the bore convection resistance is omitted); (4) heat gain q'_amb uses h_amb = 10 W/m²K on the exposed upper half at 22 °C; (5) hydrate heat is the 3.89 mW upper bound spread uniformly over 50 mm; (6) k_si = 1.4, k_AF = 0.15 W/m·K and k_N2 = 0.024 W/m·K are textbook values, not measured.",
           [("r_i, r_si, r_f", "bore, silica, coated radii", "m"), ("k_si, k_AF, k_N2", "conductivities", "W/m·K"), ("gap", "N₂ film thickness", "m"), ("θ", "contact arc", "rad"), ("h_amb", "ambient coefficient", "W/m²K"),
            ("q'", "heat gain per length", "W/m"), ("R'", "thermal resistance per length", "K·m/W")],
           [f"R'_silica = ln({s['r_si']*1e6:.1f}/{s['r_i']*1e6:.1f})/(2π × {s['k_si']}) = {s['Rw_si']:.4f} K·m/W (per radian-equivalent; before 1/φ)",
            f"R'_coating = ln({s['r_f']*1e6:.1f}/{s['r_si']*1e6:.1f})/(2π × {s['k_af']}) = {s['Rw_af']:.4f} K·m/W",
            f"R'_wall = ({s['Rw_si']:.4f} + {s['Rw_af']:.4f}) / (1/6) = {s['Rwall']:.4f} K·m/W",
            f"R'_contact = 50e-6 / ({s['k_gas']} × {s['r_f']:.4e} × {math.radians(s['arc']):.4f}) = {s['Rc']:.4f} K·m/W", f"R'_total = {s['Rwall']:.4f} + {s['Rc']:.4f} = {s['Rtot']:.4f} K·m/W",
            f"q'_amb = 10 × π × {s['r_f']:.4e} × ({s['t_amb']:.2f} − {s['t_f']:.2f}) = {s['q_amb']:.4f} W/m ;  q'_hyd = 3.89e-3 / 0.050 = {s['q_hyd']:.4f} W/m ;  q' = {s['q']:.4f} W/m",
            f"ΔT = q' R'_total = {s['q']:.4f} × {s['Rtot']:.4f} = {s['offset']:.4f} K   (module `fluid_rail_offset`: {s['lib']:.4f} K)"],
           f"**ΔT_offset = {s['offset']:.2f} K** (positive: the fluid is warmer than the rail).",
           "Decomposition below; one-at-a-time sensitivities in §5.3. The result is *linear* in q' and in the film thickness; the film thickness is the single most influential and least known input.",
           "No measurement of fluid-versus-rail temperature in this capillary exists. The only related published number is Chen's IR map (0.1033 K non-uniformity across their silicon observation zone, ESI Fig. S2), a different geometry and a different quantity.",
           "T_rail ≠ T_fluid: the rail setpoint must be T_fluid,target − ΔT_offset, and the *uncertainty* of ΔT_offset, not its mean, limits the subcooling that can be claimed (§7).")
    tot = sum(r[1] for r in rows)
    d.table(["contribution", "ΔT [K]", "share"], [[r[0], f"{r[1]:.3f}", f"{100*r[1]/tot:.1f} %"] for r in rows] + [["total", f"{tot:.3f}", "100 %"]])
    d.table(["heat gain", "q' [W/m]", "ΔT contribution [K]", "share"], [["ambient (h_amb 10 W/m²K, exposed half-cylinder, 22 °C)", f"{s['q_amb']:.4f}", f"{s['q_amb']*s['Rtot']:.3f}", f"{100*s['q_amb']/s['q']:.0f} %"],
                                                                         ["hydrate (3.89 mW upper bound)", f"{s['q_hyd']:.4f}", f"{s['q_hyd']*s['Rtot']:.3f}", f"{100*s['q_hyd']/s['q']:.0f} %"]])
    d.p(f"The nitrogen contact film is **{100*s['Rc']/s['Rtot']:.0f} % of the resistance**; the silica wall is {100*s['Rw_si']/s['phi']/s['Rtot']:.0f} % and the fluoropolymer coating {100*s['Rw_af']/s['phi']/s['Rtot']:.0f} %, "
        f"although the coating is only 15 µm thick: its k (0.15, ASSUMED) is 9× lower than silica's. The contact arc enters twice (φ in the wall term, θ in the gas term): ΔT ∝ 1/θ approximately.")
    # tornado
    k_n2_cp = CP.PropsSI("L", "T", 270.0, "P", 101325.0, "Nitrogen")
    base = s["offset"]
    q0 = s["q"]
    cases = [("film gap 10–100 µm", _offset(s, q0, gap=10e-6), _offset(s, q0, gap=100e-6)),
             ("contact arc 30–120°", _offset(s, q0, arc=120.0), _offset(s, q0, arc=30.0)),
             ("h_amb 5–30 W/m²K", _offset(s, s["q_hyd"] + 5.0 * math.pi * s["r_f"] * (s["t_amb"] - s["t_f"])), _offset(s, s["q_hyd"] + 30.0 * math.pi * s["r_f"] * (s["t_amb"] - s["t_f"]))),
             ("k_AF 0.10–0.25 W/m·K", _offset(s, q0, kaf=0.25), _offset(s, q0, kaf=0.10)),
             ("k_si 1.2–1.6 W/m·K", _offset(s, q0, ksi=1.6), _offset(s, q0, ksi=1.2)),
             (f"k_N2 ±5 % (CoolProp {k_n2_cp:.4f} at 270 K)",_offset(s, q0, kg=s["k_gas"] * 1.05), _offset(s, q0, kg=s["k_gas"] * 0.95)),
             ("hydrate heat 0–3.89 mW", _offset(s, s["q_amb"]), base)]
    cases = [(n, lo, hi, base) for n, lo, hi in cases]
    R.plot_offset_breakdown(rows, cases)
    d.p("![offset breakdown](../outputs/plots/eng_offset_breakdown.png)")
    d.h(3, "5.3 Sensitivity (one at a time, base 2.19 K)")
    d.table(["parameter and range", "ΔT_offset low [K]", "ΔT_offset high [K]"], [[c[0], f"{c[1]:.2f}", f"{c[2]:.2f}"] for c in cases])
    d.p(f"CoolProp nitrogen conductivity at 270 K, 1 atm is {k_n2_cp:.4f} W/m·K against the textbook 0.024 used ({100*(k_n2_cp/0.024-1):+.1f} %): the gas property is not the uncertainty; the **film thickness and the contact geometry are**.")
    # external heat gain
    t_s = s["t_f"]
    h_cc, ra_cc, nu_cc = churchill_chu_cylinder_h(2 * s["r_f"], t_s, s["t_amb"])
    q_cc = h_cc * math.pi * s["r_f"] * (s["t_amb"] - t_s)
    q_stack = et.capillary_gain_per_length(t_s, P)
    wedge = ft.offset_wedge(P, 2e-6)
    d.h(3, "5.4 The external heat-gain boundary condition: three models, one unresolved choice")
    d.p("q'_amb is the largest *boundary-condition* assumption. The repository contains three different descriptions; all are ASSUMED/unvalidated:")
    rr = []
    for label, q in (("(a) exposed half-cylinder, h_amb = 10 W/m²K (used for the 2.19 K)", s["q_amb"]),
                     ("(b) Churchill–Chu horizontal cylinder, free air, h = %.1f W/m²K (Ra = %.1e, Nu = %.2f)" % (h_cc, ra_cc, nu_cc), q_cc),
                     ("(c) through the optical stack: cover touching, gas gap, lid window, outside (`capillary_gain_per_length`)", q_stack),
                     ("(d) none (capillary surrounded by surfaces at rail temperature): hydrate heat only", 0.0)):
        rr.append([label, f"{q:.4f}", f"{(q+s['q_hyd'])*s['Rtot']:.2f}", f"{(q+s['q_hyd'])*wedge['R_total']:.2f}"])
    d.table(["model of the external gain", "q'_amb [W/m]", "ΔT, Phase 4 contact [K]", "ΔT, wedge contact (δ0 = 2 µm) [K]"], rr)
    d.p("Model (b) is an *upper bound* for an exposed capillary (it assumes a warm 22 °C surrounding with nothing cold nearby); in the real assembly the capillary lies in the groove under a cover that is cooled with the rail, "
        "so the covered cooled section sees model (c) or less. Model (c) is the one used in the Phase 4d cover study (offset 1.45 K with the Phase 4 contact). **No measurement distinguishes (a), (c), (d).** "
        "The offset therefore spans 1.0–2.2 K with the uniform-film contact and 0.16–0.36 K with the wedge contact before any measurement.")
    # wedge
    d.calc("5.5 Wedge contact model, thermal entrance and Monte Carlo (Phase 7)",
           ["NUMERICALLY-SIMULATED", "ASSUMED", EST],
           "G' = ∫ dθ / (a_w + h(θ)/(k_N2 r_f)) ;  h(θ) = max(δ0, min(r_f(1 − cosθ) + δ0, side-wall gap)) ;  R'_total = R'_water + 1/G' ;  R'_water = 1/(π Nu k_w) ;  L_th = ρ c_p Q R'\n"
           "T_fluid(x) − T_rail = ΔT_offset + (T_in − T_rail − ΔT_offset) exp(−x/L_th)",
           "geometry of a cylinder on a flat plane (gap wedge); laminar bore Nu = 4.36 (constant wall flux, Incropera & DeWitt); thermal entrance as first-order relaxation. Code: `fluid_temperature.py`.",
           "the capillary lies on the flat groove bottom with a minimum gap δ0 (roughness/particles), side clearance 55 µm; each angular element is a series wall + gas resistance; circumferential wall conduction and solid contact are ignored (conservative); the cover contact is ignored; the bore is laminar and uniform (no gas slug).",
           [("δ0", "minimum gap capillary–groove bottom", "m"), ("h(θ)", "local gas gap", "m"), ("a_w", "radial wall resistance per radian", "K·m/W"), ("L_th", "thermal-entrance e-folding length", "m"), ("Q", "water flow", "m³/s")],
           [f"a_w = ln(r_si/r_i)/k_si + ln(r_f/r_si)/k_AF = {ft.a_wall(ft.geometry(P)):.4f} K·m/W", f"R'_water = 1/(π × 4.36 × 0.6) = {s['Rwater']:.4f} K·m/W",
            f"δ0 = 2 µm:  G' = {wedge['G_contact']:.4f} W/m·K ;  R'_total = {wedge['R_total']:.4f} ;  ΔT = {wedge['offset_K']:.3f} K  (q' = {wedge['q_amb']+wedge['q_hyd']:.4f} W/m)",
            "δ0 = 0.3 / 1 / 5 / 10 / 25 / 55 µm → ΔT = " + " / ".join(f"{ft.offset_wedge(P, x*1e-6)['offset_K']:.2f}" for x in (0.3, 1, 5, 10, 25, 55)) + " K"],
           "ΔT_offset = 0.33–0.70 K for δ0 = 0.3–25 µm; 1.05 K if the capillary floats 55 µm above the groove bottom (bound).",
           "Monte Carlo (δ0 lognormal median 2 µm σ_ln 0.8, lateral seating uniform ±55 µm, k_AF U(0.10, 0.25), h_amb U(5, 15), all ASSUMED): see below. Thermal length (wedge): "
           + ", ".join(f"{q:g} µL/min → {ft.thermal_length_m(q, wedge['R_total'])*1e3:.2f} mm" for q in (1, 5, 20, 50, 100)) + "; with the Phase 4 contact it is 6× longer (e.g. 17 mm at 20 µL/min).",
           "None. This is a different model of the same unmeasured contact; the two differ by a factor 6 and cannot be ranked without a measurement.",
           "The contact seating decides whether the offset is 0.3 K or 2 K. Calibrate in situ (ice melting point at 0 °C; hydrate dissociation at a known pressure, T_eq ± 0.18 K) before claiming 1–3 K subcooling. The flow rate also matters: above ~50 µL/min the fluid has not reached the wall temperature within the visible window.")
    dist = ft.offset_distribution(P, 2000)
    d.p(f"Monte Carlo (n = 2000, seed 7): mean {dist.mean():.3f} K, sd {dist.std():.3f} K, P5/P50/P95 = {np.percentile(dist,5):.3f}/{np.percentile(dist,50):.3f}/{np.percentile(dist,95):.3f} K. "
        "Pressure has no effect on the offset (gap gas is purge N₂ near 1 atm; water properties change < 1 % over 30–80 bar). The sapphire insert (polished flat, 2×1 mm strip, bonded joint) changes it by +0.005 K.")
    return {"offset_sd": float(dist.std()), "offset_mean": float(dist.mean()), "state": s, "wedge": wedge}
