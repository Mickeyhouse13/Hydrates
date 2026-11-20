# MH-100 prioritized engineering change log

Baseline: repository commit `94bcba3`, supplied PlatformV5 STL, and Linkam reference review dated 2026-11-20. The first implementation scaffold is `config/custom_stage_interfaces.yaml` plus its fail-closed validator and physical-measurement template.

Status: proposed changes. No item below implies fabrication, pressure, or methane approval.

## Priority definitions

- P0: required before a mechanically credible fit-check revision.
- P1: required before a nonpressurized functional thermal/optical prototype.
- P2: required before research commissioning or broader software release.
- HOLD: cannot close without physical/vendor/institutional evidence.

## Change register

| ID | Priority | Proposed change | Rationale/evidence | Acceptance evidence |
|---|---|---|---|---|
| ECR-101 | P0 | Make PlatformV5 the preserved microscope-adapter baseline and map it into the project coordinate system instead of replacing it with the narrower Rev B base. | PlatformV5 is user-reported to fit the camera stage, heat sink, capillary and connectors; Rev B mounting geometry is explicitly assumed. | Physical interface measurements, rigid transform to datums A/B/C, CAD overlay, travel/collision check. |
| ECR-102 | P0/HOLD | Create a verified HORIBA mounting-hole/slot map and stage travel/no-go envelope. | The repository's V0-HORIBA-FIT gate is open; no final mounting coordinates exist. | Signed measurement sheet, photographs, instrument uncertainty, dry fit across all relevant stage positions. |
| ECR-103 | P0 | Replace PlatformV5's opaque central region with a parameterized true optical opening and replaceable objective/window insert. | Mesh topology shows no through-opening. Current calculated needs are 29.749 x 8 mm (10x) and 33.795 x 8 mm (provisional 50x); 40 x 14 mm is an existing assumed insert target. | Objective/lower-optics measurement, ray/collision model, printed coupon, dry fit, Raman/video signal test. |
| ECR-104 | P0/HOLD | Freeze centerline Z only after measuring the actual objective focus, PlatformV5 mounting plane and capillary seat. | WD and 50x nose data conflict; current CAD clearance is analytical only. | Measured objective model/nose/WD/focus travel and capillary-axis height, with worst-case tolerance stack. |
| ECR-105 | P0 | Split the capillary support into keyed replaceable cartridges for 0.363 mm fused silica and measured larger nonpressurized glass. | Existing project already has two incompatible platforms. A single loose/crushing groove cannot serve both safely. | Supplier/receiving data, cartridge datum inspection, repeatability test, glass-retention and stress review. |
| ECR-106 | P0 | Retain both owner-supplied printed connector sleeves as separate service parts. Add two keyed receiver-gap variants to the stage for their 12 x 20 x 14.9 mm and 14 x 20 x 14.9 mm insertion bodies; do not merge the sleeves, T-junction or fittings into the platform. The platform remains mounted during connector/capillary service. | Owner serviceability decision and supplied sleeve STLs, 2026-11-20. This preserves the original PlatformV5 gap concept and keeps fitting torque, tubing forces and bend loads out of optical/thermal alignment. | Source-hash-controlled sleeve CAD, slicer inspection, measured printed bodies, receiver fit coupons, retention/anti-rotation and tool-sweep CAD, demonstrated removal without platform removal, load-path review and separately authorized leak plan. |
| ECR-107 | P0 | Keep all pressure-wetted parts out of printed structural load paths and preserve the explicit unconnected P-712/KIMBLE gap until a real transition is selected. | Prevents CAD imagery from implying a seal or rating. | BOM part numbers, manufacturer-supported transition, independent pressure-boundary review; PB gates remain separate. |
| ECR-108 | P0 | Reuse the same existing heat sink and preserve the original PlatformV5 heat-sink gap/holder as protected interface geometry. Reconcile the actual TEC and heat-sink identity, then parameterize the measured receiver, plane and mounting pattern without resizing or relocating it. | Owner reuse decision, 2026-11-20. PlatformV5 is reported to fit the heat sink, while configuration files still conflict between an older 62 x 62 mm entry and a later 40 x 40 x 3.81 mm TEC candidate. | Hardware nameplate/photos and datasheet, measured heat-sink and receiver dimensions, coordinates/clearance/flatness/preload/load path, revisioned equipment record and physical reuse fit check. |
| ECR-109 | P1 | Redesign the thermal stack as a machined metal cartridge/core inside a printable, serviceable microscope adapter. | FDM parts are suitable for guards/adapters but not for controlled TEC preload, pressure load or primary heat spreading. | Detailed drawings, tolerance stack, clamp/preload calculation, material compatibility, nonpressurized coupon. |
| ECR-110 | P1 | Add an independent heater and three-point temperature mapping with traceable sensor attachment/calibration. | Rev B has cooling calculations and sensor envelopes but no qualified heating mode. | Heater selection, wiring/protection, reference thermometer calibration, ramp/overshoot/stability/gradient tests. |
| ECR-111 | P1 | Add dry-N2 purge routing, enclosure dew-point sensing, warm-window provision and condensate drainage/inspection. | Linkam architecture and project humidity analysis both identify window condensation as a first-order risk. | Purge/leak test, minimum-temperature dew-point margin, window visibility/Raman test, sensor fault response. |
| ECR-112 | P1 | Make the service lid/window/cartridge removable without disturbing connector torque or microscope mounting. | Supports capillary replacement and Linkam-like serviceability while preserving alignment. | Assembly sequence, tool access, cycle/repeatability test, no-load-on-glass inspection. |
| ECR-113 | P1 | Add CAD checks for optical sweep, platform envelope, cartridge range, connector/tool bend envelopes, thermal interfaces and part classification. | Current tests cover many Rev A/Rev B contracts but not the supplied PlatformV5/HORIBA reconciliation. | New parametric tests pass in Python 3.12 CAD environment; generated outputs source-hashed and visually inspected. |
| ECR-114 | P1 | Update print packaging so only adapter/guard/fit-coupon parts are printable; metal thermal parts, pressure components, TEC load parts and optical retention remain MACHINE/COTS/BLOCKED as appropriate. | Prevents a convenient STL package from being mistaken for functional hardware. | Classification test, Bambu/other slicer review, coupon measurements, revised manifest. |
| ECR-115 | P1 | Add stage/cartridge/objective/window/sensor revision metadata and condensation/thermal channels to experiment records and UI. | The existing app has strong provenance/mode separation but cannot identify the installed mechanical revision. | Backend/frontend contract tests, migration/fixture tests, SIMULATION/REPLAY UI verification. |
| ECR-116 | P1 | Keep the monitoring application read-only to laboratory hardware; protocol run control remains human workflow/evidence control only. | Existing safety boundary is correct and must not be regressed during integration. | API/security test that no pump/BPR/TEC/laser actuator endpoints exist; UI labels verified. |
| ECR-117 | P2/HOLD | Commission LabVIEW, LabSpec Raman/image, camera calibration and TE-controller read-back on the installed equipment. | Implementations exist but are unverified against NYU hardware. | Raw sample files, latency/timebase test, read-only end-to-end record, operator review. |
| ECR-118 | P2/HOLD | Perform nonpressurized thermal and optical qualification before any functional release. | Digital CAD/tests cannot establish thermal stability, Raman signal or condensation performance. | V1-THERMAL and V1-OPTICAL-RAMAN evidence accepted by responsible reviewer. |
| ECR-119 | HOLD | Complete PB-01 through PB-08 and obtain written institutional authorization before methane pressure operation. | No current capillary/transition/system qualification or approval exists. | Rated as-built boundary, relief/containment/detection/ventilation, approved proof/leak tests, signed NYU authorization. |

