"""Reproduce Rev A design-case numbers and sweeps. Run: python -m mh100.validation.rev_a_report

Writes CSVs to outputs/calculations and plots to outputs/plots. Prints discrepancies vs README values.
"""
import itertools
import pathlib
import numpy as np
import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from mh100.calculations import (fluids as f, geometry as g, residence_time as rt, hydrodynamics as h,
                                pressure_drop as pd_, crystal_growth as cg, optics as o,
                                mechanical as m, heat_transfer as ht)

ROOT = pathlib.Path(__file__).resolve().parents[3]
OUT = ROOT / "outputs"
(OUT / "calculations").mkdir(parents=True, exist_ok=True)
(OUT / "plots").mkdir(parents=True, exist_ok=True)

D, TOL, L = 100e-6, 4e-6, 0.050
P, T = 50e5, 278.15
QG_STD, QL = 0.1 * f.SCCM_TO_M3S, 1.0 * f.ULMIN_TO_M3S
from mh100.calculations import interfacial_tension as _ift
SIGMA_ASSUMED = round(_ift.sigma(50e5, 278.15), 4)  # N/m SOURCED fit to Yasuda, Mori & Ohmura 2016 (was a 0.07 placeholder)


def case(d=D, length=L, p=P, t=T, qg_std=QG_STD, ql=QL, z_r=None):
    qg = f.gas_flow_actual(qg_std, p, t, z_r=z_r)
    v = g.volume(d, length)
    rho_l, mu_l = f.density(p, t, "Water"), f.viscosity(p, t, "Water")
    rho_g, mu_g = f.density(p, t, "Methane"), f.viscosity(p, t, "Methane")
    jl, jg = h.superficial(ql, d), h.superficial(qg, d)
    jt = jl + jg
    return {
        "d_um": round(d * 1e6, 6), "L_mm": round(length * 1e3, 6), "P_bar": round(p / 1e5, 6), "T_C": round(t - 273.15, 6),
        "Z_methane": f.z_factor(p, t) if z_r is None else z_r,
        "Qg_reactor_uL_min": round(qg / f.ULMIN_TO_M3S, 9), "Ql_uL_min": round(ql / f.ULMIN_TO_M3S, 9),
        "V_uL": v * 1e9, "tau_nominal_s": rt.nominal_residence_time(v, qg, ql),
        "beta_no_slip": rt.no_slip_gas_fraction(qg, ql),
        "j_l_mm_s": jl * 1e3, "j_g_mm_s": jg * 1e3, "j_total_mm_s": jt * 1e3,
        "Re_liquid": h.reynolds(rho_l, jl, d, mu_l),
        "Re_gas": h.reynolds(rho_g, jg, d, mu_g),
        "Ca_total_ASSUMED_sigma": h.capillary_number(mu_l, jt, SIGMA_ASSUMED),
        "dP_liquid_only_mbar": pd_.hagen_poiseuille(mu_l, length, ql, d) / 100,
        "dP_homog_estimate_mbar": pd_.homogeneous_two_phase(mu_l, mu_g, length, ql, qg, d) / 100,
    }


