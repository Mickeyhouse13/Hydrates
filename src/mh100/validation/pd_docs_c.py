"""Documents 05 (contact / support / cover / modular cartridge), 06 (mixing and operating modes), 07 (thermal and TEC), 08 (pressure boundary)."""
from __future__ import annotations

import numpy as np

from mh100.cad.parameters import Params
from mh100.calculations import capillary_support as cs, cover_clearance as cc, pressure_interfaces as pi, tec_curves as tcv, tec_mounting as tm
from mh100.design import axial_thermal as at, pressure_boundary as pb, study as S
from .pd_common import chain, f, header, table

P10 = Params.for_objective("10x")


def doc05(ctx):
    comp = cs.compare(P10, 2.0, 20.0)
    mv = cs.movement_and_forces(P10, 20.0)
    st60, st5 = cc.stack(P10, 0.0), cc.stack(P10, 0.0, cover_gap_mm=0.0)
    L = header("MH-100 - capillary contact / support and optical-cover design review (with modular-cartridge study)",
               "It consolidates `docs/rev_a_interface_review.md` (preserved) and adds the physics-to-geometry chain and the modular-cartridge analysis.")
    L += ["## 1. The contradiction and its resolution", "",
          "The visual-review CAD held the capillary axis 55 um above the groove floor (r_max + 50 um clearance) while the thermal strategy (Phase 7 wedge model) assumes the capillary lies on the floor. "
          "The 55 um was a **groove clearance**, not a gas gap. CAD parameter `capillary_seating = floor` (default since commit 518a865) seats the nominal capillary on the floor (depth 168.8 um, rail top unchanged), "
          f"so the geometry is consistent with the wedge model; the 55 um geometry is kept as `legacy` and bounded at {cs.floating_bound(P10)[0]:.2f} K.", "",
          "## 2. Candidate support geometries (finished-OD +/-10 um, delta0 = 2 um)", "",
          table(["strategy", "contact", "arc with gap <= 5 um [deg]", "lateral play [um]", "axis shift over OD tol [um]", "offset nominal [K]", "retention / stress", "assembly / replacement"],
                [["A flat floor + compliant pads", "line on the floor", f(comp[0]["per_od"]["nom"]["arc_deg"], 1), "+/-50-60", "10", f(comp[0]["per_od"]["nom"]["offset_K"], 3), f"pads 20 N/m: b {comp[3]['hertz_b_um']:.1f} um, p0 {comp[3]['hertz_p0_MPa']:.1f} MPa on the coating", "lay-in; no insertion force"],
                 ["B 90 deg V-groove", "two lines at +/-45 deg", f(comp[1]["per_od"]["nom"]["arc_deg"], 1), "0 (self-centring)", "14.1", f(comp[1]["per_od"]["nom"]["offset_K"], 3), "flank loads 0.71 W each", "lowering fixture; wedging at +10 um OD"],
                 ["C round-bottom R_g = r_max + 5 um", "line + conformal wedge", f(comp[2]["per_od"]["nom"]["arc_deg"], 1), "0", "10", f(comp[2]["per_od"]["nom"]["offset_K"], 3), "pinch if OD > 2 R_g - clearance", "needs micro-ball-end machining (UNCONFIRMED); lowering fixture"]]), "",
          "Contact is a gas wedge (Hertz arcs are < 2 degrees even at 20 N/m); the offset depends on the unmeasured gap delta0 (0.3-5 um: A 0.35-0.45 K, B 0.19-0.25 K, C 0.14-0.21 K). "
          f"Gravity alone bridges rail undulations shorter than {mv['lambda_gravity_mm']:.0f} mm; 20 N/m retention follows those longer than {mv['lambda_retention_mm']:.0f} mm.", "",
          "## 3. Optical-cover clearance", "",
          f"Visual-review nominal {st5['nominal_um']:.0f} um: worst case {st5['worst_min_um']:.0f} .. +{st5['worst_max_um']:.0f} um (interference possible). Adopted nominal {st60['nominal_um']:.0f} um: {st60['worst_min_um']:.0f} .. +{st60['worst_max_um']:.0f} um "
          f"(statistical {st60['stat_min_um']:.0f} .. {st60['stat_max_um']:.0f}). Tolerances are ASSUMED (document 10 lists them as supplier inputs). The cover never retains the capillary; retention is by the pads outside the opening.", "",
          chain([["geometry consistent with the thermal model", "G' = integral dtheta/(a_w + h/(k r)); h = delta0 + wedge", "delta0 0.3-5 um; N2 gas; k_AF 0.15", "A 0.39 K, B 0.22 K, C 0.17 K at delta0 = 2 um", "delta0 unmeasured (x0.4-x1.2 over 0.3-5 um)", "legacy 55 um float: 1.05 K", "SEAT on the floor (A + pads baseline; C as upgrade)", "capillary_seating = floor; groove_depth 168.8 um (provisional)", "contact calibration (document 07)"],
                 ["no cover loading", "c = S - (2r - D) - lift ...", "tolerances ASSUMED +/-10 um (OD, depth, S), 5 um flatness", f"{st60['worst_min_um']:.0f}..{st60['worst_max_um']:.0f} um at nominal 60", "tolerances unconfirmed", "5 um nominal: -43 um", "nominal clearance 60 um; cover seat / shim adjustable", "cover_gap 0.055 mm", "feeler / interferometric clearance check per cartridge"],
                 ["retention without damage", "Hertz p0 = 2F'/(pi b)", "E_AF 1 GPa ASSUMED", "6 MPa at 20 N/m, b 2 um", "E_AF, mu", "bending 1 MPa for a 100 um post error", "two pads outside the opening", "pad geometry (not yet in CAD)", "pad force gauge; coating inspection after 10 cycles"]]), "",
          "## 4. Modular cartridge study", "",
          "Concept: a **common docking interface** (3 kinematic adjusters, PEEK end carriers, rail footprint, TEC clamp bridge, PT100 positions, lid / opening) and a **cartridge-specific part set** (tube seat / groove, ferrules and fittings, cover seat shim, retention pads, calibration constants).", "",
          table(["capillary change", "mechanically interchangeable?", "what must change", "calibration"],
                [["same OD (363 um coated), different ID", "groove and fittings: possibly (OD-based); NOT verified for other Molex IDs", "wall resistance (a_w) changes the offset: ID 50 / 100 / 200 um at A: " + ", ".join(f"{d:.0f} um {np.mean(S.offset_samples(S.Candidate(d, 27.0, 'A', '10x'), n=120)):.2f} K" for d in (50.0, 100.0, 200.0)), "per cartridge"],
                 ["different OD", "NO", "groove, ferrules, cover seat, possibly carriers", "full re-qualification"]]), "",
          table(["quantity", "estimate", "class"],
                [["changeover steps: vent / depressurise, lid off, fittings off, cartridge out, new cartridge in, fittings on, leak check, lid on, refocus", "~30-45 min (PROPOSED target <= 30 min)", "ASSUMED"],
                 ["alignment repeatability: kinematic seat", "+/-1-3 um (ball-vee, ASSUMED); groove lateral play +/-50-60 um (A) or ~5 um (B, C)", "ASSUMED / MODELLED"],
                 ["thermal-contact repeatability", f"offset changes by ~{float(np.std(S.offset_samples(S.BASELINE))):.2f} K (1 sigma) between re-seatings (delta0 lognormal): exceeds the 0.05 K target", "MODELLED: forces per-cartridge calibration"],
                 ["replacement risk", "capillary breakage at fittings; coating damage at pads; ferrule re-use", "qualitative"]]), "",
          "Different capillary diameters are not assumed interchangeable: each needs its own interface review.", ""]
    return "\n".join(L)