## Smallest safe implementation sequence

1. Documentation and evidence baseline: this repository inventory, Linkam matrix, ICD, change log, web inventory and qualification matrix.
2. Measurement capture: add versioned PlatformV5/HORIBA/objective/thermal-interface measurement templates and a fail-closed interface registry. No final hole map until values are supplied.
3. Parametric adapter scaffold: import/reference PlatformV5 envelope, define datums and swappable central module, with all unverified fields explicitly unresolved.
4. Optical and cartridge studies: generate 10x/50x swept envelopes and separate small/large capillary fit coupons; no pressure or functional release.
5. Thermal/condensation design: select actual TEC/heater/sink/sensors, design metal load path and purge enclosure, then update calculations.
6. Software provenance increment: add hardware revision/calibration fields and new read-only channels with backend/frontend tests.
7. Controlled exports and validation: regenerate revisioned STEP/STL/GLB/drawings, run CAD/software tests, and update manifests/change evidence.
8. Physical gates: print coupons/adapter-only mockups, measure fit, then conduct separately approved nonpressurized thermal/optical tests.

Each implementation step should be one reviewable commit or a tightly coupled pair (source plus generated artifacts). Do not create additional long-lived branches, merge to `main`, deploy, or mark gates passed without reviewing the relevant evidence.

## First implementation blockers

- Actual HORIBA mounting geometry and optical axis relative to PlatformV5.
- Selected objective and its measured nose/WD/focus travel at the intended Raman wavelength.
- Identity and measurements of the heat sink, TEC, connector parts and PlatformV5's separate 12 x 8 x 8 mm component.
- Decision on the next cartridge platform: fused silica or measured nonpressurized KIMBLE glass.
- Restored Python 3.12 CadQuery/OCP environment for controlled geometry regeneration.

These blockers prevent final mechanical interfaces, but they do not prevent adding measurement schemas, fail-closed parameters, optical-envelope tests, provenance fields, or adapter-only fit coupons.

## Increment record

- 2026-11-20: the fail-closed interface registry, validator, audit command, measurement template, and tests were added. All nine final-interface records remain open.
- 2026-11-20: the registry report was added to the local FastAPI/React System Status surface as read-only planning information. This partially advances ECR-115's visibility requirement, but does not implement immutable experiment snapshots or measured channels and does not close ECR-115.
