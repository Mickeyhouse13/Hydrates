"""MH-100 Laboratory Monitoring Application – FastAPI entry point.

Usage:
    # Simulation mode (default)
    cd backend && uvicorn mh100_app.main:app --reload --port 8100

    # Replay mode (point to a recorded dataset)
    MH100_MODE=REPLAY MH100_REPLAY_DIR=../mh100_data/experiments/abc123 uvicorn mh100_app.main:app --port 8100

    # Live mode (requires hardware – all instruments report disconnected/unsupported until drivers implemented)
    MH100_MODE=LIVE uvicorn mh100_app.main:app --port 8100

    # Live mode with the Raman file-watcher pointed at a real LabSpec 6 export folder (the sensor bus,
    # TE controller, and camera still report disconnected/unsupported -- only the Raman path has an
    # implemented, documented-format parser; see backend/mh100_app/adapters/live.py)
    MH100_MODE=LIVE MH100_LIVE_RAMAN_WATCH_DIR=/path/to/labspec/export uvicorn mh100_app.main:app --port 8100
"""
from __future__ import annotations

import logging
import os
import pathlib
import threading

from fastapi import FastAPI, Body, Request
from fastapi.middleware.cors import CORSMiddleware
from .spa import SPAStaticFiles
from mh100 import _lazy
from fastapi.responses import JSONResponse

from . import __version__, data_home, home_workspace
from .api import configure, router
from .models import Mode
from .kinetics_api import router as kinetics_router
from .protocol_api import configure as configure_protocols
from .protocol_api import router as protocol_router
from .stage_api import router as stage_router
from .setup_api import router as setup_router
from .run_control import router as run_control_router
from .portal_api import router as portal_router
from .evidence_api import router as evidence_router
from . import labspec_watch
from . import raman_peaks
from .capillaries import router as capillaries_router
from .gauge import router as gauge_router
from .studies import router as studies_router
from .run_review import router as run_review_router
from .kinetics_review import router as kinetics_review_router
from .analysis_eligibility import router as eligibility_router
from .package_reopen import router as package_reopen_router
from .onset import router as onset_router
from .reactor_map_api import router as reactor_map_router
from .kinetics_runs_api import router as kinetics_runs_router
from .figure_runs_api import router as figure_runs_router
from .front_analysis_api import router as front_router
from . import security
from .security import api_key_middleware, configured_api_key
from .storage import Storage
from .telemetry import TelemetryBus

logger = logging.getLogger("mh100")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

# ---------------------------------------------------------------------------
# Configuration from environment
# ---------------------------------------------------------------------------

