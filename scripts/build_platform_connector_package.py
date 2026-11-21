"""Print package for the SI-001 platform and its connector sleeves.

Inputs: the owner-supplied PlatformV5.stl and both connector-sleeve STLs (hash-checked).
Outputs (outputs/platform_connector_package/):
    platform_v5_si001_PRINT.stl / .step        full platform (V5 + inserts + floor pocket + fused nub)
    platform_insert_reinforcement_modifier.stl slicer modifier (100 % infill, 6 walls)
    coupon_*.stl                               fast fit coupons cut from the same solid
    ConnectorSleve*.stl                        tested sleeves, copied unchanged
    platform_drawing.png                       top view + sections with dimensions
    package_manifest.json                      hashes, bboxes, mesh checks
    PRINT_AND_FIT_GUIDE.md                     print settings and fit checklist

Usage: .venv-cad/Scripts/python.exe scripts/build_platform_connector_package.py <folder with the owner STLs>
Status: PLANNING_ONLY (fit coupons first; no fabrication approval).
"""
from __future__ import annotations

import argparse
import hashlib
import json
import pathlib
import shutil
import sys

import cadquery as cq
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
import build_kimble_stack_revb as B  # noqa: E402

K, P, N = B.K, B.P, B.N
OUT = ROOT / "outputs" / "platform_connector_package"
SLEEVES = {
    "ConnectorSleveForThickerCapillaryREDUCED.stl": "CE6CBBC39D4FD1EE012101C3B467790A20F5C9991AAA394F32070DB14BDF688F",
    "ConnectorSleveForThickerCapillary.stl": "7B57FD8292038A53F14BD9FA3378DB7120004292B64F7B974882755EE7E9738F",
}
COUPONS = {
    # name: (x0, x1, y0, y1)  - full height; each checks one interface family
    "coupon_A_insert_rail": (-30.0, -11.25, -27.0, -11.0),
    "coupon_B_outlet_end": (-13.0, 31.0, 30.0, 58.0),
    "coupon_C_inlet_end": (-13.0, 31.0, -77.0, -36.0),
}


