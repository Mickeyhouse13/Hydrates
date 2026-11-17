"""Part D of the MH-100-V0 commissioning brief: the engineering transition plan from the printed V0
mechanical mockup to a V1 hybrid functional bench stage -- a NONPRESSURIZED, temperature-controlled
stage with real metal thermal components, a real (selected) TEC install, real sensors, real wiring, and
a real coolant loop. No methane, no pressure, no hydrate run anywhere in V1.

Ground rules (same family as Parts A/B/C):
- Every specific number here is cited from the project's own existing engineering documents
  (docs/tec_integration_decision.md, docs/tec_electrical_topology.md, docs/tec_selection_curves.md,
  docs/connector_terminal_selection.md, docs/dry_feedthrough_sealing.md, docs/humidity_dewpoint.md,
  docs/physics_design/07_thermal_tec_configuration.md) -- never recomputed or invented here. A few
  geometric figures are pulled live from `Params` where that is more honest than copying a number.
- The owner's own TEC-path decision is NOT re-opened here: `docs/tec_integration_decision.md` §2
  prioritizes Path A for "the first working bench-validation prototype" precisely because it is lower
  integration risk -- which is what V1 is. CORRECTED 2026-11-17: Path A's real TEC is the Tark Thermal
  Solutions CP14-127-06-L1-W4.5 (MFG P/N 56760-505, owner-supplied manufacturer datasheet), NOT the
  previously-assumed TE Technology HP-127-1.4-1.5-74. This plan builds V1 on Path A and carries forward,
  rather than resolves, the items the same document flags as still open for Path A: the copper interposer
  design (not designed), and -- narrowed but NOT closed 2026-11-17 -- which of two real controller
  candidates (TE Technology TC-720, USB, or a TC-24-25-family unit, RS-485) is actually installed; see
  Sec.2 below. Path B remains the documented candidate for a later compact custom stage, not V1.
- No printed part reacts the TEC assembly/compression load anywhere in this plan -- Part A/B already
  established this for the V0 mockup; V1 upgrades the reacting parts to real metal, not to a printed
  "better" mockup.
"""
from __future__ import annotations

import pathlib

from .parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[3]


def tec_geometry_live():
    """The few numbers worth pulling live from Params rather than copying from the docs."""
    p = Params()
    return {
        "rail_length_mm": p.rail_length,
        "tec_centers_x_mm": p.tec_centers_x,
        "tec_span_mm": p.tec_size[0],   # overall footprint span (module width included), matches the documented 46.2 mm figure
    }


def metal_components_rows():
    """'Specify metal thermal components' -- the V0 MACHINE-classified parts (v0_classification.py) that
    V1 upgrades from a printed clearance envelope to the real machined/purchased part. Material candidates
    are the printability report's already-stated final_stage realizations, not new numbers."""
    from . import v0_classification as C
    rows = []
    for name in ("cold_rail", "liquid_cold_plate", "cartridge_end_inlet", "cartridge_end_outlet",
                "cartridge_adjuster_1", "cartridge_adjuster_2", "cartridge_adjuster_3",
                "isolation_spacer_1", "isolation_spacer_2", "isolation_spacer_3", "isolation_spacer_4",
                "heat_rejection_block", "hot_side_strap", "external_sink_block", "warm_downstream_block",
                "external_coolant_manifold"):
        try:
            cls, why, final_stage, _mockup_ok, _mat = C.classify(name)
        except KeyError:
            continue
        if cls == C.MACHINE:
            rows.append({"part": name, "v0_was": "printed clearance envelope only", "v1_becomes": final_stage, "why": why})
    return rows


