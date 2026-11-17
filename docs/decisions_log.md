# MH-100 Rev A — Engineering Decisions Log

Decisions given by the project owner on 2026-11-09. Concept-level modelling continues; manufacturer-dependent interfaces stay **NON-FABRICATION-READY** until the open items below close. All dimensions remain editable parameters (`src/mh100/cad/parameters.py`, `EnclosureAssumptions`).

| # | Decision | Where implemented | Status |
|---|---|---|---|
| 1 | **Dry contact** between the TSU100375 capillary and the precision-machined groove; no paste or pad in Rev A. Thermal contact conductance treated as uncertain; sensitivity evaluated | `thermal_network.py`, `phase4b_report.py` §5 (Monte Carlo: arc 20–120°, gas film 10–100 µm) | Adopted. Contact conductance unmeasured; groove tolerances NOT finalized |
| 2 | **6 mm closed-cell AF/ArmaFlex**, k = 0.036 W/m·K, on appropriate non-optical external cold surfaces | CAD `insulation_thickness = 6.0` (lateral block y = 42 mm); `K_ARMAFLEX`; `EnclosureAssumptions.insulation_t` follows the CAD parameter | Adopted. Grade, installation geometry, service temperature and vapour-barrier detail to verify. **Cannot be applied to the optical frame top**: stack budget has only 0.06 mm spare with the conservative WD 3.76 mm |
| 3 | **Sealed optical enclosure with dry-N₂ purge**; design case **0.2 sL/min**; maintenance flows 0–0.2 sL/min; **no fixed h**: natural convection and purge-driven convection modelled separately | `enclosure_thermal.py` (Churchill–Chu natural, laminar flat-plate forced, mixed h; purge sensible load; humidity/dew point) | Adopted. Seals and notch seal not designed; leak rate unknown |
| 4 | TSU100375: published OD **363 ± 10 µm**, coating **15 µm** nominal per side. **Finished-OD interpretation unresolved**; do not finalize groove tolerances or fitting dimensions | CAD builds scenarios A and B; features sized from the larger-OD bound and flagged provisional | **Open**: Molex clarification. New product page (part 1068150140) title says "OD 375 µm", table says 363 ± 10. Its net weight (0.198, basis unstated) matches scenario A (0.20–0.21 g/m) better than B (0.24–0.25 g/m) if per metre. **Weak evidence; not a confirmation** |
| 5 | Molex lists **100 kpsi minimum proof test** (100 %, strength). It is not an internal-pressure rating. **Minimum bend radius and pressure-rated connector requirements unresolved** | `phase4b_report.py` §6 (informational only) | **Open**: manufacturer |
| 6 | Olympus LCPLN50XIR specifications used; **camera model and relay optics unknown**: recorded FOV and pixel resolution unresolved | `optics.py`, CAD cone/barrel checks | **Open**: camera, relay |

## Non-fabrication-ready interfaces (flagged in the model and tests)
Groove width/depth and tolerances · fitting bores and ferrule/seal · T-junction/pressure-tap unions · capillary-to-fitting seal · enclosure notch seal and gasket · end-bracket fasteners · TEC and heat-rejection interface · insulation grade/installation · objective nose profile and margin · pressure-rated connectors.

## Open manufacturer or supplier items
1. Molex: finished OD (coating inside or outside the 363 µm), minimum bend radius, any connector/pressure guidance, net-weight basis on the product page.
2. ArmaFlex: confirm grade, k at the operating temperature, service range and installation (adhesive, vapour barrier).
3. Evident/Olympus: front-lens profile, drawing, WD-vs-cover curve.
4. Camera and relay optics.

