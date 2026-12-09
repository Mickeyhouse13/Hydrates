"""REST + WebSocket API for the MH-100 dashboard.

Every response includes the current mode.  LIVE mode never claims connected
unless hardware is verified.  Simulated values are always tagged kind=simulated.
"""
from __future__ import annotations

import asyncio
import io
import json
import logging
import time
from typing import TYPE_CHECKING

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect
from fastapi.responses import JSONResponse, StreamingResponse

from . import __version__
from . import security
from .channels import CHANNELS
from .models import ExperimentCreate, Mode
from .physics import (
    analyze_frames,
    calibration,
    classify_raman,
    fluid_estimate_c,
    hydro_summary,
    induction_planning_summary,
    mass_transfer_summary,
    nucleation_summary,
    plugging_prediction,
    restriction_indicator,
    solubility_summary,
    t_eq_c,
)

if TYPE_CHECKING:
    from .storage import Storage
    from .telemetry import TelemetryBus

logger = logging.getLogger("mh100.api")

router = APIRouter()

# These are set by main.py at startup
_bus: TelemetryBus | None = None
_storage: Storage | None = None


def configure(bus: "TelemetryBus", storage: "Storage"):
    global _bus, _storage
    _bus, _storage = bus, storage
    bus.record_sink = storage.append_telemetry
    def on_record_failure(eid: str, t_s: float, event: dict):
        storage.update_experiment(eid, status="failed", stopped_t_s=t_s)
        storage.append_event(eid, event)
    bus.record_failure_handler = on_record_failure
    from . import setup_api
    setup_api.configure(bus, storage)      # restores the active Instrument Setup revision
    from . import run_control
    run_control.configure(bus, storage)    # runs left open by a previous process become 'interrupted'
    from . import portal_api
    portal_api.configure(bus, storage)     # Experimental Portal: read-only review + annotations


def bus() -> "TelemetryBus":
    assert _bus is not None
    return _bus


def store() -> "Storage":
    assert _storage is not None
    return _storage


# ---------------------------------------------------------------------------
# System
# ---------------------------------------------------------------------------

@router.get("/api/status")
async def status():
    b = bus()
    return {
        "mode": b.mode.value,
        "version": __version__,
        "channels": len(CHANNELS),
        "uptime_s": time.monotonic() - b.t0 if b._running else 0,
        "running": b._running,
        "experiment_id": b.experiment_id,
        "recording": b.recording,
        "recording_fault": b.recording_fault,
        "ring_size": len(b.ring),
        "ws_clients": len(b._ws_clients),
        "instruments": b.instruments(),
    }


@router.get("/api/mode")
async def get_mode():
    return {"mode": bus().mode.value}


@router.post("/api/mode")
async def set_mode(mode: str):
    try:
        m = Mode(mode)
    except ValueError:
        return JSONResponse({"error": f"invalid mode: {mode}"}, 400)
    # changing mode requires a bus restart — the caller triggers that via main.py
    return {"mode": m.value, "note": "mode change requires app restart to take effect"}


@router.get("/api/channels")
async def list_channels():
    return {k: v.model_dump(mode="json") for k, v in CHANNELS.items()}


@router.get("/api/instruments")
async def instruments():
    return {"mode": bus().mode.value, "instruments": bus().instruments()}


# ---------------------------------------------------------------------------
# Telemetry
# ---------------------------------------------------------------------------

@router.get("/api/telemetry/latest")
async def telemetry_latest():
    f = bus().latest()
    if not f:
        return {"frame": None, "mode": bus().mode.value}
    return {"frame": f, "mode": bus().mode.value}


@router.get("/api/telemetry/history")
async def telemetry_history(since_s: float | None = None, last_n: int | None = Query(None, le=36000)):
    return {"frames": bus().history(since_s=since_s, last_n=last_n), "mode": bus().mode.value}


# ---------------------------------------------------------------------------
# Video / imaging
# ---------------------------------------------------------------------------

