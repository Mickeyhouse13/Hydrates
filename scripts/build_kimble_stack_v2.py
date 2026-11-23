"""Build KIMBLE Assembly V2: analyses (JSON + report), three engineering drawings, changed-part CAD.

    .venv-cad/Scripts/python.exe scripts/build_kimble_stack_v2.py

Outputs -> outputs/kimble_stack_v2/
  v2_report.json, ENGINEERING_REPORT_V2.md
  drawings/v2_1_cross_section.png, v2_2_heat_transfer.png, v2_3_optical_clearance.png
  step/ + stl/  keeper_v2 (split pads), cold_block_v2 (Al 6061), window_carrier_v2, platform_v2 (1.6 mm pocket, no shim;
                needs --platform-v5 <PlatformV5.stl>), reference window_v2_REF + mp2444_thermistor_2_REF
                (only parts V2 changes; others = Rev B files)
Status: PLANNING_ONLY, NONPRESSURIZED. Nothing here approves fabrication or pressurized operation.
"""
from __future__ import annotations

import argparse
import json
import math
import pathlib
import sys

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.patches import Circle, Polygon, Rectangle, Wedge  # noqa: E402

ROOT = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))
from mh100.cad import kimble_stack as K  # noqa: E402
from mh100.cad import kimble_stack_v2 as V  # noqa: E402

OUT = ROOT / "outputs" / "kimble_stack_v2"
P = V.V2
N = K.nominal_stack(P)
AX, CY = P.axis_x, P.center_y
C = {"cu": "#B9C3CD", "cu_e": "#56626F", "keeper": "#CBD3DB", "glass": "#BFE3EA", "water": "#7FB6E0", "grease": "#9E9E9E", "tec": "#E8E2C8",
     "blk": "#A9B4C2", "win": "#D8F0F6", "steel": "#8C96A3", "air": "#FFFFFF", "ink": "#14213D", "warn": "#C8641E", "ok": "#1F7A70"}
plt.rcParams.update({"font.family": "DejaVu Sans", "font.size": 10})


def rect(ax, x0, x1, z0, z1, fc, ec="#333", lw=0.8, **kw):
    ax.add_patch(Rectangle((x0, z0), x1 - x0, z1 - z0, facecolor=fc, edgecolor=ec, linewidth=lw, **kw))


def dim_v(ax, x, z0, z1, text, side=1, color="#14213D", fs=8.5):
    ax.annotate("", (x, z0), (x, z1), arrowprops=dict(arrowstyle="<->", color=color, lw=0.9, shrinkA=0, shrinkB=0))
    ax.text(x + side * 0.08, 0.5 * (z0 + z1), text, color=color, fontsize=fs, va="center", ha="left" if side > 0 else "right")


def dim_h(ax, z, x0, x1, text, above=True, color="#14213D", fs=8.5):
    ax.annotate("", (x0, z), (x1, z), arrowprops=dict(arrowstyle="<->", color=color, lw=0.9, shrinkA=0, shrinkB=0))
    ax.text(0.5 * (x0 + x1), z + (0.06 if above else -0.06), text, color=color, fontsize=fs, ha="center", va="bottom" if above else "top")


def title_block(fig, title, sub):
    fig.text(0.012, 0.975, title, fontsize=17, weight="bold", color=C["ink"], va="top")
    fig.text(0.012, 0.935, sub, fontsize=10.5, color="#3A4558", va="top")
    fig.text(0.988, 0.012, "KIMBLE V2 · PLANNING_ONLY · NONPRESSURIZED · not approved for fabrication or pressure",
             fontsize=8.5, color=C["warn"], ha="right")


def groove_profile(ax, chamfer, x_lo, x_hi):
    """Cold block top region with groove (+ lip chamfer) drawn between x_lo..x_hi."""
    g0, g1 = AX - P.groove_w / 2, AX + P.groove_w / 2
    left = [(x_lo, N["cb_bottom"]), (g0, N["cb_bottom"]), (g0, N["groove_floor"])]
    poly = [(x_lo, N["cb_bottom"]), (x_hi, N["cb_bottom"]), (x_hi, N["cb_top"]), (g1 + chamfer, N["cb_top"]),
            (g1, N["cb_top"] - chamfer), (g1, N["groove_floor"]), (g0, N["groove_floor"]), (g0, N["cb_top"] - chamfer),
            (g0 - chamfer, N["cb_top"]), (x_lo, N["cb_top"])]
    del left
    ax.add_patch(Polygon(poly, closed=True, facecolor=C["cu"], edgecolor=C["cu_e"], lw=1.0))


def capillary(ax, od, idd, centre_z, grease=True):
    if grease:
        g0, g1 = AX - P.groove_w / 2, AX + P.groove_w / 2
        rect(ax, g0, g1, N["groove_floor"], centre_z, C["grease"], ec="none", alpha=0.75)
    ax.add_patch(Circle((AX, centre_z), od / 2, facecolor=C["glass"], edgecolor="#2B6E7E", lw=1.0))
    ax.add_patch(Circle((AX, centre_z), idd / 2, facecolor=C["water"], edgecolor="#2B6E7E", lw=0.6))


def keeper_section(ax, x_lo, x_hi):
    if P.keeper_split:   # pads lie at |dY| 6..15 mm, behind the observation-centre section: dashed outline only
        a, b = max(AX - P.keeper_w / 2, x_lo), min(AX + P.keeper_w / 2, x_hi)
        ax.add_patch(Rectangle((a, N["cb_top"]), b - a, P.keeper_t, fill=False, ec=C["cu_e"], lw=0.9, ls=(0, (4, 3))))
        return
    sw, kt = P.slot_w, P.keeper_t
    top_half = sw / 2 + kt * math.tan(math.radians(P.slot_chamfer_deg))
    for s in (-1, 1):
        xa, xb = AX + s * sw / 2, AX + s * top_half
        xe = AX + s * P.keeper_w / 2
        xe = max(min(xe, x_hi), x_lo)
        ax.add_patch(Polygon([(xa, N["cb_top"]), (xe, N["cb_top"]), (xe, N["keeper_top"]), (xb, N["keeper_top"])],
                             closed=True, facecolor=C["keeper"], edgecolor=C["cu_e"], lw=1.0))


def window_section(ax, x_lo, x_hi):
    lb, wb, wt = N["window_bottom"] - P.ledge_t, N["window_bottom"], N["window_top"]
    ap, wd = P.ledge_aperture_d / 2, P.window_d / 2
    for s in (-1, 1):
        a, b = sorted((AX + s * ap, AX + s * min(wd + 2.5, abs(x_hi - AX))))
        rect(ax, max(a, x_lo), min(b, x_hi), lb, wb, C["steel"])
        a, b = sorted((AX + s * (wd + 0.05), AX + s * (wd + 2.5)))
        if x_lo < b and a < x_hi:
            rect(ax, max(a, x_lo), min(b, x_hi), wb, wt, C["steel"])
    rect(ax, max(AX - wd, x_lo), min(AX + wd, x_hi), wb, wt, C["win"], ec="#2B6E7E")


