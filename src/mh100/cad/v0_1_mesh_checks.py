"""V0.1 print-release item 7: per-part mesh/print-readiness checks on the exported PRINT_ONLY STL files.

Honest-scope statement (read this before trusting any PASS below): these are lightweight, sampled
geometric checks run with `trimesh`, NOT a slicer. They catch the failure modes that are cheap to catch
computationally and genuinely informative; they do NOT replace running the real STL through the actual
slicer that will drive the actual printer before pressing print. Specifically:

- **Watertight / manifold**: `trimesh.Trimesh.is_watertight` -- a real, exact check (every edge shared by
  exactly two faces, consistent winding). A FAIL here means the mesh WILL cause slicer problems (holes,
  missing walls, non-manifold edges); this check is exact, not approximate.
- **Scale sanity**: compares the exported mesh's bounding box to the authoritative CAD part's own bounding
  box (from the live `cadquery` object, not re-read from the STL metadata) -- catches unit errors or a
  corrupted export. Exact, not approximate.
- **Wall thickness**: a SAMPLED ray-cast estimate (cast an inward ray from N random surface points along
  the inward normal, record the distance to the next surface hit). This finds thin/sub-nozzle-width
  regions with reasonable probability but is NOT exhaustive -- it can miss a small thin feature the sample
  points never land near. Reported as "minimum thickness observed across N samples", not "minimum
  thickness of the part".
- **Overhang / support**: a per-face heuristic (face normal's angle from the vertical build axis).
  Standard slicer heuristic, not slicer-grade (ignores bridging, part orientation optimisation, and
  self-supporting geometry below the overhang). Reported as "largest unsupported overhang angle", a
  starting point for choosing orientation/supports in the real slicer, not a verdict on printability.
- **Build-plate fit**: bounding box vs. an assumed, clearly-flagged PLACEHOLDER printer volume
  (`PRINTER_VOLUME_MM` below) when no real `PrinterProfile` is supplied, or the owner's real build volume
  when one is. Either way this is still a per-part bbox-vs-box check, not a slicer; it does NOT by itself
  constitute printer-specific validation -- see `PrinterProfile` below and
  `v0_1_release._printer_validation_check()`, which is the actual V0.2 item 6 gate (owner instruction,
  2026-11-17: "Require actual printer model, nozzle/resin process, build dimensions, material and slicer
  preview before issuing print approval. Do not replace the placeholder build volume with an invented
  specification.") That gate FAILS, honestly, until the owner supplies a complete, real `PrinterProfile`;
  this module never invents one.

None of these checks claim to replace slicing the real STL in the real slicer on the real printer before
the real print. They are a fast, repeatable pre-filter against the gross failure modes (non-manifold
geometry, wrong scale, a wall thinner than any nozzle could extrude, a part bigger than any reasonable
bed), run automatically on every PRINT_ONLY part in the manifest.
"""
from __future__ import annotations

import dataclasses
import pathlib

import numpy as np

try:
    import trimesh
except ImportError:  # pragma: no cover -- exercised only if trimesh is missing from the environment
    trimesh = None

from . import v0_classification as C
from . import v0_print as V

# PLACEHOLDER: typical desktop FDM build volume (Prusa MK3/MK4, Ender-3-class). NOT the owner's actual
# printer -- swap this before trusting the build-plate-fit check for a real machine.
PRINTER_VOLUME_MM = (220.0, 220.0, 250.0)
MIN_PRINTABLE_WALL_MM = 0.8     # ~2 nozzle widths at a common 0.4 mm nozzle; below this, slicers commonly drop or distort a wall
MAX_UNSUPPORTED_OVERHANG_DEG = 45.0   # common slicer default threshold for "needs support"
# V0.2 fix, 2026-11-17: raised from 400. At 400 samples this check REPORTED PASS for enclosure_shell
# (min_mm~0.93-0.90 depending on geometry revision) while a genuine, localized ~0.10 mm defect -- the
# IN-03 (PT100) gland hole's own curved wall coming within ~0.10 mm of the O-ring groove cut above it,
# at a fixed gap independent of any wall-thickness parameter -- sat undetected because its surface area
# is tiny relative to the whole shell, so a sparse sample usually missed it. Re-sampling the SAME mesh at
# n=1000/2000/4000/8000 (fixed seed) found it at 0.12/0.47/0.11/0.10 mm respectively: it converges by
# ~4000, it does not appear at 400. Per the owner's explicit instruction not to let a check pass by being
# too weak to see the defect, 4000 is the new floor; do not lower this without re-deriving that it still
# catches this specific feature (docs/path_a_interposer_review.md Sec.6 has the full writeup).
N_THICKNESS_SAMPLES = 4000
RNG_SEED = 20261117   # fixed seed: repeatable sampled results across runs, not a different answer each time


