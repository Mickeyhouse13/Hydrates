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

## Independent repository audit response (2026-11-17, review branch)
An independent audit of commit `36ba1910` (this branch, predating this session's own `113b1ce`/`f571422`)
raised ~20 findings across mechanical, safety, CAD, scientific-model, software-integration and
test-trustworthiness categories. Each was checked against the CURRENT code (several had already been
superseded by this session's own earlier commits) and triaged into genuinely fixable code/doc defects
(fixed, below) vs. physical/institutional-process blockers that stay honestly open (not fabricated away,
per standing instruction). Full test suites re-run after every fix; both at 0 regressions.

**Fixed:**
- **V0 STL export safety classification.** Added `v0_classification.print_category()` (PRINT_ONLY /
  REFERENCE_ONLY / BLOCKED_DO_NOT_PRINT) and rewrote `v0_print.export_v0()` to export every part under its
  category subfolder and build the combined, sliceable print plate from PRINT_ONLY parts only -- the
  single combined STL no longer merges printable mockups with BLOCKED pressure fittings and TEC-preload
  springs into one undifferentiated mesh.
- **Path A/B naming collision.** `v0_final_package.py`'s deliverables manifest now tags each config with
  whether it carries the DECIDED single-TEC module or the plain array -- the rail-topology "Path A/B" and
  the TEC-selection "Path A/B" (two different, overloaded uses of the same name) can no longer be confused
  via the manifest.
- **Thermal entrance-length docstring.** `coupled_solver.py`'s `_simple_thermal_profile()` docstring
  claimed L_th ~0.37 mm (reaches rail temperature in 1-2 mm); the actual value at default parameters is
  ~119 mm (long vs. the 50 mm cooled length) -- the test suite already encoded the correct value
  (`test_coupled_solver.py`), only the comment was stale. Fixed the docstring and added a runtime caveat
  string to `solve_snapshot()`'s status output.
- **Mass-transfer conservation bug at kLa=0.** `mass_transfer.py`'s `concentration_profile()` froze
  concentration at the previous step when kLa=0, regardless of a nonzero consumption rate -- silently
  violating mass conservation. Fixed to apply the correct linear-drift fallback (`u dC/dx = -r_hyd`).
- **Plugging model's axial/radial rate conflation.** `dynamic_plugging.py` substitutes Chen et al. 2017's
  measured AXIAL plug-front propagation rate for the model's own radial wall-growth rate -- a real,
  pre-existing, already-extensively-caveated assumption, but not named as a category error in so many
  words. Sharpened the module docstring and the `status["v_r"]` string to say so explicitly; this was
  already well-documented, so the fix is precision, not a from-scratch caveat.
- **Frontend/backend `/api/status` contract mismatch.** The canonical `StatusResponse` type in
  `frontend/src/types/index.ts` was already correct; `SystemStatus.tsx` had its own stale, unused, wrong
  duplicate (`bus_running` instead of `running`, missing `version`/`channels`) and a hardcoded "TEC
  Controller: RS-485 read-only... unverified" text block that had been superseded by this session's own
  earlier live-adapter work. Pointed the page at the real type, added `version`/`channels` to
  `/api/status`, and replaced the stale text with a table rendered live from `status.instruments`.
- **Controller "connected" before identification.** `LiveTETemperatureController.connect()` set
  `self._connected = True` as soon as the serial port opened, before confirming the device on the other
  end actually responds to a TC-720/RS-485 command -- an open-but-silent port, or the wrong device, would
  have reported "connected". Now requires a successful identification query first.
- **Unrestricted CORS, no auth.** `main.py` allowed `allow_origins=["*"]` with no access control at all.
  Added an opt-in shared-API-key check (`backend/mh100_app/security.py`, `MH100_API_KEY` env var, checked
  via header or WS query param) that is a complete no-op when unset (zero-config local-bench behavior
  unchanged), and restricted CORS to an env-configurable origin list (default: the Vite dev server).
- **No CI.** Added `.github/workflows/tests.yml`: runs the `src/` suite (with the CAD stale-geometry gate
  as a real, failing CI step -- not just the test file's own `pytest.skip` on a stale tree) and the
  `backend/` suite on every push/PR. Added `backend/requirements.txt`, which did not exist before (nothing
  for CI, or a new contributor, to install the backend from).
- **TH-01/TH-02 shell-cut undersized (new fix, found while verifying the CI stale-geometry gate on this
  branch).** The coolant feedthrough's shell cut was sized from the 4 mm tube-clearance envelope
  (`coolant_line_d + 2*penetration_clearance` = 5.0 mm), not the SELECTED SMC KQ2E04-00 bulkhead union's
  real 13 mm mounting hole -- the fitting body, not the bare tube, is what has to pass through the wall.
  Added `coolant_feedthrough_mount_hole_d` (13.0 mm) to `parameters.py` and widened the two shell cuts in
  `penetrations.py` to match; updated the downstream manual/sealing/port-map docs that previously told the
  builder to "drill/file -- enlarge" to instead say the cut already matches. The CAD-staleness gate this
  session added for task #92 is what surfaced this: it had been silently true since an earlier TEC-module
  footprint correction regenerated nothing. Also discovered, same mechanism: `outputs/calculations/
  cad_parameter_table_scenario{A,B}*.csv` had been stamped with the superseded `tec_single_size=(62,62,3.5)`
  for the same reason -- a generated output silently wrong because nothing had re-run it since the source
  was fixed. Regenerated the full CAD manifest, all six V0 print-package exports, and every doc derived
  from them; 0 regressions.
- **Non-self-contained 3D viewer.** `viewer.py`'s interactive assembly viewer imported three.js from
  `unpkg.com` at view time. Vendored three.js 0.160.0 (core + OrbitControls + GLTFLoader + its
  BufferGeometryUtils dependency, MIT-licensed, `src/mh100/viz/vendor/three/`) and pointed the importmap
  at local relative paths; `build()` now copies the vendor folder next to the generated HTML so the
  shipped package (HTML + GLB + three.js) needs no network access at all to open.
- **Orphaned stale V0 export files.** Found while testing the TH-01 fix: `v0_print.export_v0()`'s
  per-category subfolders (added earlier this session) were never cleared of the OLD flat per-part
  STEP/STL layout they replaced -- every V0 config directory had ~60-80 stale duplicate files sitting
  next to the correctly-categorized ones. `export_v0()` now clears `step_dir`/`stl_dir` before writing
  (both are fully regenerated output, nothing hand-authored lives there); removed ~700 orphaned files
  across all six configs.

**Verified already correct, no fix made (fabricating one would be worse than leaving it open):**
- **Shell-penetration clearance for EN-01/EN-02/IN-04/IN-03b, and PW-01's wrong-shaped slot.** These
  remain genuinely undesigned/unsized shell cuts, already correctly flagged as such in
  `dry_feedthrough_sealing.py`'s own `verify()` and the V0 assembly manual's per-port "drill/file" or "cut
  new" notes -- not touched, since (unlike TH-01/TH-02) no cut exists yet to widen and inventing one here
  would be designing, not fixing.
- **Extended-window (48 mm) lid-aperture sizing.** `window_comparison()` already reports both the as-is
  lid opening and what it would need to be if resized, and both `v0_report.py` and
  `docs/cooled_observed_length_decision.md` already state explicitly that resizing it is NOT automatic,
  is not done by this session, and would reopen the lid-seal and humidity-budget models against new
  dimensions -- an owner decision (which of Options A/B/C to take), not a bug. Auto-resizing it here would
  have silently reopened those two closed models without the engineering work being redone; left as-is,
  correctly flagged.
- **TEC clamp-bridge load path (`docs/clamp_bridge_load_path.md`) and pressure-system qualification
  (`docs/MH100_pressure_qualification_gate.md`, 8 of 10 gates OPEN).** Re-ran both documents' own
  regression tests (`test_clamp_bridge_load_path.py`, `test_pressure_qualification_gate.py`, including the
  hard invariants that the pressure-gate module never emits a numeric pressure value and never reports
  "fabrication-ready") -- both pass, unchanged by anything else fixed in this pass. No concept is drawn,
  no gate is closed, no operating pressure is prescribed.

**Net result:** 979 `src/` tests passed (8 skipped: 7 pre-existing p2f-unavailable-in-this-environment
skips, 1 expected transient "uncommitted geometry change" skip that clears at commit), 108 `backend/`
tests passed, 0 regressions. The audit's own most valuable finding may be structural rather than any
single defect: a green test suite had never been independently reproduced, and (per the TH-01/CSV finding
above) at least one generated output had been silently wrong for a while because nothing enforced
regeneration. The CI workflow and the stale-geometry gate becoming a real CI failure, not just a test-file
skip, are meant to close exactly that gap going forward.

## MH-100 V0.1 controlled 3D-print release (2026-11-17, review branch)

Owner request: review an independently submitted Path A monolithic T-shaped copper spreader concept
(`users/niwam/Hydrates/Hydrates/mh100_interposer_concept/`) against the live CAD, then prepare a
controlled V0.1 3D-print release for a **nonpressurized mechanical and microscope fit-check prototype
only** — explicitly not the pressurized reactor design, and explicitly not fabrication-ready.

**Interposer review** (`docs/path_a_interposer_review.md`): the submission is an honest, well-grounded
concept — its own `geometry_check.json` reproduces bit-for-bit, and every constant it claims about the
live repo checks out true. Integrated as a narrowly guard-railed, OFF-by-default parametric feature
(`path_a_interposer_thickness`, `parameters.py`) reachable only when `thermal_topology="T1"` and
`tec_module="HP127_single"`; default behaviour elsewhere proven byte-identical. New finding beyond the
submission's own analysis: once the pre-existing 6 mm lateral insulation is correctly included, the
interposer variant's enclosure clearance is **zero**, not the "~6 mm/side" the submission itself reported
— a more severe, independently derived number.

**Enclosure openings corrected** (item 2, `penetrations.py` `shell_cuts()`): PW-01 (TEC leads), IN-03
(PT100 ×3), EN-01/EN-02 (purge supply/exhaust), IN-04 (humidity probe) now get real, correctly-sized cuts
driven by `dry_feedthrough_sealing.py`'s own `SEALS` dict. IN-03b (TC-720 control thermistor) intentionally
left unfixed — no envelope is drawn anywhere in the CAD for it; cutting a hole without a real position
would be designing, not fixing.

**Window/microscope-clearance reconciliation** (item 3): `v0_print.v0_parts()` now auto-reconciles
`visible_length` to the real achieved `scan_limit_frame` whenever a non-baseline `window_variant` is
used, so the lid opening actually grows with the window instead of silently staying at the old default.
Honest result, not a "resolved" claim: even reconciled, the extended 48 mm window does **not** fully meet
the repo's own ≤2.5 mm unobserved-margin target (4.373 mm at 50x). Also checked and found NOT to need
rework, contrary to the decision doc's own speculation: the lid-seal/humidity-ingress budget
(`seal_leak.py`) is geometrically independent of window/visible length.

**V0.1 print-release pipeline** (items 4–10, `src/mh100/cad/v0_1_*.py`): PRINT_ONLY / REFERENCE_ONLY /
BLOCKED_DO_NOT_PRINT split enforced by the existing `v0_classification.print_category()` (purchased,
pressure-bearing, optical and load-critical parts — including the new `cold_spreader`, which stays
REFERENCE_ONLY — can never reach the combined print plate, by construction); per-part print manifest with
material/orientation/quantity/dimensional-inspection; a new mesh/print-readiness check module
(`v0_1_mesh_checks.py`, `trimesh`-based: watertight/manifold — exact; scale sanity vs. the live CAD bbox —
exact; wall thickness — sampled ray-cast estimate, explicitly not exhaustive; overhang — standard
heuristic, not slicer-grade; build-plate fit — against a clearly labelled PLACEHOLDER 220×220×250 mm FDM
volume, not the owner's actual printer); assembly manual and fit-check form with the interposer inserted
as an explicit dummy-hardware, no-torque step; regenerated V0.1-specific GLB and interactive viewer
(`v0_1_viz.py`, does not touch the existing Rev A `MH100_RevA_assembly.glb`).

**Print-readiness verdict: FAIL** (`outputs/prototype_v0_1/print_readiness_report.md`), by design never
silently flippable to PASS while the interposer is included: `mesh_checks` FAIL (3 of 16 PRINT_ONLY parts
— `enclosure_shell`, `lid_port_insert_50x`, `retaining_frame` — sample a local wall thinner than ~0.8 mm,
most likely at O-ring/retention grooves), `window_reconciliation` FAIL (margin above), `enclosure_margin`
FAIL (zero clearance, above), `interposer_fabrication_readiness` FAIL **by construction** (geometry-only,
per the owner's own instruction — this gate cannot pass from this release alone). `geometry_interference`
(OCC boolean checks, 0.0 mm³) and `classification_safety` both PASS. Deliverables:
`outputs/prototype_v0_1/{PRINT_ONLY,REFERENCE_ONLY,BLOCKED_DO_NOT_PRINT}/`, `print_manifest.csv`,
`assembly/`, `renderings/`, `print_readiness_report.{md,json}`.

Chosen configuration for this release: `path="A"`, `tec_module="single"`, `interposer=True`,
`window_variant="extended_48mm"`, `objective="50x"`. Does not touch the pressurized reactor design or any
other V0 configuration's existing exports.

## V0.2 corrections (2026-11-17, review branch, in progress)

Owner's independent review of commit `c9bc5b7` found an additional problem the V0.1 release report above
did not capture, and gave an 8-item correction list. Work so far (items 1–7 of 8; item 8
pending):

**Item 2 — thin-wall fixes**: `enclosure_shell`'s reported defect (O-ring groove centred in a 2.0 mm wall,
0.4 mm margin) is fixed via a new `enclosure_rim_wall` parameter, built as an ADDITIVE boss (a subtractive
step construction was tried first and produced a different non-deterministic sliver at every margin tried
— an OCC coincident-face robustness issue, not a dimensional one; see `parameters.py`'s long comment).
`lid_port_insert_50x`'s 0.3 mm margin is fixed via a named `lid_port_insert_wall_margin` parameter. Raising
the mesh check's own sample density (400 → 4000; small-area defects were going undetected at 400) surfaced
a SEPARATE, genuine, previously-undetected finding: the IN-03 (PT100) gland hole's curved wall sits a
fixed ~0.10 mm from the O-ring groove's Z-start, independent of `enclosure_rim_wall` — left as a genuine
FAIL, not weakened, and routed (with `retaining_frame`'s pre-existing, deliberately-budgeted 0.65 mm) to
item 6. See `docs/path_a_interposer_review.md` Sec.6.

**Item 3 — enclosure/interposer zero-clearance**: trade study (Sec.7 of the same doc) rejects narrowing
the spreader (the submission's own concept already flags its bolt-hole edge ligament as only 0.5 mm at
the current 50 mm width — narrowing would compound that defect, not fix clearance) in favour of enlarging
the enclosure: a new `interposer_enclosure_clearance` parameter (2.0 mm/side) grows `base[1]` by exactly
the shortfall, only when the interposer is active (verified byte-identical for every other configuration).
`enclosure_margin` and the direct OCC `geometry_interference` check both now PASS.

**Item 4 — optical coverage shortfall**: `window_length` grown 48 → 50 mm (new `extended_50mm` preset)
closes the repo's own ≤2.5 mm unobserved-cooled-length rule (2.373 mm now, vs 4.373 mm before), computed
directly from the real vignetting formula, not assumed. Checked and confirmed NOT to reopen the lid-seal
perimeter budget this doc's earlier entry flagged for re-running — that budget (`seal_leak.perimeter_m`)
turns out to depend on the enclosure's own outer footprint only, independent of the window aperture cut
into the lid. See `docs/cooled_observed_length_decision.md` Sec.5.

**Item 5 — separate V0/V1 gates**: `v0_1_release.print_readiness_report()` no longer reports one combined
`overall_pass`. It reports two independent verdicts — `v0_mechanical_print_pass` (mesh/window/enclosure-
margin/interference/classification gates) and `v1_interposer_fabrication_pass`
(`interposer_fabrication_readiness` alone, permanently FAIL by construction, exactly as before) — so the
intentionally-unqualified interposer can no longer silently poison the printable-dummy-package verdict.
With items 2–4 above, `v0_mechanical_print_pass` is now FAIL for exactly two, precisely identified reasons
(`retaining_frame`, `enclosure_shell`'s PT100/groove finding), not a tangle of five.

**Item 6 — printer-specific validation gate**: a new `printer_specific_validation` gate (added to
`V0_MECHANICAL_GATES`, so it now also gates `v0_mechanical_print_pass`) requires a complete, real
`v0_1_mesh_checks.PrinterProfile` — actual printer model, nozzle/resin process, real build-volume
dimensions, print material, and confirmation that the owner has loaded the real arranged print-plate
STL(s) in their real slicer — before it can PASS. `v0_1_release.OWNER_PRINTER_PROFILE` is `None` until
the owner supplies one; this module never invents, guesses, or defaults any of the five required fields,
per the owner's explicit instruction not to replace the placeholder build volume with an invented
specification. The pre-existing `PRINTER_VOLUME_MM` placeholder (`v0_1_mesh_checks.py`) is kept, unchanged,
for the informational per-part `build_plate_fit` sub-check inside `mesh_checks` — its own detail text and
this gate's own text both now say explicitly that it is not a substitute for real printer-specific
validation. Verified both branches directly: with no profile supplied the gate FAILs with a specific list
of exactly what the owner must supply; with a deliberately incomplete profile (confirmed=True but an
empty reference string) `printer_profile_issues()` correctly flags it; with a complete, real profile the
gate PASSes and reports the owner's real values, while `v0_mechanical_print_pass` correctly still stays
FAIL overall (the two genuine mesh-wall findings from item 2 — `retaining_frame`, `enclosure_shell`'s
PT100/groove gap — remain unresolved and are unrelated to this gate). The committed
`print_readiness_report.{json,md}` reflects the honest, current, no-profile-supplied state, not the test
run with a synthetic profile.

**Item 7 — configuration identification on every release manifest**: a new single source of truth,
`v0_print.config_identity()` (plus `format_config_identity_line()` for consistent rendering), confirms
and stamps: Path A/B → `thermal_topology` T1/T2 (already correct in code — `PATHS = {"A": "T1", "B":
"T2"}` — this item adds explicit, spelled-out confirmation everywhere rather than leaving it implicit in
a config-tag abbreviation); `tec_module="single"` → confirmed to already correctly mean the real Tark
Thermal Solutions CP14-127-06-L1-W4.5 (MFG P/N 56760-505), not a generic or placeholder module (it was
NOT re-pointed at anything; `TEC_MODULES["single"] == "HP127_single"`, which `parameters.py` already
documents as the real Tark part, corrected 2026-11-17 from the earlier wrong TE Technology assumption —
this item adds the plain-English confirmation string everywhere "HP127_single" appears on a manifest, so
a reader never has to cross-reference `parameters.py` to know what it means); the exact `objective`,
`window_variant` AND its real `window_length_mm` (not just the variant's name); `interposer`; and
`git_commit_at_generation` (same convention as `outputs/cad/MANIFEST.json`'s
`mh100.cad.clean.git_commit()` — the commit this was generated FROM, since a file cannot record its own
future hash, plus a `tree_dirty_at_generation` flag so this is never mistaken for a guarantee of a clean,
fully-committed state). Wired into every release manifest this module produces: the print-readiness
report's `config_identity` field and header line, the assembly manual and fit-check form headers, the
interactive viewer's config note, and — per-row, not just once per file, so a row survives being
extracted or filtered later — every row of `print_manifest.csv`.

**Item 1 — real print-plate layout**: `v0_1_release.py`'s `_rebuild_category_tree()` built only a compound
of parts in their original assembly coordinates (overlapping in 3D space exactly as assembled, not a
print plate) and exported it as `MH100_V0_1_print_plate.stl` — a misleading name for a mesh that is not
printable as-is and was never checked for bed fit or part-to-part overlap. (`v0_print.py`'s separate
`export_v0()`/`MH100_V0_all_parts_REFERENCE_ONLY_...stl` pipeline already carried an honest "reference
only" name for the same kind of non-arranged mesh and was correctly left untouched — it is unrelated,
pre-existing, test-covered legacy output, not the file the owner's review names.)

A new module, `v0_1_plate_layout.py`, now does the real arrangement: for each PRINT_ONLY part it picks
the printing orientation whose bbox-smallest axis lands on Z (a flat part keeps its as-modelled
orientation; a part with no clearly-best axis gets the one that minimises build height), places every
part's footprint via a deterministic largest-first shelf/row packer enforcing a 5 mm part-to-part margin
and a 10 mm bed-edge margin, spills onto additional plates when a bed can't fit everything at once, and
then re-verifies every pair of placed solids with the exact OCC boolean intersection check already used
elsewhere in this pipeline (`wp_a.intersect(wp_b)`, real geometry, not a bounding-box approximation) —
so a non-convex part whose bboxes clear but whose real shape doesn't is still caught. The build volume is
resolved through the SAME path as item 6's `PrinterProfile`/placeholder
(`v0_1_plate_layout.resolve_build_volume()`): a real owner-supplied profile if one is present and
complete, the existing placeholder otherwise — never a third, invented value, per the owner's instruction
not to replace the placeholder with an invented specification, which applies to this new feature too.

Wired in as a new `print_plate_layout` gate (added to `V0_MECHANICAL_GATES`, so it now also gates
`v0_mechanical_print_pass`): FAILs on any overlap or any part too tall for the build volume in every
orientation tried, and its markdown rendering is explicit that a PASS here means "genuinely arranged and
verified non-overlapping," NOT "confirmed in a real slicer" — that remains a separate, still-required
confirmation (item 6's `printer_specific_validation.slicer_preview_confirmed`/`slicer_preview_reference`),
so the two concerns stay cleanly separated rather than one gate silently standing in for the other. Each
plate is exported to `outputs/prototype_v0_1/print_plates/plate_NN_<config_tag>.{stl,step}` at the same
`tolerance=0.02/angularTolerance=0.15` convention used elsewhere in this pipeline. On the real current
configuration (16 PRINT_ONLY parts, placeholder build volume, no owner printer profile yet supplied):
2 plates, 0 overlap failures, 0 too-tall parts.

The old, misleadingly-named `MH100_V0_1_print_plate.stl` is renamed (not deleted outright, since other
downstream consumers may still expect *a* full-assembly reference mesh at that output stage) to
`MH100_V0_1_print_only_parts_ASSEMBLY_COORDINATES_NOT_A_PRINT_PLATE.stl` — the same "loud filename"
honesty convention `v0_print.py` already uses for its own reference-only mesh — and its stale,
old-named copy removed from git's index. Nothing about the compound-building code itself changed; only
its name and documented purpose (an assembly-coordinates reference mesh, never a print plate) did.

Verified with dedicated unit tests (new `tests/test_v0_1_plate_layout.py`, 15 cases, not just manual
inspection): build-volume resolution (placeholder vs. real-complete vs. real-but-incomplete profile),
reorientation picking the smallest extent as the new Z for all three axis cases, exact placement at the
bed origin, the 5 mm part margin actually enforced between adjacent placements, forced multi-plate
spillover when a bed genuinely can't fit two parts together under any arrangement, a `ValueError` for a
single part too large for the bed in any orientation, a too-tall-in-every-orientation part correctly
failing against a shallow build volume, a direct sanity check that the OCC intersection check itself
fires a nonzero, correctly-sized volume on a deliberately forced full overlap (so the checking mechanism
is confirmed live, not just assumed), real STL/STEP files written per plate covering every input part
exactly once, and an integration check against the real, current V0.2 PRINT_ONLY part set confirming
zero overlaps end to end.

Full `src/` test suite re-run after every change in this entry: 979 passed, 8 skipped, 0 failed through
item 7; 994 passed, 8 skipped, 0 failed after item 1's 15 new tests were added (no regressions, no test
weakened or removed to obtain a PASS). Chosen configuration updated to `window_variant="extended_50mm"`
(from `extended_48mm`); everything else unchanged from the V0.1 entry above.

**Item 8 — the corrected V0.2 package**: the owner's own wording lists six things the package must
contain: "only approved printable parts, individual STL files, genuinely arranged print plates, mesh
checks, assembly instructions, and an auditable PASS/FAIL report." Five of the six already existed from
items 1-7 (individual STLs, print plates, mesh checks, assembly manual/fit-check form, the gate-by-gate
report); auditing against the first clause found a real, previously-unaddressed gap: item 1's plates
were built from every PRINT_ONLY-*classified* part, which is NOT the same thing as every PRINT_ONLY part
that is actually *approved* to print -- `retaining_frame` and `enclosure_shell` are PRINT_ONLY by
classification but FAIL their own `mesh_checks` (item 2's documented thin-wall/PT100-gland findings), so
they were still landing on the arranged plates purely because they happened to pack, which is exactly the
risk the owner's lead instruction ("Do not send the combined print-plate STL to fabrication yet") warns
against.

Fixed in `v0_1_release.print_readiness_report()`: before building the plate layout, PRINT_ONLY parts are
now split into `approved_for_plate` (PRINT_ONLY classification AND a passing `mesh_checks` result) and
`excluded_mesh_fail_parts` (everything else), fail-closed -- a part missing from `mesh_results` entirely
(e.g. its STL wasn't found) is treated as excluded, never silently waved through as approved. Only
`approved_for_plate` is passed to `v0_1_plate_layout.build_layout()`, so the actual plate files in
`print_plates/` now contain 14/16 parts, not 16/16; `retaining_frame` and `enclosure_shell`'s individual
STLs are still kept under `PRINT_ONLY/stl/` for engineering review, but are deliberately absent from
every plate. The `print_plate_layout` gate's detail, the markdown's "What this means" and "Do not"
sections, and the JSON report (`n_approved_for_plate`, `excluded_mesh_fail_parts` fields) all say this
explicitly, so a reader of any one of the three artifacts gets the same honest picture.

Also added `outputs/prototype_v0_1/README.md`, generated fresh on every run (never hand-maintained, so it
cannot drift from what the pipeline actually produced) as the package's own index: it names each of the
six required contents, points at the file that satisfies it, and repeats the top-line "do not fabricate
until every gate reads PASS" warning in its own words rather than assuming a reader will find
`print_readiness_report.md` first.

Verified with 7 new dedicated tests (`tests/test_v0_1_release.py`, module-scoped fixture so the ~15s
`print_readiness_report()` rebuild runs once for the whole file, not once per assertion): the report
builds end to end; `n_approved_for_plate + len(excluded_mesh_fail_parts) == n_print_only` exactly; no
mesh-check-failing part ever appears in the plate layout's placements (checked against the real,
current mesh-check failures, not a synthetic case -- this test would have caught the original gap
directly); `excluded_mesh_fail_parts` matches the mesh-check failures exactly, neither more nor fewer;
the excluded parts' individual STLs still exist on disk for review; the README is written and names
every excluded part and the FAIL state; and the exported plate STL/STEP files' own part lists, taken
together, equal the approved set exactly -- no approved part silently dropped, no excluded part silently
smuggled in via the file-export step. `v0_mechanical_print_pass` and `v1_interposer_fabrication_pass`
remain False, unchanged and for the same reasons as before (this item changes which parts reach a plate,
not any gate's own pass/fail logic).

Full `src/` test suite: 1001 passed, 8 skipped, 0 failed (994 passed, 8 skipped from item 1 + 7 new tests;
no regressions, no test weakened or removed to obtain a PASS). This closes all 8 items of the owner's
V0.2 critique: items 1-4 and 6-8 implemented and verified this review cycle, item 5 (separate V0/V1
gates) completed at the very start of it. The package in `outputs/prototype_v0_1/` is NOT cleared to
print -- `v0_mechanical_print_pass` is FAIL (two genuine mesh-wall findings from item 2, and
`printer_specific_validation` is honestly FAIL pending the owner's real printer profile, item 6) -- and
every artifact in the package says so, not just this log entry.