## Update 2026-11-10 (owner decisions)
| # | Decision | Where implemented | Status |
|---|---|---|---|
| 7 | **TSU100375 provisional CAD dimensions:** finished coated OD 0.363 mm, coating 0.015 mm per side, inferred bare silica 0.333 mm, ID 0.100 ± 0.004 mm (scenario A is the baseline; B stays only as a sensitivity). The owner read the original Polymicro TSU drawing as showing that 363 µm includes the coating | `Params(od_scenario="A")`, `od_scenarios()` | Provisional. **I could not read the drawing myself** (image-based PDF; read guard). Written Molex confirmation is still required before connectors or machining tolerances |
| 8 | **Net weight 0.198 g is not a verified mass per metre.** A geometry and density estimate gives about 0.20–0.21 g/m (scenario A) vs 0.24–0.25 g/m (B) | `geometry.mass_per_length_g_per_m` and its test, labelled weak evidence | Not hard-coded as verified; basis unconfirmed |
| 9 | **No verified minimum bend radius.** The capillary stays straight through the observation region; routing bend radius unresolved | no bend in the CAD | Open: supplier |
| 10 | **Thermally isolate the cooled assembly from the structural frame with PEEK spacers:** unfilled PEEK k ≈ 0.29 W/m·K (grade to verify), four 5×5×5 mm spacers as a parametric concept, illustrative 0.10 W at 17 K; sensitivity on area, length, number, fasteners and thermal bridges; heat leak and stiffness; cooling rail and frame as separate components with configurable supports; simplified fasteners; all parallel paths identified; load reported by mechanism | `isolation_supports.py`, `cooling_budget.py`, CAD `isolation_*` parameters, `thermal_phase4c.md` | Adopted. **Stainless fasteners bridge the isolation (4× the PEEK path).** The interpretation (base vs optical frame) needs your confirmation; the hot-side heat path is not designed |
| 12 | **Single PEEK support system isolates the cooled cartridge from BOTH the warm base and any warm optical/enclosure frame** (one support set suffices if it is the only solid link); microscope independently mounted; capillary–rail contact not insulated; cover thermal configuration compared | `structural_paths.py`, `phase4d_report`, `thermal_phase4d.md` | Adopted. Cover stays on the cooled assembly (config A); plastic fasteners recommended |
| 13 | **Objective nose from the Olympus drawing (p.15):** stepped envelope Ø25 nose face, chamfer to Ø29.5, Ø31 collar, Ø28 body, Ø20.32 neck; the Ø17.7 front feature and clear aperture are NOT used or invented | `optics.OBJ_PROFILE_RH`, `cad/imaging.objective_solid`, swept envelope check | Adopted. The 25 mm nose face limits any oblique view to ≥71° |
| 14 | **Working distance:** conservative 3.76 mm clearance reference; models for guide 4.5/4.3/4.1 mm (1100 nm), Evident/Edmund 4.50–3.76 mm, regional 5.09–4.35 mm; validate focus and clearance experimentally | `optics.WD_MODELS`, `Params.obj_wd_min = 3.76`, frame thinned 1.6 → 1.4 mm | Adopted; WD unverified |
| 15 | **Microscope hardware unknown** (camera, relay, illumination, Raman laser/spectrometer/interfaces): configurable specs, none invented; simultaneous Raman/video UNVERIFIED | `imaging/interfaces.py` | Open: labels |
| 11 | **Real-time hydrate monitoring architecture** (video + Raman + T + P + flow; OpenCV-based pipeline; two-scale imaging; no hardware purchase before the existing microscope is characterized) | `imaging/`, `cad/imaging.py`, `imaging_requirements.md` | Adopted at requirement level. Camera, relay optics, illumination and acquisition interfaces UNKNOWN |

## Phase 5 (see phase5_instrumentation_hotside.md)
- CORRECTION: Phase 4c/4d counted support conduction under the HOT block as cold load and TEC leads as a cold path. Fixed via topology T1 (as built) / T2.
- Equipment registry with provenance; 10x MPlanN = primary historical Raman/wide-field reference, 50x secondary, modelled separately.
- Source power is not sample power; sample power stays unknown.
- Hot-side strap/sink, TEC/PT100 routing, lid gasket and notch plugs added as PROVISIONAL CAD; seal not designed.

## Phase 6 (2026-11-10 owner decisions; docs/phase6_architecture.md)
- T2 (PEEK-isolated cooled rail on a kinematic cartridge) adopted as the PREFERRED Rev A architecture after a quantitative T1/T2 comparison: T2 costs +22 % cold load and ~7 um focus drop but gives ~10 um set-up repeatability vs ~120 um (ASSUMED chains). T1 remains buildable.
- Liquid-cooled hot side preferred; TEC NOT selected: matrix shows 30x30 modules are oversized, search 10-15 mm modules, curves required.
- Transmitted illumination is a requirement; no slot through the TEC/hot plate until the architecture is confirmed (O2 sapphire insert favoured over a bare slot).
- Modular lid: 10x MPlanN primary, 50x provisional insert (0.06 mm spare is not validated).
- The 35 um lid-gap limit is WITHDRAWN as a requirement; allowable gap now derived from a moisture balance (Peclet number).
- Phase 4c/4d support-conduction results and review findings 25-27, 33 marked SUPERSEDED (kept for the record).

