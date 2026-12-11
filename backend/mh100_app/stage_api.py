"""Read-only API for the Rev B (KIMBLE) stage files: STL downloads, BOM and calibration procedure.

Nothing here talks to an instrument. Files are served only from an explicit whitelist built from
the folders below, so no request path can reach anything else on disk. All geometry is PLANNING_ONLY
(see docs/revb/kimble_thermistor_offset_calibration.md and the print guide).
"""
from __future__ import annotations

import csv
import hashlib
import pathlib

from fastapi import APIRouter
from fastapi.responses import FileResponse, JSONResponse

router = APIRouter(prefix="/api/stage")

_ROOT = pathlib.Path(__file__).resolve().parent.parent.parent
_STAGE = _ROOT / "outputs" / "kimble_stack_revb_grouped"
_CALIBRATION = _ROOT / "docs" / "revb" / "kimble_thermistor_offset_calibration.md"

# (folder, group id, title, description, printable as-is)
_GROUPS = [
    (".", "grouped", "Grouped assembly view",
     "Base (platform only), connector sleeves, purge lid and capillary as separate meshes. "
     "Assembly-position reference; print the base from the print-ready group.", False),
    ("sensor_bore_1p2mm", "sensor_bore", "Cold block and thermistor (1.2 mm sensor bore)",
     "Updated copper cold block with the 1.2 mm MP-2444 bore, plus the MP-2444 reference model "
     "(0.89 mm x 6.35 mm). Plastic copies are for fit only; the real block is machined copper.", True),
    ("fit_check_aluminium", "aluminium", "Aluminium parts (fit check)",
     "Water block, nozzles and clamp bars as separate meshes for plastic fit-check prints.", True),
    ("print_ready_standalone", "print_ready", "Print-ready standalone parts",
     "Platform, lid, connector sleeves, fit coupons and the slicer modifier. "
     "Print coupons first; see PRINT_AND_FIT_GUIDE.md.", True),
]


def _files() -> dict[str, dict]:
    out: dict[str, dict] = {}
    for folder, gid, title, desc, printable in _GROUPS:
        d = _STAGE / folder if folder != "." else _STAGE
        if not d.is_dir():
            continue
        for p in sorted(d.iterdir()):
            if p.is_file() and p.suffix.lower() in {".stl", ".md"} and p.name != "README.md":
                rel = p.relative_to(_STAGE).as_posix()
                out[rel] = {"path": rel, "name": p.name, "group": gid, "bytes": p.stat().st_size,
                            "kind": p.suffix.lower().lstrip(".")}
    return out


_REV_CACHE: dict = {}


def current_revision() -> dict:
    """The exact Rev B stage file set as a reproducible revision: id = 'revb-' + first 12 hex of a SHA-256 over every served
    file's path and content (and the BOM). Attached to a run so the run records WHICH geometry/files it used; a later change
    to any file gives a different id. PLANNING_ONLY: it identifies files, it does not certify the physical stage."""
    files = _files()
    paths = sorted(files) + (["bom.csv"] if (_STAGE / "bom.csv").is_file() else [])
    sig = tuple((p, (_STAGE / p).stat().st_mtime_ns, (_STAGE / p).stat().st_size) for p in paths)
    if _REV_CACHE.get("sig") == sig:
        return _REV_CACHE["rev"]
    entries, top = [], hashlib.sha256()
    for p in paths:
        digest = hashlib.sha256((_STAGE / p).read_bytes()).hexdigest()
        entries.append({"path": p, "sha256": digest, "bytes": (_STAGE / p).stat().st_size})
        top.update(p.encode() + b"\0" + digest.encode() + b"\n")
    from .stage_geometry import measure
    rev = {"id": "revb-" + top.hexdigest()[:12], "label": "Rev B (KIMBLE stack)", "status": "PLANNING_ONLY",
           "manifest_sha256": top.hexdigest(), "n_files": len(entries), "files": entries,
           # measured from these same files, so a run that stores the revision keeps the geometry it was drawn with
           "geometry": measure(_STAGE, {e["path"]: e["sha256"] for e in entries})}
    _REV_CACHE.update(sig=sig, rev=rev)
    return rev


@router.get("/revision")
async def revision():
    return current_revision()


@router.get("/manifest")
async def manifest():
    files = _files()
    groups = []
    for _folder, gid, title, desc, printable in _GROUPS:
        groups.append({"id": gid, "title": title, "description": desc, "print_ready": printable,
                       "files": [f for f in files.values() if f["group"] == gid]})
    return {"status": "PLANNING_ONLY", "groups": groups,
            "has_bom": (_STAGE / "bom.csv").is_file(), "has_calibration": _CALIBRATION.is_file()}


@router.get("/files/{path:path}")
async def download(path: str):
    entry = _files().get(path)
    if entry is None:
        return JSONResponse({"error": "unknown stage file"}, status_code=404)
    return FileResponse(_STAGE / path, filename=entry["name"],
                        media_type="model/stl" if entry["kind"] == "stl" else "text/markdown")


@router.get("/bom")
async def bom():
    p = _STAGE / "bom.csv"
    if not p.is_file():
        return JSONResponse({"error": "bom not available"}, status_code=404)
    with p.open(newline="", encoding="utf-8") as fh:
        return {"rows": list(csv.DictReader(fh))}


@router.get("/calibration")
async def calibration():
    if not _CALIBRATION.is_file():
        return JSONResponse({"error": "calibration procedure not available"}, status_code=404)
    return {"markdown": _CALIBRATION.read_text(encoding="utf-8")}
