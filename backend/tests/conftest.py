"""Shared fixtures for backend tests."""
from __future__ import annotations

import asyncio
import pathlib
import sys

import pytest
import pytest_asyncio

# Ensure the repo src and backend packages are importable
ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "backend"))

from httpx import ASGITransport, AsyncClient

from mh100_app.adapters.simulation import Scenario, SimCamera, SimRaman, SimSensors
from mh100_app.api import configure
from mh100_app.main import app
from mh100_app.models import Mode
from mh100_app.protocol_api import configure as configure_protocols
from mh100_app.storage import Storage
from mh100_app.telemetry import TelemetryBus

DEMO_DIR = pathlib.Path(__file__).resolve().parent.parent / "mh100_app" / "fixtures" / "demo_run"


@pytest_asyncio.fixture
async def bus():
    scenario = Scenario()
    sensors = SimSensors(scenario)
    camera = SimCamera(scenario)
    raman = SimRaman(scenario)
    b = TelemetryBus(sensors, camera, raman, mode=Mode.SIMULATION, sample_interval_s=0.1)
    await b.start()
    # let a few samples accumulate
    await asyncio.sleep(0.35)
    yield b
    await b.stop()


@pytest.fixture
def storage(tmp_path):
    return Storage(str(tmp_path / "test_data"))


@pytest_asyncio.fixture
async def client(bus, storage):
    configure(bus, storage)
    configure_protocols(storage)
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://test") as ac:
        yield ac
