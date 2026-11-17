"""Minimal glTF 2.0 binary (GLB) writer for the Rev A assembly: one node + mesh per CAD part, one material per part colour (alpha BLEND for glass/polymer).
Units: metres (CAD mm / 1000). Y-up convention is NOT applied: the CAD frame (X along the capillary, Z up) is kept and documented in asset.extras.
STEP stays authoritative; the GLB is a presentation export."""
from __future__ import annotations

import json
import pathlib
import struct

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs" / "renderings" / "MH100_RevA_assembly.glb"


def _pad(b: bytes, fill=b"\x00") -> bytes:
    return b + fill * (-len(b) % 4)


SUBSYSTEM_ORDER = ("fluidic", "thermal", "electrical", "optical", "structural")


def write_glb(meshes, path, extras=None, part_meta=None):
    """meshes: iterable of raster.Mesh (mm). part_meta: optional {part_name: (group_key, group_name, status,
    subsystem, provenance_label, provenance_note)} -- when given, every part node is nested one level under a
    named subsystem group node (fluidic/thermal/electrical/optical/structural) and carries that metadata in
    node.extras, so a GLB viewer can show/hide or colour by subsystem, status, or V0 fabrication provenance
    without re-deriving any of it from part names. Returns path."""
    buf = bytearray()
    views, accs, gmeshes, nodes, mats, matkey = [], [], [], [], [], {}

    def add(arr, target, ctype, typ, minmax=False):
        off = len(buf)
        buf.extend(_pad(arr.tobytes()))
        views.append({"buffer": 0, "byteOffset": off, "byteLength": arr.nbytes, "target": target})
        a = {"bufferView": len(views) - 1, "componentType": ctype, "count": int(len(arr)), "type": typ}
        if minmax:
            a["min"], a["max"] = arr.min(0).astype(float).tolist(), arr.max(0).astype(float).tolist()
        accs.append(a)
        return len(accs) - 1

    group_nodes = {s: [] for s in SUBSYSTEM_ORDER}
    for m in meshes:
        V = (np.asarray(m.V, np.float64) / 1000.0).astype(np.float32)
        N = np.asarray(m.N, np.float32)
        F = np.asarray(m.F, np.uint32)
        key = (tuple(round(float(c), 3) for c in m.color), round(float(m.alpha), 3))
        if key not in matkey:
            mat = {"name": f"mat{len(mats)}", "pbrMetallicRoughness": {"baseColorFactor": [*key[0], key[1]], "metallicFactor": 0.1, "roughnessFactor": 0.6}, "doubleSided": True}
            if key[1] < 0.999:
                mat["alphaMode"] = "BLEND"
            matkey[key] = len(mats)
            mats.append(mat)
        pa = add(V, 34962, 5126, "VEC3", minmax=True)
        na = add(N, 34962, 5126, "VEC3")
        ia = add(F.reshape(-1), 34963, 5125, "SCALAR")
        gmeshes.append({"name": m.name, "primitives": [{"attributes": {"POSITION": pa, "NORMAL": na}, "indices": ia, "material": matkey[key], "mode": 4}]})
        node = {"name": m.name, "mesh": len(gmeshes) - 1}
        meta = (part_meta or {}).get(m.name)
        subsystem = "structural"
        if meta:
            group_key, group_name, status, subsystem, prov_label, prov_note = meta
            node["extras"] = {"part": m.name, "group": group_key, "group_name": group_name, "status": status,
                               "subsystem": subsystem, "provenance": prov_label, "provenance_note": prov_note}
        nodes.append(node)
        group_nodes.setdefault(subsystem, []).append(len(nodes) - 1)

    root_nodes = []
    if part_meta:
        for s in SUBSYSTEM_ORDER:
            children = group_nodes.get(s, [])
            if not children:
                continue
            root_nodes.append(len(nodes))
            nodes.append({"name": f"group_{s}", "children": children, "extras": {"subsystem": s, "kind": "subsystem_group"}})
    else:
        root_nodes = list(range(len(nodes)))

    doc = {"asset": {"version": "2.0", "generator": "mh100.viz.glb", "extras": {"units": "metres (CAD mm / 1000)", "frame": "CAD frame: X along capillary, Z up", **(extras or {})}},
           "scene": 0, "scenes": [{"nodes": root_nodes}], "nodes": nodes, "meshes": gmeshes, "materials": mats, "accessors": accs,
           "bufferViews": views, "buffers": [{"byteLength": len(buf)}]}
    js = _pad(json.dumps(doc, separators=(",", ":")).encode(), b" ")
    bin_ = bytes(buf)
    total = 12 + 8 + len(js) + 8 + len(bin_)
    path = pathlib.Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "wb") as f:
        f.write(struct.pack("<III", 0x46546C67, 2, total))
        f.write(struct.pack("<II", len(js), 0x4E4F534A) + js)
        f.write(struct.pack("<II", len(bin_), 0x004E4942) + bin_)
    return path


def build_part_meta():
    """{part_name: (group_key, group_name, status, subsystem, provenance_label, provenance_note)} for every
    part in the component schedule (schedule.py GROUPS) -- the single source the GLB, the viewer and the
    rendering index all read subsystem/status/provenance from."""
    from . import schedule as S
    out = {}
    for g in S.GROUPS:
        key, name, part_names, status, _purpose, _gap = g
        subsystem = S.SUBSYSTEM.get(key, "structural")
        prov_label, prov_note = S.provenance_of(key)
        for n in part_names:
            out[n] = (key, name, status, subsystem, prov_label, prov_note)
    return out


def export(path=OUT):
    from . import meshes as M
    from .figures import P10
    ms = M.build_meshes(P10, "scenarioA", tol_scale=2.0)
    meta = build_part_meta()
    extras = {
        "configuration": "Rev A: 10x MPlanN, T2 cartridge, Scenario A capillary (provisional)",
        "subsystem_groups": "fluidic | thermal | electrical | optical | structural -- every part node sits under one group_<name> node and repeats the grouping in node.extras.subsystem",
        "status_values": "FULLY MODELED | PARAMETRIC - awaiting validation | PLACEHOLDER envelope (no part in Rev A is FULLY MODELED)",
        "provenance_values": "printable | purchased | machined | not yet qualified -- a provisional V0-prototype fabrication judgment per src/mh100/viz/schedule.py, NOT a procurement decision",
    }
    return write_glb(ms, path, extras, part_meta=meta)


if __name__ == "__main__":
    print(export())
