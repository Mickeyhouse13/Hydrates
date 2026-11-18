# MH-100 Software-Only Release Acceptance

**Scope:** Development of a read-only, offline/local lab dashboard. This release can run with SIMULATION or REPLAY without a reactor, methane, a pressurized connection or lab instrument.

## What exists (source)

- SIMULATION/REPLAY/live-mode identifiers and provenance: backend/mh100_app/adapters/, models.py and frontend/src/components/ModeBanner.tsx
- Canonical telemetry units and channels: backend/mh100_app/channels.py, frontend/src/constants/channels.ts, cross-language contract unit test
- LabVIEW CSV read-only import, stale/partial row handling and optional filename configuration in backend/mh100_app/adapters/live.py
- LabSpec TXT spectra and optional snapshot-image reader with no actual camera/laser commands; calibration is required for quantitative imaging
- Serial TE Technology controller READ-ONLY packet decoders against two documented but still unconfirmed candidate controller models
- Telemetry recording only on actual start/stop API session: persisted CSV + lossless per-sample JSONL + metadata, along with event log and export routes
- Local 12h signed session cookie when MH100_API_KEY is set; default no auth ONLY appropriate for loopback demo; no credentials embedded in frontend
- GitHub Actions Python src/CAD and backend pytest; Vite TypeScript production build, Vitest and oxlint in test-frontend job
- Source-of-truth separated between nonfunctional V0.2 print geometry and Rev A concept (docs/design_baselines.json)

## Digital pass criteria before software demo

1. The latest main commit must have ALL three Tests jobs green (src/CAD, backend, frontend), plus the CAD stale check; avoid relying on green results from a previous commit.
2. Manual SIMULATION demo should show coherent T/pressure/flow units, a visible SIMULATION banner and correctly nested experiment, Raman, video and hydrodynamics data.
3. Start, record several seconds, stop, export CSV and JSONL; confirm every sample has a time basis and simulated source, never misclassified measured.
4. REPLAY imported synthetic demo should have REPLAY banner and provenance derived from the original saved data.
5. With MH100_API_KEY configured, browser login, WebSocket, video and REST should work using a secure session cookie; logout/revocation tested. No secrets in JavaScript build.
6. Unavailable LIVE sources should show disconnected/missing/unsupported; unverified camera pixel calibration MUST prevent quantitative image analysis.
7. Confirm all setup/run commands and localhost-only binding instructions from frontend/README.md work on actual operating systems; the GitHub CI jobs are NOT a tested Windows desktop installer.

## Still outstanding for actual lab

- Verify real LabVIEW format, WIKA sensor references, NI channels and physical instrument labels against the user installation
- Validate real HORIBA file exports/camera, optically determine um/px, 10x/50x objectives, trigger and clock offset/latency
- Resolve controller model/COM and confirm actual read-only responses; implement/test read-only ISCO status arbitration or LabVIEW mediation
- Test sustained acquisition throughput, data-volume retention, backups, reconnect, file partial-write and application restarts
- Add and run a true browser E2E suite (headless Playwright or equivalent) against a running FastAPI server, including auth, logs, front/back UI and export
- Review single-operator local security, host setup, deployment, backup and disaster recovery; do not deploy to the public internet

## Explicitly NOT certified

The current digital work does not qualify glass retention, TEC compression/cooling, physical printer fit, capillary seals, pressure tubing, safety relief, gas detection, assembly MAWP, methane service, institutional EHS or actual experimental measurements. All these remain separate ungranted gates. See docs/qualification/EVIDENCE_REGISTER.json and issues #4–#10.


### Uvicorn WebSocket runtime prerequisite

The standalone uvicorn package does not necessarily install a WebSocket transport. The browser CI uncovered this when HTTP login worked but ws://127.0.0.1:8100/ws/telemetry returned 404. backend/requirements.txt now pins uvicorn[standard]==0.54.0 to install a supported WebSocket implementation. A separate browser E2E assertion requires an actual connected WebSocket; there is no bypass or simulated WebSocket fallback.