def sha(path: pathlib.Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest().upper()


def dims_drawing(plat: cq.Workplane, path: pathlib.Path) -> None:
    fig, axes = plt.subplots(1, 3, figsize=(20, 8), gridspec_kw={"width_ratios": [1.0, 1.25, 0.95]})
    # top view: section just below the rail top shows holes, channel, pocket outline via a second section
    ax = axes[0]
    for z, col, lab in ((15.0, "#9fd68c", "z = 15.0 (rails, insert holes)"), (10.0, "#5f9e4f", "z = 10.0 (pocket floor region)")):
        for uv, hole in B.section_polys(plat, "XY", z):
            pts = np.array(uv)
            ax.fill(pts[:, 0], pts[:, 1], color="white" if hole else col, alpha=0.9 if hole else 0.55, ec="k", lw=0.4)
        ax.plot([], [], color=col, lw=6, label=lab)
    for x in P.insert_xs:
        for y in P.insert_ys:
            ax.annotate(f"M3 insert\n({x:g}, {y:g})", (x, y), (x + (-14 if x < 9 else 3), y + 5), fontsize=6.5,
                        arrowprops=dict(arrowstyle="-", lw=0.4))
    ax.axvline(P.axis_x, ls="-.", lw=0.6, color="r"); ax.text(P.axis_x + 0.5, 52, "capillary axis X 9.0", color="r", fontsize=7)
    ax.set_aspect("equal"); ax.set_xlim(-45, 63); ax.set_ylim(-80, 60); ax.grid(alpha=0.2); ax.legend(fontsize=7, loc="lower right")
    ax.set_title("Top view (V5 frame, mm)"); ax.set_xlabel("X"); ax.set_ylabel("Y")
    # sections
    for ax, plane, at, title, lim in ((axes[1], "YZ", P.axis_x, "Section X = 9.0 (along capillary)", (-80, 62)),
                                      (axes[2], "XZ", -2.0, "Section Y = -2.0 (across channel)", (-45, 63))):
        for uv, hole in B.section_polys(plat, plane, at):
            xy = np.array(uv)
            ax.fill(xy[:, 0], xy[:, 1], color="white" if hole else "#9fd68c", ec="k", lw=0.5)
        ax.set_aspect("equal"); ax.set_xlim(*lim); ax.set_ylim(-2, 22); ax.grid(alpha=0.25); ax.set_title(title)
    a = axes[1]
    for y0, y1, z, txt in ((-42.5, 38.0, 9.0, "pocket floor z 9.0 (was 11.0), Y -42.5..38.0"),
                          (-77.0, -42.5, 11.0, "inlet floor z 11.0 (unchanged)"), (38.0, 58.0, 11.0, "outlet gap floor z 11.0")):
        a.annotate("", (y0, z - 0.8), (y1, z - 0.8), arrowprops=dict(arrowstyle="<->", lw=0.6))
        a.text((y0 + y1) / 2, z - 2.4, txt, ha="center", fontsize=6.5)
    a.text(-66.5, 20.0, "nub (inlet-sleeve stop)\nY -70.5..-62.5, z 11..19", fontsize=6.5, ha="center")
    a = axes[2]
    a.annotate("", (-11.25, 7.0), (29.25, 7.0), arrowprops=dict(arrowstyle="<->", lw=0.6)); a.text(9, 5.4, "channel 40.5 (block 40.0)", ha="center", fontsize=7)
    a.annotate("", (-30, 17.5), (-11.25, 17.5), arrowprops=dict(arrowstyle="<->", lw=0.6)); a.text(-20.6, 18.3, "rail 18.75", ha="center", fontsize=7)
    a.text(-20.6, 21.0, "insert hole dia 4.0 x 7.0 deep at rail centre", ha="center", fontsize=6.5)
    a.annotate("", (34, 9.0), (34, 15.5), arrowprops=dict(arrowstyle="<->", lw=0.6)); a.text(35, 12, "6.5", fontsize=7)
    fig.suptitle("SI-001 platform + connector interfaces - PLANNING_ONLY (print coupons first)", color="#a33")
    fig.savefig(path, dpi=140, bbox_inches="tight")
    plt.close(fig)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("owner_dir", type=pathlib.Path)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    body, detached = B.v5_solids(args.owner_dir / "PlatformV5.stl")
    plat, modifier = B.platform_modified(body)
    for d in detached:
        plat = plat.union(cq.Workplane("XY").add(d))
    cq.exporters.export(plat, str(OUT / "platform_v5_si001_PRINT.step"))
    cq.exporters.export(plat, str(OUT / "platform_v5_si001_PRINT.stl"), tolerance=0.01, angularTolerance=0.1)
    cq.exporters.export(modifier, str(OUT / "platform_insert_reinforcement_modifier.stl"))

    manifest = {"release_state": "PLANNING_ONLY", "source_v5_sha256": B.V5_SHA256, "parts": {}}
    for name, (x0, x1, y0, y1) in COUPONS.items():
        cut = plat.intersect(B.box(x0, x1, y0, y1, -1, 30))
        cq.exporters.export(cut, str(OUT / f"{name}.stl"), tolerance=0.01, angularTolerance=0.1)
    for fname, digest in SLEEVES.items():
        src = args.owner_dir / fname
        if sha(src) != digest:
            raise SystemExit(f"{fname} hash mismatch")
        shutil.copyfile(src, OUT / fname)

    for stl in sorted(OUT.glob("*.stl")):
        if "modifier" in stl.name:
            continue
        c = B.mesh_checks(stl, 1.2)
        manifest["parts"][stl.name] = {"sha256": sha(stl), "bbox_mm": c["bbox_mm"], "watertight_manifold": c["watertight_manifold"],
                                       "fits_placeholder_volume": c["fits_placeholder_volume"]}
    manifest["interfaces_mm"] = {
        "channel": {"x": K.INPUTS["channel_x"][0], "width": 40.5, "floor_z_pocket": N["pocket_floor"], "pocket_y": P.pocket_y},
        "nozzle_reliefs": {"y": P.nozzle_relief_y, "x": [[-11.25, 2.7], [15.3, 29.25]], "floor_z": N["pocket_floor"]},
        "inlet_sleeve_seat": {"x": [3.0, 15.0], "y": [-62.5, -42.5], "floor_z": 11.0, "stop": "nub Y -70.5..-62.5"},
        "outlet_sleeve_gap": {"x": K.INPUTS["outlet_gap_x"][0], "y": [38.0, 58.0], "floor_z": 11.0, "width": 12.6},
        "sleeve_bore": {"d": 2.2, "center_z_installed": 28.0, "capillary_bottom_z": 26.9},
        "inserts_SI001": {"xs": P.insert_xs, "ys": P.insert_ys, "hole_d": P.insert_hole_d, "hole_depth": P.insert_hole_depth},
        "water_block_seat_with_shim": {"floor_z": N["pocket_floor"], "nominal_shim": N["shim"], "block_top_z": N["block_top"]},
    }
    (OUT / "package_manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    dims_drawing(plat, OUT / "platform_drawing.png")
    print(json.dumps({k: (v["bbox_mm"], v["watertight_manifold"]) for k, v in manifest["parts"].items()}, indent=1))


if __name__ == "__main__":
    main()