## Phase 7 (2026-11-10; docs/phase7_fluid_temperature_tec.md)
- Phase 6 accepted provisionally and preserved; T2 kept as the provisional Rev A architecture, tolerance-chain benefit labelled a PREDICTION.
- The 2.2 K offset traced to an assumed uniform 50 um film; wedge model gives 0.34 +/- 0.08 K (unmeasured); calibration in situ recommended. T_fluid = T_rail + offset is reported with an uncertainty budget (k=2: +/-0.50 to +/-0.63 K on subcooling).
- TEC: single 15x15 mm-class candidates (Same Sky CP50141/CP35147/CP20151) shortlisted from manufacturer pages; NOT selected; curves not digitised. Hot side: only the Koolance PLT-UN40F datasheet found (0.044 K/W at 5 L/min).
- Sapphire-supported transmitted light retained (no offset penalty); 50x stays provisional; observed LabSpec 6 / TE Technology / Lavolta settings recorded as software observations.
- Generated CAD outputs now have a manifest and an archive step; 64 superseded files archived.

## Engineering-mathematics verification milestone (docs/engineering_calculations_rev_a.md)
- Consolidated, reproducible calculation report generated from the implemented modules (`python -m mh100.validation.engineering_report`): worked substitutions, classification of the evidence behind every result, sensitivity/uncertainty, comparison with Chen 2017 and Böttger 2016.
- 2.19 K offset decomposed: nitrogen film 89 %, silica 7 %, coating 4.5 %; ambient gain 56 % / hydrate heat 44 % of the load; the external-gain boundary condition (0 – 0.46 W/m between models) and the uniform-film assumption are the unresolved choices.
- `docs/calculation_validation_matrix.md` (30 equations, sources, evidence, independent checks) and `docs/cad_dimension_traceability.md` added; independent verification tests in `tests/test_engineering_verification.py` (second-path derivations; they verify implementation, not physical accuracy).
- No TEC finalised; no calculation here authorises pressurised operation.

## TEC curve milestone (docs/tec_selection_curves.md)
- Same Sky CP50141/CP35147/CP20151 performance curves extracted from the official PDFs (vector vertices, gridline-calibrated, uncertainty ≤ 0.03 K / 0.009 W / 0.007 V) into `config/tec_curves/*.csv` with source, page, method and uncertainty; cross-checked against the ratings (the CP20151 curves disagree with its table: documented, not reconciled).
- Operating points recomputed from the curves (data-driven, quadratic in current at the operating ΔT; partly extrapolated below the lowest drawn current): the rated-point screening agreed within about 10 %.
- 0.84 W was the 2 °C design load; the coldest case needs 0.93 W; the 1.5 × margin covers the assumed-input variants except stainless adjusters. Needs calorimetry.
- Layouts: 1–2 modules fail the 0.05 K visible-axial criterion on the 12 × 4 mm rail; 3–4 pass. Ranking by uniformity/control/mounting: 4 × CP50141, 4 × CP35147, 3 × CP50141 (a power-weighted ranking puts CP20151 first, so power does not decide). **No TEC selected.**
- New design driver: 1 MPa assembly compression = 225 N per module; the T2 load path must be redesigned/verified.