def tec_install_requirements():
    """'Actual TEC install requirements' -- Path A per the owner's decision, with its two open
    prerequisites carried forward verbatim rather than resolved."""
    return [
        {"item": "TEC path", "status": "DECIDED (owner, docs/tec_integration_decision.md Sec.2); MODULE IDENTITY CORRECTED 2026-11-17",
         "detail": "Path A: the real Tark Thermal Solutions CP14-127-06-L1-W4.5 (MFG P/N 56760-505; 40x40 mm active area, 3.81 mm thick; SOURCED from the owner-supplied manufacturer datasheet). This replaces the previously-assumed TE Technology HP-127-1.4-1.5-74 (62x62 mm, never a verified datasheet figure). Path B (3x Same Sky CP50141) remains the candidate for a later compact custom stage, not for V1."},
        {"item": "Path A dimensions / controller", "status": "DIMENSIONS RESOLVED 2026-11-17; CONTROLLER NARROWED TO TWO CANDIDATES, not resolved to one",
         "detail": "The module's real dimensions and ratings (40x40x3.81 mm; Imax 6.0 A, Vmax 13.9 V, 49.3 W Qcmax at Thot 27 C, 2.17 Ohm) are now SOURCED from the manufacturer datasheet, not estimated. The controller is one of two real candidates -- TE Technology TC-720 (USB) or a TC-24-25-family unit (RS-485) -- both now identified AND both communication protocols implemented (docs/integration_architecture.md Sec.4, backend/mh100_app/adapters/tc720_protocol.py, te_rs485_protocol.py); which one is installed is a one-glance physical check (nameplate, or USB-B vs RS-485 port), not a lab measurement. Either candidate's capacity (>=20 A TC-720; TC-24-25-family not transcribed) comfortably covers this module's 6.0 A / 13.9 V, so capacity/voltage are not a controller-compatibility constraint regardless of which candidate it is."},
        {"item": "Thermal interposer (new metal part for V1)", "status": "OPEN -- prerequisite, not designed here (Sec.3 item 2)",
         "detail": "A copper (or other) interposer must carry the Tark module's 40x40 mm footprint down to the 60x12 mm rail without competing with the groove/PT100 pockets at the same z-level, and without introducing a uniformity penalty large enough to violate the <=0.05 K axial criterion (docs/physics_design/07_thermal_tec_configuration.md Sec.4). This is the single biggest piece of new engineering V1 requires; it is NOT drawn in the V0 CAD and is not drawn here either."},
        {"item": "V0 dummy print for this module (added 2026-11-17)", "status": "AVAILABLE -- `v0_print.v0_parts(path, window_variant, objective, tec_module='single')`",
         "detail": "The real module's 40x40 mm footprint fits the feedthrough geometry at the SAME default cooled_length (50 mm) as the array configs -- no rail-lengthening workaround is needed (the previously-assumed 62x62 mm footprint did not fit at the default and had forced one; that workaround has been removed). This is a footprint-only mockup, exactly like the 3-module array dummy -- it does NOT validate the interposer above, which still does not exist in any CAD."},
        {"item": "TEC assembly/compression load", "status": "constraint, carried forward",
         "detail": "Whatever interposer/mount geometry is designed, it must react its own TEC compression load through real metal -- never through a printed part, and never through the capillary or the PEEK kinematic adjusters (the same load-path rule Part A/B established for Path B's 675 N preload applies in spirit here: an unqualified compression load belongs in qualified metal hardware, not in a V0/V1 print)."},
    ]


