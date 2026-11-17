# MH-100 V0.1 print-readiness report

Configuration: `pathA_T1_extended_50mm_tec-single_interposer` -- path=A, window_variant=extended_50mm, objective=50x, tec_module=single, interposer=True.

## V0 mechanical-print readiness -- **FAIL**

Can the PRINT_ONLY nonfunctional dummy/mockup parts, and the printed enclosure/lid/frame geometry around them, be safely fabricated and fit together as specified? **Do not claim this package ready to print until every gate below reads PASS.** As generated, this verdict is **FAIL**.

| Gate | Result | Detail |
|---|---|---|
| mesh_checks | FAIL | 14/16 parts pass. Failing: retaining_frame, enclosure_shell (see mesh_check_detail in the JSON report for the exact measured value behind each failure). |
| window_reconciliation | PASS | Option B (docs/cooled_observed_length_decision.md): window_length=50.0mm, reconciling visible_length to the real achieved scan_limit_frame so the lid opening grows to match (v0_print.reconciled_visible_length). Meets the <=2.5mm unobserved-margin rule (2.373 mm at this objective). (2.373 mm vs 2.5 mm target) |
| enclosure_margin | PASS | docs/path_a_interposer_review.md Sec.4/6: 2.000 mm clearance per side between the lateral insulation (62.0 mm) and the internal enclosure width (66.0 mm). (2.0 mm/side remaining) |
| geometry_interference | PASS |  |
| classification_safety | PASS | every part classified (v0_classification.audit_coverage asserts this in v0_parts()); no purchased/pressure-bearing/optical/load-critical component can reach PRINT_ONLY -- print_category() routes BLOCKED/PURCHASE/MACHINE away from the combined print plate by construction. |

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

## Do not

- Do not fabricate `cold_spreader` as a functional thermal-contact part from this release.
- Do not install any BLOCKED_DO_NOT_PRINT part's printed envelope as, or in place of, the functional part.
- Do not change or release the high-pressure reactor design from this module -- it is untouched.
