# Assembly V3 — direct-mount XRR1 integration (planning only)

**Status:** PLANNING_ONLY · **Pressure:** NOT QUALIFIED · **Reference baseline:** Rev B on `work/custom-linkam-interface-reconciliation`.

## Design decision — 25 November 2026

The owner identified the existing rotation stage as **Thorlabs XRR1** and the redundant rectangular enclosure as **Hammond 1550Z106**. Retain the XRR1 as the base. **Do not include Hammond in the new V3 assembly or BOM.** Its published dimensions are historical comparison data, not the adapter footprint or hole pattern.

The objective approaches **from above** the horizontally supported capillary. The adapter must permit normal focus travel and turret rotation, protect XRR1 fine/locking adjustment access, and keep coolant hoses, purge lines, fluid connections and wiring clear of the microscope's full motion envelope. **Selected design:** modify the **square portion of the existing printed main body directly**, using verified imperial XRR1 rotating-platform tapped holes. The elongated chiller receiver must remain unchanged. A separate metal plate is fallback only if actual structural evidence requires it. Do **not** use the XRR1/M metric pattern. No tapped-hole positions, adapter thickness or screw lengths are yet cleared for manufacture.

## Protected Rev B interfaces

- Carry over the **existing PlatformV5 heat-sink receiver** without resizing, shifting or replacing it; this preserves the owner-tested physical fit. The **square mounting portion of the existing printed chassis** is the editable region. The elongated chiller receiver and its geometry stay exactly unchanged. No standalone adapter plate is included in the selected design.
- Preserve the vendor water-block envelope **40 × 80 × 12 mm** and the separately removable Marlow **TR060-6.5-40-01LS** reference part. Verify hot-side heat rejection and thermal contact.
- Keep the independent sleeve parts and their existing **2.2 mm bore**. KIMBLE glass OD **1.9–2.2 mm**, ID **1.5–1.8 mm** (both unverified). The geometrical sleeve radial clearance is **0–0.15 mm**, not 0.4 mm. Measure actual glass OD along its length, record tool uncertainty, and evaluate interchangeable sleeve *inserts* without deleting tested original sleeves.
- The **historical Rev B 1.4 × 12 mm restrictive slot is superseded by the V2 open 12 mm observation segment and split keeper pads**. The keeper is metal-stop constrained and must not mechanically clamp the glass; confirm the undercut and the real capillary/keeper interference across tolerance extremes. Grease exclusion lip is a proposed addition subject to contact, capillary, and optical checks, not an approved modification.
- Keep SI-001 clamps, four inserts, shims, rigid compression stops, purged optical lid, thermistor, water block and coolant routing as separate, serviceable parts. No extra fastener, plate or lid may become a glass pressure boundary.

## Analytical cross-check (not two-phase flow validation)

At nominal **10 µL/min** across the **KIMBLE ID 1.5–1.8 mm**:
- 40 mm cooled region: **424–611 s** nominal volume/flow transit.
- 12 mm viewing region: **127–183 s** nominal volume/flow transit.
- These are *nominal single-volume* estimates. For flowing gas–liquid mixtures, actual phase speeds and residence distributions depend on local volumetric gas flow, pressure, phase holdup and flow regime. Hydrate growth-front propagation and advected-crystal displacement are distinct observables. Measure both.
- Thermal equilibration is unproven: instrument dummy capillary and measure ΔT = T_capillary − T_copper through flow, power and purge conditions. Validate temperature stabilization before hydrate studies.

## Optical integration

Primary objective **50×, NA 0.65** (exact nameplate and WD/correction setting unverified). Use **manufacturer WD for the exact model**, including glass correction and the real window thickness. Derive the full ray cone with refraction through fused silica and curved capillary, check 1.4 mm slot aperture, microscope objective nose outside diameter, turreting sweep and focus travel. The earlier nominal 3.76 mm conservative WD applies **only if the objective is confirmed to be LCPLN50XIR**. Do not hard-code as a verified property of another objective. Include secondary 10× WD 10.6 mm as a benchmark, not assumed installed.

## Water, TEC, sealing, and structural work

1. Mount mass and CG: verify rotation-platform load limits for the loaded, hose-connected assembly, eccentric moments and XRR1 adjustment clearance.
2. Verify compression force against actual Marlow installation guidance and the selected spring stiffness, stop heights and shim set. **No compression through glass.**
3. Map enclosure seals and penetrations; measure purge supply dew point, enclosure humidity, and condensation risk at setpoints. Purge enclosure is *not* a pressure vessel.
4. Compare thermistor reading and dummy-capillary actual temperature, and add controlled grease-exclusion trial at the viewing slot.
5. Verify both coolant lines and strain relief have full rotation/focus clearance with the stage at all intended positions.
6. Reserve space for future **separately pressure-rated** flow cartridge and fittings without representing any current glass, printed insert or enclosure as pressure qualified.

