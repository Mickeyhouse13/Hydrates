"""Figures 14-16: assembly-sequence and full-system views (views 16 and 18 of the rendering spec).
View 17 (overall experimental system with external hardware) is already covered by Figure 6
(system_diagram.py's P&ID-style schematic, which already includes every external item -- pumps,
BPR, DAQ, TEC controller, coolant pump/chiller, safety review) and needed no new figure.

Figure 14 (view 16) -- capillary removal / cartridge replacement sequence: four panels following
src/mh100/cad/replacement.py's own modelled procedure, plus the LIVE result of that module's
lift_sweep() interference check (not asserted from memory -- recomputed here from the same parts
this whole rendering pipeline builds).

Figure 15 (view 18) -- the full assembly with every service routed and labeled: closed configuration
(not exploded), at a wide enough angle to show both +Y (coolant, TEC power) and -Y (PT100, purge
inlet) service runs together with the fluidic path at both X ends. Uses the same numbered-callout +
schedule-legend technique as Figure 2's exploded view, grouped and colour-coded by subsystem
(fluidic/thermal/electrical/optical/structural) per the interactive-viewer grouping requirement.
"""
from __future__ import annotations

import numpy as np

from mh100.cad import replacement as RP
from . import annot as an, meshes as M, raster as R, schedule as S
from .figures import SIZE, SS, P10, _paths, centre, top_point, iso_camera

ALL_PARTS = frozenset(n for g in S.GROUPS for n in g[2])

# subsystem grouping for the colour-coded legend/callouts in fig15, keyed by schedule.py group key
SUBSYSTEM = {
    "base": "structural", "brackets": "structural", "posts": "structural", "carriers": "structural", "adjusters": "structural",
    "shell": "structural", "lid": "structural", "gasket": "structural", "notch": "structural",
    "springs": "thermal", "coldplate": "thermal", "tec": "thermal", "rail": "thermal", "insulation": "thermal",
    "coolant": "thermal", "manifold": "thermal", "tecleads": "electrical",
    "pt100": "electrical", "pt100cab": "electrical",
    "capillary": "fluidic", "coating": "fluidic", "fittings": "fluidic", "tee": "fluidic", "feeds": "fluidic",
    "tap": "fluidic", "transducers": "fluidic", "warmblock": "fluidic", "outlet": "fluidic",
    "cover": "optical", "frame": "optical", "insert": "optical", "window": "optical", "objective": "optical",
    "purge": "structural", "probe": "structural",
}
SUBSYSTEM_COLOR = {"fluidic": "#1f4e79", "thermal": "#c1440e", "electrical": "#7b3294", "optical": "#1b7837", "structural": "#555555"}


