# MH-100 Rev B — Fluidic integration schematic and BOM provenance

**Design only · illustration only · no pressurized operation.**

## P&ID-like functional flow (not a construction or pressure drawing)

```
 Nonhazardous test gas (initial testing) --> [flow source] --┐
                                                            v
 Water --------------------------------> [metering] ------> [EXISTING LAB IDEX P-712]
                                                            |
                                                            v
                                             [1/16-inch OD REFERENCE STUB] -- 1 mm OPEN GAP -- [KIMBLE 100 mm GLASS]
                                                                                              [custom thermal stage]
                                                                                                       |
                                                                  [outlet connection NOT SPECIFIED] --> [nonpressurized waste]
```

* The **1 mm open gap is intentionally unconnected**. No COTS glass-to-1/16-inch seal has been selected. The IDEX P-712 is the existing laboratory tee, not an item to repurchase. A vendor-listed VICI Jour JR-0680 1/16-inch-to-2-mm reducing union is **research only**: manufacturer describes polymeric tubing, so compatibility with variable-OD fragile borosilicate glass is not confirmed. No continuous flow, hydraulic sealing or pressure operation is claimed by this drawing. Use only institutionally permitted nonhazardous/unpressurized dry-fit studies until an actual compatible fitting is selected.

The methane and pressurized-outlet components in the original concept are research *future states*, not connected operating instructions.

## Fluidic reference

P-712 flow bore is 0.50 mm. KIMBLE K1 ID 1.5–1.8 mm increases flow area by **9.0–12.96×** relative to the Tee hole. This is not a two-phase flow-pattern prediction. For L=100 mm, internal capillary liquid volume 176.7–254.5 µL, excluding Tee and connectors. The P-712 swept volume catalog value is 2.9 µL; *total* dead volume remains UNKNOWN because the commercial glass transition is not selected.

All nominal residence time charts must label them **liquid-only** and avoid using methane flows, pressure safety claims, or two-phase pressure-drop correlations without validated boundary conditions.

## Mechanical and thermal interface boundaries

- Mixer sits outside the cold observation region for service access.
- Capillary is centered on the optical axis; actual clearance and laser/view compatibility remain to be tested.
- COTS connector geometry does not control custom-stage dimensions until a real part is purchased.
- Commercial Tee exterior in CAD is a provisional envelope.
- Glass OD is manufacturer-derived 1.9–2.2 mm (reference midpoint 2.05 mm), not independently measured.
- Model predicts rail-fluid offset 0.118 K and TEC hot-side heat 2.21 W; both depend on unmeasured thermal boundary assumptions.
- Commercial sink/fan, electrical heat actuation, clamp force, window seals, and dewpoint/purge design remain open.

## Artifact inventory

- `docs/revb/rev_b_bom.csv` — provisional structured parts list with procurement/qualification classifications.
- `src/mh100/calculations/revb_fluidics.py` — liquid-only reference calculations and Tee expansion ratio.
- `src/mh100/cad/revb_stage.py` — proposed custom stage geometry.
- `docs/revb/thermal_stage_report.md` — thermal model snapshot.
- `engineering-portal/index.html` — read-only browser view, not laboratory control.

## Gate logic

**CAD implemented ≠ measured assembly fit ≠ pressure-qualified apparatus.** No pressurized methane tests with KIMBLE melting-point glass unless a separate pressure-rated assembly is designed, independently qualified, and approved.