def sensor_rows():
    """'Temperature sensors' -- the provisional, reversible sensor-architecture decision
    (docs/tec_integration_decision.md Sec.6; docs/tec_electrical_topology.md Sec.5), carried forward."""
    return [
        {"sensor": "PT100 x3 (rail, inlet/mid/outlet)", "role": "MONITORING -- independent spatial-uniformity channel, NOT the control loop",
         "port": "IN-03", "why": "a single-point control sensor cannot itself verify the <=0.05 K axial-uniformity criterion; only a spatial array can (docs/tec_integration_decision.md Sec.6)"},
        {"sensor": "Control thermistor (MP-2444 or equivalent; compatible with either controller candidate)", "role": "CONTROL input to the existing controller",
         "port": "IN-03b (co-located with pt100_cable_mid, envelope NOT drawn)", "why": "both controller candidates (TC-720 or TC-24-25-family) control on a thermistor, not a PT100 (docs/tec_electrical_topology.md Sec.5); reusing it avoids sourcing a PT100-input replacement controller"},
        {"sensor": "Dew-point / humidity probe", "role": "MONITORING -- condensation-control acceptance criterion (see below)",
         "port": "IN-04", "why": "docs/humidity_dewpoint.md Sec.1: unpurged, the rail is below the room dew point in 30 of 36 room x case combinations -- V1 needs a measured dew point, not an assumption"},
    ]


def wiring_rows():
    """'Wiring' -- the already-selected connector hardware (docs/connector_terminal_selection.md),
    cited, not re-selected."""
    return [
        {"port": "PW-01 (TEC power)", "hardware": "Phoenix Contact MC 1,5/2-ST-3,5 header / MC 1,5/2-G-3,5 plug, 8 A/160 V, 28-16 AWG",
         "note": "Path A's actual lead gauge/current draw is still unconfirmed (tec_install_requirements above) -- re-check this connector's margin once Path A's real current is known; it was margin-checked against Path B's 5.0 A/6.3 V ceiling, not Path A's"},
        {"port": "IN-03 (PT100 x3, monitoring)", "hardware": "Phoenix Contact MC 1,5/12-ST-3,5 header / MC 1,5/12-G-3,5 plug, 8 A/160 V, 24-16 AWG",
         "note": "DAQ-side run, separate cable from IN-03b despite sharing the -Y wall exit"},
        {"port": "IN-03b (control thermistor)", "hardware": "Phoenix Contact MC 1,5/2-ST-3,5 header / MC 1,5/2-G-3,5 plug, 8 A/160 V, 28-16 AWG",
         "note": "control-sensor input for either controller candidate (TC-720 or TC-24-25-family); its physical envelope is not drawn pending a confirmed, unambiguous MP-2444 size"},
        {"port": "TH-01/TH-02 (coolant supply/return)", "hardware": "SMC KQ2E04-00 bulkhead union (4 mm push-in, M12x1), 10 bar / -5..60 C",
         "note": "shell cuts are 13 mm round, matching this fitting's mounting hole (corrected 2026-11-17; "
                 "previously 5.0 mm, sized from tube clearance only -- see docs/dry_feedthrough_sealing.md)"},
        {"port": "IN-04 (humidity probe)", "hardware": "Essentra snap-in grommet, 8 mm round",
         "note": "no shell cut exists yet (flush-mounted in the CAD); cut before fitting"},
    ]