# ------------------------------------------------------------------------------------------------
# Drawing 1: dimensioned cross-section
# ------------------------------------------------------------------------------------------------
def _spread(zs, gap):
    out, prev = [], -1e9
    for z in zs:
        y = max(z, prev + gap)
        out.append(y)
        prev = y
    return out


def _lab(ax, text, xy, xytext, ha="left", fs=8.3, color="#14213D"):
    ax.annotate(text, xy, xytext, fontsize=fs, ha=ha, va="center", color=color,
                arrowprops=dict(arrowstyle="-", color="#6B7785", lw=0.7, shrinkA=1, shrinkB=1))


def drawing_cross_section(path, rep):
    fig = plt.figure(figsize=(16, 9.5), dpi=200)
    title_block(fig, "V2 cross-section at the observation centre (Y = −2.0)",
                "Glass OD/ID, sleeve bore, groove clearances, both thermistor tips and the full TEC stack · mm, V5 frame")
    ax = fig.add_axes([0.012, 0.36, 0.37, 0.54])
    ax.set_anchor("N")
    half = P.cb_xy / 2
    bw = K.INPUTS["block_size"][0][0] / 2
    tw = K.INPUTS["tec_ceramic"][0][0] / 2
    rect(ax, -13, 31, 7.0, N["pocket_floor"], "#E9E9E4", hatch="///")
    rect(ax, AX - bw, AX + bw, N["pocket_floor"], N["block_bottom"], C["steel"])
    rect(ax, AX - bw, AX + bw, N["block_bottom"], N["block_top"], C["blk"])
    rect(ax, AX - tw, AX + tw, N["tec_bottom"], N["tec_top"], C["tec"])
    groove_profile(ax, V.V2_EXTRA["groove_lip_chamfer_mm"], AX - half, AX + half)
    s1, s2 = rep["second_sensor"]["sensor_1"], rep["second_sensor"]
    for x0, x1 in ((s1["tip_x"], AX + half), (AX - half, s2["tip_x"])):
        rect(ax, x0, x1, s1["z"] - P.thermistor_d / 2, s1["z"] + P.thermistor_d / 2, "#F6F2E8", ec=C["cu_e"], lw=0.7, ls="--")
    keeper_section(ax, AX - P.keeper_w / 2, AX + P.keeper_w / 2)
    window_section(ax, -13, 31)
    capillary(ax, 2.05, 1.65, N["capillary_bottom"] + 1.025)
    rows = [(f"pocket floor ({P.pocket_depth} deep)", N["pocket_floor"]), ("water block bottom (no shim)", N["block_bottom"]), ("water block top", N["block_top"]),
            ("TEC bottom (lapped 3.91)", N["tec_bottom"]), ("TEC cold face", N["tec_top"]), ("cold block bottom (4.10)", N["cb_bottom"]),
            ("groove floor", N["groove_floor"]), ("block top = keeper pad bottom", N["cb_top"]), ("keeper pad top", N["keeper_top"]),
            ("0.3 metal ledge", N["window_bottom"] - P.ledge_t), ("window bottom (1.0 UV FS)", N["window_bottom"]), ("window top", N["window_top"])]
    ys = _spread([z for _, z in rows], 1.05)
    for (lab, z), y in zip(rows, ys):
        _lab(ax, f"z {z:6.2f}  {lab}", (AX + half, z), (33.0, y), fs=8.0)
    ax.text(AX, 15.4, "water block 40 × 80 × 12\n(hot side, 15 °C water)", ha="center", va="center", fontsize=9)
    ax.text(AX, 23.4, "Marlow TR060-6.5-40 TEC", ha="center", va="center", fontsize=9)
    ax.text(AX - 14.5, 27.0, "Al cold block", ha="center", fontsize=8.5, color=C["ink"], weight="bold")
    ax.text(-1.0, 25.75, "#2", fontsize=8, ha="center", color=C["cu_e"])
    ax.text(19.5, 25.75, "#1", fontsize=8, ha="center", color=C["cu_e"])
    ax.add_patch(Rectangle((AX - 3.4, 25.5), 6.8, 7.2, fill=False, ec=C["warn"], lw=1.2, ls="--"))
    ax.text(AX + 3.6, 33.2, "detail", color=C["warn"], fontsize=8.5)
    ax.set_xlim(-13, 31)
    ax.set_ylim(7.0, 34.5)
    ax.set_aspect("equal")
    ax.axis("off")

    # detail
    ad = fig.add_axes([0.50, 0.30, 0.49, 0.60])
    ad.set_anchor("N")
    ch = V.V2_EXTRA["groove_lip_chamfer_mm"]
    groove_profile(ad, ch, AX - 3.4, AX + 3.4)
    rect(ad, s1["tip_x"], AX + 3.4, s1["z"] - 1.25, s1["z"] + 1.25, "#F6F2E8", ec=C["cu_e"], lw=0.7, ls="--")
    rect(ad, AX - 3.4, s2["tip_x"], s1["z"] - 1.25, s1["z"] + 1.25, "#F6F2E8", ec=C["cu_e"], lw=0.7, ls="--")
    keeper_section(ad, AX - 3.4, AX + 3.4)
    window_section(ad, AX - 3.4, AX + 3.4)
    od, idd = 1.9, 1.5
    cz = N["capillary_bottom"] + od / 2
    capillary(ad, od, idd, cz)
    ad.add_patch(Circle((AX, N["capillary_bottom"] + 1.1), 1.1, fill=False, ec="#2B6E7E", lw=0.9, ls="--"))
    g0, g1 = AX - P.groove_w / 2, AX + P.groove_w / 2
    L, R = AX - 6.3, AX + 3.8
    # vertical dims
    dim_v(ad, AX - 0.3, N["groove_floor"], N["capillary_bottom"], "", side=-1)
    _lab(ad, "floor clearance 0.49 (bottom-referenced, any OD)", (AX - 0.3, N["groove_floor"] + 0.25), (L, 25.0))
    dim_v(ad, AX - 3.75, N["capillary_bottom"] + od, N["window_bottom"], "", side=-1)
    _lab(ad, "air gap glass → window\n2.51 (OD 1.9) · 2.21 (OD 2.2)", (AX - 3.75, 30.0), (L, 30.0))
    dim_v(ad, AX + 0.45, N["capillary_bottom"] + 2.2, N["cb_top"], "")
    _lab(ad, "lift to keeper pads (out of section)\n0.41 (OD 2.2) … 0.71 (OD 1.9)", (AX + 0.45, N["cb_top"] - 0.2), (R, 29.95))
    dim_v(ad, AX + 3.6, N["keeper_top"], N["window_bottom"] - P.ledge_t, "")
    _lab(ad, "keeper → ledge 0.5", (AX + 3.6, N["keeper_top"] + 0.25), (R, 30.75))
    # horizontal dims
    ad.text(AX, N["keeper_top"] + 0.18, "no keeper over the observation zone (Rev B: 1.4 slot)", ha="center", fontsize=8.3, color=C["ink"])
    dim_h(ad, cz, AX + od / 2, g1, "")
    _lab(ad, "side 0.35 (OD 1.9) · 0.20 (OD 2.2)", (0.5 * (AX + od / 2 + g1), cz), (R, cz + 0.55))
    dim_h(ad, 25.75, AX, s1["tip_x"], "axis → tip 1.9", above=False, fs=8.3)
    dim_h(ad, s1["z"] - 1.45, g1, s1["tip_x"], "0.6 Al", above=False, fs=8)
    dim_h(ad, s1["z"] - 1.45, s2["tip_x"], g0, "0.6 Al", above=False, fs=8)
    _lab(ad, "MP-2444 #1 (+X)", (AX + 3.2, s1["z"]), (R, s1["z"] - 0.35))
    _lab(ad, "MP-2444 #2 (−X, new)", (AX - 3.2, s1["z"]), (L, s1["z"] - 0.35))
    _lab(ad, "0.2 × 45° lip chamfer\n(observation zone only)", (g0 - 0.1, N["cb_top"] - 0.08), (L, 29.15))
    _lab(ad, "grease to centreline\n(upper half dry)", (g0 + 0.2, N["groove_floor"] + 0.6), (L, 27.6))
    _lab(ad, "glass OD 1.9 (solid) / 2.2 (dashed)\nID 1.5–1.8, water-filled", (AX + 0.75, cz + 0.85), (R, 28.95))
    _lab(ad, "Al keeper pads 1.0 (dashed:\nat |ΔY| 6–15, behind section)", (AX + 2.9, N["cb_top"] + 0.5), (R, 31.35))
    _lab(ad, "12.7 × 1.0 UV FS window on 0.3 ledge", (AX + 2.0, N["window_bottom"] + 0.5), (R, 32.1))
    ad.set_xlim(AX - 6.4, AX + 7.6)
    ad.set_ylim(24.6, 32.6)
    ad.set_aspect("equal")
    ad.axis("off")
    ad.set_title("Detail: groove, glass, keeper pads and thermistor tips (OD 1.9 / ID 1.5 worst case drawn)", fontsize=10.5, loc="left")

    # sleeve inset
    ai = fig.add_axes([0.50, 0.04, 0.22, 0.22])
    ai.add_patch(Circle((0, 0), 1.1, facecolor="#F1EEE6", edgecolor="#555", lw=1.2))
    ai.add_patch(Circle((0, -0.15), 0.95, facecolor=C["glass"], edgecolor="#2B6E7E"))
    ai.add_patch(Circle((0, -0.15), 0.75, facecolor=C["water"], edgecolor="#2B6E7E", lw=0.6))
    ai.annotate("", (-1.1, -1.35), (1.1, -1.35), arrowprops=dict(arrowstyle="<->", lw=0.8))
    ai.text(0, -1.45, "sleeve bore Ø2.2 (ED)", ha="center", va="top", fontsize=8)
    ai.text(1.3, 0.2, "glass rests on bore bottom\n(bottom-referenced height)\nradial play 0–0.15 mm", fontsize=8, va="center")
    ai.set_xlim(-1.4, 4.2)
    ai.set_ylim(-1.9, 1.3)
    ai.set_aspect("equal")
    ai.axis("off")
    ai.set_title("Sleeve bore section (both sleeves)", fontsize=9.5, loc="left")

    lat = rep["lateral"]
    notes = ("Close-fit sleeve inserts: fit only if measured radial play > 0.05 mm.\n"
             f"Insert wall = (2.2 − OD)/2 − 0.01 → {lat['insert_sizing'][0]['insert_wall_mm']} mm at OD 1.9; none at OD 2.2.\n"
             "Inserts raise the glass by the wall → re-check clearances, reprint pocket.\n\n"
             f"Lateral stack: free block P(side contact) = {lat['free_block']['p_side_contact'] * 100:.1f} %.\n"
             f"Dummy-rod jig (±0.05): {lat['dummy_rod_jig']['p_side_contact'] * 100:.1f} %, min side clearance {lat['dummy_rod_jig']['min_side_clearance_mm']} mm.\n"
             "→ Clamp the block with a Ø2.2 rod through both sleeves.\n\n"
             f"Pocket-matched stack (no shim): floor ≥ {rep['keeper']['tolerance_stack_floor_clearance_build_min_mm']}, top ≥ {rep['keeper']['tolerance_stack_top_clearance_build_min_mm']} mm.\n"
             "KIMBLE OD 1.9–2.2 / ID 1.5–1.8 UNVERIFIED (DWK K1): measure first.")
    fig.text(0.02, 0.05, notes, fontsize=9, va="bottom", color=C["ink"], bbox=dict(boxstyle="round,pad=0.6", fc="#F6F7F4", ec="#D9DED8"))
    s = rep["nominal_stack_v2"]
    fig.text(0.75, 0.05, f"Stack (lapped TEC, no shim, pocket {P.pocket_depth}):\n"
             f"floor→capillary {s['clear_floor_to_capillary']} · capillary(2.2)→keeper {s['clear_capillary_top_to_keeper_min']}\n"
             f"keeper→ledge {s['clear_keeper_to_ledge']} · spring {s['spring_force_N']:.1f} N ×4\n"
             "Changed parts: keeper_v2 (split), cold_block_v2 (Al),\nwindow_carrier_v2, platform_v2 (STEP + STL).\nLid snout: after objective nose Ø is measured.",
             fontsize=9, va="bottom", color=C["ink"], bbox=dict(boxstyle="round,pad=0.6", fc="#F6F7F4", ec="#D9DED8"))
    fig.savefig(path, dpi=200)
    plt.close(fig)


