"""V0.2 item 1 (owner instruction, 2026-11-17): a REAL print-plate arrangement.

Before this module, the only "combined print plate" this repo produced was
`v0_print.export_v0()`'s `MH100_V0_print_plate_<tag>.stl` -- a `cq.Compound.makeCompound()` of every
PRINT_ONLY part taken AT ITS ASSEMBLY POSITION. That is not a print-plate arrangement at all: every part
sits where it sits in the assembled reactor, so parts massively overlap one another in the combined mesh.
It was never something a slicer could use -- "combined, SLICEABLE print plate" in that module's own
docstring overclaimed what the file actually was. That file is left in place (tests exist against it,
and Part A's manifest cites it as a full-assembly reference mesh), but it must never be read as an
arrangement, and this module is the real one.

What this module actually does, literally following the owner's own four clauses:

  1. "lays individual printable parts onto Z=0" -- `_reorient_for_printing()` + `_place()` rotate each
     part so its SMALLEST bounding-box extent becomes the new Z (vertical) axis -- a reasonable,
     bbox-only default for a thin/flat mockup part (minimizes print height) -- then translate it so its
     rotated bbox-min corner lands exactly at (x, y, 0). This is a real geometric transform of the actual
     OCC solid, not just an English recommendation (contrast `v0_report._orientation_and_supports()`,
     which only ever produced descriptive text, never touched the geometry).
  2. "selects appropriate orientations" -- same step; explicitly NOT slicer-grade (bbox-only, says
     nothing about internal overhangs, bridging, or non-convex cross-sections -- "verify in slicer",
     the owner's own item 6 instruction, still fully applies on top of this).
  3. "separates them without overlap" -- `pack_footprints()` is a deterministic shelf/row packer
     (largest-footprint-first, NOT a general nesting/bin-packing solver) that enforces a real
     `PART_MARGIN_MM` gap between every pair of footprints it places; `build_layout()` then VERIFIES this
     with an exact OCC boolean intersection check on the actual transformed solids (0.0 mm^3 required,
     same check pattern as `v0_1_release._interference_check()`) -- not a bbox approximation, so a defeat
     by two non-convex parts whose bboxes clear but whose real shapes touch would still be caught.
  4. "respects the actual printer's build volume and support clearances" -- the build volume is the
     SAME source as item 6's `printer_specific_validation` gate: the owner's real, complete
     `v0_1_mesh_checks.PrinterProfile.build_volume_mm` when one has been supplied, or the same
     clearly-labeled `PRINTER_VOLUME_MM` placeholder otherwise -- this module never invents a third
     value. `BED_EDGE_MARGIN_MM` keeps every part away from the bed edge (brim/skirt/clip clearance);
     parts that do not fit one plate spill onto additional plates rather than ever overlapping or
     exceeding the bed.

What this module does NOT do, and is not claimed to do: "Validate the arrangement in a real slicer" (the
owner's own instruction) is an action only the owner can take, with their real slicer, on the real files
this module exports. That confirmation is exactly `PrinterProfile.slicer_preview_confirmed` /
`slicer_preview_reference` from item 6 -- applied, from this point on, to THESE genuinely-arranged plate
files, not to the old non-arranged `MH100_V0_print_plate_<tag>.stl` compound.
"""
from __future__ import annotations

import pathlib

import cadquery as cq

from . import v0_1_mesh_checks as M
from .common import Part

PART_MARGIN_MM = 5.0       # minimum real gap enforced between two parts' footprints on the same plate
BED_EDGE_MARGIN_MM = 10.0  # minimum gap between any part and the usable bed edge


def resolve_build_volume(printer_profile) -> tuple:
    """(build_volume_mm, is_placeholder) -- the SAME resolution v0_1_mesh_checks.check_print_only_parts()
    uses for item 6's build_plate_fit sub-check: the owner's real, complete PrinterProfile when supplied,
    else the clearly-labeled PRINTER_VOLUME_MM placeholder. Single source of truth so the plate-layout
    gate and the per-part build_plate_fit check can never silently disagree about which volume is real."""
    use_real = bool(printer_profile) and not M.printer_profile_issues(printer_profile)
    return (tuple(printer_profile.build_volume_mm) if use_real else M.PRINTER_VOLUME_MM), (not use_real)


