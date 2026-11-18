# MH-100 V0.2: independent slicer smoke validation

A new GitHub Actions workflow uses an actual PrusaSlicer command-line slicer on
Ubuntu 24.04. It independently parses 16 universal STL files and the 80 × 32 × 4 mm
calibration coupon with a GENERIC 0.4 mm nozzle and 0.2 mm layers.

The script records the source-file SHA-256, PrusaSlicer version, exit codes and
whether any XY extrusion toolpaths were generated. Its temporary G-code is
deleted automatically; no machine-specific G-code is released. The workflow
uploads an auditable CSV/JSON report and fails if any file cannot be sliced.

**IMPORTANT:** CLI toolpath generation is not a Bambu Studio GUI layer-preview
check. It does not establish that openings, notches, walls or grooves survive;
it does not validate supports, bridges, fit, material shrinkage, dimensional
accuracy, nozzle calibration, resin process, machine bed limits or the actual
NYU Bambu model. Those remain NOT TESTED, as do the physical coupon and HORIBA
microscope-fit measurements.

The test checks only the 16 UNIVERSAL_STL files and the coupon. The 12 MACHINE
dummy STLs and seven generic unsliced arranged plates are separately preserved
and are not claimed as sliced by this new workflow.

**Release restrictions:** V0 nonfunctional mechanical print approval remains
PENDING. V1 methane pressure, optical glass retention, TEC and cooling readiness
remain BLOCKED. No printed component is approved for methane containment.

Workflow: .github/workflows/v02-independent-slicer.yml
Test script: scripts/validate_prusaslicer_cli.py
Physical acceptance checklist: GitHub Issue #4

## Verified CI execution — 18 November 2026

- Source revision: `a865faac1e45d7cc115ea408ccb73a8ff4f2615b` on `main`.
- Workflow: https://github.com/niwamanyanoah13/Hydrates/actions/runs/44370046888 — **SUCCESS**.
- Engine identified by its CLI help header: `PrusaSlicer-2.7.2+UNKNOWN` (Ubuntu 24.04 apt package).
- **17/17 CLI toolpaths generated:** 16 universal V0.2 STL meshes plus one FDM calibration coupon. The workflow log records each input.
- GitHub Actions artifact: https://github.com/niwamanyanoah13/Hydrates/actions/runs/44370046888/artifacts/14457004717 (CSV/JSON evidence; GitHub artifact retention initially 30 days).
- **Limitations:** these are generic CLI toolpath smoke-test successes only. No visual layer inspection, per-hole/per-slot dimensional preservation, real Bambu Studio profile, calibration measurements, HORIBA microscope fit, functional seal/optics/TEC testing or methane pressure validation was performed. The V0 physical print release remains PENDING and V1 remains BLOCKED.

The earlier failed run 44369801162 was a version-flag incompatibility (`--version` unsupported by the packaged CLI), **not an STL geometry defect**. It was corrected in the tested source revision.
