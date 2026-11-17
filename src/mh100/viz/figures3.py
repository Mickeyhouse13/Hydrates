"""Figures 4 (transverse section with capillary detail), 5 (optical integration, 10x primary vs 50x provisional),
and 7 (standalone capillary-groove/window detail -- view 8 of the rendering spec, extracted from fig4 panel B at a
larger size with its own full annotation set, for close-up inspection of the capillary support and window stack)."""
from __future__ import annotations

import math

import numpy as np

from mh100.cad import assembly as A
from . import annot as an, meshes as M, raster as R
from .figures import SIZE, SS, P10, P50, _paths, centre, ortho_cam
from .figures2 import _lab


# ---------------------------------------------------------------------------------------------------- Figure 4
def fig4():
    live = M.part_meta(P10)
    W, H = 2000, 1500
    ms = M.build_meshes(P10, "scenarioA", cut=("x", 0.0, True), hide=("objective_10x_envelope",), alpha_override={"optical_cover": 0.4, "enclosure_window": 0.4})
    pts = np.vstack([m.V for m in ms])
    h_main = 700
    cam_main = ortho_cam(pts, "yz", (W, h_main), margin=125)
    img_main = R.render(cam_main, ms, ss=SS)
    P = P10
    ri, ro_si, ro_f = P.capillary_id / 2, P.silica_od / 2, P.finished_od / 2
    clip = (-3.0, 3.0, -0.80, 0.80, -0.55, 0.55)
    ms_in = M.build_meshes(P, "scenarioA", cut=("x", 0.0, True), clip=clip, tol_scale=0.1, alpha_override={"optical_cover": 0.45})
    w_in, h_in = 1000, 640
    cam_in = ortho_cam(np.array([[0, -0.7, -0.45], [0, 0.7, 0.45]]), "yz", (w_in, h_in), scale=714.0, center=(0, 0, 0.0))
    img_in = R.render(cam_in, ms_in, ss=SS)
    y_main, y_in, x_in = 120, 120 + h_main + 60, 40
    canvas = an.paste_panels([(img_main, 0, y_main), (img_in, x_in, y_in)], (W, H))
    cm, ci = an.OffsetCam(cam_main, 0, y_main), an.OffsetCam(cam_in, x_in, y_in)
    z_cov_bot = live["optical_cover"].bbox()[4]
    zb = P.z_groove_bottom
    gw = P.groove_width / 2

    def anchor(name, **kw):
        c = centre(live, name)
        c[0] = 0
        for k, v in kw.items():
            c["xyz".index(k)] = v
        return c

    def draw(ax, _):
        import matplotlib.patches as mp
        ax.text(24, y_main - 8, "A  transverse section at x = 0 (looking along +X; +Y is to the LEFT). Cut material hatched; parts beyond the plane are shown without hatching.", fontsize=8, color="#102030", fontweight="bold")
        ax.text(x_in, y_in - 8, "B  detail at TRUE SCALE (714 px/mm, same CAD section x = 0): bore, silica, coating, groove and cover in their real proportions", fontsize=8, color="#102030", fontweight="bold")
        an.dim3d(ax, cm, (0, 33, -18.5), (0, -33, -18.5), "enclosure shell 66 mm", off=(0, 0, -6.5), fs=7.2, ext=False)
        an.dim3d(ax, cm, (0, 35, -26.5), (0, -35, -26.5), "base 70 mm", off=(0, 0, -3.5), fs=7.2, ext=False)
        an.dim3d(ax, cm, (0, 6, 1.6), (0, -6, 1.6), "rail 12 mm", off=(0, 0, 9.0), fs=7.0)
        top = [(anchor("enclosure_lid", y=28, z=2.6), "lid frame"), (anchor("lid_port_insert_10x", y=6.0, z=2.7), "lid insert + window"), (anchor("retaining_frame", y=9.5, z=0.7), "retaining frame"),
               (anchor("optical_cover", y=0, z=0.5), "cover glass"), (anchor("capillary_silica", y=0, z=0), "capillary (detail B)"), (anchor("enclosure_shell", y=-33, z=-9), "enclosure shell"),
               (anchor("insulation_lateral", y=-18, z=-6), "6 mm lateral insulation")]
        an.row_labels(ax, cm, top, y_main + 40, min_gap=235, x_max=W - 110)
        bot = [(anchor("cold_rail", y=-4.5, z=-2.0), "cold copper rail"), (anchor("tec_module_2", y=10, z=-5.8), "TEC (envelope)"), (anchor("liquid_cold_plate", y=-10, z=-10.5), "liquid cold plate"),
               (anchor("coolant_line_supply", z=-10.5), "coolant line (beyond plane)"), (anchor("pt100_cable_mid", y=-30, z=-2.0), "PT100 cable (mid)"), (anchor("base", y=0, z=-22.5), "structural base"),
               (anchor("cold_plate_spring_2", y=11, z=-16), "spring (envelope)")]
        an.row_labels(ax, cm, bot, y_main + h_main - 38, min_gap=190, x_max=W - 110)
        box = cm.project(np.array([[0, 0.8, 0.55], [0, -0.8, -0.55]]))[0]
        ax.add_patch(mp.Rectangle((box[0][0] - 6, box[0][1] - 6), box[1][0] - box[0][0] + 12, box[1][1] - box[0][1] + 12, fill=False, ec="#d62728", lw=1.3))
        ax.text(box[0][0] + 12, box[0][1] - 18, "detail B", fontsize=7, color="#d62728", ha="left")
        # --- inset dimensions (true scale) ---
        an.dim3d(ax, ci, (0, ri, 0), (0, -ri, 0), "bore 100 um", off=(0, 0, 0), fs=6.8, color="#0b3d91", ext=False)
        an.dim3d(ax, ci, (0, ro_si, 0), (0, -ro_si, 0), "silica OD 333 um (derived)", off=(0, 0, 0.255), fs=7.0, ext=True)
        an.dim3d(ax, ci, (0, ro_f, 0), (0, -ro_f, 0), "coated OD 363 um (+/-10; provisional)", off=(0, 0, 0.335), fs=7.0, ext=True)
        an.dim3d(ax, ci, (0, gw, zb), (0, -gw, zb), f"groove {P.groove_width*1e3:.0f} um (provisional)", off=(0, 0, -0.10), fs=7.0, ext=True)
        an.dim3d(ax, ci, (0, ro_f + 0.03, ro_f), (0, ro_f + 0.03, z_cov_bot), "", off=(0, 0, 0), fs=6.4, color="#a02020", ext=False)
        _lab(ax, ci, np.array([0, ro_f + 0.03, (ro_f + z_cov_bot) / 2]), f"cover clearance {(z_cov_bot-ro_f)*1e3:.0f} um nominal\n(worst case +12 / +103 um)", (520, 25), fs=6.8, color="#a02020")
        _lab(ax, ci, np.array([0, 0.0, -ro_f]), "seated: contact line on the floor\n(gap delta0 unmeasured)", (-215, 115), fs=6.8)
        sb = ci.project(np.array([[0, -0.55, -0.40], [0, -0.45, -0.40]]))[0]
        ax.plot([sb[0][0], sb[1][0]], [sb[0][1], sb[1][1]], color="k", lw=2.2)
        ax.text(sb[0][0], sb[0][1] - 16, "100 um scale bar", fontsize=7, ha="left")
        ax.text(0 + x_in + 3 * 0, 0, "", fontsize=1)
        yy = y_in + 40
        for txt, col in ((f"Cover glass underside: {z_cov_bot*1e3:.0f} um above the capillary axis", "#334455"),
                         (f"= {(z_cov_bot-ro_f)*1e3:.0f} um above the nominal coated surface. Tolerance stack", "#334455"),
                         ("(ASSUMED tolerances): +12 / +103 um worst case; a 5 um nominal", "#334455"),
                         ("clearance would interfere (-43 um worst case).", "#334455"),
                         ("Coating 15 um nominal per side (blue ring); tolerance unspecified.", "#334455"),
                         ("The bore is hollow in the CAD: water and methane are not modelled.", "#334455"),
                         ("", "#334455"),
                         ("The nominal capillary is SEATED on the groove floor (contact line,", "#a02020"),
                         ("capillary_seating = floor). The previous geometry floated it 55 um", "#a02020"),
                         ("above the floor: not a verified dry-contact arrangement.", "#a02020"),
                         ("Thermal contact is a gas wedge with an unmeasured gap delta0:", "#a02020"),
                         ("predicted fluid-rail offset 0.14-0.45 K by support strategy", "#a02020"),
                         ("(uniform 50 um film assumption: 2.2 K). Not a calibrated", "#a02020"),
                         ("correction until measured.", "#a02020"),
                         ("", "#334455"),
                         ("Panel A is at principal-assembly scale: the capillary there is", "#334455"),
                         ("a ~3 px line; panel B magnifies the same solids.", "#334455"),
                         ("", "#334455"),
                         ("Not fabrication-ready: groove width/depth/profile, cover seat,", "#a02020"),
                         ("retention pads, TEC and plate envelopes, springs, penetrations.", "#a02020")):
            ax.text(1120, yy, txt, fontsize=8.2, color=col, ha="left")
            yy += 31

    png, pdf = _paths("fig04_transverse_section")
    an.compose(canvas, None, draw, png, pdf, title="Figure 4 - Transverse section (x = 0): capillary in the groove, cover, enclosure and cooled stack",
               subtitle="Dimensions marked provisional follow the 363 um coated-OD interpretation (written Molex confirmation outstanding). Groove, cover and stack envelopes are not fabrication-ready.")
    return png


