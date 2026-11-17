"""Part A: a dedicated V0 3D-print configuration, built ON TOP of the authoritative parametric CAD
(mh100.cad.assembly.build_parts) WITHOUT modifying it -- this module only post-processes the returned part
list (drop/substitute/add), never edits base.py/capillary.py/etc. Three axes of variation, all already live
parameters of the authoritative model (nothing new invented): thermal_topology ("T1" = Path A, rail on TEC on
hot block on spacers; "T2" = Path B, PEEK-isolated cartridge -- the current Rev A default), window_length
(30 mm current baseline vs ~48 mm extended-window option per docs/cooled_observed_length_decision.md Option B),
and (added 2026-11-17) tec_module ("array" = the default CP50141x3 three-module row; "single" = the real
Tark Thermal Solutions CP14-127-06-L1-W4.5, MFG P/N 56760-505 -- "HP127_single" is an internal identifier
only, kept for backward compatibility; CORRECTED 2026-11-17 to represent this real module instead of the
previously-assumed TE Technology HP-127-1.4-1.5-74).

The "array" TEC dummy is the default and unchanged from before: both thermal_topology paths (A/T1, B/T2)
print it, so a reader comparing "pathA" vs "pathB" configs is comparing RAIL/CARTRIDGE TOPOLOGY, not TEC
module choice -- the two "Path A/B" names are overloaded between this module's rail-topology axis and
tec_integration_decision.md's TEC-selection axis, and always meant two different things. The "single" TEC
dummy's footprint (40x40x3.81 mm, the real Tark module) fits at the SAME default cooled_length (50 mm,
rail_length 60 mm) as the "array" configs -- no special-cased rail lengthening is needed (unlike the
previously-assumed, and wrong, 62x62 mm HP-127 footprint, which did not fit at the default and forced this
module to auto-lengthen cooled_length to 70 mm; that workaround is now removed as unnecessary).

Per instruction: the real capillary (100 um ID fused-silica bore) is never represented by a printed fluid bore.
v0_parts() replaces capillary_silica/capillary_coating with a single solid dummy rod at the conservative
(largest) finished OD bound -- a stand-in for "a commercially supplied tube or safe dummy" to be purchased
and inserted into the V0 print assembly for the fit check, never printed itself.
"""
from __future__ import annotations

import pathlib
import shutil

import cadquery as cq

from . import assembly as A
from . import v0_classification as C
from .common import Part, cyl_x
from .parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs" / "prototype_v0"

PATHS = {"A": "T1", "B": "T2"}          # the collaborator's "Path A/B" naming <-> the CAD's own thermal_topology values
WINDOW_VARIANTS = {"baseline_30mm": 30.0, "extended_48mm": 48.0}   # docs/cooled_observed_length_decision.md Option B
TEC_MODULES = {"array": "CP50141x3", "single": "HP127_single"}    # added 2026-11-17 -- see module docstring; "single" = real Tark CP14-127-06-L1-W4.5


def capillary_dummy_rod(p: Params) -> Part:
    half = p.capillary_total_length / 2
    wp = cyl_x(-half, half, 0, 0, p.finished_od_max)
    return Part("capillary_dummy_rod", wp, "tubing", "fluidic", provisional=True,
                notes=f"V0 FIT-CHECK STAND-IN for the real capillary -- a solid rod at the conservative finished OD "
                      f"bound ({p.finished_od_max * 1e3:.0f} um), {p.capillary_total_length:.0f} mm long. Represents "
                      f"a commercially supplied tube or a safe dummy rod to be PURCHASED, never a printed fluid bore. "
                      f"Do not substitute this rod for the real capillary in any functional or pressurized test.")


def v0_parts(path="B", window_variant="baseline_30mm", objective="10x", tec_module="array"):
    """Full V0 part list: authoritative geometry, unmodified, with the capillary bore swapped for the
    purchase-only dummy rod above. Every other classification (print / purchase / machine / blocked) is
    informational (v0_classification.TABLE), not a geometry change -- a BLOCKED part's envelope is still
    exported so the fit-check assembly is complete; the manifest is what tells the builder not to print or
    install it as functional.

    tec_module="single" (the real 40x40x3.81 mm Tark module) needs no cooled_length override -- it fits
    the same default rail length as "array" (see module docstring; this used to not be true for the
    previously-assumed, wrong HP-127 footprint)."""
    if path not in PATHS:
        raise ValueError(f"path must be one of {sorted(PATHS)}")
    if window_variant not in WINDOW_VARIANTS:
        raise ValueError(f"window_variant must be one of {sorted(WINDOW_VARIANTS)}")
    if tec_module not in TEC_MODULES:
        raise ValueError(f"tec_module must be one of {sorted(TEC_MODULES)}")
    kw = dict(od_scenario="A", thermal_topology=PATHS[path], window_length=WINDOW_VARIANTS[window_variant], tec_module=TEC_MODULES[tec_module])
    p = Params.for_objective(objective, **kw)
    parts = [x for x in A.build_parts(p) if x.name not in ("capillary_silica", "capillary_coating")]
    parts.append(capillary_dummy_rod(p))
    missing, _extra = C.audit_coverage([x.name for x in parts if x.name != "capillary_dummy_rod"])
    assert not missing, f"v0_classification.TABLE is missing: {missing} -- classify before exporting a V0 package"
    return p, parts


def config_tag(path, window_variant, tec_module="array"):
    base = f"path{path}_{PATHS[path]}_{window_variant}"
    return base if tec_module == "array" else f"{base}_tec-{tec_module}"


