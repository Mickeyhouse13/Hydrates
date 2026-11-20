# MH-100 repository state

Snapshot date: 2026-11-20 (America/New_York)

Status: engineering development only. This inventory is not a fabrication release, pressure qualification, or authorization for methane service.

## 1. Git and remote state

| Item | Observed state |
|---|---|
| Repository | `niwamanyanoah13/Hydrates` (private) |
| Audited commit | `94bcba3f3e28c1e85c9c91506f821e1f1b36923c` |
| Original local state | Clean `main` at `cdf863c`, 256 commits behind `origin/main` |
| Reconciliation | Clean fast-forward to `94bcba3`; no commits discarded or rewritten |
| Working branch | `work/custom-linkam-interface-reconciliation` |
| Commit count at audit | 274 |
| Remote branches | `main`, `fix/revb-portal-ui-and-validation`, `rev-b-kimble-idex-integration` |
| Branch disposition | Both named development branches are fully merged into `main`; they have zero unique commits and are 49 and 57 commits behind `main` |
| Open pull requests | None reported by the connected GitHub repository |
| Tags | One archived diagnostic tag: `archive/diagnostic-2026-11-18/push-diagnostic-reupload-known-commit` |

The project history is substantial and must be retained. The recent sequence includes Rev A physics/CAD, V0-V0.2 print mockups, Rev B KIMBLE/IDEX work, qualification gates, the FastAPI/React monitoring system, the engineering viewer, and deployment recovery. Generated CAD and web artifacts are committed with source hashes in several workflows; they must not be hand-edited as substitutes for source changes.

## 2. Repository inventory

The audited commit contains 2,454 tracked files. A non-hidden, non-ignored working-tree scan counted 2,439 files; its dominant file types are 815 STL, 803 STEP, 307 Python, 155 Markdown, 110 CSV, 77 PNG, 33 JSON, 29 PDF, 26 TSX, 19 JavaScript, 10 TypeScript, 9 HTML, 7 SVG, 7 3MF, and 4 GLB files. The difference is primarily hidden repository configuration such as the 12 workflow YAML files.

| Area | Files observed | Purpose and current state |
|---|---:|---|
| `outputs/` | 1,914 | Revisioned STEP/STL/GLB/rendering, print-handoff, V0-V0.2, Rev A, Rev B, and built web artifacts. Many are reference-only or explicitly blocked. |
| `src/` | 183 non-ignored source files | Physics, thermal/fluidic calculations, parametric CAD, export, validation, visualization, kinetics, and protocol models. |
| `docs/` | 112 | Design basis, decisions, engineering reviews, qualification gates, calculations, validation, handoffs, and web/deployment notes. |
| `tests/` | 68 test modules | 634 Python test functions covering calculations, CAD contracts, generated-artifact freshness, print packaging, qualification, and the engineering portal. |
| `backend/` | 61 | FastAPI monitoring/recording service, SIMULATION/REPLAY/LIVE adapters, protocol workflow, kinetics, security, storage, and 142 backend test functions. |
| `frontend/` | 50 source/config files | React 19, TypeScript, Vite, Mantine, telemetry, experiments, protocols, Raman, imaging, hydrodynamics, thermal/pressure, kinetics, setup, and status pages; 40 Vitest cases. |
| `config/` | 15 | Equipment, materials, Rev A inputs, and validation datasets. Several equipment entries retain older hardware assumptions and need source-of-truth reconciliation. |
| `scripts/` | 13 | CAD regeneration, V0.2 packaging, portal builds, qualification checks, backups, and slicer validation. |
| `engineering-portal/` | 5 | Static engineering review and simulation-only monitoring assets. |
| `mh100_interposer_concept/` | 11 | Exploratory Path A copper spreader/TEC/hot-plate concept and geometry check. |
| `.github/workflows/` | 12 | Source/backend/frontend/browser tests, CAD regeneration, V0.2/Bambu packaging, evidence checks, and web builds/deployment. |

## 3. Mechanical and CAD baselines that already exist

### 3.1 Rev A engineering model

