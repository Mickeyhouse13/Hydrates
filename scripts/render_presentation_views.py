"""High-resolution, labelled presentation renders of the KIMBLE Rev B stack (assembly steps + complete + CAP500 map).

Inputs: outputs/kimble_stack_revb/stl/*.stl (from build_kimble_stack_revb.py) and the Rev B report.
Outputs: outputs/presentation/*.png (4800 x 2700, 16:9).
Usage: .venv-cad/Scripts/python.exe scripts/render_presentation_views.py
"""
from __future__ import annotations

import json
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import vtk
from vtk.util.numpy_support import vtk_to_numpy

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from mh100.cad import kimble_stack as K  # noqa: E402

STL = ROOT / "outputs" / "kimble_stack_revb" / "stl"
OUT = ROOT / "outputs" / "presentation"
W, H = 4800, 2700
DPI = 300
P, N = K.P, K.nominal_stack()
R = json.loads((ROOT / "outputs" / "kimble_stack_revb" / "revb_report.json").read_text(encoding="utf-8"))

COL = {
    "platform": (0.56, 0.80, 0.50), "cu": (0.80, 0.48, 0.25), "steel": (0.74, 0.75, 0.80), "spring": (0.25, 0.25, 0.28),
    "peek": (0.93, 0.80, 0.48), "lid": (0.52, 0.72, 0.93), "foam": (0.18, 0.18, 0.18), "glass": (0.55, 0.88, 0.95),
    "sleeve": (0.95, 0.60, 0.65), "block": (0.62, 0.64, 0.70), "tec": (0.93, 0.93, 0.90), "nozzle": (0.40, 0.55, 0.80),
    "probe": (0.85, 0.20, 0.20), "al": (0.80, 0.83, 0.88),
}


def colour(name: str):
    if "platform" in name: return COL["platform"]
    if "_CU" in name: return COL["cu"]
    if "_AL" in name: return COL["al"]
    if "sleeve" in name: return COL["sleeve"]
    if "spring" in name: return COL["spring"]
    if "peek" in name: return COL["peek"]
    if "lid_PRINT" in name: return COL["lid"]
    if "gasket" in name: return COL["foam"]
    if "capillary" in name or "window" in name: return COL["glass"]
    if "water_block_40" in name: return COL["block"]
    if "nozzle" in name: return COL["nozzle"]
    if "marlow" in name: return COL["tec"]
    if "mp2444" in name: return COL["probe"]
    return COL["steel"]


def group(prefix: str) -> list[str]:
    return sorted(p.stem for p in STL.glob(f"{prefix}*.stl"))


