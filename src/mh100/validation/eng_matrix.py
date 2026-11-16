"""docs/calculation_validation_matrix.md and docs/cad_dimension_traceability.md (generated; values read live from Params)."""
from __future__ import annotations

import math

from mh100.cad.parameters import Params
from mh100.calculations import cartridge_paths as cp
from .eng_doc import Doc

LEG = ("LITERATURE-VERIFIED", "MANUFACTURER-SPECIFIED", "ANALYTICALLY-CALCULATED", "NUMERICALLY-SIMULATED", "ASSUMED", "EXPERIMENTALLY-UNVALIDATED")
T = "tests/test_engineering_verification.py::"


def validation_rows():
    """(id, quantity / equation, implementation, source, evidence actually available, classification, independent check)"""
    return [
        ("V01", "bore area, volume, ΔV/V = 2δd/d", "calculations/geometry.py", "elementary; Molex TSU100375 ID 100 ± 4 µm", "README volume examples reproduced exactly (tests/test_geometry.py)", "ANALYTICALLY-CALCULATED · MANUFACTURER-SPECIFIED", T + "test_geometry_by_hand"),
        ("V02", "which reading of the datasheet OD (363 coated vs bare)", "calculations/geometry.od_scenarios; Params.od_scenario", "Molex table; Polymicro drawing (owner's reading; not read by the assistant)", "mass-per-length check cannot separate A from B (0.198 g unit unstated)", "ASSUMED · EXPERIMENTALLY-UNVALIDATED", "—"),
        ("V03", "Q_r = Q_std (P_std/P)(T/T_std)(Z_r/Z_std)", "calculations/fluids.gas_flow_actual", "real-gas law; CoolProp methane (Setzmann & Wagner 1991)", "methane mass flow at 2 µL/min reproduces Chen's 98 µg/min within 8 %", "LITERATURE-VERIFIED · ANALYTICALLY-CALCULATED", T + "test_gas_flow_density_path_matches_formula"),
        ("V04", "τ = V/(Q_g,r + Q_l); β = Q_g/(Q_g + Q_l)", "calculations/residence_time.py", "homogeneous no-slip definitions (Wallis 1969)", "Chen's 0.4–16.1 min reproduced from 32.2 µL; β is not a measured holdup", "LITERATURE-VERIFIED (τ formula) · EXPERIMENTALLY-UNVALIDATED (holdup)", T + "test_residence_time_chen_reproduction"),
        ("V05", "Re = ρud/μ; j = Q/A", "calculations/hydrodynamics.py", "definitions; CoolProp water (IAPWS-95)", "Chen channel Re 0.7–69 reproduced within 12 % (different geometry)", "ANALYTICALLY-CALCULATED · LITERATURE-VERIFIED", "—"),
        ("V06", "Ca, We, Bo; film δ/r = 1.34Ca^(2/3)/(1 + 3.35Ca^(2/3))", "calculations/hydrodynamics.py", "Aussillous & Quéré 2000; Bretherton 1961", "σ fitted to Yasuda 2016 (57 points); film not measured here", "LITERATURE-VERIFIED (σ) · EXPERIMENTALLY-UNVALIDATED", T + "test_bretherton_film_limits"),
        ("V07", "ΔP = 128 μ L Q / (π d⁴)", "calculations/pressure_drop.hagen_poiseuille", "Hagen–Poiseuille (exact, laminar, incompressible)", "exact result; check by numerical integration of the Poiseuille profile", "ANALYTICALLY-CALCULATED · NUMERICALLY-SIMULATED (check)", T + "test_hagen_poiseuille_against_numerical_integration"),
        ("V08", "homogeneous mixture-viscosity two-phase ΔP", "calculations/pressure_drop.homogeneous_two_phase", "rough estimate", "falls BELOW the liquid-only value: not a bound, rejected for design", "EXPERIMENTALLY-UNVALIDATED", T + "test_homogeneous_estimate_is_not_a_bound"),
        ("V09", "Taylor flow ΔP = liquid slugs + N·3.58 (3Ca)^(2/3) σ/r", "validation/engineering_report.state", "Bretherton 1961", "none; N (bubble count) unknown", "ASSUMED · EXPERIMENTALLY-UNVALIDATED", "—"),
        ("V10", "stoichiometry n_h = 5.75; Q̇_hyd = ṅ ΔH = 3.89 mW", "calculations/crystal_growth.py, chen_model.dh_per_mol", "Sloan & Koh (ΔH 436.5 kJ/kg) via Chen", "ΔH per mole 52.2 kJ/mol reproduced; ideal-gas path agrees within 1 %", "LITERATURE-VERIFIED · ANALYTICALLY-CALCULATED", T + "test_hydrate_heat_independent_ideal_gas"),
        ("V11", "Chen 2017 model: eqs 3, 9, 10, Hatta, Lewis, C_m inversion", "calculations/chen_model.py", "Chen, Pinho & Hartman 2017 main text + ESI", "residence times, Re, ΔC, Hatta, Le, eq. 10 vs published extremes (3.5 %), Table 1 agreement (tests/test_chen_benchmark.py)", "LITERATURE-VERIFIED (apparatus-dependent: NOT transferable to the capillary)", "—"),
        ("V12", "T_eq(P), CH4 + water, L–H–V", "calculations/equilibrium.py → p2f-HydrateCalcLib 0.1.0.9", "Klauda & Sandler 2000; Kunneman & Sum 2025", "Böttger 13 pts bias +0.17 K RMSE 0.17 K; Chen 6 pts bias −0.02 K RMSE 0.18 K; CSMGem missing", "LITERATURE-VERIFIED (±0.2 K)", T + "test_clausius_clapeyron_slope"),
        ("V13", "dT_eq/dP, subcooling ΔT = T_eq − T_fluid, ice limit", "equilibrium.subcooling; subcooling_budget.dteq_dp", "Clausius–Clapeyron form of Böttger eq. (1)", "numerical slope agrees with the Böttger-fit slope within a few percent", "ANALYTICALLY-CALCULATED", T + "test_clausius_clapeyron_slope"),
        ("V14", "radial wall resistance ln(r2/r1)/(2πkL)", "calculations/heat_transfer.py; thermal_network.r_wall", "Incropera & DeWitt", "exact for concentric cylinders; check by numerical ∫dr/(2πkr)", "ANALYTICALLY-CALCULATED · NUMERICALLY-SIMULATED (check)", T + "test_radial_resistance_against_numerical_integration"),
        ("V15", "uniform-film contact R' = gap/(k r θ) and the 2.19 K offset", "calculations/thermal_network.fluid_rail_offset", "thin-gap conduction", "film thickness = groove side clearance (assumed); no fluid-temperature measurement", "ASSUMED · EXPERIMENTALLY-UNVALIDATED", T + "test_phase4_offset_hand_arithmetic"),
        ("V16", "wedge-contact conductance G' = ∫dθ/(a_w + h/(k r))", "calculations/fluid_temperature.g_wedge", "geometry of a cylinder on a plane", "independent quadrature agrees to 0.2 %; δ0 and seating unmeasured", "NUMERICALLY-SIMULATED · EXPERIMENTALLY-UNVALIDATED", T + "test_wedge_conductance_independent_quadrature"),
        ("V17", "Monte Carlo of the offset", "fluid_temperature.offset_distribution", "assumed input distributions", "reproducible (seeded); distributions are ASSUMED", "NUMERICALLY-SIMULATED · ASSUMED", "—"),
        ("V18", "thermal entrance L_th = ρ c_p Q R'", "thermal_network.thermal_length; fluid_temperature", "first-order relaxation along the tube", "exact solution of dT/dx = −(T − T_w)/L_th used as the check", "ANALYTICALLY-CALCULATED", T + "test_thermal_entrance_exact_solution"),
        ("V19", "external heat gain q'_amb (h_amb 10; stack model; Churchill–Chu cylinder)", "thermal_network; enclosure_thermal.capillary_gain_per_length", "Churchill & Chu 1975; Incropera & DeWitt", "three models disagree (0 – 0.25 W/m); no measurement picks one", "ASSUMED · EXPERIMENTALLY-UNVALIDATED", "—"),
        ("V20", "enclosure cold-side load by mechanism", "calculations/enclosure_thermal.py; cooling_budget.py", "Churchill & Chu 1975 (vertical plate); laminar flat plate; Fourier; linearised radiation", "no calorimetry; shell k, ε, leak rate, insulation grade assumed", "ANALYTICALLY-CALCULATED · ASSUMED · EXPERIMENTALLY-UNVALIDATED", "—"),
        ("V21", "T2 carrier conduction (adjusters, air gap, exposed faces)", "calculations/cartridge_paths.carrier_paths", "Fourier 1-D; isothermal-cold upper bound for the faces", "adjuster term check by hand (k A/L)", "ANALYTICALLY-CALCULATED · ASSUMED", T + "test_carrier_adjuster_conduction_by_hand"),
        ("V22", "focus drop Σ α L ΔT; tolerance chains; stiffness", "cartridge_paths.focus_drop_um, chain_rss_um", "linear expansion; textbook CTE (unsourced)", "tolerance chains are assumptions", "ANALYTICALLY-CALCULATED · ASSUMED · EXPERIMENTALLY-UNVALIDATED", "—"),
        ("V23", "rail axial profile with active extraction", "calculations/rail_profile.py", "1-D conduction; analytic Q_end L/(4kA)", "finite-difference solution vs analytic within 3 %", "NUMERICALLY-SIMULATED", T + "test_rail_profile_matches_analytic"),
        ("V24", "linear TEC model (α, R, K from V_max, I_max, ΔT_max)", "calculations/tec_model.py", "Rowe 1995; Lineykin & Ben-Yaakov 2007; Tark/Same Sky ratings", "algebraic identity Q_c(rated ΔT_max) = 0; Tark figure endpoints +8 % … −2 %; Same Sky manufacturer curves since extracted (V31) — the rated-point model is superseded for those modules", "ANALYTICALLY-CALCULATED · MANUFACTURER-SPECIFIED · EXPERIMENTALLY-UNVALIDATED", T + "test_tec_identity_and_fit"),
        ("V25", "hot-side energy balance Q_h = Q_c + P", "tec_model.operating_point; hot_side.tec_hot_side", "first law", "exact; checked in the matrix", "ANALYTICALLY-CALCULATED", T + "test_hot_side_energy_balance"),
        ("V26", "subcooling uncertainty budget (RSS)", "calculations/subcooling_budget.uncertainty_budget", "IEC 60751 class A; model RMS from V12; ASSUMED controller and transducer terms", "components are assumptions or datasheet bounds; not a measured uncertainty", "ASSUMED · EXPERIMENTALLY-UNVALIDATED", T + "test_uncertainty_rss"),
        ("V27", "Lamé hoop and axial stress", "calculations/mechanical.lame_hoop_inner", "Timoshenko & Goodier", "independent solution of the Lamé constants from the boundary conditions", "ANALYTICALLY-CALCULATED", T + "test_lame_from_boundary_conditions"),
        ("V28", "bending, thermal expansion, beam deflection", "calculations/mechanical.py", "Timoshenko; E, ρ, α textbook (unsourced)", "beam formula checked against the fourth-order integration", "ANALYTICALLY-CALCULATED · ASSUMED", T + "test_beam_deflection_by_double_integration"),
        ("V29", "moisture balance with Péclet-number outflow", "calculations/moisture_balance.py", "1-D advection–diffusion", "closed-form limits checked; D, RH, leak geometry assumed", "ANALYTICALLY-CALCULATED · ASSUMED · EXPERIMENTALLY-UNVALIDATED", "tests/test_phase6.py, test_phase7.py"),
        ("V31", "TEC performance from the manufacturer curves (Q, V vs dT at 5 currents, Th 27/50 °C): data-driven quadratic-in-current model", "calculations/tec_curves.py; tools/extract_tec_curves.py", "Same Sky CP50/CP35/CP20 datasheets rev. 09/12/2024 (vector graphics)", "extracted vertices reproduce rated Q_max/ΔT_max/V_max for CP50141 and CP35147; CP20151 curves disagree with its table (70 vs 66 K); design cases partly extrapolated below the lowest drawn current and below Th = 27 °C", "MANUFACTURER-SPECIFIED · NUMERICALLY-SIMULATED · EXPERIMENTALLY-UNVALIDATED", "tests/test_tec_curves.py"),
        ("V30", "wave DOF nλ/NA²; plate spherical aberration W040", "calculations/optics.py", "Born & Wolf", "wave DOF 1.26 µm vs the manufacturer's 0.65 µm for the 50×: definitions differ; both unvalidated for this stack", "ANALYTICALLY-CALCULATED · EXPERIMENTALLY-UNVALIDATED", "—"),
    ]