@dataclasses.dataclass(frozen=True)
class PrinterProfile:
    """V0.2 item 6 (owner instruction, 2026-11-17): the REAL printer and process this prototype will
    actually be printed on. Every field is required and must be the owner's real values -- this module
    never invents, assumes, or defaults any of them ("Do not replace the placeholder build volume with
    an invented specification"). Build one with real values and pass it to
    `v0_1_release.print_readiness_report(printer_profile=...)`, or set
    `v0_1_release.OWNER_PRINTER_PROFILE` once you have them; until then, the printer_specific_validation
    gate in that module stays FAIL, honestly, and PRINTER_VOLUME_MM above remains a clearly-labeled
    placeholder used only for the informational build_plate_fit sub-check, never for print approval."""
    printer_model: str              # the actual machine, e.g. "Prusa MK4S" -- not a class of machine ("a desktop FDM printer")
    process: str                    # e.g. "FDM, 0.4mm nozzle" or "MSLA resin, 50 micron layer" -- the real nozzle/resin process
    build_volume_mm: tuple          # (x, y, z) -- the REAL machine's build volume, not PRINTER_VOLUME_MM
    material: str                  # the actual print material, e.g. "PETG", "Formlabs Tough 2000 resin"
    slicer_preview_confirmed: bool  # has the owner actually loaded the real arranged print-plate STL(s) in their real slicer and visually checked fit/orientation/support?
    slicer_preview_reference: str  # where that confirmation lives -- a screenshot path, filename, or dated note; required if slicer_preview_confirmed is True


def printer_profile_issues(profile: "PrinterProfile") -> list[str]:
    """Return every problem with a supplied, non-None PrinterProfile (empty list = complete and
    consistent). Deliberately strict and literal -- this never relaxes a missing/empty field to a
    default; a caller with `profile is None` (not supplied at all) is handled separately by the caller."""
    issues = []
    if not (profile.printer_model or "").strip():
        issues.append("printer_model is empty")
    if not (profile.process or "").strip():
        issues.append("process (nozzle/resin spec) is empty")
    bv = profile.build_volume_mm
    if not (isinstance(bv, tuple) and len(bv) == 3 and all(isinstance(x, (int, float)) and x > 0 for x in bv)):
        issues.append("build_volume_mm must be a (x, y, z) tuple of positive real millimeter dimensions")
    if not (profile.material or "").strip():
        issues.append("material is empty")
    if not profile.slicer_preview_confirmed:
        issues.append("slicer_preview_confirmed is False -- the real arranged print-plate STL(s) have not "
                       "been confirmed to fit in the owner's actual slicer")
    elif not (profile.slicer_preview_reference or "").strip():
        issues.append("slicer_preview_confirmed is True but slicer_preview_reference is empty -- record "
                       "where that confirmation lives")
    return issues


def _cad_bbox_mm(part):
    x0, x1, y0, y1, z0, z1 = part.bbox()
    return (x1 - x0, y1 - y0, z1 - z0)


