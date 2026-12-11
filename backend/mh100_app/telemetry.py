"""Telemetry bus: async sampling loop, ring buffers, stale detection, WebSocket broadcast.

Architecture
------------
TelemetryBus owns one set of adapters (sensors, camera, raman) and runs an asyncio
sampling loop at a configurable rate.  Each sample frame is:
  1. pushed into per-channel ring buffers (for history queries)
  2. broadcast to all connected WebSocket clients as JSON
  3. checked for staleness / missing channels

The bus does NOT interpolate, extrapolate, or fabricate values.  A missing or stale
channel is forwarded as-is (quality=missing or quality=stale).
"""
from __future__ import annotations

import asyncio
import collections
import logging
import time
from typing import TYPE_CHECKING

from dataclasses import dataclass

from . import clock
from .models import EventRecord, Mode, Quality, TelemetryFrame

if TYPE_CHECKING:
    from .adapters.base import CameraAdapter, RamanAdapter, SensorAdapter

logger = logging.getLogger("mh100.telemetry")

# ---------------------------------------------------------------------------
# Ring buffer
# ---------------------------------------------------------------------------

class RingBuffer:
    """Fixed-size deque of TelemetryFrame dicts (or any item)."""
    def __init__(self, maxlen: int = 36_000):
        self._buf: collections.deque = collections.deque(maxlen=maxlen)

    def append(self, item):
        self._buf.append(item)

    def last(self, n: int = 1):
        return list(self._buf)[-n:]

    def since(self, t_s: float):
        return [f for f in self._buf if f.get("t_s", 0) >= t_s]

    def all(self):
        return list(self._buf)

    def __len__(self):
        return len(self._buf)


# ---------------------------------------------------------------------------
# Active Instrument Setup source (set by setup_api; replaced atomically on every activation)
# ---------------------------------------------------------------------------

@dataclass(frozen=True)
class ActiveSource:
    revision: int
    mode: str                  # "SIMULATION" | "CSV_IMPORT"
    pressure_basis: str = "unknown"


# ---------------------------------------------------------------------------
# Bus
# ---------------------------------------------------------------------------