def _reorient_for_printing(part: Part):
    """Rotate `part.wp` so its SMALLEST bbox extent becomes the new Z axis. Returns (rotated_wp, note).
    The rotated shape is left at whatever position the rotation itself produces -- callers translate it
    to its assigned plate position afterward via `_place()`. BBOX-only heuristic; see module docstring."""
    x0, x1, y0, y1, z0, z1 = part.bbox()
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    dims = {"X": dx, "Y": dy, "Z": dz}
    smallest = min(dims, key=dims.get)
    if smallest == "Z":
        return part.wp, "as-modelled (Z already the thinnest axis)"
    if smallest == "X":
        return part.wp.rotate((0, 0, 0), (0, 1, 0), 90), "rotated 90deg about Y (X-extent -> Z)"
    return part.wp.rotate((0, 0, 0), (1, 0, 0), 90), "rotated 90deg about X (Y-extent -> Z)"


def _footprint(wp) -> tuple:
    """(dx, dy, dz) of a (possibly already-reoriented) Workplane's current bounding box."""
    b = wp.val().BoundingBox()
    return b.xmax - b.xmin, b.ymax - b.ymin, b.zmax - b.zmin


def _place(wp, target_x: float, target_y: float):
    """Translate `wp` so its bbox-min corner lands exactly at (target_x, target_y, 0)."""
    b = wp.val().BoundingBox()
    return wp.translate((target_x - b.xmin, target_y - b.ymin, -b.zmin))


def pack_footprints(items: list, bed_w: float, bed_h: float, part_margin: float = PART_MARGIN_MM) -> list:
    """items: [(key, w, h), ...] in the USABLE bed area (bed_w x bed_h -- caller has already subtracted
    any edge margin). Returns [[(key, x, y), ...], ...], one inner list per plate, in that same
    (0, 0)-origin usable-area coordinate frame. Deterministic shelf/row packer, largest-footprint-first:
    simple and repeatable, NOT a general bin-packing/nesting solver. Raises ValueError (rather than
    silently truncating or overlapping) for any single footprint too large for the bed even alone;
    otherwise spills onto a new plate rather than ever overlapping parts or exceeding the bed."""
    for key, w, h in items:
        if w > bed_w or h > bed_h:
            raise ValueError(f"{key}: footprint {w:.1f}x{h:.1f}mm does not fit the usable bed area "
                              f"{bed_w:.1f}x{bed_h:.1f}mm even alone -- this part needs a larger bed/"
                              f"printer, or must be split; out of scope for this packer to resolve itself.")
    plates: list = []
    plate_idx = -1
    cur_x = cur_y = cur_shelf_h = 0.0
    for key, w, h in sorted(items, key=lambda t: -(t[1] * t[2])):
        if plate_idx == -1:
            plate_idx = 0
            plates.append([])
            cur_x = cur_y = cur_shelf_h = 0.0
        elif cur_x + w > bed_w:
            new_y = cur_y + cur_shelf_h + (part_margin if cur_shelf_h > 0 else 0.0)
            if new_y + h > bed_h:
                plate_idx += 1
                plates.append([])
                cur_x = cur_y = cur_shelf_h = 0.0
            else:
                cur_y, cur_shelf_h, cur_x = new_y, 0.0, 0.0
        plates[plate_idx].append((key, cur_x, cur_y))
        cur_x += w + part_margin
        cur_shelf_h = max(cur_shelf_h, h)
    return plates


