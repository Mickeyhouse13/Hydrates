# MH-100 V0.2 — independent print-only repair candidate

**Scope:** unpressurized, room-temperature geometry and microscope-fit mockup only. The proposed source fixes are on branch fix/v02-print-mockup-20261118. This is NOT a newly generated or measured PASS verdict. The base branch's generated output reports must be regenerated.

## Root causes and source-level candidate repairs

1. **PT100 gland vs lid O-ring groove (previous minimum about 0.0999 mm):** The old straight cable and enclosure hole were centered at the actual rail sensor height. The optional Params.pt100_v0_exit_drop_mm now lowers only the mockup's external cable exit by 3 mm, leaving the three copper-rail PT100 sensing locations untouched. Nonfunctional elbow envelopes and deeper insulation relief make the new exit geometrically explicit. Recompute remaining shell wall thickness and check new interference. **Actual cable bend radius, gland seal and strain relief remain unverified.** Default is 0 mm on the authoritative non-V0 geometry; the selected interposer V0 configuration opts in.
2. **Retaining frame's 0.646 mm integral overhanging glass lip:** Rather than raise the stack into the Olympus objective envelope or change the glass thickness without supplier data, the V0 print-specific geometry removes the fragile lip. The result is an **open-top inspection ring**, preserving outside geometry and the rail datum for an *unpressurized fit-check only*. It **cannot retain actual glass**, certify a functional optical seal or constitute a finished window. Functional V1 retention must be separately designed.
3. **Missing full-stack plastic mockups of MACHINE components:** The new v0_2_fit_check.py exports safe-to-mock-up MACHINE parts to a separate FIT_CHECK_DUMMIES directory, with per-part STL/STEP, classification labels, mesh checks and separate plate layouts. It **does not** change MACHINE to PRINTABLE, export PURCHASE/BLOCKED components as printable, or authorize pressure, heat transfer, preload or glass function. Dummy plates exclude failing meshes.
4. **Fail-closed gate:** v0_1_release.print_readiness_report() now includes fit_dummy_mesh_checks in the V0 mechanical-print gates. The actual printer profile and slicer-preview requirement remain unchanged. V1 functional-fabrication readiness remains independent and FAIL until qualified.

## Required independent acceptance work

- Regenerate all release outputs from these source changes and independently run the existing CadQuery/OCC assembly and trimesh checks.
- Confirm the revised enclosure shell and inspection ring pass the **unchanged** 0.8 mm mesh minimum-wall criterion; inspect actual problematic features, not only sampling.
- Check all dummy mesh results, layout, dimensions and complete physical assembly parts inventory.
- Print a real, accurately sized purchased dummy capillary rod; an FDM rail dummy cannot validate the sub-0.5 mm real capillary groove.
- Open the regenerated files in the owner's exact Bambu Lab printer profile in Bambu Studio; inspect the per-layer preview, supports, perimeters and dimensional scale. Record slicer version, nozzle, material and model. Other slicers remain NOT TESTED until actually run.
- Measure the real HORIBA microscope specimen plate and clearance before declaring physical fit.
- Do NOT turn V1 thermal/preload/methane-pressure/glass-retention gates to PASS on the basis of these dummies.

**Source changes alone cannot substitute for physical slicing and fitting. This branch is a print-repair candidate, not a fabrication approval.**
