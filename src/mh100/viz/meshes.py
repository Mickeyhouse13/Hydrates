"""CAD -> triangle meshes. Geometry is read from the committed per-part STEP files (outputs/cad/step/<part>_<tag>.step), the authoritative CAD export; the live parametric build
only supplies the metadata (material, role, status notes) and is used as a fallback when a STEP file is missing."""
from __future__ import annotations

import pathlib

import numpy as np
import cadquery as cq

from mh100.cad import assembly as A
from mh100.cad.parameters import Params
from .raster import Mesh
from . import schedule as S

ROOT = pathlib.Path(__file__).resolve().parents[3]
STEP_DIR = ROOT / "outputs" / "cad" / "step"

# visualisation palette (rgb 0..1, alpha): distinct engineering materials; the CAD parts keep their own material names
PALETTE = {
    "aluminium": ((0.74, 0.76, 0.80), 1.0), "copper": ((0.85, 0.47, 0.27), 1.0), "stainless": ((0.58, 0.60, 0.64), 1.0), "peek": ((0.90, 0.74, 0.30), 1.0),
    "insulation": ((0.96, 0.89, 0.50), 1.0), "tec": ((0.17, 0.19, 0.27), 1.0), "fused_silica": ((0.10, 0.55, 0.95), 0.92), "teflon_af": ((0.93, 0.93, 0.93), 0.55),
    "optical_glass": ((0.55, 0.85, 1.00), 0.30), "enclosure_polymer": ((0.55, 0.80, 0.66), 1.0), "sensor": ((0.80, 0.15, 0.15), 1.0), "tubing": ((0.34, 0.36, 0.42), 1.0),
}


def part_meta(p: Params):
    return {x.name: x for x in A.build_parts(p)}


# Narrower than Part.provisional (59/61 parts carry that flag -- it means "preliminary design
# status", true of nearly the whole Rev A assembly). What the rendering must visually mark as
# a crude stand-in -- "do not represent as a completed engineering design" -- is the curated
# PLACEHOLDER-envelope class from schedule.py's own component schedule (S.PLACE): TEC modules,
# springs, cold plate, fittings, seals, the objective envelope, etc. PARAMETRIC parts (cold
# rail, capillary, enclosure shell...) are real dimensioned geometry awaiting validation, not
# placeholders, and are rendered normally.
PLACEHOLDER_PARTS = frozenset(n for g in S.GROUPS if g[3] == S.PLACE for n in g[2])


def _step_path(name, tag):
    return STEP_DIR / f"{name}_{tag}.step"


def load_shape(name, tag, live):
    f = _step_path(name, tag)
    if f.exists():
        return cq.importers.importStep(str(f))
    return live[name].wp


def cut_half(wp, axis, value, keep_positive=True):
    """Remove the half-space on one side of the plane axis = value (exact boolean); returns None if nothing remains."""
    big = 2000.0
    lo, hi = (-big, value) if keep_positive else (value, big)
    dims = {"x": (lo, hi, -big, big, -big, big), "y": (-big, big, lo, hi, -big, big), "z": (-big, big, -big, big, lo, hi)}[axis]
    box = cq.Workplane("XY").box(dims[1] - dims[0], dims[3] - dims[2], dims[5] - dims[4], centered=False).translate((dims[0], dims[2], dims[4]))
    try:
        out = wp.cut(box)
        v = out.val()
        if v is None or v.Volume() < 1e-9:
            return None
        return out
    except Exception:
        return None


def clip_box(wp, x0, x1, y0, y1, z0, z1):
    box = cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))
    try:
        out = wp.intersect(box)
        v = out.val()
        return None if (v is None or v.Volume() < 1e-12) else out
    except Exception:
        return None


