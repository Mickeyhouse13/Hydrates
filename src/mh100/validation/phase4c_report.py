"""Phase 4c: thermal isolation of the cooled assembly (PEEK spacers) - parallel paths, sensitivity, stiffness/focus, load by mechanism.
Run: PYTHONPATH=src python -m mh100.validation.phase4c_report

Interpretation to confirm: spacers separate the cooled assembly (rail + TEC + heat-rejection block) from the structural base; the optical
retaining frame is a separate lever (stack budget). All k, E, CTE, emissivities, wire sizes are ASSUMED unless labelled baseline.
"""
import itertools
import pathlib

import pandas as pd
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from mh100.calculations import isolation_supports as iso, cooling_budget as cb, enclosure_thermal as et
from mh100.cad.parameters import Params

OUT = pathlib.Path(__file__).resolve().parents[3] / "outputs"
(OUT / "calculations").mkdir(parents=True, exist_ok=True)
(OUT / "plots").mkdir(parents=True, exist_ok=True)
P = Params()
DT = 17.0
WIRES = iso.wiring_conductance(12, 0.127e-3, 0.1) + iso.wiring_conductance(2, 0.64e-3, 0.1)   # 3 PT100 x 4 leads (AWG36) + 2 TEC leads (AWG22), Cu, 100 mm (ASSUMED)


def baseline_paths():
    s = iso.Supports(wires=WIRES)
    pa = iso.paths(s, DT)
    print(f"== 1. Parallel conduction paths across the isolation at dT = {DT:.0f} K (4 x 5x5x5 mm PEEK, k 0.29; M2 stainless screws; air gap; wires assumed)")
    for k, v in pa.items():
        print(f"  {k:26s} {v['G_W_per_K']*1e3:7.2f} mW/K   {v['Q_W']:.3f} W   {v['fraction']*100:4.0f} %")
    print(f"  PEEK alone: {iso.g_spacers(iso.Supports())*DT:.3f} W (the illustrative 0.10 W); the screws are {iso.g_fasteners(iso.Supports())/iso.g_spacers(iso.Supports()):.1f}x the PEEK path; "
          f"the gas gap under the {iso.Supports().footprint_area*1e4:.0f} cm2 footprint is {iso.g_gas_gap(iso.Supports())/iso.g_spacers(iso.Supports()):.1f}x the PEEK path.")
    pd.DataFrame([{"path": k, **v} for k, v in pa.items()]).to_csv(OUT / "calculations" / "isolation_parallel_paths.csv", index=False)


def sensitivity():
    rows = []
    def add(tag, val, s):
        pa = iso.paths(s, DT)
        rows.append({"parameter": tag, "value": val, "G_total_mW_K": pa["TOTAL"]["G_W_per_K"] * 1e3, "Q_total_W": pa["TOTAL"]["Q_W"],
                     "Q_spacers_W": pa["PEEK spacers"]["Q_W"], "Q_fasteners_W": pa["fasteners"]["Q_W"], "Q_gas_W": pa["gas gap over footprint"]["Q_W"],
                     "k_axial_N_per_m": iso.axial_stiffness(s), "k_lateral_N_per_m": iso.lateral_stiffness(s)})
    for a in (3e-3, 5e-3, 8e-3, 10e-3):
        add("spacer side [mm]", a * 1e3, iso.Supports(a=a, b=a, wires=WIRES))
    for L in (3e-3, 5e-3, 8e-3, 12e-3, 20e-3):
        add("spacer length [mm]", L * 1e3, iso.Supports(length=L, wires=WIRES))
    for n in (3, 4, 6, 8):
        add("number of spacers", n, iso.Supports(n=n, n_fasteners=n, wires=WIRES))
    for m in ("stainless", "titanium", "peek", "nylon", "none"):
        add("fastener material", m, iso.Supports(fastener_material=m, n_fasteners=0 if m == "none" else 4, wires=WIRES))
    for f in ("air", "armaflex"):
        add("gap fill", f, iso.Supports(gap_fill=f, wires=WIRES))
    for kp in (0.25, 0.29, 0.35):
        add("PEEK k [W/m.K]", kp, iso.Supports(k=kp, wires=WIRES))
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "calculations" / "isolation_sensitivity.csv", index=False)
    print("\n== 2. Sensitivity of the total isolation conduction at 17 K (spacers + screws + gas gap + radiation + wiring)")
    for par, g in df.groupby("parameter", sort=False):
        print(f"  {par:22s} " + "; ".join(f"{r.value if isinstance(r.value, str) else f'{r.value:g}'}: {r.Q_total_W:.2f} W" for _, r in g.iterrows()))
    return df