def controller_interface_section():
    return (
        "**TE Technology TC-720 OR a TC-24-25-family unit** -- TWO real candidates, not one confirmed "
        "controller (docs/tec_integration_decision.md Sec.3 item 4; docs/tec_electrical_topology.md Sec.4; "
        "docs/integration_architecture.md Sec.4). The TC-720 was the initial identification (2026-11-16); "
        "revised the same day once this repo's own 'observed address 99' note turned out to have NO "
        "explanation in the TC-720's addressless USB protocol but an exact, named one in the TC-24-25 "
        "family's RS-485 protocol (its manual documents '99' as the jumper-set code for adding a controller "
        "to an RS-485 chain) -- matching the source paper's own 'RS485' wording too. Communication protocol "
        "for BOTH candidates, previously marked UNKNOWN (\"Modbus RTU vs proprietary\"), is now implemented "
        "and tested: the TC-720's Appendix B USB packets (backend/mh100_app/adapters/tc720_protocol.py) and "
        "the TC-24-25 family's Appendix F RS-485 packets (backend/mh100_app/adapters/te_rs485_protocol.py); "
        "LiveTETemperatureController(protocol_family=...) switches between them. **Settled by a one-glance "
        "physical check** (the unit's nameplate, or USB-B vs RS-485 port on its rear panel), not a lab "
        "measurement. Against Path A's real module (the Tark CP14-127-06-L1-W4.5, 6.0 A / 13.9 V, corrected "
        "2026-11-17), using the TC-720's own published ratings (the family this repo has numbers for):\n\n"
        "- Output up to 20 A, supply <=36 V, bidirectional (bipolar H-bridge) -- comfortably covers this "
        "module's 6.0 A / 13.9 V; capacity/voltage are not a constraint.\n"
        "- **Default mode is 337 Hz PWM (duty-cycle), not current-resolved.** The rail-temperature stability "
        "this project needs is reachable only in the TC-720's **analog-output linear mode**, driving a "
        "programmable linear supply (the existing Lavolta BPS-305, 0-30 V/0-5 A nominal). **RESOLVED "
        "2026-11-17, not a constraint:** modelling the real Tark module against V1's four design-load cases "
        "(src/mh100/calculations/tec_model.py, cross-checked against docs/phase7_fluid_temperature_tec.md's "
        "own 0.5-2.2 W electrical-power figure) gives an operating current of 0.40-0.85 A -- the module's "
        "6.0 A rating is its absolute maximum, not the actual operating point, and the BPS-305's 5 A nominal "
        "covers the real operating current with roughly 6x margin.\n"
        "- Controls on a **thermistor**, not a PT100 -- see the sensor table above.\n"
        "- **Residual that genuinely needs the lab:** the end-to-end rail stability actually achieved in "
        "linear mode with this supply and sensor. No stability number (10 mK or otherwise) is claimed until "
        "measured -- this is exactly what V1's acceptance criteria (below) exist to measure. **Residual that "
        "is a one-glance physical check, not a lab measurement:** which controller candidate is installed."
    )


def coolant_system_section():
    return (
        "**Candidate hot-side cold plate: Koolance PLT-UN40F** (40x40 mm cooling area, Ni-plated copper body, "
        "brass top, EPDM seal, G 1/4 BSPP, 0.044 K/W and 1 psi -- but only AT 5 L/min, docs/bom_candidates.md). "
        "V1's actual coolant flow is far lower (the thermal budget is sized at 10-100 mL/min, "
        "docs/phase7_fluid_temperature_tec.md Sec. on coolant rise) and **the plate's resistance at "
        "25-100 mL/min is unknown** -- unresolved_dependencies.md #22, a vendor-curve-or-measurement item, "
        "not resolved by this plan. The plate itself is also sized for Path B's thermal footprint; its fit "
        "under Path A's interposer has not been checked and is part of the interposer design item above.\n\n"
        "**Not yet selected for V1, at all:** the pump, chiller/radiator, and coolant-loop fittings "
        "(unresolved_dependencies.md #22). V1 cannot run a real cooling loop until these are chosen -- this "
        "plan does not pick them."
    )