- Authoritative inputs: `src/mh100/cad/parameters.py` plus the core CAD modules.
- Generated manifest: `outputs/cad/MANIFEST.json`.
- Three tracked variants: fused-silica scenario A with 10x objective, legacy OD sensitivity scenario B with 10x, and scenario A with provisional 50x objective.
- Each assembly contains 62 modeled/envelope parts; the manifest tracks 399 generated files.
- Active fused-silica dimensions in the source are supplier-confirmed finished OD 0.363 +/- 0.010 mm and ID 0.100 +/- 0.004 mm.
- Current optical design values include a proposed 30 x 8 mm window, calculated lid opening length 29.749 mm for 10x and 33.795 mm for provisional 50x, and an assumed 40 x 14 mm swappable lid port.
- The design remains unfrozen and includes placeholder envelopes and unverified interfaces.

### 3.2 V0.2 nonfunctional print mockup

- Source: the V0/V0.1 generators and `outputs/prototype_v0_2/BAMBU_HANDOFF/MANIFEST_V0.2.json`.
- Selected configuration: Path A, extended 50 mm window, provisional 50x, single TEC envelope, interposer enabled.
- Mesh-measured base: 120 x 74 x 8 mm.
- Package: 16 universal STL files, 16 STEP references, fit-check dummies, calibration coupon, unsliced 3MF/STL handoff, hashes, and cross-slicer records.
- Digital checks and CLI slicing evidence exist, but actual Bambu GUI review, physical coupon measurement, HORIBA dry fit, functional TEC load path, optical retention, and pressure qualification remain open.

### 3.3 Rev B KIMBLE/IDEX concept

- Authoritative geometry: `src/mh100/cad/revb_stage.py`, with `revb_capillary.py` and `revb_cartridge.py`.
- Generated assembly: 22 parts with STEP/STL/GLB and a source-hashed manifest.
- Mesh-measured base plate: 112 x 52 x 2.69 mm. The overall stack is substantially taller than the supplied PlatformV5 baseline.
- KIMBLE K1 is represented using a calculated 2.05 mm OD midpoint over a published-but-unverified 1.9-2.2 mm OD range.
- The model explicitly leaves a 1.0 mm open axial gap at the P-712-to-glass transition; it is not a fitting or seal.
- The stage code labels the cartridge, TEC mounting, insulation, cover, connector exterior, condensation management, and several dimensions as assumed/provisional.

### 3.4 Supplied PlatformV5 baseline

External source: `PlatformV5.stl`, SHA-256 `566886F43FA5A11CB98926391A3177EEA3C344F88654D54FC457DC7DD9303781`.

Mesh audit:

- Binary STL, 3,624 triangles, 1,816 unique vertices.
- Envelope: 102 x 135 x 19 mm, bounds X -42 to 60 mm, Y -77 to 58 mm, Z 0 to 19 mm.
- Two disconnected, closed watertight components; all 5,436 mesh edges have incidence two.
- The main component is topologically genus zero, so the STL has no through-opening. Blind pockets or surface recesses may exist, but a central transmitted-light/Raman clearance opening is not established.
- User-reported physical fit: camera stage, heat sink, capillary tube, and connectors already fit. This is valuable prior evidence, but exact mounting-hole coordinates, capillary centerline, connector datums, and fit tolerances are not yet recorded.

The next mechanical baseline must reconcile PlatformV5's proven fit with the parametric Rev A/Rev B architecture. Neither should be discarded.

## 4. Software inventory

### Local laboratory application

- `frontend/`: 12 routes covering overview, imaging, Raman, hydrodynamics, hydrate growth, thermal/pressure, experiments, protocols/run control, method comparison, kinetics, setup, and system status.
- `backend/`: FastAPI REST/WebSocket service with experiment recording/export, protocol evidence, Raman/image handling, scientific analysis, and optional signed-cookie access control.
- Modes are explicitly separated as SIMULATION, REPLAY, and LIVE. LIVE adapters are read-only and unverified against installed instruments.
- Existing monitoring channels already include upstream/downstream pressure, estimated differential pressure, rail temperature and read-back setpoint, estimated fluid temperature, equilibrium/subcooling, TEC hot side, coolant inlet, TEC current, gas/water flows, nitrogen purge, enclosure dew point, and inferred hydrate status.
- No endpoint is intended to command pump flow, pressure, BPR, TEC setpoint, laser, or safety hardware.

### Static/cloud review applications