HOME = data_home.is_home()               # home mode: saved runs only, no instrument is opened (home_workspace.py)
MODE = Mode.LIVE if HOME else Mode(os.environ.get("MH100_MODE", "SIMULATION"))
REPLAY_DIR = os.environ.get("MH100_REPLAY_DIR", "")
DATA_DIR = data_home.data_dir()  # lab_data at the repository root unless MH100_DATA_DIR says otherwise
SAMPLE_INTERVAL = float(os.environ.get("MH100_SAMPLE_INTERVAL", "0.5"))
PORT = int(os.environ.get("MH100_PORT", "8100"))
# Folder LabSpec 6 is configured to auto-export .txt spectra into (docs/integration_architecture.md Sec.1).
# Unset by default: LiveRaman then stays "disconnected" exactly as before, same as the other LIVE adapters,
# until someone actually points it at a real export folder.
LIVE_RAMAN_WATCH_DIR = os.environ.get("MH100_LIVE_RAMAN_WATCH_DIR") or None
# Optional LabVIEW CSV export: requires a real, operator-verified file source and
# stable canonical telemetry channel names. When absent the DAQ stays unsupported.
LIVE_DAQ_CSV_PATH = os.environ.get("MH100_LIVE_DAQ_CSV_PATH") or None
# Optional LabSpec microscope image export (not camera acquisition control).
LIVE_CAMERA_IMAGE_DIR = os.environ.get("MH100_LIVE_CAMERA_IMAGE_DIR") or None
LIVE_CAMERA_UM_PER_PX = os.environ.get("MH100_LIVE_CAMERA_UM_PER_PX") or None
LIVE_CAMERA_SIGMA_UM_PER_PX = os.environ.get("MH100_LIVE_CAMERA_SIGMA_UM_PER_PX") or None
# Serial port the TE Technology controller's virtual COM port shows up on. Defaults to the repo's own
# prior observation (COM9, docs/tec_integration_decision.md item 4) but is overridable since that
# assignment can change across reboots/machines.
# No default: the TE software on the ThinkCentre owns COM9, so a direct serial reader must be an explicit choice and is
# mutually exclusive with the TE log reader (adapters/te_log.py::resolve_te_source).
LIVE_TE_CONTROLLER_PORT = os.environ.get("MH100_LIVE_TE_CONTROLLER_PORT") or None
# Which of the two candidate protocols (see LiveTETemperatureController's docstring, 2026-11-17 finding)
# the physical controller actually speaks: "tc720" (USB, default) or "rs485" (TC-24-25-family, addressed).
# This repo cannot determine which from software alone -- it's a one-glance physical check (nameplate, or
# USB-B vs RS-485 terminal on the rear panel), so the operator sets it here once they've looked.
LIVE_TE_CONTROLLER_PROTOCOL_FAMILY = os.environ.get("MH100_LIVE_TE_CONTROLLER_PROTOCOL_FAMILY", "tc720")
# CORS origins allowed to call this API (audit fix, 2026-11-17: this used to be the unconditional
# allow_origins=["*"] below, with no configured access control at all -- see security.py). Defaults to
# the Vite dev server's own origins so `npm run dev` keeps working with zero configuration; an operator
# exposing this app beyond their own machine should narrow this to the dashboard's real origin(s) AND
# set MH100_API_KEY (security.py) -- CORS alone is not an access-control mechanism, it only restricts
# which browser origins are allowed to read the response.
CORS_ALLOWED_ORIGINS = [o.strip() for o in os.environ.get(
    "MH100_CORS_ALLOWED_ORIGINS", "http://localhost:5173,http://127.0.0.1:5173").split(",") if o.strip()]

# ---------------------------------------------------------------------------
# Adapter factory
# ---------------------------------------------------------------------------