# ------------------------------------------------------------------------------------------------
# Drawing 2: heat-transfer paths
# ------------------------------------------------------------------------------------------------
def drawing_heat(path, rep):
    t_cu = 2.0
    th = rep["thermal"]["2.0"]
    op = K.tec_operating_point(t_cu, P)
    g = K.cold_zone_conductances(P)
    dT = K.P.t_amb_c - t_cu
    fig = plt.figure(figsize=(16, 9.5), dpi=200)
    title_block(fig, "V2 heat-transfer paths and predicted gradients (aluminium block setpoint 2.0 °C)",
                "Cold path (red: heat in) and hot path (blue: heat rejected) · sensors T1/T2 · predicted fluid offset · ASM coefficients")
    ax = fig.add_axes([0.02, 0.07, 0.50, 0.83])
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.axis("off")

    def box(y, h, text, fc, sub=""):
        ax.add_patch(Rectangle((30, y), 40, h, facecolor=fc, edgecolor="#333", lw=0.9))
        ax.text(50, y + h / 2 + (1.2 if sub else 0), text, ha="center", va="center", fontsize=10, weight="bold")
        if sub:
            ax.text(50, y + h / 2 - 2.2, sub, ha="center", va="center", fontsize=8.6)

    fl = [r for r in th["rows"] if r["od"] == 1.9 and r["interface"] == "grease_ok_k0.7"][0]
    box(86, 9, "Fluid in capillary", C["water"], f"≈ {t_cu + fl['dT_fluid_minus_block_K']:.2f} °C (OD 1.9, grease k 0.7) · +{fl['dT_fluid_minus_block_K']} K")
    box(76, 7, "Glass wall 0.2 + grease (lower half)", C["glass"], f"G' = {fl['G_per_len_W_mK']} W/m·K per length")
    box(60, 13, "Al 6061 cold block 40 × 40 × 4.1", C["cu"], f"T1 (+X) · T2 (−X, new) · tips 0.6 Al from groove · {t_cu:.1f} °C")
    box(52, 5, "TIM 0.05 (grease)", "#DDDDDD")
    box(38, 11, "TEC (cooling)", C["tec"], f"I = {op['current_A']} A · V = {op['voltage_V']} V · P = {op['power_W']} W")
    box(30, 5, "TIM 0.05 (grease)", "#DDDDDD")
    box(16, 11, "Water block (hot side, seated in pocket, no shim)", C["blk"], f"block side ≈ {op['block_side_C']} °C · water 15 °C")
    ax.annotate("", (50, 3), (50, 16), arrowprops=dict(arrowstyle="-|>", color="#2F6DB5", lw=2.5))
    ax.text(52, 8, f"heat rejected ≈ {op['power_W'] + op['load_W']:.1f} W to water", color="#2F6DB5", fontsize=9.5)
    leaks = [("conv. N₂ (h 4)", g["conv"]), ("PEEK pads ×4", g["pads"]), ("purge (max)", g["purge_upper"]),
             ("window / aperture", g["window"]), ("capillary axial", g["glass"]), ("flow 10 µL/min", g["flow"])]
    for i, (lab, gg) in enumerate(leaks):
        y = 70 - i * 5.2
        ax.annotate("", (30, 66.5 if i < 3 else 62), (22.5, y), arrowprops=dict(arrowstyle="-|>", color="#C0392B", lw=1.2))
        ax.text(0.5, y, f"{lab}: {gg * dT * 1000:.0f} mW", fontsize=8.4, color="#C0392B", va="center")
    ax.text(0.5, 38, f"Total cold-side load ≈ {op['load_W']:.2f} W\n(from Rev B model, V2 geometry)", fontsize=9, color="#C0392B")
    ax.annotate("", (70, 90), (84, 90), arrowprops=dict(arrowstyle="-|>", color="#C0392B", lw=1.5))
    ax.text(74, 93.5, f"window {th['window']['t_window_C']} °C\n(heated, dew {th['window']['room_dew_point_C']} °C + 3)", fontsize=8.4, color="#C0392B")
    ax.text(72, 79, f"radiation + N₂ conduction\nover the open observation zone:\n{fl['q_in_W_per_m']} W/m into the glass", fontsize=8.4)

    # right: offset vs setpoint
    a2 = fig.add_axes([0.58, 0.52, 0.39, 0.36])
    ts = [-5 + i for i in range(21)]
    styles = {"grease_ok_k0.7": ("#1F7A70", "grease k 0.7 (design)"), "grease_k3.0": ("#2F6DB5", "grease k 3.0"), "void_air": ("#C8641E", "dry / void groove")}
    for key, (col, lab) in styles.items():
        ys = [[r for r in V.thermal_gradient(t)["rows"] if r["od"] == 1.9 and r["interface"] == key][0]["dT_fluid_minus_block_K"] for t in ts]
        a2.plot(ts, ys, color=col, lw=2.2, label=lab)
    a2.axhspan(1.0, 4.0, color="#F3E3D3", alpha=0.6, lw=0)
    a2.text(13.5, 2.5, "Wenqi subcooling\nrange 1–4 K", fontsize=8.5, color=C["warn"], ha="center", va="center")
    a2.set_xlabel("block setpoint T1 (°C)")
    a2.set_ylabel("T_fluid − T_block (K)")
    a2.set_ylim(0, 4.2)
    a2.grid(color="#E5E5E5", lw=0.6)
    a2.legend(frameon=False, fontsize=8.5, loc="upper right")
    a2.set_title("Predicted fluid offset at the observation zone (OD 1.9 / ID 1.5)", fontsize=10, loc="left")
    for s in ("top", "right"):
        a2.spines[s].set_visible(False)

    eq = rep["equilibration"]["rows"]
    txt = ("Equilibration at 10 µL/min (grease k 0.7):\n"
           f"• fluid reaches block T within {eq[0]['length_to_99pct_mm']}–{eq[1]['length_to_99pct_mm']} mm of the block edge\n"
           f"• step response 99 % in {eq[0]['time_to_99pct_s']}–{eq[1]['time_to_99pct_s']} s (no flow)\n"
           f"• block edge → observation zone (14 mm): {eq[0]['transit_to_obs_zone_s']:.0f}–{eq[1]['transit_to_obs_zone_s']:.0f} s\n"
           f"• aluminium gradient T1→groove: {th['block_internal_dT_K'] * 1000:.1f} mK (negligible)\n"
           f"• window unheated {th['window']['t_window_unheated_C']} °C < dew {th['window']['room_dew_point_C']} °C → heater "
           f"{th['window']['heater_W_for_dew_plus_3C'] * 1000:.0f} mW\n\n"
           "Subcooling must use T_fluid = T1 + ΔT(T1, Q) from the dummy-capillary\n"
           "calibration, not the block setpoint. T2 − T1 flags lateral non-uniformity.")
    fig.text(0.58, 0.07, txt, fontsize=9.2, va="bottom", color=C["ink"], bbox=dict(boxstyle="round,pad=0.6", fc="#F6F7F4", ec="#D9DED8"))
    fig.savefig(path, dpi=200)
    plt.close(fig)


