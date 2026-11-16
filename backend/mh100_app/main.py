"""MH-100 Laboratory Monitoring Application – FastAPI entry point.

Usage:
    # Simulation mode (default)
    cd backend && uvicorn mh100_app.main:app --reload --port 8100

    # Replay mode (point to a recorded dataset)
    MH100_MODE=REPLAY MH100_REPLAY_DIR=../mh100_data/experiments/abc123 uvicorn mh100_app.main:app --port 8100

    # Live mode (requires hardware – all instruments report disconnected/unsupported until drivers implemented)
    MH100_MODE=LIVE uvicorn mh100_app.main:app --port 8100
"""
from __future__ import annotations

import logging
import os
import pathlib

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from . import __version__
from .api import configure, router
from .models import Mode
from .kinetics_api import router as kinetics_router
from .protocol_api import configure as configure_protocols
from .protocol_api import router as protocol_router
from .storage import Storage
from .telemetry import TelemetryBus

logger = logging.getLogger("mh100")
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(name)s %(levelname)s %(message)s")

# ---------------------------------------------------------------------------
# Configuration from environment
# ---------------------------------------------------------------------------

MODE = Mode(os.environ.get("MH100_MODE", "SIMULATION"))
REPLAY_DIR = os.environ.get("MH100_REPLAY_DIR", "")
DATA_DIR = os.environ.get("MH100_DATA_DIR", "mh100_data")
SAMPLE_INTERVAL = float(os.environ.get("MH100_SAMPLE_INTERVAL", "0.5"))
PORT = int(os.environ.get("MH100_PORT", "8100"))

# ---------------------------------------------------------------------------
# Adapter factory
# ---------------------------------------------------------------------------


def _make_bus() -> TelemetryBus:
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
        from .adapters.live import LiveCamera, LiveRaman, LiveSerialSensors
        sensors = LiveSerialSensors()
        camera = LiveCamera()
        raman = LiveRaman()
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
    allow_origins=["*"],           # dev convenience; tighten for production
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)
app.include_router(protocol_router)
app.include_router(kinetics_router)

# Serve frontend build if present
_frontend = pathlib.Path(__file__).resolve().parent.parent.parent / "frontend" / "dist"
if _frontend.exists():
    app.mount("/", StaticFiles(directory=str(_frontend), html=True), name="frontend")


@app.on_event("startup")
async def startup():
    storage = Storage(DATA_DIR)
    bus = _make_bus()
    configure(bus, storage)
    configure_protocols(storage)
    await bus.start()
    logger.info("MH-100 app started — mode=%s, version=%s", MODE.value, __version__)


@app.on_event("shutdown")
async def shutdown():
    from .api import _bus
    if _bus:
        await _bus.stop()
    logger.info("MH-100 app shut down")