def export_v0(path="B", window_variant="baseline_30mm", objective="10x", out=OUT, tec_module="array"):
    """STL per part, one combined print plate, one combined reference mesh, and a matching STEP assembly +
    per-part STEP -- Part A item 4. Written under outputs/prototype_v0/<tag>/ so this never collides with
    or overwrites the authoritative outputs/cad/{step,stl}/ exports used by every rendering in this repo.

    Every part's STEP/STL is written under a v0_classification.print_category(name) subfolder
    (PRINT_ONLY / REFERENCE_ONLY / BLOCKED_DO_NOT_PRINT) -- audit fix, 2026-11-17: previously every part
    landed in one flat folder with no distinction, and the single combined STL merged PRINT_ONLY mockups
    with BLOCKED pressure fittings and TEC-preload springs into one mesh with nothing in the filename to
    say so. The combined, SLICEABLE print plate (MH100_V0_print_plate_<tag>.stl) is built from PRINT_ONLY
    parts only. A second combined mesh (MH100_V0_all_parts_REFERENCE_ONLY_NOT_A_PRINT_PLATE_<tag>.stl) still
    exists for full-assembly visualization/fit-check, carrying every part including BLOCKED/REFERENCE_ONLY
    ones, but its name says outright that it is not something to hand a slicer as the print."""
    p, parts = v0_parts(path, window_variant, objective, tec_module)
    tag = config_tag(path, window_variant, tec_module)
    base = pathlib.Path(out) / tag
    step_dir, stl_dir = base / "step", base / "stl"
    # Audit fix, 2026-11-17: this directory is entirely regenerated output (nothing here is hand-authored),
    # but earlier code wrote every part flat into step_dir/stl_dir before the print_category subfolders
    # existed. Writing into subfolders without first clearing the old layout left stale flat copies
    # (e.g. step_dir/base.step) sitting next to the new, correctly-categorized ones forever -- exactly the
    # kind of silently-stale generated artifact this whole audit response is about. Wipe and rebuild clean.
    if step_dir.exists():
        shutil.rmtree(step_dir)
    if stl_dir.exists():
        shutil.rmtree(stl_dir)
    step_dir.mkdir(parents=True, exist_ok=True)
    stl_dir.mkdir(parents=True, exist_ok=True)

    from .assembly import assemble
    assemble(parts).save(str(step_dir / f"MH100_V0_assembly_{tag}.step"))

    categories = {}
    print_only_parts = []
    for x in parts:
        category = C.print_category(x.name)
        categories[x.name] = category
        cat_step_dir, cat_stl_dir = step_dir / category, stl_dir / category
        cat_step_dir.mkdir(parents=True, exist_ok=True)
        cat_stl_dir.mkdir(parents=True, exist_ok=True)
        cq.exporters.export(x.wp, str(cat_step_dir / f"{x.name}.step"))
        cq.exporters.export(x.wp, str(cat_stl_dir / f"{x.name}.stl"), tolerance=0.01, angularTolerance=0.1)
        if category == C.PRINT_ONLY:
            print_only_parts.append(x)

    print_plate = cq.Compound.makeCompound([x.wp.val() for x in print_only_parts])
    cq.exporters.export(cq.Workplane("XY").add(print_plate), str(stl_dir / f"MH100_V0_print_plate_{tag}.stl"),
                         tolerance=0.02, angularTolerance=0.15)

    reference_compound = cq.Compound.makeCompound([x.wp.val() for x in parts])
    cq.exporters.export(cq.Workplane("XY").add(reference_compound),
                         str(stl_dir / f"MH100_V0_all_parts_REFERENCE_ONLY_NOT_A_PRINT_PLATE_{tag}.stl"),
                         tolerance=0.02, angularTolerance=0.15)
    return {"tag": tag, "params": p, "parts": parts, "step_dir": str(step_dir), "stl_dir": str(stl_dir),
            "n_parts": len(parts), "categories": categories, "n_print_only_parts": len(print_only_parts)}


def window_comparison():
    """Part A item 9: the 30 mm baseline vs the ~48 mm extended-window option, with the real vignetting-
    corrected visible length computed for both objectives (not asserted from the docs -- recomputed here from
    the same Params the CAD itself uses). Does not change any CAD default; see docs/cooled_observed_length_decision.md
    for the full trade-off writeup this only summarises numerically."""
    rows = []
    for tag, wl in WINDOW_VARIANTS.items():
        for obj in ("10x", "50x"):
            p = Params.for_objective(obj, od_scenario="A", window_length=wl)
            visible = p.scan_limit_frame
            # lid_opening_length is keyed to the separate `visible_length` design-target parameter, not to
            # window_length/scan_limit_frame -- it does NOT auto-grow with the window. Report both: the
            # as-is lid opening (visible_length left at its 27 mm default) and what it would need to be if
            # resized to actually pass the full vignetting-free view this window now supports.
            p_resized = Params.for_objective(obj, od_scenario="A", window_length=wl, visible_length=max(visible, 0.1))
            rows.append({
                "variant": tag, "window_length_mm": wl, "objective": obj, "obj_na": p.obj_na,
                "vignetting_free_visible_mm": round(visible, 3),
                "cooled_length_mm": p.cooled_length,
                "unobserved_margin_mm": round(p.cooled_length - visible, 3),
                "lid_opening_length_mm_asis": round(p.lid_opening_length, 3),
                "lid_opening_length_mm_if_resized": round(p_resized.lid_opening_length, 3),
                "rail_length_mm": p.rail_length,
            })
    return rows
