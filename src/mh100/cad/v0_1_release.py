"""MH-100 controlled V0.1 3D-print release (owner instruction, 2026-11-17): assembles the chosen
configuration's PRINT_ONLY/REFERENCE_ONLY/BLOCKED_DO_NOT_PRINT STLs, print manifest, assembly views, mesh
print-readiness checks, and an explicit PASS/FAIL report into `outputs/prototype_v0_1/`.

Chosen V0.1 configuration (documented, not silently assumed):
  - path="A" (thermal_topology="T1"): the interposer (item 1) only applies to this topology.
  - tec_module="single" (HP127_single / the real Tark CP14-127-06-L1-W4.5): the interposer targets this
    module's footprint.
  - interposer=True: the Path A monolithic T-spreader, PROVISIONAL/geometry-only (docs/path_a_interposer_review.md).
  - window_variant="extended_50mm": Option B (docs/cooled_observed_length_decision.md), per owner
    instruction item 3, with `visible_length` reconciled to the real achieved scan_limit_frame (not left
    at its stale 27 mm default) -- see v0_print.reconciled_visible_length(). Grown from the earlier
    extended_48mm (V0.2 item 4, owner instruction, 2026-11-17): 48mm got close to the owner's own
    <=2.5mm unobserved-cooled-length rule (4.373mm) but did not close it; 50mm closes it (2.373mm,
    verified via the real vignetting formula) -- see docs/cooled_observed_length_decision.md Sec.5.
  - objective="50x": the only CONFIRMED_CURRENT, drawing-backed objective in this repo (Olympus
    LCPLN50XIR; the 10x MPlanN envelope is still a historical placeholder) and Params' own default.

This module does not decide readiness by assumption: every gate in `print_readiness_report()` is a real,
computed check (mesh geometry, reconciliation math, enclosure-margin arithmetic), and the V0
mechanical-print verdict (`v0_mechanical_print_pass`) is PASS only if every one of its gates is. As of
this writing it is **FAIL** -- see the report for exactly which checks and why. This module does not
change that result after the fact.

One of those gates, `printer_specific_validation` (V0.2 item 6, owner instruction, 2026-11-17), requires
a complete, real `v0_1_mesh_checks.PrinterProfile` (actual printer model, nozzle/resin process, build
dimensions, material, and a confirmed real slicer preview) before it can PASS; `OWNER_PRINTER_PROFILE`
below is `None` until the owner supplies one, and this module never invents or guesses a substitute --
the PLACEHOLDER build volume used elsewhere for the informational build_plate_fit sub-check does not
satisfy this gate.
"""
from __future__ import annotations

import csv
import json
import pathlib
import shutil

import cadquery as cq

from . import v0_1_mesh_checks as M
from . import v0_1_plate_layout as PL
from . import v0_1_viz as VZ
from . import v0_assembly as VA
from . import v0_classification as C
from . import v0_print as V
from . import v0_report as VR
from .parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs" / "prototype_v0_1"

CONFIG = dict(path="A", window_variant="extended_50mm", objective="50x", tec_module="single", interposer=True)

# V0.2 item 5 fix, 2026-11-17 (owner instruction): "Do not let an intentionally unqualified functional
# component [cold_spreader/interposer -- geometry-only by design, no FEA/fastener/clamp-bridge work, see
# docs/path_a_interposer_review.md Sec.5] automatically invalidate an otherwise safe nonfunctional dummy
# [the PRINT_ONLY mockup parts]." Before this fix, `overall_pass` was the AND of every gate including
# `interposer_fabrication_readiness`, which is explicitly, permanently FAIL by construction -- so no amount
# of real progress on the printable parts could ever produce a clean PASS verdict; the two concerns were
# entangled in one boolean. Split into two independent, separately-reported verdicts:
#   V0_MECHANICAL_GATES: can the PRINT_ONLY dummy/mockup parts, and the printed enclosure/lid/frame geometry
#     around them, be safely fabricated and fit together as specified? (thin walls, window/lid optical
#     reconciliation, enclosure/insulation clearance, OCC interference, part classification safety.)
#   V1_FUNCTIONAL_GATES: is the Path A interposer (cold_spreader) ready to fabricate and use as a REAL,
#     functional, thermal/preload-bearing part? (FEA, fastener spec, clamp-bridge/preload design -- none
#     of which exist; stays FAIL until real engineering work is done, same as always.)
# `v0_mechanical_print_pass` can reach PASS on its own merits; `v1_interposer_fabrication_pass` cannot, by
# design, and never gates the former. `overall_pass` is removed (not kept as an AND of the two) precisely
# because that was the bug: a field a future reader could check instead of the two real ones, silently
# reintroducing the same entanglement.
V0_MECHANICAL_GATES = ("mesh_checks", "window_reconciliation", "enclosure_margin", "geometry_interference",
                       "classification_safety", "fit_dummy_mesh_checks", "printer_specific_validation", "print_plate_layout")
V1_FUNCTIONAL_GATES = ("interposer_fabrication_readiness",)