## CAD deliverables and release gates

- **V3 modified existing main body** (V2 platform with revised square/rotor mating zone and retained elongated coolant receiver; use real XRR1 mounting dimensions, no guessing from images). A separate metal adapter is fallback only. Provide exploded BOM excluding Hammond.
- **Three drawings:** (a) dimensioned XRR1/adapter/receiver/TEC/capillary transverse and longitudinal sections, (b) heat-path/temperature sensor calibration with *explicit estimated vs measured* drops, (c) objective/window/slot/refraction and turret clearance envelope.
- **Assembly animation and STEP/STL** after all required physical dimensions are received and model regeneration is possible. No hypothetical holes presented as manufacturable.
- **Verification:** run full mechanical CAD collision checks, Python regression tests, printed fit coupon, slicer checks and physical microscope fit. Machine inspection and institutional review remain separate gates.

### Physical measurement checklist — required before releasing CAD for machining

| Item | Required evidence |
|---|---|
| XRR1 model, rotating-plate datum and imperial pattern | manufacturer STEP and drawing for exact XRR1 + fit check |
| Hole center positions/thread/usable depth | confirmed measurement and manufacturer specification |
| Mounting Z envelope, lateral clearance, objective focus/turret sweep | microscope measurements with objective identifiers |
| As-received glass outer diameter/straightness | multi-position caliper/micrometer readings with uncertainty |
| Actual hot-side block and Peltier thickness | measured stack including both thermal interface layers |
| Purge lid, window and objective clearance | drawing/ray-cone analysis plus physical fit test |
| Compression stops, torque and spring forces | selected spring datasheets and witnessed measurements |
| Thermal offset and condensation | dummy-capillary calibration and logged dew-point test |

Reference: `config/custom_stage_interfaces.yaml`, `src/mh100/cad/kimble_stack.py`, `scripts/build_kimble_stack_revb.py`. New auditable, non-CAD checks: `src/mh100/cad/xrr1_adapter_v3.py`, `tests/test_xrr1_adapter_v3.py`.

## Physical-fit revision — owner photograph (2026-11-25)

A new photograph shows the green existing PlatformV5 body apparently nesting within/over the XRR1 mounting area. **Change the preferred V3 route** from a full-size separate aluminum adapter plate to **minimal modifications of the existing PlatformV5 underside**, retaining the main body and the owner-tested heat-sink and sleeve interfaces. The earlier adapter remains a fallback if mechanical load tests require an independent metal structure; it is not the selected baseline.

**Do not interpret a cavity in the fixed XRR1 housing as an attachment interface.** The physical mating face must register and bolt to the **rotating XRR1 platform** only. Verify the rotating/non-rotating separation, whether the pictured green part is merely resting in a recess, the platform datum, actual Z-height, bolt axes, service access, rotation through intended range, clamp/TEC loads, and hose torque. Preserve sufficient bottom-wall thickness around fasteners; use captive metal bushings/inserts or a minimal localized metal reinforcement only after assessing printed material creep and XRR1 rated moments. Avoid relying on a press fit, plastic-to-rotor friction, or structural support from the XRR1 stationary frame.

**Change minimization:** Parametrize only the underside boss/counterbore/locating pads and interface holes of the existing body. Protect the existing PlatformV5 receiver, SI-001 upper clamps, capillary sleeve openings and reference geometry. Recheck all external geometries for the objective working distance and carousel sweep after removing the Hammond height. No machining dimensions can yet be finalized from this photograph.

**Release state:** Planning-only, nonpressurized. Manufacturer XRR1 imperial drawing/CAD and measured mating interfaces remain mandatory.

## Exact existing main-body CAD files — located in repository

**Do not model a fresh body from scratch.** The existing generated/committed geometry is:

- Rev B: `outputs/kimble_stack_revb/stl/platform_v5_si001_PRINT.stl` and `outputs/kimble_stack_revb/step/platform_v5_si001_PRINT.step`.
- **Preferred newer V2 source:** `outputs/kimble_stack_v2/stl/platform_v2.stl` and `outputs/kimble_stack_v2/step/platform_v2.step`.
- V2 source generator: `scripts/build_kimble_stack_v2.py`; Rev B generator: `scripts/build_kimble_stack_revb.py`; primary Rev B params: `src/mh100/cad/kimble_stack.py`.
- V2 report: `outputs/kimble_stack_v2/ENGINEERING_REPORT_V2.md`, and existing 3 V2 drawings under `outputs/kimble_stack_v2/drawings/`.

The original owner-supplied `PlatformV5.stl` is described in `config/custom_stage_interfaces.yaml` as an **external source not copied to the repository**; do not confuse that original with its repository's generated **modified** Rev B and V2 variants. The V2 generator optionally needs that original STL for regeneration. Before editing, resolve the dependency and verify mesh/STEP provenance and whether the V2 mesh can be reconstructed without altering tested interfaces.

