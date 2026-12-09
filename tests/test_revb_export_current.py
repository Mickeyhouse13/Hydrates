"""Ensure the committed Rev B GLB/STEP preview comes from current OCC source."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]


def test_revb_export_manifest_fingerprint_matches_current_source():
    path = ROOT / "outputs/revb/stage/STAGE_MANIFEST.json"
    manifest = json.loads(path.read_text(encoding="utf-8"))
    digest = hashlib.sha256()
    for rel in manifest["sources"]:
        digest.update(rel.encode("utf-8"))
        digest.update((ROOT / rel).read_bytes())
    assert manifest["source_sha256"] == digest.hexdigest(), (
        "Rev B generated geometry is stale; run python scripts/regenerate_revb_stage.py"
    )


def test_revb_export_manifest_material_and_parts():
    root = ROOT / "outputs/revb/stage"
    man = json.loads((root / "STAGE_MANIFEST.json").read_text(encoding="utf-8"))
    assert man["n_parts"] == 22
    glass = next(p for p in man["parts"] if p["name"] == "glass_capillary")
    assert glass["material"] == "borosilicate"
    assert "UNVERIFIED" in man["status"] or "NOT fabrication" in man["status"]
    assert (root / "revb_stage.glb").stat().st_size > 1000
    assert (root / "step/glass_cartridge.step").exists()
    assert (root / "stl/glass_cartridge.stl").exists()