# (title, subtitle, new parts, labels[(text, [anchor xyz, ...])])
STEPS = [
    ("Platform: tested PlatformV5 + SI-001 interface",
     "PETG/ASA print. Tested V5 receivers kept unchanged; 4 heat-set inserts and a 2 mm floor pocket added.",
     ["platform_v5_si001_PRINT"],
     [("4x M3 heat-set inserts (SI-001)\nreserved for future pressure cartridge", [(x, y, 15.5) for x in P.insert_xs for y in P.insert_ys]),
      ("2.0 mm floor pocket (z 11 -> 9)\nwater-block seat", [(9.0, -2.0, 9.0)]),
      ("Outlet sleeve gap 12.6 mm\n(tested V5 geometry)", [(9.0, 48.0, 11.0)]),
      ("Inlet sleeve seat + nub stop\nbetween water-block nozzles", [(9.0, -52.0, 11.0), (9.0, -66.5, 19.0)]),
      ("Mounting flange 102 x 102 mm", [(55.0, -38.0, 4.0)]),
      ("Heat-sink channel 40.5 mm", [(-5.0, -74.0, 11.0)])]),
    ("Connector sleeves (tested, unchanged)",
     "Both sleeves carry the capillary: the only parts allowed to touch the glass.",
     ["inlet_sleeve_REF", "outlet_sleeve_REF"],
     [("Inlet connector sleeve\n(seats against nub)", [("top", "inlet_sleeve_REF")]),
      ("Outlet connector sleeve\n(REDUCED, in outlet gap)", [("top", "outlet_sleeve_REF")]),
      ("Bore dia 2.2 mm, axis z 28.0", [(9.0, -52.5, 28.0)])]),
    ("Height shim",
     "Selectable stainless shim (0.1 / 0.2 / 0.5 / 1.0 mm) sets cold-block height for the TEC actually fitted.",
     ["shim_stainless"],
     [(f"Stainless shim, nominal {N['shim']:.1f} mm\nchosen from a measured stack", [("top", "shim_stainless")])]),
    ("Water block (heat sink)",
     "40 x 80 x 12 mm water block rejects TEC heat; nozzles exit at the open channel end.",
     ["water_block_40x80x12_REF", "water_block_nozzles_REF"],
     [("Water block 40 x 80 x 12", [("top", "water_block_40x80x12_REF")]),
      ("Coolant nozzles\n(inlet sleeve sits between)", [("centre", "water_block_nozzles_REF")])]),
    ("Peltier (TEC)",
     "Marlow TR060-6.5-40-01LS (lapped). Imax 6.5 A, Vmax 15.8 V, dTmax 76 C. Grease bond lines both sides.",
     ["marlow_tr060_6_5_40_01LS_REF"],
     [("Marlow TR060-6.5-40-01LS\nlapped, 3.91 mm", [("top", "marlow_tr060_6_5_40_01LS_REF")])]),
    ("Copper cold block + MP-2444 thermistor",
     "C110 copper. Open groove holds the capillary in grease; the thermistor ends 0.6 mm from the groove at the viewed sample.",
     ["cold_block_revb_CU", "mp2444_thermistor_REF"],
     [("Copper cold block 40 x 40 mm", [("edge", "cold_block_revb_CU")]),
      ("Capillary groove 2.6 mm wide\n(grease-filled, glass never bottoms)", [(9.0, 12.0, N["cb_top"])]),
      ("MP-2444 thermistor\ntip 1.9 mm from capillary axis", [("centre", "mp2444_thermistor_REF")])]),
    ("KIMBLE capillary (floating)",
     "Supported only by the two sleeves; 0.49 mm floor clearance in the groove. Nonpressurized.",
     ["kimble_capillary_REF"],
     [("KIMBLE glass capillary\nsupported by sleeves only", [(9.0, 30.0, 28.0)]),
      ("Grease gap 0.3-0.5 mm\nto copper (no contact)", [(9.0, -14.0, 28.0)])]),
    ("Copper keeper + viewing slot",
     "Screwed metal-to-metal to the cold block. It cools the capillary from above and never touches the glass.",
     ["keeper_CU"],
     [(f"Viewing slot {P.slot_w} x {P.slot_l:g} mm\n45 deg chamfer (objective NA 0.40)", [(9.0, -2.0, N["keeper_top"])]),
      ("Copper keeper 1.0 mm", [("edge", "keeper_CU")])]),
    ("Spring clamp (stop-limited)",
     "Springs push the stack down onto the TEC through PEEK pads; rigid standoff columns limit travel.",
     group("peek_pad") + group("stop_column") + group("clamp_bar") + group("spring") + group("washer"),
     [("PEEK insulating pads (4x)", [("top", n) for n in group("peek_pad")[:2]]),
      ("Clamp bars (2x)", [("top", n) for n in group("clamp_bar")]),
      (f"Springs {P.spring_k:g} N/mm, ~35 N each", [("centre", n) for n in group("spring")[:2]]),
      ("Rigid M3 standoff columns\n(travel stop on SI-001 inserts)", [("centre", n) for n in group("stop_column")[2:]])]),
    ("Purged observation lid",
     "Dry-N2 purge, fused-silica window with heater ring, foam seal; vent to dew-point sensor on the far side.",
     group("lid_standoff") + ["gasket_FOAM", "lid_PRINT", "window_fused_silica_REF"],
     [("Fused-silica window 12.7 mm\n+ 0.25-0.5 W heater ring", [("top", "window_fused_silica_REF")]),
      ("Printed lid with observation well", [("edge", "lid_PRINT")]),
      ("Dry N2 purge inlet", [(48.0, 0.0, 25.0)]),
      ("Foam seal (gasket)", [("edge", "gasket_FOAM")])]),
]

SLUGS = ["platform", "connector_sleeves", "shim", "water_block", "tec", "cold_block_thermistor", "capillary", "keeper", "spring_clamp", "purged_lid"]

# ---------------------------------------------------------------------------------------------------------------
_poly: dict[str, vtk.vtkPolyData] = {}


