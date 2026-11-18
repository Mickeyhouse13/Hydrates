# MH-100 V0.2 universal print package

Generated 2026-11-18T21:59:39+00:00 from commit `9015587176959c7e9d083b36d93eae5931eb5fac`, re-packaging the independently re-verified outputs/prototype_v0_1/ files (see `../../docs/V0.2_independent_audit_report.md` for the Phase 1 audit this follows).

- `UNIVERSAL_STL/` -- printer-independent STL, one per approved part.
- `STEP_REFERENCE/` -- matching authoritative (exact, non-tessellated) geometry.
- `BAMBU_STUDIO/`, `OTHER_SLICERS/` -- preparation notes only; no slicer compatibility is claimed (see `cross_slicer_compatibility_matrix.md`: every slicer is NOT TESTED).
- `MANIFEST_V0.2.json` -- file hashes, source commit, config, exclusions.
- `per_part_mesh_and_dimension_report.json` -- independent (trimesh-based) mesh-integrity and dimensional re-check per part.
- `cross_slicer_compatibility_matrix.{csv,md}` -- honest NOT TESTED matrix.
- `FIT_CHECK_DUMMIES/` -- separate MACHINE-category nonfunctional print substitutes; never actual thermal, pressure, optical or preload hardware.
- `ASSEMBLY_INSTRUCTIONS/` -- current assembly manual and fit-check form.
- `V0_mechanical_print_PASS_FAIL.json`, `V1_functional_fabrication_PASS_FAIL.json` -- separate PASS/FAIL reports, as required.

Current mesh-check exclusions: NONE. See the current generated V0 mechanical gate report rather than the old Phase-1 audit for current revision status. **Pressure-system fabrication is not authorized by this package.**
