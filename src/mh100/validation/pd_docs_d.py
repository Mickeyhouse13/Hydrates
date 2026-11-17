"""Documents 09 (component and supplier register), 10 (CAD design-change specification) and 00 (index / summary)."""
from __future__ import annotations

from mh100.cad.parameters import Params
from mh100.design import study as S
from .pd_common import f, header, table

P10 = Params.for_objective("10x")


def doc09(ctx):
    L = header("MH-100 - component selection and supplier documentation register", "**No component is selected, ordered or authorised for purchase.** 'Documentation obtained' lists what the repo holds or what was found in public sources.")
    rows = [
        ["capillary", "Molex TSU100375 (100 um ID, 333 um silica, 363 um coated OD provisional)", "datasheet 987651-3471 (repo)", "finished-OD tolerance, pressure rating, minimum bend radius, coating grade", "SOURCED (partial)"],
        ["capillary fittings", "IDEX MicroTight P-772 union (360 um, 5000 psi); VHP UH-436 (15,000 psi); VICI 360 um fused-silica fittings (>10,000 psi)", "distributor / catalog pages (document 08)", "sealing on a 363 um coated OD (not 360 um); ferrule re-use; leak rate", "SOURCED (caveated)"],
        ["tee / cross", "IDEX P-775 (150 um, 29 nL, 4000 psi); UH-750 (250 um, 84 nL, 15,000 psi); UH-752 cross (101 nL)", "distributor pages (document 06)", "bore matching, bubble-generation behaviour (bench test), 360 um tee with 100-150 um bore", "SOURCED (partial)"],
        ["methane / water pumps", "Teledyne ISCO 65DM (historical Chen equipment; 10,000 psi)", "AIChE listing / catalog excerpt", "installed hardware, minimum stable flow, pressure limit setting, gas-phase use", "SOURCED (historical)"],
        ["back-pressure regulator", "Equilibar ZF1SNN8 (historical; 200 bar published)", "repo equipment register", "installed model, relief role (a regulator is not a relief device)", "SOURCED (historical)"],
        ["absolute pressure transducers", "WIKA A-10 (historical; up to 207 bar, +/-0.5 %)", "repo equipment register", "installed range; resolution too coarse for dP", "SOURCED (historical)"],
        ["differential-pressure transducer", "NOT SELECTED", "none", "range 0-5 bar, resolution <= 1 mbar, response <= 0.1 s, methane / water compatibility", "-"],
        ["isolation / relief / trip", "NOT SELECTED", "none", "relief device, pump limit, over-pressure trip, vent location", "-"],
        ["TEC modules", "Same Sky CP50141 / CP35147 / CP20151 (shortlist, 15 x 15 mm)", "official datasheets rev 09/12/2024 + extracted curves", "assembly compression (1 MPa column ambiguous), shear / flatness limits", "SOURCED + MODELLED"],
        ["TEC controller / supply", "TE Technology software and a Lavolta BPS-305 seen in the lab", "observation only", "model, protocol, limits", "UNVERIFIED"],
        ["rail PT100 x3", "class A (IEC 60751)", "standard tolerance class", "part number, wiring, calibration certificate", "SOURCED class"],
        ["hot-side cold plate / chiller", "NOT SELECTED", "none", "channel design, flow, leak path", "-"],
        ["insulation", "closed-cell AF / ArmaFlex 6 mm, k 0.036 W/m.K", "user decision", "grade, installation, outgassing", "ASSUMED"],
        ["10x objective", "Olympus MPlanN 10x, NA 0.25, WD 10.6 mm", "published listing (repo)", "outline drawing, transmission at 532 nm", "SOURCED (partial)"],
        ["50x objective", "Olympus LCPLN50XIR, NA 0.65", "Evident / Edmund listings (WD conflict 3.76-5.09 mm)", "actual WD, collar behaviour at 532 nm, mechanical clearance", "SOURCED (conflicting)"],
        ["Raman instrument", "HORIBA LabRAM HR Evolution (historical reference); LabSpec 6 observed", "published reference + observation", "installed configuration, laser power at sample, Raman / video synchronisation", "UNVERIFIED current hardware"],
        ["camera / relay / illumination", "NOT IDENTIFIED", "none", "requirements in document 01 (fps, pixel, field)", "-"],
        ["data acquisition", "NOT IDENTIFIED", "none", "synchronised logging of P, dP, T, flow, video, Raman", "-"],
        ["retention pads", "NOT SELECTED (silicone / PEEK leaf concepts)", "none", "force, creep, coating compatibility", "-"],
        ["enclosure window / gasket / purge", "NOT SELECTED", "none", "polymer, seal, restrictor vent, relief", "-"],
    ]
    L += [table(["item", "candidate / status", "documentation obtained", "information still required", "evidence class"], rows), "",
          "Purchasing is blocked until the calculations in documents 01-08, the supplier interface verification (rows above) and the safety review justify it.", ""]
    return "\n".join(L)