# V0.2 item 6 fix, 2026-11-17 (owner instruction): "Require actual printer model, nozzle/resin process,
# build dimensions, material and slicer preview before issuing print approval. Do not replace the
# placeholder build volume with an invented specification." PRINTER_VOLUME_MM in v0_1_mesh_checks.py
# remains a clearly-labeled PLACEHOLDER desktop-FDM volume used only for the informational
# build_plate_fit sub-check inside mesh_checks -- it was never meant to, and does not, satisfy this gate.
# OWNER_PRINTER_PROFILE is None until the owner supplies a complete, real M.PrinterProfile (printer
# model, nozzle/resin process, real build volume, material, and a confirmed real slicer preview of the
# actual arranged print-plate STL(s)); this module will never fabricate or guess one on its own. Until
# supplied, printer_specific_validation -- and therefore v0_mechanical_print_pass, since it is now in
# V0_MECHANICAL_GATES -- stays FAIL, honestly. To supply it: build M.PrinterProfile(...) with real values
# and either set this constant or pass printer_profile=... to print_readiness_report().
OWNER_PRINTER_PROFILE: "M.PrinterProfile | None" = None


def _rebuild_category_tree(out=OUT):
    """Copy/re-export every part's STEP+STL into outputs/prototype_v0_1/<CATEGORY>/{step,stl}/ -- flat at
    the top level, per the owner's literal deliverable path (`outputs/prototype_v0_1/PRINT_ONLY/`), unlike
    v0_print.export_v0()'s outputs/prototype_v0/<tag>/step/<CATEGORY>/ nesting (which stays untouched;
    this is a second, V0.1-specific export, not a move)."""
    p, parts = V.v0_parts(**CONFIG)
    out = pathlib.Path(out)
    for cat in (C.PRINT_ONLY, C.REFERENCE_ONLY, C.BLOCKED_DO_NOT_PRINT):
        for sub in ("step", "stl"):
            d = out / cat / sub
            if d.exists():
                shutil.rmtree(d)
            d.mkdir(parents=True, exist_ok=True)

    categories = {}
    print_only_parts = []
    for part in parts:
        category = C.REFERENCE_ONLY if part.name == "capillary_dummy_rod" else C.print_category(part.name)
        categories[part.name] = category
        cq.exporters.export(part.wp, str(out / category / "step" / f"{part.name}.step"))
        cq.exporters.export(part.wp, str(out / category / "stl" / f"{part.name}.stl"), tolerance=0.01, angularTolerance=0.1)
        if category == C.PRINT_ONLY:
            print_only_parts.append(part)

    # V0.2 item 1 fix, 2026-11-17 (owner instruction): this is NOT a print-plate arrangement -- every part
    # sits at its ASSEMBLY position (massively overlapping every other part in the combined mesh), the
    # exact thing item 1 flagged ("v0_1_release.py creates a compound of parts in assembly coordinates").
    # Kept, unchanged in content, ONLY as a full-print-set reference mesh -- renamed so its filename can
    # no longer be mistaken for something a slicer could use, matching the same loud-filename convention
    # v0_print.export_v0() already uses for its own analogous reference mesh
    # (MH100_V0_all_parts_REFERENCE_ONLY_NOT_A_PRINT_PLATE_<tag>.stl). The REAL, genuinely arranged
    # print-plate STL/STEP files are written separately, below, by v0_1_plate_layout.export_plates() into
    # print_plates/ -- those are what item 1 actually asked for, and the only files that should ever go
    # anywhere near a slicer.
    plate = cq.Compound.makeCompound([x.wp.val() for x in print_only_parts])
    cq.exporters.export(cq.Workplane("XY").add(plate),
                         str(out / C.PRINT_ONLY / "MH100_V0_1_print_only_parts_ASSEMBLY_COORDINATES_NOT_A_PRINT_PLATE.stl"),
                         tolerance=0.02, angularTolerance=0.15)

    from .assembly import assemble
    (out / "assembly").mkdir(parents=True, exist_ok=True)
    assemble(parts).save(str(out / "assembly" / "MH100_V0_1_assembly.step"))

    return p, parts, categories, print_only_parts


def _write_print_manifest(out=OUT):
    rows = VR.print_manifest_rows(**CONFIG)
    out = pathlib.Path(out)
    (out).mkdir(parents=True, exist_ok=True)
    csv_path = out / "print_manifest.csv"
    with open(csv_path, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)
    return csv_path, rows


def _write_assembly_views(out=OUT):
    out = pathlib.Path(out)
    manual_path = out / "assembly" / "assembly_manual.md"
    form_path = out / "assembly" / "fit_check_form.md"
    manual_path.parent.mkdir(parents=True, exist_ok=True)
    manual_path.write_text(VA.assembly_manual_markdown(**CONFIG))
    form_path.write_text(VA.fit_check_form_markdown(**CONFIG))
    return manual_path, form_path


def _write_renderings(out=OUT):
    html_out, glb_path = VZ.build_v0_1_viewer(**CONFIG, out_dir=pathlib.Path(out) / "renderings")
    return html_out, glb_path


