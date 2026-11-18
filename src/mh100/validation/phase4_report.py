"""Phase 4 quantitative report: fluid-vs-stage temperature, contact strategy, cooling-load budget, time constants,
mechanical constraints, fluidic dead volumes. Runs in any env that has numpy/pandas/matplotlib (equilibrium from cached P2F curve).
Run: PYTHONPATH=src python -m mh100.validation.phase4_report

ALL thermal inputs (h_amb, contact arc/gap, k of gas/paste/insulation) are ASSUMED ranges. The tables are sensitivity studies.
"""
import itertools
import pathlib

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import pandas as pd

from mh100.calculations import (equilibrium as eq, fluids as f, geometry as g, thermal_network as tn, mechanical as m,
                                fluidics as fl, heat_transfer as ht)

OUT = pathlib.Path(__file__).resolve().parents[3] / "outputs"
(OUT / "calculations").mkdir(parents=True, exist_ok=True)
(OUT / "plots").mkdir(parents=True, exist_ok=True)
SC = g.od_scenarios()
GEO = {k: {"r_i": 50e-6, "r_si": v["silica_od"] / 2, "r_f": v["finished_od"] / 2} for k, v in SC.items()}
HYDRATE_W = 3.89e-3       # full-conversion upper bound, design case (phase2_report)


def contact_strategy():
    model = eq.primary_model()
    te = model.t_eq(50e5)
    t_fluid = te - 2.0
    rows = []
    fills = {"dry gas film (k=0.024)": tn.K_N2, "paste/pad k=1": tn.K_PASTE_RANGE[0], "paste/pad k=3": tn.K_PASTE_RANGE[1]}
    for (sc, geo), (fname, kf), h, arc in itertools.product(GEO.items(), fills.items(), (5.0, 10.0, 30.0), (30.0, 60.0, 120.0)):
        a = tn.Assumptions(h_amb=h, k_fill=kf, contact_arc_deg=arc)
        r = tn.fluid_rail_offset(geo, a, t_fluid, hydrate_power_w=HYDRATE_W)
        rows.append({"scenario": sc[:1], "fill": fname, "h_amb": h, "contact_arc_deg": arc, "R_contact": r["R_contact"], "R_wall": r["R_wall"],
                     "dT_ambient_K": r["dT_ambient_K"], "dT_hydrate_K": r["dT_hydrate_K"], "dT_total_K": r["dT_total_K"]})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "calculations" / "thermal_contact_strategy.csv", index=False)
    print(f"== Fluid-minus-rail offset (design: 50 bar, T_eq {te-273.15:.2f} C, 2 K subcooling -> fluid {t_fluid-273.15:.2f} C; hydrate 3.89 mW over 50 mm)")
    base = df[(df.scenario == "A") & (df.h_amb == 10.0) & (df.contact_arc_deg == 60.0)]
    for _, r in base.iterrows():
        print(f"  {r['fill']:24s} R'_contact {r.R_contact:6.2f} R'_wall {r.R_wall:5.2f} K.m/W | dT ambient {r.dT_ambient_K:5.2f} K  hydrate {r.dT_hydrate_K:5.2f} K  total {r.dT_total_K:5.2f} K")
    print("  Range over h 5-30 W/m2K, arc 30-120 deg (scenario A): "
          + "; ".join(f"{k.split(' (')[0]}: {g_.dT_total_K.min():.2f}-{g_.dT_total_K.max():.2f} K" for k, g_ in df[df.scenario == 'A'].groupby('fill')))
    # rail setpoints to reach target subcooling (dry vs paste), design h and arc
    rows = []
    for P in (30, 40, 50, 60, 70, 80):
        tep = model.t_eq(P * 1e5)
        for dT in (1, 2, 3, 4, 5):
            tf = tep - dT
            row = {"P_bar": P, "dT_sub_K": dT, "T_fluid_C": round(tf - 273.15, 2)}
            for nm, kf in (("dry", tn.K_N2), ("paste_k1", 1.0)):
                a = tn.Assumptions(k_fill=kf)
                off = tn.fluid_rail_offset(GEO["A_od_is_coated"], a, tf, hydrate_power_w=0.0)["dT_ambient_K"]
                row[f"T_rail_setpoint_{nm}_C"] = round(tf - off - 273.15, 2)
            rows.append(row)
    sp = pd.DataFrame(rows)
    sp.to_csv(OUT / "calculations" / "rail_setpoints.csv", index=False)
    r = sp[(sp.P_bar == 50) & (sp.dT_sub_K == 1)].iloc[0]
    print(f"  Rail setpoint for 1 K subcooling at 50 bar: fluid {r.T_fluid_C} C -> rail {r.T_rail_setpoint_dry_C} C (dry) / {r.T_rail_setpoint_paste_k1_C} C (paste k=1)")
    fig, ax = plt.subplots(figsize=(6.5, 4))
    for (fname, kf), c in zip(fills.items(), ("C3", "C0", "C2")):
        d = df[(df.scenario == "A") & (df.fill == fname) & (df.contact_arc_deg == 60.0)]
        ax.plot(d.h_amb, d.dT_total_K, "o-", color=c, label=fname)
    ax.axhline(1.0, color="k", ls=":", lw=1); ax.text(5.3, 1.05, "1 K subcooling target", fontsize=8)
    ax.set(xlabel="h_amb [W/m2K] (assumed)", ylabel="fluid - rail offset [K]", title="Fluid temperature offset (assumed inputs, arc 60 deg)")
    ax.legend(fontsize=8); fig.tight_layout(); fig.savefig(OUT / "plots" / "thermal_contact_strategy.png", dpi=150); plt.close(fig)