MIXERS = [
    ("IDEX P-775 MicroTee (PEEK, 5/16-24 coned, MicroTight sleeves)", 150.0, 0.029, 4000 * pi.PSI_BAR, "https://datasheets.globalspec.com/ds/idex/p-775/43e76924-7732-45f1-a704-3ef03d38f0dc", "0.150 mm through-hole, 29 nL, 4,000 psi; sleeves for 0.025 in tubing (not 360 um fused silica)"),
    ("IDEX UH-750 VHP MicroTee for 360 um OD tubing", 250.0, 0.084, 15000 * pi.PSI_BAR, "https://www.idex-hs.com/store/products/fluidics/fluidic_connections/connectors/highpressure_multiport_connectors/high_pressure_unions", "0.250 mm bore, 84 nL, 15,000 psi (as listed by distributors; confirm with IDEX)"),
    ("IDEX UH-752 VHP MicroCross for 360 um OD tubing", 250.0, 0.101, 15000 * pi.PSI_BAR, "https://www.idex-hs.com/store/products/fluidics/fluidic_connections/connectors/highpressure_multiport_connectors/high_pressure_unions", "0.250 mm bore, 101 nL, 15,000 psi; two inlets + two outlets"),
]


def doc06(ctx):
    base = S.Candidate(100.0, 27.0, "A", "10x")
    v_reactor = S.volume_m3(base) * 1e9                     # nL... in uL*1e3
    L = header("MH-100 - two-phase mixing and operating-mode design", "The mixer geometry is unresolved; where prediction is unreliable a measurement-based selection method is defined instead of an assumed regime.")
    L += ["## 1. Commercial high-pressure micro-mixing components found (documented, NOT selected)", "",
          table(["component", "bore [um]", "swept volume [nL]", "rating [bar]", "source", "note"], [[m[0], f(m[1], 0), f(m[2] * 1e3, 0), f(m[3], 0), m[4], m[5]] for m in MIXERS]), "",
          "No catalogue 360 um tee with a 100-150 um bore was found. The 250 um bore of the 360 um-tube tees is 2.5x the capillary bore: the two phases would first meet in a larger channel and the junction volume (84-101 nL) "
          f"is {84/ (v_reactor*1e3) * 100:.0f}-{101/(v_reactor*1e3)*100:.0f} % of the {v_reactor:.3f} uL cooled-zone volume (ID 100, 27 mm). Dead volume upstream of the cooled zone is part of the residence time and must be counted.", "",
          "## 2. Flow quantities at the junction (MODELLED)", ""]
    rows = []
    fp = S.fluid_props()
    for name, d_um, v_nl, rating, _s, _n in MIXERS:
        d = d_um * 1e-6
        a = np.pi * d**2 / 4
        for q in (0.4, 5.0, 50.0):
            qm3 = q / 6e10
            u = qm3 / a
            ca = fp["mu_l"] * u / 0.0675
            rows.append([name.split(" (")[0].split(" for")[0], f(q, 1), f(u * 1e3, 2), f(ca, 2), f(v_nl * 60.0 / q, 2), f(8 * fp["mu_l"] * u * 2e-3 / (d / 2) ** 2 / 100.0, 3)])
    L += [table(["mixer", "Q_tot [uL/min]", "u in the bore [mm/s]", "Ca", "junction residence [s]", "bore dP over 2 mm [mbar]"], rows), "",
          "Bore pressure loss is negligible; the residence in the junction ranges from 0.01 s to ~13 s (at 0.4 uL/min) and is a significant fraction of the 60 s reactor residence at the low-flow end.", "",
          "## 3. What cannot be predicted: bubble generation", "",
          "The squeezing scaling L_b/d = 1 + Qg/Ql (Garstecki et al. 2006, rectangular channels) is the only literature relation used; it is not validated for a circular tee, a 250 um junction feeding a 100 um capillary, or methane-water at 50 bar. "
          "The bubble length, frequency and stability are therefore **measured, not assumed**, with the following selection method:", "",
          "1. Candidate junctions: (i) tee with the reactor capillary butted into the through-hole, (ii) cross (gas / liquid opposed), (iii) coaxial capillary-in-capillary injection, (iv) custom bore matched to the ID (needs a drilling / machining source; unavailable commercially in the search).",
          "2. Bench test **without hydrate** (above T_eq or at room temperature, nitrogen or methane at the working pressure): grid of at least 5 x 5 (Q_g, Q_l) points covering Ca 1e-5-1e-3; record bubble length, slug length, frequency and the coefficient of variation from >= 100 bubbles per point (video, calibrated).",
          "3. Accept a mixer only if: Taylor flow (no churn / annular) over the planned Q range; bubble-length CV <= 5 % at the nominal point; L_b and L_s adjustable by Q_g/Q_l within +/-20 % of the scaling; pressure drop within the transducer range; no hysteresis between up- and down-ramps.",
          "4. Record the accepted bubble-length map as the cartridge's calibration constants; the designed mixer dimensions follow the measured map, not the reverse.", "",
          "## 4. Operating modes", "",
          table(["", "A continuous-flow hydrodynamics", "B controlled nucleation and growth", "C stationary / controlled-flow phase transition and dissociation"],
                [["purpose", "regime, holdup, bubble statistics, film / mass transfer, dP", "induction time, front velocity, morphology, Raman confirmation", "T_eq, dissociation, calibration references, Raman of the stationary phase"],
                 ["fluid state", "above T_eq (no hydrate) or room temperature", "subcooled 1-5 K; flowing", "stopped or slow flow; heating / cooling ramps"],
                 ["valves / pressure control", "pumps + back-pressure regulator; no isolation", "pumps + regulator; pump pressure limit, over-pressure trip, relief (UNDESIGNED)", "needs isolation valves => trapped-liquid and trapped-gas hazards (S2, S3): NOT QUALIFIED"],
                 ["thermal protocol", "rail at setpoint above T_eq; pre-cool not required", "pre-cool inlet to the rail temperature (L_th = 71 mm at 80 uL/min); step to subcooling; hold", "slow ramp (<= 0.1 K/min) through T_eq; position-resolved"],
                 ["imaging", "high-speed (>= 500 fps; kfps at high u), bright-field", "50-100 fps video + periodic Raman; wide-field of the whole cooled length", "video + Raman at fixed positions"],
                 ["logging", "P_up, P_down, dP, Q_g, Q_l, T_rail x3, video clock", "as A + TEC V / I, Raman timestamps", "as B"],
                 ["safety status", "pressure boundary review required", "requires PB-01..PB-08", "NOT to be run until PB-03..PB-06 are met"]]), "",
          "Simultaneous Raman and video acquisition is **not assumed**: the shared optical path, camera / relay and software synchronisation (LabSpec 6 vs camera software) are unverified; the first experiments should interleave them.", ""]
    return "\n".join(L)


