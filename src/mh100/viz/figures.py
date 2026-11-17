"""The six design-review figures, rendered from the committed STEP geometry (see build_renderings.py)."""
from __future__ import annotations

import math
import os
import pathlib

import numpy as np

from mh100.cad.parameters import Params
from . import annot as an, meshes as M, raster as R, schedule as S

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs" / "renderings"
SIZE = (2000, 1250)
PRESENTATION_SIZE = (3840, 2160)   # 4K target for photorealistic presentation views only (see docs/rendering_index.md)
P10 = Params.for_objective("10x")
P50 = Params.for_objective("50x")
SS = int(os.environ.get("MH100_SS", "2"))


def _paths(stem):
    OUT.mkdir(parents=True, exist_ok=True)
    return OUT / f"{stem}.png", OUT / f"{stem}.pdf"


def iso_camera(points, az_deg=-52.0, el_deg=30.0, size=SIZE, fov=24.0, margin=120, shift=(0, 0)):
    az, el = math.radians(az_deg), math.radians(el_deg)
    d = np.array([math.cos(el) * math.sin(az) * -1, math.cos(el) * math.cos(az) * -1, math.sin(el)])      # eye direction from the target
    ctr = (points.min(0) + points.max(0)) / 2
    cam = R.Camera("persp", ctr + d * 600, ctr, size=size, fov_deg=fov)
    cam.eye = ctr + d * 600
    return R.fit_camera(cam, points, margin_px=margin, shift=shift)