def stiffness_and_focus():
    print("\n== 3. Mechanical stiffness and optical alignment")
    s = iso.Supports()
    ka, kl = iso.axial_stiffness(s), iso.lateral_stiffness(s)
    print(f"  4 x 5x5x5 PEEK: axial {ka:.1e} N/m ({ka/1e6:.0f} N/um), lateral {kl:.1e} N/m; 5 N clamp load -> {iso.deflection(5, ka)*1e6:.2f} um; 1 N sideways pull -> {iso.deflection(1, kl)*1e6:.2f} um")
    print("  Stiffness is not the issue; creep under sustained load and thermal cycling of PEEK are not assessed (grade-dependent).")
    dof = iso.depth_of_focus_um(550, 0.65)
    print(f"  Depth of focus of the 50x/0.65 objective ~ {dof:.1f} um (wave term n*lambda/NA^2 at 550 nm)")
    rows = []
    for L, dT_rail in itertools.product((3e-3, 5e-3, 8e-3, 12e-3), (10.0, 20.0, 30.0)):
        sL = iso.Supports(length=L)
        d = iso.focus_drift_um(sL, 0.5 * dT_rail, dT_rail)
        rows.append({"spacer_length_mm": L * 1e3, "rail_cooling_K": dT_rail, "focus_drop_um": d, "multiples_of_DOF": d / dof})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "calculations" / "isolation_focus_drift.csv", index=False)
    r = df[(df.spacer_length_mm == 5) & (df.rail_cooling_K == 20)].iloc[0]
    print(f"  Focus drop of the rail top on a 20 K cool-down (5 mm spacers, mean spacer dT 10 K; CTE assumed): {r.focus_drop_um:.1f} um = {r.multiples_of_DOF:.1f} x DOF -> REFOCUS REQUIRED after cool-down; "
          f"drift scales with spacer length ({df[(df.spacer_length_mm==3)&(df.rail_cooling_K==20)].focus_drop_um.iloc[0]:.1f} um at 3 mm, {df[(df.spacer_length_mm==12)&(df.rail_cooling_K==20)].focus_drop_um.iloc[0]:.1f} um at 12 mm)")