def doc07(ctx):
    from . import interface_review as ir, tec_curve_report as tr
    base = S.Candidate(100.0, 27.0, "A", "10x")
    p = S.params_for(base)
    gm = at.gain_models(p)
    L = header("MH-100 - thermal model and TEC configuration justification", "It reconciles the external-gain models, solves the axial and transient problem and derives the TEC and hot-side requirements from the manufacturer curves.")
    L += ["## 1. Reconciliation of the external heat-gain models", "",
          "The four models differ in which physical surfaces they describe (document 04, section 2). Only the stack path exists for the cooled section. Offsets by model, strategy and delta0 = 2 um (hydrate heat 0.078 W/m upper bound):", ""]
    rows = []
    for strat, nm in (("flat", "A flat"), ("vee", "B V"), ("round", "C round")):
        rt = at.r_total(p, strat, 2e-6)
        rows.append([nm, f(rt, 3)] + [f((gm[k]["q"] + 3.89e-3 / 0.05) * rt, 3) for k in ("c_stack_cover_gap", "c_stack_cover_touching", "a_exposed_halfcylinder_h10", "b_free_cylinder_churchill_chu")])
    L += [table(["support", "R' total [K.m/W]", "offset, stack (60 um gap) [K]", "stack (touching) [K]", "(a) h = 10 [K] (not physical here)", "(b) free cylinder [K] (not physical here)"], rows), "",
          "The previous 2.19 K / 0.36 K values used (a); the assembled geometry gives ~0.26 K (A) with the same contact model: the **offset is dominated by the contact geometry and the unmeasured delta0, and the external-gain model matters at the 0.1 K level**.", "",
          "## 2. Steady axial fluid temperature and thermal entrance", ""]
    q_ext = gm["c_stack_cover_gap"]["q"]
    ent = []
    for q in (0.4, 5.0, 20.0, 80.0):
        ent.append([f(q, 1), f(at.fluid_profile(p, q, 295.15, 278.15, q_ext, 0.0778)[2]["L_th_mm"], 3), f(at.entrance_length_to_tolerance_mm(p, q, 17.0, 0.05, offset_k=0.26), 2)])
    L += [table(["Q_tot [uL/min]", "L_th [mm]", "length to settle a 17 K inlet excess to 0.05 K [mm]"], ent), "",
          f"The fin length of the silica tube is {at.fin_length_mm(p, at.r_total(p)):.2f} mm, so axial conduction is negligible and the profile is advection-controlled. The settle length is 0.35 mm at 0.4 uL/min, 4.4 mm at 5, 18 mm at 20 and 71 mm at 80 uL/min (table): it **exceeds the 27 mm observed length at Chen-range flows above ~30 uL/min** unless the inlet fluid is pre-cooled (inlet line on the cold stack).", "",
          "## 3. Transient behaviour", "",
          f"Fluid time constant tau_f = {at.fluid_time_constant_s(p):.3f} s (negligible); the transient is the rail / cold mass (C = 20 J/K ASSUMED). CP50141 x 3 at I_max pulls the rail from 22 C to the 5 C setpoint in about "
          f"{at.cooldown_s('CP50141', 3, 278.15, 0.56):.0f} s (MODELLED; ignores control limits, hot-side warm-up and the cartridge mass). Crystallisation heat at the all-methane-converts bound is {at.hydrate_heat_w_per_m(S.hydro(base, 60.0)['n_ch4_umol_s'], 1.0, 0.027):.3f} W/m ({(at.hydrate_heat_w_per_m(S.hydro(base, 60.0)['n_ch4_umol_s'], 1.0, 0.027) * at.r_total(p)):.2f} K local rise, upper bound).", "",
          "## 4. TEC and hot-side configuration derived from the verified load and the curves", ""]
    cases = tr.cases()
    op_rows, q_case, case_c = ir.tec_operating(cases)
    lay = tm.layout(3)
    pre = tm.preload("CP50141", p.rail_width)
    ch = tm.coldplate_channel(2.5)
    L += [f"* **Number and placement.** The visible axial span criterion (<= 0.05 K) is met by 3 modules (46.2 mm span, centres {', '.join(f(x, 1) for x in lay['x_centres_mm'])} mm) and not by 1-2; four do not fit a 60 mm rail with body tolerance. For the proposed 27 mm cooled / observed length the rail is ~46 mm (module row + margin).",
          f"* **Cold-side load.** {q_case:.2f} W at the coldest case C ({case_c['case']}), from the Phase 6/7 budget (MODELLED, T2).",
          f"* **Drive current and power** from the extracted manufacturer curves (CP50141 x 3, thermal parallel / electrical series):", "",
          table(["plate R [K/W]", "coolant [C]", "I [A]", "I/Imax", "P_el [W]", "Q_hot [W]", "T_hot [C]", "capacity ratio"], [[f(o["R_plate_K_W"], 2), f(o["coolant_C"], 0), f(o.get("I_A"), 3), f(o.get("I_over_Imax"), 3), f(o.get("P_el_W"), 3), f(o.get("Qh_W"), 3), f(o.get("Th_C"), 2), f(o.get("capacity_ratio"), 1)] for o in op_rows]), "",
          f"* **Thermal interface and preload.** {pre['F_hot_N']:.0f} N per module (datasheet 1 MPa, to be confirmed with Same Sky); cold footprint 12 x 15 mm; the load must close through the rail thickness (end-reacted path bows the rail {tm.rail_bow_um(3, 225.0):.0f} um).",
          f"* **Hot side.** 2.5 W heat rejection needs ~{ch['flow_ml_min']:.0f} mL/min for a 1 K coolant rise; a 2 mm serpentine gives ~{ch['R_wall_coolant_K_W']:.2f} K/W wall-to-coolant (not the 0.1 K/W assumed earlier); the extracted curves keep a large capacity margin at that value. Coolant fittings outside the sealed volume.", "",
          "No TEC is selected: the shortlist remains CP50141 / CP35147 / CP20151.", "",
          "## 5. Experimental calibration protocol (the model is made testable)", "",
          table(["step", "action", "what it determines", "what it does NOT prove"],
                [["1", "ice-melting plateau in static water-filled capillary at known p (IAPWS melting line %.2f C at 50 bar)" % at.ice_melting_point_c(50.0), "T_fluid - T_rail at one position / condition", "isothermality of the flowing capillary; behaviour at other flows"],
                 ["2", "hydrate dissociation on a slow rail ramp (<= 0.1 K/min) at 3 pressures, last-crystal temperature vs measured / model T_eq", "local offset at the dissociation site; T_eq in situ (removes the 0.18 K model term)", "axial uniformity; kinetics and latent-heat lag remain"],
                 ["3", "position-resolved dissociation / melting fronts along the length", "axial pattern of the offset relative to a reference", "absolute offset without steps 1-2"],
                 ["4", "repeat 1-3 after each cartridge re-seat; record the per-cartridge offset and its spread", "re-seating repeatability (target <= 0.05 K)", "-"],
                 ["5", "flow dependence: repeat 1 and 3 at two flows (entrance effects)", "pre-cooling need, L_th", "-"],
                 ["6", "independent probe in a dummy cartridge (micro-thermocouple / fibre sensor), if feasible", "cross-check of the model offset", "probe intrusion changes the path (ASSUMED technique)"]]), "",
          "The predicted offset is **not** a correction until steps 1-3 are measured. Phase-transition observations alone are never used as proof that the entire flowing capillary is isothermal.", ""]
    return "\n".join(L)