def equilibration_and_budget():
    mdot_w = 1e-9 / 60 * f.density(50e5, 278.15, "Water")
    cp_w = f.cp_mass(50e5, 278.15, "Water")
    mdot_g = f.methane_molar_flow(0.1 * f.SCCM_TO_M3S) * 0.016043
    mcp = mdot_w * cp_w + mdot_g * f.cp_mass(50e5, 278.15, "Methane")
    print(f"\n== Fluid equilibration: mdot*cp = {mcp*1e6:.1f} uW/K")
    for fname, kf in (("dry", tn.K_N2), ("paste k=1", 1.0)):
        r = tn.fluid_rail_offset(GEO["A_od_is_coated"], tn.Assumptions(k_fill=kf), 277.7)
        L = tn.thermal_length(mcp, r["R_total"])
        print(f"  {fname}: thermal length {L*1e3:.2f} mm (3 lengths = {3*L*1e3:.1f} mm of the 50 mm cooled zone)")
    print("  The fluid reaches rail temperature within a few mm; the offset above is a heat-gain offset, not a transit lag.")
    ax_g = tn.rail_axial_gradient(0.2, 0.06)
    print(f"  Rail axial conduction gradient for 0.2 W/m loading, copper: {ax_g*1e6:.2f} uK (rail uniformity is set by the TEC cold face and contacts, not by rail conduction)")

    # cooling load budget (areas from the Phase 3 CAD envelope: frame 60x24 with 30x8 opening, 1.6 mm sides, cover in opening, rail ends)
    a_frame_top = (60 * 24 - 30 * 8) * 1e-6
    a_frame_sides = 2 * (60 + 24) * 1.6e-6
    a_cover = 30 * 8 * 1e-6
    a_exposed = a_frame_top + a_frame_sides + a_cover
    a_ins = (2 * (60 + 12) * 4 + 2 * (60 + 30) * 3.5) * 1e-6
    t_ins = 7e-3     # lateral insulation thickness beside the 60x30 TEC in the 100x44 block
    sens = ht.feed_capacity_rate() * (295.15 - 278.15)   # feeds from 22 C room to a 5 C rail (was a 1-5 K pre-cool constant 0.365 mW)
    rows = []
    for h, k_ins in itertools.product(tn.H_AMB_RANGE, tn.K_INS_RANGE):
        for d_t in (22.0, 26.0, 32.0):
            r = tn.cooling_load(a_exposed, h, d_t, a_ins, t_ins, k_ins, hydrate_w=HYDRATE_W, sensible_w=sens)
            rows.append({"h_amb": h, "k_ins": k_ins, "dT_amb_cold_K": d_t, **{k: round(v, 4) for k, v in r.items()}})
    lb = pd.DataFrame(rows)
    lb.to_csv(OUT / "calculations" / "cooling_load_budget.csv", index=False)
    lo, hi = lb.total_W.min(), lb.total_W.max()
    d26 = lb[lb.dT_amb_cold_K == 26.0]
    print(f"\n== Cooling-load budget on the cold side (exposed cold metal {a_exposed*1e4:.1f} cm2; insulation {a_ins*1e4:.1f} cm2 x 7 mm; assumed h, k_ins)")
    print(f"  Total {lo:.2f}-{hi:.2f} W over the assumed ranges (26 K: {d26.total_W.min():.2f}-{d26.total_W.max():.2f} W); hydrate 3.9 mW + sensible 0.4 mW are < 1 % of it.")
    print("  => the cooler is sized by LEAKS (exposed cold metal + insulation), not by the chemistry. Module NOT selected: spec = Qc >= 1.5-2x load at the")
    print(f"     hot-cold difference (~T_amb + rejection rise - T_cold ~ 32-35 K): Qc >= {1.5*lo:.1f}-{2*hi:.1f} W at dT ~ 32-35 K; compare Chen's 65 W-max module on a larger chip.")
    c_rail = tn.lumped_mass_heat_capacity(2.838e-6, tn.CU_RHO, tn.CU_CP)
    c_frame = tn.lumped_mass_heat_capacity(1.574e-6, tn.AL_RHO, tn.AL_CP)
    c = c_rail + c_frame
    print(f"  Cold mass (copper rail {c_rail:.1f} + aluminium frame {c_frame:.1f}) = {c:.1f} J/K (TEC cold plate excluded -> times are lower bounds)")
    for q in (0.5, 1.0, 2.0):
        print(f"    net cooling {q:.1f} W: pull-down of 26 K in >= {tn.lumped_cooldown_time(c, 26.0, q):.0f} s")


