"""Phase-2 additions: Chen benchmark reproduction, equilibrium/subcooling, heat budget, optics clearance.
Run: python -m mh100.validation.phase2_report
"""
import pathlib
import numpy as np
import pandas as pd
from mh100.calculations import (chen_model as c, equilibrium as eq, fluids as f, heat_transfer as ht,
                                crystal_growth as cg, optics as o, geometry as g)

OUT = pathlib.Path(__file__).resolve().parents[3] / "outputs" / "calculations"
OUT.mkdir(parents=True, exist_ok=True)
BAR = 1e5


def chen_reproduction():
    p, t = 60.8 * BAR, 279.35
    rho, mu = f.density(p, t, "Methane"), f.viscosity(p, t, "Methane")
    print("== Chen 2017 reproduction (independent, CoolProp) ==")
    print(f"  residence 80 / 2 uL/min: {c.residence_time_min(80):.2f} / {c.residence_time_min(2):.2f} min   (paper 0.4 / 16.1)")
    print(f"  CH4 mass flow at 2 uL/min: {rho * 2e-9 / 60 * 60 * 1e9:.1f} ug/min   (paper 98)")
    for q, ref in ((2, 0.7), (200, 69.0)):
        re = c.channel_reynolds(rho, mu, q * f.ULMIN_TO_M3S)
        print(f"  Re at {q:3d} uL/min: {re:.2f}   (paper {ref})")
    print(f"  D_CH4 = kC*delta_s = {c.diffusivity_from_film(5.98e-3):.2e} m2/s (30 bar row)")
    print(f"  dH per mol CH4 = {c.dh_per_mol_hydrate_ch4()/1e3:.1f} kJ/mol; omega_CH4 = {c.ch4_weight_fraction():.3f} (paper ~0.13)")
    print(f"  Chen cross-section {c.CHANNEL_W**2*1e12:.0f} um2 vs ours {g.area(100e-6)*1e12:.0f} um2 -> {c.CHANNEL_W**2/g.area(100e-6):.1f}x; "
          f"crystallization zone equiv. length {c.channel_length_equivalent()*1e3:.0f} mm")
    rows = []
    for r in c.TABLE2:
        d = dict(zip(c.TABLE2_KEYS, r))
        rh4 = c.r_heat(d["h_prime"], 4.0) * 1e6
        rows.append({"P_bar": d["P_bar"], "heat_limit_4K_um_s": rh4})
    print("  Heat-transfer limit at 4 K (eq 3), um/s:", ", ".join(f"{r['P_bar']:.1f} bar: {r['heat_limit_4K_um_s']:.0f}" for r in rows))
    print("  ESI S9 inversion: Cm from Table-2 beta_B (4 K / 1 K), Hatta, Lewis:")
    for r in c.TABLE2:
        d = dict(zip(c.TABLE2_KEYS, r))
        a4, a1 = c.cm_row(d)
        print(f"    {d['P_bar']:5.1f} bar  Cm={a4:6.0f}/{a1:6.0f} mol/m3  M_H={c.hatta(d['k_prime'], d['kC']):.3f} (paper {d['M_H']})  Le(D=kC*delta)={c.lewis(c.diffusivity_from_film(d['kC'])):.0f}")
    print("    Le range in paper 128-207; D from Fig S3 vs T_eq reproduces the 128 end (80.9 bar), not 207 (computed at subcooled T, lower D)")
    for P, dT, ref in ((80.9, 4.0, "published max 196.3"), (30.0, 1.0, "published min 3.1"), (60.8, 2.0, "Fig 6b ~40-45")):
        d = c.params_at(P)
        v = c.r_total(d["h_prime"], d["k_prime"], d["kC"], dT, c.cm_at(P)) * 1e6
        print(f"    eq10 with Cm(P) at {P} bar, {dT} K: {v:.1f} um/s  ({ref})")
    print(f"  ESI: IR uniformity over observation zone {c.IR_UNIFORMITY_K} K; constriction onset ~{c.CLOG_ONSET_MIN:.0f} min at {c.CLOG_CONDITIONS['P_bar']} bar, 1 K, 20 uL/min (dP 0.02 -> 0.09 bar)")
    print("  Uniform wall-film blockage, HP dP multiplier (geometric illustration; film 'tens of um' per Chen):")
    for film in (10e-6, 20e-6, 30e-6):
        print(f"    film {film*1e6:.0f} um: Chen 200 um channel x{c.hp_dp_factor(100e-6, film):.1f} | our 100 um bore x{c.hp_dp_factor(50e-6, film):.1f} (open area {c.annular_flow_area_fraction(50e-6, film)*100:.0f} %)")