# ------------------------------------------------------------------------------------------------
# Drawing 3: optical clearance
# ------------------------------------------------------------------------------------------------
def _optical_panel(ax, p, n, objective, row, chamfer, xspan, title, show_nose=True):
    od, idd = row["od"], row["id"]
    f = row["focus_z"]
    front = n["window_top"] + row["free_distance_front_to_window_mm"]
    x_lo, x_hi = AX - xspan, AX + xspan
    g0, g1 = AX - p.groove_w / 2, AX + p.groove_w / 2
    poly = [(x_lo, n["groove_floor"] - 0.6), (x_hi, n["groove_floor"] - 0.6), (x_hi, n["cb_top"]), (g1 + chamfer, n["cb_top"]),
            (g1, n["cb_top"] - chamfer), (g1, n["groove_floor"]), (g0, n["groove_floor"]), (g0, n["cb_top"] - chamfer),
            (g0 - chamfer, n["cb_top"]), (x_lo, n["cb_top"])]
    ax.add_patch(Polygon(poly, closed=True, facecolor=C["cu"], edgecolor=C["cu_e"]))
    cb = n["capillary_bottom"]
    rect(ax, g0, g1, n["groove_floor"], cb + od / 2, C["grease"], ec="none", alpha=0.75)
    ax.add_patch(Circle((AX, cb + od / 2), od / 2, facecolor=C["glass"], edgecolor="#2B6E7E"))
    ax.add_patch(Circle((AX, cb + od / 2), idd / 2, facecolor=C["water"], edgecolor="#2B6E7E", lw=0.6))
    sw = p.slot_w
    th = sw / 2 + p.keeper_t * math.tan(math.radians(p.slot_chamfer_deg))
    for s in (-1, 1):
        if not p.keeper_split:
            ax.add_patch(Polygon([(AX + s * sw / 2, n["cb_top"]), (AX + s * xspan, n["cb_top"]), (AX + s * xspan, n["keeper_top"]),
                                  (AX + s * th, n["keeper_top"])], closed=True, facecolor=C["keeper"], edgecolor=C["cu_e"]))
        rect(ax, *sorted((AX + s * p.ledge_aperture_d / 2, AX + s * xspan)), n["window_bottom"] - p.ledge_t, n["window_bottom"], C["steel"])
    rect(ax, x_lo, x_hi, n["window_bottom"], n["window_top"], C["win"], ec="#2B6E7E")
    na = V.OBJECTIVES[objective]["na"]
    t = math.tan(math.asin(na))
    h = front - f
    ax.add_patch(Polygon([(AX, f), (AX - h * t, front), (AX + h * t, front)], closed=True, facecolor="#3FA796", alpha=0.18, edgecolor="#1F7A70", lw=1.2))
    if show_nose:
        r_front = h * t + 0.4
        ax.add_patch(Polygon([(AX - r_front, front), (AX + r_front, front), (AX + r_front + 2.0, front + 2.2), (AX - r_front - 2.0, front + 2.2)],
                             closed=True, facecolor="#2B2B2B", edgecolor="#000", alpha=0.85))
        ax.text(AX, front + 1.1, f"{V.OBJECTIVES[objective]['maker_model']} front (nose Ø: MEASURE)", color="white", ha="center", va="center", fontsize=8.2)
    ax.plot([AX - xspan, AX + xspan], [f, f], color="#C0392B", lw=0.6, ls=":")
    ax.plot(AX, f, marker="+", color="#C0392B", ms=10)
    ax.set_xlim(x_lo - 2.4, x_hi + 4.6)
    ax.set_ylim(n["groove_floor"] - 0.7, front + 2.6)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(title, fontsize=10.5, loc="left")
    return front


