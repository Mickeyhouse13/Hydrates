# MH-100 V0.1 print-readiness report -- **FAIL**

Configuration: `pathA_T1_extended_48mm_tec-single_interposer` -- path=A, window_variant=extended_48mm, objective=50x, tec_module=single, interposer=True.

**Do not claim this assembly ready until every gate below reads PASS.** As generated, the overall verdict is **FAIL** -- do not treat this as a pass pending the items below.

## Gates

| Gate | Result | Detail |
|---|---|---|
| mesh_checks | FAIL | 14/16 parts pass. Failing: retaining_frame, enclosure_shell (see mesh_check_detail in the JSON report for the exact measured value behind each failure). |
| window_reconciliation | FAIL | Option B (docs/cooled_observed_length_decision.md): extends window_length to 48mm and reconciles visible_length to the real achieved scan_limit_frame so the lid opening grows to match (v0_print.reconciled_visible_length). Gets close to the <=2.5mm unobserved-margin rule but does NOT fully close it (4.373 mm at this objective). (4.373 mm vs 2.5 mm target) |
| enclosure_margin | PASS | docs/path_a_interposer_review.md Sec.4/6: 2.000 mm clearance per side between the lateral insulation (62.0 mm) and the internal enclosure width (66.0 mm). (2.0 mm/side remaining) |
| geometry_interference | PASS |  |
| interposer_fabrication_readiness | FAIL | docs/path_a_interposer_review.md Sec.5: no FEA, no thermal-contact verification, no fastener specification, no clamp-bridge/preload design. PROVISIONAL, geometry-only by the owner's own instruction -- this gate exists to make sure no future automated run of this module can silently start reporting PASS here without a real engineering change, not to be satisfied by this release. |
| classification_safety | PASS | every part classified (v0_classification.audit_coverage asserts this in v0_parts()); no purchased/pressure-bearing/optical/load-critical component can reach PRINT_ONLY -- print_category() routes BLOCKED/PURCHASE/MACHINE away from the combined print plate by construction. |

## What this means

- `mesh_checks` FAIL means specific PRINT_ONLY parts have a locally thin wall (below ~0.8 mm, ~2 nozzle widths) found by a sampled ray-cast estimate: currently retaining_frame, enclosure_shell (see mesh_check_detail in the JSON report, and docs/path_a_interposer_review.md Sec.6, for the exact measured value and root cause behind each). Thicken those local features, redesign the interfering geometry, or confirm a finer nozzle/resin process before printing those parts.
- `window_reconciliation` FAIL means the 48 mm extended window, even with the lid opening properly resized to match, does not fully close the repo's own <=2.5mm unobserved-length rule -- it gets close (see the margin above), not there. This is an optical-performance caveat, not a mechanical 3D-print blocker.
- `enclosure_margin` PASS: the enclosure was grown (item 3 fix, docs/path_a_interposer_review.md Sec.4/6) to give the interposer's lateral insulation 2.0 mm of real clearance per side, rather than narrowing the spreader (which would have worsened an already-marginal, submitter-flagged bolt-edge-ligament defect). This does NOT re-verify the base against the real HORIBA stage/specimen-plate footprint -- that question is still open (task #79).
- `interposer_fabrication_readiness` is FAIL by construction and always will be from this release alone: the interposer is explicitly geometry-only, per the owner's own instruction.

## Do not

- Do not fabricate `cold_spreader` as a functional thermal-contact part from this release.
- Do not install any BLOCKED_DO_NOT_PRINT part's printed envelope as, or in place of, the functional part.
- Do not change or release the high-pressure reactor design from this module -- it is untouched.