@router.get("/api/video/frame")
async def video_frame():
    cam = bus().camera
    if cam is None or not cam._connected:
        return JSONResponse({"error": "camera not connected", "mode": bus().mode.value}, 503)
    t = time.monotonic() - bus().t0
    result = await cam.frame(t)
    if result is None:
        return JSONResponse({"error": "no frame available"}, 503)
    frame_arr, meta = result
    # encode as JPEG
    try:
        from PIL import Image
        img = Image.fromarray(frame_arr)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=85)
        buf.seek(0)
        headers = {
            "X-Frame-Meta": json.dumps(meta),
            "X-Mode": bus().mode.value,
        }
        return StreamingResponse(buf, media_type="image/jpeg", headers=headers)
    except Exception as e:
        return JSONResponse({"error": str(e)}, 500)


@router.get("/api/video/stream")
async def video_stream():
    """MJPEG stream of camera frames."""
    cam = bus().camera
    if cam is None or not cam._connected:
        return JSONResponse({"error": "camera not connected"}, 503)

    async def generate():
        while True:
            t = time.monotonic() - bus().t0
            result = await cam.frame(t)
            if result is not None:
                frame_arr, meta = result
                from PIL import Image
                img = Image.fromarray(frame_arr)
                buf = io.BytesIO()
                img.save(buf, format="JPEG", quality=80)
                data = buf.getvalue()
                yield (
                    b"--frame\r\n"
                    b"Content-Type: image/jpeg\r\n"
                    b"Content-Length: " + str(len(data)).encode() + b"\r\n\r\n"
                    + data + b"\r\n"
                )
            await asyncio.sleep(1.0 / (cam.fps or 10))

    return StreamingResponse(generate(), media_type="multipart/x-mixed-replace; boundary=frame")


@router.post("/api/video/analyze")
async def video_analyze(
    roi_y0: int = 0, roi_y1: int = -1, roi_x0: int = 0, roi_x1: int = -1,
    n_frames: int = Query(100, le=1000), baseline_n: int = 20,
):
    """Run nucleation detection + front tracking on the last n_frames from camera."""
    cam = bus().camera
    if cam is None or not cam._connected:
        return JSONResponse({"error": "camera not connected"}, 503)
    # collect frames
    import numpy as np
    frames, t_arr = [], []
    t = time.monotonic() - bus().t0
    for i in range(n_frames):
        ti = t - (n_frames - 1 - i) * (1.0 / (cam.fps or 10))
        result = await cam.frame(ti)
        if result:
            f, m = result
            frames.append(f)
            t_arr.append(m.get("t_s", ti))
    if not frames:
        return JSONResponse({"error": "no frames collected"}, 400)
    roi = (roi_y0, roi_y1 if roi_y1 > 0 else frames[0].shape[0], roi_x0, roi_x1 if roi_x1 > 0 else frames[0].shape[1])
    if cam.um_per_px is None:
        return JSONResponse({"error": "camera pixel calibration not verified; cannot perform dimensional analysis"}, 422)
    um_per_px = cam.um_per_px
    sigma = cam.um_per_px_sigma
    if sigma is None:
        return JSONResponse({"error": "camera pixel calibration uncertainty not documented"}, 422)
    result = analyze_frames(frames, t_arr, roi,
                            calibration(um_per_px=um_per_px, sigma=sigma, method="adapter calibration"),
                            baseline_n)
    return {"analysis": result, "mode": bus().mode.value}


# ---------------------------------------------------------------------------
# Raman
# ---------------------------------------------------------------------------

@router.get("/api/raman/latest")
async def raman_latest():
    ram = bus().raman
    if ram is None or not ram._connected:
        return JSONResponse({"error": "raman not connected", "mode": bus().mode.value}, 503)
    t = time.monotonic() - bus().t0
    spec = await ram.spectrum(t)
    if spec is None:
        return {"spectrum": None, "mode": bus().mode.value}
    return {"spectrum": spec.model_dump(mode="json"), "mode": bus().mode.value}


@router.post("/api/raman/classify")
async def raman_classify(resolution_cm1: float = 4.0):
    ram = bus().raman
    if ram is None or not ram._connected:
        return JSONResponse({"error": "raman not connected"}, 503)
    t = time.monotonic() - bus().t0
    spec = await ram.spectrum(t)
    if spec is None:
        return JSONResponse({"error": "no spectrum available"}, 400)
    result = classify_raman(spec.x_cm1, spec.y, resolution_cm1)
    return {"classification": result, "mode": bus().mode.value}


# ---------------------------------------------------------------------------
# Analysis / physics
# ---------------------------------------------------------------------------