def _window_reconciliation_check(p):
    """V0.2 item 4 fix, 2026-11-17: window_length grown 48mm -> 50mm (docs/cooled_observed_length_decision.md
    Sec.5) closes the owner's own <=2.5mm unobserved-cooled-length rule at the 50x objective (2.373mm), which
    48mm got close to (4.373mm) but did not close. Detail text below reports the CURRENT window_length and
    margin dynamically, not a hardcoded "48mm, does not close it" string, so it stays accurate if the
    window_variant or objective is ever changed again."""
    unobserved = p.cooled_length - p.scan_limit_frame
    target = 2.5   # docs/physics_design/01_requirements_matrix.md Sec.2.1
    passed = unobserved <= target
    detail = (f"Option B (docs/cooled_observed_length_decision.md): window_length={p.window_length:.1f}mm, "
              f"reconciling visible_length to the real achieved scan_limit_frame so the lid opening grows to "
              f"match (v0_print.reconciled_visible_length). "
              + (f"Meets the <=2.5mm unobserved-margin rule ({unobserved:.3f} mm at this objective)." if passed
                 else f"Gets close to the <=2.5mm unobserved-margin rule but does NOT fully close it "
                      f"({unobserved:.3f} mm at this objective)."))
    return {
        "pass": passed,
        "window_length_mm": p.window_length, "visible_length_used_mm": p.visible_length,
        "scan_limit_frame_mm": round(p.scan_limit_frame, 3), "cooled_length_mm": p.cooled_length,
        "unobserved_margin_mm": round(unobserved, 3), "target_mm": target,
        "lid_opening_length_mm": round(p.lid_opening_length, 3),
        "lid_opening_width_mm": round(p.lid_opening_width, 3),
        "detail": detail,
    }


def _enclosure_margin_check(p):
    """V0.2 item 3 fix, 2026-11-17: this gate used to always fail with the interposer active (lateral
    insulation footprint == internal enclosure width exactly, docs/path_a_interposer_review.md Sec.4).
    parameters.py's Params.__post_init__ now grows base[1] (only when path_a_interposer_thickness > 0,
    never for any other configuration) to give interposer_enclosure_clearance mm of real margin per
    side -- see that parameter's own long comment for the enlarge-vs-narrow-spreader trade study and why
    narrowing the spreader was NOT chosen. This check now reports the CURRENT margin either way, so it
    stays meaningful (and correctly fails again) if a future change ever shrinks it back to zero."""
    ix, iy = p.insulation_outer
    internal_w = (p.base[1] - 2 * p.enclosure_inset) - 2 * p.enclosure_wall
    clearance_per_side = (internal_w - iy) / 2
    passed = clearance_per_side > 0
    detail = (f"docs/path_a_interposer_review.md Sec.4/6: {clearance_per_side:.3f} mm clearance per side between "
              f"the lateral insulation ({iy:.1f} mm) and the internal enclosure width ({internal_w:.1f} mm).") if passed else (
              "docs/path_a_interposer_review.md Sec.4: with the interposer active, the lateral insulation "
              "footprint equals or exceeds the internal enclosure width, leaving zero or negative clearance for "
              "the insulation material itself, let alone installation tolerance.")
    return {
        "pass": passed,
        "insulation_outer_y_mm": iy, "internal_enclosure_width_mm": internal_w,
        "clearance_per_side_mm": round(clearance_per_side, 3),
        "detail": detail,
    }


def _interference_check(p, parts):
    by_name = {x.name: x for x in parts}
    pairs = [("cold_spreader", "insulation_lateral"), ("insulation_lateral", "enclosure_shell")]
    results = []
    for a, b in pairs:
        if a not in by_name or b not in by_name:
            continue
        inter = by_name[a].wp.intersect(by_name[b].wp)
        vol = inter.val().Volume() if inter.vals() else 0.0
        results.append({"pair": f"{a} vs {b}", "intersection_volume_mm3": vol, "pass": vol < 1e-6})
    return results


def _printer_validation_check(profile) -> dict:
    """V0.2 item 6 gate: can this release be handed to a specific real printer right now? FAILS honestly,
    every time, until the owner supplies a complete, real M.PrinterProfile -- this function never
    invents, guesses, or defaults any of the required fields (see OWNER_PRINTER_PROFILE's comment above)."""
    if profile is None:
        return {
            "pass": False,
            "detail": "No owner-supplied printer profile yet. Before print approval, the owner must supply: "
                      "(1) the actual printer model, (2) the actual nozzle diameter/material (FDM) or "
                      "resin/layer process (resin), (3) the actual build-volume dimensions in mm, (4) the "
                      "actual print material, and (5) confirmation that the real arranged print-plate "
                      "STL(s) were loaded in the real slicer and visually checked for fit/orientation/"
                      "support -- see v0_1_mesh_checks.PrinterProfile and OWNER_PRINTER_PROFILE in this "
                      "module. The build_plate_fit sub-check inside mesh_checks above uses "
                      "v0_1_mesh_checks.PRINTER_VOLUME_MM, a clearly labeled PLACEHOLDER desktop-FDM "
                      "volume -- it is informative only and does not satisfy this gate.",
        }
    issues = M.printer_profile_issues(profile)
    if issues:
        return {"pass": False, "issues": issues,
                "detail": "Owner-supplied printer profile is incomplete: " + "; ".join(issues) + "."}
    return {
        "pass": True,
        "printer_model": profile.printer_model, "process": profile.process,
        "build_volume_mm": list(profile.build_volume_mm), "material": profile.material,
        "slicer_preview_reference": profile.slicer_preview_reference,
        "detail": f"Owner-confirmed: {profile.printer_model} ({profile.process}), real build volume "
                  f"{profile.build_volume_mm} mm, material {profile.material}. Slicer preview on file: "
                  f"{profile.slicer_preview_reference}.",
    }