def build_layout(parts: list, build_volume_mm: tuple, part_margin: float = PART_MARGIN_MM,
                  bed_edge_margin: float = BED_EDGE_MARGIN_MM) -> dict:
    """The full, genuine print-plate layout for `parts` (expected: every PRINT_ONLY part of one config).
    Returns a dict with: per-part orientation/footprint/plate/position, per-plate part lists, any
    part too tall for the build volume even after reorientation, the exact OCC interference check for
    every pair of parts sharing a plate, and an overall `pass`. `_plate_solids` (the actual transformed
    OCC Workplanes, keyed by plate index) is not JSON-serialisable -- strip it before writing a report,
    and use `export_plates()` to turn it into real STEP/STL files."""
    bed_w = build_volume_mm[0] - 2 * bed_edge_margin
    bed_h = build_volume_mm[1] - 2 * bed_edge_margin
    build_z = build_volume_mm[2]

    reoriented = {}
    items = []
    too_tall = []
    for part in parts:
        rwp, note = _reorient_for_printing(part)
        dx, dy, dz = _footprint(rwp)
        reoriented[part.name] = (rwp, note, dx, dy, dz)
        items.append((part.name, dx, dy))
        if dz > build_z:
            too_tall.append({"part_name": part.name, "height_after_reorientation_mm": round(dz, 3),
                              "build_volume_z_mm": build_z})

    plate_rows = pack_footprints(items, bed_w, bed_h, part_margin)

    placements = {}
    plate_parts: dict = {i: [] for i in range(len(plate_rows))}
    plate_solids: dict = {i: [] for i in range(len(plate_rows))}
    for plate_idx, row in enumerate(plate_rows):
        for key, x, y in row:
            rwp, note, dx, dy, dz = reoriented[key]
            placed_wp = _place(rwp, x + bed_edge_margin, y + bed_edge_margin)
            placements[key] = {"plate_index": plate_idx, "x_mm": round(x + bed_edge_margin, 3),
                                "y_mm": round(y + bed_edge_margin, 3), "orientation": note,
                                "footprint_mm": [round(dx, 3), round(dy, 3)], "height_mm": round(dz, 3)}
            plate_parts[plate_idx].append(key)
            plate_solids[plate_idx].append((key, placed_wp))

    # Exact OCC boolean intersection check -- same pattern as v0_1_release._interference_check(): a
    # bbox-clear pair can still genuinely touch if either part is non-convex, so this checks the real
    # transformed solids, not their boxes.
    interference = []
    for plate_idx, solids in plate_solids.items():
        for i in range(len(solids)):
            for j in range(i + 1, len(solids)):
                name_a, wp_a = solids[i]
                name_b, wp_b = solids[j]
                inter = wp_a.intersect(wp_b)
                vol = inter.val().Volume() if inter.vals() else 0.0
                interference.append({"plate_index": plate_idx, "pair": f"{name_a} vs {name_b}",
                                      "intersection_volume_mm3": vol, "pass": vol < 1e-6})

    return {
        "build_volume_mm": list(build_volume_mm), "bed_edge_margin_mm": bed_edge_margin, "part_margin_mm": part_margin,
        "n_plates": len(plate_rows),
        "placements": placements,
        "plate_parts": plate_parts,
        "too_tall": too_tall,
        "interference": interference,
        "n_overlap_fails": sum(1 for c in interference if not c["pass"]),
        "pass": (len(too_tall) == 0) and all(c["pass"] for c in interference),
        "_plate_solids": plate_solids,
    }


def export_plates(layout: dict, out_dir, tag: str) -> list:
    """Write every plate in `layout['_plate_solids']` as its own STEP+STL under
    `<out_dir>/print_plates/plate_NN_<tag>.{step,stl}` -- the GENUINE arranged print-plate files (V0.2
    item 1). Returns [{"plate_index", "stl", "step", "part_names"}, ...]. Same export tolerances as
    v0_print.export_v0()'s own combined-mesh exports (0.02 mm / 0.15 deg) for consistency."""
    out_dir = pathlib.Path(out_dir) / "print_plates"
    out_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for plate_idx, solids in layout["_plate_solids"].items():
        compound = cq.Compound.makeCompound([wp.val() for _, wp in solids])
        stl_path = out_dir / f"plate_{plate_idx + 1:02d}_{tag}.stl"
        step_path = out_dir / f"plate_{plate_idx + 1:02d}_{tag}.step"
        cq.exporters.export(cq.Workplane("XY").add(compound), str(stl_path), tolerance=0.02, angularTolerance=0.15)
        cq.exporters.export(cq.Workplane("XY").add(compound), str(step_path))
        written.append({"plate_index": plate_idx, "stl": str(stl_path), "step": str(step_path),
                         "part_names": [name for name, _ in solids]})
    return written
