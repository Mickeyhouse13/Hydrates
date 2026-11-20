"""Derive the standalone platform part from the owner-supplied PlatformV5.stl.

The platform body is carried over triangle-for-triangle (no remeshing, no
dimension change). Any disconnected shell in the supplied file is exported as a
separate part, so the platform solid contains no connector or accessory
geometry. Purchased/printed parts are written only as labelled reference
envelopes placed in the preserved receivers, and the receivers are decoded from
the mesh so fit clearances can be checked against vendor/STL values.

Status: PLANNING_ONLY. Placement of reference envelopes along the receiver is
an assumption (ASM) until T-006 / F-012 measurements exist.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import struct
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent))
from render_platform_stl_review import connected_face_components, load_stl  # noqa: E402

V5_SHA256 = "566886F43FA5A11CB98926391A3177EEA3C344F88654D54FC457DC7DD9303781"
DEFAULT_OUT = pathlib.Path(__file__).resolve().parents[1] / "outputs" / "interface_reconciliation" / "standalone_platform"

# Reference envelopes (vendor/STL values recorded in config/custom_stage_interfaces.yaml).
WATER_BLOCK_MM = (40.0, 80.0, 12.0)  # VP, retailer listing, no tolerance
TEC_MM = (40.13, 44.70, 4.04)  # MP, Marlow TR060-6.5-40 porch-inclusive, -01 thickness
SLEEVE_REDUCED_BODY_MM = (12.0, 20.0, 14.9)  # ED, ConnectorSleveForThickerCapillaryREDUCED.stl
SLEEVE_FULL_BODY_MM = (14.0, 20.0, 14.9)  # ED, ConnectorSleveForThickerCapillary.stl
WATER_BLOCK_NOZZLE_OD_MM = 9.5  # VP, retailer listing
# UR photo 2026-11-20 (printed V5 + block), scaled from 40 mm block width; +/-2 mm, not a measurement.
PHOTO_NOZZLE_CENTER_SPACING_MM = 27.5
PHOTO_NOZZLE_PROTRUSION_MM = 16.0


def sha256(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def write_stl(path: pathlib.Path, tris: np.ndarray, name: str) -> None:
    tris = np.asarray(tris, dtype=np.float32)
    normals = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    length = np.linalg.norm(normals, axis=1, keepdims=True)
    normals = np.divide(normals, length, out=np.zeros_like(normals), where=length > 0)
    header = name.encode("ascii")[:80].ljust(80, b" ")
    with path.open("wb") as handle:
        handle.write(header + struct.pack("<I", len(tris)))
        for normal, tri in zip(normals, tris):
            handle.write(struct.pack("<12fH", *normal, *tri.reshape(-1), 0))


def box_tris(lo, hi) -> np.ndarray:
    x0, y0, z0 = lo
    x1, y1, z1 = hi
    v = np.array([[x0, y0, z0], [x1, y0, z0], [x1, y1, z0], [x0, y1, z0],
                  [x0, y0, z1], [x1, y0, z1], [x1, y1, z1], [x0, y1, z1]])
    faces = [(0, 2, 1), (0, 3, 2), (4, 5, 6), (4, 6, 7), (0, 1, 5), (0, 5, 4),
             (1, 2, 6), (1, 6, 5), (2, 3, 7), (2, 7, 6), (3, 0, 4), (3, 4, 7)]
    return v[np.array(faces)]


def genus(tris: np.ndarray) -> int:
    verts, inverse = np.unique(tris.reshape(-1, 3).round(5), axis=0, return_inverse=True)
    faces = inverse.reshape(-1, 3)
    edges = np.sort(np.concatenate([faces[:, [0, 1]], faces[:, [1, 2]], faces[:, [2, 0]]]), axis=1)
    edge_count = len(np.unique(edges, axis=0))
    euler = len(verts) - edge_count + len(faces)
    return int((2 - euler) // 2)


def _planes(tris: np.ndarray, axis: int):
    normal = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-12)
    mask = np.abs(normal[:, axis]) > 0.99
    return tris[mask], normal[mask, axis]


def decode_receivers(body: np.ndarray) -> dict:
    """Locate the heat-sink channel and the connector-sleeve gap from wall planes."""
    lo, hi = body.reshape(-1, 3).min(0), body.reshape(-1, 3).max(0)
    top = float(hi[2])
    walls, sign = _planes(body, 0)
    x_level = walls[:, :, 0].mean(1).round(3)
    # Inner walls rising from a floor below the top: candidate receiver side walls.
    recess = {}
    for level in np.unique(x_level):
        pts = walls[x_level == level].reshape(-1, 3)
        zmin, zmax = pts[:, 2].min(), pts[:, 2].max()
        if zmax >= top - 1e-6 and zmin > lo[2] + 5.0:
            recess[float(level)] = (round(float(pts[:, 1].min()), 3), round(float(pts[:, 1].max()), 3), round(float(zmin), 3), int(np.sign(sign[x_level == level].mean())))
    # Pair walls: +normal wall (left side of a pocket) with nearest -normal wall to its right.
    pockets = []
    lefts = sorted(k for k, v in recess.items() if v[3] > 0)
    rights = sorted(k for k, v in recess.items() if v[3] < 0)
    for left in lefts:
        right = min((r for r in rights if r > left
                     and min(recess[left][1], recess[r][1]) - max(recess[left][0], recess[r][0]) > 1.0
                     and np.isclose(recess[left][2], recess[r][2])), default=None)
        if right is None:
            continue
        y0 = max(recess[left][0], recess[right][0])
        y1 = min(recess[left][1], recess[right][1])
        pockets.append({
            "x_min": left, "x_max": right, "width": round(right - left, 3),
            "y_min": y0, "y_max": y1, "length": round(y1 - y0, 3),
            "floor_z": recess[left][2], "depth": round(top - recess[left][2], 3),
            "open_at_y_min": bool(np.isclose(y0, lo[1])), "open_at_y_max": bool(np.isclose(y1, hi[1])),
        })
    pockets.sort(key=lambda p: -p["width"])
    if len(pockets) < 2:
        raise RuntimeError(f"expected heat-sink channel and sleeve gap, found {pockets}")
    return {"heat_sink_channel": pockets[0], "connector_sleeve_gap": pockets[1], "top_z": top}


def build(v5_path: pathlib.Path, out: pathlib.Path) -> dict:
    digest = sha256(v5_path)
    if digest != V5_SHA256:
        raise SystemExit(f"PlatformV5.stl hash mismatch: {digest}")
    tris = load_stl(v5_path)
    labels = connected_face_components(tris)
    ids, counts = np.unique(labels, return_counts=True)
    body_id = ids[np.argmax(counts)]
    body = tris[labels == body_id]
    detached = [tris[labels == i] for i in ids if i != body_id]

    rx = decode_receivers(body)
    ch, gap = rx["heat_sink_channel"], rx["connector_sleeve_gap"]
    axis_x = (ch["x_min"] + ch["x_max"]) / 2

    # Reference envelopes (ASM placement): block centred in channel against the closed end wall.
    wb_lo = (axis_x - WATER_BLOCK_MM[0] / 2, ch["y_max"] - WATER_BLOCK_MM[1], ch["floor_z"])
    wb_hi = (axis_x + WATER_BLOCK_MM[0] / 2, ch["y_max"], ch["floor_z"] + WATER_BLOCK_MM[2])
    wb_cy = (wb_lo[1] + wb_hi[1]) / 2
    tec_lo = (axis_x - TEC_MM[0] / 2, wb_cy - TEC_MM[1] / 2, wb_hi[2])
    tec_hi = (axis_x + TEC_MM[0] / 2, wb_cy + TEC_MM[1] / 2, wb_hi[2] + TEC_MM[2])
    gx = (gap["x_min"] + gap["x_max"]) / 2
    sl_lo = (gx - SLEEVE_REDUCED_BODY_MM[0] / 2, gap["y_min"], gap["floor_z"])
    sl_hi = (gx + SLEEVE_REDUCED_BODY_MM[0] / 2, gap["y_min"] + SLEEVE_REDUCED_BODY_MM[1], gap["floor_z"] + SLEEVE_REDUCED_BODY_MM[2])
    # Inlet sleeve (UR 2026-11-20): capillary runs inlet sleeve -> between the two water-block nozzles ->
    # over block/TEC -> outlet sleeve. Sleeve sits between the nozzles, backed by the V5 nub (axial stop).
    nub_y_max = max((float(s.reshape(-1, 3)[:, 1].max()) for s in detached), default=ch["y_min"])
    in_lo = (gx - SLEEVE_REDUCED_BODY_MM[0] / 2, nub_y_max, ch["floor_z"])
    in_hi = (gx + SLEEVE_REDUCED_BODY_MM[0] / 2, nub_y_max + SLEEVE_REDUCED_BODY_MM[1], ch["floor_z"] + SLEEVE_REDUCED_BODY_MM[2])
    shells_in_inlet = [
        bool(np.isclose(s.reshape(-1, 3)[:, 1].max(), in_lo[1], atol=1e-3)
             and abs((s.reshape(-1, 3)[:, 0].min() + s.reshape(-1, 3)[:, 0].max()) / 2 - gx) < 0.5)
        for s in detached
    ]

    out.mkdir(parents=True, exist_ok=True)
    write_stl(out / "platform_standalone_from_v5.stl", body, "standalone platform from PlatformV5 body shell")
    for index, shell in enumerate(detached, 1):
        write_stl(out / f"v5_detached_shell_{index}_at_inlet_sleeve_position.stl", shell, "PlatformV5 detached shell")
    write_stl(out / "ref_water_block_40x80x12_ENVELOPE.stl", box_tris(wb_lo, wb_hi), "REFERENCE ONLY water block")
    write_stl(out / "ref_marlow_tr060_6_5_40_ENVELOPE.stl", box_tris(tec_lo, tec_hi), "REFERENCE ONLY Marlow TEC")
    write_stl(out / "ref_outlet_sleeve_reduced_insertion_body_ENVELOPE.stl", box_tris(sl_lo, sl_hi), "REFERENCE ONLY outlet sleeve")
    write_stl(out / "ref_inlet_sleeve_reduced_insertion_body_ENVELOPE.stl", box_tris(in_lo, in_hi), "REFERENCE ONLY inlet sleeve")

    body_pts = body.reshape(-1, 3)
    report = {
        "release_state": "PLANNING_ONLY",
        "source": {"file": "PlatformV5.stl", "sha256": digest, "evidence_class": "ED"},
        "platform_body": {
            "triangles": int(len(body)),
            "envelope_min_mm": body_pts.min(0).round(3).tolist(),
            "envelope_max_mm": body_pts.max(0).round(3).tolist(),
            "genus": genus(body),
            "optical_through_opening": genus(body) > 0,
            "geometry_modified": False,
            "optical_access": "from above (camera/objective and illumination); through-opening not required (UR 2026-11-20)",
        },
        "detached_shells_removed_from_platform": [
            {"triangles": int(len(s)), "min_mm": s.reshape(-1, 3).min(0).round(3).tolist(),
             "max_mm": s.reshape(-1, 3).max(0).round(3).tolist(),
             "role": "axial stop behind the inlet sleeve (on capillary axis); exported as separate part" if inside
             else "unidentified; exported as separate part"}
            for s, inside in zip(detached, shells_in_inlet)
        ],
        "decoded_receivers_mm": rx,
        "capillary_axis_in_v5_frame": {"direction": "Y", "x_mm": axis_x,
                                        "note": "Registry X axis = V5 Y axis; frame transform not yet datumed (M-013/C-007)."},
        "fit_checks_mm": {
            "water_block_width_clearance_total": round(ch["width"] - WATER_BLOCK_MM[0], 3),
            "water_block_length_fits_channel": ch["length"] >= WATER_BLOCK_MM[1],
            "water_block_protrusion_above_platform_top": round(wb_hi[2] - rx["top_z"], 3),
            "sleeve_reduced_width_clearance_total": round(gap["width"] - SLEEVE_REDUCED_BODY_MM[0], 3),
            "sleeve_full_width_clearance_total": round(gap["width"] - SLEEVE_FULL_BODY_MM[0], 3),
            "sleeve_length_clearance": round(gap["length"] - SLEEVE_REDUCED_BODY_MM[1], 3),
            "inlet_sleeve_width_clearance_in_channel_total": round(ch["width"] - SLEEVE_REDUCED_BODY_MM[0], 3),
            "inlet_sleeve_backed_by_detached_shell": all(shells_in_inlet),
            "inlet_sleeve_y_min_max": [round(in_lo[1], 3), round(in_hi[1], 3)],
            "inlet_sleeve_to_block_face_gap": round(wb_lo[1] - in_hi[1], 3),
            "capillary_path": "inlet sleeve -> between water-block nozzles -> over block/TEC -> outlet sleeve",
            "sleeve_inner_face_span": round(sl_lo[1] - in_hi[1], 3),
            "min_nozzle_center_spacing_to_straddle_inlet_sleeve": SLEEVE_REDUCED_BODY_MM[0] + WATER_BLOCK_NOZZLE_OD_MM,
            "min_nozzle_center_spacing_to_straddle_full_sleeve": SLEEVE_FULL_BODY_MM[0] + WATER_BLOCK_NOZZLE_OD_MM,
            "basis": "Informational only. PlatformV5 + connector sleeves are physically fit-tested by the owner "
                     "(UR 2026-11-20) and control over these mesh-derived numbers.",
            "photo_estimate_UR": {
                "nozzle_center_spacing": PHOTO_NOZZLE_CENTER_SPACING_MM,
                "clear_gap_between_barbs": PHOTO_NOZZLE_CENTER_SPACING_MM - WATER_BLOCK_NOZZLE_OD_MM,
                "nozzle_tip_y": round(wb_lo[1] - PHOTO_NOZZLE_PROTRUSION_MM, 3),
                "detached_shell_y_min_max": [round(float(s.reshape(-1, 3)[:, 1].min()), 3) for s in detached]
                + [round(float(s.reshape(-1, 3)[:, 1].max()), 3) for s in detached],
                "note": "Photo confirms block seated against the closed channel end, nozzles toward the open end, "
                        "V5 nub just beyond the nozzle tips on the capillary axis. Scaled +/-2 mm; measure for T-006.",
            },
        },
        "open_items": [
            "Sleeve/receiver fit is proven by owner physical test (UR); record an EM measurement row to close F-012. "
            "Mesh shows the 12.6 mm outlet gap seats the 12 mm REDUCED sleeve; the 14 mm FULL sleeve fits between the nozzles (>= 23.5 mm spacing needed, ~27.5 mm photo).",
            "Record nozzle spacing/protrusion as EM for T-006.",
            "Block seated at closed end per owner photo; TEC orientation and clamp/preload path are ASM pending T-006.",
        ],
    }
    (out / "standalone_platform_features.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    render(body, detached, [(wb_lo, wb_hi, "#3a7bd5", "water block (ref)"),
                            (tec_lo, tec_hi, "#d1495b", "Marlow TEC (ref)"),
                            (sl_lo, sl_hi, "#edae49", "outlet sleeve (ref)"),
                            (in_lo, in_hi, "#2a9d8f", "inlet sleeve (ref)")],
           out / "standalone_platform_assembly.png")
    return report


def render(body, detached, refs, path: pathlib.Path) -> None:
    fig = plt.figure(figsize=(14, 6.5), facecolor="white")
    for col, (title, show_refs) in enumerate((("Standalone platform part (V5 body only)", False),
                                              ("Assembly with separate reference parts", True))):
        ax = fig.add_subplot(1, 2, col + 1, projection="3d")
        # One collection so faces are depth-sorted together across parts.
        polys, colors = [body], [(0.72, 0.75, 0.78, 0.35 if show_refs else 1.0)] * len(body)
        if show_refs:
            for shell in detached:
                polys.append(shell); colors += ["#7d4e9e"] * len(shell)
            for lo, hi, color, _ in refs:
                polys.append(box_tris(lo, hi)); colors += [color] * 12
        ax.add_collection3d(Poly3DCollection(np.concatenate(polys), facecolors=colors, edgecolor="#4a525a", linewidths=0.05))
        pts = body.reshape(-1, 3)
        lo, hi = pts.min(0), pts.max(0)
        span = (hi - lo).max()
        mid = (lo + hi) / 2
        ax.set_xlim(mid[0] - span / 2, mid[0] + span / 2)
        ax.set_ylim(mid[1] - span / 2, mid[1] + span / 2)
        ax.set_zlim(0, span / 2)
        ax.set_box_aspect((1, 1, 0.5))
        ax.view_init(elev=32, azim=-55)
        ax.set_xlabel("X mm"); ax.set_ylabel("Y mm (capillary)"); ax.set_zlabel("Z mm")
        ax.set_title(title, fontsize=11)
    handles = [plt.Rectangle((0, 0), 1, 1, color=c) for *_, c, _ in refs] + [plt.Rectangle((0, 0), 1, 1, color="#7d4e9e")]
    fig.legend(handles, [n for *_, n in refs] + ["V5 detached shell (inlet position)"], loc="lower center", ncol=5, fontsize=9)
    fig.suptitle("PLANNING_ONLY - reference envelopes placed by assumption; not a fabrication release", fontsize=10, color="#a33")
    fig.savefig(path, dpi=160, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("platform_v5_stl", type=pathlib.Path)
    parser.add_argument("--out", type=pathlib.Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    report = build(args.platform_v5_stl, args.out)
    print(json.dumps({k: report[k] for k in ("platform_body", "fit_checks_mm")}, indent=2))


if __name__ == "__main__":
    main()
