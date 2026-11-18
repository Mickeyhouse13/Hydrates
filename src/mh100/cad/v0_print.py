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
from .common import Part, cyl_x, box
from .parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs" / "prototype_v0"

PATHS = {"A": "T1", "B": "T2"}          # the collaborator's "Path A/B" naming <-> the CAD's own thermal_topology values
WINDOW_VARIANTS = {"baseline_30mm": 30.0, "extended_48mm": 48.0, "extended_50mm": 50.0}
# docs/cooled_observed_length_decision.md Option B. extended_48mm (2026-11-17) got close to the owner's
# own <=2.5mm unobserved-cooled-length rule (4.373mm) but did not close it. V0.2 item 4 (owner instruction,
# 2026-11-17): extended_50mm closes it (2.373mm unobserved, verified via the real scan_limit_frame
# vignetting formula, not assumed) -- see docs/cooled_observed_length_decision.md Sec.5. Kept extended_48mm
# as its own named preset rather than changing its value, since other docs/configs may cite it by name
# and value together.
TEC_MODULES = {"array": "CP50141x3", "single": "HP127_single"}    # added 2026-11-17 -- see module docstring; "single" = real Tark CP14-127-06-L1-W4.5

# V0.2 item 7 (owner instruction, 2026-11-17): "Ensure Path A means the real Tark single-TEC architecture,
# distinguish T1/T2 thermal topology, and include the exact objective, window length, interposer option
# and source commit on all release manifests." These two plain-text description maps, plus
# config_identity() below, are the single source of truth every release manifest (print manifest,
# assembly manual, fit-check form, print-readiness report, viewer) stamps from -- so "Path A" always
# resolves to the same real-hardware statement everywhere, never re-typed ad hoc per file.
TOPOLOGY_DESCRIPTIONS = {
    "T1": "Path A: rail on TEC on hot block on spacers",
    "T2": "Path B: PEEK-isolated cartridge on kinematic adjusters + spring-loaded liquid cold plate",
}
TEC_MODULE_DESCRIPTIONS = {
    "CP50141x3": "CP50141x3 three-module TEC array (PROVISIONAL Rev A architecture, docs/tec_integration_decision.md)",
    "HP127_single": "the real Tark Thermal Solutions CP14-127-06-L1-W4.5 single TEC (MFG P/N 56760-505, "
                    "owner-supplied manufacturer datasheet) -- \"HP127_single\" is only this repo's internal "
                    "identifier for it, kept for backward compatibility; it does NOT mean the earlier, "
                    "incorrect TE Technology HP-127-1.4-1.5-74 assumption.",
}


def config_identity(path="B", window_variant="baseline_30mm", objective="10x", tec_module="array", interposer=False) -> dict:
    """The single, authoritative identity block for one V0 configuration -- every field a release
    manifest needs to unambiguously say what this is (V0.2 item 7). Never re-derive any of this by hand
    in a manifest-writing function; call this and format its fields instead, so every manifest agrees by
    construction. `git_commit_at_generation` follows the same convention as outputs/cad/MANIFEST.json
    (mh100.cad.clean.git_commit()): the commit this was generated FROM (HEAD at generation time) -- the
    commit that actually contains this exact generated file is necessarily a later one, since a file
    cannot record its own future hash; `tree_dirty_at_generation` flags whether the working tree had
    uncommitted changes at that moment, so a reader never mistakes this for a guarantee of a clean,
    fully-committed state."""
    from . import clean as CL   # local import: clean.py is a CAD-output-cleaning utility, not a v0_print dependency otherwise
    import subprocess
    tec_id = TEC_MODULES[tec_module]
    dirty = False
    try:
        st = subprocess.run(["git", "status", "--porcelain"], cwd=CL.ROOT, capture_output=True, text=True, timeout=20)
        dirty = bool(st.stdout.strip())
    except Exception:
        dirty = None   # unknown, not assumed clean
    return {
        "path": path,
        "thermal_topology": PATHS[path],
        "thermal_topology_description": TOPOLOGY_DESCRIPTIONS[PATHS[path]],
        "objective": objective,
        "window_variant": window_variant,
        "window_length_mm": WINDOW_VARIANTS[window_variant],
        "tec_module": tec_id,
        "tec_module_description": TEC_MODULE_DESCRIPTIONS[tec_id],
        "interposer": bool(interposer),
        "config_tag": config_tag(path, window_variant, tec_module, interposer),
        "git_commit_at_generation": CL.git_commit(),
        "tree_dirty_at_generation": dirty,
    }