def subcooling_table():
    """Primary model = P2F Klauda-Sandler (live if pinned env, else cached). Chen tables are cross-checks only."""
    model = eq.primary_model()
    chen, nist = eq.chen2017_measured(), eq.nist156()
    print(f"\n== Subcooling cases: primary model {model.name} ==\n   status: {eq.VALIDATION_STATUS}")
    rows = []
    for P in (30, 40, 50, 60, 70, 80):
        te = model.t_eq(P * BAR)
        for dT in (1, 2, 3, 4, 5):
            tf = te - dT
            rows.append({"P_bar": P, "Teq_K": round(te, 3), "dT_K": dT, "T_fluid_C": round(tf - 273.15, 2),
                         "below_0C_ice_risk": eq.below_freezing(tf), "Teq_Chen_interp_K": round(chen.t_eq(P * BAR), 3),
                         "Teq_NIST_interp_K": round(nist.t_eq(P * BAR), 3)})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "subcooling_cases.csv", index=False)
    for P in (30, 50, 80):
        s = df[df.P_bar == P]
        print(f"  {P} bar: Teq={s.Teq_K.iloc[0]} K ({s.Teq_K.iloc[0]-273.15:.2f} C); T_fluid(1..5 K) = "
              + ", ".join(f"{x:.2f}C{'*' if b else ''}" for x, b in zip(s.T_fluid_C, s.below_0C_ice_risk)) + "   (* below 0 C)")
    te50 = model.t_eq(50 * BAR)
    print(f"  Design case 5 C @50 bar -> subcooling = {eq.subcooling(te50, 278.15):.2f} K (P2F) / "
          f"{eq.subcooling(chen.t_eq(50*BAR), 278.15):.2f} K (Chen measured) / {eq.subcooling(nist.t_eq(50*BAR), 278.15):.2f} K (NIST). 5 C is NOT 5 K.")
    print(f"  5 K subcooling at 50 bar needs T_fluid = {te50-5-273.15:.2f} C; at 30 bar {model.t_eq(30*BAR)-5-273.15:.2f} C (below freezing)")
    return df


def heat_budget():
    from mh100.calculations import hydrodynamics  # noqa: F401
    q_std = 0.1 * f.SCCM_TO_M3S
    n_ch4 = f.methane_molar_flow(q_std)
    dh = c.dh_per_mol_hydrate_ch4()
    print("\n== Heat budget, design case ==")
    print(f"  Hydrate formation (upper bound, full CH4 conversion): {ht.hydrate_formation_power(n_ch4, dh)*1e3:.2f} mW  (README earlier est. ~4 mW)")
    for dTs in (1.0, 5.0):
        mdot_w = 1e-9 / 60 * f.density(50e5, 278.15, "Water")
        mdot_g = f.methane_molar_flow(q_std) * 0.016043
        q = (ht.sensible_heat(mdot_w, f.cp_mass(50e5, 278.15, "Water"), dTs) + ht.sensible_heat(mdot_g, f.cp_mass(50e5, 278.15, "Methane"), dTs))
        print(f"  Sensible cooling for dT={dTs:.0f} K feed pre-cool: {q*1e3:.3f} mW")
    print("  Excludes heat leak, contact resistance, enclosure purge: cooling hardware is NOT sized from these numbers.")
    # wall resistance sensitivity: conductivity of silica fixed, Teflon AF range
    for k_af in (0.1, 0.15, 0.25):
        r = ht.wall_resistance(100e-6, 363e-6, 393e-6, 1.4, k_af, 0.05)
        print(f"  Radial wall resistance (50 mm, full contact, k_AF={k_af}): {r:.2f} K/W -> dT_wall at 4 mW = {r*4e-3*1e3:.1f} mK")


