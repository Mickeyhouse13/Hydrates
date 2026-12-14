"""Reopen a run package: a run exported on one computer opens, READ-ONLY, on another (for example inside the Lab Controller at
home) with the same review, evidence, figures and analysis eligibility it was exported with.

Everything shown comes from the package itself, never from this computer's lab record: a reopened package is kept in its own
folder (``<data folder>/reopened_packages/<sha256 prefix>/``), is never added to the run database, and nothing in it can be
edited, re-reviewed or re-analysed here. Every evidence file is checked against the package's SHA-256 manifest when it is
reopened; a package that fails the check is refused, so what opens is byte for byte what was exported.

In home mode (home_workspace.py) opening a package also adds its run to the separate home workspace, where it can be analysed.
The reopened copy stays as it is.

POST /api/packages/reopen        body: the package .zip (application/zip); same package twice -> the same reopened copy
GET  /api/packages/{pid}/check   home mode: the run in the workspace compared with the package it came from
GET  /api/packages               the packages reopened on this computer
GET  /api/packages/{pid}         the reopened run: header, integrity, review, onset, eligibility, evidence, figures
GET  /api/packages/{pid}/file    ?path=evidence/... or run/...: one file of the package, as exported
No route here commands an instrument."""
from __future__ import annotations

import csv
import hashlib
import io
import json
import pathlib
import shutil
import tempfile
import zipfile
import zlib
from datetime import datetime, timezone

from fastapi import APIRouter, Query, Request
from fastapi.responses import FileResponse, JSONResponse

from . import data_home, home_workspace
from . import portal_api as pa

router = APIRouter(prefix="/api/packages")

MAX_PACKAGE_BYTES = 4 * 1024 ** 3           # 4 GiB compressed
MAX_UNPACKED_BYTES = 16 * 1024 ** 3
MAX_FILES = 100_000
RUN_MANIFEST = "run/MH100_RUN_PACKAGE_MANIFEST.json"
EXP_MANIFEST = "MH100_EXPERIMENT_MANIFEST.json"
MEDIA = {".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg", ".csv": "text/csv", ".json": "application/json",
         ".txt": "text/plain"}


class PackageError(Exception):
    def __init__(self, code: str, message: str, status: int = 422):
        super().__init__(message)
        self.code, self.message, self.status = code, message, status


def _home() -> pathlib.Path:
    return pathlib.Path(pa._st().base) / "reopened_packages"


def _safe(name: str) -> bool:
    p = pathlib.PurePosixPath(name)
    return not (p.is_absolute() or ".." in p.parts or name.startswith(("/", "\\")) or ":" in name or "\\" in name)


def _sha(b: bytes) -> str:
    return hashlib.sha256(b).hexdigest()


def verify(z: zipfile.ZipFile) -> dict:
    """Check the package against its own manifests. Raises PackageError when it cannot be trusted."""
    names = z.namelist()
    if len(names) > MAX_FILES:
        raise PackageError("too_many_files", f"The package has {len(names)} files; at most {MAX_FILES} are accepted.")
    if sum(i.file_size for i in z.infolist()) > MAX_UNPACKED_BYTES:
        raise PackageError("too_large", "The package unpacks to more than 16 GiB.")
    bad = [n for n in names if not _safe(n)]
    if bad:
        raise PackageError("unsafe_path", f"The package contains an unsafe path: {bad[0]}")
    if EXP_MANIFEST not in names or RUN_MANIFEST not in names:
        raise PackageError("not_a_run_package", "This is not an MH-100 run package (its manifests are missing).")
    try:
        exp_man = json.loads(z.read(EXP_MANIFEST))
        run_man = json.loads(z.read(RUN_MANIFEST))
    except ValueError:
        raise PackageError("bad_manifest", "The package manifests cannot be read.") from None
    if (run_man.get("format_version") or 0) > home_workspace.PACKAGE_VERSION:
        raise PackageError("newer_package", f"This package was made by a newer version of the app (package version {run_man['format_version']}; "
                                            f"this computer reads up to {home_workspace.PACKAGE_VERSION}). Update the app here, then open it again.")
    checked, mismatched, missing = 0, [], []
    for f in exp_man.get("files") or []:
        arc = "evidence/" + f["path"]
        if arc not in names:
            missing.append(arc)
            continue
        if _sha(z.read(arc)) != f["sha256"]:
            mismatched.append(arc)
        checked += 1
    if mismatched or missing:
        raise PackageError("integrity_failed", "The package does not match its manifest: "
                           + ", ".join([f"{m} changed" for m in mismatched[:5]] + [f"{m} missing" for m in missing[:5]]))
    listed = set(exp_man.get("run_package_files") or [])
    absent = sorted(n for n in listed if n not in names)
    if absent:
        raise PackageError("integrity_failed", f"Run package files listed but missing: {', '.join(absent[:5])}")
    sums = exp_man.get("run_package_sha256")                             # packages made before version 3 list these files only by name
    if sums is not None:
        wrong = sorted(n for n in listed if _sha(z.read(n)) != sums.get(n))
        known = listed | {"evidence/" + f["path"] for f in exp_man.get("files") or []} | {EXP_MANIFEST}
        extra = sorted(n for n in names if n not in known and not n.endswith("/"))
        if wrong or extra:
            raise PackageError("integrity_failed", "The package does not match its manifest: "
                               + ", ".join([f"{n} changed" for n in wrong[:5]] + [f"{n} is not listed" for n in extra[:5]]))
    return {"evidence_files_checked": checked, "run_files": len(listed), "run_files_checked": len(listed) if sums is not None else 0, "experiment_id": exp_man.get("experiment_id"),
            "run_manifest": run_man}


