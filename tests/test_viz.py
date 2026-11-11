"""Visualization package: component schedule coverage, GLB structure, figure outputs, regenerable schedule document."""
import json
import pathlib
import struct

import pytest

from mh100.viz import schedule as S

ROOT = pathlib.Path(__file__).resolve().parents[1]
REND = ROOT / "outputs" / "renderings"


def test_schedule_status_values_and_no_overclaim():
    valid = {S.FULL, S.PARAM, S.PLACE, S.NONE}
    assert all(g[3] in valid for g in S.GROUPS)
    assert not any(g[3] == S.FULL for g in S.GROUPS)           # nothing in Rev A is validated enough to be 'fully modeled'
    keys = [g[0] for g in S.GROUPS]
    assert len(keys) == len(set(keys))
    assert len(S.NOT_MODELED) >= 8                               # missing seals, cooling channels, interfaces are listed, not hidden
    assert any("seal" in n[0].lower() for n in S.NOT_MODELED) and any("channel" in n[0].lower() for n in S.NOT_MODELED)


def test_schedule_covers_every_cad_part():
    pytest.importorskip("cadquery")
    from mh100.viz import meshes as M
    from mh100.viz.figures import P10
    names = set(M.part_meta(P10))
    groups, missing = S.groups_of(names)
    assert missing == []
    stale = {n for g in S.GROUPS for n in g[2]} - names
    assert stale == set()


def test_schedule_doc_matches_generator():
    from mh100.viz import schedule_doc
    assert (ROOT / "docs" / "MH100_component_schedule.md").read_text(encoding="utf-8") == schedule_doc.render()


def _parse_glb(path):
    b = pathlib.Path(path).read_bytes()
    magic, ver, total = struct.unpack("<III", b[:12])
    assert magic == 0x46546C67 and ver == 2 and total == len(b)
    n, t = struct.unpack("<II", b[12:20])
    assert t == 0x4E4F534A
    doc = json.loads(b[20:20 + n])
    off = 20 + n
    n2, t2 = struct.unpack("<II", b[off:off + 8])
    assert t2 == 0x004E4942 and n2 == len(b) - off - 8
    return doc, b[off + 8:]


def test_glb_writer_roundtrip(tmp_path):
    import numpy as np
    from mh100.viz.glb import write_glb
    from mh100.viz.raster import Mesh
    V = np.array([[0, 0, 0], [10, 0, 0], [0, 10, 0], [0, 0, 10]], float)
    F = np.array([[0, 1, 2], [0, 1, 3]])
    N = np.tile([0.0, 0.0, 1.0], (4, 1))
    p = write_glb([Mesh("a", V, F, N, (0.5, 0.5, 0.5)), Mesh("g", V, F, N, (0.1, 0.5, 0.9), alpha=0.4)], tmp_path / "t.glb")
    doc, binary = _parse_glb(p)
    assert len(doc["nodes"]) == 2 and any(m.get("alphaMode") == "BLEND" for m in doc["materials"])
    pos = doc["accessors"][doc["meshes"][0]["primitives"][0]["attributes"]["POSITION"]]
    assert pos["max"] == pytest.approx([0.01, 0.01, 0.01]) and pos["count"] == 4        # mm -> m
    assert doc["buffers"][0]["byteLength"] == len(binary)


def test_committed_glb_and_figures_are_valid():
    glb = REND / "MH100_RevA_assembly.glb"
    if not glb.exists():
        pytest.skip("renderings not generated")
    doc, binary = _parse_glb(glb)
    assert len(doc["nodes"]) >= 50
    for a in doc["accessors"]:
        v = doc["bufferViews"][a["bufferView"]]
        assert v["byteOffset"] + v["byteLength"] <= len(binary)
    for stem in ("fig01_assembly_isometric", "fig02_exploded_assembly", "fig03_longitudinal_section", "fig04_transverse_section", "fig05_optical_integration", "fig06_system_diagram"):
        assert (REND / f"{stem}.png").stat().st_size > 50_000
        assert (REND / f"{stem}.pdf").stat().st_size > 10_000


def test_raster_smoke_and_section_through_real_step():
    pytest.importorskip("cadquery")
    import numpy as np
    from mh100.viz import meshes as M, raster as R
    from mh100.viz.figures import P10, ortho_cam
    ms = M.build_meshes(P10, "scenarioA", cut=("y", 0.0, True), hide=("objective_10x_envelope",), tol_scale=3.0)
    assert len(ms) >= 30
    pts = np.vstack([m.V for m in ms])
    assert pts[:, 0].min() < -100 and pts[:, 0].max() > 100            # tee to outlet stub, from the STEP geometry
    assert pts[:, 1].min() >= -1e-6                                    # exact section keeps y >= 0
    img = R.render(ortho_cam(pts, "xz", (400, 200), margin=10), ms, ss=1)
    assert img.shape == (200, 400, 3) and (img < 250).any() and img.std() > 5
