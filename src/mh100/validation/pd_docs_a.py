"""Documents 01 (requirements matrix) and 02 (governing equations and boundary conditions)."""
from __future__ import annotations

import math

from mh100.calculations import hydrodynamics as hd, subcooling_budget as sb
from mh100.design import axial_thermal as at, study as S
from .pd_common import chain, f, header, table

PX_UM = 5.5                       # ASSUMED camera pixel pitch (camera UNIDENTIFIED)


def ca_for_film_um(d_um, film_um):
    lo, hi = 1e-8, 1.0
    for _ in range(200):
        mid = math.sqrt(lo * hi)
        if hd.bretherton_film(d_um * 1e-6, mid) * 1e6 < film_um:
            lo = mid
        else:
            hi = mid
    return math.sqrt(lo * hi)


def doc01(ctx):
    base = S.Candidate(100.0, 27.0, "A", "10x")
    h = S.hydro(base, 60.0)
    sig_t, mean_off = S.sigma_t_fluid(base)
    sub = sb.uncertainty_budget(50.0, float(__import__("numpy").std(S.offset_samples(base))), axial_span_k=S.span_over(base, S.l_obs_mm(base)))
    ca_res = ca_for_film_um(100.0, 2.0)
    mu = S.fluid_props()["mu_l"]
    u_res = ca_res * 0.0675 / mu
    px = PX_UM / 10.0
    f_front = 196.3e-6 / (10 * px * 1e-6)
    expo = px * 1e-6 / 196.3e-6
    t_front_slow = 10 * px * 1e-6 / 3.1e-6
    allowed = [(t, v, 0.1 * t * v * 1e-6 * 1e3) for t in (10.0, 60.0, 300.0) for v in (3.1, 196.3)]
    L = header("MH-100 - scientific and engineering requirements matrix", "It precedes any CAD change.")
    L += ["Every measurement lists operating range, resolution, accuracy, duration, method and calibration. The **basis** column separates: "
          "**APPROVED** (user-approved: Prof. Hartman meeting feedback and the project brief, README section 3), **LITERATURE** (published benchmark values) and **PROPOSED** (design target chosen here, open to challenge). "
          "Derived consequences are computed (section 2).", "",
          "## 1. Matrix", "",
          table(["ID", "measurement", "operating range", "resolution", "accuracy / uncertainty target", "duration", "method", "calibration", "basis"],
                [["R-01", "nucleation induction time", "30-81 bar; 1-5 K subcooling (Chen 1-4 K; 5 K approved extra condition)", "<= 1 frame period (<= 1 s)", "bias <= 10 % of t_ind (requires the whole cooled length to be observed: section 2.1)", "seconds to >= 24 h (PROPOSED; no induction-time data for this geometry)", "video onset detection + Raman confirmation; clock-synchronised with P, T", "camera clock vs logger; T_fluid per R-05", "APPROVED (induction-time measurement) + PROPOSED numbers"],
                 ["R-02", "hydrate-front propagation velocity", "3.1-196.3 um/s", f"displacement >= 10 px ({10*px:.1f} um at 10x): frame interval >= {t_front_slow:.1f} s at the slow end; >= {f_front:.0f} fps and exposure <= {expo*1e3:.1f} ms at the fast end", "velocity +/- 10 %", "minutes per front", "video tracking of the front edge in a calibrated field", "pixel size by a stage micrometer; scale in situ from the 333 um silica OD", "LITERATURE (range) + PROPOSED"],
                 ["R-03", "gas-liquid flow regime and liquid holdup", "u = 0.1-100 mm/s (PROPOSED); Ca ~ 2e-6-2e-3; Bo ~ 1e-3 (capillary-dominated); Taylor flow expected, NOT proven", "bubble / slug length +/- 5 um (1 px at 10x = 0.55 um)", "length +/- 2 %, bubble velocity +/- 1 %", "10 s per condition (>= 10 unit cells in view)", "high-speed imaging of the calibrated field; holdup from bubble / slug lengths", "stage micrometer; pump flow vs bubble transit", "APPROVED (hydrodynamics list)"],
                 ["R-04", "methane-water interface geometry, film, mass transfer", f"film delta ~ {h['film_um']:.2f} um at u = {h['u_mm_s']:.2f} mm/s (MODELLED, sigma ASSUMED)", f"optical Abbe limit {S.objective_data(base)['abbe_um']:.2f} um (10x): the film is NOT resolvable below Ca ~ {ca_res:.1e} (u ~ {u_res*1e3:.0f} mm/s)", f"slip velocity to +/- 0.1 % (slip = {h['slip_fraction'] * 100:.2f} % at the design point)", "per condition", f"bubble velocity vs mean velocity (slip) and, at Ca >= ~{ca_res:.0e}, direct film imaging", "pump flow calibration (gravimetric); velocity from tracked bubbles", "APPROVED (hydrodynamics list); film value is MODELLED / unvalidated"],
                 ["R-05", "true fluid temperature and subcooling", "T_fluid 0-10 C; subcooling 1-5 K at 30-80 bar", "0.01 K logging", f"u(T_fluid) <= 0.10 K (10 % of the 1 K step) TARGET; achievable today: {sig_t:.2f} K (1 sigma) with the offset unmeasured; subcooling total {sub['RSS']:.2f} K (includes the equilibrium-model RMS {sub['equilibrium model vs experiment (RMS)']:.2f} K)", "hours", "rail PT100 x3 + modelled offset; fixed-point and position-resolved calibration (document 07)", "ice melting + hydrate dissociation + independent probe on a dummy cartridge", "APPROVED (temperature / subcooling) + PROPOSED target"],
                 ["R-06", "crystal morphology and optical tracking", "crystal size 2 um-bore", f"<= 2 um sampling: 10x Abbe {S.objective_data(base)['abbe_um']:.2f} um, pixel {px:.2f} um (camera ASSUMED)", "size +/- 1 px", "continuous", "bright-field imaging; transmitted illumination only if designed", "stage micrometer", "APPROVED (crystal growth / morphology)"],
                 ["R-07", "Raman confirmation of methane hydrate", "C-H stretch region ~2900-2920 cm-1: large cage 2905.1, small cage 2914.1, dissolved CH4 2911.7 cm-1 (Uchida et al. 2000 abstract; SOURCED, one dataset)", "spectral resolution <= 3 cm-1 (cage bands 9 cm-1 apart)", "band position +/- 1 cm-1", "seconds-minutes per spectrum (UNKNOWN: signal level must be measured; laser heating of the hydrate must be checked)", "LabRAM HR Evolution / LabSpec 6 (historical reference; installed hardware UNVERIFIED); 10x primary", "silicon 520.7 cm-1 and a methane-gas reference; wavelength calibration per session", "APPROVED (Raman characterisation) + SOURCED band positions"],
                 ["R-08", "pressure loss, hydrate obstruction and dissociation", "dP 0-5 bar differential, line pressure to the relief set point (undefined)", f"dP resolution <= 1 mbar (5 % of the {h['dP_total_mbar']:.0f} mbar clean signal), response <= 0.1 s (bubble frequency {h['bubble_freq_Hz']:.1f} Hz)", "dP +/- 1 mbar; absolute P +/- 0.1 bar (the installed 207 bar +/-0.5 % transducer gives +/-1 bar: NOT sufficient for dP)", "duration of the experiment", "differential transducer across the cooled section (NOT selected) + absolute transducers", "zero and span against a reference; hydrostatic offset check", "APPROVED (differential-pressure measurement) + DERIVED numbers"],
                 ["R-09", "capillary replacement and experimental repeatability", "cartridge exchange per capillary", "lateral +/- 25 um, focus +/- 5 um after re-seating (PROPOSED)", "re-seating offset change <= 0.05 K; leak-free on every change", "<= 30 min per exchange (PROPOSED)", "kinematic cartridge, per-cartridge calibration record", "offset calibration per cartridge (document 07)", "APPROVED (replaceable capillary) + PROPOSED numbers"]]), "",
          "Note on R-01: the first cell lists the benchmark ranges (Chen: 30-80.9 bar, 1-4 K, 2-80 uL/min, residence 0.4-16.1 min); induction times for this geometry are unknown and must be measured.", ""]
    L += ["## 2. Consequences derived from the requirements", "", "### 2.1 Induction-time bias from unobserved cooled length", "",
          "If nucleation occurs where the camera does not look, it is detected only when the front (3.1-196.3 um/s, PUBLISHED-BENCHMARK range) reaches the field, so the measured induction time is late by x_unobs / v_front. "
          "Allowed unobserved distance for a 10 % bias of the induction time: x = 0.1 t_ind v_front.", "",
          table(["t_ind [s]", "front speed [um/s]", "allowed unobserved cooled length [mm]"], [[f(t, 0), f(v, 1), f(x, 3)] for t, v, x in allowed]), "",
          "Even a millimetre of cooled-but-unobserved capillary biases the slow-front case by minutes. **Design rule (hard constraint in document 03): cooled length minus observed length <= 2.5 mm** (about 1.2 mm per end, "
          "the fast-front tolerance at t_ind = 60 s); the slow-front bias for the remaining margin must be reported with the data. The Rev A baseline (50 mm cooled, 27 mm observed) leaves 23 mm unobserved.", "",
          "### 2.2 Frame rate and exposure (camera UNIDENTIFIED: requirements, not a selection)", "",
          table(["task", "relation", "result"], [["front tracking, fast front", "f >= v / (10 px)", f"{f_front:.0f} fps at {px:.2f} um/px; exposure <= px / v = {expo*1e3:.1f} ms"],
                                                  ["bubble tracking at u = 20 mm/s", "f >= u / (10 px)", f"{0.020/(10*px*1e-6):.0f} fps at {px:.2f} um/px"],
                                                  ["bubble tracking at u = 200 mm/s (film imaging, Ca ~ %.0e)" % ca_res, "f >= u / (10 px)", f"{0.200/(10*px*1e-6):.0f} fps: impractical at 10x; use lower magnification (5 um/px: {0.200/(10*5e-6):.0f} fps) or a strobed single-shot"]]), "",
          "### 2.3 Temperature target versus today's capability", "",
          f"The target u(T_fluid) <= 0.10 K is **not met**: the Rev A budget gives {sig_t:.2f} K (offset MC sigma {float(__import__('numpy').std(S.offset_samples(base))):.2f} K, PT100 class A, controller 0.10 K ASSUMED, axial). "
          f"The offset mean ({mean_off:.2f} K MODELLED) can be removed by a setpoint correction only after it is measured; the requirement therefore **forces a calibration** (document 07) rather than a design-only solution.", ""]
    return "\n".join(L)


