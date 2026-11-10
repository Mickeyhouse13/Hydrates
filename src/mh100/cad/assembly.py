"""Phase 3 assembly: build all parts, check interference and the objective envelope, export STEP/STL.

Checks (all executed on the real solids):
  * pairwise interference (intersection volume > tol) among all physical parts
  * objective cone: marginal-ray cone from the focus (NA 0.65, conservative air cone) must not cut any non-optical part
  * objective collision envelope: a 31 mm cylinder above the front-lens plane (cover top + min WD) swept over the visible length
    must not touch any part
"""
from __future__ import annotations

import itertools
import math
import pathlib

import cadquery as cq

from mh100.calculations import optics as o
from . import base, cooling_block, cartridge, capillary, optical_window, enclosure, supports, sensors, penetrations, seals, imaging
from .common import Part, overlap_volume
from .parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs" / "cad"
INTERFERENCE_TOL_MM3 = 1e-4


def build_parts(p: Params) -> list[Part]:
    parts: list[Part] = []
    for mod in (base, cooling_block, cartridge, capillary, optical_window, supports, enclosure, sensors, penetrations, seals, imaging):
        parts += mod.build(p)
    names = [x.name for x in parts]
    assert len(names) == len(set(names)), "duplicate part names"
    return parts


def _bb_overlap(a, b, tol=1e-6):
    return not (a[1] <= b[0] + tol or b[1] <= a[0] + tol or a[3] <= b[2] + tol or b[3] <= a[2] + tol or a[5] <= b[4] + tol or b[5] <= a[4] + tol)


def interference(parts: list[Part], tol=INTERFERENCE_TOL_MM3):
    """List of (a, b, overlap_mm3) for physical parts whose solids overlap."""
    bad = []
    bbs = {x.name: x.bbox() for x in parts}
    for a, b in itertools.combinations(parts, 2):
        if not _bb_overlap(bbs[a.name], bbs[b.name]):
            continue
        v = overlap_volume(a.wp, b.wp)
        if v > tol:
            bad.append((a.name, b.name, v))
    return bad


def objective_cone(p: Params, x_focus=0.0, height_above_focus=None):
    """Conservative air cone from the focus (apex at capillary centreline) up to the front-lens plane."""
    h = height_above_focus if height_above_focus is not None else p.z_front_lens
    na = p.obj_na
    r = h * math.tan(math.asin(na))
    return cq.Workplane("XY").add(cq.Solid.makeCone(0.0, r, h, pnt=cq.Vector(x_focus, 0, 0), dir=cq.Vector(0, 0, 1)))


def cone_vignetting(p: Params, parts: list[Part], x_positions=None):
    """Parts (excluding optical-path glass) that intersect the objective cone at any scan position."""
    xs = x_positions if x_positions is not None else (-p.visible_length / 2, 0.0, p.visible_length / 2)
    hits = {}
    for x in xs:
        cone = objective_cone(p, x)
        for part in parts:
            if part.transparent or part.role in ("reference", "imaging"):
                continue
            v = overlap_volume(cone, part.wp)
            if v > INTERFERENCE_TOL_MM3:
                hits[part.name] = max(hits.get(part.name, 0.0), v)
    return hits


def barrel_envelope(p: Params, margin=None, step_mm=3.0):
    """Swept STEPPED objective envelope (published drawing profile) over the visible length, front plane lowered by `margin`."""
    m = p.obj_margin if margin is None else margin
    z0 = p.z_front_lens - m
    x_lo, x_hi = -p.visible_length / 2, p.visible_length / 2
    n = max(2, int(math.ceil((x_hi - x_lo) / step_mm)) + 1)
    env = None
    for i in range(n):
        x = x_lo + (x_hi - x_lo) * i / (n - 1)
        solid = imaging.objective_solid(z0, x, p.objective_profile)
        env = solid if env is None else env.union(solid)
    return env


def barrel_collisions(p: Params, parts: list[Part], margin=None):
    """Parts that enter the swept stepped objective envelope (front plane = cover top + WD - margin), over the visible length."""
    env = barrel_envelope(p, margin)
    hits = {}
    for part in parts:
        if part.role == "imaging":
            continue
        v = overlap_volume(env, part.wp)
        if v > INTERFERENCE_TOL_MM3:
            hits[part.name] = v
    return hits


def clearance_summary(p: Params, parts: list[Part]):
    zmax_in_footprint = 0.0
    R = p.obj_barrel_d / 2
    for part in parts:
        if part.role == "imaging":
            continue
        b = part.bbox()
        if b[0] < p.visible_length / 2 + R and b[1] > -p.visible_length / 2 - R and b[2] < R and b[3] > -R:
            zmax_in_footprint = max(zmax_in_footprint, b[5])
    return {"z_front_lens": p.z_front_lens, "z_highest_in_footprint": zmax_in_footprint,
            "margin_to_front_plane": p.z_front_lens - zmax_in_footprint, "required_margin_placeholder": p.obj_margin,
            "total_glass_in_path_mm": p.total_glass_in_path, "collar_range_mm": o.OBJ_COVER_RANGE_MM}


def assemble(parts: list[Part]) -> cq.Assembly:
    asm = cq.Assembly(name="MH-100_RevA")
    for x in parts:
        r, g, b = x.color
        asm.add(x.wp, name=x.name, color=cq.Color(r, g, b, x.alpha))
    return asm


def export(p: Params, parts: list[Part], tag="") -> dict:
    step, stl = OUT / "step", OUT / "stl"
    step.mkdir(parents=True, exist_ok=True)
    stl.mkdir(parents=True, exist_ok=True)
    sfx = f"_{tag}" if tag else ""
    assemble(parts).save(str(step / f"MH100_RevA_assembly{sfx}.step"))
    comp = cq.Workplane("XY")
    for x in parts:
        cq.exporters.export(x.wp, str(step / f"{x.name}{sfx}.step"))
        cq.exporters.export(x.wp, str(stl / f"{x.name}{sfx}.stl"), tolerance=0.01, angularTolerance=0.1)
    compound = cq.Compound.makeCompound([x.wp.val() for x in parts])
    cq.exporters.export(cq.Workplane("XY").add(compound), str(stl / f"MH100_RevA_all{sfx}.stl"), tolerance=0.02, angularTolerance=0.15)
    return {"step_dir": str(step), "stl_dir": str(stl), "n_parts": len(parts)}


def schedule(p: Params, parts: list[Part]):
    rows = []
    for x in parts:
        b = x.bbox()
        rows.append({"part": x.name, "role": x.role, "material": x.material, "x_mm": round(b[1] - b[0], 3), "y_mm": round(b[3] - b[2], 3),
                     "z_mm": round(b[5] - b[4], 3), "volume_mm3": round(x.volume, 3), "provisional": x.provisional, "notes": x.notes})
    return rows
