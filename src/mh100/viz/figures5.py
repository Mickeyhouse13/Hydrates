"""Figures 8-9: TEC thermal stack (views 9-10 of the rendering spec).

Figure 8 (view 9) -- the 3-TEC arrangement and its leads, cropped tight around the rail/cold-plate
subassembly so the module spacing and lead run are legible (they are a few pixels wide in the full
assembly views).

Figure 9 (view 10) -- TEC preload / clamp-bridge feasibility. No clamp-bridge geometry exists anywhere
in this repo's CAD: src/mh100/validation/clamp_bridge_load_path.py documents that an earlier attempt to
draw one caused real CAD interference and was deliberately removed, because the only available
through-thickness reaction surface on the rail top is already occupied by the capillary groove, the
PT100 pockets and the optical retaining-frame opening. This figure renders the real, modelled geometry
around the centre TEC module (x = 0, where the validation module's own numbers show the PT100 and TEC
positions coincide) and marks the would-be bridge location as a 2-D dashed callout zone -- not a 3-D
mesh -- labelled as unmodelled, so the interference is shown without inventing the part that causes it.
"""
from __future__ import annotations

import numpy as np

from . import annot as an, meshes as M, raster as R, schedule as S
from .figures import SIZE, SS, P10, _paths, centre, top_point, iso_camera, ortho_cam
from .figures2 import _lab

ALL_PARTS = frozenset(n for g in S.GROUPS for n in g[2])


# ---------------------------------------------------------------------------------------------------- Figure 8 (view 9)
def fig8():
    live = M.part_meta(P10)
    keep = {"cold_rail", "liquid_cold_plate", "tec_module_1", "tec_module_2", "tec_module_3",
            "tec_lead_1", "tec_lead_2", "tec_terminal_block",
            "cold_plate_spring_1", "cold_plate_spring_2", "cold_plate_spring_3", "cold_plate_spring_4",
            "capillary_silica", "capillary_coating"}
    hide = tuple(ALL_PARTS - keep)
    ms = M.build_meshes(P10, "scenarioA", hide=hide)
    pts = np.vstack([m.V for m in ms])
    W, H = 2000, 1300
    cam = iso_camera(pts, az_deg=-40, el_deg=22, size=(W, H), margin=190, shift=(0, -10))
    img = R.render(cam, ms, ss=SS)
    canvas = an.paste_panels([(img, 0, 0)], (W, H))

    def draw(ax, cam):
        items = [
            (top_point(live, "cold_rail") + np.array([0, 0, 2]), "cold rail (copper, grooved)"),
            (centre(live, "tec_module_1"), "TEC 1 (CP50141 envelope)"),
            (centre(live, "tec_module_2"), "TEC 2 / centre module"),
            (centre(live, "tec_module_3"), "TEC 3 (CP50141 envelope)"),
            (centre(live, "liquid_cold_plate") + np.array([0, 0, -2]), "liquid-cooled hot-side plate (envelope, no ports)"),
            (centre(live, "cold_plate_spring_2"), "preload springs (x4, envelope)"),
            (centre(live, "tec_lead_1"), "TEC power lead (x2)"),
            (centre(live, "tec_terminal_block"), "TEC terminal block"),
        ]
        an.margin_callouts(ax, cam, items, W, H, top=130, bottom=70, col_w=330)
        ax.text(24, H - 20, "Module spacing (-15.6 / 0 / +15.6 mm) and lead run from Params/CAD. All parts here are PLACEHOLDER envelopes (diagonal hatch) -- "
                             "selection is provisional (docs/tec_integration_decision.md); none are fabrication-ready.", fontsize=7.6, color="#6a1b1b")

    png, pdf = _paths("fig08_tec_arrangement_leads")
    an.compose(canvas, cam, draw, png, pdf, title="Figure 8 - TEC arrangement and leads (view 9): 3x CP50141 envelopes, cold plate, preload springs",
               subtitle="Cropped close-up of the rail/cold-plate subassembly; cf. Figure 1 for the full-assembly context. All parts shown are placeholder envelopes, not fabrication-ready.")
    return png