def od_scenarios():
    print("\n== TSU100375 OD scenarios (Molex 106815-0140; datasheet 987651-3471) -- finished OD UNCONFIRMED ==")
    for k, v in g.od_scenarios().items():
        print(f"  {k}: silica {v['silica_od']*1e6:.0f} um, finished {v['finished_od']*1e6:.0f} um (+/-10), wall {v['wall']*1e6:.0f} um")
    from mh100.calculations import mechanical as m
    for k, v in g.od_scenarios().items():
        print(f"  Lame bore hoop factor {k}: {m.lame_hoop_factor(50e-6, v['silica_od']/2):.3f} x p (elastic only; not a rating)")


def optics_clearance():
    print("\n== Optical clearance, Olympus LCPLN50XIR (50x/0.65, OFN 22, WD 4.35-5.09 mm glass, cover 0-1.2 mm) ==")
    print(f"  WD conflict kept open: Evident-China {o.OBJ_WD_GLASS_MM} vs Edmund/Evident-EU {o.OBJ_WD_EDMUND_CONFLICT_MM}")
    cover = 0.5
    print(f"  WD at {cover} mm cover (LINEAR interpolation between endpoints; assumption): {o.wd_at_cover(cover):.2f} mm")
    for key, v in g.od_scenarios().items():
        depth = v["finished_od"] * 1e3 / 2 + 0.0 + cover  # centreline -> cover top, zero air gap (best case)
        r_top = o.cone_radius_at_height(0.0, depth)
        r_lens = o.cone_radius_at_height(o.wd_at_cover(cover), depth)
        hmax = o.max_feature_height_for_opening(8.0, depth)
        print(f"  {key}: depth centre->cover top {depth:.3f} mm (air gap 0); cone radius at cover top {r_top:.2f} mm, at front lens {r_lens:.2f} mm "
              f"(needs {2*r_lens:.1f} mm clear dia.); 8 mm opening clears the cone only for features <= {hmax:.2f} mm above the cover")
    L, W = o.barrel_flat_zone_mm(30.0)
    print(f"  Conservative collision envelope (31.0 mm barrel, 40.5 mm long, RMS thread): scanning the 30 mm visible length sweeps {L:.0f} x {W:.0f} mm;")
    print(f"  everything in that footprint must stay below the front-lens plane (<= {o.OBJ_WD_GLASS_MM[0]:.2f} mm above cover minus an UNKNOWN margin).")
    print("  The 60 x 12 mm rail, clamps, sensors, enclosure walls and tube fittings beside the window all fall inside this footprint if taller than that.")
    print("  UNRESOLVED:", "; ".join(o.OBJ_UNRESOLVED))


def growth_vs_window():
    p = c.params_at(49.5)
    cm = c.cm_at(49.5)
    print(f"\n== Chen eq 10 at 49.5 bar, Cm={cm:.0f} mol/m3 from Table-2 beta_B (apparatus dependent; 5 K is an extrapolation) ==")
    rows = []
    for dT in (1, 2, 3, 4, 5):
        v = c.r_total(p["h_prime"], p["k_prime"], p["kC"], dT, cm) * 1e6
        rows.append({"dT_K": dT, "v_um_s": round(v, 1), "t_cross_30mm_s": round(30e3 / v), "extrapolated": dT > 4})
        print(f"  dT={dT} K: {v:6.1f} um/s -> 30 mm in {30e3/v:6.0f} s{'  (outside fitted 1-4 K)' if dT > 4 else ''}")
    pd.DataFrame(rows).to_csv(OUT / "chen_model_49p5bar.csv", index=False)


def main():
    chen_reproduction()
    subcooling_table()
    heat_budget()
    od_scenarios()
    optics_clearance()
    growth_vs_window()


if __name__ == "__main__":
    main()