def centre(live, name):
    b = live[name].bbox()
    return np.array([(b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2])


def top_point(live, name):
    b = live[name].bbox()
    return np.array([(b[0] + b[1]) / 2, (b[2] + b[3]) / 2, b[5]])


FIG1_NOTE = "From the committed STEP parts: scenario A (363 um coated OD), 10x MPlanN, T2 cartridge. Capillary to scale. Placeholder envelopes: fittings, tee, plates, TEC, leads, manifold."


def fig1(variant="main"):
    live = M.part_meta(P10)
    alpha = {"enclosure_lid": 0.28, "lid_port_insert_10x": 0.28, "enclosure_window": 0.25}
    hide = ("objective_10x_envelope",)
    stem, title = "fig01_assembly_isometric", "Figure 1 - MH-100 Rev A: fully assembled reactor (optical lid partly transparent)"
    if variant == "hidden_lid":
        hide = hide + ("enclosure_lid", "lid_port_insert_10x", "enclosure_window", "lid_gasket", "notch_seal_upper_inlet", "notch_seal_upper_outlet")
        stem, title = "fig01b_assembly_lid_removed", "Figure 1b - lid and insert removed: retaining frame, cover glass, capillary visible"
    if variant == "unlabeled":
        stem, title = "fig01d_assembly_unlabeled", None
    if variant == "transparent":
        alpha = {"enclosure_lid": 0.10, "lid_port_insert_10x": 0.10, "enclosure_window": 0.10, "enclosure_shell": 0.12}
        stem, title = "fig01c_assembly_transparent_enclosure", "Figure 1c - transparent enclosure: cold stack, cartridge and insulation inside the sealed shell"
    ms = M.build_meshes(P10, "scenarioA", alpha_override=alpha, hide=hide)
    pts = np.vstack([m.V for m in ms])
    cam = iso_camera(pts, az_deg=-36, el_deg=27, margin=(60 if variant == 'unlabeled' else 215), shift=(0, 0 if variant == 'unlabeled' else 40), size=((2000, 1050) if variant == 'unlabeled' else SIZE))
    img = R.render(cam, ms, ss=SS)

    def draw(ax, cam):
        W, H = cam.size
        b = live["base"].bbox()
        an.dim3d(ax, cam, (-60, -35, -26.5), (60, -35, -26.5), "base 120 mm", off=(0, -22, 0))
        an.dim3d(ax, cam, (60, -35, -26.5), (60, 35, -26.5), "70 mm", off=(20, 0, 0))
        an.dim3d(ax, cam, (-100, 0, 0), (100, 0, 0), "capillary 200 mm", off=(0, 0, 40), fs=7.2)
        an.dim3d(ax, cam, (-25, 0, 3.4), (25, 0, 3.4), "50 mm cooled section", off=(0, 0, 22), fs=7.2)
        an.dim3d(ax, cam, (-15, 0, 3.4), (15, 0, 3.4), "30 mm opening", off=(0, 0, 8), fs=7.0, color="#a02020")
        items = [
            (top_point(live, "enclosure_lid") + np.array([22, 8, 0]) if variant != "hidden_lid" else top_point(live, "optical_cover"), "optical lid + 10x port insert + window" if variant != "hidden_lid" else "cover glass + retaining frame (lid removed)"),
            (centre(live, "capillary_silica") + np.array([-75, 0, 0]), "removable capillary cartridge (0.36 mm)"),
            (centre(live, "cold_rail"), "cold copper rail (50 mm cooled)"),
            (top_point(live, "base") + np.array([-48, -30, 0]), "structural base 120 x 70 x 8 mm"),
            (centre(live, "methane_feed_stub") + np.array([0, 10, 0]), "CH4 feed to the tee"),
            (centre(live, "water_feed_stub") + np.array([0, -10, 0]), "water feed to the tee"),
            (centre(live, "pressure_transducer_upstream"), "upstream pressure transducer"),
            (centre(live, "pressure_transducer_downstream"), "downstream pressure transducer"),
            (centre(live, "warm_downstream_block"), "warm block and line to the BPR"),
            (centre(live, "external_coolant_manifold"), "coolant manifold (envelope)"),
            (centre(live, "purge_inlet"), "dry-N2 purge inlet"),
        ]
        an.margin_callouts(ax, cam, items, W, H, top=120, bottom=70, col_w=300)
        ax.text(W - 24, H - 20, "dimensions in mm", fontsize=7, ha="right", color="#445566")

    png, pdf = _paths(stem)
    if variant == 'unlabeled':
        an.compose(img, cam, None, png, pdf, footer='MH-100 Rev A: CAD render from the committed STEP parts (10x, T2, scenario A); no annotations. Provisional design.')
    else:
        an.compose(img, cam, draw, png, pdf, title=title, subtitle=FIG1_NOTE)
    return png


# ---------------------------------------------------------------------------------------------------- Figure 2: exploded
Z = {"base": 0, "brackets": 0, "springs": 10, "coldplate": 20, "tec": 30, "rail": 40, "pt100": 40, "pt100cab": 40, "carriers": 40, "adjusters": 22, "posts": 20, "insulation": 62,
     "cover": 66, "frame": 58, "capillary": 76, "coating": 76, "shell": 92, "lid": 116, "insert": 130, "window": 140, "gasket": 108, "notch": 100, "purge": 92, "probe": 92,
     "fittings": 76, "tee": 76, "feeds": 76, "tap": 76, "transducers": 76, "warmblock": 76, "outlet": 76, "coolant": 20, "manifold": 20, "tecleads": 30, "objective": 150}
DX = {"brackets": None}


def exploded_offsets():
    off = {}
    for g in S.GROUPS:
        key, names = g[0], g[2]
        for n in names:
            dz = Z.get(key, 0)
            dx = dy = 0
            if key == "brackets":
                dx, dz = (-22 if "inlet" in n else 22), -8
            if key == "notch":
                dz = 100 if "lower" in n else 118
            if key in ("fittings", "tee", "feeds", "tap", "transducers", "warmblock", "outlet"):
                dx = 0
            off[n] = (dx, dy, dz)
    return off


def fig2():
    live = M.part_meta(P10)
    ms = M.build_meshes(P10, "scenarioA", offsets=exploded_offsets(), alpha_override={"enclosure_shell": 0.5, "enclosure_lid": 0.45, "lid_port_insert_10x": 0.45})
    pts = np.vstack([m.V for m in ms])
    Wc, Hc, Wi = 2300, 1300, 1700
    cam = iso_camera(pts, az_deg=-46, el_deg=24, margin=40, fov=18, shift=(0, 0), size=(Wi, Hc - 90))
    img = R.render(cam, ms, ss=SS)
    canvas = an.paste_panels([(img, 0, 90)], (Wc, Hc))
    cm = an.OffsetCam(cam, 0, 90)
    num = S.number_map()
    off = exploded_offsets()
    groups, missing = S.groups_of(set(live))
    assert not missing, missing
    colour = {S.FULL: "#2ca02c", S.PARAM: "#e6c200", S.PLACE: "#ff7f0e", S.NONE: "#d62728"}

    def draw(ax, _):
        import matplotlib.patches as mp
        items = []
        for g in groups:
            names = [n for n in g[2] if n in live]
            anchors = np.array([centre(live, n) + np.array(off[n]) for n in names])
            a = anchors[0] if len(anchors) == 1 else anchors[len(anchors) // 2]
            items.append((num[g[0]], a))
        an.numbered(ax, cm, items, Wi, Hc, top=120, bottom=60, pad=60, left_x=70, right_x=Wi - 70, fs=7.6)
        ax.plot([Wi + 10, Wi + 10], [100, Hc - 30], color="#aab4be", lw=0.8)
        ax.text(Wi + 40, 118, "Component schedule", fontsize=9, fontweight="bold", color="#102030")
        yy = 150
        for g in S.GROUPS:
            if g[0] not in {x[0] for x in groups}:
                continue
            ax.add_patch(mp.Circle((Wi + 52, yy - 4), 9, fc="#1f4e79", ec="white"))
            ax.text(Wi + 52, yy - 4, str(num[g[0]]), fontsize=6.4, color="white", ha="center", va="center", fontweight="bold")
            ax.add_patch(mp.Rectangle((Wi + 72, yy - 12), 14, 16, fc=colour[g[3]], ec="#333333", lw=0.5))
            ax.text(Wi + 96, yy - 4, g[1][:52], fontsize=6.9, va="center", color="#111111")
            yy += 25.6
        ly = Hc - 82
        ax.text(Wi + 40, ly - 14, "status colour:", fontsize=7.4, fontweight="bold")
        for k, (lab, key) in enumerate((("parametric, awaiting validation", S.PARAM), ("placeholder envelope", S.PLACE), ("not yet modelled: see schedule", S.NONE))):
            ax.add_patch(mp.Rectangle((Wi + 40, ly + k * 20 - 8), 14, 14, fc=colour[key], ec="#333333", lw=0.5))
            ax.text(Wi + 62, ly + k * 20 - 1, lab, fontsize=7.2, va="center")

    png, pdf = _paths("fig02_exploded_assembly")
    an.compose(canvas, None, draw, png, pdf, title="Figure 2 - Exploded engineering assembly (numbered, schedule at right)",
               subtitle="Vertical offsets only show the order of assembly; the capillary and fluid path are lifted as one unit; the objective envelope is a placeholder. No part is fully modelled.")
    return png


def ortho_cam(points, view, size, margin=40, center=None, scale=None, shift=(0, 0)):
    """view: 'xz' = looking along +Y (x right, z up); 'yz' = looking along +X (-y right, z up); 'xy' = plan view from above."""
    ctr = (points.min(0) + points.max(0)) / 2 if center is None else np.asarray(center, float)
    if view == "xz":
        cam = R.Camera("ortho", ctr + np.array([0, -1000.0, 0]), ctr, up=np.array([0, 0, 1.0]), size=size)
    elif view == "yz":
        cam = R.Camera("ortho", ctr + np.array([-1000.0, 0, 0]), ctr, up=np.array([0, 0, 1.0]), size=size)
    else:
        cam = R.Camera("ortho", ctr + np.array([0, 0, 1000.0]), ctr, up=np.array([0, 1.0, 0]), size=size)
    if scale is None:
        cam = R.fit_camera(cam, points, margin_px=margin, shift=shift)
    else:
        cam.scale, cam.center_px = scale, (size[0] / 2 + shift[0], size[1] / 2 + shift[1])
    return cam