@router.get("/api/analysis/equilibrium")
async def equilibrium(p_bar: float = 50.0, gas: str = "CH4"):
    from .physics import equilibrium_key
    key = equilibrium_key(gas)
    return {"t_eq_c": t_eq_c(p_bar, gas), "p_bar": p_bar, "gas": key,
            "note": "Klauda-Sandler via p2f" + (" (CO2 + water, cached 15-44.5 bar; model only)" if key == "CO2" else "")
            if key else f"no hydrate equilibrium curve for {gas}"}


@router.get("/api/analysis/hydro")
async def hydro(
    id_um: int = 100, l_cool_mm: float = 50, p_bar: float = 50,
    t_c: float = 4.4, q_g_ul_min: float = 1.84, q_l_ul_min: float = 1.0,
):
    return {"hydro": hydro_summary(id_um, l_cool_mm, p_bar, t_c, q_g_ul_min, q_l_ul_min), "mode": bus().mode.value}


@router.get("/api/analysis/restriction")
async def restriction():
    """Fail closed: two coarse WIKA absolute sensors cannot quantify plugging onset.

    A synthetic dP trace may be plotted in SIMULATION but is NOT a validated
    restriction/plugging metric. Never substitute nominal P/T/Q to produce a
    severity badge when real measurement channels are missing.
    """
    return {
        "available": False,
        "restriction": None,
        "mode": bus().mode.value,
        "reason": "NOT VALIDATED: differential pressure is presently estimated from two "
                  "WIKA A-10 absolute transducers (approximately 1770 mbar combined "
                  "uncertainty). Expected early film/plugging signatures are far smaller. "
                  "A calibrated dedicated differential-pressure transducer and an "
                  "experimentally validated interpretation are required.",
    }


@router.get("/api/analysis/plugging")
async def plugging():
    return plugging_prediction()


@router.get("/api/analysis/solubility")
async def solubility(p_bar: float = 50.0, t_c: float = 4.4):
    """Equilibrium dissolved-CH₄ concentration C*(P,T). MODEL (Böttger 2016 fit), carries extrapolation flag."""
    return solubility_summary(p_bar, t_c)


@router.get("/api/analysis/mass_transfer")
async def mass_transfer(
    d_um: float = 100.0, p_bar: float = 50.0, t_c: float = 4.4,
    gas_holdup: float = 0.155, u_liq_mm_s: float = 2.0,
):
    """Film-theory liquid-side mass transfer (kL, a, kLa, dissolution length). EXPERIMENTALLY UNVALIDATED."""
    return mass_transfer_summary(d_um, p_bar, t_c, gas_holdup=gas_holdup, u_liq_mm_s=u_liq_mm_s)


@router.get("/api/analysis/nucleation")
async def nucleation(p_bar: float = 50.0, subcooling_k: float = 2.0):
    """CNT nucleation driving force (supersaturation, ΔG*, r*, rate J). EXPERIMENTALLY UNVALIDATED (ASSUMED σ_sl, J0)."""
    return nucleation_summary(p_bar, subcooling_k)


@router.get("/api/analysis/induction_planning")
async def induction_planning(mean_induction_s: float = 600.0, t_c_multiple: float = 1.0, eps: float = 0.2):
    """Runs needed to estimate mean induction time to ±eps (sound exponential/Weibull campaign statistics)."""
    return induction_planning_summary(mean_induction_s, t_c_multiple, eps)


@router.get("/api/analysis/fluid_temperature")
async def fluid_temp(t_rail_c: float):
    t_fluid, sigma = fluid_estimate_c(t_rail_c)
    return {"t_fluid_c": t_fluid, "sigma_k": sigma, "kind": "estimated", "note": f"rail + {t_fluid - t_rail_c:.2f} K offset (±{sigma})"}


@router.get("/api/analysis/calibration")
async def cal():
    cam = bus().camera
    um = cam.um_per_px if cam else None
    sigma = getattr(cam, "um_per_px_sigma", None)
    return {"um_per_px": um, "um_per_px_sigma": sigma,
            "method": "adapter-reported" if um is not None and sigma is not None else "UNVERIFIED",
            "mode": bus().mode.value}


# ---------------------------------------------------------------------------
# Experiments
# ---------------------------------------------------------------------------