class TelemetryBus:
    def __init__(
        self,
        sensors: SensorAdapter,
        camera: CameraAdapter | None = None,
        raman: RamanAdapter | None = None,
        mode: Mode = Mode.SIMULATION,
        sample_interval_s: float = 0.5,
        stale_after_s: float = 5.0,
        ring_size: int = 36_000,
    ):
        self.sensors = sensors
        self.camera = camera
        self.raman = raman
        self.mode = mode
        self.sample_interval_s = sample_interval_s
        self.stale_after_s = stale_after_s
        self.ring = RingBuffer(ring_size)
        self.events: list[dict] = []
        self._ws_clients: set[asyncio.Queue] = set()
        self._task: asyncio.Task | None = None
        self._running = False
        self.experiment_id: str | None = None
        self.recording = False
        # Assigned by api.configure(); never persist frames outside an explicit recording.
        self.record_sink = None
        self.record_failure_handler = None
        self.recording_fault: str | None = None
        self.t0: float = 0.0
        self.source_config: ActiveSource | None = None
        # Run Control: while a run records, only frames of ITS bound configuration revision are written to the
        # experiment; frames of any other revision are counted, not attributed to the run.
        self.recording_revision: int | None = None
        self.foreign_samples_skipped = 0
        # Called with (experiment_id, frame) after each frame is recorded, e.g. to log alarm changes as run events.
        self.frame_hook = None

    # -- lifecycle ----------------------------------------------------------

    async def start(self):
        await self.sensors.connect()
        if self.camera:
            await self.camera.connect()
        if self.raman:
            await self.raman.connect()
        self._running = True
        self.t0 = time.monotonic()
        self._task = asyncio.create_task(self._loop())
        logger.info("telemetry bus started, mode=%s, interval=%.2fs", self.mode.value, self.sample_interval_s)

    async def stop(self):
        self._running = False
        if self._task:
            self._task.cancel()
            try:
                await self._task
            except asyncio.CancelledError:
                pass
        await self.sensors.disconnect()
        if self.camera:
            await self.camera.disconnect()
        if self.raman:
            await self.raman.disconnect()
        logger.info("telemetry bus stopped")

    # -- sampling loop ------------------------------------------------------

    async def _loop(self):
        while self._running:
            t = time.monotonic() - self.t0
            # Captured BEFORE the read: a sample read under one revision is stamped with that revision even if
            # the active source changes while the read is in flight, so consumers can discard it as late.
            cfg = self.source_config
            try:
                samples = await self.sensors.read(t)
            except Exception:
                logger.exception("sensor read failed at t=%.2f", t)
                await asyncio.sleep(self.sample_interval_s)
                continue

            frame = TelemetryFrame(
                t_s=t,
                mode=self.mode,
                values=samples,
                experiment_id=self.experiment_id,
                recording=self.recording,
                sampled_wall_unix_s=time.time(),
                sampled_qpc_s=clock.qpc_s(),
                source_mode=cfg.mode if cfg else None,
                config_revision=cfg.revision if cfg else None,
            )
            fd = frame.model_dump(mode="json")
            if cfg is not None and cfg.mode == "SIMULATION" and self.mode == Mode.SIMULATION:
                from .source_config import normalize_sim_frame
                fd["normalized"] = normalize_sim_frame(fd, cfg.revision, cfg.pressure_basis)
            if self.recording and self.experiment_id:
                try:
                    if self.record_sink is None:
                        raise RuntimeError("no experiment storage writer configured")
                    if self.recording_revision is not None and fd.get("config_revision") != self.recording_revision:
                        self.foreign_samples_skipped += 1
                    else:
                        self.record_sink(self.experiment_id, fd)
                        if self.frame_hook is not None:
                            try:
                                self.frame_hook(self.experiment_id, fd)
                            except Exception:
                                logger.exception("frame hook failed")      # never stops the recording
                except Exception:
                    # A disk fault is a FAILED recording, never a merely logged
                    # warning with a still-green recording banner. In-memory
                    # telemetry can continue, but scientific evidence cannot.
                    failed_id = self.experiment_id
                    self.recording_fault = "Experiment recording failed: inspect disk/storage and event log."
                    logger.exception("Experiment %s recording failed; stopping evidence capture", failed_id)
                    event = self.record_event("recording_write_failed", self.recording_fault)
                    self.recording = False
                    self.experiment_id = None
                    fd["recording"] = False
                    fd["recording_error"] = True
                    if self.record_failure_handler is not None:
                        try:
                            self.record_failure_handler(failed_id, t, event)
                        except Exception:
                            logger.exception("Unable to persist the failed status of experiment %s", failed_id)
            self.ring.append(fd)
            await self._broadcast(fd)
            await asyncio.sleep(self.sample_interval_s)

    # -- WS broadcast -------------------------------------------------------

    def subscribe(self) -> asyncio.Queue:
        q: asyncio.Queue = asyncio.Queue(maxsize=64)
        self._ws_clients.add(q)
        return q

    def unsubscribe(self, q: asyncio.Queue):
        self._ws_clients.discard(q)

    async def _broadcast(self, data: dict):
        dead = []
        for q in self._ws_clients:
            try:
                q.put_nowait(data)
            except asyncio.QueueFull:
                dead.append(q)
        for q in dead:
            self._ws_clients.discard(q)

    # -- events -------------------------------------------------------------

    def record_event(self, label: str, detail: str = "", channel: str | None = None):
        t = time.monotonic() - self.t0
        ev = EventRecord(t_s=t, label=label, detail=detail, channel=channel, experiment_id=self.experiment_id).model_dump(mode="json")
        self.events.append(ev)
        return ev

    # -- queries ------------------------------------------------------------

    def latest(self) -> dict | None:
        buf = self.ring.last(1)
        return buf[0] if buf else None

    def history(self, since_s: float | None = None, last_n: int | None = None):
        if since_s is not None:
            return self.ring.since(since_s)
        if last_n is not None:
            return self.ring.last(last_n)
        return self.ring.all()

    def instruments(self):
        now = time.monotonic() - self.t0
        out = []
        # LiveCompositeSensors (LIVE mode) wraps several independent adapters -- e.g. the TE controller
        # and the still-stubbed DAQ serial sensors -- behind the single SensorAdapter interface the
        # sampling loop needs. Reporting only the composite's own generic status would hide exactly the
        # detail a reader most needs (which protocol_family the TE controller is using, whether it's
        # actually identified) behind one undifferentiated "sensors" row (audit fix, 2026-11-17: this
        # is what let the frontend keep showing stale TEC-protocol text -- there was no per-adapter
        # status for it to show in the first place). Surface each member individually when present.
        members = getattr(self.sensors, "members", None)
        if members:
            for m in members:
                out.append(m.status(now, self.stale_after_s).model_dump(mode="json"))
        else:
            out.append(self.sensors.status(now, self.stale_after_s).model_dump(mode="json"))
        if self.camera:
            out.append(self.camera.status(now, self.stale_after_s).model_dump(mode="json"))
        if self.raman:
            out.append(self.raman.status(now, self.stale_after_s).model_dump(mode="json"))
        return out
