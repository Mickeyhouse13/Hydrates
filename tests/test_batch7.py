"""Batch 7: GLB subsystem/provenance grouping, the bundled three.js viewer, and the rendering index."""
from __future__ import annotations

import json
import pathlib
import re
import struct

import pytest

from mh100.viz import schedule as S

ROOT = pathlib.Path(__file__).resolve().parents[1]


def _parse_glb(path):
    b = pathlib.Path(path).read_bytes()
    magic, ver, total = struct.unpack("<III", b[:12])
    assert magic == 0x46546C67 and ver == 2 and total == len(b)
    n, _t = struct.unpack("<II", b[12:20])
    doc = json.loads(b[20:20 + n])
    off = 20 + n
    n2, t2 = struct.unpack("<II", b[off:off + 8])
    assert t2 == 0x004E4942 and n2 == len(b) - off - 8
    return doc


# ---------------------------------------------------------------------------------------------------- schedule.py: subsystem + provenance
def test_every_group_has_a_subsystem_and_a_valid_provenance():
    valid_sub = {"fluidic", "thermal", "electrical", "optical", "structural"}
    valid_prov = {S.PRINTABLE, S.PURCHASED, S.MACHINED, S.NOT_YET_QUALIFIED}
    for g in S.GROUPS:
        key = g[0]
        assert S.SUBSYSTEM.get(key) in valid_sub, key
        label, note = S.provenance_of(key)
        assert label in valid_prov
        assert note


def test_placeholder_groups_are_never_assigned_a_fabrication_method():
    # a PLACEHOLDER envelope has no real design yet -- provenance_of() must say NOT_YET_QUALIFIED
    # regardless of what _PROVENANCE_PARAM says, even if a future edit mistakenly adds an entry for one.
    for g in S.GROUPS:
        if g[3] == S.PLACE:
            label, _note = S.provenance_of(g[0])
            assert label == S.NOT_YET_QUALIFIED, g[0]


def test_subsystem_of_matches_group_membership():
    for g in S.GROUPS:
        for part_name in g[2]:
            assert S.subsystem_of(part_name) == S.SUBSYSTEM[g[0]]


# ---------------------------------------------------------------------------------------------------- glb.py: grouped export
def test_glb_build_part_meta_covers_every_schedule_part():
    from mh100.viz.glb import build_part_meta
    meta = build_part_meta()
    all_parts = {n for g in S.GROUPS for n in g[2]}
    assert set(meta) == all_parts
    for n, (key, name, status, subsystem, prov_label, prov_note) in meta.items():
        assert status in (S.FULL, S.PARAM, S.PLACE, S.NONE)
        assert subsystem in {"fluidic", "thermal", "electrical", "optical", "structural"}


def test_write_glb_without_part_meta_stays_flat_backward_compatible(tmp_path):
    import numpy as np
    from mh100.viz.glb import write_glb
    from mh100.viz.raster import Mesh
    V = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], float)
    F = np.array([[0, 1, 2], [0, 1, 3]])
    N = np.tile([0.0, 0.0, 1.0], (4, 1))
    p = write_glb([Mesh("a", V, F, N, (0.5, 0.5, 0.5))], tmp_path / "flat.glb")
    doc = _parse_glb(p)
    assert len(doc["nodes"]) == 1
    assert doc["scenes"][0]["nodes"] == [0]


def test_write_glb_with_part_meta_groups_nodes_by_subsystem(tmp_path):
    import numpy as np
    from mh100.viz.glb import write_glb
    from mh100.viz.raster import Mesh
    V = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], float)
    F = np.array([[0, 1, 2], [0, 1, 3]])
    N = np.tile([0.0, 0.0, 1.0], (4, 1))
    meshes = [Mesh("tec_module_1", V, F, N, (0.1, 0.1, 0.1)), Mesh("capillary_silica", V, F, N, (0.1, 0.5, 0.9))]
    from mh100.viz.glb import build_part_meta
    meta = build_part_meta()
    p = write_glb(meshes, tmp_path / "grouped.glb", part_meta=meta)
    doc = _parse_glb(p)
    groups = {n["name"]: n for n in doc["nodes"] if n.get("extras", {}).get("kind") == "subsystem_group"}
    assert "group_thermal" in groups and "group_fluidic" in groups
    part_nodes = {n["name"]: n for n in doc["nodes"] if "part" in n.get("extras", {})}
    assert part_nodes["tec_module_1"]["extras"]["subsystem"] == "thermal"
    assert part_nodes["tec_module_1"]["extras"]["provenance"] == S.NOT_YET_QUALIFIED   # TEC is PLACEHOLDER
    assert part_nodes["capillary_silica"]["extras"]["subsystem"] == "fluidic"
    assert part_nodes["capillary_silica"]["extras"]["status"] == S.PARAM


