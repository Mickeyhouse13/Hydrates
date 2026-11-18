"""Visualization: isometric, plan, sectional (y=0 and x=0), exploded and detail views with per-material colours and
transparent optical parts. Software-rendered from the tessellated solids (matplotlib); not a CAD drawing."""
from __future__ import annotations

import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.collections import PolyCollection
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

import cadquery as cq
from .common import Part, box

PLOTS = pathlib.Path(__file__).resolve().parents[3] / "outputs" / "plots"

EXPLODE_DZ = {  # mm along +Z; grouped so the stack separates
    "enclosure_lid": 46, "enclosure_window": 46, "retaining_frame": 30, "optical_cover": 22,
    "capillary_silica": 12, "capillary_coating": 12, "cold_rail": 0, "pt100_inlet": 0, "pt100_mid": 0, "pt100_outlet": 0,
    "insulation_lateral": -4, "tec_module_1": -10, "tec_module_2": -10, "tec_module_3": -10, "tec_envelope_HP127_single": -10,
    "heat_rejection_block": -16, "insulation_plate": -22, "base": -32,
    "enclosure_shell": 14, "capillary_post_inlet": 4, "capillary_post_outlet": 4,
}


def _mesh(part, wp=None, tol=0.05):
    v, t = (wp or part.wp).val().tessellate(tol, 0.3)
    return [[(v[i].x, v[i].y, v[i].z) for i in tri] for tri in t]


def _draw(ax, parts, dz=None, section=None, tol=0.05, edge=True):
    allpts = []
    for part in parts:
        wp = part.wp
        if section is not None:
            try:
                wp = wp.intersect(section)
                if not wp.vals():
                    continue
            except Exception:
                continue
        tris = _mesh(part, wp, tol)
        off = (dz or {}).get(part.name, 0.0)
        tris = [[(x, y, z + off) for (x, y, z) in t] for t in tris]
        allpts += [pt for t in tris for pt in t]
        col = Poly3DCollection(tris, facecolor=part.color, alpha=part.alpha, edgecolor=(0, 0, 0, 0.25) if edge else "none", linewidths=0.15)
        ax.add_collection3d(col)
    return allpts


def _fit(ax, pts, pad=2.0, zscale=1.0):
    xs, ys, zs = zip(*pts)
    ax.set_xlim(min(xs) - pad, max(xs) + pad)
    ax.set_ylim(min(ys) - pad, max(ys) + pad)
    ax.set_zlim(min(zs) - pad, max(zs) + pad)
    ax.set_box_aspect((max(xs) - min(xs) + 2 * pad, max(ys) - min(ys) + 2 * pad, (max(zs) - min(zs) + 2 * pad) * zscale))
    ax.set_xlabel("X [mm] (flow ->)"); ax.set_ylabel("Y [mm]"); ax.set_zlabel("Z [mm]")


def _save(fig, name, tag):
    PLOTS.mkdir(parents=True, exist_ok=True)
    f = PLOTS / f"cad_{name}_{tag}.png"
    fig.savefig(f, dpi=160, bbox_inches="tight")
    plt.close(fig)
    return f


def _section2d(ax, parts, axis, xlim=None, zlim=None, tol=0.02):
    """Exact cross-section at the plane axis=0 (thin slab through the solids), drawn in 2D with equal aspect."""
    t = 0.01
    slab = box(-t, t, -400, 400, -100, 100) if axis == "x" else box(-400, 400, -t, t, -100, 100)
    for part in parts:
        try:
            wp = part.wp.intersect(slab)
            if not wp.vals():
                continue
            v, tr = wp.val().tessellate(tol, 0.3)
        except Exception:
            continue
        polys = [[((v[i].y if axis == "x" else v[i].x), v[i].z) for i in tri] for tri in tr]
        ax.add_collection(PolyCollection(polys, facecolor=part.color, alpha=min(1.0, part.alpha + 0.15), edgecolor="none", linewidths=0))
    ax.set_aspect("equal")
    ax.autoscale_view()
    if xlim:
        ax.set_xlim(*xlim)
    if zlim:
        ax.set_ylim(*zlim)
    ax.set_xlabel("Y [mm]" if axis == "x" else "X [mm] (flow ->)")
    ax.set_ylabel("Z [mm]")
    ax.grid(True, lw=0.3, alpha=0.5)


def render_all(p, parts: list[Part], tag=""):
    out = []
    title = f"MH-100 Rev A preliminary (OD scenario {p.od_scenario}; UNCONFIRMED, provisional)"
    # isometric
    fig = plt.figure(figsize=(11, 6)); ax = fig.add_subplot(111, projection="3d")
    pts = _draw(ax, parts); _fit(ax, pts, zscale=2.2); ax.view_init(24, -58); ax.set_title(title, fontsize=9)
    out.append(_save(fig, "isometric", tag))
    # plan
    fig = plt.figure(figsize=(11, 5)); ax = fig.add_subplot(111, projection="3d")
    pts = _draw(ax, parts, edge=False); _fit(ax, pts, zscale=0.01); ax.view_init(90, -90); ax.set_zticks([]); ax.set_title("Plan (top) view", fontsize=9)
    out.append(_save(fig, "plan", tag))
    # exact 2D sections (long axis, long axis zoom on the window stack, cross-section at x = 0)
    fig, ax = plt.subplots(figsize=(12, 3.2)); _section2d(ax, parts, "y"); ax.set_title("Section at y = 0 (long axis, equal aspect)", fontsize=9)
    out.append(_save(fig, "section_y0", tag))
    fig, ax = plt.subplots(figsize=(12, 4)); _section2d(ax, parts, "y", xlim=(-45, 45), zlim=(-26, 6))
    ax.set_title("Section at y = 0, window stack zoom (x +/-45 mm)", fontsize=9)
    out.append(_save(fig, "section_y0_zoom", tag))
    fig, ax = plt.subplots(figsize=(8, 4.5)); _section2d(ax, [q for q in parts if q.role != "reference"], "x", xlim=(-40, 40), zlim=(-26, 6))
    ax.set_title("Section at x = 0 (cross-section through the window stack, equal aspect)", fontsize=9)
    out.append(_save(fig, "section_x0", tag))
    # exploded
    fig = plt.figure(figsize=(11, 7)); ax = fig.add_subplot(111, projection="3d")
    pts = _draw(ax, [q for q in parts if q.name in EXPLODE_DZ or q.name.startswith("capillary_")], dz=EXPLODE_DZ)
    _fit(ax, pts, zscale=1.2); ax.view_init(22, -58); ax.set_title("Exploded stack (not to scale in Z separation)", fontsize=9)
    out.append(_save(fig, "exploded", tag))
    # detail: window region iso
    fig = plt.figure(figsize=(9, 6)); ax = fig.add_subplot(111, projection="3d")
    detail = [q for q in parts if q.name in ("base", "insulation_lateral", "insulation_plate", "cold_rail",
                                              "tec_module_1", "tec_module_2", "tec_module_3", "tec_envelope_HP127_single",
                                              "heat_rejection_block",
                                              "retaining_frame", "optical_cover", "capillary_silica", "capillary_coating", "enclosure_lid",
                                              "enclosure_window", "pt100_inlet", "pt100_mid", "pt100_outlet")]
    cutter = box(-45, 45, -40, 40, -100, 100)
    pts = _draw(ax, detail, section=cutter); _fit(ax, pts, zscale=1.0); ax.view_init(26, -50); ax.set_title("Detail: window stack (x within +/-45 mm)", fontsize=9)
    out.append(_save(fig, "detail_window", tag))
    return out