def _make_bus() -> TelemetryBus:
    if HOME:                # whatever the environment names, nothing is opened: every channel stays missing
        from .adapters.live import LiveCamera, LiveCompositeSensors, LiveRaman, LiveSerialSensors
        return TelemetryBus(LiveCompositeSensors((LiveSerialSensors(),)), LiveCamera(), LiveRaman(watch_dir=None), mode=MODE,
                            sample_interval_s=SAMPLE_INTERVAL)
    if MODE == Mode.SIMULATION:
        from .adapters.simulation import Scenario, SimCamera, SimRaman, SimSensors
        scenario = Scenario()
        sensors = SimSensors(scenario)
        camera = SimCamera(scenario)
        raman = SimRaman(scenario)
    elif MODE == Mode.REPLAY:
        from .adapters.replay import ReplayCamera, ReplayRaman, ReplaySensors, ReplaySet
        rs = ReplaySet(REPLAY_DIR)
        sensors = ReplaySensors(rs)
        camera = ReplayCamera(rs)
        raman = ReplayRaman(rs)
    elif MODE == Mode.LIVE:
        from .adapters.live import (LiveCamera, LiveCompositeSensors, LiveLabviewCsvBridge,
                                     LiveImageDirectoryCamera, LiveRaman, LiveSerialSensors, LiveTETemperatureController)
        # LiveSerialSensors listed first so the TE controller's real t_rail_c/t_rail_setpoint_c values
        # take priority over its still-stubbed versions of the same two channels (see
        # LiveCompositeSensors' docstring); LiveSerialSensors alone still owns the DAQ-only channels
        # (pressure/flow), which stay honestly missing until a real DAQ is selected.
        from .adapters.te_log import LiveTELogReader, resolve_te_log_config, resolve_te_source
        from .adapters.phd_ultra import LivePhdUltraPump, resolve_pump_config
        from .adapters.bronkhorst import LiveBronkhorst, resolve_bronkhorst_config
        pump_cfg = resolve_pump_config(os.environ, live=True)
        bronk_cfg = resolve_bronkhorst_config(os.environ, live=True)
        te_log_cfg = resolve_te_log_config(os.environ, live=True)
        if te_log_cfg is not None and not te_log_cfg.checkpoint_path:      # resume after a backend restart from a saved cursor
            import dataclasses
            os.makedirs(DATA_DIR, exist_ok=True)
            te_log_cfg = dataclasses.replace(te_log_cfg, checkpoint_path=os.path.join(DATA_DIR, "te_log_checkpoint.json"))
        te_source = resolve_te_source(os.environ, live=True)   # "log" | "serial" | None; both set is an error
        members = [LiveLabviewCsvBridge(LIVE_DAQ_CSV_PATH)
                   if LIVE_DAQ_CSV_PATH else LiveSerialSensors(),
                   # With the TE software's log configured, the TE software owns COM9: never open the port here too.
                   ]
        if te_source == "log":
            members.append(LiveTELogReader(te_log_cfg))
        elif te_source == "serial":
            members.append(LiveTETemperatureController(port=LIVE_TE_CONTROLLER_PORT, protocol_family=LIVE_TE_CONTROLLER_PROTOCOL_FAMILY))
        if pump_cfg is not None:
            members.append(LivePhdUltraPump(pump_cfg.port, pump_cfg.baud))
        if bronk_cfg is not None:
            members.append(LiveBronkhorst(bronk_cfg.port, bronk_cfg.baud))
        # Desktop controller (Controller/) owns the ports and writes CSV feeds; refuses to combine with the above.
        from .adapters.controller_feed import controller_feed_members
        members.extend(controller_feed_members(os.environ) or [])
        sensors = LiveCompositeSensors(tuple(members))
        camera = (LiveImageDirectoryCamera(
            LIVE_CAMERA_IMAGE_DIR,
            um_per_px=float(LIVE_CAMERA_UM_PER_PX) if LIVE_CAMERA_UM_PER_PX else None,
            sigma_um_per_px=float(LIVE_CAMERA_SIGMA_UM_PER_PX) if LIVE_CAMERA_SIGMA_UM_PER_PX else None,
        ) if LIVE_CAMERA_IMAGE_DIR else LiveCamera())
        raman = LiveRaman(watch_dir=LIVE_RAMAN_WATCH_DIR)
    else:
        raise ValueError(f"unknown mode {MODE}")
    return TelemetryBus(sensors, camera, raman, mode=MODE, sample_interval_s=SAMPLE_INTERVAL)


# ---------------------------------------------------------------------------
# App
# ---------------------------------------------------------------------------

app = FastAPI(
    title="MH-100 Laboratory Monitoring",
    version=__version__,
    description="Methane-hydrate capillary microreactor monitoring dashboard. "
                "This application is MONITORING ONLY – it does not actuate pumps, "
                "BPR, pressure regulators, or TEC controllers.",
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=CORS_ALLOWED_ORIGINS,   # MH100_CORS_ALLOWED_ORIGINS; defaults to the Vite dev server only
    allow_methods=["*"],
    allow_headers=["*"],
)
# Opt-in shared-key access control (security.py) -- a no-op unless MH100_API_KEY is set. Registered
# after CORSMiddleware so CORS preflight (OPTIONS) requests are still answered correctly; the actual
# key check runs on every request once this middleware fires.
app.middleware("http")(api_key_middleware)
if configured_api_key() is None:  # individual users, when any exist, are checked per request
    logger.warning("MH100_API_KEY is not set -- the API has NO access control. Fine for a single, "
                    "isolated lab bench; set MH100_API_KEY before exposing this app to any network "
                    "wider than this one machine (see mh100_app/security.py).")