def format_config_identity_line(identity: dict) -> str:
    """One-line human-readable rendering of config_identity()'s dict, shared by every release manifest's
    header so the wording is identical everywhere (V0.2 item 7)."""
    dirty_note = "" if identity["tree_dirty_at_generation"] is False else (
        " (tree had uncommitted changes at generation)" if identity["tree_dirty_at_generation"] else " (dirty-tree status unknown)")
    commit = identity["git_commit_at_generation"]
    short_commit = commit[:12] if commit and commit != "unknown" else "unknown"
    return (f"config `{identity['config_tag']}` -- path={identity['path']} "
            f"(thermal_topology={identity['thermal_topology']}: {identity['thermal_topology_description']}), "
            f"objective={identity['objective']}, tec_module={identity['tec_module']} "
            f"({identity['tec_module_description']}), window_variant={identity['window_variant']} "
            f"({identity['window_length_mm']:.1f} mm), interposer={identity['interposer']}. "
            f"Generated from source commit `{short_commit}`{dirty_note} -- the commit containing this exact "
            f"file is necessarily a later one.")


def capillary_dummy_rod(p: Params) -> Part:
    half = p.capillary_total_length / 2
    wp = cyl_x(-half, half, 0, 0, p.finished_od_max)
    return Part("capillary_dummy_rod", wp, "tubing", "fluidic", provisional=True,
                notes=f"V0 FIT-CHECK STAND-IN for the real capillary -- a solid rod at the conservative finished OD "
                      f"bound ({p.finished_od_max * 1e3:.0f} um), {p.capillary_total_length:.0f} mm long. Represents "
                      f"a commercially supplied tube or a safe dummy rod to be PURCHASED, never a printed fluid bore. "
                      f"Do not substitute this rod for the real capillary in any functional or pressurized test.")


def reconciled_visible_length(window_length, objective):
    """Option B reconciliation (docs/cooled_observed_length_decision.md, item 3 2026-11-17): the lid
    opening (lid_opening_length/width) is keyed to the separate `visible_length` design-target parameter,
    which does NOT auto-grow with `window_length` -- leaving the lid anchored to the old 27 mm default
    while the window below it gets bigger is exactly the inconsistency Option B exists to close. Returns
    the real, vignetting-corrected achievable scan length (`scan_limit_frame`) for this window_length and
    objective, to be passed back in as `visible_length` so the lid opening grows to match what the window
    actually supports -- never left at its stale default."""
    p = Params.for_objective(objective, od_scenario="A", window_length=window_length)
    return max(p.scan_limit_frame, 0.1)


