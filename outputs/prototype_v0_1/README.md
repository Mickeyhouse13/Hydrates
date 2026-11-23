# MH-100 V0.2 print package

config `pathA_T1_extended_50mm_tec-single_interposer` -- path=A (thermal_topology=T1: Path A: rail on TEC on hot block on spacers), objective=50x, tec_module=HP127_single (the real Tark Thermal Solutions CP14-127-06-L1-W4.5 single TEC (MFG P/N 56760-505, owner-supplied manufacturer datasheet) -- "HP127_single" is only this repo's internal identifier for it, kept for backward compatibility; it does NOT mean the earlier, incorrect TE Technology HP-127-1.4-1.5-74 assumption.), window_variant=extended_50mm (50.0 mm), interposer=True. Generated from source commit `f3850aa672e7` (tree had uncommitted changes at generation) -- the commit containing this exact file is necessarily a later one.

**V0 mechanical-print readiness: FAIL.** See `print_readiness_report.md` for the full, gate-by-gate, auditable PASS/FAIL report this summary is generated from -- that file, not this one, is the authoritative record. **Do not send anything in this package to fabrication: at least one gate below still reads FAIL.**

## What this package contains

1. **Only approved printable parts on the print plates** -- 0/16 PRINT_ONLY parts are both classified printable AND pass their own `mesh_checks` result. 16 part(s) currently excluded pending a mesh-check fix: base, enclosure_lid, enclosure_shell, end_bracket_inlet, end_bracket_outlet, lid_port_insert_50x, methane_feed_stub, outlet_stub_to_bpr, pressure_tap_stub, pt100_terminal_block, purge_inlet, purge_outlet, retaining_frame, tec_envelope_HP127_single, tec_terminal_block, water_feed_stub (kept as individual STLs under `PRINT_ONLY/` for review, but absent from every plate below).
2. **Individual STL files** -- one per part, under `PRINT_ONLY/stl/`, `REFERENCE_ONLY/stl/`, and `BLOCKED_DO_NOT_PRINT/stl/` (classification-separated; only `PRINT_ONLY/` parts are ever candidates for fabrication).
3. **Genuinely arranged print plates** -- `print_plates/plate_NN_<tag>.{stl,step}` (0 plate(s)): every approved part reoriented, separated with real clearance, and verified non-overlapping with an exact OCC boolean check, not a bounding-box approximation. See the `print_plate_layout` gate.
4. **Mesh checks** -- `mesh_check_detail` in `print_readiness_report.json`: watertightness, scale sanity, and thin-wall checks for every PRINT_ONLY part, with the exact measured value behind each pass or failure. See the `mesh_checks` gate.
5. **Assembly instructions** -- `assembly/assembly_manual.md` (step-by-step build) and `assembly/fit_check_form.md` (dimensional sign-off form to fill in after printing).
6. **An auditable PASS/FAIL report** -- `print_readiness_report.{json,md}`: every gate computed and shown with its own detail, not just asserted; two independent verdicts (`v0_mechanical_print_pass`, `v1_interposer_fabrication_pass`) so an intentionally-unqualified functional component can never silently invalidate an otherwise safe nonfunctional dummy, or vice versa.

7. **Complete mechanical fit-check dummy set** -- MACHINE-class geometry-only substitutes in `FIT_CHECK_DUMMIES/`. They remain REFERENCE_ONLY in the engineering BOM and are on separate explicitly labeled plates ONLY when their mesh checks pass.

## Do not

- Do not treat this README as the authoritative report -- `print_readiness_report.md` is; this file is only an index.
- Do not send `print_plates/*.stl` to a printer until `printer_specific_validation` PASSes with the owner's own real printer profile, even once every other gate reads PASS.
- Do not print any part listed as excluded above, from its individual STL or otherwise, until its mesh_checks failure is fixed and this package is regenerated.
- Do not fabricate the Path A interposer (`cold_spreader`) as a functional part from this package -- `v1_interposer_fabrication_pass` is FAIL by construction; it is a geometry-only concept.