def _read_json(root: pathlib.Path, rel: str):
    p = root / rel
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def _figure_series(raw: bytes) -> list[dict]:
    """The figure's data as exported (figure_<id>_data.csv), grouped into its series."""
    out: dict[str, dict] = {}
    for r in csv.DictReader(io.StringIO(raw.decode("utf-8"))):
        label = r.get("series") or r.get("label") or "series"
        s = out.setdefault(label, {"label": label, "run_id": r.get("run_id"), "unit": r.get("unit"), "t_aligned_s": [], "values": []})
        try:
            s["t_aligned_s"].append(float(r["t_aligned_s"]))
            s["values"].append(float(r["value"]))
        except (KeyError, ValueError):
            continue
    return list(out.values())


def view(pid: str) -> dict | None:
    root = _home() / pid
    meta = _read_json(root, "reopened.json")
    if meta is None:
        return None
    run_man = _read_json(root, RUN_MANIFEST) or {}
    exp_man = _read_json(root, EXP_MANIFEST) or {}
    run = _read_json(root, "run/run.json") or {}
    figures = []
    for spec_path in sorted((root / "run" / "figures").glob("figure_*.json")) if (root / "run" / "figures").is_dir() else []:
        if spec_path.name.endswith("_data.json"):
            continue
        spec = json.loads(spec_path.read_text(encoding="utf-8"))
        data = spec_path.with_name(spec_path.stem + "_data.csv")
        figures.append({"id": spec.get("id"), "title": (spec.get("spec") or {}).get("title"), "spec": spec.get("spec"),
                        "created_utc": spec.get("created_utc"), "actor": spec.get("actor"),
                        "data_file": f"run/figures/{data.name}" if data.is_file() else None,
                        "data_sha256": _sha(data.read_bytes()) if data.is_file() else None,
                        "series": _figure_series(data.read_bytes()) if data.is_file() else []})
    included = run_man.get("included_artifacts") or []
    evidence = [{"path": i["path"], "kind": i["kind"], "evidence_id": i.get("evidence_id"), "acquired_utc": i.get("acquired_utc"),
                 "sha256": i.get("sha256"), "observations": i.get("observations") or []}
                for i in included if str(i.get("path", "")).startswith("evidence/")]
    return {"id": pid, "reopened_utc": meta["reopened_utc"], "package_sha256": meta["package_sha256"], "filename": meta.get("filename"),
            "read_only": True, "package_version": run_man.get("format_version"), "software": run_man.get("software"),
            "home": home_workspace.state(pa._st(), pid, run_man, pa._resolve) if data_home.is_home() else None, "integrity": meta["integrity"],
            "run": {"run_id": run_man.get("run_id"), "experiment_id": run_man.get("experiment_id"), "title": run_man.get("title"),
                    "serial": (run.get("header") or {}).get("serial") or run.get("serial"), "status": run_man.get("run_status"),
                    "source": run_man.get("source"), "protocol": run_man.get("protocol"), "generated_utc": run_man.get("generated_utc")},
            "review": {"verdicts": _read_json(root, "evidence/outcome_reviews.json") or [],
                       "onset_reviews": _read_json(root, "evidence/onset_reviews.json") or []},
            "onset": _read_json(root, "run/onset.json"),
            "pt_stages": _read_json(root, "run/pt_stages.json"),
            "eligibility": _read_json(root, "run/analysis_eligibility.json"),
            "evidence": evidence, "figures": figures,
            "missing_artifacts": run_man.get("missing_artifacts") or [],
            "experiment_files": len(exp_man.get("files") or []),
            "note": "Reopened read-only from the package. Nothing here is part of this computer's lab record, and nothing can be "
                    "reviewed or changed here; review the run where it was recorded."}


