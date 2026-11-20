# MH-100 web application inventory and stage-integration boundary

Audit date: 2026-11-20

Status: software inventory only. The applications do not authorize hardware operation, fabrication, or methane pressure service.

## 1. User-facing applications

| Application | Source | Execution context | Current purpose | Hardware boundary |
|---|---|---|---|---|
| Laboratory monitoring and experiment portal | `frontend/` + `backend/mh100_app/` | Local FastAPI/React deployment, normally loopback | SIMULATION, REPLAY, optional read-only LIVE acquisition, experiment/protocol records, analysis and export | No pump, BPR, pressure, TEC setpoint, laser, or safety-interlock commands |
| Full offline cloud preview | Built by `scripts/build_full_webapp.mjs` | Static Vercel-compatible bundle | Preserves the complete React navigation while clearly showing OFFLINE when backend is absent | No backend, durable records, live telemetry, or controls |
| Engineering review portal | `engineering-portal/` plus Rev B GLB/PNG assets | Static browser site under `/engineering/` | CAD, component, calculation, validation, documentation and simulation-only monitoring review | No lab network or instrument endpoints |
| Legacy unified static portal build | `scripts/build_unified_portal.mjs` | Static bundle in `dist-web/` | Earlier engineering plus synthetic monitoring composition | Superseded as the primary full-app experience but retained for history/tests |

## 2. Frontend route inventory

| Route | Module | Backend dependency | Current stage-integration relevance |
|---|---|---|---|
| `/` | Overview | Mode, WebSocket telemetry, instrument status | Add installed stage/cartridge/objective revision summary. |
| `/imaging` | Live Imaging | MJPEG/frame analysis | Associate camera calibration, objective ID, stage revision and window ID with frames. |
| `/raman` | Raman | LabSpec spectrum adapter/classification | Associate wavelength/objective/window/cartridge and timing provenance with spectra. |
| `/hydrodynamics` | Hydrodynamics | Telemetry and restriction models | Retain warning that computed differential pressure is not an interlock. |
| `/hydrate` | Hydrate Growth | Equilibrium/solubility/nucleation models | Record whether fluid temperature is measured or estimated for the installed cartridge. |
| `/thermal` | Thermal & Pressure | Thermal/pressure telemetry | Add window/ambient/RH/coolant-out/TEC voltage/heater power if physically instrumented. |
| `/experiments` | Experiments | CRUD, start/stop recording, files/export | Store immutable stage-interface and calibration snapshot at experiment start. |
| `/protocols` | Protocols & Run Control | Human workflow/evidence state | Keep as operator guidance and evidence capture, never physical actuator control. |
| `/comparison` | Method Comparison | Calculation API | No direct hardware change. |
| `/kinetics` | Kinetics Studio | Model/fit APIs | Preserve model-versus-measurement labels. |
| `/setup` | Instrument Setup | Channel/instrument status | Show exact component identity and verification state, not fixed prose assumptions. |
| `/status` | System Status | Runtime/instrument status | Add qualification-gate summary and stage revision; keep LIVE disconnected when sources are absent. |
| `/engineering/` | Static engineering portal | Static assets only | Update later with the reconciled PlatformV5/parametric stage, never imply physical approval. |

## 3. Backend/API boundary

The backend exposes:

- Authentication status/login/logout with optional local API key and signed session cookie.
- Mode and instrument/channel status.
- Latest/history telemetry and a telemetry WebSocket.
- Video frame/stream/analysis and Raman latest/classification.
- Equilibrium, hydrodynamic, restriction, plugging, solubility, mass-transfer, nucleation, induction, fluid-temperature and calibration analysis.
- Experiment create/start/stop/event/capture/files/export.
- Protocol templates, run state, human evidence/confirmation/notes and export.
- Kinetics figures, tracking and fit calculations.

The protocol run endpoints advance a software workflow and record operator evidence. They do not command laboratory actuators. This distinction must remain explicit in UI, tests and documentation.

## 4. Existing telemetry channels

The Python and TypeScript channel registries currently agree on:

