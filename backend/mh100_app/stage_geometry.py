"""Stage geometry along the capillary, measured from the stage revision's own CAD files (STL bounding boxes).

One axis for the whole Reactor Map: position along the capillary in mm, zero at the upstream (inlet-side) edge of the cooled
block, positive in the flow direction. Every feature names the file and file hash it was measured from. These are DESIGN
positions from the revision's CAD (PLANNING_ONLY), not a survey of the assembled stage: the operator's own measured positions are
entered separately and say whether they used this axis.
"""
from __future__ import annotations

import pathlib
import struct

AXIS_REFERENCE = "upstream edge of the cooled block"
AXIS = ("position along the capillary (mm), 0 at the upstream edge of the cooled block, positive in the flow direction; "
        "measured from the stage revision's CAD files")

# (feature id, label, kind, file in the revision, how the position is taken)
PARTS = [
    ("cooled_length", "Cooled length (copper cold block)", "cooled_length", "sensor_bore_1p2mm/cold_block_revb_CU.stl", "span"),
    ("capillary", "Capillary", "capillary", "capillary.stl", "span"),
    ("inlet_fitting", "Inlet connector sleeve", "fitting", "connector_sleeve_inlet.stl", "span"),
    ("outlet_fitting", "Outlet connector sleeve", "fitting", "connector_sleeve_outlet.stl", "span"),
    ("block_probe", "Block temperature probe (MP-2444 thermistor, te_control_temp_c)", "temperature_probe",
     "sensor_bore_1p2mm/mp2444_thermistor_REF.stl", "point"),
]


def stl_bbox(path: pathlib.Path) -> tuple[list[float], list[float]] | None:
    """Axis-aligned bounds of a binary or ASCII STL; None when the file is not readable as one."""
    b = path.read_bytes()
    pts: list[tuple[float, float, float]] = []
    if len(b) >= 84 and 84 + 50 * struct.unpack_from("<I", b, 80)[0] == len(b):
        n = struct.unpack_from("<I", b, 80)[0]
        for i in range(n):
            v = struct.unpack_from("<12f", b, 84 + 50 * i)[3:]
            pts += [v[0:3], v[3:6], v[6:9]]
    else:
        for line in b.decode("latin-1").splitlines():
            s = line.split()
            if len(s) == 4 and s[0] == "vertex":
                pts.append(tuple(float(x) for x in s[1:]))
    if not pts:
        return None
    return [min(p[k] for p in pts) for k in range(3)], [max(p[k] for p in pts) for k in range(3)]


def measure(root: pathlib.Path, hashes: dict[str, str]) -> dict:
    """Geometry of one revision. The capillary's long axis is the stage axis; flow runs from the inlet sleeve to the outlet."""
    boxes, missing = {}, []
    for fid, _l, _k, f, _m in PARTS:
        p = root / f
        bb = stl_bbox(p) if p.is_file() else None
        if bb is None:
            missing.append(f)
        else:
            boxes[fid] = bb
    if "capillary" not in boxes or "cooled_length" not in boxes:
        return {"available": False, "reason": f"The revision has no readable {' or '.join(missing)}.", "axis": AXIS, "features": []}
    lo, hi = boxes["capillary"]
    k = max(range(3), key=lambda i: hi[i] - lo[i])                      # the capillary's long axis
    sign = 1.0
    if "inlet_fitting" in boxes and "outlet_fitting" in boxes:
        mid = lambda fid: (boxes[fid][0][k] + boxes[fid][1][k]) / 2
        sign = 1.0 if mid("inlet_fitting") < mid("outlet_fitting") else -1.0
    cb_lo, cb_hi = boxes["cooled_length"][0][k], boxes["cooled_length"][1][k]
    zero = cb_lo if sign > 0 else cb_hi
    pos = lambda c: round(sign * (c - zero), 3)
    out = []
    for fid, label, kind, f, how in PARTS:
        if fid not in boxes:
            continue
        a, b = sorted((pos(boxes[fid][0][k]), pos(boxes[fid][1][k])))
        feat = {"id": fid, "label": label, "kind": kind, "file": f, "file_sha256": hashes.get(f), "origin": "revision CAD"}
        if how == "span":
            feat.update(from_mm=a, to_mm=b, length_mm=round(b - a, 3))
        else:                                                           # a probe lies ACROSS the capillary: its position is its centre
            feat.update(at_mm=round((a + b) / 2, 3), extent_mm=round(b - a, 3))
        out.append(feat)
    names = ["X", "Y", "Z"]
    return {"available": True, "axis": AXIS, "axis_reference": AXIS_REFERENCE, "cad_axis": f"{'+' if sign > 0 else '-'}{names[k]}",
            "features": out, "not_measured": missing,
            "note": "Design positions from the revision's CAD. The microscope field of view and Raman spots depend on the optics set-up "
                    "and are entered per run; the window aperture is part of the merged lid mesh and is not measured here."}
