"""Reproducible clean generation of the CAD outputs.

`python -m mh100.cad.build` builds every current variant, writes `outputs/cad/MANIFEST.json` (what was generated, from which parameters, at which git commit, with
SHA-256 of each file) and ARCHIVES any file in outputs/cad/{step,stl} or outputs/plots/cad_* that no current variant produces into
`outputs/cad/archive_superseded/` (never deleted: the archive keeps traceability; history is also in git). Source, tests and reports are never touched.
"""
from __future__ import annotations

import datetime
import hashlib
import json
import pathlib
import shutil
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[3]
CAD = ROOT / "outputs" / "cad"
PLOTS = ROOT / "outputs" / "plots"
ARCHIVE = CAD / "archive_superseded"
VIEWS = ("isometric", "exploded", "plan", "section_y0", "section_y0_zoom", "section_x0", "detail_window")


def expected_files(tag: str, part_names) -> dict:
    """Relative paths (to ROOT) that a build with this tag produces."""
    out = {"step": [], "stl": [], "plots": []}
    out["step"].append(f"outputs/cad/step/MH100_RevA_assembly_{tag}.step")
    out["stl"].append(f"outputs/cad/stl/MH100_RevA_all_{tag}.stl")
    for n in part_names:
        out["step"].append(f"outputs/cad/step/{n}_{tag}.step")
        out["stl"].append(f"outputs/cad/stl/{n}_{tag}.stl")
    for v in VIEWS:
        out["plots"].append(f"outputs/plots/cad_{v}_{tag}.png")
    return out


def _sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def git_commit() -> str:
    try:
        return subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True, timeout=20).stdout.strip() or "unknown"
    except Exception:
        return "unknown"


def stale_files(expected_all: set) -> list:
    stale = []
    for pat_dir, pat in ((CAD / "step", "*.step"), (CAD / "stl", "*.stl"), (PLOTS, "cad_*.png")):
        if pat_dir.exists():
            for f in sorted(pat_dir.glob(pat)):
                rel = f.relative_to(ROOT).as_posix()
                if rel not in expected_all:
                    stale.append(f)
    return stale


def archive_stale(expected_all: set, dry_run=False) -> list:
    moved = []
    for f in stale_files(expected_all):
        rel = f.relative_to(ROOT)
        dest = ARCHIVE / rel.parts[-2] / f.name if rel.parts[-2] in ("step", "stl") else ARCHIVE / "plots" / f.name
        moved.append((rel.as_posix(), dest.relative_to(ROOT).as_posix()))
        if not dry_run:
            dest.parent.mkdir(parents=True, exist_ok=True)
            shutil.move(str(f), str(dest))
    return moved


def write_manifest(variants: list, expected_all: set, moved: list):
    from . import check_stale as S

    files = {}
    for rel in sorted(expected_all):
        f = ROOT / rel
        if f.exists():
            files[rel] = _sha(f)
    man = {"generated_utc": datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds"), "git_commit_at_generation": git_commit(),
           "geometry_source_sha256": S.source_hash(),
           "generator": "PYTHONPATH=src python -m mh100.cad.build", "variants": variants, "n_files": len(files), "files_sha256": files,
           "archived_this_run": moved,
           "status": "PRELIMINARY geometry; every file here is generated, provisional and NOT fabrication-ready"}
    CAD.mkdir(parents=True, exist_ok=True)
    (CAD / "MANIFEST.json").write_text(json.dumps(man, indent=2), encoding="utf-8")
    (CAD / "README.md").write_text(
        "# outputs/cad (generated)\n\nEverything in `step/` and `stl/` (and `outputs/plots/cad_*.png`) is produced by `PYTHONPATH=src python -m mh100.cad.build` from the parametric model. "
        "`MANIFEST.json` lists exactly the current files (SHA-256), the variants and the parameters that produced them. Files of superseded geometry are moved to `archive_superseded/` "
        "by the same command and must not be used. Variants: `scenarioA` = Rev A primary (10x MPlanN, T2 cartridge, 363 um coated OD, provisional); `scenarioB` = legacy 393 um "
        "sensitivity only; `scenarioA_50x_provisional` = 50x variant (focus/WD/cover correction unvalidated).\n", encoding="utf-8")
    return man