def drawing_optical(path, rep):
    fig = plt.figure(figsize=(16, 9.5), dpi=200)
    title_block(fig, "V2 optical clearance: LCPLN50XIR (primary) and MPlanN 10× (literature reference)",
                "Air-path cone from the focus (conservative), groove lip, window, ledge and objective front (split keeper: nothing above the viewed glass) · worst case OD 1.9 / ID 1.5, focus at capillary centre")
    opt = rep["optical"]
    row = [r for r in opt["v2"] if r["objective"] == "LCPLN50XIR" and r["od"] == 1.9 and r["focus"] == "centre"][0]
    ax = fig.add_axes([0.02, 0.07, 0.50, 0.82])
    ax.set_anchor("N")
    front = _optical_panel(ax, P, N, "LCPLN50XIR", row, V.V2_EXTRA["groove_lip_chamfer_mm"], 6.4,
                           "Primary · Olympus LCPLN50XIR · 50× · NA 0.65 · OFN22 · WD 3.76 (conservative)")
    xr = AX + 6.6
    dim_v(ax, xr, N["window_top"], front, f"free {row['free_distance_front_to_window_mm']:.2f} ≥ 0.50", fs=8.5)
    dim_v(ax, xr + 1.7, N["window_bottom"], N["window_top"], "window 1.0", fs=8.5)
    dim_v(ax, xr, row["focus_z"], N["window_bottom"], f"air {row['air_gap_window_to_capillary_mm']:.2f}\n+ wall 0.2\n+ water 0.75", fs=8.5)
    ax.text(AX + 6.5, N["keeper_top"] - 0.9, "no keeper over the\nobservation zone\n(split keeper pads\nout of section)", fontsize=8, color=C["cu_e"], ha="right")
    ax.annotate("focus\n(capillary centre)", (AX - 0.1, row["focus_z"]), (AX - 8.6, row["focus_z"] + 0.6), fontsize=8.5,
                color="#C0392B", arrowprops=dict(arrowstyle="-", color="#C0392B", lw=0.7))
    ax.text(AX - 6.3, N["window_bottom"] - 0.25, "0.3 metal ledge, Ø9 aperture", fontsize=8)
    r2 = [r for r in opt["v2"] if r["objective"] == "LCPLN50XIR"]
    rb = [r for r in opt["revb"] if r["objective"] == "LCPLN50XIR"]
    lines = ["LCPLN50XIR check (all 4 cases: OD 1.9/2.2 × focus centre/upper inner wall)",
             f"• unvignetted NA ≥ {min(r['na_unvignetted'] for r in r2):.3f} (needs 0.65) — limit: groove lip chamfer",
             f"• free distance ≥ {min(r['free_distance_front_to_window_mm'] for r in r2):.2f} mm (need ≥ 0.50 tip clearance)",
             f"• glass in path = window 1.0 + wall 0.2 = 1.2 mm → AT collar limit 0–1.2 (no margin)",
             f"• FOV = 22/50 = 0.44 mm",
             "Rev B with this objective FAILS:",
             f"• 1.4 slot limits NA to {opt['revb_primary_na']:.2f} → {int(round((opt['revb_primary_na'] / 0.65) ** 2 * 100))} % of full collection",
             f"• front would sit {-opt['revb_primary_min_free_mm']:.2f} mm BELOW the window top",
             "Open: nose/barrel Ø (lid snout bore), model marking and collar",
             "setting; 532 nm Raman suitability of an IR objective — UNVERIFIED."]
    fig.text(0.53, 0.50, "\n".join(lines), fontsize=9.2, va="bottom", color=C["ink"], bbox=dict(boxstyle="round,pad=0.6", fc="#F6F7F4", ec="#D9DED8"))

    rowm = [r for r in opt["v2"] if r["objective"] == "MPLN10X" and r["od"] == 1.9 and r["focus"] == "centre"][0]
    a2 = fig.add_axes([0.54, 0.05, 0.25, 0.42])
    a2.set_anchor("N")
    fm = _optical_panel(a2, P, N, "MPLN10X", rowm, V.V2_EXTRA["groove_lip_chamfer_mm"], 6.4,
                        "Reference · MPlanN 10× · NA 0.25 · WD 10.6", show_nose=False)
    a2.plot([AX - 4, AX + 4], [fm, fm], color="#2B2B2B", lw=3)
    a2.text(AX, fm + 0.5, f"front lens (free {rowm['free_distance_front_to_window_mm']:.1f} mm)", ha="center", fontsize=8)
    fig.text(0.81, 0.08, "MPlanN 10× (Wenqi): cone and WD clear\nwith wide margin; FOV 2.2 mm\n(5× the 50× field).\n"
                         "Uncorrected for cover glass:\n1.2 mm glass adds mild spherical\naberration at NA 0.25.\n"
                         "Secondary reference only —\nlab availability unconfirmed.", fontsize=9, color=C["ink"],
             bbox=dict(boxstyle="round,pad=0.6", fc="#F6F7F4", ec="#D9DED8"))
    fig.savefig(path, dpi=200)
    plt.close(fig)


