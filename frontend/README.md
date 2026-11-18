# MH-100 Laboratory Monitoring Web App

**Research software; monitoring only.** This app does not control pump flow, methane pressure, back-pressure regulation, TEC setpoint, lasers or safety interlocks. No reactor fabrication or methane operation is authorized by this app.

## Current implementation

React 19 / TypeScript / Vite / Mantine frontend, FastAPI backend, WebSocket telemetry, science models, experiment recording to CSV + lossless provenance JSONL, Raman and imaging analysis. Explicit SIMULATION / REPLAY / LIVE mode labels and missing/stale/unsupported samples prevent simulated values being presented as measured. LIVE data comes only from configured operator-provided file exports or documented read-only instrument adapters; *no complete installation has been verified against NYU lab instruments*.

The frontend development server is on port 5173 and proxies /api and /ws to the backend on **port 8100**. The backend can serve the compiled frontend at the root URL after building it.

## Run locally (Windows PowerShell)

From the repository root in a terminal:

    py -3.12 -m venv .venv
    .\.venv\Scripts\Activate.ps1
    python -m pip install -e .
    python -m pip install -r backend/requirements.txt
    $env:MH100_MODE="SIMULATION"
    $env:MH100_DATA_DIR="mh100_data"
    python -m uvicorn mh100_app.main:app --app-dir backend --host 127.0.0.1 --port 8100

In a second terminal:

    cd frontend
    npm ci
    npm run dev

Open http://127.0.0.1:5173 in your browser. You will see **SIMULATION** data only.

## Run locally (macOS/Linux)

From the repository root:

    python3.12 -m venv .venv
    source .venv/bin/activate
    pip install -e .
    pip install -r backend/requirements.txt
    MH100_MODE=SIMULATION MH100_DATA_DIR=mh100_data uvicorn mh100_app.main:app --app-dir backend --host 127.0.0.1 --port 8100

In a second terminal run:

    cd frontend
    npm ci
    npm run dev

## Same-origin bundled local lab deployment

Run npm ci and npm run build inside frontend. Then start the backend from repository root on an institutionally managed *loopback/local-host only* interface as shown above. Open http://127.0.0.1:8100 — FastAPI serves frontend/dist and all API/WebSocket endpoints together. Avoid exposing this single-operator lab utility to an untrusted network. A properly reviewed reverse proxy and access control would be needed beyond localhost.

Set MH100_API_KEY in the backend environment for optional operator sign-in. The web app enters the key in the login form; a signed 12-hour HttpOnly, SameSite=Strict session cookie handles REST, video and WebSocket. Never put secrets in VITE_ variables, source files or GitHub. See docs/webapp_auth_and_deployment.md.

## Modes

- SIMULATION (default): synthetic data only, including fake camera and Raman; visual demo and software tests
- REPLAY: run with MH100_MODE=REPLAY and MH100_REPLAY_DIR pointing to a versioned recorded dataset. An included simulated demonstration is in backend/mh100_app/fixtures/demo_run
- LIVE: start with MH100_MODE=LIVE. Missing/unconfigured instrument sources show missing or unsupported, not simulated values. Optional MH100_LIVE_DAQ_CSV_PATH points to a canonical LabVIEW CSV export, MH100_LIVE_RAMAN_WATCH_DIR to LabSpec .txt spectra, and MH100_LIVE_CAMERA_IMAGE_DIR to exported images. For any dimensional image analysis explicitly provide BOTH MH100_LIVE_CAMERA_UM_PER_PX and MH100_LIVE_CAMERA_SIGMA_UM_PER_PX after measuring them on the actual installed microscope. The TE controller accepts MH100_LIVE_TE_CONTROLLER_PORT and MH100_LIVE_TE_CONTROLLER_PROTOCOL_FAMILY=tc720 or rs485; exact installed controller model is NOT yet confirmed.

A file path is NOT a substitute for real calibration, acquisition timestamps, or institutional approval. The ISCO pump serial adapter and complete NI/HORIBA physical validation remain open. See docs/integration_architecture.md and GitHub Issue #8.

## Test before considering a software demo

From the root:

    python -m pytest backend/tests -q
    python -m pytest -q

From frontend:

    npm ci
    npm run build
    npx vitest run
    npm run lint

GitHub Actions runs these on main, including a shared Python/TypeScript channel contract test. Successful tests mean software-only readiness, not fabricated physical or pressure qualification. Use docs/design_baseline_and_integration.md for the current exact split between V0.2 single-TEC mockup and Rev A T2 design.