def doc08(ctx):
    L = header("MH-100 - pressure-boundary and blockage-safety requirements review", "It extends `docs/rev_a_interface_review.md`. It is a requirements review, not a safety approval or a qualification.")
    L += ["## 1. Pressure-bearing components and documented ratings (SOURCED, with caveats)", "",
          table(["element", "option", "documented rating [bar]", "source", "limitation"], [[o[0], o[1], f(o[2], 0) if o[2] else "none obtained", o[3], o[4]] for o in pi.OPTIONS]), "",
          "## 2. Scenarios (bounds; ASSUMED inputs named)", "", table(["id", "scenario", "bound", "inputs", "requirement it creates"], [[r["id"], r["scenario"], r["bound"], r["inputs"], r["requirement"]] for r in pb.scenarios(P10)]), "",
          "## 3. Requirements", "", table(["id", "requirement", "status"], [list(r) for r in pb.QUALIFICATION_REQUIREMENTS]), "",
          "Individual fitting ratings and elastic stress calculations (hoop stress 12 MPa at 100 bar for ID 100) do **not** establish the pressure rating of the assembled methane boundary: the capillary rating, the ferrule-to-coated-capillary seal, the joints and the failure modes above must be qualified together and approved by the institution before any pressurised operation. "
          "Stopped-flow operation (mode C) is not represented as safe.", ""]
    return "\n".join(L)