# ---------------------------------------------------------------------------------------------------- Figure 5
def _panel(P, tag, hide, name, w=1000, h=760):
    live = M.part_meta(P)
    obj = "objective_10x_envelope" if P.objective == "10x" else "objective_50x_envelope"
    ms = M.build_meshes(P, tag, cut=("y", 0.0, True), clip=(-32, 32, -40, 40, -9, 62), hide=hide, alpha_override={"enclosure_window": 0.35, "optical_cover": 0.35, obj: 0.32})
    ctr = np.array([0, 0, 22.5])
    cam = R.Camera("ortho", ctr + np.array([0, -1000.0, 0]), ctr, up=np.array([0, 0, 1.0]), size=(w, h), scale=12.0, center_px=(w / 2, h / 2))
    img = R.render(cam, ms, ss=SS)
    return live, ms, cam, img


def fig5():
    W, H = SIZE
    sp = []
    out = {}
    y0 = 150
    for k, (P, tag, hide) in enumerate(((P10, "scenarioA", ()), (P50, "scenarioA_50x_provisional", ()))):
        live, ms, cam, img = _panel(P, tag, hide, k)
        parts = list(live.values())
        clr = A.clearance_summary(P, parts)
        out[k] = (P, live, cam, clr)
        sp.append((img, k * 1000, y0))
    canvas = an.paste_panels(sp, (W, H))
    cams = [an.OffsetCam(out[k][2], k * 1000, y0) for k in (0, 1)]

    def draw(ax, _):
        import matplotlib.patches as mp
        for k in (0, 1):
            P, live, _c, clr = out[k]
            cm = cams[k]
            na = P.obj_na
            zf = P.z_front_lens
            r = zf * math.tan(math.asin(na))
            tri = cm.project(np.array([[0, 0, 0], [-r, 0, zf], [r, 0, zf]]))[0]
            ax.add_patch(mp.Polygon(tri, closed=True, fc="#ff9800", ec="#e65100", alpha=0.30, lw=1.0, zorder=5))
            f = cm.project(np.array([[0, 0, 0.0]]))[0][0]
            ax.plot([f[0]], [f[1]], marker="*", ms=11, color="#d62728", mec="white", zorder=9)
            label = "10x MPlanN / NA 0.25 / WD 10.6 mm (PRIMARY)" if k == 0 else "50x LCPLN50XIR / NA 0.65 / WD 3.76 mm (PROVISIONAL, NOT VALIDATED)"
            ax.text(k * 1000 + 20, y0 - 34, label, fontsize=8.0, fontweight="bold", color="#102030" if k == 0 else "#a02020")
            zc = P.z_cover_top
            hi = clr["z_highest_in_footprint"]
            col_m = "#a02020" if k else "#0b6b2b"
            an.dim3d(ax, cm, (-24, 0, zc), (-24, 0, zf), "", off=(0, 0, 0), fs=6.8, color="#7a3e00", ext=False)
            an.dim3d(ax, cm, (24, 0, hi), (24, 0, zf), "", off=(0, 0, 0), fs=7.0, color=col_m, ext=False)
            for xx, zz0, zz1, txt, colx, dx in ((-24, zc, zf, f"working distance\n{P.obj_wd_min:.2f} mm" + ("\n(published)" if k == 0 else "\n(conservative ref.,\nnot validated)"), "#7a3e00", -14),
                                                (24, hi, zf, f"front-lens\nmargin\n{clr['margin_to_front_plane']:.2f} mm" + ("" if k == 0 else "\n(PROVISIONAL)"), col_m, 14)):
                mid = cm.project(np.array([[xx, 0, (zz0 + zz1) / 2]]))[0][0]
                ax.annotate(txt, xy=(mid[0], mid[1]), xytext=(mid[0] + dx * 1.0, mid[1] + (-150 if dx < 0 else -150)), fontsize=7.2, color=colx, ha="right" if dx < 0 else "left", va="center",
                            bbox=an._box(), arrowprops=dict(arrowstyle="-", color=colx, lw=0.7))
            # confirmed (published) versus provisional (assumed) legend and the envelope outline
            lx, ly = k * 1000 + 28, y0 + 14
            ax.add_patch(mp.Polygon([[lx, ly - 8], [lx + 34, ly - 8], [lx + 34, ly + 8], [lx, ly + 8]], closed=True, fc="#ff9800", ec="#e65100", alpha=0.45))
            ax.text(lx + 46, ly, "PUBLISHED optical data: NA, nominal working distance, focus point", fontsize=7.2, va="center", color="#7a3e00")
            ax.add_patch(mp.Rectangle((lx, ly + 14), 34, 16, fc="#cfd3d8", ec="#a02020", ls="--", lw=1.2))
            ax.text(lx + 46, ly + 22, "PROVISIONAL collision envelope (shape, barrel, front-lens plane, collar)", fontsize=7.2, va="center", color="#a02020")
            ob = live["objective_10x_envelope" if k == 0 else "objective_50x_envelope"].bbox()
            q = cm.project(np.array([[ob[0], 0, ob[4]], [ob[1], 0, ob[5]]]))[0]
            ax.add_patch(mp.Rectangle((q[0][0], q[1][1]), q[1][0] - q[0][0], q[0][1] - q[1][1], fill=False, ec="#a02020", ls="--", lw=1.1, zorder=6))
            an.dim3d(ax, cm, (-15, 0, 3.4), (15, 0, 3.4), "30 mm frame opening", off=(0, 0, 1.7), fs=6.2, color="#0b3d91")
            an.dim3d(ax, cm, (-13.5, 0, 3.4), (13.5, 0, 3.4), "27 mm scan (vignetting-free)", off=(0, 0, 3.7), fs=6.2, color="#0b3d91")
            an.dim3d(ax, cm, (-P.lid_opening_length / 2, 0, 3.4), (P.lid_opening_length / 2, 0, 3.4), f"lid opening {P.lid_opening_length:.1f} mm", off=(0, 0, 5.7), fs=6.2, color="#0b3d91")
            nm = "objective_10x_envelope" if k == 0 else "objective_50x_envelope"
            c = centre(live, nm)
            c[1] = 0
            c[0] = 8
            _lab(ax, cm, c, "objective envelope" + (" (placeholder)" if k == 0 else " (stepped, Olympus drawing)"), (150, -30), fs=7)
            _lab(ax, cm, np.array([18.0, 0, 2.6]), "lid port insert + window", (110, 85), fs=7)
            _lab(ax, cm, np.array([-6.0, 0, 0.0]), "capillary", (-150, 55), fs=7)
            lines = ["Raman focus (red star): capillary axis, z = 0, inside the 100 um bore.",
                     f"Diffraction-limited spot radius 0.61 lambda/NA at 532 nm: {0.61*0.532/na:.2f} um (computed).",
                     "Glass above the focus: cover 0.5 + window 0.5 = 1.0 mm (50x collar range 0-1.2 mm).",
                     "Microscope FOV: UNKNOWN (camera / relay not identified): not drawn. Window length != field of view."]
            cols = ["#334455", "#334455", "#334455", "#a02020"]
            if k == 0:
                lines += ["Objective outline: PLACEHOLDER cylinder (assumed 31 mm, parfocal 45 mm); MPlanN drawing not available.",
                          f"Margin {clr['margin_to_front_plane']:.1f} mm to the highest enclosure part in the footprint: ample, but the envelope is assumed."]
                cols += ["#a02020", "#0b6b2b"]
            else:
                lines += [f"Stack margin {clr['margin_to_front_plane']:.2f} mm against a 1.0 mm placeholder requirement = {clr['margin_to_front_plane']-1.0:.2f} mm spare:",
                          "NOT acceptable as validation. Unvalidated: focus, cover-correction collar, 532 nm use (x50_Nir is",
                          "corrected 700-1300 nm), mechanical interference. Nose face and barrel steps follow the Olympus drawing."]
                cols += ["#a02020", "#a02020", "#a02020"]
            import textwrap
            yy = y0 + 790
            for t, col in zip(lines, cols):
                for w in textwrap.wrap(t, 84):
                    ax.text(k * 1000 + 28, yy, w, fontsize=7.2, color=col)
                    yy += 22
        ax.plot([1000, 1000], [y0 - 20, H - 20], color="#aab4be", lw=0.8)

    png, pdf = _paths("fig05_optical_integration")
    an.compose(canvas, None, draw, png, pdf, title="Figure 5 - Optical integration: 10x MPlanN (primary), 50x (provisional)",
               subtitle="Orange cone = marginal rays (asin NA) from the focus to the front-lens plane; same scale in both panels. Envelope drawing status is stated in each panel.")
    return png


