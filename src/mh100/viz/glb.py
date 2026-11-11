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


def write_glb(meshes, path, extras=None):
    """meshes: iterable of raster.Mesh (mm). Returns path."""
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
        nodes.append({"name": m.name, "mesh": len(gmeshes) - 1})
    doc = {"asset": {"version": "2.0", "generator": "mh100.viz.glb", "extras": {"units": "metres (CAD mm / 1000)", "frame": "CAD frame: X along capillary, Z up", **(extras or {})}},
           "scene": 0, "scenes": [{"nodes": list(range(len(nodes)))}], "nodes": nodes, "meshes": gmeshes, "materials": mats, "accessors": accs,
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


def export(path=OUT):
    from . import meshes as M
    from .figures import P10
    ms = M.build_meshes(P10, "scenarioA", tol_scale=2.0)
    return write_glb(ms, path, {"configuration": "Rev A: 10x MPlanN, T2 cartridge, Scenario A capillary (provisional)"})


if __name__ == "__main__":
    print(export())