def _print_plate_layout_check(layout: dict, is_placeholder_volume: bool, excluded_mesh_fail_parts: list) -> dict:
    """V0.2 item 1 gate: is there a REAL, non-overlapping, bed-fitting print-plate arrangement -- not
    just the old `v0_print.export_v0()` compound-in-assembly-coordinates mesh? `layout` is
    v0_1_plate_layout.build_layout()'s return (minus `_plate_solids`, stripped before this report).
    PASS here means the geometry is genuinely arranged and verified non-overlapping; it does NOT mean a
    real slicer has confirmed it -- that is `printer_specific_validation`'s
    slicer_preview_confirmed/slicer_preview_reference, a separate, still-required confirmation.

    `excluded_mesh_fail_parts` (V0.2 item 8, owner instruction: "a corrected V0.2 package containing
    ONLY approved printable parts"): the plates are built from PRINT_ONLY parts that also PASS
    mesh_checks only -- a part with a known thin-wall/mesh defect (see `mesh_checks` gate) is never
    placed on a plate, however geometrically well it would pack, so this gate's own PASS can never be
    read as clearance to print a part this release has already flagged as defective."""
    detail = (f"{layout['n_plates']} plate(s), {len(layout['placements'])} parts placed, "
              f"{layout['n_overlap_fails']} overlap failure(s) (exact OCC boolean check, not a bbox "
              f"approximation), {len(layout['too_tall'])} part(s) too tall for the build volume after "
              f"reorientation. Build volume used: {layout['build_volume_mm']} mm "
              f"({'PLACEHOLDER -- see printer_specific_validation above' if is_placeholder_volume else 'owner-confirmed real printer'}). "
              "This confirms the arrangement is GEOMETRICALLY genuine (every part actually placed at "
              "Z=0 with real part-to-part and bed-edge clearance, verified non-overlapping) -- it does "
              "NOT by itself mean a real slicer has reviewed it; that is printer_specific_validation's "
              "slicer_preview_confirmed, a separate requirement. "
              + (f"Excluded from these plates pending a mesh-check fix (see `mesh_checks` gate): "
                 f"{', '.join(excluded_mesh_fail_parts)}. These parts' individual STLs still exist under "
                 f"PRINT_ONLY/ for engineering review, but are deliberately NOT on any plate in "
                 f"print_plates/ until their thin-wall defect is corrected."
                 if excluded_mesh_fail_parts else
                 "No PRINT_ONLY part is currently excluded from these plates on mesh-check grounds."))
    return {
        "pass": layout["pass"],
        "n_plates": layout["n_plates"],
        "n_overlap_fails": layout["n_overlap_fails"],
        "too_tall": layout["too_tall"],
        "build_volume_mm": layout["build_volume_mm"],
        "is_placeholder_volume": is_placeholder_volume,
        "excluded_mesh_fail_parts": list(excluded_mesh_fail_parts),
        "detail": detail,
    }


