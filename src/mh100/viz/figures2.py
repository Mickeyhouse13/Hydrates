"""Figures 3-5 (orthographic sections and optical integration). Helpers are shared with figures.py."""
from __future__ import annotations

import math

import numpy as np

from . import annot as an, meshes as M, raster as R
from .figures import SIZE, SS, P10, P50, _paths, centre, ortho_cam, top_point


def _lab(ax, cam, p3, text, dxy=(0, -30), fs=7.0, ha="center", color="#112233"):
    a = cam.project(np.asarray(p3, float)[None, :])[0][0]
    ax.annotate(text, xy=(a[0], a[1]), xytext=(a[0] + dxy[0], a[1] + dxy[1]), fontsize=fs, ha=ha, va="center", color=color, bbox=an._box(),
                arrowprops=dict(arrowstyle="-", color="#556677", lw=0.6, shrinkA=0, shrinkB=0))
    ax.plot([a[0]], [a[1]], "o", ms=2.4, color="#aa2200", zorder=6)


# ---------------------------------------------------------------------------------------------------- Figure 3: longitudinal section
def fig3():
    live = M.part_meta(P10)
    ms = M.build_meshes(P10, "scenarioA", cut=("y", 0.0, True), hide=("objective_10x_envelope",), alpha_override={"enclosure_window": 0.35, "optical_cover": 0.35})
    pts = np.vstack([m.V for m in ms])
    W, H = SIZE
    cam_full = ortho_cam(pts, "xz", (W, 320), margin=40)
    img_full = R.render(cam_full, ms, ss=SS)
    zpts = np.array([[-66, 0, -27.5], [66, 0, 9]])
    HB = 640
    cam_zoom = ortho_cam(zpts, "xz", (W, HB), margin=40)
    img_zoom = R.render(cam_zoom, ms, ss=SS)
    y_full, y_zoom = 110, 110 + 320 + 56
    canvas = an.paste_panels([(img_full, 0, y_full), (img_zoom, 0, y_zoom)], (W, H))
    cf, cz = an.OffsetCam(cam_full, 0, y_full), an.OffsetCam(cam_zoom, 0, y_zoom)

    def anchor(name, **kw):
        c = centre(live, name)
        c[1] = 0
        for k, v in kw.items():
            c["xyz".index(k)] = v
        return c

    def draw(ax, _):
        ax.text(24, y_full - 8, "A  full length (x from -112 to +160 mm: tee, fittings, capillary, warm block, outlet stub)", fontsize=8, color="#102030", fontweight="bold")
        ax.text(24, y_zoom - 8, "B  cooled and observed region, enlarged (same CAD section, plane y = 0, viewed from -Y; hatched = cut material)", fontsize=8, color="#102030", fontweight="bold")
        an.arrow3d(ax, cf, (-110, 0, 8), (-62, 0, 8), color="#1f77b4", lw=1.6, text="methane + water in", toff=(0, -13), fs=7)
        an.arrow3d(ax, cf, (62, 0, 8), (110, 0, 8), color="#1f77b4", lw=1.6, text="to warm line and BPR", toff=(0, -13), fs=7)
        an.dim3d(ax, cf, (-100, 0, -26.5), (100, 0, -26.5), "fused-silica capillary 200 mm (removable cartridge)", off=(0, 0, -7), fs=7.2, ext=False)
        an.row_labels(ax, cf, [(anchor("tee_junction"), "tee"), (anchor("fitting_inlet"), "inlet fitting"), (anchor("end_bracket_inlet", x=-82, z=-8), "end bracket"),
                               (anchor("end_bracket_outlet", x=82, z=-8), "end bracket"), (anchor("fitting_outlet"), "outlet fitting"), (anchor("pressure_tap"), "pressure tap"),
                               (anchor("warm_downstream_block"), "warm block")], y_full + 302, min_gap=165, fs=7.8)
        an.dim3d(ax, cz, (-25, 0, -4.0), (25, 0, -4.0), "50 mm cooled length (rail groove)", off=(0, 0, -15), fs=7.4)
        an.dim3d(ax, cz, (-15, 0, 3.4), (15, 0, 3.4), "30 mm observation opening", off=(0, 0, 3.4), fs=7.2, color="#a02020")
        an.dim3d(ax, cz, (-30, 0, -4.0), (30, 0, -4.0), "cold rail 60 mm", off=(0, 0, -23), fs=7.2, ext=False)
        for x, nm in ((-22, "PT100 inlet"), (0, "PT100 mid (control)"), (22, "PT100 outlet")):
            a = cz.project(np.array([[x, 0, -2.0]]))[0][0]
            ax.plot([a[0]], [a[1]], "s", ms=5.0, mfc="#d62728", mec="white", mew=0.6, zorder=8)
        for x in (-12, 12):
            an.arrow3d(ax, cz, (x, 0, -0.5), (x, 0, -12.8), color="#e07b00", lw=2.0)
        an.arrow3d(ax, cz, (40, 0, 9.0), (40, 0, 3.8), color="#6a3d9a", lw=1.4, text="ambient heat gain", toff=(0, -12), fs=6.8)
        top = [(anchor("retaining_frame", x=-27, z=0.7), "retaining frame"), (anchor("optical_cover"), "cover glass"), (anchor("lid_port_insert_10x", x=-16, z=2.6), "lid insert + window"),
               (anchor("enclosure_shell", x=-57, z=-9), "enclosure shell"), (anchor("insulation_lateral", x=-45, z=-6), "6 mm lateral insulation"), (anchor("capillary_silica", x=0), "capillary (to scale)"),
               (anchor("capillary_post_outlet"), "capillary post"), (anchor("cartridge_end_outlet"), "PEEK carrier")]
        an.row_labels(ax, cz, top, y_zoom + 22, min_gap=235, x_max=W - 110, fs=7.8)
        bot = [(anchor("cold_rail", x=-14, z=-2.0), "cold copper rail"), (anchor("tec_envelope", x=-14, z=-5.8), "TEC (envelope)"), (anchor("liquid_cold_plate", x=0, z=-10), "liquid cold plate"),
               (anchor("cold_plate_spring_2"), "spring (envelope)"), (anchor("cartridge_adjuster_3", z=-14), "ball adjuster (kinematic)"), (anchor("base", x=0, z=-22.5), "structural base")]
        an.row_labels(ax, cz, bot, y_zoom + HB - 30, min_gap=250, x_max=W - 150, fs=7.8)
        ly = y_zoom + HB + 30
        for x0, col, txt in ((30, "#1f77b4", "FLUID PATH: methane + water enter at -X, flow through the capillary (+X), leave to the warm line and BPR"),
                             (30, "#e07b00", "HEAT PATH: fluid -> capillary wall -> rail -> TEC cold face -> TEC hot face -> liquid cold plate -> coolant (loop leaves toward +Y, out of this plane)")):
            ax.annotate("", xy=(x0 + 60, ly), xytext=(x0, ly), arrowprops=dict(arrowstyle="-|>", color=col, lw=2.2, mutation_scale=12))
            ax.text(x0 + 74, ly, txt, fontsize=7.8, color=col, va="center")
            ly += 24
        ax.plot([42], [ly], "s", ms=6, mfc="#d62728", mec="white")
        ax.text(74, ly, "PT100 sensors (inlet / mid = control / outlet at x = -22, 0, +22 mm; on the -Y side of the groove, projected into this plane): they measure RAIL, not fluid, temperature.", fontsize=7.8, color="#a02020", va="center")

    png, pdf = _paths("fig03_longitudinal_section")
    an.compose(canvas, None, draw, png, pdf, title="Figure 3 - Longitudinal section (y = 0): capillary, cooled rail, TEC / hot-side stack",
               subtitle="Orthographic CAD section from the committed STEP parts; 50 mm cooled length, 30 mm preliminary opening. Envelopes (TEC, cold plate, springs, fittings) are placeholders.")
    return png
