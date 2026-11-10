"""Phase 4b thermal sensitivity under the user's baseline decisions: dry contact, 6 mm ArmaFlex (k 0.036), sealed enclosure + dry-N2 purge.
Run (CAD or any env with CoolProp): PYTHONPATH=src python -m mh100.validation.phase4b_report

Analyses: purge flow, insulation thickness, enclosure leakage/wall conductance, cold-block temperature, dry-contact uncertainty (Monte Carlo).
All boundary inputs are ASSUMED/unsourced where flagged in enclosure_thermal.py; results are sensitivities, not predictions.
"""
import itertools
import pathlib

import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from mh100.calculations import enclosure_thermal as et, thermal_network as tn, equilibrium as eq, geometry as g, mechanical as m
from mh100.cad.parameters import Params

OUT = pathlib.Path(__file__).resolve().parents[3] / "outputs"
(OUT / "calculations").mkdir(parents=True, exist_ok=True)
(OUT / "plots").mkdir(parents=True, exist_ok=True)
P = Params()
A0 = et.EnclosureAssumptions()
T_COLD0 = 278.15           # 5 C rail: design reference; swept in section 4
HYDRATE_W = 3.89e-3
PURGE = (0.0, 0.01, 0.05, 0.1, 0.2)


def purge_and_load():
    rows = []
    for q, T in itertools.product(PURGE, (T_COLD0, 268.15)):
        r = et.cold_load(T, q, P, A0)
        rows.append({k: (round(v, 5) if isinstance(v, float) else v) for k, v in r.items()})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "calculations" / "thermal_purge_load.csv", index=False)
    print("== 1. Purge flow: natural vs forced convection and cold load (rail 5 C | -5 C)")
    for T in (T_COLD0, 268.15):
        d = df[df.T_cold_K == T]
        print(f"  rail {T-273.15:+.0f} C: h_natural {d.h_natural.iloc[0]:.1f} W/m2K (conduction-limited at the 1.6 mm frame edge), h_forced 0 -> {d.h_forced.iloc[-1]:.2f} W/m2K at 0.2 sL/min "
              f"(u {d.u_purge_m_s.iloc[-1]*1e3:.1f} mm/s), mixed {d.h_mixed.iloc[0]:.1f} -> {d.h_mixed.iloc[-1]:.1f}")
        print(f"    cold load {d.Q_total_W.iloc[0]:.3f} W (sealed) -> {d.Q_total_W.iloc[-1]:.3f} W (0.2 sL/min); purge sensible into gas {d.Q_purge_into_node_W.iloc[-1]*1e3:.1f} mW; gas {d.T_gas_K.iloc[-1]-273.15:.1f} C")
    d = df[df.T_cold_K == T_COLD0].iloc[-1]
    print(f"  Breakdown at rail 5 C, 0.2 sL/min: frame top (0.5 mm gas gap to lid) {d.Q_frame_top_W:.3f} W, frame sides {d.Q_frame_sides_W:.3f}, cover/window {d.Q_cover_W:.3f}, insulated stack {d.Q_insulated_stack_W:.3f}")
    print("  => purge flow barely changes the stage load; forced h is ~30x below natural h at 0.2 sL/min. The frame-top gap and frame edges dominate.")


def insulation_sweep():
    rows = []
    for t in (0.0, 1.5e-3, 3e-3, 6e-3, 10e-3, 20e-3):
        for fc in (1.0, 0.25):
            a = et.EnclosureAssumptions(insulation_t=t, frame_cold_fraction=fc)
            r = et.cold_load(T_COLD0, 0.2, P, a)
            rows.append({"insulation_mm": t * 1e3, "frame_cold_fraction": fc, "Q_total_W": r["Q_total_W"], "Q_insulated_stack_W": r["Q_insulated_stack_W"],
                         "Q_frame_top_W": r["Q_frame_top_W"], "Q_frame_sides_W": r["Q_frame_sides_W"]})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "calculations" / "thermal_insulation_sweep.csv", index=False)
    print("\n== 2. Insulation thickness (ArmaFlex k 0.036) on the non-optical stack; frame bare vs thermally isolated (25 % cold)")
    for fc in (1.0, 0.25):
        d = df[df.frame_cold_fraction == fc]
        print(f"  frame cold fraction {fc}: " + "; ".join(f"{r.insulation_mm:.1f} mm: {r.Q_total_W:.3f} W (stack {r.Q_insulated_stack_W:.3f})" for _, r in d.iterrows()))
    b0 = df[(df.insulation_mm == 0) & (df.frame_cold_fraction == 1)].iloc[0]
    b6 = df[(df.insulation_mm == 6) & (df.frame_cold_fraction == 1)].iloc[0]
    print(f"  0 -> 6 mm saves {b0.Q_total_W-b6.Q_total_W:.3f} W of {b0.Q_total_W:.3f} W; what remains at 6 mm is the frame (optical: cannot take 6 mm, only 0.45 mm of stack budget is spare) "
          f"and the window: frame top {b6.Q_frame_top_W:.3f} W + sides {b6.Q_frame_sides_W:.3f} W vs insulated stack {b6.Q_insulated_stack_W:.3f} W.")
    return df