## Molex confirmation (2026-11-15)
- Molex (written reply to the owner): the 363 ± 10 µm OD **includes** the Teflon AF coating; glass target OD 333 µm; recommended minimum bend radius 42.1 mm (40 kpsi) to maximise lifetime; the 100 kpsi proof test is an industry flaw screen.
- Scenario A becomes supplier-confirmed (A10, unresolved #1 closed, #2 partly closed). No CAD dimension changes: groove/bores were already sized from 363 + 10 µm.
- Independent check: σ_b = E·(D_silica/2)/R = 73 GPa × 166.5 µm / 42.1 mm = 289 MPa = 41.9 kpsi, consistent with Molex's 40 kpsi (within the textbook-E uncertainty).
- The bend radius unblocks routing and `capillary_total_length` derivation (physics 09/10 rows marked "not derivable until the minimum bend radius is known"); not re-derived here.
- Earlier phase documents that say "OD unconfirmed" or "bend radius unknown" are historical records and are superseded by this entry.

## Incomplete-phase calculations (2026-11-15, review branch)
- **σ sourced:** placeholder 0.07 N/m replaced by a fit to Yasuda et al. 2016 (0.0667 N/m at 50 bar, 5 °C); Ca, We, Bo and film thickness move by 4–5 %.
- **Bretherton cap term corrected:** the code used 7.16 (3Ca)^(2/3) σ/r; Bretherton 1961 gives 3.58 (3Ca)^(2/3) σ/r (= 7.16 σ/D). Two-phase ΔP at the design point falls from ~7 to ~3 mbar; the conclusion (differential transducer required, ±1 bar transducer useless) is unchanged and stronger.
- **Feed sensible load (R1) corrected:** computed from room temperature (7.3×10⁻⁵ W/K × ΔT; 1.24 mW at a 5 °C rail) instead of a 1–5 K pre-cool constant. TEC case loads change by ≤ 0.01 W (case A 0.71 → 0.72 W, B 0.92 → 0.93 W); no TEC conclusion changes.
- **Routing derived** (`capillary_routing.md`): coaxial layout kept; design bends ≥ 84 mm (2 R_min); release one end fitting before lifting the cartridge (δ_max 9.1 mm at R_min over the 48 mm span); L_min ≈ 164 mm, 200 mm retained; outlet cold tail becomes a plugging risk above ~5 µL/min.
- Hand-written phase documents (Phase 4–7) are historical; their cold-load figures predate the +0.9 mW sensible correction (< 0.3 %).

## Gap closure (2026-11-16, review branch)
- Six calculation modules added with docs and tests: `stopped_flow`, `induction_statistics`, `safety_release`, `solubility`, `startup`, `detection` (`python -m mh100.validation.gap_report`).
- Findings that change the fluidic design (not the CAD): the gas feed must be pressure-controlled with a small gas volume at pressure (#39); a bore break is a flammable-atmosphere event in seconds and needs an excess-flow element, trip and extracted vent (#40); stopped-flow must run at constant pressure (#41).
- Findings that change the experimental plan: ≈ 150 runs per condition for a ±20 % mean induction time (#42); onset detection is optical, ΔP is plug detection only (#43).
- Solubility sourced (Böttger 2016): dissolved gas converts 0.9 % of the water; Chen's 1/571 ratio reproduced to 5 %.
- **Fluidic schematic proposed** (`fluidic_schematic.md/.svg`): flow-controlled gas side with ≈ 15 µL at pressure, zero-flow BPR sets P, ISCO on water only, four trips, relief at 88 bar. Replaces the historical two-ISCO layout. Awaiting owner acceptance and vendor confirmations (A80, A81).

## TEC module identity corrected (2026-11-17, review branch)
- The owner supplied the manufacturer datasheet for the real Path A TEC: **Tark Thermal Solutions
  CP14-127-06-L1-W4.5** (MFG P/N 56760-505; 40×40×3.81 mm active area, Imax 6.0 A, Vmax 13.9 V, Qcmax
  49.3 W at ΔT=0/Thot=27°C, module resistance 2.17 Ω, weight 21.0 g).
- This **supersedes** the TE Technology HP-127-1.4-1.5-74 (62×62 mm) identification used throughout
  `docs/tec_integration_decision.md`, `docs/tec_electrical_topology.md`, `docs/cooling_comparison.md`, and
  the CAD (`parameters.py`'s `tec_single_size`), which traced back to the Chen et al. 2017 source paper
  rather than a datasheet for the module actually in hand. "HP127_single" remains the internal code
  identifier (config tags, test names) but no longer describes that superseded part.
- The real module is NARROWER than the previously-assumed footprint (40 mm vs 62 mm), so it fits the V0
  print package's feedthrough geometry at the SAME default rail length as the array configs -- the
  rail-lengthening workaround this repo had added specifically for the wrong, wider assumed footprint has
  been removed as unnecessary.
- Electrically compatible with the already-identified TE Technology TC-720 controller (6.0 A / 13.9 V vs
  its 20 A / ≤36 V capacity) -- confirmed, not just assumed, now that both the module and the controller's
  protocol (see the TC-720 protocol entry below) are resolved.
- Mechanically: the real module (40 mm wide) is still far wider than the drawn rail (12 mm) -- the
  thermal-interposer design remains the single biggest open item for Path A, now with real numbers
  instead of an estimate.
- `docs/phase7_fluid_temperature_tec.md` and `docs/engineering_calculations_rev_a.md` had already
  incorporated this real datasheet into the thermal-capacity analysis (model error +4% vs rating) before
  this correction propagated to the CAD defaults and the decision/topology/comparison docs -- this entry
  closes that propagation gap.

## TC-720 communication protocol resolved (2026-11-17, review branch)
- This repo had marked the TE Technology TC-720 controller's protocol "Modbus RTU vs proprietary --
  UNKNOWN". It is neither: the manufacturer's own Instruction Manual (Appendix B, drawing #5252) publishes
  a complete ASCII hex/checksum packet protocol over a USB virtual COM port (onboard FTDI chip), 230400
  baud. Implemented in `backend/mh100_app/adapters/tc720_protocol.py`, verified byte-for-byte against the
  manual's own two worked examples.
- `LiveTETemperatureController` (`backend/mh100_app/adapters/live.py`) now sends real packets and parses
  real responses for `t_rail_c` / `t_rail_setpoint_c`; `tec_current_a` stays unmapped (no verified
  current-in-amps command exists in the manual). Never run against the real controller.
- **Open discrepancy, not resolved by this:** Chen et al. 2017 (the paper used to identify this
  controller) describes it as "TE Technology RS485"; the manual documents USB, not RS-485
  (`docs/unresolved_dependencies.md` item 24).

## Controller identification revised to two real candidates (2026-11-17, same day, review branch)
- The TC-720 identification above left two loose ends it did not resolve: the source paper's own "RS485"
  wording, and this repo's prior "observed address 99" note, which does not fit anywhere in the TC-720's
  packet structure (no address field -- it's a direct point-to-point USB link).
- Both loose ends turned out to point the same way. TE Technology's **TC-24-25 family** (TC-24-10,
  TC-24-25, TC-36-25-RS485, etc.) is genuinely RS-485, and its own Operation Manual Appendix C documents
  "99" as a **specific, named jumper-set (JP1-4/JP1-1) address** used "to set-up a newly added controller
  to the serial link" -- exactly the kind of multi-drop addressing an RS-485 chain needs and that a USB
  point-to-point link has no reason to have. This is a concrete, falsifiable match the TC-720 cannot
  offer, not a vague resemblance.
- MP-2444 (the thermistor the source paper names, and the basis for the original TC-720 identification) is
  confirmed, via that family's own thermistor-styles pages, to ALSO be a compatible option for the
  TC-24-10/TC-48-20/TC-720 family generally -- so the thermistor pairing cannot disambiguate the two
  controller families. It does not make the TC-720 wrong; it just stops being the deciding evidence.
- **Net result: this is downgraded from "RESOLVED" to "two real, equally well-documented candidates",**
  not re-opened to "unknown". Implemented and tested both: `backend/mh100_app/adapters/te_rs485_protocol.py`
  (TC-24-25-family Appendix F, addressed packets, 9600 baud -- verified byte-for-byte against that manual's
  own worked INPUT1 example) alongside the existing `tc720_protocol.py`. `LiveTETemperatureController` now
  takes `protocol_family="tc720"|"rs485"` (default `"tc720"`, unchanged) rather than assuming one family.
- **What would settle this without a lab measurement:** reading the model number off the physical
  controller's nameplate, or noting whether its rear panel has a USB-B port (TC-720) or an RS-485
  screw-terminal/RJ11 port (TC-24-25 family) -- a one-glance physical check, flagged as exactly that
  rather than left as an open-ended "needs the lab" item.
- **Separately, the Lavolta BPS-305 current question is RESOLVED, not left open:** modelling the real
  Tark module (`src/mh100/calculations/tec_model.py`) against V1's four design-load cases gives an
  operating current of 0.40-0.85 A -- comfortably within the BPS-305's 0-5 A nominal rating (~6x margin).
  An earlier pass in this same session had wrongly compared the BPS-305's rating against the module's
  6.0 A ABSOLUTE MAXIMUM rating (the wrong number for an application that never drives the TEC near its
  max); that comparison is corrected here using the module's actual modelled operating point instead.
