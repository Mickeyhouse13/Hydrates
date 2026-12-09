"""LabSpec 6 watch folder: live Raman spectra from LabSpec's Auto save, read-only.

LabSpec 6 (Acquisition > Tags & Auto Save) writes each acquisition to `Data folder\\Project\\Sample\\Site` as soon as it
is created. With TXT chosen, this module picks up each new file, parses it (single spectrum or a scan with one spectrum
per row), keeps the newest spectrum for the live view and, while a run is recording, saves it to that run as Raman evidence.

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

_data_dir: pathlib.Path | None = None
_task: asyncio.Task | None = None
_state: dict = {"last_scan_utc": None, "latest": None, "events": [], "scan_error": None, "ls6": None}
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


def _candidates(folder: pathlib.Path, since: float) -> tuple[list[tuple[pathlib.Path, float, int]], list[pathlib.Path]]:
    """New .txt exports, and new LabSpec .l6s files (LabSpec's own format, which this app cannot read)."""
    out, ls6 = [], []
    base_depth = len(folder.parts)
    for root, dirs, files in os.walk(folder):
        if len(pathlib.Path(root).parts) - base_depth >= MAX_DEPTH:
            dirs[:] = []
        for name in files:
            low = name.lower()
            if not low.endswith((".txt", ".l6s")) or name.startswith((".", "~")):
                continue
            p = pathlib.Path(root) / name
            try:
                st = p.stat()
            except OSError:
                continue
            if st.st_mtime >= since:
                if low.endswith(".l6s"):
                    ls6.append(p)
                else:
                    out.append((p, st.st_mtime, st.st_size))
    return sorted(out, key=lambda t: t[1]), ls6


def _save_to_run(ctx: dict, raw: bytes, parsed: dict, path: pathlib.Path, mtime: float, sha: str, units_basis: str = UNITS_BASIS) -> list[str]:
    """One Raman evidence record per spectrum, the original file stored once beside them, unchanged."""
    eid = ctx["experiment_id"]
    root = pa._st()._exp_dir(eid) / "raman"
    base = ei.stem_for(f"labspec-{sha[:16]}", eid, "labspec")
    now = ei.utc_now()
    acquired_iso = datetime.fromtimestamp(mtime, timezone.utc).isoformat()
    n = parsed["n_spectra"]
    files: list[tuple[pathlib.Path, bytes]] = [(root / (base + ".original.txt"), raw)]
    ids = []
    for i, sp in enumerate(parsed["spectra"], start=1):
        stem = base if n == 1 else f"{base}-{i:03d}"
        meta = {
            "schema": "mh100.imported_spectrum.v1", "origin": "import", "import_route": "labspec_watch_folder", "evidence_id": f"raman/{stem}.csv",
            "run_id": ctx["run_id"], "experiment_id": eid,
            "source": "labspec_auto_save", "kind": "measured", "requested_by": "labspec_watch_folder", "hardware_synchronized": False,
            # LabSpec's text export carries no acquisition time; the file's write time is the closest record, and is labelled as such
            "acquired_unix_s": mtime, "acquisition_timestamp_source": "labspec_file_written",
            "imported_unix_s": now.timestamp(), "capture_wall_unix_s": now.timestamp(), "imported_by": "labspec watch folder",
            "clock_basis": "labspec_file_written", "time_basis": "unaligned", "alignment": None,
            "n_points": parsed["n_points"], "x_unit": "cm-1", "y_unit": None, "delimiter": "tab",
            "order": parsed["order"], "units_stated": False, "units_assumed": True, "units_basis": units_basis,
            "column_names": None, "instrument_metadata": None, "header_acquired_text": None,
            # shown in the review panel; the file does not state the position's unit
            "sample_location": None if n == 1 else f"LabSpec scan: spectrum {i} of {n}, position {sp['position']:g} (unit not stated in the file)",
            "labspec": {"layout": parsed["layout"], "file": str(path), "file_written_utc": acquired_iso,
                        "scan": None if n == 1 else {"index": i, "count": n, "position": sp["position"], "position_unit": None}},
            "import": {"filename": ei.clean_name(path.name), "sha256": sha, "size_bytes": len(raw), "media": "text/plain", "request_id": None},
            "original_file": f"raman/{base}.original.txt", "data_file": f"raman/{stem}.csv",
        }
        files.append((root / (stem + ".json"), (json.dumps(meta, indent=2, sort_keys=True) + "\n").encode()))
        files.append((root / (stem + ".csv"), ei.csv_bytes(["wavenumber_cm1", "intensity"], [parsed["x"], sp["y"]])))
        ids.append(f"raman/{stem}.csv")
    with ei.WRITE_LOCK:
        if (root / (ids[0].split("/", 1)[1])).is_file():
            return ids            # the same content was already saved to this run
        ei.write_record(files)
    return ids


def _handle(path: pathlib.Path, mtime: float, size: int, cfg: dict, ctx: dict | None) -> None:
    global _counter
    raw = path.read_bytes()
    sha = ei.sha256(raw)
    try:
        parsed = ei.parse_labspec_export(raw)
    except ImportError_ as e:
        _event("skipped", f"{path.name}: {e.message}", file=str(path), code=e.code)
        return
    if parsed["n_points"] < ei.MIN_WATCH_POINTS:
        _event("skipped", f"{path.name}: only {parsed['n_points']} points, so not a Raman spectrum (map profiles and similar exports are skipped).",
               file=str(path), code="not_a_spectrum")
        return
    saved = None
    if ctx is None:
        _event("shown", f"{path.name}: shown live, not saved (no run is recording).", file=str(path))
    elif not cfg["units_cm1_confirmed"]:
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
                        "position": last["position"], "x": parsed["x"], "y": last["y"], "saved": saved, "sha256": sha}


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
        found, ls6 = _candidates(pathlib.Path(cfg["folder"]), float(cfg["since_unix"] or time.time()))
        _state["scan_error"] = None
    except OSError as e:
        _state["scan_error"] = str(e)
        return
    if ls6:
        newest = max(ls6, key=lambda p: p.stat().st_mtime if p.exists() else 0)
        if _state["ls6"] is None:
            _event("format", f"{newest.name}: LabSpec is saving in LS6 format, which this app cannot read. In LabSpec, set "
                   "Acquisition > Tags & Auto Save > Data format to TXT.", file=str(newest), code="ls6_format")
        _state["ls6"] = {"count": len(ls6), "latest_name": newest.name}
    else:
        _state["ls6"] = None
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
    return None if lt is None else {k: v for k, v in lt.items() if k not in ("x", "y")}


@router.get("/status")
async def status():
    cfg = load_config()
    ctx = _recording_run()
    return {"state": _folder_state(cfg), "folder": cfg["folder"], "enabled": cfg["enabled"], "units_cm1_confirmed": cfg["units_cm1_confirmed"],
            "watching_since_utc": datetime.fromtimestamp(cfg["since_unix"], timezone.utc).isoformat() if cfg["since_unix"] else None,
            "last_scan_utc": _state["last_scan_utc"], "scan_error": _state["scan_error"], "latest": _latest_summary(), "events": _state["events"],
            "saving_to": {"run_id": ctx["run_id"], "name": ctx.get("name"), "status": ctx.get("status")} if ctx else None,
            "source": cfg["source"] if cfg["folder"] else None, "ls6_files": _state["ls6"]}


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