@router.get("/api/experiments")
async def list_experiments():
    return {"experiments": [e.model_dump(mode="json") for e in store().list_experiments()], "mode": bus().mode.value}


@router.post("/api/experiments")
async def create_experiment(req: ExperimentCreate):
    exp = store().create_experiment(req, bus().mode)
    return {"experiment": exp.model_dump(mode="json")}


@router.get("/api/experiments/{eid}")
async def get_experiment(eid: str):
    exp = store().get_experiment(eid)
    if not exp:
        return JSONResponse({"error": "not found"}, 404)
    return {"experiment": exp.model_dump(mode="json")}


@router.delete("/api/experiments/{eid}")
async def delete_experiment(eid: str):
    if bus().recording and bus().experiment_id == eid:
        return JSONResponse({"error": "stop active recording before deleting"}, 409)
    store().delete_experiment(eid)
    return {"deleted": eid}


@router.post("/api/experiments/{eid}/start")
async def start_experiment(eid: str):
    exp = store().get_experiment(eid)
    if exp is None:
        return JSONResponse({"error": "experiment not found"}, 404)
    if bus().recording:
        return JSONResponse({"error": "an experiment is already recording"}, 409)
    if exp.status != "created":
        return JSONResponse({"error": "experiment can only start from created status"}, 409)
    t = time.monotonic() - bus().t0
    store().update_experiment(eid, status="running", started_t_s=t)
    bus().experiment_id = eid
    bus().recording_fault = None
    bus().recording = True
    return {"started": eid, "t_s": t}


@router.post("/api/experiments/{eid}/stop")
async def stop_experiment(eid: str):
    if store().get_experiment(eid) is None:
        return JSONResponse({"error": "experiment not found"}, 404)
    if not bus().recording or bus().experiment_id != eid:
        return JSONResponse({"error": "specified experiment is not recording"}, 409)
    t = time.monotonic() - bus().t0
    bus().recording = False
    bus().experiment_id = None
    store().update_experiment(eid, status="stopped", stopped_t_s=t)
    return {"stopped": eid, "t_s": t}


@router.post("/api/experiments/{eid}/event")
async def add_event(eid: str, label: str, detail: str = "", channel: str | None = None):
    ev = bus().record_event(label, detail, channel)
    store().append_event(eid, ev)
    return {"event": ev}



def _require_active_evidence_run(eid: str):
    exp = store().get_experiment(eid)
    if exp is None:
        return JSONResponse({"error": "experiment not found"}, 404)
    if not bus().recording or bus().experiment_id != eid:
        return JSONResponse({"error": "only the currently recording experiment may capture evidence"}, 409)
    return None


@router.post("/api/experiments/{eid}/capture/raman")
async def capture_raman_evidence(eid: str):
    blocked = _require_active_evidence_run(eid)
    if blocked is not None:
        return blocked
    adapter = bus().raman
    if adapter is None or not adapter.connected:
        return JSONResponse({"error": "Raman source not connected"}, 503)
    timestamp = time.monotonic() - bus().t0
    spec = await adapter.spectrum(timestamp)
    if spec is None:
        return JSONResponse({"error": "no current Raman spectrum available"}, 503)
    capture = {"t_s": timestamp, "capture_wall_unix_s": time.time(),
               "clock_basis": "host_monotonic_poll_not_instrument_trigger",
               "mode": bus().mode.value,
               "experiment_id": eid, "requested_by": "operator_explicit_click"}
    try:
        result = store().save_raman_evidence(eid, spec.model_dump(mode="json"), capture)
    except (OSError, ValueError):
        logger.exception("Raman evidence save failed for %s", eid)
        bus().record_event("raman_evidence_save_failed", "Unable to persist Raman snapshot")
        return JSONResponse({"error": "Raman snapshot not saved; inspect disk/storage"}, 503)
    bus().record_event("raman_evidence_saved", result["file"])
    return {"evidence": result, "mode": bus().mode.value}