def validation_matrix_text():
    d = Doc()
    d.lines += ["# MH-100 Rev A — Calculation validation matrix", ""]
    d.p("Generated by `mh100.validation.engineering_report`. Each row names the equation, where it is implemented, its source, the **evidence actually available** (a passing unit test is not physical validation), "
        "and an independent check where one exists (a second derivation written without importing the implementation). Classes: " + ", ".join(LEG) + ".")
    d.table(["ID", "quantity / equation", "implementation", "source / reference", "evidence available", "class", "independent check"], [list(r) for r in validation_rows()])
    d.p("**Not used as validation:** the existence of a passing test; the Phase 4 contact film (an assumption); the rated-point TEC model for anything but screening; textbook material constants without a cited measurement.")
    d.p("**Calculations that remain unvalidated and what would validate them** are listed in `docs/engineering_calculations_rev_a.md`, section 10.")
    return d.text()


# ----------------------------------------------------------------------------------------------- CAD traceability
def trace_rows(P: Params):
    od, odm = P.finished_od, P.finished_od_max
    ball_z = P.cart_adjusters[0][3] - P.z_base_top
    return [
        # capillary
        ("capillary ID", f"{P.capillary_id*1e3:.0f} µm", "Molex TSU100375 datasheet (± 4 µm)", "MANUFACTURER-SPECIFIED", "Params.capillary_id; report §2.1"),
        ("finished OD", f"{od*1e3:.0f} ± {P.od_tol*1e3:.0f} µm", "table value read as the coated OD; written confirmation outstanding", "MANUFACTURER-SPECIFIED · PROVISIONAL", "Params.datasheet_od, od_scenario 'A'; report §2.2"),
        ("silica OD / wall", f"{P.silica_od*1e3:.0f} / {P.silica_wall*1e3:.1f} µm", "D_f − 2·15 µm ; (D_si − d)/2", "ANALYTICALLY-CALCULATED", "Params.silica_od, silica_wall"),
        ("coating", f"{P.coating*1e3:.0f} µm/side", "Molex nominal; tolerance unspecified", "MANUFACTURER-SPECIFIED", "Params.coating"),
        ("total capillary length", f"{P.capillary_total_length:.0f} mm", "50 mm cooled + two ends of ≈ 75 mm reaching the posts (x = ±52) and fitting blocks; proposed", "ASSUMED", "Params.capillary_total_length"),
        ("cooled length", f"{P.cooled_length:.0f} mm", "sets V = 0.393 µL, τ = 8.3 s at the design flow and the growth-distance budget (§3.2, §3.6); proposed", "ASSUMED", "Params.cooled_length"),
        # rail
        ("rail length", f"{P.rail_length:.0f} mm", "cooled length + rail_margin (10 mm)", "ASSUMED (margin)", "Params.rail_length, rail_margin"),
        ("rail width", f"{P.rail_width:.0f} mm", "≥ groove width 0.473 mm + the PT100 pockets 3 mm from the groove side + wall; spreading cross-section k A = 0.0187 W·m/K (rail-profile model, Phase 7); proposed", "ASSUMED", "Params.rail_width"),
        ("rail thickness", f"{P.rail_thickness:.0f} mm", "PT100 pockets Ø1.7 mm at mid-thickness (1.15 mm walls); k A for lateral conduction; proposed", "ASSUMED", "Params.rail_thickness"),
        ("groove width", f"{P.groove_width*1e3:.0f} µm", "= finished_od_max + 2 × groove_clearance = 373 + 100 µm (PROVISIONAL OD; clearance 50 µm/side assumed)", "ANALYTICALLY-CALCULATED · PROVISIONAL", "Params.groove_width; report §5 (the 55 µm side clearance is what the uniform-film model reuses)"),
        ("groove depth", f"{P.groove_depth*1e3:.0f} µm", "rail top (unchanged, −12.7 µm re axis) minus groove floor; the floor seats the NOMINAL capillary (capillary_seating = floor); PROVISIONAL", "ASSUMED · PROVISIONAL", "Params.groove_depth; docs/rev_a_interface_review.md"),
        ("groove bottom z", f"{P.z_groove_bottom:.4f} mm", "−finished_od/2 (floor seating; the visual-review geometry had −(r_max + clearance), a 55 µm floating capillary)", "ANALYTICALLY-CALCULATED", "Params.z_groove_bottom"),
        # stack
        ("TEC modules (3× CP50141, row envelope)", f"{P.tec_size[0]:.1f} × {P.tec_size[1]:.0f} × {P.tec_size[2]:.1f} mm", "PROVISIONALLY selected 2026-11-16 (docs/tec_integration_decision.md): 3× Same Sky CP50141, centres -15.6/0/+15.6 mm (46.2 mm span, meets the <=0.05 K axial-uniformity criterion); preload/clamp-bridge reaction, controller compatibility and transmitted illumination through the inter-module gaps are NOT designed/demonstrated", "SOURCED (module curves) · PROVISIONAL (integration)", "Params.tec_size, tec_module_positions; docs/tec_integration_decision.md"),
        ("hot-side plate / liquid cold plate", f"{P.heat_block[0]:.0f} × {P.heat_block[1]:.0f} × {P.heat_block[2]:.0f} mm", "PLACEHOLDER footprint = TEC; channels not designed", "ASSUMED · PLACEHOLDER", "Params.heat_block"),
        ("support gap (T2 springs / T1 PEEK length)", f"{P.support_gap:.0f} mm", "user baseline 5 mm PEEK length (T1); T2 reuses it as the spring envelope", "ASSUMED", "Params.isolation_size"),
        ("T1 spacers (legacy)", "4 × 5 × 5 × 5 mm PEEK", "owner baseline (k 0.29 W/m·K)", "ASSUMED", "Params.isolation_*; report §6"),
        ("lateral insulation thickness", f"{P.insulation_thickness:.0f} mm", "owner decision: closed-cell AF/ArmaFlex, k = 0.036 W/m·K (grade to verify)", "ASSUMED (decision)", "Params.insulation_thickness; report §6"),
        ("base", f"{P.base[0]:.0f} × {P.base[1]:.0f} × {P.base[2]:.0f} mm", "microscope-stage interface not defined; proposed", "ASSUMED", "Params.base"),
        # optics
        ("objective WD (10× / 50×)", "10.6 mm / 3.76 mm", "10×: published MPlanN (Chen 2017); 50×: conservative reference of the Evident/Edmund listings (4.5 – 3.76 mm) and guide (4.5 – 4.1 mm at 1100 nm)", "MANUFACTURER-SPECIFIED (50×) · LITERATURE (10×)", "Params.obj_wd_min; optics.WD_MODELS"),
        ("objective NA (10× / 50×)", "0.25 / 0.65", "published / listing", "MANUFACTURER-SPECIFIED", "Params.obj_na; sets the cone (lid opening)"),
        ("optical cover / lid window", f"{P.cover_thickness:.1f} / {P.enclosure_window_glass:.1f} mm", "total glass 1.0 mm ≤ the 50× correction-collar range 0–1.2 mm; proposed", "ASSUMED", "Params.cover_thickness, enclosure_window_glass"),
        ("retaining-frame thickness", f"{P.frame_thickness:.1f} mm", "reduced from 1.6 mm so the 50× stack keeps a 1.0 mm placeholder margin at WD 3.76 mm (0.06 mm spare is NOT validated)", "ASSUMED", "Params.frame_thickness; docs/thermal_phase4d.md §4"),
        ("front-lens plane z", f"{P.z_front_lens:.2f} mm (10×)", "= cover top + WD", "ANALYTICALLY-CALCULATED", "Params.z_front_lens"),
        ("lid opening length / width", f"{P.lid_opening_length:.1f} / {P.lid_opening_width:.1f} mm", "length = visible_length + 2 z_lid tan(asin NA) + 1 mm; width = max(window width, cone + 2 mm)", "ANALYTICALLY-CALCULATED", "Params.lid_opening_length/width"),
        ("visible length", f"{P.visible_length:.0f} mm", "vignetting-free scan length through the 30 × 8 mm frame opening at NA 0.65", "ANALYTICALLY-CALCULATED", "Params.scan_limit_frame"),
        ("accessible opening", f"{P.window_length:.0f} × {P.window_width:.0f} mm", "owner's preliminary 30 × 8 mm observation opening", "ASSUMED (owner)", "Params.window_length, window_width"),
        ("lid port", f"{P.lid_port[0]:.0f} × {P.lid_port[1]:.0f} mm", "must hold the largest objective aperture + window recess (50×: 36 × 10.2 mm)", "ASSUMED", "Params.lid_port; enclosure.py"),
        ("enclosure wall / inset / lid", f"{P.enclosure_wall:.0f} / {P.enclosure_inset:.0f} / {P.enclosure_lid_thickness:.1f} mm", "proposed; polymer shell k 0.2 W/m·K assumed in the load model", "ASSUMED", "Params.enclosure_*"),
        # cartridge
        ("cartridge carrier", f"{P.cart_block[0]:.0f} × {P.cart_block[1]:.0f} mm, {P.cart_block_clear:.0f} mm above the base", "butted to the rail ends outside the TEC span; the 4 mm gap is the carrier-to-base air path of report §6 (23–27 mW at 17–21 K)", "ASSUMED (concept)", "Params.cart_block*; cartridge.py"),
        ("adjuster ball/screw Ø", f"{P.cart_adjuster_d:.0f} mm (PEEK, ceramic ball)", "stainless would add 0.36 W (cold load): PEEK chosen by §6; thread/lock not designed", "ASSUMED", "Params.cart_adjuster_d"),
        ("kinematic seats", f"90° cone/vee, apex {P.cart_seat_depth:.1f} mm; ball centre {ball_z:.3f} mm above the base top", "ball centre = z_top − depth + √2 r + 0.02 mm for a 90° seat (tangent contact); outlet adjusters at y = ±5 mm", "ANALYTICALLY-CALCULATED", "Params.cart_adjusters; cartridge.seat_cuts"),
        ("cold-plate springs", f"Ø{P.spring_d:.0f} mm envelope", "hold the TEC against the rail; rate and preload NOT designed", "ASSUMED · PLACEHOLDER", "Params.spring_d"),
        ("coolant lines / manifold", f"Ø{P.coolant_line_d:.0f} mm; {P.coolant_manifold[0]:.0f} × {P.coolant_manifold[1]:.0f} × {P.coolant_manifold[2]:.0f} mm", "envelopes; hose, fittings and pump not selected", "ASSUMED · PLACEHOLDER", "Params.coolant_*"),
        # supports / fittings
        ("capillary posts", f"x = ±{P.post_x:.0f} mm, {P.post_size[0]:.0f} × {P.post_size[1]:.0f} mm PEEK", "free spans of 22 mm between post and rail end (self-weight droop 0.1 µm, §9)", "ASSUMED", "Params.post_x, post_size; supports.py"),
        ("end brackets / fitting blocks", f"bracket {P.bracket_length:.0f} mm; fitting {P.fitting_block[0]:.0f} × {P.fitting_block[1]:.0f} × {P.fitting_block[2]:.0f} mm", "simplified envelopes; sealing design undetermined (Molex OD/sealing outstanding)", "ASSUMED · PLACEHOLDER", "Params.bracket_length, fitting_block"),
        ("tubing OD", f"{P.tube_od:.4f} mm (1/16 in)", "reference stub tubing", "ASSUMED", "Params.tube_od"),
        # electrical and seals
        ("TEC lead Ø / PT100 wire Ø", f"{P.tec_lead_d:.1f} / {P.pt100_wire_d:.1f} mm", "gauge undecided until the module current is known (Joule/voltage-drop sweep)", "ASSUMED · PLACEHOLDER", "Params.tec_lead_d, pt100_wire_d; hot_side.py"),
        ("penetration clearance", f"{P.penetration_clearance:.1f} mm", "clearance only; every penetration is unsealed (83 mm² open) — seals not designed", "ASSUMED · PLACEHOLDER", "Params.penetration_clearance; report humidity table (Phase 7)"),
        ("lid gasket groove", f"{P.gasket_groove[0]:.1f} × {P.gasket_groove[1]:.1f} mm", "concept; compression, material, leak rate not designed", "ASSUMED · PLACEHOLDER", "Params.gasket_groove; seals.py"),
    ]


def traceability_text():
    P = Params.for_objective("10x")
    d = Doc()
    d.lines += ["# MH-100 Rev A — CAD dimension traceability", ""]
    d.p("Generated by `mh100.validation.engineering_report` from the live `Params.for_objective('10x')` (Rev A primary: 10× MPlanN, T2 cartridge, 363 µm coated-OD scenario). Every row says which calculation, "
        "manufacturer requirement or **explicitly stated assumption** fixes the dimension. Rows marked PLACEHOLDER or ASSUMED carry no engineering justification beyond what is written and must not be released for fabrication.")
    d.table(["dimension", "value", "what determines it", "class", "where"], [list(r) for r in trace_rows(P)])
    d.p("**Not fabrication-ready regardless of this table:** capillary groove width/depth, ferrule/fitting bores, seals and penetrations, TEC and cold-plate envelopes, spring rate and preload, adjuster threads, lid retention, and the 50× lid insert (0.06 mm spare is not a validated margin).")
    return d.text()