def load_by_mechanism():
    rows = []
    cases = {
        "baseline: stainless screws, bare frame": (iso.Supports(wires=WIRES), et.EnclosureAssumptions()),
        "PEEK screws": (iso.Supports(fastener_material="peek", wires=WIRES), et.EnclosureAssumptions()),
        "PEEK screws + isolated frame (25 %)": (iso.Supports(fastener_material="peek", wires=WIRES), et.EnclosureAssumptions(frame_cold_fraction=0.25)),
        "no fasteners modelled": (iso.Supports(fastener_material="none", n_fasteners=0, wires=WIRES), et.EnclosureAssumptions()),
    }
    for tc, purge in itertools.product((278.15, 268.15), (0.0, 0.2)):
        for name, (s, a) in cases.items():
            r = cb.breakdown(tc, purge, P, a, s)
            rows.append({"case": name, "T_rail_C": tc - 273.15, "purge_slpm": purge, "conduction_W": r["conduction_W"], "convection_W": r["convection_W"],
                         "radiation_W": r["radiation_W"], "purge_enthalpy_W": r["purge_enthalpy_W"], "process_W": r["process_W"], "TOTAL_W": r["TOTAL_W"],
                         "cond_supports_W": r["conduction_supports_W"], "cond_gas_gaps_W": r["conduction_gas_gaps_W"]})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "calculations" / "cooling_load_by_mechanism.csv", index=False)
    print("\n== 4. Cooling load by mechanism [W] (dry contact, 6 mm ArmaFlex, structure at 22 C)")
    d = df[(df.T_rail_C == 5.0) & (df.purge_slpm == 0.2)]
    print("  rail 5 C, purge 0.2 sL/min:   conduction | convection | radiation | purge | process | TOTAL   (conduction split: supports | gas gaps)")
    for _, r in d.iterrows():
        print(f"   {r['case']:40s} {r.conduction_W:5.3f} | {r.convection_W:5.3f} | {r.radiation_W:5.3f} | {r.purge_enthalpy_W:5.3f} | {r.process_W:5.4f} | {r.TOTAL_W:5.3f}   ({r.cond_supports_W:.3f} | {r.cond_gas_gaps_W:.3f})")
    d0 = df[(df.T_rail_C == -5.0) & (df.purge_slpm == 0.2) & (df.case.str.startswith("PEEK screws +"))].iloc[0]
    print(f"  Best case at rail -5 C (PEEK screws + isolated frame): total {d0.TOTAL_W:.2f} W, conduction {d0.conduction_W:.2f} W, process {d0.process_W*1e3:.1f} mW")
    print("  NOTE: the earlier Phase 4b budget (0.34 W) contained NO conduction path through the support structure; with isolation paths the load is higher.")
    fig, ax = plt.subplots(figsize=(8, 4))
    d = df[(df.T_rail_C == 5.0) & (df.purge_slpm == 0.2)]
    bottom = [0.0] * len(d)
    for col, c in (("conduction_W", "C3"), ("convection_W", "C0"), ("radiation_W", "C1"), ("purge_enthalpy_W", "C2"), ("process_W", "C4")):
        ax.bar(range(len(d)), d[col], bottom=bottom, label=col.replace("_W", ""), color=c)
        bottom = [b + v for b, v in zip(bottom, d[col])]
    ax.set_xticks(range(len(d))); ax.set_xticklabels([c.replace(": ", ":\n") for c in d.case], fontsize=6)
    ax.set(ylabel="cooling load [W]", title="Cooling load by mechanism (rail 5 C, purge 0.2 sL/min)"); ax.legend(fontsize=7)
    fig.tight_layout(); fig.savefig(OUT / "plots" / "cooling_load_by_mechanism.png", dpi=150); plt.close(fig)


def frame_isolation_geometry():
    print("\n== 5. Isolating the OPTICAL frame from the rail with 5 mm spacers does not fit the optical stack")
    spare = P.z_front_lens - P.obj_margin - P.z_lid_top
    print(f"  Stack budget above the lid: {spare:.2f} mm spare. A 5 mm spacer under the frame would raise the lid by 5 mm: barrel-envelope collision (placeholder margin {P.obj_margin} mm).")
    a_strip = (P.rail_length * P.rail_width - P.rail_length * P.groove_width) * 1e-6
    for gap in (0.1, 0.3, 0.45, 1.0):
        g = et.n2_props(285.0)["k"] * a_strip / (gap * 1e-3)
        print(f"  Frame lifted {gap:.2f} mm off the rail: gas conduction over the {a_strip*1e4:.1f} cm2 rail strip = {g*1e3:.1f} mW/K = {g*DT:.2f} W at 17 K "
              f"({g/iso.g_spacers(iso.Supports()):.1f}x the four PEEK spacers)")
    print("  => a small gap does not isolate; the cover must be retained without the frame covering the cold rail (clip-retained cover, frame beside the rail), or the frame accepted as cold.")


def main():
    baseline_paths()
    sensitivity()
    stiffness_and_focus()
    load_by_mechanism()
    frame_isolation_geometry()


if __name__ == "__main__":
    main()
