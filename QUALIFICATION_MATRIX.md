# MH-100 qualification matrix for the customized stage

Audit date: 2026-11-20

Policy: fail closed. A digital model, test, render, slicer result, or web page cannot approve physical fabrication, optical performance, thermal performance, a pressure boundary, or methane operation.

## 1. Current gate state

| Gate | Current state | Evidence present | Evidence still required | Approval owner |
|---|---|---|---|---|
| Repository/history baseline | PASS for inventory only | Clean fast-forward to `94bcba3`; branches/PRs/issues audited | Review and commit this documentation increment | Project owner/reviewer |
| PlatformV5 digital integrity | PASS for mesh inspection only | SHA-256, envelope, triangle/vertex count, watertight/manifold checks | Physical dimensions, interface identification and dry fit record | Mechanical reviewer/lab owner |
| V0-BAMBU-GUI | OPEN | Generic packages and CLI evidence | Actual printer/profile GUI inspection, native project/screenshots | Designated print reviewer |
| V0-COUPON-MEASURED | OPEN | Coupon CAD/template | Printed measurements, uncertainty, photos and signoff | Designated print reviewer |
| V0-HORIBA-FIT | OPEN | CAD envelopes and user-reported PlatformV5 fit | Actual HORIBA dimensions, objective/lower-optics sweeps and dry fit | Microscope owner/reviewer |
| V1-GLASS-RETENTION | OPEN | Concept cartridges/covers | Engineered retention, seal/fastener design and physical tests | Mechanical/optical reviewer |
| V1-TEC-PRELOAD | OPEN | TEC envelopes and analytical load paths | Exact module/datasheet, machined load path, measured clamp force | Thermal/mechanical reviewer |
| V1-THERMAL | OPEN | Analytical cooling/heating/humidity models | Nonpressurized reference thermometry, mapping, stability, hot-side, dew-point and fault tests | Thermal/electrical reviewer |
| V1-OPTICAL-RAMAN | OPEN | Objective/window envelopes and optical calculations | 532 nm compatibility, clearance, FOV/video, Raman signal and calibration on installed system | Raman/microscope owner |
| Software unit/contract tests | PARTIAL | Fail-closed evidence script plus `tests/test_qualification_evidence_gate.py`: 4 passed locally | Recreate pinned environments and execute the complete root/backend/frontend/browser/CAD suite | Software reviewer |
| LIVE acquisition | OPEN | Read-only adapters and tests with synthetic fixtures | Installed-instrument commissioning, raw evidence and timebase study | Instrument owners/software reviewer |
| PB-01 capillary rating | OPEN | Supplier dimensions only | Manufacturer pressure/service qualification for exact capillary and conditions | Pressure-boundary engineer |
| PB-02 rated assembled components | OPEN | Several component candidates/specifications | Complete exact BOM, compatible seals and ratings for the entire wetted path | Pressure-boundary engineer |
| PB-03 MAWP/relief | OPEN | No accepted system value | Independent MAWP and mechanical relief/trip design | Pressure-boundary engineer/EHS |
| PB-04 hazard review | OPEN | Hazard topics documented | Facility HAZOP/failure review for plug, expansion, escape, fracture and faults | NYU lab safety/EHS |
| PB-05 proof/leak test | OPEN | No physical reactor evidence | Approved procedure, calibrated instruments, witnessed as-built results | NYU lab safety/EHS |
| PB-06 modes/valves/relief paths | OPEN | Concept schematics | Independent review of every operating/isolation/stopped-flow state | Pressure-boundary engineer/EHS |
| PB-07 detection/vent/containment | OPEN | Requirements only | Reviewed methane detection, E-stop, vent, inventory limit and fragment containment | NYU lab safety/EHS |
| PB-08 institutional authorization | OPEN | None | Written authorization for exact as-built system, location and envelope | NYU Tandon safety/EHS |
| Fit-check printing authorization | NOT_GRANTED | None | Human approval after V0 evidence | Project/institutional owner |
| Pressurized methane operation | NOT_GRANTED | None | PB-01 through PB-08 plus signed authorization | NYU Tandon safety/EHS |

## 2. Interface-specific verification plan

| Subsystem | Digital checks | Physical checks | Blocking evidence |
|---|---|---|---|
| Microscope mounting | Datum model, hole-map schema, travel/collision envelope | Caliper/CMM-style measurements and all-position dry fit | HORIBA measurement record |
| Optical opening | Ray/swept-envelope model for each objective; window/refraction calculation | Focus/travel clearance, transmitted image, Raman spectrum and background | Exact objective/window and installed-system test |
| Capillary cartridge | OD tolerance sweep, seating/contact/stress model, cartridge classification | Repeat insertion, axis/focus repeatability, retention and no-damage inspection | Exact capillary batch and cartridge material/process |
| Connectors/strain relief | Vendor-envelope/tool/bend/torque load-path CAD | Assembly access and load isolation; later separate leak test | Exact rated parts and drawings |
| TEC/hot side | Heat-load/sensitivity, preload, flatness and fault analysis | Clamp-force, temperature mapping, ramp/stability, sink/fan/coolant tests | Actual TEC/heater/sink/sensors and electrical protection |
| Condensation | Dew-point/purge/leak model and sensor fault logic | Cold-window visibility, dew-point margin, purge interruption and drainage test | Lab humidity/purge certificate/enclosure build |
| 3D-printed parts | Mesh/manifold/wall/overhang and slicer review | Coupon dimensions, warping, fit cycles and material inspection | Actual printer/process/material record |
| Monitoring software | Schema, provenance, mode, storage/export and no-actuator tests | Installed read-only source verification and time synchronization | Instrument-owner review |

## 3. Evidence recording requirements

Every physical or supplier evidence item shall include:

- Gate and subsystem ID.
- Exact part/revision/serial or specimen lot.
- Raw file/photo/document and SHA-256.
- Measurement method, instrument, resolution/uncertainty, operator and local date/time.
- Acceptance criterion established before the test.
- Result, deviations, reviewer, review date and approval scope.
- Explicit statement of what the evidence does not approve.

No evidence status should be changed by manually flipping a flag. The existing `docs/qualification/EVIDENCE_REGISTER.json` and fail-closed verification script remain authoritative until a reviewed migration expands them for the customized stage.

## 4. Release labels

Allowed labels must remain narrow:

- `DIGITAL REVIEW ONLY`
- `FIT COUPON ONLY`
- `NONPRESSURIZED ADAPTER MOCKUP`
- `NONPRESSURIZED THERMAL/OPTICAL PROTOTYPE` only after the relevant V1 gates pass

Prohibited without accepted evidence and authorization:

- `FABRICATION READY`
- `PRESSURE RATED`
- `METHANE READY`
- `APPROVED`
- `VALIDATED HARDWARE`