# ------------------------------------------------------------------------------------------------
# CAD for changed parts
# ------------------------------------------------------------------------------------------------
def split_keeper(B):
    """Two keeper pads either side of the observation zone (no slot), 2 screws each."""
    import cadquery as cq
    pads = None
    for s in (-1, 1):
        y0, y1 = sorted((CY + s * P.slot_l / 2, CY + s * P.keeper_l / 2))
        pad = B.box(AX - P.keeper_w / 2, AX + P.keeper_w / 2, y0, y1, N["cb_top"], N["keeper_top"]).edges("|X").fillet(0.2)
        pads = pad if pads is None else pads.union(pad)
    for sx in (-1, 1):
        for sy in (-1, 1):
            pads = pads.cut(B.cyl_z(AX + sx * P.keeper_screw_dx, CY + sy * P.keeper_screw_dy, N["cb_top"] - 0.1, P.keeper_t + 0.2, 2.2))
    return pads


def build_cad(out: pathlib.Path, platform_v5: pathlib.Path | None = None) -> dict:
    import cadquery as cq
    import build_kimble_stack_revb as B

    B.P, B.N = P, N
    (out / "step").mkdir(parents=True, exist_ok=True)
    (out / "stl").mkdir(parents=True, exist_ok=True)
    half = P.cb_xy / 2
    cb, _ = B.cold_block()
    s2 = V.second_sensor(P)
    bore2 = (cq.Workplane("YZ").workplane(offset=AX - half - 1).center(CY, s2["z"]).circle(P.thermistor_d / 2)
             .extrude(s2["bore_depth"] + 1))
    cb = cb.cut(bore2)
    c = V.V2_EXTRA["groove_lip_chamfer_mm"]
    y0, y1 = V.V2_EXTRA["obs_zone_y"]
    for s in (-1, 1):
        wedge = (cq.Workplane("XY").box(c * math.sqrt(2), y1 - y0, c * math.sqrt(2))
                 .rotate((0, 0, 0), (0, 1, 0), 45).translate((AX + s * P.groove_w / 2, 0.5 * (y0 + y1), N["cb_top"])))
        cb = cb.cut(wedge)
    kp = split_keeper(B) if P.keeper_split else B.keeper()
    lb = N["window_bottom"] - P.ledge_t
    ring = (cq.Workplane("XY").workplane(offset=lb).center(AX, CY).circle(9.0).extrude(P.ledge_t + P.window_t)
            .cut(cq.Workplane("XY").workplane(offset=lb - 0.1).center(AX, CY).circle(P.ledge_aperture_d / 2).extrude(2.0))
            .cut(cq.Workplane("XY").workplane(offset=N["window_bottom"]).center(AX, CY).circle(P.window_d / 2 + 0.05).extrude(2.0)))
    parts = {"cold_block_v2": cb, "keeper_v2": kp, "window_carrier_v2": ring}
    if platform_v5 is not None:
        body, detached = B.v5_solids(platform_v5)
        plat, _ = B.platform_modified(body)
        for d in detached:
            plat = plat.union(cq.Workplane("XY").add(d))
        parts["platform_v2"] = plat
    refs = {
        "window_v2_REF": cq.Workplane("XY").workplane(offset=N["window_bottom"]).center(AX, CY).circle(P.window_d / 2).extrude(P.window_t),
        "mp2444_thermistor_2_REF": (cq.Workplane("YZ").workplane(offset=AX - half - 8.0).center(CY + P.thermistor_y_offset, s2["z"])
                                    .circle(P.thermistor_d / 2 - 0.05).extrude(s2["bore_depth"] + 8.0 - 0.5)),
    }
    for name, wp in refs.items():
        cq.exporters.export(wp, str(out / "stl" / f"{name}.stl"), tolerance=0.01, angularTolerance=0.1)
    info = {}
    for name, wp in parts.items():
        cq.exporters.export(wp, str(out / "step" / f"{name}.step"))
        cq.exporters.export(wp, str(out / "stl" / f"{name}.stl"), tolerance=0.01, angularTolerance=0.1)
        bb = wp.val().BoundingBox()
        info[name] = {"volume_mm3": round(wp.val().Volume(), 2), "bbox": [round(v, 3) for v in (bb.xmin, bb.xmax, bb.ymin, bb.ymax, bb.zmin, bb.zmax)],
                      "valid": wp.val().isValid()}
    info["note"] = ("Only parts changed by V2 are exported (cold block and keeper in aluminium 6061-T6; split keeper; "
                    f"platform pocket {P.pocket_depth} mm, no shim). Lid snout geometry is NOT generated: its bore depends on the "
                    "LCPLN50XIR nose/barrel diameter, which must be measured. All other parts = Rev B files.")
    return info