def leakage_and_humidity():
    model = eq.primary_model()
    rows = []
    for q, leak in itertools.product(PURGE, (0.0005, 0.002, 0.01, 0.05)):
        a = et.EnclosureAssumptions(leak_slpm=leak)
        w, td = et.dew_point_enclosure(q, a)
        rows.append({"purge_slpm": q, "leak_slpm": leak, "w": w, "T_dew_C": td - 273.15})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "calculations" / "enclosure_dewpoint.csv", index=False)
    coldest = {"rail 5 C": 5.0, "rail 0 C": 0.0, "rail -5 C": -5.0}
    print("\n== 3. Enclosure leakage (room-air ingress) and dew point; dry-N2 purge dilutes ingress (well mixed; adsorption/permeation ignored)")
    print(f"  Room air: 22 C, 50 % RH -> dew point {et.dew_point(295.15, et.w_ambient(A0))-273.15:.1f} C")
    for leak in (0.0005, 0.002, 0.01, 0.05):
        d = df[df.leak_slpm == leak]
        print(f"  leak {leak} sL/min: dew point " + ", ".join(f"{r.purge_slpm} -> {r.T_dew_C:.0f} C" for _, r in d.iterrows()))
    # minimum purge to keep dew point 5 K below the coldest exposed surface (rail -5 C, leak 0.01 sL/min)
    for leak in (0.002, 0.01, 0.05):
        for tc in (-5.0, 0.0):
            qs = np.linspace(0.001, 0.4, 400)
            ok = [q for q in qs if et.dew_point_enclosure(q, et.EnclosureAssumptions(leak_slpm=leak))[1] - 273.15 <= tc - 5.0]
            print(f"  leak {leak} sL/min, coldest surface {tc:+.0f} C: dew point 5 K below needs purge >= {min(ok) if ok else float('nan'):.3f} sL/min (0.2 design flow {'OK' if ok and 0.2 >= min(ok) else 'NOT enough'})")
    print("  A sealed enclosure with NO purge has the room dew point (~11 C): any cold surface below that condenses/frosts. Purge is mandatory.")
    # wall conductance effect on gas node and load
    rows = []
    for kw in (0.05, 0.2, 1.0):
        a = et.EnclosureAssumptions(k_wall=kw)
        r = et.cold_load(T_COLD0, 0.2, P, a)
        rows.append({"k_wall": kw, "T_gas_C": r["T_gas_K"] - 273.15, "Q_total_W": r["Q_total_W"]})
    wl = pd.DataFrame(rows)
    wl.to_csv(OUT / "calculations" / "thermal_wall_conductance.csv", index=False)
    print("  Shell/lid conductivity 0.05/0.2/1.0 W/m.K -> gas node " + ", ".join(f"{r.T_gas_C:.1f} C" for _, r in wl.iterrows()) + "; load " + ", ".join(f"{r.Q_total_W:.3f} W" for _, r in wl.iterrows()))
    fig, ax = plt.subplots(figsize=(6.2, 4))
    for leak in (0.0005, 0.002, 0.01, 0.05):
        d = df[df.leak_slpm == leak]
        ax.plot(d.purge_slpm, d.T_dew_C, "o-", label=f"leak {leak} sL/min")
    for tc, ls in ((5, ":"), (0, "--"), (-5, "-.")):
        ax.axhline(tc, color="k", ls=ls, lw=0.8)
    ax.set(xlabel="dry-N2 purge [sL/min]", ylabel="enclosure dew point [C]", title="Dew point vs purge (rail temperature lines 5/0/-5 C)")
    ax.legend(fontsize=7); fig.tight_layout(); fig.savefig(OUT / "plots" / "enclosure_dewpoint.png", dpi=150); plt.close(fig)


def cold_block_sweep():
    rows = []
    for tc in range(-8, 9, 2):
        T = tc + 273.15
        r = et.cold_load(T, 0.2, P, A0)
        w, td = et.dew_point_enclosure(0.2, A0)
        rows.append({"T_rail_C": tc, "Q_total_W": r["Q_total_W"], "T_dew_C": td - 273.15, "dew_margin_K": tc - (td - 273.15),
                     "cap_gain_W_m": et.capillary_gain_per_length(T, P, A0)})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "calculations" / "thermal_cold_block_sweep.csv", index=False)
    print("\n== 4. Cold-block temperature (purge 0.2 sL/min, leak 0.002 sL/min)")
    print("  T_rail [C] : load [W] : dew margin [K] -> " + "; ".join(f"{r.T_rail_C:+.0f}: {r.Q_total_W:.2f}: {r.dew_margin_K:.0f}" for _, r in df.iterrows()))
    print(f"  Load grows ~{(df.Q_total_W.iloc[0]-df.Q_total_W.iloc[-1])/16*1e3:.0f} mW per K of rail temperature; hydrate heat is 3.9 mW.")
    return df