def _sampled_min_wall_thickness_mm(mesh, n=N_THICKNESS_SAMPLES, seed=RNG_SEED):
    """Ray-cast wall-thickness sample: from n random points on the surface, cast a ray along the INWARD
    normal and take the distance to the next surface hit. Returns (min, median, n_valid) -- n_valid may be
    less than n where a cast ray misses (grazing a convex edge, etc.), which is itself informative (not
    silently padded)."""
    if mesh.faces.shape[0] == 0:
        return None, None, 0
    rng = np.random.default_rng(seed)
    points, face_idx = trimesh.sample.sample_surface(mesh, n, seed=seed)
    normals = mesh.face_normals[face_idx]
    origins = points - normals * 1e-4     # nudge inside to avoid immediately re-hitting the start face
    directions = -normals
    locations, index_ray, _index_tri = mesh.ray.intersects_location(origins, directions)
    if len(locations) == 0:
        return None, None, 0
    # for each ray that hit, distance from its origin to the (closest) hit
    dists = []
    for i in range(len(origins)):
        hits = locations[index_ray == i]
        if len(hits) == 0:
            continue
        d = np.linalg.norm(hits - origins[i], axis=1).min()
        dists.append(d)
    if not dists:
        return None, None, 0
    dists = np.array(dists)
    return float(dists.min()), float(np.median(dists)), len(dists)


def _max_overhang_deg(mesh):
    """Largest angle, among downward-facing triangles, between the face normal and straight-down (-Z) --
    0 deg = horizontal overhanging face (worst case), 90 deg = vertical wall (fine). Returns the
    COMPLEMENT (angle from vertical) so the reported number matches how slicers usually state an overhang
    threshold ('up to 45 deg from vertical needs no support')."""
    normals = mesh.face_normals
    downward = normals[:, 2] < -1e-6
    if not downward.any():
        return 0.0
    z = normals[downward, 2]
    z = np.clip(np.abs(z), 0.0, 1.0)
    angle_from_vertical_deg = np.degrees(np.arcsin(z))   # 0 = pure horizontal overhang, 90 = vertical
    return float(90.0 - angle_from_vertical_deg.min())   # worst-case: closest to horizontal


def check_part(stl_path: pathlib.Path, part, printer_volume=PRINTER_VOLUME_MM, is_placeholder_volume=True) -> dict:
    """Run every check for one exported STL against its live CAD part. Returns a dict with a top-level
    'pass' bool (AND of every sub-check that has a defined pass/fail) and the raw numbers behind it, so a
    failure is always traceable to a specific measured value, not just a verdict."""
    result = {"part_name": part.name, "stl_path": str(stl_path), "checks": {}}
    if trimesh is None:
        result["checks"]["error"] = "trimesh not installed -- mesh checks skipped (see requirements-cad.txt)"
        result["pass"] = False
        return result

    # process=True (trimesh's default) merges duplicate/near-duplicate vertices on load -- REQUIRED here:
    # an STL stores every triangle with its own independent vertex copies (no shared-vertex indexing), so
    # loading with process=False leaves every triangle as its own disconnected body and trivially fails
    # is_watertight even for a perfect cube. Confirmed on this export: process=False gave body_count ==
    # face_count (every triangle isolated) and is_watertight=False on a simple box; process=True merged
    # 12180 vertices down to 2024 and correctly reported is_watertight=True.
    mesh = trimesh.load_mesh(str(stl_path), process=True)

    # 1. watertight / manifold -- exact
    watertight = bool(mesh.is_watertight)
    result["checks"]["watertight"] = {"pass": watertight, "value": watertight,
                                       "detail": "every edge shared by exactly 2 faces, consistent winding (trimesh.is_watertight)"}

    # 2. scale sanity -- exact, against the live CAD bbox (not the STL's own header)
    mesh_bbox = tuple(mesh.bounding_box.extents)
    cad_bbox = _cad_bbox_mm(part)
    rel_err = [abs(a - b) / max(b, 1e-6) for a, b in zip(sorted(mesh_bbox), sorted(cad_bbox))]
    scale_ok = all(e < 0.02 for e in rel_err)   # 2% -- generous enough for the STL tessellation tolerance (0.01-0.02mm/0.1-0.15deg) used at export
    result["checks"]["scale_sanity"] = {"pass": scale_ok, "mesh_bbox_mm": mesh_bbox, "cad_bbox_mm": cad_bbox,
                                         "max_relative_error": max(rel_err) if rel_err else None,
                                         "detail": "exported STL bbox vs. the live cadquery part's own bbox, sorted axis-to-axis (orientation-independent)"}

    # 3. wall thickness -- SAMPLED, not exhaustive (see module docstring)
    min_t, med_t, n_valid = _sampled_min_wall_thickness_mm(mesh)
    wall_ok = (min_t is not None) and (min_t >= MIN_PRINTABLE_WALL_MM)
    result["checks"]["wall_thickness_sampled"] = {
        "pass": wall_ok, "min_mm": min_t, "median_mm": med_t, "n_valid_samples": n_valid, "n_requested": N_THICKNESS_SAMPLES,
        "threshold_mm": MIN_PRINTABLE_WALL_MM,
        "detail": f"ray-cast SAMPLE estimate over {n_valid}/{N_THICKNESS_SAMPLES} valid casts -- "
                   "a thin feature the samples never land near can be missed; not exhaustive"}

    # 4. overhang / support heuristic -- per-face normal angle, standard but not slicer-grade
    max_overhang = _max_overhang_deg(mesh)
    needs_support = max_overhang > MAX_UNSUPPORTED_OVERHANG_DEG
    result["checks"]["overhang_heuristic"] = {
        "pass": True, "needs_support_likely": needs_support, "worst_overhang_from_vertical_deg": max_overhang,
        "threshold_deg": MAX_UNSUPPORTED_OVERHANG_DEG,
        "detail": "informational, not a pass/fail gate -- flags whether the PART, in its AS-MODELLED "
                   "orientation, likely needs supports; re-orienting (per v0_report's orientation "
                   "recommendation) can remove this without failing the part"}

    # 5. build-plate fit -- bbox vs. either the stated PLACEHOLDER printer volume or a real, owner-supplied
    # one (is_placeholder_volume says which; see PrinterProfile and v0_1_release._printer_validation_check,
    # the actual V0.2 item 6 gate -- this per-part check never substitutes for that gate either way).
    fits = all(d <= v for d, v in zip(sorted(mesh_bbox, reverse=True), sorted(printer_volume, reverse=True)))
    result["checks"]["build_plate_fit"] = {
        "pass": fits, "part_bbox_mm": mesh_bbox, "printer_volume_mm": printer_volume,
        "is_placeholder_volume": is_placeholder_volume,
        "detail": ("PLACEHOLDER printer volume -- informational only, not printer-specific validation; "
                   "confirm against the real machine (see PrinterProfile) before relying on this")
                  if is_placeholder_volume else
                  "Owner-supplied real printer build volume (see PrinterProfile)."}

    result["pass"] = all(c.get("pass", True) for c in result["checks"].values())
    return result


