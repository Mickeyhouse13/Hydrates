# V3 low-profile humidity-case experiments (not a release)

**Owner request:** revise the humidity case for actual microscope clearance using the existing body, **not** a new cooling chassis. Existing V2 main body, elongated chiller section and heat-sink receiver are unchanged.

## Baseline geometry and evidence
- Rev B original lid: `outputs/kimble_stack_revb/step/lid_PRINT.step`; exterior footprint 78 × 83 mm.
- The V2 optical redesign moved the fused-silica window to **z=31.31..32.31 mm** in the PlatformV5 coordinate frame and uses a **separate metal window carrier**: `outputs/kimble_stack_v2/step/window_carrier_v2.step`.
- The Rev B original roof top is z=55 mm; spring clamp bars near z=36.51 mm and stop-column top at z=45.5 mm (nominal, not owner-measured).
- The V2 configuration uses an **open observation zone / split keeper**, not the Rev B 1.4 mm restrictive keeper aperture. Preserve V2 optical changes.
- The 50× NA0.65 LCPLN50XIR is reported but exact nameplate, objective barrel/nose diameter, actual correction setting and moving-turret envelope are not verified.
- Dry nitrogen circulation, gasket, heater and dew-point protection remain separate systems; no printed lid is a pressure vessel.

## Prototype parts and differences

| CAD variant | Purpose | Changes | Limitations |
|---|---|---|---|
| A single lid | Least intrusive | Clears upper circular objective-well rim above z=43 while retaining original outer walls | Single service lid; no verified purge seal or objective fit |
| **B split removable lid (preferred)** | Service without dismantling chiller | Splits existing geometry at z=40 into lower sealing frame + removable upper part, trims well rim above z=41.5; separate experimental gasket ring | Joint, screws and overlap not yet designed; therefore cannot be used as a functional purged case |
| C recessed well | Clearance comparison | Clears upper well rim above z=39 while preserving the body perimeter | May reduce optical shielding and lid rigidity; unverified |

The *original Rev B ledge* at approximately z=32..33 is cleared for the **separate V2 window carrier at z=31.31**; do not reinstall the original Rev B window ledge at the wrong height. The window carrier must be assembled/validated separately. No candidate assumes a sealed window automatically.

## Generation

Run `python scripts/build_humidity_case_v3.py` from repository root in a CadQuery environment.

Outputs under `outputs/kimble_stack_v3/humidity_case`:
- Individually printable STL and STEP parts for A, B lower/upper/trial gasket, C, and V2 window-carrier reference.
- `MANIFEST_V3_HUMIDITY_FIT_ONLY.json` giving source model, Z reference planes, bounding boxes, dimensions and open checks.

No original V2/Rev B STEP/STL files are overwritten. The main-body V3 mounting prototype files are unchanged.

## Acceptance stages

1. **Dry fit first**: test microscope with dummy capillary and no TEC power; check objective nose Ø, full focus motion, turret-sweep collision and window/carrier position.
2. **Verify removable-service function**: lower frame stays on platform; upper case and capillary can be serviced without changing TEC clamp preload or disturbing sleeves.
3. **Revise B joint**: add defined positive fasteners/stops, measurable joint compression, no glass preload, gasket gland and capillary/lead feedthrough seals. Current fit-only B is **not sealed or safely mechanically retained**.
4. **Thermal and humidity verification**: heater temperature, window/air dew point, N₂ routing, actual differential pressure and purge down; design aim `T_dew <= T_coldest_surface - 5 K` prior to cooling.
5. **Fabrication and operational gate**: inspect wall thickness, mesh integrity, slicer layout, mount-load and objective clearance. No pressurization or methane operation. EHS/pressure qualification remains blocked.

**Unresolved**: Without actual objective nose/body geometry and physical measurement, no candidate can be declared collision-free. If the original V2 optical carrier and old lid interfere, redesign the carrier-to-lid mechanical joint rather than changing its optical Z height.


## Confirmed assembly separation — owner photos

The inlet and outlet connector sleeves are the **existing separately printed sleeves**. Their tested fit, geometric locations and placeholders remain unchanged. Do not merge, reposition or regenerate these as integral features of the main body.

The **V3 main-body STL contains only the printable chassis** including the elongated heat-sink receiver, not the actual aluminum water-cooling block, Marlow TEC or glass capillary. Those are added physically **after printing**, and appear only as separate reference parts in assembly CAD. The water block is 40 × 80 × 12 mm and is not the small cold block above the TEC.

The **separate aluminum 6061-T6 V2 cold block** above the TEC (approximately 40 × 40 × 4.1 mm) retains the groove, V2 lip chamfer, paired thermistor bores and split keeper arrangement. It is a machining part, not printed as the operating thermal component. A plastic dummy of it may be printed separately for dry alignment tests, without claiming thermal function. The groove must align with the glass supported by the existing two sleeves and must not carry glass preload.

No further structural changes to these parts are authorized solely by the photographs; printer slicing, physical fit, TEC preload, optical clearance, cooling performance and sealing remain unverified. Maintain PLANNING_ONLY, NONPRESSURIZED status.