def poly(name: str) -> vtk.vtkPolyData:
    if name not in _poly:
        r = vtk.vtkSTLReader(); r.SetFileName(str(STL / f"{name}.stl")); r.Update()
        clean = vtk.vtkCleanPolyData(); clean.SetInputConnection(r.GetOutputPort()); clean.Update()
        _poly[name] = clean.GetOutput()
    return _poly[name]


def anchor(a, dz: float = 0.0):
    if isinstance(a[0], str):
        kind, name = a
        b = poly(name).GetBounds()
        c = ((b[0] + b[1]) / 2, (b[2] + b[3]) / 2, (b[4] + b[5]) / 2)
        if kind == "top":
            return (c[0], c[1], b[5] + dz)
        if kind == "edge":
            return (b[1], b[2] + 0.25 * (b[3] - b[2]), b[5] + dz)
        return (c[0], c[1], c[2] + dz)
    return (a[0], a[1], a[2] + dz)


def actor(pd: vtk.vtkPolyData, rgb, opacity=1.0):
    nrm = vtk.vtkPolyDataNormals(); nrm.SetInputData(pd); nrm.SetFeatureAngle(35); nrm.SplittingOn(); nrm.Update()
    m = vtk.vtkPolyDataMapper(); m.SetInputConnection(nrm.GetOutputPort())
    a = vtk.vtkActor(); a.SetMapper(m)
    pr = a.GetProperty(); pr.SetColor(*rgb); pr.SetOpacity(opacity)
    pr.SetAmbient(0.18); pr.SetDiffuse(0.78); pr.SetSpecular(0.25); pr.SetSpecularPower(30)
    return a


def dim(rgb):
    g = 0.86
    return tuple(0.35 * c + 0.65 * g for c in rgb)


def clip(pd: vtk.vtkPolyData, origin, normal) -> vtk.vtkPolyData:
    """Keep the side the normal points to; cap the cut faces (closed surfaces)."""
    plane = vtk.vtkPlane(); plane.SetOrigin(*origin); plane.SetNormal(*normal)
    planes = vtk.vtkPlaneCollection(); planes.AddItem(plane)
    c = vtk.vtkClipClosedSurface(); c.SetInputData(pd); c.SetClippingPlanes(planes); c.GenerateFacesOn(); c.Update()
    return c.GetOutput()


def render(items, cam, offsets=None):
    """items: list of (name, rgb, opacity, polydata). Returns (rgb image array, world->pixel function)."""
    ren = vtk.vtkRenderer(); ren.SetBackground(1, 1, 1)
    ren.SetUseDepthPeeling(1); ren.SetMaximumNumberOfPeels(12); ren.SetOcclusionRatio(0.0)
    ren.UseFXAAOn()
    for name, rgb, op, pd in items:
        a = actor(pd, rgb, op)
        if offsets and name in offsets:
            a.SetPosition(0, 0, offsets[name])
        ren.AddActor(a)
    lk = vtk.vtkLightKit(); lk.SetKeyLightIntensity(0.85); lk.AddLightsToRenderer(ren)
    rw = vtk.vtkRenderWindow(); rw.SetOffScreenRendering(1); rw.SetSize(W, H); rw.SetMultiSamples(8); rw.SetAlphaBitPlanes(1)
    rw.AddRenderer(ren)
    c = ren.GetActiveCamera()
    c.SetFocalPoint(*cam["focal"]); c.SetPosition(*cam["pos"]); c.SetViewUp(0, 0, 1)
    c.SetParallelProjection(1); c.SetParallelScale(cam["scale"])
    ren.ResetCameraClippingRange()
    rw.Render()
    w2i = vtk.vtkWindowToImageFilter(); w2i.SetInput(rw); w2i.SetInputBufferTypeToRGB(); w2i.ReadFrontBufferOff(); w2i.Update()
    img = w2i.GetOutput()
    arr = vtk_to_numpy(img.GetPointData().GetScalars()).reshape(H, W, 3)[::-1]

    m = c.GetCompositeProjectionTransformMatrix(W / H, -1, 1)
    M = np.array([[m.GetElement(i, j) for j in range(4)] for i in range(4)])

    def to_px(p):
        v = M @ np.array([p[0], p[1], p[2], 1.0])
        x, y = v[0] / v[3], v[1] / v[3]
        return (x + 1) / 2 * W, H - (y + 1) / 2 * H

    return arr, to_px


