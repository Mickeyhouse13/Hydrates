# MH-100 V0.2 universal print package

Generated 2026-11-18T03:14:27+00:00 from commit `56090fa18efadffb614b0e0aaea8b15209969a5c`, re-packaging the independently re-verified outputs/prototype_v0_1/ files (see `../../docs/V0.2_independent_audit_report.md` for the Phase 1 audit this follows).

- `UNIVERSAL_STL/` -- printer-independent STL, one per approved part.
- `STEP_REFERENCE/` -- matching authoritative (exact, non-tessellated) geometry.
- `BAMBU_STUDIO/`, `OTHER_SLICERS/` -- preparation notes only; no slicer compatibility is claimed (see `cross_slicer_compatibility_matrix.md`: every slicer is NOT TESTED).
- `MANIFEST_V0.2.json` -- file hashes, source commit, config, exclusions.
- `per_part_mesh_and_dimension_report.json` -- independent (trimesh-based) mesh-integrity and dimensional re-check per part.
- `cross_slicer_compatibility_matrix.{csv,md}` -- honest NOT TESTED matrix.
- `ASSEMBLY_INSTRUCTIONS/` -- current assembly manual and fit-check form.
- `V0_mechanical_print_PASS_FAIL.json`, `V1_functional_fabrication_PASS_FAIL.json` -- separate PASS/FAIL reports, as required.

**`retaining_frame` and `enclosure_shell` are not in UNIVERSAL_STL/.** Both remain mesh-check FAIL. Neither is a blind CAD-change candidate -- see `docs/path_a_interposer_review.md` Sec.6 and `docs/V0.2_independent_audit_report.md` Part 3 for the fully-documented reasons and the owner-decision options for each. **Pressure-system fabrication is not authorized by this package.**
