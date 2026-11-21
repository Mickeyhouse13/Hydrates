"""Build the KIMBLE Rev B stack: SI-001 insert platform, floating-capillary cold block, spring clamp, purged lid.

Usage (CadQuery environment):
    .venv-cad/Scripts/python.exe scripts/build_kimble_stack_revb.py <PlatformV5.stl>

Outputs (outputs/kimble_stack_revb/):
    step/ + stl/          every part separately, plus the full assembly STEP
    *_modifier.stl        slicer modifier volumes (insert reinforcement)
    assembly_render.png   isometric cutaway
    assembly_drawing.png  YZ / XZ sections with stack heights + BOM
    bom.csv               bill of materials with evidence class
    printable_checks.json mesh checks of printed parts
    revb_report.json      all analyses (tolerance, thermal, optical, humidity, inserts)
    ENGINEERING_REPORT.md human-readable report

Parameters and analyses live in src/mh100/cad/kimble_stack.py. Status: PLANNING_ONLY, NONPRESSURIZED.
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import pathlib
import sys

import cadquery as cq
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from mpl_toolkits.mplot3d.art3d import Poly3DCollection
from OCP.BRepBuilderAPI import BRepBuilderAPI_MakeSolid, BRepBuilderAPI_Sewing
from OCP.BRepTools import BRepTools_WireExplorer
from OCP.ShapeUpgrade import ShapeUpgrade_UnifySameDomain
from OCP.StlAPI import StlAPI_Reader
from OCP.TopAbs import TopAbs_SHELL
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS, TopoDS_Shape

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from mh100.cad import kimble_stack as K  # noqa: E402
from render_platform_stl_review import load_stl  # noqa: E402

OUT = ROOT / "outputs" / "kimble_stack_revb"
V5_SHA256 = "566886F43FA5A11CB98926391A3177EEA3C344F88654D54FC457DC7DD9303781"
P = K.P
N = K.nominal_stack(P)
AX, CY = P.axis_x, P.center_y
PLACEHOLDER_BUILD_VOLUME = (256.0, 256.0, 256.0)  # PLACEHOLDER - owner printer profile not supplied


def box(x0, x1, y0, y1, z0, z1):
    return cq.Workplane("XY").box(x1 - x0, y1 - y0, z1 - z0, centered=False).translate((x0, y0, z0))


def cyl_z(x, y, z0, h, d):
    return cq.Workplane("XY").workplane(offset=z0).center(x, y).circle(d / 2).extrude(h)


def hexagon_z(x, y, z0, h, af):
    return cq.Workplane("XY").workplane(offset=z0).center(x, y).polygon(6, af / math.cos(math.pi / 6)).extrude(h)


# ------------------------------------------------------------------------------------------------
# Platform: PlatformV5 body + SI-001 inserts + floor pocket (only changes to the tested part)
# ------------------------------------------------------------------------------------------------
def v5_solids(stl_path: pathlib.Path):
    digest = hashlib.sha256(stl_path.read_bytes()).hexdigest().upper()
    if digest != V5_SHA256:
        raise SystemExit(f"PlatformV5.stl hash mismatch {digest}")
    shape = TopoDS_Shape()
    StlAPI_Reader().Read(shape, str(stl_path))
    sew = BRepBuilderAPI_Sewing(1e-4)
    sew.Add(shape)
    sew.Perform()
    exp = TopExp_Explorer(sew.SewedShape(), TopAbs_SHELL)
    solids = []
    while exp.More():
        solid = BRepBuilderAPI_MakeSolid(TopoDS.Shell_s(exp.Current())).Solid()
        unify = ShapeUpgrade_UnifySameDomain(solid, True, True, True)
        unify.Build()
        s = cq.Solid(unify.Shape())
        if s.Volume() < 0:
            s = cq.Solid(s.wrapped.Reversed())
        solids.append(s)
        exp.Next()
    solids.sort(key=lambda s: -abs(s.Volume()))
    return solids[0], solids[1:]


def platform_modified(body: cq.Solid):
    ch0, ch1 = K.INPUTS["channel_x"][0]
    g0, g1 = K.INPUTS["outlet_gap_x"][0]
    floor = N["pocket_floor"]
    cut = box(ch0, ch1, P.pocket_y[0], P.pocket_y[1], floor, K.INPUTS["v5_floor_z"][0] + 0.01)
    for x0, x1 in ((ch0, g0), (g1, ch1)):
        cut = cut.union(box(x0, x1, P.nozzle_relief_y[0], P.nozzle_relief_y[1] + 0.01, floor, K.INPUTS["v5_floor_z"][0] + 0.01))
    holes = None
    for x in P.insert_xs:
        for y in P.insert_ys:
            h = cyl_z(x, y, K.INPUTS["v5_top_z"][0] - P.insert_hole_depth, P.insert_hole_depth + 0.5, P.insert_hole_d)
            holes = h if holes is None else holes.union(h)
    plat = cq.Workplane("XY").add(body).cut(cut).cut(holes)
    modifier = None
    for x in P.insert_xs:
        for y in P.insert_ys:
            m = cyl_z(x, y, K.INPUTS["v5_top_z"][0] - P.insert_hole_depth - 2.0, P.insert_hole_depth + 2.0, P.insert_reinforce_d)
            modifier = m if modifier is None else modifier.union(m)
    return plat, modifier


# ------------------------------------------------------------------------------------------------
# Stack parts
# ------------------------------------------------------------------------------------------------
def cold_block():
    half = P.cb_xy / 2
    b = box(AX - half, AX + half, CY - half, CY + half, N["cb_bottom"], N["cb_top"]).edges("|Z").fillet(1.0)
    groove = box(AX - P.groove_w / 2, AX + P.groove_w / 2, CY - half - 1, CY + half + 1, N["groove_floor"], N["cb_top"] + 1)
    therm_z = 0.5 * (N["cb_bottom"] + N["cb_top"])
    therm = (cq.Workplane("YZ").workplane(offset=AX + half - P.thermistor_depth)
             .center(CY + P.thermistor_y_offset, therm_z).circle(P.thermistor_d / 2).extrude(P.thermistor_depth + 1))
    taps = None
    for sx in (-1, 1):
        for sy in (-1, 1):
            t = cyl_z(AX + sx * P.keeper_screw_dx, CY + sy * P.keeper_screw_dy, N["cb_top"] - 3.0, 3.5, 1.6)
            taps = t if taps is None else taps.union(t)
    dimples = None
    for sx in (-1, 1):
        for sy in (-1, 1):
            d = cyl_z(AX + sx * P.pad_dx, CY + sy * P.pad_dy, N["cb_top"] - 0.4, 1.0, 3.2)
            dimples = d if dimples is None else dimples.union(d)
    return b.cut(groove).cut(therm).cut(taps).cut(dimples), therm_z


def keeper():
    k = box(AX - P.keeper_w / 2, AX + P.keeper_w / 2, CY - P.keeper_l / 2, CY + P.keeper_l / 2, N["cb_top"], N["keeper_top"])
    top_w = P.slot_w + 2 * P.keeper_t * math.tan(math.radians(P.slot_chamfer_deg))
    slot = (cq.Workplane("XY").workplane(offset=N["keeper_top"] + 0.001).center(AX, CY)
            .slot2D(P.slot_l + (top_w - P.slot_w), top_w, angle=90)
            .extrude(-(P.keeper_t + 0.01), taper=P.slot_chamfer_deg))
    holes = None
    for sx in (-1, 1):
        for sy in (-1, 1):
            h = cyl_z(AX + sx * P.keeper_screw_dx, CY + sy * P.keeper_screw_dy, N["cb_top"] - 0.1, P.keeper_t + 0.2, 2.2)
            holes = h if holes is None else holes.union(h)
    return k.cut(slot).cut(holes)


def pads():
    out = []
    for sx in (-1, 1):
        for sy in (-1, 1):
            x, y = AX + sx * P.pad_dx, CY + sy * P.pad_dy
            out.append(cyl_z(x, y, N["cb_top"], P.pad_h, P.pad_d).union(cyl_z(x, y, N["cb_top"] - 0.38, 0.4, 3.0)))
    return out


def clamp_bars():
    bars = []
    x0, x1 = P.insert_xs[0] - 5.0, P.insert_xs[1] + 5.0
    for y in P.insert_ys:
        b = box(x0, x1, y - P.bar_w / 2, y + P.bar_w / 2, N["pad_top"], N["bar_top"])
        for x in P.insert_xs:
            b = b.cut(cyl_z(x, y, N["pad_top"] - 1, P.bar_t + 2, 6.8))
        bars.append(b)
    return bars


def column_hardware():
    cols, springs, washers, tops = [], [], [], []
    z_top = N["column_top"]
    for x in P.insert_xs:
        for y in P.insert_ys:
            cols.append(hexagon_z(x, y, K.INPUTS["v5_top_z"][0], P.column_length, 5.5))
            springs.append(cyl_z(x, y, N["bar_top"], N["spring_installed"], 8.6).cut(cyl_z(x, y, N["bar_top"] - 1, N["spring_installed"] + 2, P.spring_id_min)))
            washers.append(cyl_z(x, y, z_top, P.washer_t, 10.0).cut(cyl_z(x, y, z_top - 1, 3, 3.2)))
            tops.append(hexagon_z(x, y, z_top + P.washer_t, P.lid_top_standoff_l, 5.5))
    return cols, springs, washers, tops


def lid():
    x0, x1 = -30.0, 48.0
    y0, y1 = -42.0, 41.0
    w = P.lid_wall
    roof0, roof1 = N["lid_roof_under"], N["lid_roof_top"]
    skirt = N["skirt_bottom"]
    block_skirt = N["block_top"] + P.gasket_compressed
    outer = box(x0, x1, y0, y1, skirt, roof1)
    inner = box(x0 + w, x1 - w, y0 + w, y1 - w, skirt - 1, roof0)
    shell = outer.cut(inner)
    # -Y end wall steps up over the water block (seals on the block-top strip)
    ch0, ch1 = K.INPUTS["channel_x"][0]
    shell = shell.cut(box(ch0, ch1, y0 - 1, y0 + w + 1, skirt - 1, block_skirt))
    # capillary + TEC-lead notches (-Y), outlet-sleeve notch (+Y)
    shell = shell.cut(box(AX - 1.5, AX + 1.5, y0 - 1, y0 + w + 1, block_skirt - 1, 31.0))
    shell = shell.cut(box(20.0, 26.0, y0 - 1, y0 + w + 1, block_skirt - 1, 27.0))
    g0, g1 = K.INPUTS["outlet_gap_x"][0]
    shell = shell.cut(box(g0, g1, y1 - w - 1, y1 + 1, skirt - 1, 31.0))
    # observation well: narrow between the clamp bars, wide above them
    wide_z = N["bar_top"] + 0.5
    well_low = cyl_z(AX, CY, N["ledge_bottom"], wide_z - N["ledge_bottom"], P.well_id_low + 2 * P.well_wall)
    well_high = cyl_z(AX, CY, wide_z, roof1 - wide_z, P.well_id_high + 2 * P.well_wall)
    shell = shell.union(well_low).union(well_high)
    shell = shell.cut(cyl_z(AX, CY, N["window_bottom"], roof1, P.well_id_low))
    shell = shell.cut(cyl_z(AX, CY, wide_z, roof1, P.well_id_high))
    shell = shell.cut(cyl_z(AX, CY, N["ledge_bottom"] - 1, 3, P.ledge_aperture_d))
    shell = shell.cut(cyl_z(AX, CY, N["window_bottom"], P.window_t + 0.3, P.window_d + 0.2))
    # lid screws (into top standoffs) and gas ports
    for x in P.insert_xs:
        for y in P.insert_ys:
            shell = shell.cut(cyl_z(x, y, roof0 - 1, P.lid_roof_t + 2, 3.4))
    port_z = 25.0
    inlet = cq.Workplane("YZ").workplane(offset=x1 - w - 3).center(0.0, port_z).circle(3.5).extrude(w + 3)
    vent = cq.Workplane("YZ").workplane(offset=x0).center(20.0, port_z).circle(3.5).extrude(w + 3)
    shell = shell.union(inlet).union(vent)
    shell = shell.cut(cq.Workplane("YZ").workplane(offset=x1 - w - 4).center(0.0, port_z).circle(2.1).extrude(w + 6))
    shell = shell.cut(cq.Workplane("YZ").workplane(offset=x0 - 1).center(20.0, port_z).circle(2.1).extrude(w + 6))
    return shell


def gasket():
    x0, x1, y0, y1, w = -30.0, 48.0, -42.0, 41.0, P.lid_wall
    ring = box(x0, x1, y0, y1, 15.5, N["skirt_bottom"]).cut(box(x0 + w, x1 - w, y0 + w, y1 - w, 15.0, 18.0))
    ch0, ch1 = K.INPUTS["channel_x"][0]
    g0, g1 = K.INPUTS["outlet_gap_x"][0]
    ring = ring.cut(box(ch0, ch1, y0 - 1, y0 + w + 1, 15.0, 18.0)).cut(box(g0, g1, y1 - w - 1, y1 + 1, 15.0, 18.0))
    strip = box(ch0 + 0.3, ch1 - 0.3, y0, y0 + w, N["block_top"], N["block_top"] + P.gasket_compressed)
    return ring.union(strip)


def reference_parts():
    floor = N["pocket_floor"]
    refs = {}
    refs["shim_stainless"] = box(-11.0, 29.0, -42.0, 38.0, floor, floor + N["shim"])
    refs["water_block_40x80x12_REF"] = box(-11.0, 29.0, -42.0, 38.0, N["block_bottom"], N["block_top"])
    nz = N["block_bottom"] + 6.0
    noz = None
    for x in (AX - 13.75, AX + 13.75):
        n_ = cq.Workplane("XZ").workplane(offset=42.0).center(x, nz).circle(4.75).extrude(16.0)
        noz = n_ if noz is None else noz.union(n_)
    refs["water_block_nozzles_REF"] = noz
    t = K.INPUTS["tec_ceramic"][0][0]
    tec = box(AX - t / 2, AX + t / 2, CY - t / 2, CY + t / 2, N["tec_bottom"], N["tec_top"])
    porch = box(AX - t / 2, AX + t / 2, CY - t / 2 - 4.57, CY - t / 2, N["tec_bottom"], N["tec_bottom"] + 0.8)
    refs["marlow_tr060_6_5_40_01LS_REF"] = tec.union(porch)
    cap_c = N["capillary_center_ref"]
    y_mid = 0.5 * (-42.5 + 38.0)
    capi = (cq.Workplane("XZ").workplane(offset=-(y_mid + 50.0)).center(AX, cap_c).circle(2.05 / 2).circle(1.65 / 2).extrude(100.0))
    refs["kimble_capillary_REF"] = capi
    sl_h = 14.9
    for key, y_start in (("outlet_sleeve_REF", 38.0), ("inlet_sleeve_REF", -62.5)):
        tube = cq.Workplane("XZ").workplane(offset=-y_start).center(AX, 28.0).circle(2.1).extrude(-20.0)
        bore = cq.Workplane("XZ").workplane(offset=-y_start + 1).center(AX, 28.0).circle(1.1).extrude(-22.0)
        refs[key] = box(AX - 6, AX + 6, y_start, y_start + 20.0, 11.0, 11.0 + sl_h).union(tube).cut(bore)
    refs["window_fused_silica_REF"] = cyl_z(AX, CY, N["window_bottom"], P.window_t, P.window_d)
    return refs


# ------------------------------------------------------------------------------------------------
# Outputs
# ------------------------------------------------------------------------------------------------
def export(parts: dict, color_of: dict):
    (OUT / "step").mkdir(parents=True, exist_ok=True)
    (OUT / "stl").mkdir(parents=True, exist_ok=True)
    asm = cq.Assembly(name="kimble_stack_revb")
    for name, wp in parts.items():
        cq.exporters.export(wp, str(OUT / "step" / f"{name}.step"))
        cq.exporters.export(wp, str(OUT / "stl" / f"{name}.stl"), tolerance=0.02, angularTolerance=0.15)
        asm.add(wp, name=name, color=cq.Color(*color_of.get(name, (0.7, 0.7, 0.7, 1.0))))
    asm.export(str(OUT / "step" / "ASSEMBLY_kimble_stack_revb.step"))


def tess(wp, tol=0.15):
    verts, tris = wp.val().tessellate(tol, 0.3)
    v = np.array([(p.x, p.y, p.z) for p in verts])
    return v[np.array(tris)] if len(tris) else np.zeros((0, 3, 3))


def render(parts, color_of, path):
    fig = plt.figure(figsize=(15, 8), facecolor="white")
    for i, (title, cut) in enumerate((("Assembly, lid removed", False), ("Cutaway at X = 9 with lid (capillary plane)", True))):
        ax = fig.add_subplot(1, 2, i + 1, projection="3d")
        polys, cols = [], []
        for name, wp in parts.items():
            t = tess(wp)
            if cut:
                t = t[t[:, :, 0].mean(1) <= AX + 0.05]
            c = color_of.get(name, (0.7, 0.7, 0.7, 1.0))
            if not cut and name in ("lid_PRINT", "gasket_FOAM"):
                continue
            alpha = 0.35 if name == "lid_PRINT" else c[3]
            polys.append(t)
            cols += [(c[0], c[1], c[2], alpha)] * len(t)
        ax.add_collection3d(Poly3DCollection(np.concatenate(polys), facecolors=cols, edgecolor=(0, 0, 0, 0.08), linewidths=0.05))
        ax.set_xlim(-45, 65); ax.set_ylim(-80, 60); ax.set_zlim(0, 60)
        ax.set_box_aspect((110, 140, 60))
        ax.view_init(elev=24, azim=-58 if not cut else -20)
        ax.set_xlabel("X"); ax.set_ylabel("Y (capillary)"); ax.set_zlabel("Z")
        ax.set_title(title)
    fig.suptitle("KIMBLE Rev B stack on PlatformV5 + SI-001 inserts - PLANNING_ONLY, NONPRESSURIZED", color="#a33")
    fig.savefig(path, dpi=130, bbox_inches="tight")
    plt.close(fig)


def section_polys(wp, plane: str, at: float):
    """Cross-section faces of a part with plane X=at ('YZ') or Y=at ('XZ'); returns list of (u,v) polygons."""
    big = 400
    if plane == "YZ":
        face = cq.Face.makePlane(big, big, basePnt=(at, 0, 0), dir=(1, 0, 0))
    elif plane == "XY":
        face = cq.Face.makePlane(big, big, basePnt=(0, 0, at), dir=(0, 0, 1))
    else:
        face = cq.Face.makePlane(big, big, basePnt=(0, at, 0), dir=(0, 1, 0))
    try:
        sec = wp.val().intersect(face)
    except Exception:
        return []
    polys = []
    for f in sec.Faces():
        outer = f.outerWire()
        for wire in [outer] + list(f.innerWires()):
            pts = []
            exp = BRepTools_WireExplorer(TopoDS.Wire_s(wire.wrapped))
            while exp.More():
                e = cq.Edge(exp.Current())
                ts = np.linspace(0, 1, 12 if e.geomType() != "LINE" else 2)
                seg = [e.positionAt(t) for t in ts]
                if pts and (seg[0] - pts[-1]).Length > 1e-3 and (seg[-1] - pts[-1]).Length < (seg[0] - pts[-1]).Length:
                    seg = seg[::-1]
                pts += seg
                exp.Next()
            uv = [((p.y, p.z) if plane == "YZ" else (p.x, p.y) if plane == "XY" else (p.x, p.z)) for p in pts]
            polys.append((uv, wire is not outer))
    return polys


def drawing(parts, color_of, bom_rows, path):
    fig = plt.figure(figsize=(17, 11), facecolor="white")
    gs = fig.add_gridspec(2, 2, height_ratios=[1.0, 0.85])
    for k, (plane, at, title, lim) in enumerate((("YZ", AX, "Section A-A: X = 9.0 (capillary axis)", (-80, 62)),
                                                  ("XZ", CY, "Section B-B: Y = -2.0 (cold-zone centre)", (-45, 63)))):
        ax = fig.add_subplot(gs[0, k])
        for name, wp in parts.items():
            c = color_of.get(name, (0.7, 0.7, 0.7, 1.0))
            for uv, hole in section_polys(wp, plane, at):
                xy = np.array(uv)
                ax.fill(xy[:, 0], xy[:, 1], color="white" if hole else c[:3], alpha=1.0 if hole else 0.85, lw=0.4, ec="k")
        if plane == "YZ":
            for txt, (u, v), (tu, tv) in (("capillary (floats)", (-30, N["capillary_center_ref"]), (-75, 40)),
                                         ("cold block Cu", (12, 28), (30, 47)), ("keeper + slot", (2, 30.0), (-20, 54)),
                                         ("TEC -01LS", (-15, 23.5), (-60, 30)), ("water block", (0, 15), (-30, 4)),
                                         ("shim", (20, 9.3), (45, 4)), ("window + heater", (-2, 33.5), (15, 54)),
                                         ("clamp bar", (-19, 34), (-58, 50))):
                ax.annotate(txt, (u, v), (tu, tv), fontsize=7, arrowprops=dict(arrowstyle="-", lw=0.5))
        ax.set_xlim(*lim); ax.set_ylim(0, 58); ax.set_aspect("equal"); ax.grid(alpha=0.25)
        ax.set_title(title, fontsize=11); ax.set_xlabel("Y mm" if plane == "YZ" else "X mm"); ax.set_ylabel("Z mm")
    ax = fig.add_subplot(gs[1, 0]); ax.axis("off")
    keys = ["pocket_floor", "shim", "block_top", "tec_top", "cb_bottom", "groove_floor", "capillary_bottom", "capillary_top_max",
            "cb_top", "keeper_top", "pad_top", "bar_top", "column_top", "window_bottom", "window_top", "lid_roof_top"]
    rows = [[k, f"{N[k]:.3f}"] for k in keys] + [["spring force / screw N", f"{N['spring_force_N']:.1f}"],
                                                   ["floor clearance (nom)", f"{N['clear_floor_to_capillary']:.3f}"],
                                                   ["top clearance (min OD 2.2)", f"{N['clear_capillary_top_to_keeper_min']:.3f}"]]
    tbl = ax.table(cellText=rows, colLabels=["stack level (z, mm, V5 frame)", "value"], loc="upper left", colWidths=[0.55, 0.2])
    tbl.auto_set_font_size(False); tbl.set_fontsize(8)
    ax = fig.add_subplot(gs[1, 1]); ax.axis("off")
    cells = [[r["item"], r["qty"], r["part"][:44], r["material"][:26], r["evidence"]] for r in bom_rows]
    tbl = ax.table(cellText=cells, colLabels=["#", "qty", "part", "material", "ev."], loc="upper left", colWidths=[0.05, 0.05, 0.52, 0.3, 0.08])
    tbl.auto_set_font_size(False); tbl.set_fontsize(7)
    fig.suptitle("KIMBLE Rev B stack - assembly drawing (PLANNING_ONLY; not a fabrication release; NONPRESSURIZED)", color="#a33", fontsize=13)
    fig.savefig(path, dpi=120, bbox_inches="tight")
    plt.close(fig)


BOM = [
    # part key, qty, part, material/spec, source, evidence
    ("platform_v5_si001_PRINT", 1, "PlatformV5 + SI-001 insert holes + 2.0 mm floor pocket", "as tested V5 material (PETG/ASA preferred)", "print", "ED+CALC"),
    ("-", 4, "M3 heat-set insert, 5.7 mm long, hole 4.0 mm", "brass", "buy", "ASM"),
    ("shim_stainless", 1, f"Shim under water block, selected from 0.1/0.2/0.5/1.0 (nominal {N['shim']:.1f})", "stainless 40 x 80", "buy/cut", "CALC"),
    ("water_block_40x80x12_REF", 1, "40 x 80 x 12 water-cooling block (existing)", "aluminium", "owned", "VP"),
    ("marlow_tr060_6_5_40_01LS_REF", 1, "Marlow TR060-6.5-40-01LS (lapped, sealed)", "Bi2Te3 / Al2O3", "buy", "MP"),
    ("-", 2, "Thermal grease bond lines (hot + cold side)", "k >= 3 W/mK grease (ASM)", "buy", "ASM"),
    ("cold_block_revb_CU", 1, "Cold block: top-open groove, MP-2444 bore beside capillary (0.6 mm Cu), keeper taps", "copper C110", "machine", "CALC"),
    ("keeper_CU", 1, "Keeper plate 12 x 30 x 1 with chamfered viewing slot", "copper C110", "machine", "CALC"),
    ("-", 4, "M2 x 4 screw (keeper)", "A2 stainless", "buy", "-"),
    ("peek_pad", 4, "Insulating pad dia 6 x 2 with dia 3 spigot", "PEEK", "machine", "CALC"),
    ("clamp_bar", 2, "Clamp bar 79.25 x 10 x 5", "6061-T6", "machine", "CALC"),
    ("stop_column", 4, f"M3 M-F hex standoff 5.5 AF x {P.column_length:.0f} mm (travel stop)", "stainless/brass", "buy", "ASM"),
    ("spring", 4, f"Compression spring ID >= {P.spring_id_min} OD <= 8.6, L0 {P.spring_free}, k {P.spring_k} N/mm", "music wire / 302 SS", "buy", "ASM"),
    ("washer", 4, "Washer OD 10 x 0.5, ID 3.2", "stainless", "buy", "-"),
    ("lid_standoff", 4, f"M3 M-F hex standoff 5.5 AF x {P.lid_top_standoff_l:.0f} mm", "stainless/brass", "buy", "ASM"),
    ("lid_PRINT", 1, "Purged observation lid with well, window seat, N2 inlet + vent ports", "PETG or ASA", "print", "CALC"),
    ("gasket_FOAM", 1, "Stepped lid gasket, 3 mm closed-cell foam", "silicone/EPDM foam", "cut", "ASM"),
    ("window_fused_silica_REF", 1, "Window dia 12.7 x 1.0", "UV fused silica", "buy", "ASM"),
    ("-", 1, "Window heater ring 0.25-0.5 W (OD 12.7 / ID 9)", "polyimide film heater", "buy", "CALC"),
    ("-", 4, "M3 thumb screw (lid)", "-", "buy", "-"),
    ("-", 2, "4 mm push-in tube fitting / barb (N2 in, vent)", "-", "buy", "ASM"),
    ("-", 1, "Dew-point transmitter on vent line, range covering <= -50 C Td", "-", "buy", "ASM"),
    ("-", 1, "Dry N2 supply + regulator + rotameter 0-1 slpm", "-", "buy", "ASM"),
    ("-", 1, "MP-2444 thermistor (existing)", "TE Technology", "owned", "UR"),
    ("-", 1, "TE Technology RS485 PID controller (existing, model unidentified)", "TE Technology", "owned", "UR"),
    ("kimble_capillary_REF", 1, "KIMBLE 34500-99 capillary, 100 mm (NONPRESSURIZED)", "borosilicate", "buy", "MP"),
    ("outlet_sleeve_REF", 2, "Connector sleeves (existing, tested)", "print", "owned", "ED+UR"),
]


def mesh_checks(stl_path: pathlib.Path, wall_design_min: float) -> dict:
    tris = load_stl(stl_path)
    v = tris.reshape(-1, 3).round(4)
    _, inv = np.unique(v, axis=0, return_inverse=True)
    f = inv.reshape(-1, 3)
    edges = np.sort(np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]]), axis=1)
    _, counts = np.unique(edges, axis=0, return_counts=True)
    n = np.cross(tris[:, 1] - tris[:, 0], tris[:, 2] - tris[:, 0])
    area = np.linalg.norm(n, axis=1) / 2
    nz = n[:, 2] / np.maximum(np.linalg.norm(n, axis=1), 1e-12)
    zmin = tris[:, :, 2].min()
    on_bed = np.isclose(tris[:, :, 2].max(1), zmin, atol=1e-3)
    overhang = (nz < -math.cos(math.radians(45))) & ~on_bed
    ext = np.ptp(tris.reshape(-1, 3), axis=0)
    return {"watertight_manifold": bool(np.all(counts == 2)), "triangles": int(len(tris)),
            "bbox_mm": ext.round(2).tolist(), "fits_placeholder_volume": bool(np.all(ext <= np.array(PLACEHOLDER_BUILD_VOLUME))),
            "overhang_gt45_area_fraction_as_modelled": round(float(area[overhang].sum() / area.sum()), 3),
            "min_design_wall_mm": wall_design_min, "wall_ok_0p4_nozzle_x3": wall_design_min >= 1.2,
            "note": "Sampled geometric checks, not a slicer; placeholder build volume (owner printer profile required)."}


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("platform_v5_stl", type=pathlib.Path)
    args = ap.parse_args()
    OUT.mkdir(parents=True, exist_ok=True)

    body, detached = v5_solids(args.platform_v5_stl)
    plat, modifier = platform_modified(body)
    for d in detached:  # V5 nub = inlet-sleeve axial stop (fused in the tested print, owner photo)
        plat = plat.union(cq.Workplane("XY").add(d))
    cb, therm_z = cold_block()
    cols, springs, washers, tops = column_hardware()
    parts = {"platform_v5_si001_PRINT": plat, "cold_block_revb_CU": cb, "keeper_CU": keeper()}
    for i, p in enumerate(pads(), 1):
        parts[f"peek_pad_{i}"] = p
    for i, b in enumerate(clamp_bars(), 1):
        parts[f"clamp_bar_{i}"] = b
    for i, (c, s, w, t) in enumerate(zip(cols, springs, washers, tops), 1):
        parts[f"stop_column_{i}"], parts[f"spring_{i}"], parts[f"washer_{i}"], parts[f"lid_standoff_{i}"] = c, s, w, t
    parts["lid_PRINT"] = lid()
    parts["gasket_FOAM"] = gasket()
    parts.update(reference_parts())
    parts["mp2444_thermistor_REF"] = (cq.Workplane("YZ").workplane(offset=AX + P.cb_xy / 2 - P.thermistor_depth + 0.5)
                                      .center(CY + P.thermistor_y_offset, therm_z).circle(P.thermistor_d / 2 - 0.05).extrude(P.thermistor_depth + 8))

    color_of = {}
    for name in parts:
        color_of[name] = ((0.62, 0.86, 0.55, 1.0) if "platform" in name else (0.85, 0.5, 0.25, 1.0) if "_CU" in name
                          else (0.75, 0.75, 0.8, 1.0) if "bar" in name or "column" in name or "standoff" in name or "washer" in name
                          else (0.3, 0.3, 0.3, 1.0) if "spring" in name else (0.95, 0.85, 0.55, 1.0) if "peek" in name
                          else (0.55, 0.75, 0.95, 1.0) if "lid" in name else (0.2, 0.2, 0.2, 1.0) if "gasket" in name
                          else (0.25, 0.45, 0.85, 1.0) if "water" in name else (0.85, 0.25, 0.3, 1.0) if "marlow" in name
                          else (0.6, 0.95, 1.0, 1.0) if "capillary" in name or "window" in name
                          else (0.93, 0.68, 0.29, 1.0) if "sleeve" in name else (0.6, 0.6, 0.6, 1.0))
    export(parts, color_of)
    cq.exporters.export(modifier, str(OUT / "stl" / "platform_insert_reinforcement_modifier.stl"))

    # interference check between solids that must not touch (capillary vs everything)
    capv = parts["kimble_capillary_REF"].val()
    clashes = {}
    for name, wp in parts.items():
        if name in ("kimble_capillary_REF", "outlet_sleeve_REF", "inlet_sleeve_REF"):
            continue
        vol = capv.intersect(wp.val()).Volume()
        if vol > 1e-6:
            clashes[name] = round(vol, 5)
    keeper_vs_bars = sum(parts["keeper_CU"].val().intersect(parts[f"clamp_bar_{i}"].val()).Volume() for i in (1, 2))
    lid_v = parts["lid_PRINT"].val()
    lid_clash = {n: round(lid_v.intersect(parts[n].val()).Volume(), 4) for n in parts
                 if n not in ("lid_PRINT", "gasket_FOAM", "window_fused_silica_REF") and not n.startswith("lid_standoff")
                 and lid_v.intersect(parts[n].val()).Volume() > 1e-4}

    bom_rows = [{"item": i + 1, "qty": q, "part": p, "material": m, "source": s, "evidence": e, "cad": k} for i, (k, q, p, m, s, e) in enumerate(BOM)]
    with (OUT / "bom.csv").open("w", newline="", encoding="utf-8") as fh:
        wtr = csv.DictWriter(fh, fieldnames=list(bom_rows[0]))
        wtr.writeheader(); wtr.writerows(bom_rows)

    printable = {
        "platform_v5_si001_PRINT": mesh_checks(OUT / "stl" / "platform_v5_si001_PRINT.stl", 7.375),
        "lid_PRINT": mesh_checks(OUT / "stl" / "lid_PRINT.stl", min(P.lid_wall, P.well_wall, P.ledge_t)),
    }
    printable["lid_PRINT"]["orientation"] = "roof down on bed; well ledge prints as a bridge-free annulus on the roof-down orientation"
    (OUT / "printable_checks.json").write_text(json.dumps(printable, indent=2), encoding="utf-8")

    render(parts, color_of, OUT / "assembly_render.png")
    drawing(parts, color_of, bom_rows, OUT / "assembly_drawing.png")

    report = {
        "release_state": "PLANNING_ONLY", "pressure_classification": "NONPRESSURIZED (KIMBLE glass)",
        "fabrication_approved": False, "methane_pressure_qualified": False,
        "params": K.as_dict(P), "nominal_stack_mm": N,
        "tolerance_stack": K.tolerance_stack(P),
        "capillary_self_sag_mm": round(K.capillary_self_sag_mm(), 5),
        "cad_capillary_clashes_mm3": clashes, "cad_keeper_bar_overlap_mm3": round(keeper_vs_bars, 5), "cad_lid_clashes_mm3": lid_clash,
        "thermal": {"tec_params": K.tec_params(), "conductances_W_per_K": K.cold_zone_conductances(P),
                    "operating_points": [K.tec_operating_point(t, P) for t in (-30, -20, -10, 0, 4, 10, 25, 40, 50)],
                    "min_temp_at_5p5A_15V_C": K.min_temperature_at_current(5.5, P),
                    "min_temp_at_5p5A_water_22C_C": K.min_temperature_at_current(5.5, P, 22.0),
                    "sensor_placement": K.sensor_placement(P)},
        "window": {"room_dew_point_C": round(K.room_dew_point_c(P), 2),
                   "t_window_at_-20C_conservative": round(K.window_temperature(-20, P), 2),
                   "t_window_at_-20C_ledge_coupled": round(K.window_temperature(-20, P, ledge_coupled=True), 2),
                   "heater_needed_W_-30C": K.window_heater_required_w(-30, p=P), "heater_specified_W": "0.25-0.5"},
        "optical": K.optical_clearance(P), "slot_trade": K.slot_trade(P),
        "humidity": K.purge_performance(P), "inserts_SI001": K.insert_checks(P),
        "printable_checks": printable,
        "evidence_inputs": {k: {"value": v[0], "class": v[1], "source": v[2]} for k, v in K.INPUTS.items()},
    }
    (OUT / "revb_report.json").write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(json.dumps({"clashes": clashes, "keeper_bar": keeper_vs_bars, "lid_clash": lid_clash, "printable": {k: (v["watertight_manifold"], v["bbox_mm"]) for k, v in printable.items()}}, indent=1))


if __name__ == "__main__":
    main()
