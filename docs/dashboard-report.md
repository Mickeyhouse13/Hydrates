# MH-100 Laboratory Monitoring Dashboard — Status Report

## What Works Now (No Hardware Required)

### Backend (FastAPI + WebSocket)

| Feature | Status | Notes |
|---------|--------|-------|
| REST API (`/api/mode`, `/api/status`, `/api/channels`) | ✅ Working | Full Pydantic validation |
| WebSocket telemetry (`/ws/telemetry`) | ✅ Working | Auto-reconnect, ring buffer, stale detection |
| SIMULATION mode | ✅ Working | Synthetic sine/triangle/random signals with physics-based values |
| REPLAY mode | ✅ Working | Loads CSV + optional video/Raman from `replay_data/` |
| Provenance tagging | ✅ Working | Every sample carries `Kind` (measured/simulated/estimated/inferred) and `Quality` (ok/stale/missing/unsupported) |
| Experiment CRUD | ✅ Working | SQLite-backed create/start/stop/delete with CSV export |
| Raman classification | ✅ Working | Bridges to `src/mh100` scientific code |
| Equilibrium calculation | ✅ Working | Bridges to existing thermodynamic models |
| Taylor flow analysis | ✅ Working | Bridges to existing hydrodynamics code |
| Adapter pattern | ✅ Working | `SensorAdapter` / `CameraAdapter` / `RamanAdapter` base classes with sim/replay/live implementations |
| Local-first storage | ✅ Working | SQLite for experiments, CSV/JSON/npz for data export |

### Frontend (React + TypeScript + Mantine)

| Page | Status | Notes |
|------|--------|-------|
| Overview | ✅ Working | Key indicators, T/P charts, instrument status |
| Live Imaging | ✅ Working | MJPEG stream with pause/play, frame analysis trigger |
| Raman Spectroscopy | ✅ Working | Spectrum chart (wavenumber vs intensity), classification trigger |
| Hydrodynamics | ✅ Working | Flow/dP charts, Taylor flow calculator, restriction indicator |
| Hydrate Growth | ✅ Working | T_eq/subcooling displays, equilibrium calculator |
| Thermal & Pressure | ✅ Working | Safety monitoring, all T/P sensor displays and charts |
| Experiments | ✅ Working | Full CRUD, start/stop, CSV export, delete |
| Instrument Setup | ✅ Working | Mode-specific alerts, instruments table, channel defs |
| System Status | ✅ Working | Architecture overview, provenance legend, backend health |

### Cross-Cutting

| Feature | Status | Notes |
|---------|--------|-------|
| Mode banner (all pages) | ✅ Working | Yellow/blue/green for SIM/REPLAY/LIVE + WS status |
| Provenance badges | ✅ Working | Color-coded kind + quality on every displayed value |
| Real-time charts (uPlot) | ✅ Working | Dashed lines for simulated/estimated/inferred data |
| Responsive layout | ✅ Working | Mantine AppShell with collapsible sidebar |
| Vite dev proxy | ✅ Working | `/api` → backend, `/ws` → WebSocket |
| Production build | ✅ Working | 618 KB JS + 256 KB CSS |

### Test Suites

| Suite | Count | Status |
|-------|-------|--------|
| Backend (pytest) — new dashboard tests | 35 pass | ✅ |
| Frontend (vitest) — component + unit | 24 pass | ✅ |
| Existing project tests (pytest) | 378 pass, 7 skip | ✅ Unchanged |

## What Needs Hardware (LIVE Mode)

These items require physical instruments connected to the MH-100 system and cannot be validated in simulation:

| Feature | Blocked By | Current State |
|---------|-----------|---------------|
| LIVE sensor readings | Physical T/P/flow sensors via serial/SCPI | `LiveSensorAdapter` stubs raise `NotImplementedError`; returns `Quality.unsupported` |
| LIVE camera stream | USB/GigE camera on Linkam stage | `LiveCameraAdapter` stubs raise `NotImplementedError` |
| LIVE Raman acquisition | Raman spectrometer hardware API | `LiveRamanAdapter` stubs raise `NotImplementedError` |
| Comm loss detection | Real hardware disconnection events | Stale-data timeout logic in place (10 s default), not tested against real dropout |
| Pressure limit warnings | Calibrated pressure transducers | Thresholds defined but values unverified against actual sensor range |
| Plugging prediction | Validated plugging model | Explicitly marked "unavailable until validated" in UI |
| Assembly qualification | Physical assembly verification | Treated as unresolved in all modes |

## Safety Constraints Enforced

The dashboard is **monitoring only**. The following restrictions are enforced at every level:

1. **No actuation** — No pump, BPR, pressure, or TEC control commands are sent. No API endpoints exist for actuation.
2. **No methane operation** — No simulated control interface for methane flow.
3. **Independent interlocks** — The dashboard does not interfere with hardware safety interlocks.
4. **Pressure limits** — Treated as unresolved; displayed but not used for automated decisions.
5. **Assembly qualification** — Treated as unresolved across all modes.
6. **Stale data** — Values older than the configured timeout are flagged with `Quality.stale`.
7. **Mode transparency** — Every page shows the active mode; LIVE mode never claims connected without verified hardware; simulated values are never silently substituted for measured ones.

## Architecture

```
┌─────────────────────┐     WebSocket      ┌──────────────────────┐
│   React Frontend    │◄──────────────────►│   FastAPI Backend     │
│   (Vite + Mantine)  │     REST API       │   (uvicorn)           │
│                     │◄──────────────────►│                       │
└─────────────────────┘                    │  TelemetryBus         │
                                           │   ├─ SimAdapter       │
                                           │   ├─ ReplayAdapter    │
                                           │   └─ LiveAdapter(stub)│
                                           │                       │
                                           │  Storage (SQLite)     │
                                           │  Physics Bridge       │
                                           │   └─ src/mh100/*      │
                                           └───────────────────────┘
```