# ---------------------------------------------------------------------------------------------------- Figure 7 (view 8: capillary-groove/window detail)
def fig7():
    """Standalone true-scale close-up of the capillary-in-groove/cover-window stack (transverse section, x = 0),
    extracted from fig4 panel B and enlarged with a fuller annotation set: bore, silica OD, coated OD, groove
    width/depth, cover clearance, coating thickness, and the seating/contact-line convention. Same CAD section
    and geometry as fig4 -- this view exists because the principal-assembly and transverse-section figures render
    the capillary at only a few pixels, too small to serve as the dedicated support/window inspection view the
    rendering spec calls for (view 8)."""
    live = M.part_meta(P10)
    P = P10
    ri, ro_si, ro_f = P.capillary_id / 2, P.silica_od / 2, P.finished_od / 2
    clip = (-3.0, 3.0, -0.80, 0.80, -0.65, 0.65)
    ms = M.build_meshes(P, "scenarioA", cut=("x", 0.0, True), clip=clip, tol_scale=0.1, alpha_override={"optical_cover": 0.45})
    W, H = 1900, 1350
    w_main, h_main = 1500, 980
    cam = ortho_cam(np.array([[0, -0.78, -0.62], [0, 0.78, 0.62]]), "yz", (w_main, h_main), scale=950.0, center=(0, 0, 0.0))
    img = R.render(cam, ms, ss=SS)
    x0, y0 = (W - w_main) // 2, 150
    canvas = an.paste_panels([(img, x0, y0)], (W, H))
    cm = an.OffsetCam(cam, x0, y0)
    z_cov_bot = live["optical_cover"].bbox()[4]
    zb = P.z_groove_bottom
    gw = P.groove_width / 2
    gd = P.groove_depth

    def draw(ax, _):
        ax.text(24, 100, "True scale (950 px/mm), CAD section x = 0, viewed along +X; same geometry as Figure 4 panel B, enlarged for support/window inspection.", fontsize=8.5, color="#102030", fontweight="bold")
        # numeric dimension lines, each on its own z-level through the section so none of them cross
        an.dim3d(ax, cm, (0, ri, 0), (0, -ri, 0), f"bore {P.capillary_id*1e3:.0f} um", off=(0, 0, 0), fs=7.4, color="#0b3d91", ext=False)
        an.dim3d(ax, cm, (0, ro_si, 0), (0, -ro_si, 0), "silica OD 333 um (derived)", off=(0, 0, 0.26), fs=7.8, ext=True)
        an.dim3d(ax, cm, (0, ro_f, 0), (0, -ro_f, 0), "coated OD 363 um (+/-10; provisional)", off=(0, 0, 0.345), fs=7.8, ext=True)
        an.dim3d(ax, cm, (0, gw, zb), (0, -gw, zb), f"groove width {P.groove_width*1e3:.0f} um (provisional)", off=(0, 0, -0.10), fs=7.8, ext=True)
        an.dim3d(ax, cm, (0, gw + 0.10, zb), (0, gw + 0.10, zb + gd), f"groove depth {gd*1e3:.0f} um (provisional)", off=(0, 0, 0), fs=7.4, color="#7a3e00", ext=True)
        an.dim3d(ax, cm, (0, ro_f + 0.04, ro_f), (0, ro_f + 0.04, z_cov_bot), "", off=(0, 0, 0), fs=6.6, color="#a02020", ext=False)
        # material/engineering callouts, routed to the left/right margins by vertical position so none collide
        an.margin_callouts(ax, cm, [
            (np.array([0, ro_f + 0.04, (ro_f + z_cov_bot) / 2]), f"cover clearance {(z_cov_bot-ro_f)*1e3:.0f} um nominal\n(worst case +12 / +103 um)"),
            (np.array([0, 0, z_cov_bot]), "cover glass (window) underside"),
            (np.array([0, ro_f - 0.015, 0.02]), "15 um coating, nominal per side\n(tolerance unspecified)"),
            (np.array([0, -gw, zb + gd * 0.72]), "groove wall (provisional profile,\nnot fabrication-ready)"),
            (np.array([0, 0.0, -ro_f]), "SUPPORT: contact line on the groove floor\n(capillary_seating = floor; gap delta0 unmeasured)"),
        ], W, H, top=y0 + 50, bottom=H - (y0 + h_main) + 10, col_w=360, fs=7.6)
        sb = cm.project(np.array([[0, -0.60, -0.45], [0, -0.40, -0.45]]))[0]
        ax.plot([sb[0][0], sb[1][0]], [sb[0][1], sb[1][1]], color="k", lw=2.4)
        ax.text(sb[0][0], sb[0][1] - 18, "100 um scale bar", fontsize=8.0, ha="left")
        yy = y0 + h_main + 44
        for txt, col in ((f"Cover glass underside is {z_cov_bot*1e3:.0f} um above the capillary axis = {(z_cov_bot-ro_f)*1e3:.0f} um above the nominal coated surface.", "#334455"),
                         ("Tolerance stack (ASSUMED, not yet measured): +12 / -103 um worst case against the coated-OD band; a 5 um nominal", "#334455"),
                         ("clearance interferes at -43 um worst case. The bore is hollow in the CAD -- water and methane are not modelled here.", "#334455"),
                         ("", "#334455"),
                         ("The nominal capillary is SEATED on the groove floor (single contact line), not floated: the superseded geometry had a", "#a02020"),
                         ("55 um air gap, which was never a verified dry-contact arrangement. Thermal contact today is a gas wedge of unmeasured", "#a02020"),
                         ("gap delta0; predicted fluid-rail offset spans 0.14-0.45 K depending on support strategy (2.2 K under a uniform 50 um film", "#a02020"),
                         ("assumption). None of this is a calibrated correction until the gap is measured on hardware.", "#a02020"),
                         ("", "#334455"),
                         ("NOT fabrication-ready: groove width/depth/profile, cover seat, retention pads. This is the same CAD section shown at", "#a02020"),
                         ("principal-assembly scale in Figure 1 and in context in Figure 4; this view exists purely to make the support and window", "#a02020"),
                         ("geometry legible for assembly and service review.", "#a02020")):
            ax.text(24, yy, txt, fontsize=8.4, color=col, ha="left")
            yy += 27

    png, pdf = _paths("fig07_capillary_groove_window_detail")
    an.compose(canvas, None, draw, png, pdf, title="Figure 7 - Capillary-groove / window detail (view 8): support and optical-path stack at true scale",
               subtitle="Same CAD section as Figure 4 panel B (x = 0), enlarged and fully annotated. Groove and cover geometry are provisional, not fabrication-ready.")
    return png