def place_labels(ax, labels, to_px, offsets=None, xspan=(0.215, 0.785), fs=13.0, wrap_at=26):
    """Callouts in left/right margins, leaders to each anchor, height-aware spacing (no overlaps)."""
    import textwrap
    line_px = fs / 72 * DPI * 1.32
    entries = []
    for text, anchors in labels:
        pts = []
        for a in anchors:
            dz = 0.0
            if offsets and isinstance(a[0], str):
                dz = offsets.get(a[1], 0.0)
            pts.append(to_px(anchor(a, dz)))
        import re
        nb = "\u00a0"  # keep numbers with their units / operators on one line
        text = re.sub(r"(\d) (mm|N|W|A|V|C|deg)\b", rf"\1{nb}\2", text)
        text = re.sub(r"\b(z|dia|Imax|Vmax) (\d)", rf"\1{nb}\2", text)
        text = re.sub(r"(\S+) (->|x) (\S+)", rf"\1{nb}\2{nb}\3", text)
        body = "\n".join(l for part in text.split("\n") for l in textwrap.wrap(part, wrap_at, break_on_hyphens=False))
        hpx = body.count("\n") * line_px + line_px + 70
        cx = np.mean([p[0] for p in pts]); cy = np.mean([p[1] for p in pts])
        entries.append([body, pts, cx, cy, hpx])
    left = sorted([e for e in entries if e[2] < W * 0.5], key=lambda e: e[3])
    right = sorted([e for e in entries if e[2] >= W * 0.5], key=lambda e: e[3])
    top, bottom = 420, H - 60
    for col, xt, ha in ((left, W * xspan[0], "right"), (right, W * xspan[1], "left")):
        if not col:
            continue
        ys, prev = [], None
        for e in col:
            lo = top + e[4] / 2 if prev is None else ys[-1] + (prev[4] + e[4]) / 2 + 45
            ys.append(max(e[3], lo)); prev = e
        overflow = ys[-1] + col[-1][4] / 2 - bottom
        if overflow > 0:
            ys = [y - overflow for y in ys]
        for e, y in zip(col, ys):
            for px, py in e[1]:
                ax.plot([xt + (30 if ha == "right" else -30), px], [y, py], color="#2b2b2b", lw=1.3, zorder=3)
                ax.plot(px, py, "o", ms=6.5, color="#c0392b", mec="white", mew=1.0, zorder=4)
            ax.text(xt, y, e[0], ha=ha, va="center", multialignment="left", fontsize=fs, color="#111", weight="semibold", linespacing=1.25, zorder=5,
                    bbox=dict(boxstyle="round,pad=0.45", fc="white", ec="#555", lw=1.0))

def frame(arr, title, subtitle, step=None, total=None):
    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI)
    ax = fig.add_axes([0, 0, 1, 1]); ax.imshow(arr); ax.set_xlim(0, W); ax.set_ylim(H, 0); ax.axis("off")
    ax.add_patch(plt.Rectangle((0, 0), W, 390, color="white", alpha=0.92, zorder=1))
    tag = f"STEP {step} / {total}   " if step else ""
    ax.text(110, 140, tag + title, fontsize=24, weight="bold", color="#14213d", va="center")
    ax.text(110, 300, subtitle, fontsize=13, color="#333", va="center")
    return fig, ax


