"""Nonfunctional V0 full-stage fit-check substitutes for MACHINE-class parts.

Never reclassifies real components; NEVER exports BLOCKED/PURCHASE parts. Each
surrogate stays a demonstrator, with its native STEP/STL geometry, a separate
manifest, geometry checks and separate physical print plates. This is NOT a
machining, capillary-groove, pressure, heat-transfer or preload release.
"""
from __future__ import annotations

import json
import pathlib
import csv

import cadquery as cq

from . import v0_classification as C
from . import v0_1_mesh_checks as M
from . import v0_1_plate_layout as PL


def export_dummies(parts, out_dir, printer_profile=None):
    """Export individually classified, checked MACHINE-only V0 dummy geometries."""
    out = pathlib.Path(out_dir)
    stl_dir, step_dir = out / "stl", out / "step"
    stl_dir.mkdir(parents=True, exist_ok=True)
    step_dir.mkdir(parents=True, exist_ok=True)
    candidates = []
    rows = []
    checks = []
    volume, placeholder = PL.resolve_build_volume(printer_profile)
    for part in parts:
        if part.name == "capillary_dummy_rod":
            continue
        cls, why, final_stage, mock_ok, material = C.classify(part.name)
        if cls != C.MACHINE or not mock_ok:
            continue
        # Do not accidentally allow a blocked pressure part into the dummy set.
        if C.print_category(part.name) != C.REFERENCE_ONLY:
            raise RuntimeError(f"{part.name}: MACHINE dummy has wrong safety classification")
        name = f"{part.name}_FIT_DUMMY_NO_FUNCTION"
        stl = stl_dir / f"{name}.stl"
        step = step_dir / f"{name}.step"
        cq.exporters.export(part.wp, str(stl), tolerance=0.01, angularTolerance=0.1)
        cq.exporters.export(part.wp, str(step))
        result = M.check_part(stl, part, printer_volume=volume,
                              is_placeholder_volume=placeholder)
        checks.append(result)
        if result["pass"]:
            candidates.append(part)
        rows.append({"part": part.name, "file_stub": name,
                     "classification": cls, "original_design_role": final_stage,
                     "v0_role": "GEOMETRY-ONLY DUMMY: NO THERMAL FUNCTION, NO LOAD, NO PRESSURE",
                     "mesh_check_pass": bool(result["pass"]),
                     "material_suggestion": material, "source_note": why})
    with (out / "DUMMY_MANIFEST.csv").open("w", newline="", encoding="utf-8") as f:
        if rows:
            w = csv.DictWriter(f, fieldnames=list(rows[0]))
            w.writeheader()
            w.writerows(rows)
    layout = PL.build_layout(candidates, volume)
    plate_files = PL.export_plates(layout, out, "FIT_DUMMIES_NO_FUNCTION") if candidates else []
    report = {
        "n_candidate_machine_dummies": len(rows),
        "n_mesh_pass": len(candidates),
        "mesh_failing_names": [r["part_name"] for r in checks if not r["pass"]],
        "n_plates": len(plate_files), "plate_layout_pass": layout["pass"],
        "using_placeholder_printer_volume": placeholder,
        "printer_slicer_verified": False,
        "release_note": "GEOMETRY ONLY. Each part must pass actual printer slicing and dimensional checks. No functional use.",
        "plate_files": plate_files, "mesh_results": checks,
    }
    (out / "DUMMY_CHECKS.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    (out / "README.md").write_text(
        "# V0 geometry-only fit-check dummies\n\n"
        "These are MACHINE-class parts represented by deliberately **nonfunctional** printed "
        "envelopes. Their original classifications remain MACHINE in the engineering BOM. "
        "The dummy parts are not pressure containing, hot-side heat rejection, conductive copper, "
        "optical glass, capillary-grade grooves or TEC compression hardware. "
        "Do not insert them into any functional reactor.\n\n"
        "Only STLs with a passing mesh check are included on the separately labeled dummy plates. "
        "A passing mesh check does not certify any slicer or printer. "
        "Read DUMMY_CHECKS.json and DUMMY_MANIFEST.csv before selecting a file.\n",
        encoding="utf-8",
    )
    return report