def mechanical():
    print("\n== Mechanical constraints (elastic; material constants textbook/UNSOURCED; no allowable stress is known)")
    for sc, v in SC.items():
        print(f"  {sc}: silica OD {v['silica_od']*1e6:.0f} um")
        for R in (25e-3, 50e-3, 100e-3):
            print(f"    bend radius {R*1e3:5.0f} mm -> surface stress {m.bending_stress(v['silica_od'], R)/1e6:6.0f} MPa (allowable unknown; Molex datasheet gives no bend radius)")
        print(f"    self-weight: 34 mm post-to-fitting span, mid deflection {m.simply_supported_mid_deflection_self_weight(v['silica_od'], 100e-6, 0.034)*1e6:.2f} um; "
              f"104 mm unsupported {m.simply_supported_mid_deflection_self_weight(v['silica_od'], 100e-6, 0.104)*1e6:.0f} um; 40 mm overhang tip {m.cantilever_tip_deflection_self_weight(v['silica_od'], 100e-6, 0.040)*1e6:.1f} um")
    dl = m.differential_expansion(0.06, 26.0, m.CTE_CU, m.CTE_SILICA)
    print(f"  Cu rail vs silica over 60 mm, 26 K: {dl*1e6:.0f} um mismatch -> capillary must slide in the groove (no glue, no clamp along the rail)")
    for dT in (2.0, 5.0, 10.0):
        d = m.differential_expansion(0.172, dT, m.CTE_AL, m.CTE_SILICA)
        print(f"  Both fittings rigid on Al brackets 172 mm apart, bracket temperature change {dT:.0f} K: mismatch {d*1e6:.0f} um -> axial stress if fully constrained {m.E_SILICA*d/0.172/1e6:.1f} MPa; keep one fitting floating")


def fluidic():
    print("\n== Fluidic connections: dead volume vs the 0.393 uL cooled volume")
    for sc, v in SC.items():
        bore = v["finished_od_max"] + 0.1e-3
        per_mm = fl.bore_volume_per_mm(bore)
        print(f"  {sc}: fitting bore {bore*1e3:.3f} mm -> {per_mm:.3f} uL per mm of open bore = {fl.dead_volume_fraction(per_mm)*100:.0f} % of the cooled volume; "
              f"5 % allows only {fl.length_for_fraction(bore, 0.05):.2f} mm of open bore")
    print(f"  IDEX candidates (README, compatibility NOT confirmed): P-888 {fl.MICROTEE_P888_NL:.0f} nL = {fl.dead_volume_fraction(fl.MICROTEE_P888_NL*1e-3)*100:.1f} %, "
          f"UH-750 {fl.MICROTEE_UH750_NL:.0f} nL = {fl.dead_volume_fraction(fl.MICROTEE_UH750_NL*1e-3)*100:.0f} % of the cooled volume")
    vol = lambda L: g.volume(100e-6, L) * 1e9
    q_tot = 2.86 / 60
    print(f"  Zone volumes (100 um ID): inlet 75 mm {vol(0.075):.2f} uL ({vol(0.075)/q_tot:.0f} s), cooled 50 mm {vol(0.05):.2f} uL ({vol(0.05)/q_tot:.1f} s), outlet 75 mm {vol(0.075):.2f} uL ({vol(0.075)/q_tot:.0f} s) at 2.86 uL/min")
    print("  Seal design must make the wetted path shrink to the capillary ID at the fitting face; a bore wider than the OD is not acceptable.")


def main():
    contact_strategy()
    equilibration_and_budget()
    mechanical()
    fluidic()


if __name__ == "__main__":
    main()