# ---------------------------------------------------------------------------------------------------- Figure 14 (view 16)
def fig14():
    live = M.part_meta(P10)
    parts = list(live.values())
    blocked = RP.lift_sweep(parts)
    W, H = 2000, 2100
    w_panel, h_panel = 1000, 620
    panels = []

    def render(hide=(), offsets=None, az=-50, el=24):
        ms = M.build_meshes(P10, "scenarioA", hide=hide, offsets=offsets)
        pts = np.vstack([m.V for m in ms])
        cam = iso_camera(pts, az_deg=az, el_deg=el, size=(w_panel, h_panel), margin=90)
        return cam, R.render(cam, ms, ss=SS)

    step1_hide = ()
    step2_hide = ("enclosure_lid", "enclosure_window")
    step3_hide = RP.REMOVED_FIRST
    lift_off = {n: (0, 0, 40.0) for n in RP.CARTRIDGE + tuple(n for n in live if n.startswith("cartridge_") or n in RP.CARTRIDGE_T2)}

    specs = [
        ("1. Lid + window removed", step2_hide, None),
        ("2. Retaining frame + cover removed (fittings still connected)", step3_hide, None),
        ("3. Fittings disconnected, cartridge lifted vertically", step3_hide, lift_off),
    ]
    cams = []
    y = 150
    ys = []
    for i, (label, hide, off) in enumerate(specs):
        cam, img = render(hide=hide, offsets=off)
        x = (i % 2) * w_panel
        yy = y + (i // 2) * (h_panel + 90)
        panels.append((img, x, yy))
        cams.append((an.OffsetCam(cam, x, yy), label, yy))

    canvas = an.paste_panels(panels, (W, H))

    def draw(ax, _):
        ax.text(24, 100, "Capillary cartridge replacement sequence (src/mh100/cad/replacement.py), rendered from the live CAD -- not a hand-drawn procedure.", fontsize=9, color="#102030", fontweight="bold")
        for cam, label, yy in cams:
            ax.text(cam.dx + 24, yy - 10, label, fontsize=8.5, color="#102030", fontweight="bold")
        yy = y + h_panel + 70
        ax.text(w_panel + 40, yy, "Full procedure (replacement.py.SEQUENCE):", fontsize=8.8, fontweight="bold", color="#102030")
        for i, step in enumerate(RP.SEQUENCE, start=1):
            yy += 28
            for j, w in enumerate(_wrap(f"{i}. {step}", 58)):
                ax.text(w_panel + 40, yy + j * 20, w, fontsize=7.6, color="#223344")
            yy += 20 * (len(_wrap(f"{i}. {step}", 58)) - 1)
        yy += 50
        if blocked:
            for j, w in enumerate(_wrap(f"LIVE CHECK (this build): lift_sweep() finds {len(blocked)} part(s) blocked -- NOT a clean vertical lift:", 58)):
                ax.text(w_panel + 40, yy + j * 20, w, fontsize=8.0, fontweight="bold", color="#a02020")
            yy += 20 * len(_wrap(f"LIVE CHECK (this build): lift_sweep() finds {len(blocked)} part(s) blocked -- NOT a clean vertical lift:", 58))
            for n, bl in blocked.items():
                ax.text(w_panel + 40, yy, f"  {n} blocked by: {', '.join(bl)}", fontsize=7.6, color="#a02020")
                yy += 22
        else:
            msg = "LIVE CHECK (this build): lift_sweep() returns no interference -- the cartridge lifts clear of every fixed part for a straight vertical lift. Hand access, tool clearance and seal release are NOT modelled."
            for j, w in enumerate(_wrap(msg, 58)):
                ax.text(w_panel + 40, yy + j * 20, w, fontsize=8.0, fontweight="bold", color="#0b6b2b")
            yy += 20 * len(_wrap(msg, 58))
        yy += 50
        for j, w in enumerate(_wrap("Step 3's panel shows the cartridge raised 40 mm for clarity (not to the full disengagement height); the "
                                      "sweep check itself uses each piece's own bounding box, not this fixed offset. Fasteners, unions and the gasket/seal release are concept-level, not designed.", 58)):
            ax.text(w_panel + 40, yy + j * 20, w, fontsize=7.6, color="#334455")

    png, pdf = _paths("fig14_capillary_replacement_sequence")
    an.compose(canvas, None, draw, png, pdf, title="Figure 14 - Capillary cartridge replacement sequence (view 16)",
               subtitle="Each panel is the live CAD with the stated parts hidden/offset -- not a mock-up. See the live interference check at right.")
    return png


def _wrap(text, width):
    import textwrap
    return textwrap.wrap(text, width) or [""]


# ---------------------------------------------------------------------------------------------------- Figure 15 (view 18)
def fig15():
    live = M.part_meta(P10)
    ms = M.build_meshes(P10, "scenarioA", alpha_override={"enclosure_lid": 0.22, "lid_port_insert_10x": 0.22, "enclosure_window": 0.2, "enclosure_shell": 0.22})
    pts = np.vstack([m.V for m in ms])
    Wc, Hc, Wi = 2500, 1500, 1850
    cam = iso_camera(pts, az_deg=-40, el_deg=24, size=(Wi, Hc - 90), margin=150, shift=(0, 10))
    img = R.render(cam, ms, ss=SS)
    canvas = an.paste_panels([(img, 0, 90)], (Wc, Hc))
    cm = an.OffsetCam(cam, 0, 90)
    num = S.number_map()
    groups, missing = S.groups_of(set(live))
    assert not missing, missing
    status_colour = {S.FULL: "#2ca02c", S.PARAM: "#e6c200", S.PLACE: "#ff7f0e", S.NONE: "#d62728"}

    def draw(ax, _):
        import matplotlib.patches as mp
        items = []
        for g in groups:
            names = [n for n in g[2] if n in live]
            anchors = np.array([centre(live, n) for n in names])
            a = anchors[0] if len(anchors) == 1 else anchors[len(anchors) // 2]
            sub = SUBSYSTEM.get(g[0], "structural")
            items.append((num[g[0]], a, SUBSYSTEM_COLOR[sub]))
        an.numbered(ax, cm, items, Wi, Hc, top=120, bottom=60, pad=70, left_x=60, right_x=Wi - 60, fs=7.4)
        ax.plot([Wi + 10, Wi + 10], [100, Hc - 30], color="#aab4be", lw=0.8)
        ax.text(Wi + 36, 118, "Every system, routed and labeled", fontsize=9.6, fontweight="bold", color="#102030")
        ax.text(Wi + 36, 140, "(badge colour = subsystem, box colour = design status)", fontsize=7.4, color="#445566")
        ax.text(Wi + 36, 158, "F fluidic   T thermal   E electrical   O optical   S structural", fontsize=7.4, color="#445566")
        yy = 184
        for g in S.GROUPS:
            if g[0] not in {x[0] for x in groups}:
                continue
            sub = SUBSYSTEM.get(g[0], "structural")
            ax.add_patch(mp.Circle((Wi + 48, yy - 4), 9, fc=SUBSYSTEM_COLOR[sub], ec="white"))
            ax.text(Wi + 48, yy - 4, str(num[g[0]]), fontsize=6.2, color="white", ha="center", va="center", fontweight="bold")
            ax.add_patch(mp.Rectangle((Wi + 68, yy - 12), 13, 16, fc=status_colour[g[3]], ec="#333333", lw=0.5))
            ax.text(Wi + 90, yy - 4, g[1][:50], fontsize=6.6, va="center", color="#111111")
            yy += 23.0
        ly = yy + 14
        ax.text(Wi + 36, ly, "subsystem badge colour:", fontsize=7.3, fontweight="bold")
        for k, (lab, key) in enumerate((("fluidic", "fluidic"), ("thermal", "thermal"), ("electrical", "electrical"), ("optical", "optical"), ("structural", "structural"))):
            ax.add_patch(mp.Circle((Wi + 50, ly + 18 + k * 19), 7, fc=SUBSYSTEM_COLOR[key], ec="white"))
            ax.text(Wi + 66, ly + 18 + k * 19, lab, fontsize=7.0, va="center")
        ly2 = ly + 18 + 5 * 19 + 14
        ax.text(Wi + 36, ly2, "box colour = design status:", fontsize=7.3, fontweight="bold")
        for k, (lab, key) in enumerate((("parametric, awaiting validation", S.PARAM), ("placeholder envelope", S.PLACE), ("not yet modelled", S.NONE))):
            ax.add_patch(mp.Rectangle((Wi + 40, ly2 + 14 + k * 18 - 7), 13, 13, fc=status_colour[key], ec="#333333", lw=0.5))
            ax.text(Wi + 60, ly2 + 14 + k * 18, lab, fontsize=6.8, va="center")
        ax.text(24, Hc - 20, "No part here is FULLY MODELED (green never appears): every service shown -- fluidic, thermal, electrical, optical -- is either "
                             "parametric or a placeholder envelope.", fontsize=7.6, color="#6a1b1b")

    png, pdf = _paths("fig15_full_assembly_all_services")
    an.compose(canvas, None, draw, png, pdf, title="Figure 15 - Full assembly, every service routed and labeled (view 18)",
               subtitle="Closed configuration; +Y carries coolant and TEC power, -Y carries PT100 sensing and the purge inlet (EMI separation invariant). Cf. Figures 8-13 for close-ups of each system.")
    return png
