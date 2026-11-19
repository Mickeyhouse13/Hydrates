# MH-100 Rev B — source-controlled CAD build receipt (2026-11-18 / 19 UTC)

## Completed digitally

- **Laboratory tee**: owner-supplied/identified IDEX Health & Science P-712, 1/16-in (1.5875 mm) tubing port interface, 0.50 mm nominal through-hole, PEEK, 1/4-28 flat-bottom, 2.9 uL swept volume. **No new tee purchase**. Catalog's 69-bar tee rating does not qualify the glass connection/system. Exterior tee geometry remains an ASSUMED, clearly provisional envelope.
- **Selected nonpressurized glass design**: manufacturer-selected KIMBLE 34500-99 scenario K1, ID 1.5–1.8 mm, nominal 0.20 mm wall, calculated OD 1.9–2.2 mm, length 100 mm. CAD midpoint OD 2.05 mm, with end-range clearance tests.
- **Unconnected transition**: the P-712 exit includes a **1.0-mm axial OPEN GAP** before the KIMBLE glass. The reference 1/16-in tubing is a hollow visualization stub, NOT a vendor-specified adapter or seal; its diagrammatic inner bore is not a tubing procurement specification. This prevents a false appearance of a valid glass joint.
- **Regenerated outputs**: 22 OCC-valid parts with STEP/STL exports, one GLB, a traceable source-hash manifest. See `outputs/revb/stage/`; generated output commit `d511e74f17d02dd057a17e46b0bd42bc992f0145`.
- **Automated digital verification**: `tests/test_revb_stage_clearance.py` checks no copper/PEEK interference, stack contact, manufacturer-range glass collision screen, open tee-to-glass axial gap and P-712 interface status; `tests/test_revb_export_current.py` checks output/source SHA consistency. Both suites passed in the controlled export job: https://github.com/niwamanyanoah13/Hydrates/actions/runs/44458293941
- **Automation**: `.github/workflows/revb-controlled-export.yml` automatically rebuilds source-derived Rev B STEP/STL/GLB preview artifacts on future source changes. It uploads a review artifact and commits outputs to `main` only if authoritative source did not change while running.

## Unresolved before nonpressurized functional apparatus

1. Pick a real **manufacturer-dimensioned, compatible glass-to-1/16-in transition**, obtain its part number and supported glass OD range. Current 1.0-mm open gap is explicitly unconnected.
2. Verify the glass's receiving inspection and implement physical retention/seal. The current glass cartridge and optical window geometry do not establish a real leak-tight or mechanically qualified joint.
3. Select and verify actual TEC mechanical clamp, preload, hot-side heatsink/fan (model threshold is assumption-based), independent heater and safe electrical controls.
4. Specify and verify condensation purge/dew-point limits, dry N2 routing, drainage and optical window seal.
5. Check actual HORIBA microscope objective, 532-nm Raman optical path, working distance, camera field and stage clamp clearance.
6. Perform Bambu GUI slicing on the actual printer profile, calibration coupon physical measurements and applicable NYU printer/lab checks.

## Separate mandatory methane qualification

Methane and high-pressure service are **NOT RELEASED**. The KIMBLE melting-point tube has no validated pressure service rating in this project; neither the tee's own catalog maximum nor software tests can establish one. The complete capillary, glass-to-tube transition, source/pump, tee, BPR, isolation valves, independent relief, fragment protection, detector/vent and as-built leak/proof testing require independently accepted ratings and the responsible NYU safety authority's signed approval. See `docs/qualification/QUALIFICATION_ROADMAP.md`, `EVIDENCE_REGISTER.json` (all gates open until actual evidence), and `docs/revb/glass_peek_connection_assessment.md`.

**Disposition:** digital Rev B CAD design preview **BUILT AND TARGETED-TESTED**. Not functional prototype-complete, print-certified, glass-sealed, physical equipment-qualified, or approved for methane pressurization.