**V2 optical caveat:** the V2 report says the original 1.4 mm Rev B viewing aperture limits NA and adopts a split-pad keeper / revised observation aperture to accommodate the reported 50x NA 0.65 objective. Therefore, **preserve the V2 optical redesign**; do not blindly enforce the obsolete Rev B 1.4 mm keeper slot as the finished V3 optic without a verified comparison. Retain Rev B as historical baseline and use V2 as the functional starting geometry.

**Requested V3 change:** modify the existing V2 *main body's underside/mounting interface* to register on the rotating XRR1 plate while retaining the rest of its cavity/receiver/connector geometry. Do not modify the base of the XRR1 or use its stationary enclosure to carry load.

## Owner's four-photo fit clarification — square mounting zone vs elongated chiller receiver

The first photo shows the microscope's recessed cavity where the **XRR1 stage** is installed. The second shows the XRR1 seated in that cavity, and the remaining photos show the green printed main body positioned against the assembly. This explicitly separates TWO functions on the current printed body:

1. **Square / broad mounting portion:** the only region to reshape, adapt or reinforce to interface with the **rotating circular XRR1 platform**. Use a real XRR1 CAD model for the rotating face, tapped-hole layout, and maximum permissible screw penetration. Provide a positive mechanical bolted restraint, including suitable metal load-spreading inserts or backing hardware if load testing requires them.
2. **Elongated / protruding chiller receiver portion:** retain its existing shape and reference datum. It is the owner-tested interface for the **40 × 80 × 12 mm water-cooling block, TEC thermal stack, sleeves and nearby hardware**. Keep the interior recesses, nozzle access and interfaces as generated by Assembly V2, except changes independently justified by verified tolerance/collision testing.

**Do not alter or machine the microscope recess.** This recess locates the XRR1, not the new printed body. Likewise, never attach to or bear against the XRR1's stationary square casing. Retain access to rotation fine adjust and the locks; verify no sweeping collision from the elongated overhang throughout stage travel. Monitor the resulting eccentric loads: the chiller receiver may extend beyond the XRR1 rotary platform, so mass and hose moments must be measured/checked.

**Source decision:** use `outputs/kimble_stack_v2/step/platform_v2.step` as the traceable existing main-body model, with `outputs/kimble_stack_v2/stl/platform_v2.stl` as current mesh reference. Modify a generator/parametric CAD history (not only a tessellated export) wherever possible, then export newly named V3 parts. Do not overwrite the V2 files or break their source provenance. Keep the original PlatformV5 reference available for comparison.

**Unresolved before dimensioned CAD fabrication:** actual XRR1 rotating-top versus square-housing contact and bolt pattern; measured model fit when green part is removed; remaining wall thickness and screw load; clearance of the coolant block and its hoses during rotation; optical objective and lid travel. Physical photographs demonstrate a promising packaging concept, not yet secure attachment or full clearance.

## First V3 print-trial generator added

`scripts/build_platform_v3_xrr1.py` now imports the existing V2 STEP model and **adds only a provisional underside circular locating boss** at the inferred square-body centre (X=9, Y=7 mm). It does not subtract or rebuild the elongated receiver or the V2 upper features. Three **FIT_ONLY** nominal test sizes are generated: Ø78.5, Ø79.5 and Ø80.5 mm, each with a 2.0 mm projecting boss. These diameters are exploratory fit coupons based on the nominal 81 mm XRR1 rotary-top envelope, *not* verified mating geometry or an authorized mounted assembly. The script exports STEP and STL under `outputs/kimble_stack_v3` with a JSON evidence manifest.

Generation is configured in `.github/workflows/platform-v3-fit-prototypes.yml`. The workflow uploads generated files as build artifacts and attempts to commit them to the V3 branch. **Until the generated files and their mesh checks are present and reviewed, do not describe the STL deliverable as completed.** The new platform has **NO SCREW HOLES OR MECHANICAL RETENTION** and cannot be operated on a rotating stage: these are geometry/print-fit trials only. Exact fastener coordinates and loads remain future work.


## Owner correction — 30 November 2026: change square portion ONLY

The current trial Ø79.5 underside boss is not the completed mounting solution. For the selected V3.1 design, modify **the existing V2 printed main body's square region**, not its elongated chiller receiver and not a substitute standalone adapter plate. `scripts/build_v3_xrr1_measured_mount.py` now imports the original V2 STEP, edits only measured XRR1 mounting bores in the nominal square region, and **boolean-checks that the entire elongated receiver geometry is unchanged**. Its output is still `FIT_ONLY` until real imperial XRR1 rotating-face hole coordinates, stage-axis alignment and local square mounting-web thickness are measured. Screw heads/load spreading and clearance must then be checked before use. Photos alone are not a scale drawing and must not be turned into invented screw locations.