- `engineering-portal/` is a static engineering viewer with simulation-only monitoring.
- `scripts/build_full_webapp.mjs` builds the full React offline preview and copies the engineering portal under `/engineering/` for one-domain review.
- The cloud build is not the FastAPI lab backend and must remain visibly OFFLINE when that backend is unavailable.
- Vercel configuration and recovery history exist, but private-repository Git integration was previously reported as incomplete. No deployment changes are part of this increment.

See `WEBAPP_INVENTORY.md` for the route/API boundary and proposed stage-monitoring additions.

## 5. Reviews, validation, and qualification evidence

Key preserved evidence includes:

- Rev A design reviews, interface review, thermal/contact sensitivity, cooling and TEC decisions, capillary routing, humidity/dew-point analysis, fluidic schematic, and engineering gap assessment.
- Rev B dimensional scenarios, connection assessment, receiving inspection, thermal-stage report, BOM, decision report, and integration readiness matrix.
- V0-V0.2 print-readiness reports, independent audit, PrusaSlicer smoke test, official Bambu CLI pilot records, calibration templates, and source-hashed packages.
- Qualification roadmap and fail-closed evidence register.

The evidence register currently has 15 OPEN gates: three V0 gates, four V1 gates, and PB-01 through PB-08. External authorization is NOT_GRANTED for both fit-check printing and pressurized methane operation. No existing digital test closes those gates.

## 6. Open GitHub work

GitHub reported eight open issues at the audit:

| Issue | Scope |
|---:|---|
| #13 | Current takeover/continuation handoff; preserve the full portal, CAD history, and safety boundaries. |
| #10 | Reconcile engineering baselines and decide the V1 configuration. Some listed digital mismatches were subsequently fixed, so the issue must be re-audited before closure. |
| #9 | Software release acceptance, browser integration, security, persistence, and deployment. |
| #8 | Validate read-only LabVIEW, LabSpec Raman, camera-export, and TE-controller adapters on installed instruments. |
| #7 | Pressure safety hold and NYU Tandon EHS authorization. |
| #6 | V1 optical retention, machined TEC load path, and nonpressurized thermal/Raman commissioning. |
| #5 | Actual HORIBA dimensions, objective clearance, and physical dry fit. |
| #4 | Bambu GUI, calibration coupon, cross-printer, and physical mockup acceptance. |

## 7. Development environment and test status

The repository expects Python 3.12 for CadQuery/OCP and Node 22 in CI. This workstation currently exposes Python 3.14.3 and Node 25.8.0. The checked-in local `.venv-cad` and `.venv312` point to a removed Python 3.12 installation and are unusable. `frontend/node_modules` is absent.

Consequences:

- Full CAD regeneration and the complete Python/React test matrix were not claimed from this workstation during the inventory.
- The fail-closed qualification evidence and custom-interface checks were executed locally: `tests/test_qualification_evidence_gate.py` plus `tests/test_custom_stage_interfaces.py` passed 11 tests. The reports confirmed evidence integrity, nine unresolved final mechanical interfaces, all 15 qualification gates open, and both external authorizations NOT_GRANTED.
- Existing GitHub workflows remain the reproducible reference for Python 3.12/Node 22 execution.
- Before geometry implementation, recreate a Python 3.12 CAD environment from `requirements-cad.txt`; do not make tests pass by weakening geometry/safety checks.
- Before frontend implementation, use the locked `frontend/package-lock.json` and Node 22-compatible tooling.

## 8. Immediate reconciliation requirements

1. Measure and record the actual HORIBA stage interface, selected objective nose/WD/focus travel, condenser/illumination clearance, and PlatformV5 mounting points.
2. Preserve PlatformV5's verified-in-practice interfaces while replacing the opaque central region with a parameterized optical opening only after collision/ray checks.
3. Decide which capillary platform is the next prototype: supplier-confirmed 0.363 mm fused silica or measured KIMBLE glass for nonpressurized work. Keep separate cartridges.
4. Verify actual TEC and heat-sink nameplates, mounting pattern, preload requirement, and thermal contact stack.
5. Freeze connector part numbers and measured exterior/tool/bend envelopes; no printed part may carry pressure or fitting torque.
6. Reconcile older equipment configuration entries with the later Tark single-TEC design record.
7. Add stage revision/calibration/condensation provenance to the existing read-only monitoring application without adding hardware command endpoints.
