# MH-100 V0.1 print-readiness report

config `pathA_T1_extended_50mm_tec-single_interposer` -- path=A (thermal_topology=T1: Path A: rail on TEC on hot block on spacers), objective=50x, tec_module=HP127_single (the real Tark Thermal Solutions CP14-127-06-L1-W4.5 single TEC (MFG P/N 56760-505, owner-supplied manufacturer datasheet) -- "HP127_single" is only this repo's internal identifier for it, kept for backward compatibility; it does NOT mean the earlier, incorrect TE Technology HP-127-1.4-1.5-74 assumption.), window_variant=extended_50mm (50.0 mm), interposer=True. Generated from source commit `72d07969021f` (tree had uncommitted changes at generation) -- the commit containing this exact file is necessarily a later one.

## V0 mechanical-print readiness -- **FAIL**

Can the PRINT_ONLY nonfunctional dummy/mockup parts, and the printed enclosure/lid/frame geometry around them, be safely fabricated and fit together as specified? **Do not claim this package ready to print until every gate below reads PASS.** As generated, this verdict is **FAIL**.

| Gate | Result | Detail |
|---|---|---|
| mesh_checks | FAIL | 14/16 parts pass. Failing: retaining_frame, enclosure_shell (see mesh_check_detail in the JSON report for the exact measured value behind each failure). |
| window_reconciliation | PASS | Option B (docs/cooled_observed_length_decision.md): window_length=50.0mm, reconciling visible_length to the real achieved scan_limit_frame so the lid opening grows to match (v0_print.reconciled_visible_length). Meets the <=2.5mm unobserved-margin rule (2.373 mm at this objective). (2.373 mm vs 2.5 mm target) |
| enclosure_margin | PASS | docs/path_a_interposer_review.md Sec.4/6: 2.000 mm clearance per side between the lateral insulation (62.0 mm) and the internal enclosure width (66.0 mm). (2.0 mm/side remaining) |
| geometry_interference | PASS |  |
| classification_safety | PASS | every part classified (v0_classification.audit_coverage asserts this in v0_parts()); no purchased/pressure-bearing/optical/load-critical component can reach PRINT_ONLY -- print_category() routes BLOCKED/PURCHASE/MACHINE away from the combined print plate by construction. |
| printer_specific_validation | FAIL | No owner-supplied printer profile yet. Before print approval, the owner must supply: (1) the actual printer model, (2) the actual nozzle diameter/material (FDM) or resin/layer process (resin), (3) the actual build-volume dimensions in mm, (4) the actual print material, and (5) confirmation that the real arranged print-plate STL(s) were loaded in the real slicer and visually checked for fit/orientation/support -- see v0_1_mesh_checks.PrinterProfile and OWNER_PRINTER_PROFILE in this module. The build_plate_fit sub-check inside mesh_checks above uses v0_1_mesh_checks.PRINTER_VOLUME_MM, a clearly labeled PLACEHOLDER desktop-FDM volume -- it is informative only and does not satisfy this gate. |
| print_plate_layout | PASS | 2 plate(s), 16 parts placed, 0 overlap failure(s) (exact OCC boolean check, not a bbox approximation), 0 part(s) too tall for the build volume after reorientation. Build volume used: [220.0, 220.0, 250.0] mm (PLACEHOLDER -- see printer_specific_validation above). This confirms the arrangement is GEOMETRICALLY genuine (every part actually placed at Z=0 with real part-to-part and bed-edge clearance, verified non-overlapping) -- it does NOT by itself mean a real slicer has reviewed it; that is printer_specific_validation's slicer_preview_confirmed, a separate requirement. |

## V1 functional-interposer fabrication readiness -- **FAIL**

Is the Path A interposer (`cold_spreader`) ready to fabricate and use as a REAL, functional, thermal/preload-bearing part -- as opposed to a geometry-only concept? **This verdict is reported separately from, and never gates, the V0 mechanical-print verdict above** (V0.2 item 5, owner instruction, 2026-11-17: an intentionally unqualified functional component must not automatically invalidate an otherwise safe nonfunctional dummy). As generated, this verdict is **FAIL**, and will remain FAIL from this release alone by construction (see below).

| Gate | Result | Detail |
|---|---|---|
| interposer_fabrication_readiness | FAIL | docs/path_a_interposer_review.md Sec.5: no FEA, no thermal-contact verification, no fastener specification, no clamp-bridge/preload design. PROVISIONAL, geometry-only by the owner's own instruction -- this gate exists to make sure no future automated run of this module can silently start reporting PASS here without a real engineering change, not to be satisfied by this release. |

## What this means

- `mesh_checks` FAIL means specific PRINT_ONLY parts have a locally thin wall (below ~0.8 mm, ~2 nozzle widths) found by a sampled ray-cast estimate: currently retaining_frame, enclosure_shell (see mesh_check_detail in the JSON report, and docs/path_a_interposer_review.md Sec.6, for the exact measured value and root cause behind each). Thicken those local features, redesign the interfering geometry, or confirm a finer nozzle/resin process before printing those parts.
- `window_reconciliation` PASS: growing the window to 50 mm (item 4 fix, docs/cooled_observed_length_decision.md Sec.5) closes the <=2.5mm unobserved-length rule (2.373 mm), verified against the real vignetting formula, not assumed.
- `enclosure_margin` PASS: the enclosure was grown (item 3 fix, docs/path_a_interposer_review.md Sec.4/6) to give the interposer's lateral insulation 2.0 mm of real clearance per side, rather than narrowing the spreader (which would have worsened an already-marginal, submitter-flagged bolt-edge-ligament defect). This does NOT re-verify the base against the real HORIBA stage/specimen-plate footprint -- that question is still open (task #79).
- `interposer_fabrication_readiness` is FAIL by construction and always will be from this release alone: the interposer is explicitly geometry-only, per the owner's own instruction.
- `printer_specific_validation` FAIL means no real printer has been confirmed yet: this release does not know what machine, process, material, or build volume it will actually be printed on, and the real arranged print-plate STL(s) have not been checked in a real slicer. Print approval cannot be genuine until the owner supplies this (see v0_1_release.OWNER_PRINTER_PROFILE / v0_1_mesh_checks.PrinterProfile) -- the PLACEHOLDER build_plate_fit sub-check inside `mesh_checks` above is informational only and does not stand in for it (V0.2 item 6, owner instruction).
- `print_plate_layout` PASS: 2 genuinely arranged plate(s) (`outputs/prototype_v0_1/print_plates/plate_NN_<tag>.{stl,step}`) -- every PRINT_ONLY part actually reoriented and translated onto Z=0 with real part-to-part/bed-edge clearance, verified with an exact OCC boolean check (0 overlaps), against the PLACEHOLDER build volume [220.0, 220.0, 250.0] mm. This replaces the old `MH100_V0_1_print_only_parts_ASSEMBLY_COORDINATES_NOT_A_PRINT_PLATE.stl` (kept only as a reference mesh, renamed so it can't be mistaken for an arrangement) as the actual file to hand a slicer. PASS here is a GEOMETRY guarantee only -- it does not mean a real slicer has reviewed these specific files; that is still `printer_specific_validation`'s own slicer_preview_confirmed.

## Do not

- Do not fabricate `cold_spreader` as a functional thermal-contact part from this release.
- Do not install any BLOCKED_DO_NOT_PRINT part's printed envelope as, or in place of, the functional part.
- Do not change or release the high-pressure reactor design from this module -- it is untouched.
- Do not treat the PLACEHOLDER build_plate_fit sub-check inside `mesh_checks` as printer-specific validation -- see `printer_specific_validation` above, which is the real gate (V0.2 item 6).
- Do not send `MH100_V0_1_print_only_parts_ASSEMBLY_COORDINATES_NOT_A_PRINT_PLATE.stl` to a slicer or a printer -- its name says why; use `print_plates/plate_NN_<tag>.stl` instead (V0.2 item 1), and even those still need `printer_specific_validation`'s real slicer preview before fabrication.