# ------------------------------------------------------------------------------------------------
# Report
# ------------------------------------------------------------------------------------------------
def write_markdown(rep, path):
    o = rep["optical"]
    rt = rep["residence_times"]
    th = rep["thermal"]["2.0"]
    kp = rep["keeper"]
    lat = rep["lateral"]
    cl = rep["clamp"]
    eq = rep["equilibration"]["rows"]
    cd = rep["crystal_displacement"]
    L = []
    w = L.append
    w("# KIMBLE Assembly V2 — Engineering Report\n")
    w(f"**Status:** {rep['release_state']} · {rep['pressure_classification']} · fabrication_approved = **false** · "
      "methane_pressure_qualified = **false**\n")
    w("V2 keeps the Rev B architecture (water-cooled TEC hot side, removable cold block, independent sleeves, "
      "top-limited spring clamp, dry-N₂ lid) and changes only what the design review and the LCPLN50XIR objective require. "
      "Inputs: KIMBLE OD 1.9–2.2 mm and ID 1.5–1.8 mm (DWK K1, **unverified**), 2.2 mm sleeve bore, Rev B 1.4 × 12 mm slot.\n")
    w("Drawings: [cross-section](drawings/v2_1_cross_section.png) · [heat transfer](drawings/v2_2_heat_transfer.png) · "
      "[optical clearance](drawings/v2_3_optical_clearance.png)\n")
    w("## 1. V2 changes\n")
    w("| Area | Rev B | V2 | Why |\n|---|---|---|---|")
    w(f"| Cold block + keeper metal | copper C110 | aluminium {V.MAT['grade']} (k {V.MAT['k']:.0f} vs 390 W/mK) | owner decision; lighter, easier to machine; gradient still negligible |")
    w(f"| Height setting | 2.0 pocket + 0.4 stainless shim | {P.pocket_depth} pocket sized to the heat sink, **no shim** | water block seats the stack directly; pocket printed to the measured block + TEC |")
    w(f"| Keeper viewing opening | 1.4 × 12 slot | **no slot**: split keeper, two pads either side of the 12 mm observation zone | 1.4 slot limits NA to {o['revb_primary_na']:.2f}; 50× needs 0.65 |")
    w("| Groove lip (obs. zone) | square | 0.2 × 45° chamfer, Y −8…+4 | groove edge would clip the NA 0.65 cone |")
    w("| Window support | 1.2 printed ledge, 1.5 above keeper | 0.3 metal ledge, 0.5 above keeper (window 1.0 mm lower) | Rev B puts the 50× front 1.21 mm below the window top |")
    w("| Window heater | optional | required (~15 mW at 2 °C) | unheated window 9.6 °C < room dew point 11.1 °C |")
    w("| Temperature sensing | MP-2444 #1 (+X) | + MP-2444 #2 (−X, mirror) + dummy-capillary calibration | redundancy, lateral gradient, ΔT block→fluid |")
    w("| Groove grease | filled | to capillary centreline only (~90 µL / 40 mm) | thermal contact on lower half; grease kept out of view |")
    w("| Sleeves | 2.2 bore | optional close-fit inserts sized from measured OD | removes up to 0.15 mm radial play |")
    w("| Block alignment | free | Ø2.2 dummy rod through both sleeves during clamping | free block: 6.8 % side-contact risk |")
    w("| Springs | unmatched | matched ±5 % set, feeler-checked corner gaps | unmatched range 29.7–40.8 N per spring |\n")
    w("## 2. Residence time (corrected KIMBLE ID, 10 µL/min)\n")
    w("| Region | ID 1.5 mm | ID 1.8 mm |\n|---|---|---|")
    for L_ in (40.0, 12.0):
        a, b = [r for r in rt if r["region_mm"] == L_]
        w(f"| {L_:.0f} mm {'cold block' if L_ == 40 else 'observation length'} | {a['tau_s']:.0f} s ({a['volume_uL']} µL) | {b['tau_s']:.0f} s ({b['volume_uL']} µL) |")
    w("\nThe earlier 100 µm TSU figures (1.89 s / 0.57 s) do not apply to the KIMBLE prototype. Mean velocity 0.066–0.094 mm/s.\n")
    w("## 3. Optical clearance\n")
    w("Primary: **Olympus LCPLN50XIR**, 50×, NA 0.65, OFN22, WD 3.76–4.50 mm through glass, collar 0–1.2 mm. "
      "WD **3.76 mm used conservatively** pending verification of the objective marking and collar setting. "
      "Secondary (literature only): MPlanN 10×, NA 0.25, WD 10.6 mm.\n")
    w("| Objective | Case | Unvignetted NA | Limited by | Free distance to window (mm) | Glass in path | FOV |\n|---|---|---|---|---|---|---|")
    for r in o["v2"]:
        w(f"| {r['objective']} V2 | OD {r['od']}, {r['focus']} | {r['na_unvignetted']} | {r['limiting_feature']} | "
          f"{r['free_distance_front_to_window_mm']} | {r['glass_in_path_mm']} | {r['fov_mm']} |")
    for r in o["revb"]:
        if r["objective"] == "LCPLN50XIR":
            w(f"| LCPLN50XIR **Rev B** | OD {r['od']}, {r['focus']} | {r['na_unvignetted']} | {r['limiting_feature']} | "
              f"{r['free_distance_front_to_window_mm']} | {r['glass_in_path_mm']} | {r['fov_mm']} |")
    w(f"\n- V2 passes all LCPLN50XIR cases: NA ≥ {o['v2_primary_min_na']}, free distance ≥ {o['v2_primary_min_free_mm']} mm (≥ 0.5 required). "
      "Margin is small (0.19 mm worst case): set window height by the hard column stop, not gasket compression, and verify with a focus test.")
    w("- Glass in path = 1.0 window + 0.2 wall = **1.2 mm, at the collar limit**. A thicker wall or window exceeds the correction range; a 0.5 mm window is the fallback.")
    w(f"- Objective must descend {o['nose_requirement']['objective_insertion_depth_below_lid_top_mm']} mm below the lid top; barrel Ø must be ≤ {o['nose_requirement']['max_barrel_d_in_low_well_mm']} mm in the low well. "
      "**Nose/barrel diameter not assumed — measure.** Lid snout not generated until then.")
    w(f"- **532 nm Raman:** {o['raman_532nm']}")
    w(f"- Model: {o['model_note']}\n")
    w("## 4. Keeper retention and contact stress\n")
    for r in kp["per_corner"]:
        w(f"- OD {r['od']}: lift to solid keeper {r['lift_to_solid_keeper_mm']} mm (Rev B slot-edge lift {r['rev_b_slot_edge_lift_mm']} mm).")
    ts = rep["tolerance_stack"]
    w(f"- Pocket-matched stack (no shim; block + TEC measured, pocket printed ±0.10): min floor {kp['tolerance_stack_floor_clearance_build_min_mm']} mm, "
      f"min top {kp['tolerance_stack_top_clearance_build_min_mm']} mm, P(contact) = {kp['p_keeper_contact_build']}.")
    w(f"- Blind print (nothing measured): min floor {ts['blind']['floor_clearance_mm']['min']}, min top {ts['blind']['top_clearance_mm']['min']} mm. "
      f"TEC swap to a standard −01 without reprinting: min floor {ts['tec_swap']['floor_clearance_mm']['min']} mm, "
      f"P(floor contact) = {ts['tec_swap']['p_floor_contact']} → with no shim, a TEC change needs a pocket reprint.")
    w("- Split keeper: the pads stop lift at |ΔY| 6–15 mm; over the 12 mm observation zone the glass is free and fully visible.")
    w(f"- Allowable forced displacement (20 mm fixed-guided span, {K.INPUTS['glass_allowable'][0] / 1e6:.0f} MPa): **{kp['allowable_forced_displacement_um']} µm**, "
      f"force {kp['force_at_allowable_N']} N. Hertz at that force on an R0.2 edge over 1 mm: p_max {kp['hertz_p_max_MPa_at_allowable_force']:.0f} MPa "
      f"(surface tension est. {kp['hertz_surface_tension_est_MPa']} MPa).")
    w(f"- **Verdict:** {kp['verdict']}\n")
    w("## 5. Lateral alignment and close-fit inserts\n")
    w(f"- Free block (±0.2 lateral ASM): P(side contact) = {lat['free_block']['p_side_contact'] * 100:.1f} %, min side clearance {lat['free_block']['min_side_clearance_mm']} mm.")
    w(f"- Dummy-rod jig (±0.05): P = {lat['dummy_rod_jig']['p_side_contact'] * 100:.1f} %, min {lat['dummy_rod_jig']['min_side_clearance_mm']} mm.")
    w(f"- Inserts: {lat['insert_rule']} Wall {lat['insert_sizing'][0]['insert_wall_mm']} mm at OD 1.9; none needed at OD 2.2.\n")
    w("## 6. Thermal gradients aluminium block → glass → fluid\n")
    w(f"Block setpoint 2.0 °C; window held at {th['window']['t_window_C']} °C (dew point {th['window']['room_dew_point_C']} °C + 3; "
      f"heater {th['window']['heater_W_for_dew_plus_3C'] * 1000:.0f} mW; unheated {th['window']['t_window_unheated_C']} °C).\n")
    w("| OD/ID | Interface | G' (W/m·K) | Heat in (W/m) | T_fluid − T_block (K) |\n|---|---|---|---|---|")
    for r in th["rows"]:
        w(f"| {r['od']}/{r['id']} | {r['interface']} | {r['G_per_len_W_mK']} | {r['q_in_W_per_m']} | {r['dT_fluid_minus_block_K']} |")
    w(f"\n{th['conclusion']} Aluminium gradient between thermistor tip and groove: {th['block_internal_dT_K'] * 1000:.1f} mK. "
      f"Block thermal mass {rep['equilibration']['block_thermal_mass_J_K']} J/K.\n")
    w("## 7. Thermal equilibration\n")
    for r in eq:
        w(f"- ID {r['id']}: 99 % within {r['length_to_99pct_mm']} mm of the block edge; step 99 % in {r['time_to_99pct_s']} s; "
          f"block edge → observation zone {r['transit_to_obs_zone_s']:.0f} s.")
    w(f"- {rep['equilibration']['conclusion']}\n")
    w("## 8. Crystal displacement through the observation region (10 µL/min, single-phase nominal)\n")
    w("| Objective | ID | FOV (mm) | u mean / centre (mm/s) | FOV transit centre / mean (s) | 12 mm transit (s) | Growth front across FOV (s) | Max Q to hold a free crystal 30 s (µL/min) |\n|---|---|---|---|---|---|---|---|")
    for r in cd:
        w(f"| {r['objective']} | {r['id']} | {r['fov_mm']} | {r['u_mean_mm_s']} / {r['u_centre_mm_s']} | {r['fov_transit_centre_s']} / {r['fov_transit_mean_s']} | "
          f"{r['obs_zone_transit_mean_s']:.0f} | {r['growth_front_fov_crossing_s'][0]}–{r['growth_front_fov_crossing_s'][1]:.0f} | {r['max_q_uL_min_to_hold_free_crystal_30s']} |")
    w("\nWall-attached crystals stay put; free crystals leave the 50× field in 2–7 s at 10 µL/min. For 50× kinetics use stop-flow, "
      "≤ 0.8 µL/min, or stage tracking; the 10× field (2.2 mm) tolerates ~4–5 µL/min. Propagation rates from Wenqi's notes "
      "(3.1–156.3 µm/s) must be verified against the paper. Gas–liquid flow changes these velocities.\n")
    w("## 9. Peltier clamp\n")
    w(f"- Nominal {cl['per_spring_nominal_N']} N per spring, {cl['total_nominal_N']} N total ({cl['tec_pressure_kPa']} kPa on the TEC); margin to solid {cl['margin_to_solid_mm']} mm; stop: {cl['stop']}.")
    w(f"- Unmatched springs (k ±10 %, free length ±0.3, column ±0.1 ASM): {cl['per_spring_range_unmatched_N'][0]}–{cl['per_spring_range_unmatched_N'][1]} N (ratio {cl['max_min_ratio_unmatched']}). Matched ±5 %: {cl['per_spring_range_matched_pm5pct_N'][0]}–{cl['per_spring_range_matched_pm5pct_N'][1]} N.")
    w(f"- {cl['procedure']}")
    w(f"- Open: {cl['open_item']}.\n")
    w("## 10. Dummy-capillary calibration procedure\n")
    for i, s in enumerate(rep["calibration_procedure"], 1):
        w(f"{i}. {s}")
    w("\n## 11. Changed-part CAD\n")
    for k_, v in rep.get("cad", {}).items():
        if isinstance(v, dict):
            w(f"- `{k_}`: volume {v['volume_mm3']} mm³, valid = {v['valid']} — step/{k_}.step, stl/{k_}.stl")
    if "cad" in rep:
        w(f"- {rep['cad']['note']}\n")
    w("## 12. Gates and required evidence\n")
    w(f"- **Pressure:** {rep['pressure_items']}")
    w(f"- **Reserved interfaces:** {rep['reserved_interfaces']}")
    w("- Required before fabrication approval:")
    for s in rep["required_evidence_before_fabrication"]:
        w(f"  - {s}")
    w("\nNothing in this report approves fabrication, methane use or pressurized operation.")
    path.write_text("\n".join(L) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--no-cad", action="store_true")
    ap.add_argument("--platform-v5", type=pathlib.Path, help="owner PlatformV5.stl (hash-checked) -> platform_v2 with the 1.6 mm pocket")
    a = ap.parse_args()
    (OUT / "drawings").mkdir(parents=True, exist_ok=True)
    rep = V.report()
    if not a.no_cad:
        rep["cad"] = build_cad(OUT, a.platform_v5)
    (OUT / "v2_report.json").write_text(json.dumps(rep, indent=1, default=str), encoding="utf-8")
    drawing_cross_section(OUT / "drawings" / "v2_1_cross_section.png", rep)
    drawing_heat(OUT / "drawings" / "v2_2_heat_transfer.png", rep)
    drawing_optical(OUT / "drawings" / "v2_3_optical_clearance.png", rep)
    write_markdown(rep, OUT / "ENGINEERING_REPORT_V2.md")
    print("wrote", OUT)


if __name__ == "__main__":
    main()