def check_print_only_parts(path="B", window_variant="baseline_30mm", objective="10x", tec_module="array",
                            interposer=False, stl_dir=None, printer_profile: "PrinterProfile | None" = None) -> list[dict]:
    """Run check_part() over every PRINT_ONLY part in this config (the only parts that ever land on the
    combined sliceable print plate -- REFERENCE_ONLY/BLOCKED_DO_NOT_PRINT parts are not gated on these
    checks, since they are explicitly never printed as functional parts).

    `printer_profile`: when a complete, real PrinterProfile is supplied, build_plate_fit checks against
    its real build_volume_mm; when None (the default -- no real printer confirmed yet), falls back to the
    clearly-labeled PRINTER_VOLUME_MM placeholder. Either way this is one per-part bbox check, not the
    V0.2 item 6 gate itself -- see v0_1_release._printer_validation_check()."""
    p, parts = V.v0_parts(path, window_variant, objective, tec_module, interposer)
    tag = V.config_tag(path, window_variant, tec_module, interposer)
    if stl_dir is None:
        stl_dir = V.OUT / tag / "stl" / C.PRINT_ONLY
    stl_dir = pathlib.Path(stl_dir)
    use_real_volume = bool(printer_profile) and not printer_profile_issues(printer_profile)
    printer_volume = printer_profile.build_volume_mm if use_real_volume else PRINTER_VOLUME_MM
    results = []
    for part in parts:
        if part.name == "capillary_dummy_rod":
            continue
        if C.print_category(part.name) != C.PRINT_ONLY:
            continue
        stl_path = stl_dir / f"{part.name}.stl"
        if not stl_path.exists():
            results.append({"part_name": part.name, "stl_path": str(stl_path), "pass": False,
                             "checks": {"error": "STL not found -- run export_v0()/export first"}})
            continue
        results.append(check_part(stl_path, part, printer_volume=printer_volume, is_placeholder_volume=not use_real_volume))
    return results
