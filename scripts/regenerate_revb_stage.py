"""Rebuild the Rev B glass-stage STEP, STL and GLB directly from the OCC source.

Run from repository root: python scripts/regenerate_revb_stage.py
This is a design-preview export, not a fabrication authorization.
"""
from __future__ import annotations
import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

import cadquery as cq

from mh100.cad.revb_stage import build_stage
from mh100.viz.meshes import tessellate
from mh100.viz.glb import write_glb

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / "outputs/revb/stage"
GLB_PATH = OUTPUT / "revb_stage.glb"
SOURCE_FILES = (
    "src/mh100/cad/revb_stage.py",
    "src/mh100/cad/revb_capillary.py",
    "src/mh100/cad/capillary.py",
    "src/mh100/cad/common.py",
    "src/mh100/viz/meshes.py",
    "src/mh100/viz/glb.py",
)


def source_hash() -> str:
    digest = hashlib.sha256()
    for rel in SOURCE_FILES:
        digest.update(rel.encode("utf-8"))
        digest.update((ROOT / rel).read_bytes())
    return digest.hexdigest()


def main() -> None:
    parts = build_stage(od_mm=2.05)
    names = [p.name for p in parts]
    if len(names) != len(set(names)):
        raise RuntimeError("Duplicate Rev B part names")
    (OUTPUT / "stl").mkdir(parents=True, exist_ok=True)
    (OUTPUT / "step").mkdir(parents=True, exist_ok=True)
    meshes, record = [], []
    for part in parts:
        if not part.wp.val().isValid():
            raise RuntimeError(f"Invalid OCC solid: {part.name}")
        cq.exporters.export(part.wp, str(OUTPUT / "step" / (part.name + ".step")), exportType="STEP")
        cq.exporters.export(part.wp, str(OUTPUT / "stl" / (part.name + ".stl")), exportType="STL")
        m = tessellate(
            part.wp, part.color, part.alpha, part.name,
            tol=0.04, ang=0.25, provisional=part.provisional
        )
        if m is None:
            raise RuntimeError(f"Unable to tessellate: {part.name}")
        meshes.append(m)
        record.append({
            "name": part.name,
            "material": part.material,
            "role": part.role,
            "provisional": part.provisional,
            "volume_mm3": round(part.volume, 4),
            "notes": part.notes,
        })
    write_glb(meshes, GLB_PATH, extras={
        "revision": "MH-100 Rev B",
        "glass": "KIMBLE 34500-99 (K1; 2.05 mm derived CAD midpoint)",
        "status": "UNVERIFIED CAD PREVIEW; NOT PRESSURE-QUALIFIED; no glass seal or hardware approval",
    })
    manifest = {
        "config": "Rev B custom KIMBLE glass thermal stage",
        "od_mm_reference": 2.05,
        "od_mm_sensitivity": [1.9, 2.2],
        "generated_utc": datetime.now(timezone.utc).isoformat(),
        "source_sha256": source_hash(),
        "sources": list(SOURCE_FILES),
        "n_parts": len(parts),
        "parts": record,
        "status": "CAD source regenerated; NOT fabrication/pressure approval; COTS connector illustrative",
    }
    (OUTPUT / "STAGE_MANIFEST.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    print(f"Rev B regenerated: {len(parts)} valid parts, {GLB_PATH}, source sha {manifest['source_sha256']}")


if __name__ == "__main__":
    main()
