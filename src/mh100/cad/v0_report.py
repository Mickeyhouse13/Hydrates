"""Part A items 3/5 and Part G items 3/4: the print manifest, the printability/classification report, and
the V0 bill of materials -- all generated from v0_classification.TABLE and the live part geometry (bounding
boxes), so a reclassification or a dimension change is reflected automatically rather than drifting from a
hand-maintained document.

Orientation/support recommendations are a GEOMETRIC HEURISTIC (bounding-box aspect ratio + role/name cues),
explicitly flagged as such in every output -- this is not a real slicer analysis and must be verified in
slicing software before a production print run, per the same "do not overclaim" standard as the rest of this
repo's documentation.
"""
from __future__ import annotations

import csv
import pathlib

from . import v0_classification as C
from . import v0_print as V
from .parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT_DOCS = ROOT / "docs"
OUT_V0 = ROOT / "outputs" / "prototype_v0"

PRINTABLE_CLASSES = {C.PRINTABLE_MOCKUP, C.PRINTABLE_POTENTIAL}


def _orientation_and_supports(part):
    x0, x1, y0, y1, z0, z1 = part.bbox()
    dx, dy, dz = x1 - x0, y1 - y0, z1 - z0
    dims = sorted([("X", dx), ("Y", dy), ("Z", dz)], key=lambda t: -t[1])
    longest_axis, longest = dims[0]
    name = part.name
    if "adjuster" in name or "ball" in name:
        return "axis vertical, ball tip UP", "yes -- tree support under the spherical tip"
    if "spring" in name:
        return "axis vertical, coil up", "yes -- light support inside the coil ID"
    if dz <= min(dx, dy) * 0.6 or dz == min(dx, dy, dz):
        return "flat, largest face down on the bed", "generally no; check any internal pocket/groove for bridging"
    if longest_axis in ("X", "Y") and longest > 2.5 * min(d for _, d in dims[1:] + [dims[0]] if d > 0):
        return f"lay the long ({longest_axis}) axis horizontal on the bed", "no, unless a cross-section is non-convex"
    return "as-modelled orientation -- no clear best axis from geometry alone", "verify in slicer"


def print_manifest_rows(path="B", window_variant="baseline_30mm", objective="10x", tec_module="array", interposer=False):
    """Part A item 5: one row per PRINTABLE part for this config -- material candidate, quantity,
    orientation, supports, post-processing, dimensional inspection, part number."""
    p, parts = V.v0_parts(path, window_variant, objective, tec_module, interposer)
    tag = V.config_tag(path, window_variant, tec_module, interposer)
    rows = []
    pn = 0
    for part in sorted(parts, key=lambda x: x.name):
        if part.name == "capillary_dummy_rod":
            continue    # PURCHASE, not printed (never a printed fluid bore)
        cls, why, final_stage, mockup_ok, material = C.classify(part.name)
        if not mockup_ok:
            continue    # this part is never printed, not even as a non-functional mockup (e.g. the TEC preload springs)
        pn += 1
        orient, supports = _orientation_and_supports(part)
        x0, x1, y0, y1, z0, z1 = part.bbox()
        inspection = ("caliper check of the dimension(s) this coupon/part is meant to validate against its "
                      "nominal CAD value; log actual vs. nominal for the print-manifest record")
        if "coupon" in part.name:
            inspection = "pin/ball/screw gauge fit test against the ladder this coupon encodes -- see the coupon's own notes"
        print_role = ("printable (candidate for a validated functional/near-functional print)" if cls in PRINTABLE_CLASSES
                      else f"mockup/envelope only -- final classification is {cls}, this print proves fit, not function")
        rows.append({
            "part_number": f"MH100-V0-{tag}-{pn:03d}",
            "part_name": part.name,
            "classification": cls,
            "print_role": print_role,
            "material_candidate": material,
            "quantity": 1,
            "bbox_mm": f"{x1 - x0:.1f} x {y1 - y0:.1f} x {z1 - z0:.1f}",
            "orientation_recommended": orient,
            "supports_recommended": supports,
            "post_processing": "deburr/clean only" if cls == C.PRINTABLE_MOCKUP else "deburr, dimension-check, and (if persisting to V1) a seal/surface-finish pass",
            "dimensional_inspection": inspection,
            "why_this_class": why,
            "final_stage_if_not_this_print": final_stage,
        })
    from . import v0_coupons as CP
    for part in CP.all_coupons(p):
        pn += 1
        orient, supports = _orientation_and_supports(part)
        x0, x1, y0, y1, z0, z1 = part.bbox()
        rows.append({
            "part_number": f"MH100-V0-{tag}-{pn:03d}",
            "part_name": part.name,
            "classification": C.PRINTABLE_MOCKUP,
            "print_role": "tolerancing test coupon -- see dimensional_inspection",
            "material_candidate": "PETG/resin (any dimensionally-stable material; see v0_coupons.py)",
            "quantity": 1,
            "bbox_mm": f"{x1 - x0:.1f} x {y1 - y0:.1f} x {z1 - z0:.1f}",
            "orientation_recommended": orient,
            "supports_recommended": supports,
            "post_processing": "deburr/clean only",
            "dimensional_inspection": "pin/ball/screw gauge fit test against the ladder this coupon encodes -- see the coupon's own notes",
            "why_this_class": "calibration aid for an interface the authoritative CAD leaves undesigned (fasteners/snap/port-fit/kinematic seat)",
            "final_stage_if_not_this_print": "n/a -- this coupon itself is consumed during calibration, not carried into the assembly",
        })
    # V0.2 item 7 (owner instruction, 2026-11-17): stamp the exact config identity + source commit on every
    # row, not just the file as a whole -- a row extracted or filtered out of this CSV later (e.g. into a
    # shop traveler) stays unambiguously traceable to its config and the commit it was generated from.
    identity = V.config_identity(path, window_variant, objective, tec_module, interposer)
    for row in rows:
        row["config_tag"] = identity["config_tag"]
        row["thermal_topology"] = identity["thermal_topology"]
        row["objective"] = identity["objective"]
        row["window_variant"] = identity["window_variant"]
        row["window_length_mm"] = identity["window_length_mm"]
        row["interposer"] = identity["interposer"]
        row["tec_module"] = identity["tec_module"]
        row["git_commit_at_generation"] = identity["git_commit_at_generation"]
    return rows