def save(fig, name):
    import time
    for attempt in range(10):  # an open image viewer can briefly lock the file on Windows
        try:
            fig.savefig(OUT / name, dpi=DPI)
            break
        except OSError:
            if attempt == 9:
                raise
            time.sleep(1.0)
    plt.close(fig)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    allnames = [n for s in STEPS for n in s[2]]
    cam = {"focal": (9.0, -6.0, 24.0), "pos": (9.0 + 260, -6.0 - 330, 24.0 + 240), "scale": 82.0}

    def op(name):
        return 0.55 if "capillary" in name else 0.35 if "window" in name else 1.0

    # --- assembly steps -------------------------------------------------------------------------------------
    done: list[str] = []
    for i, (title, sub, new, labels) in enumerate(STEPS, 1):
        items = [(n, dim(colour(n)), op(n), poly(n)) for n in done if n != "lid_PRINT"]
        items += [(n, colour(n), 0.45 if n == "lid_PRINT" else op(n), poly(n)) for n in new]
        arr, to_px = render(items, cam)
        fig, ax = frame(arr, title, sub, i, len(STEPS))
        place_labels(ax, labels, to_px)
        save(fig, f"step_{i:02d}_{SLUGS[i - 1]}.png")
        done += new

    # --- complete stack --------------------------------------------------------------------------------------
    items = [(n, colour(n), 0.22 if n == "lid_PRINT" else op(n), poly(n)) for n in allnames]
    arr, to_px = render(items, cam)
    th = R["thermal"]
    fig, ax = frame(arr, "Complete stack (lid shown translucent)",
                    f"Sample -30 C at ~2.4 A / 6.7 V (model); minimum ~{th['min_temp_at_5p5A_15V_C']:.0f} C at 5.5 A. "
                    "Dry-N2 purge, heated window, floating capillary.")
    place_labels(ax, [("Purged lid + heated window", [("top", "window_fused_silica_REF")]),
                      ("Spring clamp, stop-limited", [("top", "clamp_bar_1")]),
                      ("Copper cold block + keeper", [("edge", "keeper_CU")]),
                      ("Marlow TEC", [("edge", "marlow_tr060_6_5_40_01LS_REF")]),
                      ("Water block", [(29.0, -60.0, N["block_top"] - 4)]),
                      ("Inlet sleeve", [("top", "inlet_sleeve_REF")]),
                      ("Outlet sleeve", [("top", "outlet_sleeve_REF")]),
                      ("KIMBLE capillary", [(9.0, -38.0, 28.0)]),
                      ("SI-001 platform", [(55.0, -38.0, 4.0)])], to_px)
    save(fig, "step_11_complete_stack.png")

    # exterior (opaque lid)
    items = [(n, colour(n), op(n), poly(n)) for n in allnames]
    arr, _ = render(items, cam)
    fig, ax = frame(arr, "Complete stack - exterior", "As assembled on the microscope: top-lit, imaged through the window.")
    save(fig, "step_12_complete_exterior.png")

    # exploded
    offsets, z = {}, 0.0
    for i, (title, sub, new, _) in enumerate(STEPS):
        if i == len(STEPS) - 1:
            z += 30.0  # lid clears the clamp columns
        for n in new:
            offsets[n] = z
        z += 13.0
    zc = 30.0 + z / 2
    cam_x = {"focal": (9.0, -6.0, zc), "pos": (9.0 + 260, -6.0 - 330, zc + 150), "scale": 140.0}
    items = [(n, colour(n), op(n), poly(n)) for n in allnames]
    arr, to_px = render(items, cam_x, offsets)
    fig, ax = frame(arr, "Exploded view - assembly order bottom to top", "Each part is assembled independently; order matches steps 1-10.")
    place_labels(ax, [(f"{i}. {s[0].split(' (')[0].split(':')[0]}", [("centre", s[2][0])]) for i, s in enumerate(STEPS, 1)],
                 to_px, offsets)
    save(fig, "step_13_exploded.png")

    # section across the capillary at the viewed sample (Y = -2.0), through the MP-2444 bore
    cy = P.center_y
    items = []
    for n in allnames:
        pd = clip(poly(n), (0, cy, 0), (0, 1, 0))
        if pd.GetNumberOfCells():
            items.append((n, colour(n), 1.0 if n != "lid_PRINT" else 1.0, pd))
    cam_c = {"focal": (12.0, cy, 28.0), "pos": (12.0 + 70, cy - 320, 28.0 + 80), "scale": 15.5}
    arr, to_px = render(items, cam_c)
    sp = R["thermal"]["sensor_placement"]
    z_tec = 0.5 * (N["tec_bottom"] + N["tec_top"])
    fig, ax = frame(arr, "Section at the viewed sample - cold zone detail",
                    "Cut at Y = -2.0 across the capillary. Glass floats in grease: copper never touches it, the TEC does not load it.")
    place_labels(ax, [("KIMBLE capillary (glass, cut)", [(P.axis_x, cy, N["capillary_bottom"] + 2.2)]),
                      (f"Viewing slot {P.slot_w} mm in copper keeper", [(P.axis_x, cy, N["keeper_top"])]),
                      (f"Groove floor clearance {N['clear_floor_to_capillary']:.2f} mm (grease)", [(P.axis_x, cy, N["groove_floor"])]),
                      (f"MP-2444 bore: 0.6 mm copper to groove,\ntip {sp['tip_to_capillary_axis_mm']} mm from capillary axis",
                       [(sp["tip_x"] + 1.0, cy, sp["z"])]),
                      ("Copper cold block", [(24.0, cy, N["cb_bottom"] + 1.0)]),
                      ("Marlow TEC", [(24.0, cy, z_tec)]),
                      ("Water block", [(24.0, cy, N["block_top"] - 1.5)]),
                      ("Fused-silica window + heater ring", [(P.axis_x + 3, cy, N["window_bottom"] + 0.5)])], to_px)
    save(fig, "step_14_section_cold_zone.png")

    # --- CAP500 architecture map ------------------------------------------------------------------------------
    items = [(n, colour(n), 0.22 if n == "lid_PRINT" else op(n), poly(n)) for n in allnames]
    arr, _ = render(items, cam)
    fig = plt.figure(figsize=(W / DPI, H / DPI), dpi=DPI)
    a0 = fig.add_axes([0.0, 0.08, 0.42, 0.78]); a0.imshow(arr[300:H - 150, 700:W - 700]); a0.axis("off")
    fig.text(0.03, 0.93, "How the stack maps to a Linkam CAP500-style capillary stage", fontsize=22, weight="bold", color="#14213d")
    fig.text(0.03, 0.885, "Same functional architecture; different actuation, range and pressure class.", fontsize=12.5, color="#333")
    rows = [
        ("Function", "Linkam CAP500 (published)", "This stack (Rev B)", ""),
        ("Capillary held in a\ntemperature-controlled block", "Capillary in heated / LN2-cooled block,\nup to 50 mm controlled length",
         "Floating KIMBLE capillary in grease-filled\ncopper groove, 40 mm cold block", "same"),
        ("Heating / cooling", "Resistive heater + LN2 cooling", "Marlow Peltier on water block\n(bipolar drive heats too)", "differs"),
        ("Temperature range", "< -195 C to 500 C", "~-30 C at 2.4 A (model), ~-49 C min;\nheating limited by TEC/grease", "differs"),
        ("Sensor near sample", "Sensor in the temperature block", "MP-2444 thermistor 1.9 mm from axis", "same"),
        ("Viewing", "Top window + bottom window\n(transmitted light)", "Top window only, top-lit by camera;\n1.4 mm slot, NA 0.40", "partial"),
        ("Atmosphere control", "Sealed lid, gas purge", "Sealed lid, dry-N2 purge, heated window,\ndew-point sensor on vent", "same"),
        ("Capillary feed-through", "Capillary passes through stage ends", "Tested connector sleeves at inlet/outlet", "same"),
        ("Pressure", "High-pressure quartz capillary\n(~600 bar reported)", "Nonpressurized (KIMBLE glass);\nSI-001 inserts reserved for a cartridge", "differs"),
        ("Controller", "Linkam controller + software", "TE Technology TEC controller\n(+ planned real-time web app)", "same"),
    ]
    a1 = fig.add_axes([0.43, 0.07, 0.555, 0.78]); a1.axis("off")
    colx = [0.0, 0.25, 0.60, 0.94]
    rh = 1.0 / len(rows)
    tagc = {"same": "#2e7d32", "partial": "#b7791f", "differs": "#c0392b"}
    for r, row in enumerate(rows):
        y = 1 - (r + 0.5) * rh
        if r == 0:
            a1.add_patch(plt.Rectangle((0, 1 - rh), 1, rh, color="#14213d", transform=a1.transAxes))
        elif r % 2 == 0:
            a1.add_patch(plt.Rectangle((0, 1 - (r + 1) * rh), 1, rh, color="#f1f3f7", transform=a1.transAxes))
        for c, txt in enumerate(row[:3]):
            a1.text(colx[c] + 0.008, y, txt, fontsize=9.2, va="center", transform=a1.transAxes,
                    color="white" if r == 0 else "#1b1b1b", weight="bold" if (r == 0 or c == 0) else "normal")
        if r:
            a1.text(colx[3] + 0.005, y, row[3], fontsize=9.2, va="center", transform=a1.transAxes, color=tagc[row[3]], weight="bold")
    fig.text(0.43, 0.035, "CAP500 values from Linkam product page and press reports (pressure figure from a 2013 report; confirm with Linkam). "
             "Stack values are model/CAD results pending physical tests.", fontsize=6.3, color="#777")
    fig.savefig(OUT / "step_15_cap500_comparison.png", dpi=DPI)
    plt.close(fig)
    print("\n".join(sorted(p.name for p in OUT.glob("*.png"))))


if __name__ == "__main__":
    main()