def acceptance_criteria_rows():
    """The six named acceptance criteria from Part D, each with a real cited target where one exists, and
    an explicit 'no model exists for Path A' flag where the only cited figure is modelled for Path B."""
    return [
        {"criterion": "Rail-temperature uniformity",
         "target": "<=0.05 K visible-length axial variation (docs/physics_design/07_thermal_tec_configuration.md Sec.4 -- the criterion itself is general, chosen as 5% of a 1 K step, not tied to a specific TEC path)",
         "method": "3-point PT100 array (IN-03) along the rail at steady state; log per docs/physics_design/07_thermal_tec_configuration.md Sec. test plan item 4 (per-cartridge re-seat, target spread <=0.05 K)",
         "caveat": "the 0.0069-0.1158 K figures in docs/tec_selection_curves.md are MODELLED for Path B's 1-4 module layouts on the EXISTING rail; Path A's single large module through a yet-undesigned interposer has NO equivalent model -- V1 must measure this, not assume it inherits a Path B number"},
        {"criterion": "Cooling response",
         "target": "no pre-set number for Path A -- measure time-to-setpoint from room temperature",
         "method": "step the controller's setpoint from room temperature (~22 C) to the target rail temperature; log rail PT100 vs time",
         "caveat": "docs/physics_design/07_thermal_tec_configuration.md Sec. cites ~26 s (MODELLED) for 3x CP50141 at I_max with a 20 J/K ASSUMED cold mass -- that figure is Path B-specific and explicitly 'ignores control limits, hot-side warm-up and the cartridge mass'; it is cited here as context only, not as a Path A target"},
        {"criterion": "Sensor calibration",
         "target": "PT100 and control-thermistor readings traceable to known references",
         "method": "ice-point (0 C) and at least one elevated known-temperature reference per sensor; record as a `mh100.imaging.metadata.Calibration`-style entry (method, date, offset/slope) -- reusing the project's own calibration-record pattern rather than inventing a new one",
         "caveat": "no PT100/thermistor calibration has been performed in this repo; the controller's 'reading 9.82 C vs setpoint 10.00 C' observed gap (docs/tec_integration_decision.md Sec.2) is one sample, not a calibration"},
        {"criterion": "Thermal-contact repeatability",
         "target": "<=0.05 K spread across repeated cartridge re-seats (docs/physics_design/07_thermal_tec_configuration.md Sec. test-plan item 4)",
         "method": "remove and reinstall the cartridge (per the Part B documented procedure) N>=3 times; record the rail-to-setpoint offset after each re-seat; report the spread, not a single value",
         "caveat": "this is the SAME physical removal/reinstall procedure Part B documents for the capillary cartridge -- V1 does not invent a new one, it exercises the existing one with real sensors reading real numbers"},
        {"criterion": "Optical stability",
         "target": "no measurable defocus or image drift through a TEC cool-down/warm-up cycle",
         "method": "with the Part C optical checklist's objective-clearance and FOV checks repeated before and after a full cool-down cycle; compare focus position and FOV registration",
         "caveat": "Part C's checklist is a V0 MECHANICAL check with no TEC load; this V1 repeat is the first time the optical path is checked under an actual thermal cycle -- a V0 pass does not predict this result"},
        {"criterion": "Condensation control",
         "target": "measured enclosure dew point >=5 K below the coldest exposed surface (docs/humidity_dewpoint.md Sec.1/4, the Phase 4b criterion)",
         "method": "IN-04 dew-point probe reading vs rail PT100, under the dry-N2 purge rate actually used (not yet selected/sized for V1 -- EN-01/EN-02 fittings still need their shell cuts cut per Part B)",
         "caveat": "docs/humidity_dewpoint.md Sec.1 shows the rail is below the room dew point in 30 of 36 unpurged room x case combinations -- V1 MUST run the purge to pass this, and the purge rate's adequacy has never been measured (only modelled at <1% cold-load disturbance, docs/humidity_dewpoint.md Sec.4 item 4)"},
    ]