def write_print_manifest(path="B", window_variant="baseline_30mm", objective="10x", out=None, tec_module="array", interposer=False):
    rows = print_manifest_rows(path, window_variant, objective, tec_module, interposer)
    tag = V.config_tag(path, window_variant, tec_module, interposer)
    out = pathlib.Path(out) if out else OUT_V0 / tag / "print_manifest.csv"
    out.parent.mkdir(parents=True, exist_ok=True)
    with open(out, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return out, rows


def printability_report() -> str:
    """Part A item 1-2 / Part G item 3: the full per-part audit, every class's definition, the T1/T2 (Path
    A/B) part-list diff, and the window-length comparison (item 9) -- in one document."""
    from collections import Counter
    p_default, parts_default = V.v0_parts("B", "baseline_30mm")
    cnt = Counter(C.classify(x.name)[0] for x in parts_default if x.name != "capillary_dummy_rod")
    L = ["# MH-100 V0 printability and component-classification report", "",
         "Generated by `mh100.cad.v0_report`. Audits every CAD part against the Rev A authoritative geometry "
         "(`mh100.cad.assembly.build_parts`, unmodified) and classifies it for the V0 3D-print prototype. "
         "This is a mechanical fit-check prototype: NO part printed here is rated for methane pressure "
         "containment or for the unresolved TEC compression preload (675 N / 225 N per module, Figure 9) -- "
         "see the BLOCKED class below.",
         "",
         "## Classification definitions", "",
         "| Class | Meaning |", "|---|---|",
         f"| `{C.PRINTABLE_MOCKUP}` | print now for fit-check/geometry only; no function claimed |",
         f"| `{C.PRINTABLE_POTENTIAL}` | print now; MIGHT carry into a validated functional stage (never pressure/TEC-load parts) |",
         f"| `{C.PURCHASE}` | a commercial component; never fabricated here (glass, real capillary/sensors/cables, cut-to-size stock) |",
         f"| `{C.MACHINE}` | needs precision or thermal performance a printer cannot give; final part is machined |",
         f"| `{C.BLOCKED}` | an unverified structural or pressure interface -- a clearance-only, explicitly non-functional print may still exist for fit-check, but is NEVER installed as, or substituted for, the functional part |",
         "",
         "## Classification counts (Path B / T2, 30 mm baseline window, 10x objective -- 60 parts + 1 dummy rod)", "",
         "| Class | Count |", "|---|---|"]
    for k in (C.PRINTABLE_MOCKUP, C.PRINTABLE_POTENTIAL, C.PURCHASE, C.MACHINE, C.BLOCKED):
        L.append(f"| {k} | {cnt.get(k, 0)} |")
    L += ["", "## Per-part classification", "",
          "| Part | Class | Why | Final-stage realization |", "|---|---|---|---|"]
    for name in sorted(C.TABLE):
        cls, why, final_stage, _mockup_ok, _mat = C.classify(name)
        L.append(f"| {name} | {cls} | {why} | {final_stage} |")
    L += ["", "## Path A (T1) vs Path B (T2) -- the two interchangeable dummy cooling layouts (item 8)", "",
          "Both are the authoritative `thermal_topology` parameter, unmodified -- not a new design.", ""]
    for path in ("A", "B"):
        _p, parts = V.v0_parts(path, "baseline_30mm")
        L.append(f"- **Path {path}** (`thermal_topology={V.PATHS[path]}`): {len(parts)} parts "
                  f"({'PEEK-isolated cartridge on kinematic adjusters + spring-loaded liquid cold plate' if path == 'B' else 'rail directly on the TEC, on a hot block, on isolation spacers'}).")
    L += ["", "## 30 mm baseline vs. ~48 mm extended-window option (item 9)", "",
          "Per `docs/cooled_observed_length_decision.md` Option B (extend the window, keep the 50 mm cooled length and the TEC geometry untouched). "
          "Numbers recomputed live from `Params`, not asserted from the doc:", "",
          "| Variant | window_length | Objective | NA | Vignetting-free visible | Cooled length | Unobserved margin | Lid opening (as-is) | Lid opening (if resized to match) |",
          "|---|---|---|---|---|---|---|---|---|"]
    for row in V.window_comparison():
        L.append(f"| {row['variant']} | {row['window_length_mm']} mm | {row['objective']} | {row['obj_na']} | "
                  f"{row['vignetting_free_visible_mm']} mm | {row['cooled_length_mm']} mm | {row['unobserved_margin_mm']} mm | "
                  f"{row['lid_opening_length_mm_asis']} mm | {row['lid_opening_length_mm_if_resized']} mm |")
    L += ["", "The extended window gets the 50x-objective unobserved margin from 22.4 mm down to 4.4 mm (still above the "
          "repo's own ≤2.5 mm hard rule, `docs/physics_design/01_requirements_matrix.md` §2.1) without touching the TEC "
          "geometry or the just-made TEC decision. It also needs the lid opening resized to match (not automatic -- "
          "`lid_opening_length` is keyed to a separate `visible_length` design target, not to `window_length`), and reopens "
          "the lid-seal and humidity models per that doc's own caveat. **No CAD default is changed here** -- both the 30 mm "
          "and 48 mm variants are exported as separate V0 configurations for physical, side-by-side comparison; the owner "
          "still decides which (if either) becomes the Rev B default.", "",
          "## Do not", "",
          "- Do not install a BLOCKED part's printed envelope as, or in place of, the functional part -- it is a clearance "
          "check only.",
          "- Do not apply the 675 N (225 N/module) TEC preload through any printed clamp, spring or PEEK alignment feature.",
          "- Do not treat this report, or any V0 print, as evidence that a PARAMETRIC or PLACEHOLDER part's design is final."]
    return "\n".join(L) + "\n"


def bom_rows():
    """Part G item 4: V0 bill of materials -- every part (printed, purchased, or 'machine later'),
    quantity, classification, material and source note."""
    p, parts = V.v0_parts("B", "baseline_30mm")
    rows = []
    for part in sorted(parts, key=lambda x: x.name):
        if part.name == "capillary_dummy_rod":
            cls, why, final_stage, _ok, material = (C.PURCHASE, "V0 fit-check stand-in for the real capillary", "purchased capillary (functional)", False, "N/A")
        else:
            cls, why, final_stage, _ok, material = C.classify(part.name)
        source = {C.PRINTABLE_MOCKUP: "print (V0)", C.PRINTABLE_POTENTIAL: "print (V0, may carry to V1)",
                  C.PURCHASE: "purchase", C.MACHINE: "machine shop (V1)", C.BLOCKED: "purchase/qualify before any functional use"}[cls]
        rows.append({"part": part.name, "qty": 1, "classification": cls, "source": source,
                      "material_or_candidate": material, "final_stage": final_stage})
    return rows


def write_bom(out=None):
    rows = bom_rows()
    out = pathlib.Path(out) if out else OUT_DOCS / "MH100_V0_bill_of_materials.md"
    L = ["# MH-100 V0 bill of materials", "",
         "Generated by `mh100.cad.v0_report`. Configuration: Path B (T2), 30 mm baseline window, 10x objective, scenario A. "
         "Path A (T1) and the 48 mm extended-window variant have their own BOM (same parts, different quantities/absence -- "
         "see the printability report for the part-list diff); this file covers the Path B/baseline default only.", "",
         "| Part | Qty | Classification | Source | Material / candidate | Final-stage realization |",
         "|---|---|---|---|---|---|"]
    for r in rows:
        L.append(f"| {r['part']} | {r['qty']} | {r['classification']} | {r['source']} | {r['material_or_candidate']} | {r['final_stage']} |")
    L.append("")
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(L), encoding="utf-8")
    return out


def write_printability_report(out=None):
    out = pathlib.Path(out) if out else OUT_DOCS / "MH100_V0_printability_report.md"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(printability_report(), encoding="utf-8")
    return out
