# MH-100 design baseline and software integration source-of-truth

This document reconciles **two different configurations** that older files described together.

## Configurations

**V0.2 nonfunctional geometry mockup** is the authoritative selected *print research* package in outputs/prototype_v0_2/BAMBU_HANDOFF/MANIFEST_V0.2.json: path A, 50x objective insert, extended_50mm window, single TEC reference and interposer. It has 16 universal STLs. It is NOT a mechanical/thermal/pressure/optical functional release; objective 50x has not been physically validated. The filename tec_envelope_HP127_single is a legacy INTERNAL CAD envelope and is not documentation that an HP-127 module is actually installed or selected. The previously reported TE module is a Tark CP14-127-06-L1-W4.5 candidate; installed module, compression, cold/hot contact and power controls still require verification.

**Rev A engineering comparison** is a separate parametric development model (T2 PEEK-isolated cartridge, 10x MPlanN primary, 50x provisional) in src/mh100/cad/parameters.py and docs/MH100_component_schedule.md. The Rev A component schedule lists ZERO fully modeled groups, 15 awaiting validation, 20 envelopes and 14 not modeled. It is NOT the same as the selected V0.2 print handoff. There is no approved merger that converts the V0.2 print files into a Rev A pressure reactor.

**Unresolved generator mismatch:** the V0.2 generated fit form still says "drop-fit each of 3 dummies" although V0.2 is single-TEC. The source is src/mh100/cad/v0_assembly.py and the tracked repair is issue #4. Do not release physical inspection based on this erroneous row. Fix generator and regenerate all hash-controlled package files; merely editing the generated form would break evidence-hash traceability.

**Legacy branch label:** an archived, hash-controlled README_START_HERE.md within the 2026-11-18 Bambu handoff still names review/tubing-humidity-reconcile. This is its historical generation label, NOT an active branch or source instruction. The ONLY active branch is main; future regeneration must update source and original-hash manifest together. Do not mutate a source-hashed artifact alone.

## What "end-to-end" means

For an independently supported **software-only demonstration**, all paths must work on main without requiring methane:
1. Generate SIMULATION or REPLAY values with provenance and calibration flags.
2. Serve them through the FastAPI REST and WebSocket routes, and display valid canonical channel names and units in React.
3. Start a run, actually record data to disk, stop, and export numeric CSV + per-sample provenance and timestamps.
4. Build frontend TypeScript, lint, unit tests and Python/physics tests in GitHub Actions; fail on incompatible contracts.
5. Test optional read-only file bridges against a synthetic exported CSV/Raman/image folder; NEVER call synthetic data physical measurements.
6. Keep auth and hardware control independent: dashboard never issues pressure/pump/TEC/laser actuation, and simulated measurements cannot be silently promoted to LIVE.

For **real laboratory end-to-end acquisition**, additional, uncompleted verification is needed: owner-confirmed NI module wiring and LabVIEW export rows, actual LabSpec Raman TXT and image exports, physical camera calibration, controller nameplate/COM port, ISCO status protocol and line ownership, and measured timestamps/latencies/hardware synchronization. A green software CI run does not close those conditions.

For **hardware and methane engineering release**, additional, independent fabrication, glass-retention/TEC, thermal/optical and PB-01..PB-08 EHS gates are mandatory. The dry nitrogen enclosure is NEVER a methane pressure vessel. No pressure value or test pressure has been approved.

See docs/qualification/EVIDENCE_REGISTER.json, docs/qualification/QUALIFICATION_ROADMAP.md and GitHub issues #4–#7.

## Handoff policy

Do not create new experimental feature branches while this project uses its one-branch consolidation policy. All reviewed source, CI evidence, commissioning templates and documentation should remain on main. No tool or assistant-generated statement counts as a real NYU approval.
