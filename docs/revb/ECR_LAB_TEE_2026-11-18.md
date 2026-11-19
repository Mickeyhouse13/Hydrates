# Rev B ECR — owner-supplied IDEX P-712 laboratory T-junction

**Decision (2026-11-18):** The owner supplied a photograph, Chrom Tech product listing, and P-712 catalog specifications for the T-junction already available in the laboratory. This **identifies the design-selected tee as IDEX Health & Science / Upchurch P-712**. It supersedes the earlier provisional instruction to replace the P-712 with an unknown tee. **Use the existing lab unit; do not add a new P-712 purchase to the BOM.**

This is an **identification and published-specification update**, not independent authentication of the lab item's marking, a manufacturer-certified exterior solid model, or pressure-system release.

## Manufacturer/catalog basis for the selected P-712

| Property | Published value | CAD treatment |
|---|---|---|
| Material | PEEK | Known material |
| Configuration | Three-port tee, 1/4-28 **flat-bottom** ports | Known port type; −X water, +Y gas, +X mixed outlet are project orientation only |
| Nominal mating tubing outside diameter | **1/16 in = 1.5875 mm** | Known interface size on all three ports |
| Internal through-hole | **0.020 in ≈ 0.50 mm** | Known flow-bore specification |
| Swept volume | **2.9 µL** | Catalog figure, not total connection dead volume |
| Catalog maximum pressure | **1,000 psi (69 bar)** | Component catalog rating only; not allowable methane system pressure |
| Included fittings | **Three XP-235** nuts (catalog) | Confirm actual ferrules/seals and lab-installed nuts |
| Exterior body, boss, nut reach, mounting-hole positions and tolerance | Not established by the linked specs/screenshots | **ASSUMED CAD envelope**, not vendor-dimensioned or physically verified |

**Source:** owner-supplied Chrom Tech listing:
https://chromtech.com/p-712-tee-assembly-14-28-116in-peek-020-thru-h
Manufacturer catalog reproduced/distributed as *IDEX 2024 Connectors Update*:
https://biotechfluidics.com/wp-content/uploads/2024/06/IDEX_2024_Connectors_update_2.1.pdf

Do not mistake a product marketing image for a dimensioned drawing; replace exterior dimensions only with an IDEX drawing, if available, or with explicit measured values later. **Manufacturer-published glass and tee interface dimensions remain the preliminary design basis; receiving inspections are later acceptance checks.**

## Active Rev B fluid path and interface hold

Independent methane and water lines connect to the P-712 tee; the mixed outlet leads via a separately selected commercial tubing/transition assembly to the KIMBLE 34500-99 glass in the custom MH-100 thermal stage. The KIMBLE manufacturer-selected K1 range is 1.5–1.8 mm ID, nominal 0.20 mm wall, **1.9–2.2 mm OD**, 100 mm length.

**Direct connection is geometrically unsupported:** the 1.5875 mm P-712 tubing port does not mate directly to 1.9–2.2 mm OD glass. The `cots_connection_transition` remains **ILLUSTRATIVE ONLY** until its actual commercial part number, seal method, wetted materials, fit drawing and qualification are supplied. Do not silently choose a 1/8-in P-713 or drill/rework the P-712.

The current source `src/mh100/cad/capillary.py::idex_p712_tee` and `src/mh100/cad/revb_stage.py` already include an IDEX P-712 **surrogate** tee with known interface specs and assumed exterior geometry. Retain it as the designated lab tee; do not claim exterior collision certification. Regenerate derived CAD/render/BOM only when the underlying geometry changes, with source/hash traceability. No duplicate tee should appear in procurement.

## Qualification

Preliminary CAD and authorized nonhazardous **unpressurized** fit work may progress from the catalog dimensions. **Pressure operation, especially methane, remains blocked** pending manufacturer-supported glass sealing, assembled pressure boundary, independent overpressure protection, hazard study, facility-approved proof/leak testing and written institutional authorization. The tee's own 69 bar rating does NOT rate the glass, connector transition or entire reactor. The environmental nitrogen housing is not a methane pressure vessel.

Reference: `docs/revb/rev_b_decision_report.md`, `docs/qualification/EVIDENCE_REGISTER.json`, `docs/qualification/QUALIFICATION_ROADMAP.md`.
