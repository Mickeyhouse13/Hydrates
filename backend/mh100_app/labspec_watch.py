"""LabSpec 6 watch folder: live Raman spectra and camera images from LabSpec's Auto save, read-only.

LabSpec 6 (Acquisition > Tags & Auto Save) writes each acquisition to `Data folder\\Project\\Sample\\Site` as soon as it
is created. This module picks up each new file, in LabSpec's own LS6 format (.l6s spectrum, .l6m scan, .l6v camera image;
read by ls6.py) or as a TXT export (single spectrum or a scan with one spectrum per row) and JPG/PNG/TIFF images. It keeps
the newest spectrum and image for the live view and, while a run is recording, saves them to that run as evidence.

LS6 records what TXT leaves out: the spectral and position units, when the acquisition started and how long a scan took
(so each point of a scan gets its own time), and the camera image's field of view in µm.

It never writes to the watched folder and never talks to LabSpec: it only lists and reads files. Files that already exist
when watching starts are ignored, so turning it on cannot flood a run with old data. A file is read only once its size
and modification time have stopped changing, so a half-written export is never parsed.

Units: LabSpec's text export does not state them. The operator confirms once, when setting the folder, that it holds
Raman exports with Raman shift in cm-1; every record says so (units_assumed, units_basis)."""
from __future__ import annotations

import asyncio
import glob
import json
import logging
import os
import pathlib
import re
import time
from datetime import datetime, timezone

from fastapi import APIRouter, Body
from fastapi.responses import JSONResponse

from . import evidence_import as ei
from . import ls6
from . import portal_api as pa
from .evidence_import import ImportError_

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/api/labspec")

POLL_S = 2.0
MAX_DEPTH = 5                 # Data folder \ Project \ Sample \ Site \ file, plus one spare level
MAX_EVENTS = 30
UNITS_BASIS = "LabSpec watch folder: the operator confirmed it holds Raman exports with Raman shift in cm-1"
RECORDING_STATES = ("running", "paused")
AUTO_UNITS_BASIS = ("LabSpec watch folder, set up from LabSpec 6's own settings: LabSpec Raman exports, Raman shift taken as cm-1 "
                    "(LabSpec's spectrometer unit on this instrument)")
# LabSpec 6 keeps its Tags & Auto Save settings, the Auto save folder first, in this file. It is rewritten when LabSpec closes.
LABSPEC_SETTINGS_GLOB = r"C:\Horiba\LabSpec_6*\Parameters\COMMON\OLLabSpec.bin"
REDETECT_S = 30.0
# Off: LabSpec is shared by several users and its settings hold whoever saved last, so taking that folder on our own could
# put another person's spectra in this run. The detected folder is offered as a suggestion; the operator chooses.
AUTO_CONFIGURE = False
_PATH_RE = re.compile(r"[A-Za-z]:\\[^\x00-\x1f\"*?<>|]{1,259}")

SPECTRUM_EXT = (".l6s", ".l6m", ".txt")
IMAGE_EXT = (".l6v", ".jpg", ".jpeg", ".png", ".tif", ".tiff")
IMAGE_LINK_S = 60.0           # an image without a same-named spectrum goes with the spectrum taken within this time

_data_dir: pathlib.Path | None = None
_task: asyncio.Task | None = None
_state: dict = {"last_scan_utc": None, "latest": None, "latest_image": None, "events": [], "scan_error": None, "format_seen": None}
_pending: dict[str, tuple[float, int]] = {}      # path -> (mtime, size) seen on the previous scan, not yet read
_counter = 0


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


def _cfg_path() -> pathlib.Path:
    assert _data_dir is not None, "labspec_watch.configure() was not called"
    return _data_dir / "labspec_watch.json"


def _seen_path() -> pathlib.Path:
    assert _data_dir is not None
    return _data_dir / "labspec_watch_seen.json"