def v1_plan_markdown():
    geo = tec_geometry_live()
    metal_rows = metal_components_rows()
    install_rows = tec_install_requirements()
    sensors = sensor_rows()
    wiring = wiring_rows()
    accept = acceptance_criteria_rows()

    lines = [
        "# MH-100 V1 hybrid functional bench stage -- thermal/electrical commissioning plan",
        "",
        "Generated by `mh100.cad.v1_bench_plan`. Part D of the MH-100-V0 commissioning brief: the "
        "engineering transition from the printed V0 mechanical mockup (Parts A-C) to a V1 "
        "**NONPRESSURIZED**, temperature-controlled functional bench stage. No methane, no pressure, no "
        "hydrate run anywhere in V1 -- that is Part F's separate, far larger gate.",
        "",
        "## 0. What V1 changes from V0, and what it does not",
        "",
        "- **Changes:** the MACHINE-classified parts (Part A) move from a printed clearance envelope to "
        "the real metal/machined part (Sec.1). A real, selected TEC is installed with its own real "
        "mounting -- no load reacted through a printed part. Real sensors, real wiring, a real (partial) "
        "coolant loop.",
        "- **Does not change:** the capillary stays the V0 dummy rod or an unpressurized test fluid at "
        "most -- V1 is nonpressurized by definition; no real fused-silica capillary under pressure, no "
        "methane, no hydrate formation. The 6 acceptance criteria below (Sec.4) are what V1 must "
        "demonstrate before Part E (instrument integration) and Part F (pressure qualification) can even "
        "be scoped meaningfully.",
        f"- Live geometry this plan assumes (from `Params`, Path B's drawn TEC positions for reference "
        f"only -- V1 itself builds on Path A, Sec.2): rail length {geo['rail_length_mm']:.1f} mm, Path B "
        f"module centres at x = {geo['tec_centers_x_mm']} mm ({geo['tec_span_mm']:.1f} mm span).",
        "",
        "## 1. Metal thermal components (V0 MACHINE class -> V1 real part)",
        "",
        "| Part | V0 (printed) | V1 becomes | Why (from the Part A classification) |",
        "|---|---|---|---|",
    ]
    for r in metal_rows:
        lines.append(f"| {r['part']} | {r['v0_was']} | {r['v1_becomes']} | {r['why']} |")

    lines += [
        "",
        "## 2. Actual TEC install requirements",
        "",
        "| Item | Status | Detail |",
        "|---|---|---|",
    ]
    for r in install_rows:
        lines.append(f"| {r['item']} | {r['status']} | {r['detail']} |")

    lines += [
        "",
        "## 3. Temperature sensors",
        "",
        "| Sensor | Role | Port | Why |",
        "|---|---|---|---|",
    ]
    for r in sensors:
        lines.append(f"| {r['sensor']} | {r['role']} | {r['port']} | {r['why']} |")

    lines += [
        "",
        "## 4. Wiring (connector hardware already selected, docs/connector_terminal_selection.md)",
        "",
        "| Port | Hardware | Note |",
        "|---|---|---|",
    ]
    for r in wiring:
        lines.append(f"| {r['port']} | {r['hardware']} | {r['note']} |")

    lines += [
        "",
        "## 5. Controller interface",
        "",
        controller_interface_section(),
        "",
        "## 6. Coolant system",
        "",
        coolant_system_section(),
        "",
        "## 7. Acceptance criteria",
        "",
        "| Criterion | Target | Method | Caveat |",
        "|---|---|---|---|",
    ]
    for r in accept:
        lines.append(f"| {r['criterion']} | {r['target']} | {r['method']} | {r['caveat']} |")

    lines += [
        "",
        "## 8. What this plan explicitly does not authorize",
        "",
        "- No printed component reacts the TEC assembly/compression load at any point in V1 -- the "
        "interposer (Sec.2) must be real, qualified metal before any TEC is powered against it.",
        "- V1 does not use methane, water under pressure, or a real fused-silica capillary under pressure. "
        "It is a thermal/electrical/optical bench validation only.",
        "- Passing all 6 acceptance criteria in Sec.7 qualifies the BENCH STAGE, not the pressure boundary, "
        "the fluidics, or the instrument-integration matrix (Parts E/F) -- those are separate, larger gates "
        "this plan does not close.",
        "- The Path A controller-candidate check (one glance, per Sec.2) and the thermal interposer design "
        "(Sec.2) are prerequisites to START V1, not outcomes of it -- this plan does not resolve them "
        "(dimensions are already resolved).",
    ]
    return "\n".join(lines)


def write_v1_plan(out=None):
    out = pathlib.Path(out) if out else ROOT / "docs" / "MH100_V1_bench_commissioning_plan.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(v1_plan_markdown())
    return out