def v0_parts(path="B", window_variant="baseline_30mm", objective="10x", tec_module="array", interposer=False):
    """Full V0 part list: authoritative geometry, unmodified, with the capillary bore swapped for the
    purchase-only dummy rod above. Every other classification (print / purchase / machine / blocked) is
    informational (v0_classification.TABLE), not a geometry change -- a BLOCKED part's envelope is still
    exported so the fit-check assembly is complete; the manifest is what tells the builder not to print or
    install it as functional.

    tec_module="single" (the real 40x40x3.81 mm Tark module) needs no cooled_length override -- it fits
    the same default rail length as "array" (see module docstring; this used to not be true for the
    previously-assumed, wrong HP-127 footprint).

    window_variant != "baseline_30mm" now automatically reconciles `visible_length` to the real achieved
    `scan_limit_frame` at that window_length/objective (see reconciled_visible_length() above) instead of
    leaving it at the stale 27 mm default -- this is the fix item 3 (2026-11-17) asked for, applied for
    every non-baseline window variant, not just a one-off V0.1 special case.

    interposer=True (added 2026-11-17) turns on the PROVISIONAL Path A monolithic T-spreader
    (parameters.py's path_a_interposer_thickness; see docs/path_a_interposer_review.md). Only valid with
    path="A" (T1) and tec_module="single" (HP127_single) -- Params.__post_init__ already enforces this,
    but the error is raised here too with the V0-specific argument names so it is legible without reading
    parameters.py first."""
    if path not in PATHS:
        raise ValueError(f"path must be one of {sorted(PATHS)}")
    if window_variant not in WINDOW_VARIANTS:
        raise ValueError(f"window_variant must be one of {sorted(WINDOW_VARIANTS)}")
    if tec_module not in TEC_MODULES:
        raise ValueError(f"tec_module must be one of {sorted(TEC_MODULES)}")
    if interposer and (path != "A" or tec_module != "single"):
        raise ValueError("interposer=True requires path='A' and tec_module='single' (the Path A interposer "
                         "targets the single HP127_single/Tark module under the T1 topology; see "
                         "docs/path_a_interposer_review.md)")
    window_length = WINDOW_VARIANTS[window_variant]
    kw = dict(od_scenario="A", thermal_topology=PATHS[path], window_length=window_length, tec_module=TEC_MODULES[tec_module])
    if window_variant != "baseline_30mm":
        kw["visible_length"] = reconciled_visible_length(window_length, objective)
    if interposer:
        kw["path_a_interposer_thickness"] = 3.0   # the submitted concept's own SPREADER_THICKNESS
        # This is a V0 nonpressurized fit-check option, not a functional Rev A
        # pressure/dry-gas gland design. Keep the actual PT100 rail pockets fixed.
        kw["pt100_v0_exit_drop_mm"] = 3.0
    p = Params.for_objective(objective, **kw)
    parts = [x for x in A.build_parts(p) if x.name not in ("capillary_silica", "capillary_coating")]
    if interposer and window_variant == "extended_50mm":
        # V0-ONLY alternative to an integrated 0.646-mm cap above the cover
        # pocket, which failed independent FDM minimum-wall verification.
        # Removing the lip produces a robust OPEN-TOP, NONRETENTIVE inspection
        # ring: it keeps the original outer envelope and capillary datum but
        # CANNOT retain/pressure-seal an optical cover. V1 requires a separately
        # engineered glass-retaining mechanism; never present this as that design.
        for i, item in enumerate(parts):
            if item.name == "retaining_frame":
                cx = p.window_length / 2 + p.cover_margin
                cy = p.frame_opening_width / 2 + p.cover_margin
                open_pocket = box(-cx - 0.1, cx + 0.1, -cy - 0.1, cy + 0.1,
                                  p.z_cover_top - 0.02, p.z_frame_top + 0.2)
                parts[i] = Part("retaining_frame", item.wp.cut(open_pocket),
                                item.material, item.role, transparent=item.transparent,
                                provisional=True,
                                notes="V0 OPEN-TOP INSPECTION RING ONLY. No cover retention, "
                                      "gasket, preload or pressure function; original Rev A "
                                      "retaining-frame geometry remains unresolved for V1.")
                break
        else:
            raise RuntimeError("V0 open-top inspection frame: retaining_frame not found")
    parts.append(capillary_dummy_rod(p))
    missing, _extra = C.audit_coverage([x.name for x in parts if x.name != "capillary_dummy_rod"])
    assert not missing, f"v0_classification.TABLE is missing: {missing} -- classify before exporting a V0 package"
    return p, parts


def config_tag(path, window_variant, tec_module="array", interposer=False):
    base = f"path{path}_{PATHS[path]}_{window_variant}"
    tag = base if tec_module == "array" else f"{base}_tec-{tec_module}"
    return f"{tag}_interposer" if interposer else tag


def export_v0(path="B", window_variant="baseline_30mm", objective="10x", out=OUT, tec_module="array", interposer=False):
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
    p, parts = v0_parts(path, window_variant, objective, tec_module, interposer)
    tag = config_tag(path, window_variant, tec_module, interposer)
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