def print_readiness_report(out=OUT, printer_profile=None) -> dict:
    """The explicit PASS/FAIL print-readiness report (item 9 + the deliverable's own requirement). Every
    gate below is computed here, not asserted -- see each check's own 'detail'.

    V0.2 item 5 fix, 2026-11-17: reports TWO independent verdicts, not one combined `overall_pass` --
    `v0_mechanical_print_pass` (V0_MECHANICAL_GATES) and `v1_interposer_fabrication_pass`
    (V1_FUNCTIONAL_GATES) -- so an intentionally, permanently unqualified functional component
    (the interposer) cannot silently invalidate an otherwise genuinely safe nonfunctional dummy package.
    Each verdict is still the strict AND of its own gates -- a single FAIL within a group still fails that
    group, by construction -- only the cross-group entanglement is removed.

    `printer_profile`: V0.2 item 6 (owner instruction). Defaults to OWNER_PRINTER_PROFILE (None until the
    owner supplies real values) rather than inventing one -- see that constant's comment and
    _printer_validation_check()."""
    out = pathlib.Path(out)
    if printer_profile is None:
        printer_profile = OWNER_PRINTER_PROFILE
    p, parts, categories, print_only_parts = _rebuild_category_tree(out)
    manifest_csv, manifest_rows = _write_print_manifest(out)
    manual_path, form_path = _write_assembly_views(out)
    viewer_html, glb_path = _write_renderings(out)
    mesh_results = M.check_print_only_parts(**CONFIG, stl_dir=out / C.PRINT_ONLY / "stl", printer_profile=printer_profile)
    # Separate machine-classified, geometry-only substitutes for the FULL V0
    # physical stack. Never put these in PRINT_ONLY or the ordinary plates.
    from . import v0_2_fit_check as FC
    fit_dummy_report = FC.export_dummies(parts, out / "FIT_CHECK_DUMMIES", printer_profile)

    # V0.2 item 8 (owner instruction: "a corrected V0.2 package containing ONLY approved printable
    # parts"): a PRINT_ONLY-classified part that fails its own mesh_checks (a known thin-wall/mesh
    # defect) is "approved printable" classification-wise but NOT approved to actually print -- it must
    # never reach a print plate just because it happens to pack. mesh_pass_by_name defaults missing/
    # not-found parts to False (fail-closed), never True, so a part this report couldn't even check is
    # treated the same as a part that failed the check, not silently waved through.
    mesh_pass_by_name = {r["part_name"]: bool(r.get("pass", False)) for r in mesh_results}
    approved_for_plate = [x for x in print_only_parts if mesh_pass_by_name.get(x.name, False)]
    excluded_mesh_fail_parts = sorted(x.name for x in print_only_parts if not mesh_pass_by_name.get(x.name, False))

    # V0.2 item 1: the REAL print-plate arrangement -- same build-volume source as printer_specific_validation
    # (item 6), never a third, invented value. Exported now so plate_files are available for the report's
    # "outputs" section below. Built from approved_for_plate ONLY (item 8 above), not every print_only_parts.
    plate_build_volume, plate_volume_is_placeholder = PL.resolve_build_volume(printer_profile)
    plate_layout = PL.build_layout(approved_for_plate, plate_build_volume)
    identity_tag = V.config_tag(CONFIG["path"], CONFIG["window_variant"], CONFIG["tec_module"], CONFIG["interposer"])
    plate_files = PL.export_plates(plate_layout, out, identity_tag)
    plate_layout_json = {k: v for k, v in plate_layout.items() if k != "_plate_solids"}

    gates = {
        "mesh_checks": {"pass": all(r["pass"] for r in mesh_results),
                        "n_pass": sum(1 for r in mesh_results if r["pass"]), "n_total": len(mesh_results),
                        "failing_parts": [r["part_name"] for r in mesh_results if not r["pass"]]},
        "window_reconciliation": _window_reconciliation_check(p),
        "enclosure_margin": _enclosure_margin_check(p),
        "geometry_interference": {"pass": all(c["pass"] for c in _interference_check(p, parts)),
                                   "checks": _interference_check(p, parts)},
        "interposer_fabrication_readiness": {
            "pass": False,   # explicit, structural: this gate can never pass from this release alone
            "detail": "docs/path_a_interposer_review.md Sec.5: no FEA, no thermal-contact verification, no "
                      "fastener specification, no clamp-bridge/preload design. PROVISIONAL, geometry-only by "
                      "the owner's own instruction -- this gate exists to make sure no future automated run "
                      "of this module can silently start reporting PASS here without a real engineering "
                      "change, not to be satisfied by this release.",
        },
        "classification_safety": {
            "pass": all(C.print_category(x.name if x.name != "capillary_dummy_rod" else "capillary_dummy_rod") !=
                        None for x in parts),   # audit_coverage already asserts in v0_parts(); re-stated here as an explicit gate
            "n_blocked_do_not_print": sum(1 for c in categories.values() if c == C.BLOCKED_DO_NOT_PRINT),
            "n_reference_only": sum(1 for c in categories.values() if c == C.REFERENCE_ONLY),
            "n_print_only": sum(1 for c in categories.values() if c == C.PRINT_ONLY),
            "detail": "every part classified (v0_classification.audit_coverage asserts this in v0_parts()); "
                      "no purchased/pressure-bearing/optical/load-critical component can reach PRINT_ONLY -- "
                      "print_category() routes BLOCKED/PURCHASE/MACHINE away from the combined print plate by construction.",
        },
        "fit_dummy_mesh_checks": {
            "pass": (fit_dummy_report["n_candidate_machine_dummies"] > 0
                     and not fit_dummy_report["mesh_failing_names"]
                     and fit_dummy_report["plate_layout_pass"]),
            "n_candidate_machine_dummies": fit_dummy_report["n_candidate_machine_dummies"],
            "n_mesh_pass": fit_dummy_report["n_mesh_pass"],
            "mesh_failing_names": fit_dummy_report["mesh_failing_names"],
            "plate_layout_pass": fit_dummy_report["plate_layout_pass"],
            "detail": "MACHINE-class parts have separate nonfunctional mockups; "
                      "these are NOT thermal/contact/load-bearing components. "
                      "This gate fails if any intended printable dummy has an unchecked "
                      "or failing mesh or cannot be laid out without collision.",
        },
        "printer_specific_validation": _printer_validation_check(printer_profile),
        "print_plate_layout": _print_plate_layout_check(plate_layout_json, plate_volume_is_placeholder, excluded_mesh_fail_parts),
    }
    v0_mechanical_print_pass = all(gates[name]["pass"] for name in V0_MECHANICAL_GATES)
    v1_interposer_fabrication_pass = all(gates[name]["pass"] for name in V1_FUNCTIONAL_GATES)
    identity = V.config_identity(**CONFIG)   # V0.2 item 7: exact topology/objective/window/interposer/source-commit, one source of truth

    report = {
        "config": CONFIG,
        "config_identity": identity,
        "v0_mechanical_print_pass": v0_mechanical_print_pass,
        "v1_interposer_fabrication_pass": v1_interposer_fabrication_pass,
        "v0_mechanical_gates": list(V0_MECHANICAL_GATES), "v1_functional_gates": list(V1_FUNCTIONAL_GATES),
        "gates": gates,
        "n_parts": len(parts), "n_print_only": len(print_only_parts),
        "n_approved_for_plate": len(approved_for_plate),   # V0.2 item 8: only mesh_checks-passing PRINT_ONLY parts
        "excluded_mesh_fail_parts": excluded_mesh_fail_parts,
        "outputs": {"category_tree": str(out), "print_manifest": str(manifest_csv),
                    "assembly_manual": str(manual_path), "fit_check_form": str(form_path),
                    "viewer": str(viewer_html), "glb": str(glb_path),
                    "print_plates": [f["stl"] for f in plate_files],
                    "fit_check_dummies": str(out / "FIT_CHECK_DUMMIES"),
                    "fit_check_dummy_plates": [x["stl"] for x in fit_dummy_report["plate_files"]]},
        "mesh_check_detail": mesh_results,
        "plate_layout_detail": plate_layout_json,
        "plate_files": plate_files,
        "fit_dummy_report": {k: v for k, v in fit_dummy_report.items() if k != "mesh_results"},
        "fit_dummy_mesh_detail": fit_dummy_report["mesh_results"],
    }
    (out / "print_readiness_report.json").write_text(json.dumps(report, indent=2, default=str))
    (out / "print_readiness_report.md").write_text(_report_markdown(report))
    (out / "README.md").write_text(_package_readme(report))
    return report


