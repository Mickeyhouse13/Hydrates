# Independent V0.2 print-candidate validation — 2026-11-18

**Evidence:** GitHub Actions run 44231130923, draft pull request #1, actual generated artifact downloaded and inspected independently. This is **NOT** a physical printer approval.

## Checked results on the actual generated files

- Universal-STL package: **16/16** STL meshes are watertight, consistently wound, single connected shells and have positive volume, verified with a separate local trimesh load.
- MACHINE-class printed-envelope dummies (FIT_CHECK_DUMMIES): **12/12** satisfy the same mesh checks and are separately classified as **nonfunctional**.
- MANIFEST_V0.2.json SHA-256 entries: **58/58** were checked against the actual files and matched.
- Current sampled minimum thickness, retaining_frame: **1.1507 mm** (old geometry 0.6458 mm; 0.8 mm gate unchanged). This is a V0-only OPEN-TOP, NONRETENTIVE inspection frame, **not** a usable glass retainer.
- Current sampled minimum thickness, enclosure_shell: **1.3999 mm** (old problematic PT100/upper O-ring-groove web about 0.10 mm).
- Current sampled minimum thickness, lid_port_insert_50x: **0.9999 mm**.
- Real generated V0 gates: geometry mesh PASS, dummy mesh PASS, window reconciliation PASS, enclosure clearance PASS, modeled interference PASS, classification safety PASS, geometric print-plate arrangement PASS; **printer_specific_validation FAIL**.
- Real generated V1 functional-fabrication report: **FAIL** by design. No thermal-contact/preload/pressure qualification is implied.
- The source-revision CAD stale gate previously failed on the PR because committed Rev A CAD outputs had not been regenerated. The independent workflow subsequently regenerated and committed the 393 current authoritative CAD outputs on the isolated PR branch rather than bypassing the stale check.

## Acceptance remains open

- Bambu Studio on the owner's actual Bambu printer model, material, nozzle and available build volume; inspect real sliced layer/toolpath preview and record the slicer version and settings.
- Physical microscope-stage/base clearance, port gland routing, actual cable bend/strain relief, and an assembly fit check.
- Optical glass retention remains *unresolved* for V1: the 3D printable V0 inspection frame intentionally has no retaining lip.
- Real fused-silica microcapillary, methane pressure interface, TEC thermal/load paths, and safety qualification are entirely excluded from this V0 print release.

**Conclusion:** 16 universal part meshes and 12 geometry-only machine-part mockups are now technically validated as meshes, but the overall V0 print-release gate remains correctly FAIL until printer-specific verification. Neither a generic standard STL nor a watertight mesh guarantees printability across all machines.