EQUATIONS = [
    ("Hydrodynamics", [
        "j = Q / A ; u_tot = j_l + j_g ; Re = rho j d / mu ; Ca = mu u / sigma ; We = rho u^2 d / sigma ; Bo = delta_rho g d^2 / sigma",
        "Film (Aussillous-Quere, wetting liquid, Ca << 1): delta / r = 1.34 Ca^(2/3) / (1 + 3.35 Ca^(2/3)) ; bubble speed U_b = u / (1 - 2 delta/d)^2 (stagnant film)",
        "Single-phase: dP = 128 mu L Q / (pi d^4) ; bubble cap: dP_b = 3.58 (3 Ca)^(2/3) sigma / r = 7.16 (3 Ca)^(2/3) sigma / D per bubble (Bretherton 1961) ; unit cell L_b/d = 1 + Qg/Ql, L_s/d = 1 + Ql/Qg (squeezing scaling, NOT validated here)",
        "Gas actual flow: Q_g = n_dot Z R T / P ; interfacial area per volume a = 4 (1 - 2 delta/d) beta / d ; diffusion time t_D = (d/2)^2 / D"],
     ["inlet: Q_l, Q_g set by the pumps (flow-rate BC); outlet: back pressure P_out (pressure BC); no-slip at the wall with a wetting film", "UNKNOWN: methane-water interfacial tension at 278 K / 50 bar (bracket 0.060-0.075 N/m; pure-water 0.0750 SOURCED by CoolProp), contact angle on silica", "the mixer sets the unit cell: NOT predicted (document 06)"]),
    ("Thermodynamics", [
        "T_eq(P): Klauda-Sandler P2F fit (cached curve, RMS 0.18 K against Boettger 2016 + Chen 2017) ; subcooling dT_sub = T_eq(P) - T_fluid",
        "Gibbs-Thomson shift of the equilibrium in a bore d: dT = 4 sigma_hw T_eq / (rho_h dH d) -> < 0.01 K for d >= 50 um for any sigma_hw <= 0.05 N/m (confinement is NOT a design driver at these diameters)"],
     ["P and T uniform across the section; hydrate = sI CH4.5.75 H2O (rho 913-920 kg/m3, dH 436.5 kJ/kg SOURCED via Chen ESI)", "UNKNOWN: hydrate-water interfacial tension, wall wettability of silica by hydrate"]),
    ("Heat transfer", [
        "rho cp Q dT/dx = (T_rail(x) - T)/R' + q'_ext + q'_hyd ; R' = R'_water + 1/G'_contact ; R'_water = 1/(pi Nu k) (Nu = 4.36)",
        "G' = integral over the circumference of d(theta) / (a_w + h(theta)/(k_N2 r_f)), a_w = ln(r_si/r_i)/k_si + ln(r_f/r_si)/k_AF ; h = delta0 + wedge / groove geometry (document 05)",
        "q'_ext from the assembled stack (cover gap, cover, lid gas gap, window, outside) ; q'_hyd = conversion x n_CH4 x dH_mol / L ; rail: k A T'' = - q' + extraction (rail_profile) ; TEC: Q_c = alpha I T_c - I^2 R/2 - K dT (fitted to the manufacturer curves)",
        "transient: C dT_rail/dt = - Q_TEC(T_rail) + Q_load ; fluid time constant tau_f = rho cp pi r_i^2 R'"],
     ["rail isothermal across its section; ambient 22 C; N2 purge gas properties; hot face at coolant + plate drop", "ASSUMED: delta0 (lognormal), h_amb / outside coefficient, k_AF, C_cold, conversion fraction"]),
    ("Crystallization", [
        "front velocity: published range 3.1-196.3 um/s (Chen et al. 2017) ; heat-limited rate dx/dt = h' dT^n / (rho_h dH), n = 2.5 (Chen fit) ; mass-transfer-limited rate r_cryst (Chen ESI)",
        "hydrate volume rate if all methane converts: V_h = n_dot M_h / rho_h ; closure of the bore by a wall layer s: 1 - (1 - s/r)^2"],
     ["Chen parameters belong to a 200 um silicon-glass channel: applicability to a coated-silica capillary is UNVALIDATED", "UNKNOWN: induction time vs subcooling and confinement; morphology in this bore; conversion fraction"]),
    ("Mechanics", [
        "Lame hoop stress at the bore: sigma_h = P (r_o^2 + r_i^2)/(r_o^2 - r_i^2) (INDICATOR only; does not qualify the pressure boundary)",
        "Hertz line contact b = sqrt(4 F' R / (pi E*)), p_0 = 2F'/(pi b) ; conformity length lambda_c = 2 pi (EI a / w)^(1/4) ; beam bow of the rail under the TEC preload (tec_mounting)",
        "tolerance stack c = S - (2r - D) - lift - ... (cover_clearance) ; thermal expansion alpha_Cu 16.5e-6, alpha_Si 0.5e-6, PEEK 47e-6"],
     ["silica E 73 GPa, coating E 1 GPa (ASSUMED), copper 117 GPa", "UNKNOWN: Molex pressure rating, finished-OD tolerance, PEEK creep under preload"]),
    ("Optics", [
        "Abbe limit 0.5 lambda/NA (spot radius 0.61 lambda/NA) ; wave DOF lambda/NA^2 ; cone radius = z tan(asin NA) ; Raman Stokes wavelength 1/lambda_s = 1/lambda_0 - shift",
        "camera field = sensor / magnification ; frame rate f >= v / (10 px) ; vignetting-free length = opening - 2 z tan(asin NA)"],
     ["objective data from published listings; 10x MPlanN envelope is a placeholder; installed camera and relay UNIDENTIFIED", "UNKNOWN: objective transmission at 532 / 633 nm for the 50x, Raman signal level, laser heating limit"]),
    ("Safety / pressure boundary", [
        "blocked outlet: dP/dt = Q / (beta V) ; locked liquid: dP = integral (alpha/beta) dT ; trapped dissociation: dP = n R T / V_trap ; stored energy E = P V ln(P/P0) ; enclosure overpressure = P V_gas / (Z V_enc)"],
     ["rigid walls, ideal-gas upper bounds; ASSUMED volumes", "the assembled boundary must be QUALIFIED independently (document 08)"]),
]