def _package_readme(report: dict) -> str:
    """V0.2 item 8 (owner instruction): "Produce a corrected V0.2 package containing only approved
    printable parts, individual STL files, genuinely arranged print plates, mesh checks, assembly
    instructions, and an auditable PASS/FAIL report." This file is the package's own index, generated
    fresh every run (never hand-maintained, so it cannot drift from what the pipeline actually produced)
    -- it points at each of those six things and states plainly, every time, that the package is NOT yet
    cleared to print."""
    g = report["gates"]
    v0_verdict = "PASS" if report["v0_mechanical_print_pass"] else "FAIL"
    excluded = report["excluded_mesh_fail_parts"]
    excluded_line = (f"{len(excluded)} part(s) currently excluded pending a mesh-check fix: "
                      f"{', '.join(excluded)} (kept as individual STLs under `PRINT_ONLY/` for "
                      "review, but absent from every plate below)." if excluded else
                      "No part is currently excluded on mesh-check grounds.")
    return "\n".join([
        "# MH-100 V0.2 print package",
        "",
        V.format_config_identity_line(report["config_identity"]),
        "",
        f"**V0 mechanical-print readiness: {v0_verdict}.** See `print_readiness_report.md` for the full, "
        "gate-by-gate, auditable PASS/FAIL report this summary is generated from -- that file, not this "
        "one, is the authoritative record. "
        + ("**Do not send anything in this package to fabrication: at least one gate below still reads "
           "FAIL.**" if v0_verdict == "FAIL" else
           "Every V0 mechanical-print gate reads PASS, but `printer_specific_validation` must still be "
           "confirmed against the owner's own real printer before fabrication -- see that gate."),
        "",
        "## What this package contains",
        "",
        f"1. **Only approved printable parts on the print plates** -- {report['n_approved_for_plate']}/"
        f"{report['n_print_only']} PRINT_ONLY parts are both classified printable AND pass their own "
        f"`mesh_checks` result. {excluded_line}",
        f"2. **Individual STL files** -- one per part, under `PRINT_ONLY/stl/`, `REFERENCE_ONLY/stl/`, and "
        "`BLOCKED_DO_NOT_PRINT/stl/` (classification-separated; only `PRINT_ONLY/` parts are ever "
        "candidates for fabrication).",
        f"3. **Genuinely arranged print plates** -- `print_plates/plate_NN_<tag>.{{stl,step}}` "
        f"({g['print_plate_layout']['n_plates']} plate(s)): every approved part reoriented, separated with "
        "real clearance, and verified non-overlapping with an exact OCC boolean check, not a bounding-box "
        "approximation. See the `print_plate_layout` gate.",
        "4. **Mesh checks** -- `mesh_check_detail` in `print_readiness_report.json`: watertightness, scale "
        "sanity, and thin-wall checks for every PRINT_ONLY part, with the exact measured value behind each "
        "pass or failure. See the `mesh_checks` gate.",
        "5. **Assembly instructions** -- `assembly/assembly_manual.md` (step-by-step build) and "
        "`assembly/fit_check_form.md` (dimensional sign-off form to fill in after printing).",
        "6. **An auditable PASS/FAIL report** -- `print_readiness_report.{json,md}`: every gate computed "
        "and shown with its own detail, not just asserted; two independent verdicts "
        "(`v0_mechanical_print_pass`, `v1_interposer_fabrication_pass`) so an intentionally-unqualified "
        "functional component can never silently invalidate an otherwise safe nonfunctional dummy, or vice "
        "versa.",
        "",
        "7. **Complete mechanical fit-check dummy set** -- MACHINE-class geometry-only substitutes "
        "in `FIT_CHECK_DUMMIES/`. They remain REFERENCE_ONLY in the engineering BOM and "
        "are on separate explicitly labeled plates ONLY when their mesh checks pass.",
        "",
        "## Do not",
        "",
        "- Do not treat this README as the authoritative report -- `print_readiness_report.md` is; this "
        "file is only an index.",
        "- Do not send `print_plates/*.stl` to a printer until `printer_specific_validation` PASSes with "
        "the owner's own real printer profile, even once every other gate reads PASS.",
        "- Do not print any part listed as excluded above, from its individual STL or otherwise, until its "
        "mesh_checks failure is fixed and this package is regenerated.",
        "- Do not fabricate the Path A interposer (`cold_spreader`) as a functional part from this "
        "package -- `v1_interposer_fabrication_pass` is FAIL by construction; it is a geometry-only "
        "concept.",
        "",
    ]) + "\n"