def doc10(ctx):
    L = header("MH-100 - CAD design-change specification", "It lists every dimensional change **proposed** by the study with its mathematical basis. **No CAD dimension is changed by this milestone** (except those already in commit 518a865).")
    rows = [
        ["capillary_id", "0.100 mm", "0.100 mm (RETAIN)", "approved first-design tube (README 3.2); other IDs feasible in the sweep (doc 03 s2, s6) but need Molex data", "APPROVED", "pump minimum-flow and bubble-statistics tests", "SOURCED + MODELLED"],
        ["finished OD / groove width", "0.363 mm coated; groove 0.473 mm", "RETAIN (provisional)", "Molex finished OD pending; groove must follow strategy A / C (doc 05)", "OPEN", "Molex confirmation; contact calibration", "SOURCED (pending)"],
        ["capillary_seating", "floor (commit 518a865)", "floor (RETAIN)", "geometry consistent with the wedge model (doc 05 s1)", "DONE", "tests/test_interfaces.py", "MODELLED"],
        ["cover_gap", "0.055 mm (60 um nominal)", "0.055 mm (RETAIN)", "tolerance stack (doc 05 s3)", "DONE; tolerances ASSUMED", "clearance check per cartridge", "MODELLED"],
        ["cooled_length", "50 mm", "27 mm (PROPOSED), or keep 50 mm with a 57 mm opening", "cooled - observed <= 2.5 mm (doc 01 s2.1); flow window; power (doc 03 s3-s7)", "PROPOSED; needs review", "induction-time bias test with a seeded front; flow-window test", "MODELLED + ASSUMED (Q_min)"],
        ["rail length (rail_margin)", "60 mm (cooled + 10)", "~46-47 mm for L = 27 mm (module row 3 x 15.6 mm = 46.2 mm)", "visible axial span <= 0.05 K with 3 modules; modules cannot abut", "PROPOSED", "rail_profile + measured PT100 gradient", "MODELLED"],
        ["window_length / opening", "30 mm (27 mm vignetting-free)", "30 mm (RETAIN for L = 27 mm); 60 mm only for the extended-window variant", "vignetting-free length = opening - 2 z tan(asin NA) (doc 03 s7)", "RETAIN", "scan at both objectives", "MODELLED"],
        ["tec_size / heat_block", "60 x 30 x 3.5 mm envelope", "3 x (15 x 15 x 4) mm module row (tec_module_1/2/3), centres -15.6 / 0 / +15.6 mm", "doc 07 s4 (curves, axial span, fit)", "DRAWN 2026-11-16 (PROVISIONAL, owner direction; docs/tec_integration_decision.md) -- not fabrication-ready", "module selection review; controller compatibility", "MODELLED + SOURCED curves"],
        ["TEC load path / clamp bridge / springs", "4 x dia 4 mm spring envelopes", "rigid clamp bridge closing the load through the rail thickness; 225 N per module (1 MPa SOURCED from the Same Sky datasheet)", "rail bow 309 um if end-reacted (tec_mounting); frame cannot carry the load", "OPEN (undesigned) -- bridge envelope not yet drawn; it occupies the same rail-top z-level as the groove/PT100/optical-window features, so clearance must be worked out before any geometry is committed", "bridge deflection and preload measurement", "MODELLED"],
        ["retention pads", "none", "two pads outside the opening, ~20 N/m (0.4 N total)", "conformity length, Hertz stress (doc 05)", "PROPOSED (new feature)", "force gauge, coating inspection", "MODELLED + ASSUMED"],
        ["cold plate", "envelope", "channel design for >= 36 mL/min at 1 K rise, R_plate <= ~0.8 K/W", "doc 07 s4", "OPEN", "leak and thermal-resistance test", "MODELLED"],
        ["mixing tee", "10 mm cube envelope", "UNDEFINED until the bench selection (doc 06 s3); candidate bores 150 / 250 um", "bubble generation not predictable", "OPEN", "bench bubble-map test", "SOURCED (catalog) + not predicted"],
        ["pressure relief / vent / pump limit", "none", "required interfaces (doc 08)", "PB-01..PB-08", "BLOCKER", "safety review", "-"],
        ["capillary_total_length", "200 mm", "200 mm (RETAIN provisional)", "not derivable until the minimum bend radius and fitting layout are known", "OPEN", "routing mock-up", "-"],
        ["base 120 x 70 x 8, shell, insulation", "as Rev A", "RETAIN until the rail length changes", "no physics driver identified", "RETAIN", "-", "-"],
    ]
    L += [table(["parameter", "current", "proposed", "mathematical basis", "status", "validation test", "evidence"], rows), "",
          "After review the parametric CAD is updated only for items marked PROPOSED and approved; the complete assembly and drawings are then regenerated. Pressure-system drawings are not issued until document 08 is closed.", ""]
    return "\n".join(L)