def reopen(path: pathlib.Path, filename: str | None) -> tuple[dict, bool]:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            h.update(block)
    digest = h.hexdigest()
    pid = digest[:16]
    dest = _home() / pid
    if (dest / "reopened.json").is_file():
        return view(pid), False
    try:
        z = zipfile.ZipFile(path)
    except zipfile.BadZipFile:
        raise PackageError("not_a_zip", "The file is not a .zip run package.") from None
    with z:
        try:
            integrity = verify(z)
        except (zipfile.BadZipFile, zlib.error, EOFError, OSError, NotImplementedError, RuntimeError):
            raise PackageError("damaged", "The package is damaged and cannot be read in full. Nothing was added. Copy or export it again.") from None
        tmp = pathlib.Path(tempfile.mkdtemp(dir=_home(), prefix=".incoming-"))
        try:
            for info in z.infolist():
                if info.is_dir():
                    continue
                target = tmp / info.filename
                target.parent.mkdir(parents=True, exist_ok=True)
                with z.open(info) as src, target.open("wb") as out:
                    shutil.copyfileobj(src, out, 1024 * 1024)
            meta = {"reopened_utc": datetime.now(timezone.utc).isoformat(), "package_sha256": digest, "filename": filename,
                    "integrity": {"status": "verified", "evidence_files_checked": integrity["evidence_files_checked"],
                                  "run_files": integrity["run_files"], "run_files_checked": integrity["run_files_checked"]}}
            (tmp / "reopened.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
            tmp.replace(dest)
        except Exception:
            shutil.rmtree(tmp, ignore_errors=True)
            raise
    return view(pid), True


def _err(e: PackageError) -> JSONResponse:
    return JSONResponse({"error": e.message, "code": e.code}, status_code=e.status)


@router.post("/reopen")
async def reopen_package(request: Request, filename: str | None = Query(None)):
    _home().mkdir(parents=True, exist_ok=True)
    fd, name = tempfile.mkstemp(dir=_home(), prefix=".upload-", suffix=".zip")
    path = pathlib.Path(name)
    size = 0
    try:
        with open(fd, "wb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_PACKAGE_BYTES:
                    return _err(PackageError("too_large", "The package is larger than 4 GiB.", 413))
                out.write(chunk)
        if size == 0:
            return _err(PackageError("empty", "Choose a run package (.zip) to reopen."))
        try:
            out_view, created = reopen(path, filename)
        except PackageError as e:
            return _err(e)
        workspace = None
        if data_home.is_home():
            workspace = home_workspace.add(pa._st(), out_view["id"], _home() / out_view["id"])
            out_view = view(out_view["id"])
        return JSONResponse({"package": out_view, "duplicate": not created, "workspace": workspace}, status_code=201 if created else 200)
    finally:
        path.unlink(missing_ok=True)


@router.get("")
async def list_packages():
    home = _home()
    rows = []
    for d in sorted(home.iterdir()) if home.is_dir() else []:
        if d.is_dir() and not d.name.startswith(".") and (d / "reopened.json").is_file():
            v = view(d.name)
            rows.append({k: v[k] for k in ("id", "reopened_utc", "filename", "integrity", "home")} | {"run": v["run"]})
    rows.sort(key=lambda r: r["reopened_utc"], reverse=True)
    return {"packages": rows}


@router.get("/{pid}")
async def get_package(pid: str):
    if not pid.isalnum():
        return pa._err("invalid_package", "Unknown package.", 404)
    v = view(pid)
    return v if v is not None else pa._err("package_not_found", f"No reopened package {pid} on this computer.", 404)


@router.get("/{pid}/check")
async def check_package(pid: str):
    from . import analysis_eligibility
    out = home_workspace.check(pa._st(), pid, _home() / pid, analysis_eligibility.run_eligibility) if data_home.is_home() and pid.isalnum() else None
    return out if out is not None else pa._err("not_in_workspace", "This package's run is not in a home workspace on this computer.", 404)


@router.get("/{pid}/file")
async def package_file(pid: str, path: str = Query(...)):
    if not pid.isalnum() or not _safe(path) or not path.startswith(("evidence/", "run/")):
        return pa._err("invalid_path", "That path is not part of a package.", 404)
    p = _home() / pid / path
    if not p.is_file():
        return pa._err("file_not_found", f"{path} is not in this package.", 404)
    return FileResponse(p, media_type=MEDIA.get(p.suffix.lower(), "application/octet-stream"))