# ---------------------------------------------------------------------------------------------------- Figure 9 (view 10)
def fig9():
    live = M.part_meta(P10)
    P = P10
    keep = {"cold_rail", "liquid_cold_plate", "tec_module_2", "cold_plate_spring_2", "cold_plate_spring_4",
            "retaining_frame", "optical_cover", "capillary_silica", "capillary_coating",
            "pt100_mid", "pt100_cable_mid", "cartridge_adjuster_3"}
    hide = tuple(ALL_PARTS - keep)
    ms = M.build_meshes(P, "scenarioA", cut=("y", 0.0, True), hide=hide, alpha_override={"optical_cover": 0.4})
    pts = np.vstack([m.V for m in ms])
    W, H = 2000, 1500
    z_lo, z_hi = P.z_tec_bottom - 4.0, P.z_frame_top + 10.0
    cam = ortho_cam(np.array([[-20, 0, z_lo], [20, 0, z_hi]]), "xz", (W, 1120), margin=60)
    img = R.render(cam, ms, ss=SS)
    y0 = 140
    canvas = an.paste_panels([(img, 0, y0)], (W, H))
    cm = an.OffsetCam(cam, 0, y0)

    # live-derived (not asserted from memory) -- same formulas as src/mh100/validation/clamp_bridge_load_path.py,
    # recomputed here from the live P10 Params actually used to build this scene (that module's own P=Params()
    # defaults to the 50x objective; the reactor geometry below -- rail/frame/groove -- does not depend on which
    # objective is fitted, so the two agree, but this view recomputes rather than imports to stay self-consistent
    # with the rest of the rendering pipeline).
    frame_strip_lo, frame_strip_hi = P.frame_opening_width / 2, P.rail_width / 2
    groove_half = P.groove_width / 2
    z_rail_top, z_frame_top = P.z_rail_top, P.z_frame_top

    def draw(ax, _):
        import matplotlib.patches as mp
        ax.text(24, 100, "Longitudinal section (y = 0) through the centre TEC module (x = 0): the only location where a TEC module, a PT100 and the groove/frame all coincide in x.",
                fontsize=8.5, color="#102030", fontweight="bold")
        bx = cm.project(np.array([[-frame_strip_hi, 0, z_rail_top], [-frame_strip_lo, 0, z_frame_top + 6]]))[0]
        ax.add_patch(mp.Rectangle((bx[0][0], bx[0][1]), bx[1][0] - bx[0][0], bx[1][1] - bx[0][1], fill=False, hatch="////", ec="#a02020", lw=1.6, zorder=7))
        bx2 = cm.project(np.array([[frame_strip_lo, 0, z_rail_top], [frame_strip_hi, 0, z_frame_top + 6]]))[0]
        ax.add_patch(mp.Rectangle((bx2[0][0], bx2[0][1]), bx2[1][0] - bx2[0][0], bx2[1][1] - bx2[0][1], fill=False, hatch="////", ec="#a02020", lw=1.6, zorder=7))
        lab = cm.project(np.array([[0, 0, z_frame_top + 6]]))[0][0]
        ax.annotate("NO CAD GEOMETRY: clamp-bridge\nload path NOT designed. Only\nsolid rail-top strips left after\nthe groove and frame opening\nare these two hatched zones --\nboth already crossed by the\nPT100 pocket and (above) the\nwindow/frame. See docs/\nclamp_bridge_load_path.md (not\ndrawn there either: an earlier\nattempt here caused real CAD\ninterference).",
                    xy=(lab[0], lab[1]), xytext=(1290, 300), fontsize=7.8, color="#a02020", ha="left", va="center",
                    bbox=an._box(fc="#fff3f0", ec="#a02020"), arrowprops=dict(arrowstyle="-", color="#a02020", lw=0.9))
        items = [
            (centre(live, "tec_module_2"), "TEC 2 (envelope): ~225 N preload reacts here, downward onto the rail"),
            (centre(live, "cold_plate_spring_2"), "preload spring (envelope): currently reacts against the PEEK end\ncarriers -- the rejected 309 um end-reacted-bow case"),
            (centre(live, "pt100_mid"), "PT100 mid: shares x = 0 with TEC 2 (validated overlap, see validation module)"),
            (top_point(live, "retaining_frame") + np.array([0, 0, 1]), "optical retaining frame: the frame-opening region above the\nrail removes most of the candidate landing area for a bridge"),
            (centre(live, "capillary_silica"), "capillary (groove, provisional)"),
        ]
        an.margin_callouts(ax, cm, items, W, H, top=y0 + 30, bottom=H - (y0 + 1120) + 30, col_w=360, fs=7.6)
        yy = y0 + 1120 + 40
        for txt, col in ((f"Total CP50141x3 preload 675 N (225 N/module); rail bow if reacted at the rail ends: 309 um. If reacted locally", "#334455"),
                         (f"through a bridge opposite each module instead: 0.04 um -- a {309/0.04:.0f}x improvement, which is why a bridge is the", "#334455"),
                         ("right concept and why it still has not been drawn: its only available landing strips (hatched, above) are each only", "#334455"),
                         (f"{frame_strip_hi-frame_strip_lo:.2f} mm wide and already carry the PT100 pocket and, above the rail, the window/frame stack.", "#334455"),
                         ("", "#334455"),
                         ("Two undrawn candidate concepts (clamp_bridge_load_path.md): (A) a strip bridge landing in the hatched zones shown,", "#a02020"),
                         ("sharing space with the PT100 pockets; (B) a yoke that clears the optical aperture entirely by reacting outside the", "#a02020"),
                         ("frame footprint. Neither is drawn here or anywhere in this repo. This is the open mechanical-design item blocking", "#a02020"),
                         ("fabrication of the TEC preload path -- not an oversight in this rendering.", "#a02020")):
            ax.text(24, yy, txt, fontsize=8.2, color=col, ha="left")
            yy += 27

    png, pdf = _paths("fig09_tec_preload_clamp_bridge_feasibility")
    an.compose(canvas, None, draw, png, pdf, title="Figure 9 - TEC preload / clamp-bridge feasibility (view 10): the reaction path has no CAD geometry",
               subtitle="Hatched red zones are an annotation, not a modelled part: they mark where a bridge would have to land, not a design for one. See docs/clamp_bridge_load_path.md.")
    return png
