"""MH-100 Rev A engineering-mathematics report generator.

Every number in docs/engineering_calculations_rev_a.md is computed here from the implemented modules (or from an INDEPENDENT second path where one exists), so the report
can be regenerated and diffed:   PYTHONPATH=src python -m mh100.validation.engineering_report
Writes: docs/engineering_calculations_rev_a.md, docs/calculation_validation_matrix.md, docs/cad_dimension_traceability.md, outputs/calculations/eng_*.csv, outputs/plots/eng_*.png.
Passing tests are NOT evidence of physical model accuracy; the classification of each block says what kind of evidence exists.
"""
from __future__ import annotations

import csv
import math
import pathlib

import CoolProp.CoolProp as CP
import numpy as np

from mh100.calculations import (cartridge_paths as cp, chen_model as chen, cooling_budget as cb, crystal_growth as cg, enclosure_thermal as et, equilibrium as eq,
                                fluid_temperature as ft, fluids as fl, geometry as geo, heat_transfer as ht, hydrodynamics as hd, isolation_supports as iso, mechanical as mech,
                                pressure_drop as pdrop, rail_profile as rpf, residence_time as rt, subcooling_budget as sb, tec_model as tm, thermal_network as tn)
from mh100.cad.parameters import Params
from .eng_doc import Doc, g, e

ROOT = pathlib.Path(__file__).resolve().parents[3]
DOCS, OUTC, PLOTS = ROOT / "docs", ROOT / "outputs" / "calculations", ROOT / "outputs" / "plots"
P = Params.for_objective("10x")                 # Rev A primary configuration (T2 cartridge, 10x objective); the capillary/thermal numbers do not depend on the objective
BAR = 1e5
# ---- Rev A design case (README example, config/rev_a.yaml): ASSUMED operating state ----
P_OP, T_OP, QG_SCCM, QL_ULMIN, L_COOL = 50e5, 278.15, 0.1, 1.0, 0.05
from mh100.calculations import interfacial_tension as _ift
SIGMA_ASSUMED = round(_ift.sigma(P_OP, T_OP), 4)   # SOURCED fit to Yasuda et al. 2016 (0.0667 N/m); name kept for compatibility