@router.post("/api/experiments/{eid}/capture/image")
async def capture_image_evidence(eid: str):
    blocked = _require_active_evidence_run(eid)
    if blocked is not None:
        return blocked
    adapter = bus().camera
    if adapter is None or not adapter.connected:
        return JSONResponse({"error": "microscope image source not connected"}, 503)
    timestamp = time.monotonic() - bus().t0
    result = await adapter.frame(timestamp)
    if result is None:
        return JSONResponse({"error": "no current microscope frame available"}, 503)
    image, frame_metadata = result
    capture = {"t_s": timestamp, "capture_wall_unix_s": time.time(),
               "clock_basis": "host_monotonic_poll_not_camera_exposure_trigger",
               "mode": bus().mode.value, "experiment_id": eid,
               "requested_by": "operator_explicit_click"}
    try:
        saved = store().save_image_evidence(eid, image, frame_metadata, capture)
    except (OSError, ValueError):
        logger.exception("Camera evidence save failed for %s", eid)
        bus().record_event("image_evidence_save_failed", "Unable to persist microscope snapshot")
        return JSONResponse({"error": "microscope snapshot not saved; inspect disk/storage"}, 503)
    bus().record_event("image_evidence_saved", saved["file"])
    return {"evidence": saved, "mode": bus().mode.value}


@router.get("/api/experiments/{eid}/files")
async def experiment_evidence_files(eid: str):
    try:
        files = store().evidence_file_index(eid)
    except ValueError:
        return JSONResponse({"error": "experiment not found"}, 404)
    return {"files": files, "mode": bus().mode.value}


@router.get("/api/experiments/{eid}/export/archive")
async def complete_experiment_archive(eid: str):
    exp = store().get_experiment(eid)
    if exp is None:
        return JSONResponse({"error": "experiment not found"}, 404)
    if exp.status == "running" or (bus().recording and bus().experiment_id == eid):
        return JSONResponse({"error": "stop recording before exporting a complete archive"}, 409)
    try:
        from . import portal_api
        stream = store().export_complete_archive(eid, extra=portal_api.package_extras(eid))   # evidence + run package files
    except (OSError, RuntimeError, ValueError):
        logger.exception("Experiment %s complete evidence archive failed", eid)
        return JSONResponse({"error": "archive incomplete; verify data and storage"}, 503)
    def iter_bytes():
        try:
            while True:
                chunk = stream.read(1024 * 1024)
                if not chunk:
                    return
                yield chunk
        finally:
            stream.close()
    return StreamingResponse(iter_bytes(), media_type="application/zip",
                             headers={"Content-Disposition": f'attachment; filename="MH100_{eid}_evidence.zip"'})


@router.get("/api/experiments/{eid}/export/json")
async def export_json(eid: str):
    return store().export_json(eid)


@router.get("/api/experiments/{eid}/export/samples")
async def export_samples(eid: str):
    file = store()._exp_dir(eid) / "telemetry_samples.jsonl"
    if not file.exists():
        return JSONResponse({"error": "no provenance record"}, 404)
    return StreamingResponse(open(file, "rb"), media_type="application/x-ndjson",
                             headers={"Content-Disposition": f"attachment; filename={eid}_telemetry_samples.jsonl"})


@router.get("/api/experiments/{eid}/export/csv")
async def export_csv(eid: str):
    d = store()._exp_dir(eid) / "telemetry.csv"
    if not d.exists():
        return JSONResponse({"error": "no telemetry data"}, 404)
    return StreamingResponse(open(d, "rb"), media_type="text/csv",
                             headers={"Content-Disposition": f"attachment; filename={eid}_telemetry.csv"})


# ---------------------------------------------------------------------------
# Events
# ---------------------------------------------------------------------------

@router.get("/api/events")
async def list_events():
    return {"events": bus().events, "mode": bus().mode.value}


# ---------------------------------------------------------------------------
# WebSocket
# ---------------------------------------------------------------------------

@router.websocket("/ws/telemetry")
async def ws_telemetry(websocket: WebSocket):
    # Opt-in access control (security.py, audit fix 2026-11-17): a no-op unless MH100_API_KEY is set.
    # Browsers cannot set custom headers on a WebSocket handshake, so the key (when required) is passed
    # as an ?api_key= query parameter instead of the X-API-Key header the HTTP middleware checks.
    if not security.is_authorized(websocket.headers, websocket.query_params):
        await websocket.close(code=4401)
        return
    await websocket.accept()
    q = bus().subscribe()
    try:
        while True:
            data = await q.get()
            await websocket.send_json(data)
    except WebSocketDisconnect:
        pass
    except Exception:
        logger.exception("ws error")
    finally:
        bus().unsubscribe(q)