def tessellate(wp, color, alpha, name, tol=0.03, ang=0.25, plane=None, group="", outline=True, offset=(0.0, 0.0, 0.0), provisional=False):
    """Mesh of all faces with smooth vertex normals per CAD face. plane = (axis, value): faces lying on that plane are flagged as section caps.
    provisional=True (from meshes.PLACEHOLDER_PARTS, the schedule.py PLACE class): every triangle gets the same diagonal-hatch texture as a
    section cap, regardless of plane -- a whole-part visual marker so a placeholder/envelope (unselected hardware, unbuilt clamp bridge, etc.)
    is never rendered indistinguishably from finished, dimensioned geometry. Required by the engineering-integrity rule: never visually
    represent a placeholder as a completed design."""
    shape = wp.val()
    V, F, N, cap, fid = [], [], [], [], []
    base = 0
    for fi, face in enumerate(shape.Faces()):
        try:
            vs, ts = face.tessellate(tol, ang)
        except Exception:
            continue
        if not ts:
            continue
        P = np.array([[v.x, v.y, v.z] for v in vs], float)
        T = np.array(ts, int)
        if face.geomType() == "PLANE":
            fnorm = face.normalAt(face.Center())
            n = np.tile(np.array([fnorm.x, fnorm.y, fnorm.z]), (len(P), 1))
        else:
            n = np.zeros_like(P)
            ok = True
            for i, pt in enumerate(P):
                try:
                    nv = face.normalAt(cq.Vector(*pt))
                    n[i] = (nv.x, nv.y, nv.z)
                except Exception:
                    ok = False
                    break
            if not ok:                                   # fallback: area-weighted triangle normals
                a_, b_, c_ = P[T[:, 0]], P[T[:, 1]], P[T[:, 2]]
                fn = np.cross(b_ - a_, c_ - a_)
                n = np.zeros_like(P)
                for k in range(3):
                    np.add.at(n, T[:, k], fn)
                n = n / np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-12)
        is_cap = False
        if plane is not None and face.geomType() == "PLANE":
            ax, val = plane
            idx = "xyz".index(ax)
            c0 = face.Center()
            pos = (c0.x, c0.y, c0.z)[idx]
            nrm = face.normalAt(c0)
            nn = (nrm.x, nrm.y, nrm.z)[idx]
            is_cap = abs(pos - val) < 1e-4 and abs(abs(nn) - 1) < 1e-6
        V.append(P + np.array(offset))
        N.append(n)
        F.append(T + base)
        cap.append(np.full(len(T), is_cap))
        fid.append(np.full(len(T), fi, dtype=np.int32))
        base += len(P)
    if not V:
        return None
    cap_arr = np.concatenate(cap)
    if provisional:
        cap_arr = np.ones_like(cap_arr)
    return Mesh(name=name, V=np.vstack(V), F=np.vstack(F), N=np.vstack(N), color=color, alpha=alpha, cap=cap_arr, fid=np.concatenate(fid), group=group, outline=outline, provisional=provisional)


def tol_for(x):
    b = x.bbox()
    smallest = min(b[1] - b[0], b[3] - b[2], b[5] - b[4])
    return 0.004 if smallest < 1.0 else (0.015 if smallest < 4 else 0.04)


def build_meshes(p: Params, tag="scenarioA", alpha_override=None, hide=(), cut=None, offsets=None, clip=None, tol_scale=1.0, color_override=None, exclude_prefix=()):
    """Meshes of the whole assembly. cut = (axis, value, keep_positive); offsets = {part: (dx, dy, dz)} for exploded views; alpha_override = {part-or-material: alpha}."""
    live = part_meta(p)
    out = []
    for name, x in live.items():
        if name in hide or any(name.startswith(h) for h in exclude_prefix):
            continue
        wp = load_shape(name, tag, live)
        if clip:
            wp = clip_box(wp, *clip)
            if wp is None:
                continue
        plane = None
        if cut:
            wp = cut_half(wp, cut[0], cut[1], cut[2])
            if wp is None:
                continue
            plane = (cut[0], cut[1])
        col, al = PALETTE.get(x.material, ((0.6, 0.6, 0.6), 1.0))
        if alpha_override:
            al = alpha_override.get(name, alpha_override.get(x.material, al))
        if color_override and name in color_override:
            col = color_override[name]
        off = offsets.get(name, (0, 0, 0)) if offsets else (0, 0, 0)
        m = tessellate(wp, col, al, name, tol=tol_for(x) * tol_scale, plane=plane, offset=off, outline=True, provisional=(name in PLACEHOLDER_PARTS))
        if m is not None:
            out.append(m)
    return out
