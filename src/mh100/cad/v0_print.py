"""Part A: a dedicated V0 3D-print configuration, built ON TOP of the authoritative parametric CAD
(mh100.cad.assembly.build_parts) WITHOUT modifying it -- this module only post-processes the returned part
list (drop/substitute/add), never edits base.py/capillary.py/etc. Three axes of variation, all already live
parameters of the authoritative model (nothing new invented): thermal_topology ("T1" = Path A, rail on TEC on
hot block on spacers; "T2" = Path B, PEEK-isolated cartridge -- the current Rev A default), window_length
(30 mm current baseline vs ~48 mm extended-window option per docs/cooled_observed_length_decision.md Option B),
and (added 2026-11-17) tec_module ("array" = the default CP50141x3 three-module row; "single" = the owner's
existing TE Technology HP-127-1.4-1.5-74, V1's decided Path A per docs/tec_integration_decision.md Sec.2).

The "array" TEC dummy is the default and unchanged from before: both thermal_topology paths (A/T1, B/T2)
print it, so a reader comparing "pathA" vs "pathB" configs is comparing RAIL/CARTRIDGE TOPOLOGY, not TEC
module choice -- the two "Path A/B" names are overloaded between this module's rail-topology axis and
tec_integration_decision.md's TEC-selection axis, and always meant two different things. The "single" TEC
dummy did not exist as a printable V0 config until now: at the default cooled_length (50 mm, rail_length
60 mm) the HP-127's 62x62 mm footprint cannot even be drawn without a geometry error (tests/test_cad.py's
pre-existing finding, Sec.2 of docs/MH100_V1_bench_commissioning_plan.md) -- this module now auto-lengthens
cooled_length to 70 mm ONLY when tec_module="single" is requested, strictly to make the comparison envelope
buildable, never silently, and never for the default "array" configs.

Per instruction: the real capillary (100 um ID fused-silica bore) is never represented by a printed fluid bore.
v0_parts() replaces capillary_silica/capillary_coating with a single solid dummy rod at the conservative
(largest) finished OD bound -- a stand-in for "a commercially supplied tube or safe dummy" to be purchased
and inserted into the V0 print assembly for the fit check, never printed itself.
"""
from __future__ import annotations

import pathlib

import cadquery as cq

from . import assembly as A
from . import v0_classification as C
from .common import Part, cyl_x
from .parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs" / "prototype_v0"

PATHS = {"A": "T1", "B": "T2"}          # the collaborator's "Path A/B" naming <-> the CAD's own thermal_topology values
WINDOW_VARIANTS = {"baseline_30mm": 30.0, "extended_48mm": 48.0}   # docs/cooled_observed_length_decision.md Option B
TEC_MODULES = {"array": "CP50141x3", "single": "HP127_single"}    # added 2026-11-17 -- see module docstring
TEC_SINGLE_COOLED_LENGTH = 70.0    # minimum feasible is ~63 mm (tests/test_cad.py); 70 mm keeps >=1.5 mm spare margin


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

    tec_module="single" auto-raises cooled_length to TEC_SINGLE_COOLED_LENGTH (70 mm) -- the only way this
    function ever deviates from the window/path axes' own requested dimensions, and only for this one
    comparison envelope, never for the default "array" configs."""
    if path not in PATHS:
        raise ValueError(f"path must be one of {sorted(PATHS)}")
    if window_variant not in WINDOW_VARIANTS:
        raise ValueError(f"window_variant must be one of {sorted(WINDOW_VARIANTS)}")
    if tec_module not in TEC_MODULES:
        raise ValueError(f"tec_module must be one of {sorted(TEC_MODULES)}")
    kw = dict(od_scenario="A", thermal_topology=PATHS[path], window_length=WINDOW_VARIANTS[window_variant], tec_module=TEC_MODULES[tec_module])
    if tec_module == "single":
        kw["cooled_length"] = TEC_SINGLE_COOLED_LENGTH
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
    """STL per part, one combined STL, and a matching STEP assembly + per-part STEP -- Part A item 4.
    Written under outputs/prototype_v0/<tag>/ so this never collides with or overwrites the authoritative
    outputs/cad/{step,stl}/ exports used by every rendering in this repo."""
    p, parts = v0_parts(path, window_variant, objective, tec_module)
    tag = config_tag(path, window_variant, tec_module)
    base = pathlib.Path(out) / tag
    step_dir, stl_dir = base / "step", base / "stl"
    step_dir.mkdir(parents=True, exist_ok=True)
    stl_dir.mkdir(parents=True, exist_ok=True)

    from .assembly import assemble
    assemble(parts).save(str(step_dir / f"MH100_V0_assembly_{tag}.step"))
    for x in parts:
        cq.exporters.export(x.wp, str(step_dir / f"{x.name}.step"))
        cq.exporters.export(x.wp, str(stl_dir / f"{x.name}.stl"), tolerance=0.01, angularTolerance=0.1)
    compound = cq.Compound.makeCompound([x.wp.val() for x in parts])
    cq.exporters.export(cq.Workplane("XY").add(compound), str(stl_dir / f"MH100_V0_all_{tag}.stl"), tolerance=0.02, angularTolerance=0.15)
    return {"tag": tag, "params": p, "parts": parts, "step_dir": str(step_dir), "stl_dir": str(stl_dir), "n_parts": len(parts)}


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