def doc00(ctx):
    base = S.evaluate(S.Candidate(100.0, 50.0, "A", "10x"))
    L = header("MH-100 - physics-driven design: index and summary", "")
    L += ["## Documents", "",
          table(["#", "document", "content"], [["01", "[requirements matrix](01_requirements_matrix.md)", "measurements, ranges, resolution, accuracy, method, calibration; approved / literature / proposed"],
                                              ["02", "[governing equations and boundary conditions](02_governing_equations_boundary_conditions.md)", "equations, BCs, unknowns, property status"],
                                              ["03", "[geometry optimisation and sensitivity](03_geometry_optimization_sensitivity.md)", "scaling, sweeps, hard constraints, Pareto, robustness, parameter justification"],
                                              ["04", "[multiphysics interaction and uncertainty](04_multiphysics_interaction_uncertainty.md)", "coupling matrix, heat-gain reconciliation, T and subcooling budgets"],
                                              ["05", "[contact / support / cover / modular cartridge](05_capillary_contact_support_cover_modular_cartridge.md)", "support geometries, clearance stack, cartridge modularity"],
                                              ["06", "[two-phase mixing and operating modes](06_two_phase_mixing_operating_modes.md)", "commercial mixers, measurement-based selection, modes A / B / C"],
                                              ["07", "[thermal model and TEC configuration](07_thermal_tec_configuration.md)", "steady / transient model, TEC and hot side from the curves, calibration protocol"],
                                              ["08", "[pressure-boundary and blockage-safety requirements](08_pressure_boundary_blockage_safety.md)", "ratings, scenarios, qualification requirements"],
                                              ["09", "[component and supplier register](09_component_supplier_register.md)", "status of every item; nothing purchased"],
                                              ["10", "[CAD design-change specification](10_cad_design_change_specification.md)", "every proposed dimensional change and its basis"]]), "",
          "## What the physics says (summary)", "",
          f"1. **The Rev A observation arrangement cannot measure induction times without bias**: 23 mm of the 50 mm cooled length is not observed ({', '.join(S.hard_constraints(base)) or 'ok'}). Cooled length should equal the observable length (~27 mm) or the opening must be extended.",
          "2. **ID 100 um (approved tube) is feasible**, but its flow window is only 1.0-1.3 decades and depends on a pump minimum flow that is **unverified**; at 1 uL/min no candidate in the grid is feasible.",
          "3. **Fluid-temperature target 0.1 K is not achievable by design alone**: the modelled 1-sigma is 0.16 K and the subcooling 0.26 K at 50 bar (equilibrium model RMS 0.18 K): in-situ calibration of the offset and of T_eq is required.",
          "4. **External gain**: only the stack path exists in the cooled section; q' = 0.04 W/m (2.5x below the 10 W/m2K model), so the offset is ~0.26 K (flat floor) and is dominated by the unmeasured contact gap.",
          "5. **Thermal entrance** is negligible at <= 5 uL/min but exceeds the cooled length at Chen-range flows: pre-cool the inlet.",
          f"6. **Pressure signal** at the design point (ID 100, 27 mm, tau 60 s) is ~{S.hydro(S.Candidate(100.0, 27.0), 60.0)['dP_total_mbar']:.0f} mbar (bubble caps dominate), far below the +/-1 bar of the historical transducer: a differential transducer is a requirement.",
          "7. **The film (0.05-0.2 um) is not optically resolvable** below Ca ~ 5e-3; it is validated only by slip velocity or high-Ca runs.",
          "8. **Mixer**: no catalogue 360 um tee with a 100-150 um bore; the 250 um tees add 40-48 % dead volume; selection by bench measurement.",
          "9. **Pressure boundary**: ratings of fittings do not qualify the boundary; locked-liquid warming gives +41 bar for 5 -> 20 C; pump range exceeds the fittings; stopped-flow mode is not qualified.", "",
          "## Robust versus assumption-sensitive", "",
          table(["conclusion", "robust?", "driven by"], [["cooled length must equal the observed length", "robust (hard constraint from the published front-speed range)", "SOURCED range, 10 % bias criterion (PROPOSED)"],
                                                         ["ID 100 um feasible", "sensitive to the pump minimum flow", "ASSUMED Q_min"],
                                                         ["support strategy ranking (A / B / C)", "assumption-sensitive", "delta0 distribution (ASSUMED), judgement scores"],
                                                         ["calibration needed for the 0.1 K target", "robust", "MODELLED budget; PT100 + equilibrium-model terms are SOURCED"],
                                                         ["external gain from the stack path only", "robust (geometry)", "outside coefficient ASSUMED (affects 0.04 vs 0.06 W/m)"]]), "",
          "## Remaining blockers", "",
          "Molex finished OD, pressure rating and bend radius; pump minimum flow and pressure-limit capability; camera / relay identification; mixer bench selection; differential transducer, relief, vent and isolation design; Same Sky compression confirmation; "
          "contact / offset calibration; institutional safety approval. Nothing is purchased and no fabrication or pressure-system drawing is issued.", ""]
    return "\n".join(L)