def load_config() -> dict:
    try:
        cfg = json.loads(_cfg_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        cfg = {}
    return {"folder": cfg.get("folder"), "enabled": bool(cfg.get("enabled")), "units_cm1_confirmed": bool(cfg.get("units_cm1_confirmed")),
            "since_unix": cfg.get("since_unix"), "set_utc": cfg.get("set_utc"), "source": cfg.get("source") or "operator",
            "units_basis": cfg.get("units_basis") or UNITS_BASIS}


def settings_file() -> pathlib.Path | None:
    """LabSpec 6's settings file on this PC (newest install), or None. MH100_LABSPEC_SETTINGS overrides the location."""
    override = os.environ.get("MH100_LABSPEC_SETTINGS")
    if override:
        return pathlib.Path(override) if pathlib.Path(override).is_file() else None
    found = sorted(glob.glob(LABSPEC_SETTINGS_GLOB), key=lambda p: os.path.getmtime(p), reverse=True)
    return pathlib.Path(found[0]) if found else None


def detect_autosave_folder() -> dict | None:
    """The Auto save folder LabSpec 6 last saved in its settings: the first folder path stored in OLLabSpec.bin (UTF-16)
    that exists on this PC. Read-only. None if LabSpec or the folder is not found."""
    f = settings_file()
    if f is None:
        return None
    try:
        with open(f, "rb") as fh:
            head = fh.read(65536)
        saved = os.path.getmtime(f)
    except OSError:
        return None
    for m in _PATH_RE.finditer(head.decode("utf-16-le", errors="replace")):
        cand = m.group(0).rstrip(" .\\")
        if pathlib.Path(cand).is_dir():
            return {"folder": cand, "settings_file": str(f), "settings_saved_utc": datetime.fromtimestamp(saved, timezone.utc).isoformat()}
    return None


def auto_configure() -> bool:
    """Set the watch folder from LabSpec's own settings when the operator has not set one, and keep following LabSpec's
    folder while the setting came from there. Returns True if the configuration changed."""
    cfg = load_config()
    if cfg["folder"] and cfg["source"] != "labspec_settings":
        return False                                  # the operator chose a folder: never override it
    if cfg["folder"] and not cfg["enabled"]:
        return False
    found = detect_autosave_folder()
    if found is None or found["folder"] == cfg["folder"]:
        return False
    _save_config({"folder": found["folder"], "enabled": True, "units_cm1_confirmed": True, "units_basis": AUTO_UNITS_BASIS,
                  "since_unix": time.time(), "set_utc": _now_iso(), "source": "labspec_settings", "settings_file": found["settings_file"]})
    _pending.clear()
    _event("config", f"Watching {found['folder']}, LabSpec's Auto save folder (read from LabSpec's settings).")
    return True


def _save_config(cfg: dict) -> None:
    ei.write_atomic(_cfg_path(), (json.dumps(cfg, indent=2, sort_keys=True) + "\n").encode())


def _load_seen() -> dict[str, list]:
    try:
        return json.loads(_seen_path().read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def _save_seen(seen: dict) -> None:
    if len(seen) > 20000:     # keep the newest entries only
        seen = dict(sorted(seen.items(), key=lambda kv: kv[1][0])[-10000:])
    ei.write_atomic(_seen_path(), json.dumps(seen).encode())


def _event(kind: str, text: str, **extra) -> None:
    _state["events"] = ([{"ts_utc": _now_iso(), "kind": kind, "text": text, **extra}] + _state["events"])[:MAX_EVENTS]


def _folder_state(cfg: dict) -> str:
    if not cfg["folder"]:
        return "not_configured"
    if not cfg["enabled"]:
        return "off"
    if not pathlib.Path(cfg["folder"]).is_dir():
        return "folder_missing"
    return "watching"


def _recording_run() -> dict | None:
    """The run new spectra are saved to: the newest run that is running or paused and has its experiment record."""
    try:
        for c in pa._st().list_run_contexts():
            if c.get("status") in RECORDING_STATES and c.get("experiment_id"):
                return c
    except AssertionError:
        return None
    return None


def _candidates(folder: pathlib.Path, since: float | None) -> list[tuple[pathlib.Path, float, int]]:
    """Spectra (.l6s, .l6m, .txt) and camera images (.l6v, .jpg, .png, .tif) written at or after `since` (None: all),
    oldest first, spectra before images of the same moment so an image finds its spectrum already saved."""
    out = []
    base_depth = len(folder.parts)
    for root, dirs, files in os.walk(folder):
        if len(pathlib.Path(root).parts) - base_depth >= MAX_DEPTH:
            dirs[:] = []
        for name in files:
            low = name.lower()
            if not low.endswith(SPECTRUM_EXT + IMAGE_EXT) or name.startswith((".", "~")):
                continue
            p = pathlib.Path(root) / name
            try:
                st = p.stat()
            except OSError:
                continue
            if since is None or st.st_mtime >= since:
                out.append((p, st.st_mtime, st.st_size))
    return sorted(out, key=lambda t: (t[1], t[0].suffix.lower() in IMAGE_EXT))


def _is_image(path: pathlib.Path) -> bool:
    return path.suffix.lower() in IMAGE_EXT


def _read_spectra(path: pathlib.Path, raw: bytes, mtime: float) -> dict:
    """LS6 or TXT, in one shape. Raises ImportError_ with a reason."""
    if path.suffix.lower() in (".l6s", ".l6m"):
        try:
            return ls6.read_spectra(raw, mtime)
        except ls6.LS6Unreadable as e:
            raise ImportError_("ls6_unreadable", f"LabSpec 6 file that could not be read: {e}.") from None
    parsed = ei.parse_labspec_export(raw)
    return {**parsed, "format": "TXT", "x_unit_stated": False, "position_axis": None, "position_unit": None, "timing": None, "meta": None,
            "spectra": [{**sp, "acquired_unix_s": None} for sp in parsed["spectra"]]}


_TIMING_TEXT = {"labspec_acquired": "LabSpec's recorded acquisition time (the end of the exposure)",
                "labspec_end_minus_half_full_time": "the middle of the exposure: LabSpec's recorded acquisition time (its end) minus half its recorded full time",
                "labspec_start_to_file_written": "LabSpec's recorded scan start, plus an even share of the time until it saved the scan",
                "labspec_start_plus_full_time": "LabSpec's recorded scan start, plus an even share of its recorded scan duration"}


def _save_to_run(ctx: dict, raw: bytes, parsed: dict, path: pathlib.Path, mtime: float, sha: str, units_basis: str = UNITS_BASIS) -> list[str]:
    """One Raman evidence record per spectrum, the original file stored once beside them, unchanged."""
    eid = ctx["experiment_id"]
    root = pa._st()._exp_dir(eid) / "raman"
    base = ei.stem_for(f"labspec-{sha[:16]}", eid, "labspec")
    now = ei.utc_now()
    written_iso = datetime.fromtimestamp(mtime, timezone.utc).isoformat()
    n = parsed["n_spectra"]
    is_ls6 = parsed["format"] == "LS6"
    pos_unit = parsed.get("position_unit")
    original = f"{base}.original{path.suffix.lower()}"
    files: list[tuple[pathlib.Path, bytes]] = [(root / original, raw)]
    ids = []
    for i, sp in enumerate(parsed["spectra"], start=1):
        stem = base if n == 1 else f"{base}-{i:03d}"
        acquired = sp.get("acquired_unix_s")
        # TXT carries no acquisition time: the file's write time is the closest record, and is labelled as such
        source = parsed["timing"] if acquired is not None else "labspec_file_written"
        where = None
        if n > 1:
            unit = {"um": "µm"}.get(pos_unit or "", pos_unit)
            where = (f"LabSpec scan: spectrum {i} of {n}, {parsed.get('position_axis') or 'position'} {sp['position']:g} "
                     + (unit if unit else "(unit not stated in the file)"))
        meta = {
            "schema": "mh100.imported_spectrum.v1", "origin": "import", "import_route": "labspec_watch_folder", "evidence_id": f"raman/{stem}.csv",
            "run_id": ctx["run_id"], "experiment_id": eid,
            "source": "labspec_auto_save", "kind": "measured", "requested_by": "labspec_watch_folder", "hardware_synchronized": False,
            "acquired_unix_s": acquired if acquired is not None else mtime, "acquisition_timestamp_source": source,
            "acquisition_timestamp_note": _TIMING_TEXT.get(source),
            "imported_unix_s": now.timestamp(), "capture_wall_unix_s": now.timestamp(), "imported_by": "labspec watch folder",
            "clock_basis": source, "time_basis": "unaligned", "alignment": None,
            "n_points": parsed["n_points"], "x_unit": "cm-1", "y_unit": "counts" if is_ls6 else None, "delimiter": None if is_ls6 else "tab",
            "order": parsed["order"], "units_stated": bool(parsed.get("x_unit_stated")), "units_assumed": not parsed.get("x_unit_stated"),
            "units_basis": "stated in the LabSpec 6 file (1/cm)" if parsed.get("x_unit_stated") else units_basis,
            "column_names": None, "instrument_metadata": parsed.get("meta"), "header_acquired_text": None,
            "sample_location": where,
            "labspec": {"format": parsed["format"], "layout": parsed["layout"], "file": str(path), "base_name": path.stem,
                        "file_written_utc": written_iso,
                        "stage_um": (parsed.get("meta") or {}).get("stage_um") if n == 1 else None,
                        "scan": None if n == 1 else {"index": i, "count": n, "position": sp["position"], "position_unit": pos_unit,
                                                     "axis": parsed.get("position_axis"), "scan_id": sha[:16]}},
            "import": {"filename": ei.clean_name(path.name), "sha256": sha, "size_bytes": len(raw),
                       "media": "application/octet-stream" if is_ls6 else "text/plain", "request_id": None},
            "original_file": f"raman/{original}", "data_file": f"raman/{stem}.csv",
        }
        files.append((root / (stem + ".json"), (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode()))
        files.append((root / (stem + ".csv"), ei.csv_bytes(["wavenumber_cm1", "intensity"], [parsed["x"], sp["y"]])))
        ids.append(f"raman/{stem}.csv")
    with ei.WRITE_LOCK:
        if (root / (ids[0].split("/", 1)[1])).is_file():
            return ids            # the same content was already saved to this run
        ei.write_record(files)
    return ids


def _image_png(path: pathlib.Path, raw: bytes) -> tuple[bytes | None, dict]:
    """(PNG for the browser if the original is not one the browser shows, facts about the image). Raises ImportError_."""
    low = path.suffix.lower()
    if low == ".l6v":
        try:
            img = ls6.read_image(raw)
        except ls6.LS6Unreadable as e:
            raise ImportError_("ls6_unreadable", f"LabSpec 6 camera image that could not be read: {e}.") from None
        return ls6.png_bytes(img["rgb"]), {"width_px": img["width_px"], "height_px": img["height_px"], "um_per_px": img["um_per_px"],
                                          "field_um": {"x": img["x_um"], "y": img["y_um"]}, "acquired_unix_s": img["meta"]["acquired_unix_s"]}
    info = ei.inspect_image(raw) if low in (".jpg", ".jpeg", ".png") else None
    if info is not None:
        return None, {"width_px": info["width_px"], "height_px": info["height_px"], "um_per_px": None, "field_um": None, "acquired_unix_s": None}
    try:                                                    # TIFF: keep it, show a PNG copy
        import io

        import numpy as np
        from PIL import Image
        with Image.open(io.BytesIO(raw)) as im:
            rgb = np.asarray(im.convert("RGB"))
    except Exception as e:                                 # noqa: BLE001 - any unreadable image is skipped with its reason
        raise ImportError_("unreadable_image", f"image that could not be read ({e}).") from None
    return ls6.png_bytes(rgb), {"width_px": rgb.shape[1], "height_px": rgb.shape[0], "um_per_px": None, "field_um": None, "acquired_unix_s": None}


def _linked_spectrum(eid: str, path: pathlib.Path, when: float) -> str | None:
    """The run's spectrum this image belongs to: the one saved from the same-named LabSpec file, else the one taken
    closest in time, within IMAGE_LINK_S."""
    root = pa._st()._exp_dir(eid) / "raman"
    best, best_dt = None, IMAGE_LINK_S
    if not root.is_dir():
        return None
    for side in root.glob("*.json"):
        try:
            meta = json.loads(side.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        lab = meta.get("labspec") or {}
        if lab.get("base_name") == path.stem and pathlib.Path(lab.get("file") or "").parent == path.parent:
            return meta.get("evidence_id")
        t = meta.get("acquired_unix_s")
        if isinstance(t, (int, float)) and abs(t - when) <= best_dt:
            best, best_dt = meta.get("evidence_id"), abs(t - when)
    return best


def _save_image(ctx: dict, raw: bytes, png: bytes | None, facts: dict, path: pathlib.Path, mtime: float, sha: str) -> str:
    eid = ctx["experiment_id"]
    root = pa._st()._exp_dir(eid) / "images"
    stem = ei.stem_for(f"labspec-{sha[:16]}", eid, "labspecimg")
    low = path.suffix.lower()
    shown = stem + (".png" if png is not None or low == ".png" else ".jpg")
    acquired = facts["acquired_unix_s"]
    source = "labspec_acquired" if acquired is not None else "labspec_file_written"
    when = acquired if acquired is not None else mtime
    now = ei.utc_now()
    files = []
    original = None
    if png is not None:
        original = f"{stem}.original{low}"
        files += [(root / original, raw), (root / shown, png)]
    else:
        files.append((root / shown, raw))
    meta = {
        "schema": "mh100.imported_frame.v1", "origin": "import", "import_route": "labspec_watch_folder", "evidence_id": f"images/{shown}",
        "run_id": ctx["run_id"], "experiment_id": eid, "source": "labspec_auto_save", "kind": "camera_image",
        "requested_by": "labspec_watch_folder", "hardware_synchronized": False,
        "acquired_unix_s": when, "acquisition_timestamp_source": source,
        "imported_unix_s": now.timestamp(), "capture_wall_unix_s": now.timestamp(), "imported_by": "labspec watch folder",
        "clock_basis": source, "time_basis": "unaligned", "alignment": None,
        "dimensions": {"width_px": facts["width_px"], "height_px": facts["height_px"], "format": "PNG" if shown.endswith(".png") else "JPEG"},
        "calibration": None, "pixel_scale_calibrated": False,
        "frame_metadata": {"source": "labspec_auto_save", "um_per_px": facts["um_per_px"], "um_per_px_sigma": None,
                           "um_per_px_source": "LabSpec image axes" if facts["um_per_px"] else None, "field_um": facts["field_um"]},
        "labspec": {"format": "LS6" if low == ".l6v" else low.lstrip(".").upper(), "file": str(path), "base_name": path.stem,
                    "file_written_utc": datetime.fromtimestamp(mtime, timezone.utc).isoformat()},
        "linked_spectrum": _linked_spectrum(eid, path, when),
        "import": {"filename": ei.clean_name(path.name), "sha256": sha, "size_bytes": len(raw), "media": None, "request_id": None},
        "original_file": f"images/{original or shown}", "image_file": f"images/{shown}",
    }
    files.insert(0, (root / (stem + ".json"), (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode()))
    with ei.WRITE_LOCK:
        if (root / shown).is_file():
            return f"images/{shown}"          # the same image was already saved to this run
        ei.write_record(files)
    return f"images/{shown}"


def _handle_image(path: pathlib.Path, mtime: float, raw: bytes, sha: str, ctx: dict | None) -> str:
    global _counter
    try:
        png, facts = _image_png(path, raw)
    except ImportError_ as e:
        _event("skipped", f"{path.name}: {e.message}", file=str(path), code=e.code)
        return "skipped"
    saved, reason = None, None if ctx is not None else "no_run"
    if ctx is not None:
        eid_ = _save_image(ctx, raw, png, facts, path, mtime, sha)
        saved = {"run_id": ctx["run_id"], "run_name": ctx.get("name"), "evidence_id": eid_}
        _event("saved", f"{path.name}: camera image saved to run {ctx.get('name') or ctx['run_id']}.", file=str(path), run_id=ctx["run_id"])
    else:
        _event("shown", f"{path.name}: camera image shown live, not saved (no run is recording).", file=str(path))
    _counter += 1
    _state["latest_image"] = {"id": _counter, "name": path.name, "file": str(path), "base_name": path.stem,
                              "file_written_utc": datetime.fromtimestamp(mtime, timezone.utc).isoformat(), "saved": saved,
                              "detected_utc": _now_iso(), "not_saved_reason": reason,
                              "width_px": facts["width_px"], "height_px": facts["height_px"], "um_per_px": facts["um_per_px"],
                              "png": png if png is not None else raw, "media": "image/png" if png is not None or path.suffix.lower() == ".png" else "image/jpeg"}
    return "saved" if saved else "shown"


def _handle(path: pathlib.Path, mtime: float, size: int, cfg: dict, ctx: dict | None) -> str:
    """Read one file; returns 'saved', 'shown' or 'skipped'."""
    global _counter
    raw = path.read_bytes()
    sha = ei.sha256(raw)
    if _is_image(path):
        return _handle_image(path, mtime, raw, sha, ctx)
    try:
        parsed = _read_spectra(path, raw, mtime)
    except ImportError_ as e:
        _event("skipped", f"{path.name}: {e.message}", file=str(path), code=e.code)
        return "skipped"
    _state["format_seen"] = {"format": parsed["format"], "name": path.name, "utc": _now_iso()}
    if parsed["n_points"] < ei.MIN_WATCH_POINTS:
        _event("skipped", f"{path.name}: only {parsed['n_points']} points, so not a Raman spectrum (map profiles and similar exports are skipped).",
               file=str(path), code="not_a_spectrum")
        return "skipped"
    saved, reason = None, None
    if ctx is None:
        reason = "no_run"
        _event("shown", f"{path.name}: shown live, not saved (no run is recording).", file=str(path))
    elif not cfg["units_cm1_confirmed"]:
        reason = "units_not_confirmed"
        _event("shown", f"{path.name}: shown live, not saved (confirm the folder's units first).", file=str(path))
    else:
        ids = _save_to_run(ctx, raw, parsed, path, mtime, sha, cfg["units_basis"])
        saved = {"run_id": ctx["run_id"], "run_name": ctx.get("name"), "evidence_ids": ids}
        what = f"{len(ids)} spectra" if len(ids) > 1 else "spectrum"
        _event("saved", f"{path.name}: {what} saved to run {ctx.get('name') or ctx['run_id']}.", file=str(path), run_id=ctx["run_id"])
    _counter += 1
    last = parsed["spectra"][-1]
    _state["latest"] = {"id": _counter, "file": str(path), "name": path.name, "file_written_utc": datetime.fromtimestamp(mtime, timezone.utc).isoformat(),
                        "detected_utc": _now_iso(), "layout": parsed["layout"], "n_spectra": parsed["n_spectra"], "n_points": parsed["n_points"],
                        "position": last["position"], "position_unit": parsed.get("position_unit"), "position_axis": parsed.get("position_axis"),
                        "format": parsed["format"], "base_name": path.stem,
                        "acquired_utc": datetime.fromtimestamp(last["acquired_unix_s"], timezone.utc).isoformat() if last.get("acquired_unix_s") else None,
                        "x": parsed["x"], "y": last["y"], "saved": saved, "not_saved_reason": reason, "sha256": sha}
    return "saved" if saved else "shown"


_LOOKUP = object()


def scan_once(run: dict | None | object = _LOOKUP) -> None:
    """One pass: read every new export whose size and time have stopped changing. Blocking; the loop runs it in a thread
    and passes `run`, looked up on the event-loop thread (the run database must not be used from another thread)."""
    ctx = _recording_run() if run is _LOOKUP else run
    cfg = load_config()
    _state["last_scan_utc"] = _now_iso()
    if _folder_state(cfg) != "watching":
        _pending.clear()
        return
    seen = _load_seen()
    changed = False
    try:
        found = _candidates(pathlib.Path(cfg["folder"]), float(cfg["since_unix"] or time.time()))
        _state["scan_error"] = None
    except OSError as e:
        _state["scan_error"] = str(e)
        return
    for path, mtime, size in found:
        key = str(path)
        if seen.get(key) == [mtime, size]:
            continue
        if _pending.get(key) != (mtime, size) or time.time() - mtime < 1.0:
            _pending[key] = (mtime, size)      # wait one more scan: LabSpec may still be writing it
            continue
        _pending.pop(key, None)
        try:
            _handle(path, mtime, size, cfg, ctx)
        except OSError as e:
            _event("error", f"{path.name}: could not be read ({e}).", file=key)
            continue
        except Exception:                     # one bad file must not stop the watcher
            logger.exception("LabSpec watch: %s", path)
            _event("error", f"{path.name}: unexpected error while reading it.", file=key)
        seen[key] = [mtime, size]
        changed = True
    if changed:
        _save_seen(seen)


async def _loop() -> None:
    last_detect = 0.0
    while True:
        try:
            if AUTO_CONFIGURE and time.monotonic() - last_detect >= REDETECT_S:
                last_detect = time.monotonic()
                await asyncio.to_thread(auto_configure)
            await asyncio.to_thread(scan_once, _recording_run())
        except Exception:
            logger.exception("LabSpec watch scan failed")
        await asyncio.sleep(POLL_S)


def configure(data_dir: str | os.PathLike) -> None:
    global _data_dir
    _data_dir = pathlib.Path(data_dir)
    _data_dir.mkdir(parents=True, exist_ok=True)


def start() -> None:
    global _task
    if _task is None or _task.done():
        _task = asyncio.get_running_loop().create_task(_loop())


async def stop() -> None:
    global _task
    if _task is not None:
        _task.cancel()
        try:
            await _task
        except asyncio.CancelledError:
            pass
        _task = None


def _latest_summary() -> dict | None:
    lt = _state["latest"]
    return None if lt is None else {k: v for k, v in lt.items() if k not in ("x", "y", "peaks")}


def _received_summary() -> dict | None:
    """The newest file the watcher read, spectrum or image (both count up the same id), and whether it went to a run."""
    items = [(k, v) for k, v in (("spectrum", _state["latest"]), ("image", _state["latest_image"])) if v is not None]
    if not items:
        return None
    kind, it = max(items, key=lambda kv: kv[1]["id"])
    saved = it.get("saved")
    return {"kind": kind, "id": it["id"], "name": it["name"], "file_written_utc": it["file_written_utc"], "detected_utc": it.get("detected_utc"),
            "attached_to": {"run_id": saved["run_id"], "run_name": saved.get("run_name")} if saved else None,
            "not_saved_reason": None if saved else it.get("not_saved_reason")}


def _latest_image_summary() -> dict | None:
    li = _state["latest_image"]
    return None if li is None else {k: v for k, v in li.items() if k != "png"}


@router.get("/status")
async def status():
    cfg = load_config()
    ctx = _recording_run()
    return {"state": _folder_state(cfg), "folder": cfg["folder"], "enabled": cfg["enabled"], "units_cm1_confirmed": cfg["units_cm1_confirmed"],
            "watching_since_utc": datetime.fromtimestamp(cfg["since_unix"], timezone.utc).isoformat() if cfg["since_unix"] else None,
            "last_scan_utc": _state["last_scan_utc"], "scan_error": _state["scan_error"], "latest": _latest_summary(), "events": _state["events"],
            "saving_to": {"run_id": ctx["run_id"], "name": ctx.get("name"), "status": ctx.get("status")} if ctx else None,
            "source": cfg["source"] if cfg["folder"] else None,
            # the format LabSpec is actually saving in, from the newest file read (the settings file is only written when LabSpec closes)
            "format_seen": _state["format_seen"], "latest_image": _latest_image_summary(),
            # newest file of either kind, and files seen but not read yet because LabSpec may still be writing them
            "latest_received": _received_summary(),
            "pending_files": [{"name": pathlib.Path(k).name, "file_written_utc": datetime.fromtimestamp(m, timezone.utc).isoformat()}
                              for k, (m, _s) in sorted(_pending.items(), key=lambda kv: kv[1][0])]}


@router.get("/latest-image")
async def latest_image():
    """The newest camera image LabSpec saved, as the browser shows it (PNG or JPEG)."""
    from fastapi.responses import Response
    li = _state["latest_image"]
    if li is None:
        return JSONResponse({"error": "No camera image has been saved by LabSpec since watching started.", "code": "no_image"}, status_code=404)
    return Response(li["png"], media_type=li["media"], headers={"Cache-Control": "no-store"})


def import_existing(folder: pathlib.Path, ctx: dict, cfg: dict) -> dict:
    """Every spectrum and image already in the folder, saved to the run. Files already saved there are not duplicated."""
    seen = _load_seen()
    found = _candidates(folder, None)
    counts = {"saved": 0, "shown": 0, "skipped": 0}
    for path, mtime, size in found:
        try:
            counts[_handle(path, mtime, size, cfg, ctx)] += 1
        except OSError as e:
            _event("error", f"{path.name}: could not be read ({e}).", file=str(path))
            counts["skipped"] += 1
            continue
        seen[str(path)] = [mtime, size]
    _save_seen(seen)
    return {"files": len(found), "saved": counts["saved"], "skipped": counts["skipped"]}


@router.post("/import-existing")
async def import_existing_route(body: dict = Body(default={})):
    """Save what is already in the watched folder to a run: the run given ("run": id), else the recording one."""
    cfg = load_config()
    if not cfg["folder"] or not pathlib.Path(cfg["folder"]).is_dir():
        return JSONResponse({"error": "Set the folder LabSpec auto-saves to first.", "code": "folder_required"}, status_code=422)
    if not cfg["units_cm1_confirmed"]:
        return JSONResponse({"error": "Confirm the folder's units first.", "code": "units_not_confirmed"}, status_code=422)
    key = str(body.get("run") or "").strip()
    if key:
        exp, ctx = pa._resolve(key)
        if exp is None or not ctx:
            return pa._not_found(key)
        ctx = {**ctx, "experiment_id": ctx.get("experiment_id") or exp.id}
    else:
        ctx = _recording_run()
        if ctx is None:
            return JSONResponse({"error": "No run is recording. Choose the run to import into.", "code": "no_run"}, status_code=409)
    out = await asyncio.to_thread(import_existing, pathlib.Path(cfg["folder"]), ctx, cfg)
    return {**out, "run_id": ctx["run_id"], "folder": cfg["folder"]}


@router.get("/detect")
async def detect():
    """What LabSpec 6's own settings say its Auto save folder is (read-only)."""
    return {"detected": await asyncio.to_thread(detect_autosave_folder)}


@router.get("/latest")
async def latest():
    lt = _state["latest"]
    if lt is not None and "peaks" not in lt:
        from .raman_peaks import measure
        lt["peaks"] = await asyncio.to_thread(measure, lt["x"], lt["y"])     # once per spectrum, kept with it
    return {"latest": lt}


@router.post("/config")
async def set_config(body: dict = Body(...)):
    folder = str(body.get("folder") or "").strip().strip('"')
    enabled = body.get("enabled") is not False
    if not folder:
        return JSONResponse({"error": "Enter the folder LabSpec auto-saves to.", "code": "folder_required"}, status_code=422)
    p = pathlib.Path(folder)
    if not p.is_absolute() or not p.is_dir():
        return JSONResponse({"error": f"{folder} is not an existing folder on this computer.", "code": "folder_not_found"}, status_code=422)
    if body.get("units_cm1_confirmed") is not True:
        return JSONResponse({"error": "Confirm that this folder holds LabSpec Raman exports with Raman shift in cm-1.", "code": "units_not_confirmed"},
                            status_code=422)
    old = load_config()
    restart = enabled and (not old["enabled"] or old["folder"] != str(p))
    found = detect_autosave_folder()
    from_labspec = found is not None and found["folder"] == str(p)     # still following LabSpec's own setting
    cfg = {"folder": str(p), "enabled": enabled, "units_cm1_confirmed": True,
           "since_unix": time.time() if restart else old["since_unix"] or time.time(), "set_utc": _now_iso(),
           "source": "labspec_settings" if from_labspec else "operator"}
    _save_config(cfg)
    _pending.clear()
    _event("config", f"Watching {p}" if enabled else "Watching turned off.")
    return await status()