def doc02(ctx):
    L = header("MH-100 - governing equations and boundary conditions", "Each block lists the equations used by the code, the boundary conditions, and what is unknown.")
    for name, eqs, bcs in EQUATIONS:
        L += [f"## {name}", "", "**Equations**", ""] + [f"* `{e}`" for e in eqs] + ["", "**Boundary conditions / assumptions / unknowns**", ""] + [f"* {b}" for b in bcs] + [""]
    L += ["## Property data status", "",
          table(["property", "value used", "class"], [["water density, viscosity, cp, compressibility", "CoolProp IAPWS-95 at the stated P, T", "SOURCED"], ["methane density, viscosity, Z", "CoolProp (Setzmann-Wagner) at the stated P, T", "SOURCED"],
                                                      ["water surface tension (pure)", "0.0750 N/m at 278 K (CoolProp)", "SOURCED"], ["methane-water interfacial tension", "0.060-0.075 N/m bracket", "ASSUMED (Yasuda, Mori, Ohmura 2016 pendant-drop data exist; not retrieved)"],
                                                      ["CH4 diffusivity in water", "1.5e-9 m2/s", "ASSUMED (order of magnitude)"], ["N2 conductivity", "CoolProp", "SOURCED"], ["Teflon AF conductivity / modulus", "0.15 W/m.K / 1 GPa", "ASSUMED"],
                                                      ["hydrate dH, density, hydration number", "436.5 kJ/kg, 913-920 kg/m3, 5.75", "SOURCED (Sloan & Koh via Chen ESI)"], ["growth velocity range", "3.1-196.3 um/s", "PUBLISHED-BENCHMARK"]]), ""]
    return "\n".join(L)
