"""Stale-geometry detection: did the CAD output (outputs/cad/MANIFEST.json) regenerate
since the parametric source last changed?

Root cause this guards against (found 2026-11-16): `viz/meshes.py.load_shape()` reads the
committed per-part STEP files FIRST and only falls back to the live parametric model if a
STEP file is missing.  That means every rendering silently uses whatever geometry was last
exported -- if the CadQuery source changes (a part moves, a dimension changes) but nobody
re-runs `python -m mh100.cad.build`, every downstream rendering keeps showing the OLD shape
with no error, no warning, nothing.  This happened for real: `MANIFEST.json` was stamped at
commit a2afd72, but commit 6469c41 (TEC lead feedthrough position fix) changed
`cooling_block.py` afterwards without a regen -- so every STEP file was one geometry fix
behind every rendering.

Two independent checks, both must pass:
  1. commit check   -- compares MANIFEST's `git_commit_at_generation` against the most
     recent commit that touched a geometry-affecting source file (`git log` on the tracked
     path set).  Catches "someone committed a CAD change and forgot to regen."
  2. dirty check     -- a hash of the current on-disk content of every geometry-affecting
     source file, compared against a hash stamped into MANIFEST.json at generation time.
     Catches "someone edited CAD source and hasn't committed yet" (the commit check alone
     is blind to this, since `git log` only sees committed history).

GEOMETRY_PATHS is deliberately explicit rather than "anything under src/mh100/" -- most of
the repo (physics models, docs, viz) does not affect exported geometry, and treating it as
stale would make this check cry wolf constantly and get ignored.
"""
from __future__ import annotations

import hashlib
import json
import pathlib
import subprocess

ROOT = pathlib.Path(__file__).resolve().parents[3]
MANIFEST = ROOT / "outputs" / "cad" / "MANIFEST.json"

# Every source file whose content can change exported STEP/STL geometry.
# (cad/*.py minus build.py/clean.py/views.py, which orchestrate/report but don't
#  themselves define any solid; sensitivity.py is a standalone sweep, not part of the
#  default build.py VARIANTS pipeline, but is included since it shares geometry code.)
GEOMETRY_PATHS = [
    "src/mh100/cad/__init__.py",
    "src/mh100/cad/assembly.py",
    "src/mh100/cad/base.py",
    "src/mh100/cad/capillary.py",
    "src/mh100/cad/cartridge.py",
    "src/mh100/cad/common.py",
    "src/mh100/cad/cooling_block.py",
    "src/mh100/cad/enclosure.py",
    "src/mh100/cad/imaging.py",
    "src/mh100/cad/optical_window.py",
    "src/mh100/cad/parameters.py",
    "src/mh100/cad/penetrations.py",
    "src/mh100/cad/seals.py",
    "src/mh100/cad/sensors.py",
    "src/mh100/cad/supports.py",
    "src/mh100/calculations/optics.py",
]


def _run(args, **kw):
    return subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=30, **kw)


def git_commit_head() -> str:
    r = _run(["git", "rev-parse", "HEAD"])
    return r.stdout.strip() or "unknown"


def last_geometry_commit() -> str | None:
    """Most recent commit (at or before HEAD) that touched any GEOMETRY_PATHS file."""
    r = _run(["git", "log", "-1", "--format=%H", "--"] + GEOMETRY_PATHS)
    out = r.stdout.strip()
    return out or None


def source_hash() -> str:
    """SHA-256 over the concatenated current on-disk content of every GEOMETRY_PATHS file,
    in a fixed order.  Changes the instant any geometry-affecting file is edited, committed
    or not."""
    h = hashlib.sha256()
    for rel in GEOMETRY_PATHS:
        f = ROOT / rel
        h.update(rel.encode())
        h.update(f.read_bytes() if f.exists() else b"<missing>")
    return h.hexdigest()


def dirty_geometry_files() -> list[str]:
    """Geometry-affecting files with uncommitted changes (staged or not)."""
    r = _run(["git", "status", "--porcelain", "--"] + GEOMETRY_PATHS)
    return [line[3:] for line in r.stdout.splitlines() if line.strip()]


def check() -> dict:
    """Returns a report dict; report['stale'] is True if the committed CAD outputs do not
    reflect the current geometry-affecting source (by commit history or by uncommitted
    edits)."""
    if not MANIFEST.exists():
        return {"stale": True, "reason": "MANIFEST.json missing -- CAD has never been built", "manifest_commit": None}

    man = json.loads(MANIFEST.read_text())
    manifest_commit = man.get("git_commit_at_generation")
    manifest_hash = man.get("geometry_source_sha256")  # may be absent in older manifests

    head = git_commit_head()
    last_geom = last_geometry_commit()
    dirty = dirty_geometry_files()
    cur_hash = source_hash()

    reasons = []
    if manifest_hash is not None and manifest_hash != cur_hash:
        reasons.append("geometry source hash differs from the hash stamped at last CAD build "
                        "(source changed, committed or not, since the last regen)")
    elif manifest_hash is None:
        # Older manifest without a stamped hash: fall back to the commit-only check.
        if last_geom and manifest_commit and last_geom != manifest_commit:
            # last_geom could be before or after manifest_commit in weird histories;
            # the real signal is whether manifest_commit is an ancestor of last_geom.
            r = _run(["git", "merge-base", "--is-ancestor", manifest_commit, last_geom])
            if r.returncode == 0:
                reasons.append(f"a geometry-affecting commit ({last_geom[:7]}) landed after "
                                f"the CAD was last built (at {manifest_commit[:7]})")
    if dirty:
        reasons.append(f"{len(dirty)} geometry-affecting file(s) have uncommitted changes: {', '.join(dirty)}")

    return {
        "stale": bool(reasons),
        "reasons": reasons,
        "manifest_commit": manifest_commit,
        "head_commit": head,
        "last_geometry_commit": last_geom,
        "dirty_files": dirty,
        "current_source_sha256": cur_hash,
        "manifest_source_sha256": manifest_hash,
    }


def main():
    r = check()
    if r["stale"]:
        print("STALE CAD GEOMETRY DETECTED:")
        for reason in r["reasons"]:
            print(f"  - {reason}")
        print("\nRun:  PYTHONPATH=src python -m mh100.cad.build")
        print("then re-run the rendering pipeline.")
        raise SystemExit(1)
    print(f"CAD outputs are current (manifest commit {r['manifest_commit'][:7] if r['manifest_commit'] else '?'}).")


if __name__ == "__main__":
    main()