def main():
    base = case()
    base_readme_z = case(z_r=0.90)
    print("== Design case: 100 um ID, 50 mm, 50 bar abs, 5 C, 0.1 sccm CH4, 1 uL/min water ==")
    for k, v in base.items():
        print(f"  {k:28s} {v:.4g}")
    print("\n== Discrepancy check vs README (README Z=0.90 / Z_std=CoolProp) ==")
    print(f"  Qg_r  README 1.86   | Z=0.90: {base_readme_z['Qg_reactor_uL_min']:.3f} | CoolProp Z={base['Z_methane']:.4f}: {base['Qg_reactor_uL_min']:.3f} uL/min")
    print(f"  tau   README 8.25 s | Z=0.90: {base_readme_z['tau_nominal_s']:.2f} | CoolProp: {base['tau_nominal_s']:.2f} s")
    print(f"  dP    README 5.09 mbar | computed {base['dP_liquid_only_mbar']:.3f} mbar")

    vmin, vnom, vmax = g.volume_bounds(D, TOL, L)
    print(f"\n  Volume (50 mm): {vnom*1e9:.4f} uL, ID-tol worst case [{vmin*1e9:.4f}, {vmax*1e9:.4f}] (+/-{g.relative_volume_uncertainty(D, TOL)*100:.0f}%)")
    print(f"  dP uncertainty from ID tol alone (d^-4): +{((D/(D-TOL))**4-1)*100:.0f}% / -{(1-(D/(D+TOL))**4)*100:.0f}%")

    # Stoichiometry
    s = cg.stoich_summary(QG_STD, QL, f.density(P, T, "Water"))
    print("\n== Stoichiometry (ideal CH4.5.75H2O) ==")
    for k, v in s.items():
        print(f"  {k:28s} {v if isinstance(v, str) else format(v, '.4g')}")

    # Lame
    print(f"\n  Lame hoop factor at bore (bare silica, coating neglected): {m.lame_hoop_factor(D/2, 363e-6/2):.3f} x p")
    print(f"  Wall resistance 50 mm (full contact, k_si=1.4, k_AF=0.15 ASSUMED): {ht.wall_resistance(D, 363e-6, 393e-6, 1.4, 0.15, L):.2f} K/W")

    # Growth vs window
    print("\n== Growth distance at published bounds vs 30 mm opening / 0.44 mm field ==")
    for t in (10, 30, 60, 120):
        print(f"  t={t:4d}s  slow {cg.growth_distance(cg.V_GROWTH_MIN, t)*1e3:7.3f} mm | fast {cg.growth_distance(cg.V_GROWTH_MAX, t)*1e3:7.3f} mm")
    print(f"  Time for fastest front to traverse 30 mm: {cg.time_to_traverse(30e-3, cg.V_GROWTH_MAX):.0f} s; 50 mm: {cg.time_to_traverse(50e-3, cg.V_GROWTH_MAX):.0f} s")
    print(f"  Objective field {o.object_field(22, 50):.2f} mm -> {o.fields_to_span(30, 0.44):.0f} fields to tile 30 mm (camera FOV unknown, <= 0.44 mm)")

    # Sweeps
    rows = []
    for d_um, Ld, p_bar, qg_s, ql_ul in itertools.product([50, 75, 100, 150, 200], [25, 50, 100], [30, 50, 80], [0.02, 0.05, 0.1, 0.2], [0.5, 1, 2]):
        rows.append(case(d=d_um * 1e-6, length=Ld * 1e-3, p=p_bar * 1e5, qg_std=qg_s * f.SCCM_TO_M3S, ql=ql_ul * f.ULMIN_TO_M3S) | {"Qg_std_sccm": qg_s})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "calculations" / "rev_a_sweep.csv", index=False)

    sub = df[(df.L_mm == 50) & (df.P_bar == 50) & (df.Qg_std_sccm == 0.1) & (df.Ql_uL_min == 1.0)]
    fig, ax = plt.subplots(1, 2, figsize=(9, 3.6))
    ax[0].loglog(sub.d_um, sub.dP_liquid_only_mbar, "o-"); ax[0].set(xlabel="ID [um]", ylabel="liquid-only dP [mbar]", title="dP ~ d^-4")
    ax[1].semilogx(sub.d_um, sub.tau_nominal_s, "o-"); ax[1].set(xlabel="ID [um]", ylabel="nominal tau [s]", title="Residence time, 50 mm")
    fig.tight_layout(); fig.savefig(OUT / "plots" / "id_sweep.png", dpi=150)

    d100 = df[(df.d_um == 100) & (df.L_mm == 50) & (df.Ql_uL_min == 1)]
    fig, ax = plt.subplots(figsize=(5, 3.6))
    for p_bar, grp in d100.groupby("P_bar"):
        ax.plot(grp.Qg_std_sccm, grp.tau_nominal_s, "o-", label=f"{p_bar:.0f} bar abs")
    ax.set(xlabel="CH4 [sccm]", ylabel="nominal tau [s]", title="100 um, 50 mm, 1 uL/min water"); ax.legend()
    fig.tight_layout(); fig.savefig(OUT / "plots" / "flow_pressure_sweep.png", dpi=150)
    print(f"\nSweep rows: {len(df)} -> outputs/calculations/rev_a_sweep.csv; plots in outputs/plots/")
    pd.DataFrame([base]).T.to_csv(OUT / "calculations" / "rev_a_design_case.csv", header=["value"])


if __name__ == "__main__":
    main()
