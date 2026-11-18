#!/usr/bin/env python3
"""Build the version-controlled MH-100 V0.2 Bambu Studio geometry handoff.

All originals are copied byte-for-byte from the committed V0.2 GitHub package.
The exported 3MFs are generic UNSLICED scenes, NOT Bambu printer projects or G-code.
No printer-specific PASS may be issued by this script.
"""
from __future__ import annotations

import csv
import hashlib
import json
import math
import pathlib
import shutil
import subprocess
import zipfile

import cadquery as cq
import numpy as np
import trimesh
from trimesh.exchange.threemf import export_3MF
from trimesh.transformations import rotation_matrix

ROOT = pathlib.Path(__file__).resolve().parents[1]
SOURCE = ROOT / "outputs" / "prototype_v0_2"
DEST = SOURCE / "BAMBU_HANDOFF"
ZIP = SOURCE / "MH100_V02_Bambu_Studio_Handoff.zip"
BED_PRESETS = {
    "180mm_bed_A1mini": (180, 180, 180),
    "256mm_bed_A1_P1_X1_class": (256, 256, 256),
}
EDGE_MM, PART_GAP_MM = 8.0, 5.0


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_csv(path, records, fieldnames=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        if not records:
            raise ValueError("No records for " + str(path))
        fieldnames = list(records[0])
    with path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(records)


def assert_mesh(path):
    m = trimesh.load_mesh(str(path), process=True)
    if not (m.is_watertight and m.is_winding_consistent and m.volume > 0
            and len(m.split()) == 1):
        raise RuntimeError("Invalid source mesh: " + str(path))
    return m


def flatten_for_print(mesh):
    m = mesh.copy()
    idx = int(np.argmin(m.bounding_box.extents))
    desc = "Z already smallest dimension"
    if idx == 0:
        m.apply_transform(rotation_matrix(math.pi / 2, (0, 1, 0)))
        desc = "rotate Y +90 degrees, X becomes Z"
    elif idx == 1:
        m.apply_transform(rotation_matrix(math.pi / 2, (1, 0, 0)))
        desc = "rotate X +90 degrees, Y becomes Z"
    m.apply_translation(-m.bounds[0])
    return m, desc


def layout_group(group, files, bed_name, bounds, output):
    width, depth, height = bounds
    candidates = []
    for p in files:
        mesh, orientation = flatten_for_print(assert_mesh(p))
        dx, dy, dz = (float(x) for x in mesh.bounding_box.extents)
        if dx > width - 2 * EDGE_MM or dy > depth - 2 * EDGE_MM or dz > height:
            raise RuntimeError(f"{p.name}: does not fit {bed_name} with edge exclusion")
        candidates.append((p, mesh, orientation, dx, dy, dz))
    candidates.sort(key=lambda item: (-item[3] * item[4], item[0].name))
    placed = []
    plate, x, y, row_height = 1, EDGE_MM, EDGE_MM, 0.0
    for p, mesh, orientation, dx, dy, dz in candidates:
        if x + dx > width - EDGE_MM + 1e-7:
            x, y, row_height = EDGE_MM, y + row_height + PART_GAP_MM, 0.0
        if y + dy > depth - EDGE_MM + 1e-7:
            plate, x, y, row_height = plate + 1, EDGE_MM, EDGE_MM, 0.0
        if x + dx > width - EDGE_MM + 1e-7 or y + dy > depth - EDGE_MM + 1e-7:
            raise AssertionError("Plate packing overflow")
        moved = mesh.copy()
        moved.apply_translation([x, y, 0.0])
        placed.append((plate, p, moved, orientation, x, y, dx, dy, dz))
        x += dx + PART_GAP_MM
        row_height = max(row_height, dy)

    for i, a in enumerate(placed):
        for b in placed[i + 1:]:
            if a[0] != b[0]:
                continue
            overlap_x = min(a[4] + a[6], b[4] + b[6]) - max(a[4], b[4])
            overlap_y = min(a[5] + a[7], b[5] + b[7]) - max(a[5], b[5])
            if overlap_x > 1e-6 and overlap_y > 1e-6:
                raise AssertionError("Overlapping footprints: " + a[1].name + "/" + b[1].name)

    output.mkdir(parents=True, exist_ok=True)
    manifest = []
    overview = []
    for item in placed:
        n, original, geom, orientation, px, py, dx, dy, dz = item
        manifest.append({
            "bed": bed_name, "group": group, "plate": n, "part": original.name,
            "x_mm": round(px, 3), "y_mm": round(py, 3),
            "footprint_x_mm": round(dx, 3), "footprint_y_mm": round(dy, 3),
            "height_mm": round(dz, 3), "orientation_heuristic": orientation,
            "real_slicer_verification": "NOT TESTED",
        })
    for plate_id in sorted({item[0] for item in placed}):
        items = [item for item in placed if item[0] == plate_id]
        scene = trimesh.Scene()
        for item in items:
            scene.add_geometry(item[2], geom_name=item[1].stem, node_name=item[1].stem)
        fname = f"PLATE_{plate_id:02d}_UNSLICED"
        p3mf = output / (fname + ".3mf")
        pstl = output / (fname + ".stl")
        p3mf.write_bytes(export_3MF(scene))
        merged = trimesh.util.concatenate([item[2] for item in items])
        pstl.write_bytes(merged.export(file_type="stl"))
        reopened = trimesh.load(p3mf, force="scene")
        if len(reopened.geometry) != len(items):
            raise AssertionError("3MF round-trip lost objects: " + str(p3mf))
        bbox = reopened.bounds
        if not (np.all(bbox[0] >= -0.001) and bbox[1][0] <= width - EDGE_MM + .02
                and bbox[1][1] <= depth - EDGE_MM + .02
                and bbox[1][2] <= height + .02):
            raise AssertionError("Invalid plate extent: " + str(p3mf))
        reopened_stl = trimesh.load_mesh(str(pstl), process=True)
        if len(reopened_stl.split()) != len(items):
            raise AssertionError("Merged STL lost separate bodies")
        sx, sy, sz = (float(v) for v in reopened_stl.bounding_box.extents)
        overview.append({
            "bed": bed_name, "group": group, "plate": plate_id,
            "n_parts": len(items), "x_mm": round(sx, 3),
            "y_mm": round(sy, 3), "z_mm": round(sz, 3),
            "stl": str(pstl.relative_to(DEST)),
            "3mf": str(p3mf.relative_to(DEST)),
            "bambu_studio_sliced": "NOT TESTED",
        })
    write_csv(output / "PRINT_PLATE_LAYOUT.csv", manifest)
    return overview


def export_calibration_coupon(folder):
    folder.mkdir(parents=True, exist_ok=True)
    block = cq.Workplane("XY").box(80, 32, 4, centered=(True, True, False))
    for x, d in zip((-28, -14, 0, 14, 28), (1.6, 2.0, 2.4, 3.0, 4.0)):
        block = block.cut(cq.Workplane("XY").center(x, -7).circle(d / 2).extrude(4.2))
    for x, w in zip((-20, 0, 20), (0.8, 1.2, 1.6)):
        block = block.cut(cq.Workplane("XY").center(x, 7).rect(w, 8).extrude(4.2))
    cq.exporters.export(block, str(folder / "MH100_FDM_Fit_Coupon.stl"),
                        tolerance=.01, angularTolerance=.1)
    cq.exporters.export(block, str(folder / "MH100_FDM_Fit_Coupon.step"))
    (folder / "README.md").write_text(
        "NONFUNCTIONAL 80 x 32 x 4 mm test coupon. Five circular through holes: "
        "1.6, 2.0, 2.4, 3.0, 4.0 mm. Three slots: 0.8, 1.2, 1.6 mm. "
        "Measure actual dimensions using the selected printer/nozzle/material. "
        "Does not validate a 0.363 mm capillary groove.\n", encoding="utf-8")


def main():
    manifest = json.loads((SOURCE / "MANIFEST_V0.2.json").read_text())
    for relative_path, expected in manifest["files_sha256"].items():
        actual = sha256(SOURCE / relative_path)
        if actual != expected:
            raise AssertionError("Source manifest SHA mismatch: " + relative_path)
    if DEST.exists():
        shutil.rmtree(DEST)
    DEST.mkdir(parents=True)
    for folder in ("UNIVERSAL_STL", "STEP_REFERENCE",
                   "FIT_CHECK_DUMMIES", "ASSEMBLY_INSTRUCTIONS"):
        shutil.copytree(SOURCE / folder, DEST / folder)
    for name in ("MANIFEST_V0.2.json", "V0_mechanical_print_PASS_FAIL.json",
                 "V1_functional_fabrication_PASS_FAIL.json",
                 "per_part_mesh_and_dimension_report.json",
                 "cross_slicer_compatibility_matrix.csv",
                 "cross_slicer_compatibility_matrix.md"):
        shutil.copy2(SOURCE / name, DEST / name)

    main_files = sorted((DEST / "UNIVERSAL_STL").glob("*.stl"))
    dummies = sorted((DEST / "FIT_CHECK_DUMMIES" / "stl").glob("*.stl"))
    if len(main_files) != 16 or len(dummies) != 12:
        raise RuntimeError("Unexpected STL count: expected 16 universal and 12 dummies")
    dimensions = []
    for kind, files in (("UNIVERSAL_STL", main_files), ("NONFUNCTIONAL_DUMMIES", dummies)):
        for f in files:
            m = assert_mesh(f)
            sx, sy, sz = (float(x) for x in m.bounding_box.extents)
            dimensions.append({
                "group": kind, "part": f.name,
                "x_mm": round(sx, 3), "y_mm": round(sy, 3), "z_mm": round(sz, 3),
                "source_sha256": sha256(f), "mesh_valid": True,
            })
    write_csv(DEST / "PART_DIMENSIONS_AND_HASHES.csv", dimensions)
    export_calibration_coupon(DEST / "CALIBRATION_COUPON")
    plates = []
    for bed_name, bounds in BED_PRESETS.items():
        for group, files in (("MAIN_COMPONENTS", main_files),
                             ("NONFUNCTIONAL_DUMMIES", dummies)):
            target = DEST / "UNSLICED_BED_LAYOUTS" / bed_name / group
            plates += layout_group(group, files, bed_name, bounds, target)
    if len(plates) != 7:
        raise RuntimeError(f"Expected 7 unsliced plates; got {len(plates)}")
    write_csv(DEST / "PLATE_OVERVIEW.csv", plates)
    inspection = [{
        "bed": p["bed"], "group": p["group"], "plate": p["plate"],
        "bambu_model": "", "nozzle_mm": "", "filament": "", "bambu_studio_version": "",
        "import": "NOT TESTED", "dimensions": "NOT TESTED",
        "layer_preview": "NOT TESTED", "supports_brim": "NOT TESTED",
        "small_walls": "NOT TESTED", "unintentional_fusion": "NOT TESTED",
        "reviewer": "", "date": "", "result": "PENDING", "notes": "",
    } for p in plates]
    write_csv(DEST / "BAMBU_SLICER_INSPECTION_LOG.csv", inspection)

    head = subprocess.check_output(["git", "rev-parse", "HEAD"], cwd=ROOT, text=True).strip()
    (DEST / "README_START_HERE.md").write_text(
        "# MH-100 V0.2 GitHub Bambu Studio preparation\n\n"
        "Source: review/tubing-humidity-reconcile. Built against source commit " + head + ".\n"
        "Original geometry is copied byte-for-byte from outputs/prototype_v0_2. "
        "All 58 original source hashes are verified before packing.\n\n"
        "This is a GEOMETRY-ONLY, NONPRESSURIZED FIT-CHECK. The generic 3MF files "
        "are UNSLICED scenes, not proprietary Bambu projects, filament profiles or G-code. "
        "Choose your actual Bambu printer model before slicing. "
        "The 180-mm group is intended for nominal A1 mini beds, the 256-mm group for "
        "nominal A1/P1/X1 beds. Physical printability depends on actual printable "
        "zones, nozzle, material, supports and slicer preview.\n\n"
        "Start with CALIBRATION_COUPON, then import one 3MF OR STL plate at a time. "
        "Confirm millimeter scale, all contours, separate objects, nozzle-specific "
        "thin features, supports, brims and the layer-by-layer preview in Bambu Studio. "
        "Record results in BAMBU_SLICER_INSPECTION_LOG.csv. All remain NOT TESTED until "
        "an actual inspection is recorded. No G-code is provided.\n\n"
        "Never pressure-test, flow methane, power TECs, apply clamp preload or "
        "use printed dummies as functional parts. The V0 retaining frame is "
        "NONRETENTIVE and cannot secure the real optical glass. "
        "The sub-0.5 mm silica capillary groove cannot be validated by an "
        "ordinary 0.4 mm FDM nozzle.\n\n"
        "The V0 printer-specific release remains FAIL until real slicing is confirmed; "
        "V1 functional qualification remains FAIL regardless of print quality.\n",
        encoding="utf-8",
    )
    digest = {
        "source_commit_at_generation": head,
        "source_manifest_generation_commit": manifest.get("git_commit_at_generation"),
        "source_manifest_file_count": len(manifest["files_sha256"]),
        "universal_stl_count": len(main_files),
        "nonfunctional_dummy_stl_count": len(dummies),
        "unsliced_plate_count": len(plates),
        "real_bambu_slicer_checked": False,
        "real_bambu_printer_profile_checked": False,
        "sha256_by_relative_path": {},
    }
    for p in sorted(DEST.rglob("*")):
        if p.is_file():
            digest["sha256_by_relative_path"][str(p.relative_to(DEST))] = sha256(p)
    (DEST / "HANDOFF_MANIFEST.json").write_text(json.dumps(digest, indent=2), encoding="utf-8")
    if ZIP.exists():
        ZIP.unlink()
    with zipfile.ZipFile(ZIP, "w", zipfile.ZIP_DEFLATED, compresslevel=8) as outzip:
        for p in sorted(DEST.rglob("*")):
            if p.is_file():
                outzip.write(p, arcname=str(p.relative_to(DEST)))
    with zipfile.ZipFile(ZIP) as z:
        if z.testzip() is not None:
            raise RuntimeError("Handoff ZIP CRC failure")
    print(f"PASS: 16 main meshes, 12 dummy meshes, {len(plates)} generic unsliced plates")
    print("PENDING: real Bambu Studio slicing and physical fit; no print approval claimed")
    print("Output:", DEST, "ZIP:", ZIP, "bytes:", ZIP.stat().st_size)


if __name__ == "__main__":
    main()