def _csv(name, rows):
    OUTC.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(OUTC / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def state():
    """All hydrodynamic quantities of the design case (single source for report, CSV and tests)."""
    d = geo.TSU_ID
    s = {"d": d, "L": L_COOL, "P": P_OP, "T": T_OP}
    s["rho_l"], s["mu_l"] = fl.density(P_OP, T_OP, "Water"), fl.viscosity(P_OP, T_OP, "Water")
    s["rho_g"], s["mu_g"] = fl.density(P_OP, T_OP, "Methane"), fl.viscosity(P_OP, T_OP, "Methane")
    s["z_r"], s["z_s"] = fl.z_factor(P_OP, T_OP), fl.z_factor(fl.P_STD, fl.T_STD)
    s["q_std"] = QG_SCCM * fl.SCCM_TO_M3S
    s["qg"] = fl.gas_flow_actual(s["q_std"], P_OP, T_OP)
    s["ql"] = QL_ULMIN * fl.ULMIN_TO_M3S
    s["A"], s["V"] = geo.area(d), geo.volume(d, L_COOL)
    s["tau"] = rt.nominal_residence_time(s["V"], s["qg"], s["ql"])
    s["beta"] = rt.no_slip_gas_fraction(s["qg"], s["ql"])
    s["jl"], s["jg"] = hd.superficial(s["ql"], d), hd.superficial(s["qg"], d)
    s["jt"] = s["jl"] + s["jg"]
    s["Re_l"], s["Re_g"] = hd.reynolds(s["rho_l"], s["jl"], d, s["mu_l"]), hd.reynolds(s["rho_g"], s["jg"], d, s["mu_g"])
    s["Re_slug"] = hd.reynolds(s["rho_l"], s["jt"], d, s["mu_l"])
    s["Ca"] = hd.capillary_number(s["mu_l"], s["jt"], SIGMA_ASSUMED)
    s["We"] = hd.weber(s["rho_l"], s["jt"], d, SIGMA_ASSUMED)
    s["Bo"] = hd.bond(s["rho_l"] - s["rho_g"], d, SIGMA_ASSUMED)
    s["delta"] = hd.bretherton_film(d, s["Ca"])
    s["dp_liq"] = pdrop.hagen_poiseuille(s["mu_l"], L_COOL, s["ql"], d)
    s["dp_homog"] = pdrop.homogeneous_two_phase(s["mu_l"], s["mu_g"], L_COOL, s["ql"], s["qg"], d)
    s["dp_bubble"] = hd.bretherton_bubble_dp(s["Ca"], SIGMA_ASSUMED, d / 2)           # Bretherton 1961: 3.58 (3Ca)^(2/3) sigma/r (was 7.16 sigma/r, 2x high)
    return s


# ------------------------------------------------------------------------------------------------ plots
def _plt():
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    return plt


def plot_flow_geometry(s):
    plt = _plt()
    fig, ax = plt.subplots(1, 2, figsize=(12, 3.6), gridspec_kw={"width_ratios": [1, 2.6]})
    r_i, r_si, r_f = (v * 1e6 for v in (50e-6, 166.5e-6, 181.5e-6))
    a = ax[0]
    for r, c, lab in ((r_f, "#d9d9d9", f"coating (Teflon AF, r {r_f:.1f} µm)"), (r_si, "#9ecae1", f"silica (r {r_si:.1f} µm)"), (r_i, "#ffffff", f"bore (r {r_i:.0f} µm)")):
        a.add_patch(plt.Circle((0, 0), r, fc=c, ec="k", lw=0.8))
    a.set_xlim(-200, 200); a.set_ylim(-200, 200); a.set_aspect("equal"); a.set_title("TSU100375 cross-section (to scale, scenario A)", fontsize=9)
    a.annotate("", xy=(r_i, 0), xytext=(0, 0), arrowprops=dict(arrowstyle="<->")); a.text(8, 8, "50", fontsize=8)
    a.text(-190, -190, f"wall 116.5 µm silica + 15 µm coating", fontsize=8)
    b = ax[1]
    L = 6.0; r = 1.0
    d_vis = 0.13                                                   # DRAWN film thickness (exaggerated; the predicted film is ~0.17 um on a 50 um radius = 0.0034 r)
    for x0, x1, kind in ((0.4, 1.6, "gas"), (1.6, 2.2, "liq"), (2.2, 3.7, "gas"), (3.7, 4.3, "liq"), (4.3, 5.7, "gas")):
        if kind == "gas":
            b.add_patch(plt.Rectangle((x0, -r), x1 - x0, 2 * r, fc="#6baed6", ec="none", zorder=1))            # annular liquid film (wall layer) around the bubble
            b.add_patch(plt.Rectangle((x0, -r + d_vis), x1 - x0, 2 * (r - d_vis), fc="#fee391", ec="k", lw=0.6, zorder=2))
        else:
            b.add_patch(plt.Rectangle((x0, -r), x1 - x0, 2 * r, fc="#c6dbef", ec="none"))
    b.plot([0, L], [r, r], "k", lw=1.5); b.plot([0, L], [-r, -r], "k", lw=1.5)
    b.set_xlim(0, L); b.set_ylim(-2.0, 2.0); b.axis("off")
    b.annotate("thin annular liquid film (darker blue)\nTHICKNESS GREATLY EXAGGERATED", xy=(2.9, r - d_vis / 2), xytext=(2.4, 1.55), fontsize=7.5, color="#08519c", ha="center", arrowprops=dict(arrowstyle="-", color="#08519c"))
    b.set_title("Taylor (slug) flow, schematic: CH4 bubbles (yellow) wrapped in a thin liquid film, separated by water slugs (light blue)", fontsize=9)
    b.text(0.4, -1.3, "Film: Bretherton prediction %.2f µm (r = 50 µm) - a model value, NOT measured: UNVALIDATED. Drawn at about 40x the predicted relative thickness." % (s["delta"] * 1e6), fontsize=7.8, color="#a02020")
    b.annotate("", xy=(5.9, 0), xytext=(5.3, 0), arrowprops=dict(arrowstyle="->")); b.text(5.3, 0.25, "flow", fontsize=8)
    b.text(0.4, -1.75, f"j_l = {s['jl']*1e3:.2f} mm/s, j_g = {s['jg']*1e3:.2f} mm/s, j = {s['jt']*1e3:.2f} mm/s; Ca = {s['Ca']:.2e} (σ ASSUMED); no-slip gas fraction {s['beta']:.3f}; regime NOT predicted", fontsize=8)
    fig.tight_layout(); fig.savefig(PLOTS / "eng_flow_geometry.png", dpi=150); plt.close(fig)


def plot_thermal_network(net):
    plt = _plt()
    fig, ax = plt.subplots(figsize=(12, 4.2))
    ax.axis("off"); ax.set_xlim(0, 12); ax.set_ylim(0, 4.4)
    nodes = [(0.7, "T_rail\n(PT100, copper)"), (3.3, "capillary outer wall\n(under the contact arc)"), (6.0, "silica / coating\ninterface"), (8.7, "bore wall"), (11.0, "T_fluid")]
    for x, t in nodes:
        ax.add_patch(plt.Circle((x, 2.5), 0.28, fc="#fdd0a2", ec="k")); ax.text(x, 1.7, t, ha="center", fontsize=8)
    res = [(0.7, 3.3, f"R'_contact = gap/(k_N2 r_f θ)\n= {net['Rc']:.3f} K·m/W\n({100*net['Rc']/net['Rtot']:.0f} % of total)"),
           (3.3, 6.0, f"R'_coating = ln(r_f/r_si)/(2π k_AF φ)\n= {net['Rw_af']:.3f} K·m/W"),
           (6.0, 8.7, f"R'_silica = ln(r_si/r_i)/(2π k_si φ)\n= {net['Rw_si']:.3f} K·m/W")]
    for x0, x1, t in res:
        ax.plot([x0 + 0.28, x0 + 0.5], [2.5, 2.5], "k"); ax.plot([x1 - 0.5, x1 - 0.28], [2.5, 2.5], "k")
        ax.add_patch(plt.Rectangle((x0 + 0.5, 2.35), x1 - x0 - 1.0, 0.3, fc="#c7e9c0", ec="k")); ax.text((x0 + x1) / 2, 3.0, t, ha="center", fontsize=8)
    ax.text(9.85, 2.9, "bore convection\nR'_water = %.3f\n(NOT in the Phase 4\nmodel; added in the\nwedge model)" % net["Rwater"], ha="center", fontsize=7.5, color="gray")
    ax.plot([8.98, 9.2], [2.5, 2.5], "gray", ls="--"); ax.plot([10.5, 10.72], [2.5, 2.5], "gray", ls="--")
    ax.add_patch(plt.Rectangle((9.2, 2.38), 1.3, 0.24, fc="#eeeeee", ec="gray", ls="--"))
    ax.annotate("", xy=(6.0, 1.1), xytext=(6.0, 0.35), arrowprops=dict(arrowstyle="->", lw=2, color="firebrick"))
    ax.text(6.1, 0.4, f"heat gains per length: q'_amb = {net['q_amb']:.4f} W/m (h_amb {net['h_amb']:g} ASSUMED) + q'_hyd = {net['q_hyd']:.4f} W/m (3.89 mW / 50 mm)  →  q' = {net['q']:.4f} W/m", fontsize=8)
    ax.text(0.2, 3.75, f"ΔT_offset = q' (R'_contact + (R'_coating + R'_silica)/φ-equivalent)   φ = arc/360° = {net['phi']:.4f}   →   {net['offset']:.3f} K", fontsize=9)
    ax.text(0.2, 4.1, "ORIGINAL ASSUMED UNIFORM-FILM SCENARIO (Phase 4: 50 µm N2 film under a 60° arc). One assumption among several - NOT the preferred or calibrated value.", fontsize=8.5, color="#a02020", fontweight="bold")
    fig.savefig(PLOTS / "eng_thermal_network.png", dpi=150, bbox_inches="tight"); plt.close(fig)


def plot_wedge_network(rows):
    """rows: [(delta0_um, G_contact, R_contact_wall, R_water, R_total, offset_K)] from fluid_temperature.offset_wedge. Not a preferred scenario: a second assumption set."""
    plt = _plt()
    fig, ax = plt.subplots(1, 2, figsize=(12, 4.4), gridspec_kw={"width_ratios": [1.7, 1]})
    a = ax[0]; a.axis("off"); a.set_xlim(0, 10); a.set_ylim(0, 4.4)
    a.text(0.1, 4.15, "WEDGE-CONTACT SCENARIO (Phase 7): capillary rests on the groove floor, N2 gap grows as a wedge each side", fontsize=8.5, color="#a02020", fontweight="bold")
    mid = rows[min(2, len(rows) - 1)]
    for x, t in ((0.6, "T_rail\n(PT100, copper)"), (4.0, "capillary wall\n(wedge contact)"), (6.6, "bore wall"), (9.2, "T_fluid")):
        a.add_patch(plt.Circle((x, 2.5), 0.26, fc="#fdd0a2", ec="k")); a.text(x, 1.8, t, ha="center", fontsize=8)
    for x0, x1, t in ((0.6, 4.0, "R'_contact+wall = 1/G'\n= %.3f K·m/W\n(delta0 = %g um)" % (mid[2], mid[0])), (6.6, 9.2, "R'_water (bore, Nu = 4.36)\n= %.3f K·m/W" % mid[3])):
        a.plot([x0 + 0.26, x0 + 0.6], [2.5, 2.5], "k"); a.plot([x1 - 0.6, x1 - 0.26], [2.5, 2.5], "k")
        a.add_patch(plt.Rectangle((x0 + 0.6, 2.36), x1 - x0 - 1.2, 0.28, fc="#c7e9c0", ec="k")); a.text((x0 + x1) / 2, 3.1, t, ha="center", fontsize=8)
    a.plot([4.26, 6.34], [2.5, 2.5], "k")
    a.annotate("", xy=(5.0, 2.2), xytext=(5.0, 1.25), arrowprops=dict(arrowstyle="->", lw=2, color="firebrick"))
    a.text(5.15, 1.15, "heat gain q' (ambient + hydrate)", fontsize=8)
    for k, t in enumerate(("Boundary conditions (ALL ASSUMED): rail isothermal at T_rail; ambient h_amb 10 W/m²K, exposed side;",
                           "hydrate heat 3.89 mW / 50 mm; k_AF 0.15, k_Si 1.4 W/m·K; N2 in the wedge gap.",
                           "G' = integral over the wedge of dθ / (a_wall + h(θ)/(k_N2 r)); delta0 (min gap) and seating UNMEASURED.",
                           "Same q' as the uniform-film diagram; only the contact geometry differs.")):
        a.text(0.1, 1.0 - 0.27 * k, t, fontsize=7.2)
    b = ax[1]
    d0 = [r[0] for r in rows]; off = [r[5] for r in rows]
    b.semilogx(d0, off, "o-", color="#2171b5")
    b.set_xlabel("delta0 minimum gap [µm]"); b.set_ylabel("predicted offset ΔT [K]"); b.set_title("wedge-model offset vs unmeasured gap", fontsize=9)
    for x, y in zip(d0, off):
        b.text(x, y, f" {y:.2f}", fontsize=7)
    b.grid(alpha=0.3)
    b.text(0.02, 0.97, "Predicted, uncalibrated. A wide offset range is not a\npreference for any value: a measurement is required.", transform=b.transAxes, fontsize=7, va="top", color="#a02020")
    fig.tight_layout(); fig.savefig(PLOTS / "eng_wedge_network.png", dpi=150); plt.close(fig)


def plot_offset_breakdown(rows, tornado):
    plt = _plt()
    fig, ax = plt.subplots(1, 2, figsize=(12, 3.8))
    labels = [r[0] for r in rows]; vals = [r[1] for r in rows]
    ax[0].barh(labels[::-1], vals[::-1], color=["#9ecae1", "#9ecae1", "#fdae6b", "#fdae6b", "#a1d99b", "#a1d99b"][::-1][: len(vals)])
    ax[0].set_xlabel("contribution to ΔT_offset [K]"); ax[0].set_title("Phase 4 model: where the 2.19 K comes from", fontsize=9)
    for i, v in enumerate(vals[::-1]):
        ax[0].text(v, i, f" {v:.3f}", va="center", fontsize=8)
    names = [t[0] for t in tornado]; lo = [t[1] for t in tornado]; hi = [t[2] for t in tornado]; base = tornado[0][3]
    for i, (n, l, h) in enumerate(zip(names, lo, hi)):
        ax[1].barh(i, h - l, left=l, color="#bcbddc"); ax[1].text(max(l, h), i, f" {l:.2f}–{h:.2f}", va="center", fontsize=8)
    ax[1].axvline(base, color="k", lw=1); ax[1].set_yticks(range(len(names))); ax[1].set_yticklabels(names, fontsize=8); ax[1].invert_yaxis()
    ax[1].set_xlabel("ΔT_offset [K]"); ax[1].set_title("one-at-a-time sensitivity (base 2.19 K)", fontsize=9)
    fig.tight_layout(); fig.savefig(PLOTS / "eng_offset_breakdown.png", dpi=150); plt.close(fig)


def plot_equilibrium(m):
    plt = _plt()
    fig, ax = plt.subplots(1, 2, figsize=(12, 4))
    pp = np.linspace(29, 90, 120)
    ax[0].plot([m.t_eq(p * BAR) - 273.15 for p in pp], pp, "k-", label="P2F Klauda–Sandler (implemented)")
    marks = {"boettger2016": ("o", "Böttger 2016 (13)"), "chen2017_measured": ("s", "Chen 2017 measured (6)"), "nist156_via_chen": ("^", "NIST #156 via Chen (6)")}
    rows = list(csv.DictReader(open(OUTC / "equilibrium_validation_points.csv", encoding="utf-8")))
    for k, (mk, lab) in marks.items():
        sel = [r for r in rows if r["dataset"] == k]
        ax[0].plot([float(r["T_exp_K"]) - 273.15 for r in sel], [float(r["P_bar"]) for r in sel], mk, mfc="none", label=lab)
        ax[1].plot([float(r["P_bar"]) for r in sel], [float(r["error_K"]) for r in sel], mk, mfc="none", label=lab)
    ax[0].set_xlabel("T [°C]"); ax[0].set_ylabel("P [bar abs]"); ax[0].legend(fontsize=8); ax[0].set_title("CH4–water L–H–V equilibrium", fontsize=9)
    ax[1].axhline(0, color="k", lw=0.8); ax[1].set_xlabel("P [bar abs]"); ax[1].set_ylabel("T_model − T_experiment [K]"); ax[1].legend(fontsize=8); ax[1].set_title("residuals", fontsize=9)
    fig.tight_layout(); fig.savefig(PLOTS / "eng_equilibrium_validation.png", dpi=150); plt.close(fig)


def plot_loads(rows):
    plt = _plt()
    fig, ax = plt.subplots(figsize=(9, 4))
    keys = ["conduction gas gaps", "conduction supports/leads", "T2 carriers", "convection", "radiation", "purge enthalpy", "process heat"]
    cols = ["#9ecae1", "#6baed6", "#fd8d3c", "#a1d99b", "#fdd0a2", "#bcbddc", "#d9d9d9"]
    labs = [r["case"] for r in rows]
    bottom = np.zeros(len(rows))
    for k, c in zip(keys, cols):
        v = np.array([r[k] for r in rows]); ax.bar(labs, v, bottom=bottom, label=k, color=c); bottom += v
    for i, b in enumerate(bottom):
        ax.text(i, b + 0.01, f"{b:.2f} W", ha="center", fontsize=8)
    ax.set_ylabel("cold-side load [W]"); ax.legend(fontsize=7); ax.set_title("Cold-side load by mechanism, T1 vs T2 (purge 0.2 sL/min)", fontsize=9)
    fig.tight_layout(); fig.savefig(PLOTS / "eng_t1_t2_loads.png", dpi=150); plt.close(fig)


def plot_subcool_map(grid):
    plt = _plt()
    fig, ax = plt.subplots(figsize=(8, 4.4))
    pbars = sorted({r["P_bar"] for r in grid}); subs = [1, 2, 3, 4, 5]
    Z = np.array([[next(r["rail_C_wedge"] for r in grid if r["P_bar"] == p and r["dsub"] == s) for p in pbars] for s in subs])
    im = ax.imshow(Z, origin="lower", aspect="auto", extent=[pbars[0] - 2.5, pbars[-1] + 2.5, 0.5, 5.5], cmap="coolwarm_r")
    for i, s in enumerate(subs):
        for j, p in enumerate(pbars):
            r = next(r for r in grid if r["P_bar"] == p and r["dsub"] == s)
            ax.text(p, s, f"{r['rail_C_wedge']:.1f}" + ("*" if r["ice"] else ""), ha="center", va="center", fontsize=7)
    fig.colorbar(im, label="rail setpoint [°C] (wedge offset)"); ax.set_xlabel("P [bar abs]"); ax.set_ylabel("target actual subcooling [K]")
    ax.set_title("Required rail setpoint (* = fluid below 0 °C: ice/supercooling risk)", fontsize=9)
    fig.tight_layout(); fig.savefig(PLOTS / "eng_subcooling_rail_map.png", dpi=150); plt.close(fig)


def plot_tec(fig_chk):
    plt = _plt()
    m = tm.PHASE7_CANDIDATES[3]
    fig, ax = plt.subplots(figsize=(7, 4))
    dts = np.linspace(0, 70, 50)
    th = 300.15
    ax.plot(dts, [m.qc(6.7, th - d, th) for d in dts], "k-", label="linear rated-point model (I = 6.7 A)")
    ax.plot(list(fig_chk), [v[1] for v in fig_chk.values()], "ro", label="datasheet figure, read by eye (±1 W)")
    ax.set_xlabel("ΔT [K]"); ax.set_ylabel("Qc [W]"); ax.legend(fontsize=8); ax.set_title("Tark CP14-127-06-L1-W4.5, Th = 27 °C: model vs figure", fontsize=9)
    fig.tight_layout(); fig.savefig(PLOTS / "eng_tec_model_check.png", dpi=150); plt.close(fig)


# ------------------------------------------------------------------------------------------------ assembly
def build_engineering_doc(write_plots=True):
    from . import eng_sections as s1, eng_sections2 as s2, eng_sections3 as s3
    PLOTS.mkdir(parents=True, exist_ok=True)
    d = Doc()
    st = state()
    s1.sec_intro(d)
    s1.sec_basis(d, st)
    s1.sec_geometry(d, st)
    if write_plots:
        plot_flow_geometry(st)
    s1.sec_hydro(d, st)
    m = eq.CachedCurve()
    if write_plots:
        plot_equilibrium(m)
    s2.sec_equilibrium(d, m)
    res = s2.sec_thermal(d)
    s3.sec_loads(d)
    s3.sec_feasibility(d, res["offset_sd"])
    s3.sec_tec(d)
    s3.sec_mechanical(d)
    s3.sec_unvalidated(d)
    return d.text(), st, res


def main():
    from . import eng_matrix
    text, st, res = build_engineering_doc()
    (DOCS / "engineering_calculations_rev_a.md").write_text(text, encoding="utf-8")
    (DOCS / "calculation_validation_matrix.md").write_text(eng_matrix.validation_matrix_text(), encoding="utf-8")
    (DOCS / "cad_dimension_traceability.md").write_text(eng_matrix.traceability_text(), encoding="utf-8")
    _csv("eng_design_case.csv", [{"quantity": k, "value": v} for k, v in st.items()])
    print("written: docs/engineering_calculations_rev_a.md, calculation_validation_matrix.md, cad_dimension_traceability.md; tables in outputs/calculations/eng_*.csv; plots outputs/plots/eng_*.png")


if __name__ == "__main__":
    main()