- `p_up_bar`, `p_down_bar`, `dp_mbar`
- `t_rail_c`, `t_rail_setpoint_c`, `t_fluid_est_c`, `t_eq_c`, `subcooling_est_k`
- `t_hot_c`, `t_coolant_in_c`, `tec_current_a`
- `q_ch4_sccm`, `q_h2o_ul_min`
- `purge_slpm`, `enclosure_dewpoint_c`
- `hydrate_status`

Important existing semantics:

- `dp_mbar` is computed from two coarse absolute sensors and is not suitable for quantitative plugging detection.
- `t_rail_setpoint_c` is read-back, not a command.
- `t_fluid_est_c`, `t_eq_c`, `subcooling_est_k` and hydrate classification are not direct measurements.
- LIVE values must never be silently substituted with simulation data.

## 5. Proposed read-only stage integration

### New measured channels, only when hardware exists

| Proposed channel | Unit | Evidence before LIVE use |
|---|---|---|
| `t_window_c` | C | Selected sensor, calibration and attachment record |
| `t_ambient_c` | C | Calibrated ambient sensor and location |
| `rh_ambient_pct` | %RH | Calibrated humidity sensor and location |
| `t_coolant_out_c` | C | Selected/calibrated outlet sensor |
| `tec_voltage_v` | V | Verified controller read-back mapping |
| `heater_power_w` | W | Verified voltage/current or calibrated power read-back |

### New immutable experiment metadata

- `stage_revision` and CAD commit/hash.
- `platform_id` and `cartridge_id`.
- Capillary manufacturer/part/lot and measured OD/ID status.
- Objective model/serial, wavelength compatibility status and calibration.
- Window material/part/thickness/coating and installation revision.
- TEC, heater, controller, hot-side sink and coolant configuration.
- Sensor serials/calibration dates.
- Qualification-gate snapshot at experiment start.

Metadata should be snapshotted into experiment provenance rather than read from a mutable global configuration during later export.

## 6. Missing integrations

| Gap | Current state | Required evidence/work |
|---|---|---|
| LabVIEW/NI data | Optional read-only CSV bridge implemented | Real canonical CSV, NI channel map, units, timestamps, staleness and end-to-end commissioning |
| HORIBA LabSpec Raman | Text-file watcher/parser implemented | Real export samples, write behavior, wavelength/objective metadata and synchronized marker test |
| Camera | Exported image directory adapter implemented | Actual camera identity, image format, micrometre-per-pixel calibration and uncertainty |
| TE controller | Two protocol-family candidates implemented for read-back | Exact nameplate, port/protocol identification and comparison to front panel |
| ISCO pumps | Read-only integration not complete | Approved arbitration path and verified status protocol; no commands in this scope |
| Clock synchronization | File/host timestamps exist | Observable-marker latency/offset/drift test across DAQ, Raman, camera and host |
| Deployment | Static cloud preview exists; local backend separate | Institutionally reviewed local/internal architecture, TLS/identity/roles if networked, backup/restore and audit logging |
| Stage revision provenance | Not represented as a first-class record | Schema/API/UI/test increment described above |

### Implemented planning-status bridge (2026-11-20)

`GET /api/stage/interface-status` now exposes the fail-closed interface-registry report to the local application. The System Status page shows the release state, open interface IDs, and fixed `fabrication_ready: false` / `pressure_or_methane_authorized: false` results. Independent status requests run in parallel, and a missing local backend produces an explicit unavailable/no-inference message rather than a readiness assumption.

This is a read-only planning surface. It does not write measurement evidence, advance a release state, command hardware, or qualify a physical assembly. Immutable experiment provenance and new physically instrumented channels remain future increments.

## 7. Test and release requirements

Before a software-only merge for stage provenance:

1. Update the Python and TypeScript channel contracts together.
2. Add schema/storage/export tests for immutable stage metadata.
3. Add SIMULATION and REPLAY fixtures for new fields; keep absent LIVE hardware as missing/unsupported.
4. Verify mode/offline banners and no-actuator language in unit and browser tests.
5. Run root Python, backend, frontend build, Vitest, lint, browser E2E, and portal contract tests in the pinned CI runtimes.
6. Do not represent a passing software suite as physical validation.

No public/cloud route should acquire local instrument credentials, COM/USB access, private lab IPs, or actuator commands. Hardware safety remains independent.