@app.get("/api/auth/status")
async def auth_status(request: Request):
    who = security.request_principal(request.headers, request.query_params)
    return {"required": security.access_control_on(), "authenticated": who is not None,
            "user": who.username if who else None, "role": who.role if who else None,
            "individual_users": security.users_exist()}


@app.post("/api/auth/login")
async def auth_login(request: Request, body: dict = Body(...)):
    username, password, provided_key = body.get("username"), body.get("password"), body.get("api_key")
    who = None
    if not security.access_control_on():
        who = security.Principal(None, "operator", "open")
    elif isinstance(username, str) and username:
        if security.login_throttled(username):
            return JSONResponse({"error": "too many failed sign-in attempts; wait a minute and try again"}, status_code=429)
        if isinstance(password, str):
            who = security.authenticate_user(username, password)
        if who is None:
            security.note_login_failure(username)
            return JSONResponse({"error": "invalid username or password"}, status_code=401)
    else:
        required = configured_api_key()
        if required is None or not isinstance(provided_key, str) or not security.hmac.compare_digest(provided_key, required):
            return JSONResponse({"error": "invalid lab monitoring access key"}, status_code=401)
        who = security.shared_key_principal()
    response = JSONResponse({"authenticated": True, "required": security.access_control_on(), "user": who.username, "role": who.role})
    if who.via != "open":
        response.set_cookie(
            key=security.SESSION_COOKIE_NAME, value=security.mint_session(who.username or security.SHARED_KEY_ACTOR, who.via),
            httponly=True, secure=request.url.scheme == "https",
            samesite="strict", path="/", max_age=security.SESSION_TTL_SECONDS)
    return response


@app.post("/api/auth/logout")
async def auth_logout():
    response = JSONResponse({"authenticated": False})
    response.delete_cookie(security.SESSION_COOKIE_NAME, path="/", samesite="strict")
    return response


app.include_router(router)
app.include_router(protocol_router)
app.include_router(kinetics_router)
app.include_router(stage_router)
app.include_router(setup_router)
app.include_router(run_control_router)
app.include_router(portal_router)
app.include_router(evidence_router)
app.include_router(labspec_watch.router)
app.include_router(raman_peaks.router)
app.include_router(capillaries_router)
app.include_router(gauge_router)
app.include_router(studies_router)
app.include_router(run_review_router)
app.include_router(kinetics_review_router)
app.include_router(eligibility_router)
app.include_router(package_reopen_router)
app.include_router(onset_router)
app.include_router(reactor_map_router)
app.include_router(kinetics_runs_router)
app.include_router(figure_runs_router)
app.include_router(front_router)

# Serve frontend build if present
_frontend = pathlib.Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _frontend.exists():
    app.mount("/", SPAStaticFiles(directory=str(_frontend), html=True), name="frontend")


@app.on_event("startup")
async def startup():
    data_home.claim(DATA_DIR)  # one app per data folder
    storage = Storage(DATA_DIR)
    if HOME:
        home_workspace.prepare(storage)
    bus = _make_bus()
    configure(bus, storage)
    configure_protocols(storage)
    labspec_watch.configure(DATA_DIR)
    if not HOME:
        labspec_watch.start()  # reads LabSpec's auto-save folder once one is set on Raman & Microscope; idle until then
    await bus.start()
    logger.info("MH-100 app started — mode=%s, version=%s", "HOME" if HOME else MODE.value, __version__)
    # The scientific libraries (CoolProp, pandas, scipy, matplotlib) are imported on first use so the app answers within
    # ~2 s of starting; load them now in the background so the first calculation does not wait for them either.
    threading.Thread(target=_lazy.warm, name="warm-libraries", daemon=True).start()


@app.on_event("shutdown")
async def shutdown():
    from .api import _bus
    await labspec_watch.stop()
    if _bus:
        await _bus.stop()
    logger.info("MH-100 app shut down")