def dry_contact_uncertainty(n=20000, seed=1):
    rng = np.random.default_rng(seed)
    model = eq.primary_model()
    te = model.t_eq(50e5)
    sc_geo = g.od_scenarios()
    rows = []
    for sc, v in sc_geo.items():
        geo = {"r_i": 50e-6, "r_si": v["silica_od"] / 2, "r_f": v["finished_od"] / 2}
        p_sc = Params(od_scenario=sc[0])
        for dT_sub in (1.0, 2.0, 5.0):
            t_f = te - dT_sub
            q_amb = et.capillary_gain_per_length(t_f, p_sc, A0)
            arc = rng.uniform(20, 120, n)
            gap = rng.uniform(10e-6, 100e-6, n)
            rw = np.array([tn.r_wall(geo["r_i"], geo["r_si"], geo["r_f"], 1.4, 0.15, a / 360.0) for a in arc])
            rc = gap / (tn.K_N2 * geo["r_f"] * np.radians(arc))
            off_a = q_amb * (rw + rc)
            off_t = (q_amb + HYDRATE_W / 0.05) * (rw + rc)
            for nm, off in (("ambient", off_a), ("ambient+hydrate", off_t)):
                p5, p50, p95 = np.percentile(off, [5, 50, 95])
                rows.append({"scenario": sc[:1], "dT_sub_K": dT_sub, "component": nm, "P5_K": p5, "P50_K": p50, "P95_K": p95,
                             "frac_exceeding_subcooling": float(np.mean(off > dT_sub))})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "calculations" / "thermal_dry_contact_montecarlo.csv", index=False)
    print("\n== 5. Dry-contact uncertainty (Monte Carlo n=20000: contact arc U(20,120) deg, gas film U(10,100) um; k_si 1.4, k_AF 0.15; 6 mm insulated stack)")
    q_amb = et.capillary_gain_per_length(te - 2.0, P, A0)
    print(f"  Capillary heat gain through the optical stack: {q_amb*1e3:.0f} mW/m (earlier assumed-h estimate: 146 mW/m); hydrate 78 mW/m (3.89 mW over 50 mm)")
    for _, r in df[(df.scenario == "A")].iterrows():
        print(f"  scenario A, subcooling {r.dT_sub_K:.0f} K, {r.component:16s}: offset P5 {r.P5_K:.2f} / P50 {r.P50_K:.2f} / P95 {r.P95_K:.2f} K; offset > subcooling in {r.frac_exceeding_subcooling*100:.0f} % of draws")
    fig, ax = plt.subplots(figsize=(6, 3.8))
    arc = rng.uniform(20, 120, n); gap = rng.uniform(10e-6, 100e-6, n)
    geo = {"r_i": 50e-6, "r_si": P.silica_od / 2e3, "r_f": P.finished_od / 2e3}
    rw = np.array([tn.r_wall(geo["r_i"], geo["r_si"], geo["r_f"], 1.4, 0.15, a / 360.0) for a in arc[:4000]])
    rc = gap[:4000] / (tn.K_N2 * geo["r_f"] * np.radians(arc[:4000]))
    off = (q_amb + HYDRATE_W / 0.05) * (rw + rc)
    ax.hist(off, bins=60, color="C0"); ax.axvline(2.0, color="k", ls=":"); ax.text(2.05, ax.get_ylim()[1] * 0.9, "2 K subcooling", fontsize=8)
    ax.set(xlabel="fluid - rail offset [K] (dry contact, incl. hydrate heat)", ylabel="draws", title="Dry-contact offset distribution (assumed ranges)")
    fig.tight_layout(); fig.savefig(OUT / "plots" / "thermal_dry_contact_offset.png", dpi=150); plt.close(fig)
    return df


def mechanical_proof():
    sigma = 100e3 * 6894.757      # 100 kpsi minimum proof test (Molex), a tensile proof stress, NOT an allowable
    print("\n== 6. Bend radius vs the 100 kpsi proof-test stress (informational; NOT an allowable, not a pressure rating)")
    for sc, v in g.od_scenarios().items():
        print(f"  {sc[:1]}: elastic surface stress equals {sigma/1e6:.0f} MPa at R = {m.min_radius_for_stress(v['silica_od'], sigma)*1e3:.1f} mm "
              f"(silica OD {v['silica_od']*1e6:.0f} um); at R = 50 mm the stress is {m.bending_stress(v['silica_od'], 0.05)/1e6:.0f} MPa = {m.bending_stress(v['silica_od'], 0.05)/sigma*100:.0f} % of proof")
    print("  Proof testing screens flaws at 100 kpsi in tension; it says nothing about fatigue, coating damage, bending-plus-axial combinations or internal pressure.")
    print("  Minimum bend radius and pressure-rated connector: UNRESOLVED (manufacturer).")


def main():
    purge_and_load()
    insulation_sweep()
    leakage_and_humidity()
    cold_block_sweep()
    dry_contact_uncertainty()
    mechanical_proof()


if __name__ == "__main__":
    main()