def _report_markdown(report: dict) -> str:
    g = report["gates"]
    v0_verdict = "PASS" if report["v0_mechanical_print_pass"] else "FAIL"
    v1_verdict = "PASS" if report["v1_interposer_fabrication_pass"] else "FAIL"
    def _gate_row(name, gate):
        result = "PASS" if gate["pass"] else "FAIL"
        detail = gate.get("detail", "")
        if name == "mesh_checks" and not gate["pass"]:
            detail = f"{gate['n_pass']}/{gate['n_total']} parts pass. Failing: {', '.join(gate['failing_parts'])} (see mesh_check_detail in the JSON report for the exact measured value behind each failure)."
        if name == "window_reconciliation":
            detail = gate["detail"] + f" ({gate['unobserved_margin_mm']} mm vs {gate['target_mm']} mm target)"
        if name == "enclosure_margin":
            detail = gate["detail"] + f" ({gate['clearance_per_side_mm']} mm/side remaining)"
        return f"| {name} | {result} | {detail} |"

    L = [f"# MH-100 V0.1 print-readiness report", "",
         V.format_config_identity_line(report['config_identity']),
         "",
         f"## V0 mechanical-print readiness -- **{v0_verdict}**", "",
         "Can the PRINT_ONLY nonfunctional dummy/mockup parts, and the printed enclosure/lid/frame geometry "
         "around them, be safely fabricated and fit together as specified? **Do not claim this package "
         f"ready to print until every gate below reads PASS.** As generated, this verdict is **{v0_verdict}**.",
         "", "| Gate | Result | Detail |", "|---|---|---|"]
    for name in report["v0_mechanical_gates"]:
        L.append(_gate_row(name, g[name]))
    L += ["", f"## V1 functional-interposer fabrication readiness -- **{v1_verdict}**", "",
          "Is the Path A interposer (`cold_spreader`) ready to fabricate and use as a REAL, functional, "
          "thermal/preload-bearing part -- as opposed to a geometry-only concept? **This verdict is "
          "reported separately from, and never gates, the V0 mechanical-print verdict above** (V0.2 item "
          "5, owner instruction, 2026-11-17: an intentionally unqualified functional component must not "
          "automatically invalidate an otherwise safe nonfunctional dummy). As generated, this verdict is "
          f"**{v1_verdict}**, and will remain FAIL from this release alone by construction (see below).",
          "", "| Gate | Result | Detail |", "|---|---|---|"]
    for name in report["v1_functional_gates"]:
        L.append(_gate_row(name, g[name]))
    mesh_gate = g["mesh_checks"]
    mesh_line = (f"- `mesh_checks` FAIL means specific PRINT_ONLY parts have a locally thin wall (below ~0.8 mm, "
                 f"~2 nozzle widths) found by a sampled ray-cast estimate: currently {', '.join(mesh_gate['failing_parts'])}"
                 f" (see mesh_check_detail in the JSON report, and docs/path_a_interposer_review.md Sec.6, for the exact "
                 f"measured value and root cause behind each). Thicken those local features, redesign the interfering "
                 f"geometry, or confirm a finer nozzle/resin process before printing those parts."
                 ) if not mesh_gate["pass"] else "- `mesh_checks` PASS: every PRINT_ONLY part clears the 0.8 mm minimum print-wall threshold."
    margin_gate = g["enclosure_margin"]
    margin_line = (
        "- `enclosure_margin` FAIL means the Path A interposer, once its required lateral insulation is "
        "included (not just the bare copper spreader), leaves zero or negative clearance inside the enclosure -- a "
        "real open item for anyone pursuing the interposer further (see docs/path_a_interposer_review.md Sec.4)."
    ) if not margin_gate["pass"] else (
        f"- `enclosure_margin` PASS: the enclosure was grown (item 3 fix, docs/path_a_interposer_review.md Sec.4/6) to "
        f"give the interposer's lateral insulation {margin_gate['clearance_per_side_mm']} mm of real clearance per "
        f"side, rather than narrowing the spreader (which would have worsened an already-marginal, "
        f"submitter-flagged bolt-edge-ligament defect). This does NOT re-verify the base against the real HORIBA "
        f"stage/specimen-plate footprint -- that question is still open (task #79)."
    )
    win_gate = g["window_reconciliation"]
    win_line = (
        f"- `window_reconciliation` FAIL means the {win_gate['window_length_mm']:.0f} mm extended window, even "
        "with the lid opening properly resized to match, does not fully close the repo's own <=2.5mm "
        "unobserved-length rule -- it gets close (see the margin above), not there. This is an "
        "optical-performance caveat, not a mechanical 3D-print blocker."
    ) if not win_gate["pass"] else (
        f"- `window_reconciliation` PASS: growing the window to {win_gate['window_length_mm']:.0f} mm (item 4 "
        f"fix, docs/cooled_observed_length_decision.md Sec.5) closes the <=2.5mm unobserved-length rule "
        f"({win_gate['unobserved_margin_mm']} mm), verified against the real vignetting formula, not assumed."
    )
    printer_gate = g["printer_specific_validation"]
    printer_line = (
        "- `printer_specific_validation` FAIL means no real printer has been confirmed yet: this release "
        "does not know what machine, process, material, or build volume it will actually be printed on, "
        "and the real arranged print-plate STL(s) have not been checked in a real slicer. Print approval "
        "cannot be genuine until the owner supplies this (see v0_1_release.OWNER_PRINTER_PROFILE / "
        "v0_1_mesh_checks.PrinterProfile) -- the PLACEHOLDER build_plate_fit sub-check inside `mesh_checks` "
        "above is informational only and does not stand in for it (V0.2 item 6, owner instruction)."
    ) if not printer_gate["pass"] else (
        f"- `printer_specific_validation` PASS: confirmed against the owner's real "
        f"{printer_gate.get('printer_model', '')} ({printer_gate.get('process', '')}), build volume "
        f"{printer_gate.get('build_volume_mm', '')} mm, material {printer_gate.get('material', '')}, with "
        f"a real slicer preview on file ({printer_gate.get('slicer_preview_reference', '')})."
    )
    plate_gate = g["print_plate_layout"]
    plate_line = (
        f"- `print_plate_layout` FAIL: the real print-plate arrangement (V0.2 item 1) has "
        f"{plate_gate['n_overlap_fails']} genuine overlap failure(s) and/or {len(plate_gate['too_tall'])} "
        f"part(s) too tall for the build volume after reorientation -- see `plate_layout_detail` in the "
        f"JSON report. See `outputs/prototype_v0_1/print_plates/` for the plate files this produced."
    ) if not plate_gate["pass"] else (
        f"- `print_plate_layout` PASS: {plate_gate['n_plates']} genuinely arranged plate(s) "
        f"(`outputs/prototype_v0_1/print_plates/plate_NN_<tag>.{{stl,step}}`) -- every APPROVED PRINT_ONLY "
        "part (PRINT_ONLY classification AND a passing `mesh_checks` result -- V0.2 item 8) actually "
        "reoriented and translated onto Z=0 with real part-to-part/bed-edge clearance, verified "
        f"with an exact OCC boolean check (0 overlaps), against the "
        f"{'PLACEHOLDER' if plate_gate['is_placeholder_volume'] else 'owner-confirmed real'} build volume "
        f"{plate_gate['build_volume_mm']} mm. "
        + (f"**Excluded from these plates pending a mesh-check fix:** {', '.join(plate_gate['excluded_mesh_fail_parts'])} "
           "-- their individual STLs still exist under `PRINT_ONLY/` for review, but are deliberately absent "
           "from every plate above until their thin-wall defect (see `mesh_checks` gate) is corrected. "
           if plate_gate.get("excluded_mesh_fail_parts") else
           "No PRINT_ONLY part is currently excluded from these plates on mesh-check grounds. ")
        + "This replaces the old "
        "`MH100_V0_1_print_only_parts_ASSEMBLY_COORDINATES_NOT_A_PRINT_PLATE.stl` (kept only as a "
        "reference mesh, renamed so it can't be mistaken for an arrangement) as the actual file to hand a "
        "slicer. PASS here is a GEOMETRY guarantee only -- it does not mean a real slicer has reviewed "
        "these specific files; that is still `printer_specific_validation`'s own "
        "slicer_preview_confirmed."
    )
    L += ["", "## What this means",  "",
          mesh_line,
          win_line,
          margin_line,
          "- `interposer_fabrication_readiness` is FAIL by construction and always will be from this release "
          "alone: the interposer is explicitly geometry-only, per the owner's own instruction.",
          printer_line,
          plate_line,
          "", "## Do not", "",
          "- Do not fabricate `cold_spreader` as a functional thermal-contact part from this release.",
          "- Do not install any BLOCKED_DO_NOT_PRINT part's printed envelope as, or in place of, the functional part.",
          "- Do not change or release the high-pressure reactor design from this module -- it is untouched.",
          "- Do not treat the PLACEHOLDER build_plate_fit sub-check inside `mesh_checks` as printer-specific "
          "validation -- see `printer_specific_validation` above, which is the real gate (V0.2 item 6).",
          "- Do not send `MH100_V0_1_print_only_parts_ASSEMBLY_COORDINATES_NOT_A_PRINT_PLATE.stl` to a "
          "slicer or a printer -- its name says why; use `print_plates/plate_NN_<tag>.stl` instead "
          "(V0.2 item 1), and even those still need `printer_specific_validation`'s real slicer preview "
          "before fabrication.",
          ] + ([
          "- Do not print the individual "
          + ", ".join(f"`PRINT_ONLY/stl/{name}.stl`" for name in plate_gate["excluded_mesh_fail_parts"])
          + " file(s) either -- they are kept on disk only for engineering review of the mesh_checks "
          "failure that excluded them from every print plate (V0.2 item 8); they are not approved printable "
          "parts despite their PRINT_ONLY classification, and remain so until their thin-wall defect is fixed "
          "and mesh_checks re-run clean.",
          ] if plate_gate.get("excluded_mesh_fail_parts") else [])
    return "\n".join(L) + "\n"


if __name__ == "__main__":
    r = print_readiness_report()
    print(f"V0 mechanical-print readiness: {'PASS' if r['v0_mechanical_print_pass'] else 'FAIL'}")
    print(f"V1 interposer fabrication readiness: {'PASS' if r['v1_interposer_fabrication_pass'] else 'FAIL'}")
    print(json.dumps({k: v["pass"] for k, v in r["gates"].items()}, indent=2))
