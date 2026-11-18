# UNIVERSAL_STL

One standard binary STL per printable component, printer-independent mesh geometry only -- no machine-specific supports, G-code, or proprietary printer settings embedded. Units are millimeters (STL itself stores no unit; this is documented here and in the manifest because the format cannot carry it). Naming: `<part_name>_V0.2.stl`; the revision/commit each file was generated from is in `print_manifest_hashed.csv` and `MANIFEST_V0.2.json` in this package's root.

These files are byte-identical to the independently re-verified files in `outputs/prototype_v0_1/PRINT_ONLY/stl/` (see `docs/V0.2_independent_audit_report.md`) -- this folder re-packages them under the owner-requested universal-deliverable layout; it does not re-export or alter the geometry.

`retaining_frame` and `enclosure_shell` are deliberately NOT included here -- both remain mesh-check FAIL (thin-wall) and are not approved for print; see `V0_mechanical_print_PASS_FAIL.json` and `docs/path_a_interposer_review.md` Sec.6 for why each is left to an owner decision rather than a blind CAD change.