@pytest.mark.skipif(not (ROOT / "outputs" / "renderings" / "MH100_RevA_assembly.glb").exists(), reason="renderings not generated")
def test_committed_glb_has_subsystem_groups_and_extras():
    doc = _parse_glb(ROOT / "outputs" / "renderings" / "MH100_RevA_assembly.glb")
    group_names = {n["name"] for n in doc["nodes"] if n.get("extras", {}).get("kind") == "subsystem_group"}
    assert group_names == {"group_fluidic", "group_thermal", "group_electrical", "group_optical", "group_structural"}
    parts_with_extras = [n for n in doc["nodes"] if "part" in n.get("extras", {})]
    assert len(parts_with_extras) >= 50
    for n in parts_with_extras:
        ex = n["extras"]
        for k in ("part", "group", "group_name", "status", "subsystem", "provenance", "provenance_note"):
            assert k in ex


# ---------------------------------------------------------------------------------------------------- viewer.py
def test_viewer_build_embeds_valid_json_and_references_the_glb(tmp_path):
    from mh100.viz import viewer as V
    glb_stub = tmp_path / "stub.glb"
    glb_stub.write_bytes(b"glTF-stub")
    out = V.build(glb_path=glb_stub, out=tmp_path / "viewer.html")
    html = out.read_text(encoding="utf-8")
    assert "stub.glb" in html
    for name in ("SUBSYSTEM_COLOR", "STATUS_COLOR", "PROVENANCE_COLOR", "EXPLODE_MM"):
        m = re.search(name + r" = (\{.*?\});", html, re.S)
        assert m, name
        json.loads(m.group(1))        # must be valid JSON


@pytest.mark.skipif(not (ROOT / "outputs" / "renderings" / "MH100_RevA_viewer.html").exists(), reason="renderings not generated")
def test_committed_viewer_references_committed_glb():
    html = (ROOT / "outputs" / "renderings" / "MH100_RevA_viewer.html").read_text(encoding="utf-8")
    m = re.search(r'GLB_PATH = "(.*?)"', html)
    assert m and (ROOT / "outputs" / "renderings" / m.group(1)).exists()


def test_viewer_is_self_contained_no_cdn(tmp_path):
    """Audit fix, 2026-11-17: the viewer used to import three.js from unpkg.com at view time. Checks
    the generated HTML has no remote URL anywhere, the importmap points at local relative paths, and
    build() actually copies vendor/three/ next to the HTML so those paths resolve on disk."""
    from mh100.viz import viewer as V
    glb_stub = tmp_path / "stub.glb"
    glb_stub.write_bytes(b"glTF-stub")
    out = V.build(glb_path=glb_stub, out=tmp_path / "viewer.html")
    html = out.read_text(encoding="utf-8")
    for banned in ("unpkg.com", "cdn.", "jsdelivr", "http://", "https://"):
        assert banned not in html, f"found a remote reference ({banned!r}) in a viewer meant to be self-contained"
    m = re.search(r'"imports":\s*\{\s*"three":\s*"(.*?)".*?"three/addons/":\s*"(.*?)"', html, re.S)
    assert m, "importmap not found"
    three_rel, addons_rel = m.group(1), m.group(2)
    assert (out.parent / three_rel).resolve().is_file()
    assert (out.parent / addons_rel.rstrip("/") / "controls" / "OrbitControls.js").resolve().is_file()
    assert (out.parent / addons_rel.rstrip("/") / "loaders" / "GLTFLoader.js").resolve().is_file()
    assert (out.parent / addons_rel.rstrip("/") / "utils" / "BufferGeometryUtils.js").resolve().is_file()


def test_vendored_three_matches_the_importmap_version():
    from mh100.viz import viewer as V
    version = (V.VENDOR_THREE / "VERSION").read_text(encoding="utf-8").strip()
    assert version in V.TEMPLATE  # the importmap comment/version string, kept in sync by hand -- this test notices drift


# ---------------------------------------------------------------------------------------------------- rendering_index.py
def test_rendering_index_covers_every_figure_id_once():
    from mh100.viz.rendering_index import ROWS
    ids = [r[0] for r in ROWS]
    assert len(ids) == len(set(ids)), "duplicate figure id in the rendering index"
    for fid, view, name, files, vis, purpose, unc in ROWS:
        assert fid and view and name and files and vis and purpose and unc


def test_rendering_index_render_includes_do_not_merge_warning():
    from mh100.viz.rendering_index import render
    text = render()
    assert "Do not merge" in text
    assert "fabrication drawing" in text
