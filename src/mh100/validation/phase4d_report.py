"""Phase 4d: single-support thermal isolation, every structural conduction path, cover configurations, isolation-configuration comparison.
Run: PYTHONPATH=src python -m mh100.validation.phase4d_report
All k, lead sizes, emissivities, CTEs are ASSUMED where flagged; objective DOF 0.65 um is the manufacturer (Edmund) figure."""
import pathlib

import pandas as pd

from mh100.calculations import isolation_supports as iso, cooling_budget as cb, enclosure_thermal as et, structural_paths as sp, optics as o
from mh100.cad.parameters import Params

OUT = pathlib.Path(__file__).resolve().parents[3] / "outputs" / "calculations"
OUT.mkdir(parents=True, exist_ok=True)
P = Params()
DT = 17.0


def inventory():
    s = iso.Supports(fastener_material="peek")
    rows = sp.inventory(P, s, DT)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "structural_conduction_inventory.csv", index=False)
    tot = df.G_W_per_K.sum()
    print(f"== 1. Every path between the cooled assembly and warm structures (dT {DT:.0f} K; PEEK screws; one PEEK support system)")
    for r in rows:
        print(f"  {r['path']:52s} {r['mechanism']:14s} G {r['G_W_per_K']*1e3:7.2f} mW/K  Q {r['Q_W']:.3f} W   {r['basis'] if r['G_W_per_K']==0 else ''}")
    print(f"  Sum of modelled paths: {tot*1e3:.1f} mW/K = {tot*DT:.2f} W at {DT:.0f} K (the PEEK spacers are {df.G_W_per_K.iloc[0]/tot*100:.0f} % of it)")
    s2 = iso.Supports(fastener_material="stainless")
    tot2 = pd.DataFrame(sp.inventory(P, s2, DT)).G_W_per_K.sum()
    print(f"  With stainless screws the sum is {tot2*1e3:.1f} mW/K = {tot2*DT:.2f} W ({tot2/tot:.1f}x).")
    print("  One support system suffices: the only solid link from the cooled stack to ANY warm structure (base, enclosure, lid, microscope) is the PEEK spacer set and its screws;")
    print("  every other path is gas, radiation, the capillary itself, or electrical leads. The enclosure shell/lid mounts to the base; the microscope is independent.")


def covers():
    rows = sp.cover_configs(P)
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "cover_configurations.csv", index=False)
    print("\n== 2. Should the optical cover move thermally with the cooled assembly? (rail ~4.6 C, dry contact, hydrate 3.9 mW)")
    for r in rows:
        print(f"  {r['config'][:78]:78s} frame/cover load {r['frame_cover_load_W']:.3f} W | capillary gain {r['capillary_gain_W_per_m']*1e3:7.1f} mW/m | fluid offset {r['fluid_offset_K']:6.2f} K")
    print("  => A (cold cover and frame) gives the lowest capillary heat gain and offset; a warm cover close to the capillary overwhelms the dry contact (C), and a warm frame (B)")
    print("     trades its edge loads for a frame-rail gas bridge of similar size. Recommendation: keep the cover on the cooled assembly (A) and isolate the warm lid/enclosure from it by gas gaps (no solid contact).")


def configs():
    cfgs = {
        "4x 5x5x5 PEEK, stainless screws": iso.Supports(fastener_material="stainless"),
        "4x 5x5x5 PEEK, PEEK screws": iso.Supports(fastener_material="peek"),
        "4x 5x5x12 PEEK, PEEK screws": iso.Supports(length=12e-3, fastener_material="peek"),
        "4x 8x8x5 PEEK, PEEK screws": iso.Supports(a=8e-3, b=8e-3, fastener_material="peek"),
        "8x 5x5x5 PEEK, PEEK screws": iso.Supports(n=8, n_fasteners=8, fastener_material="peek"),
    }
    rows = []
    for name, s in cfgs.items():
        g_sup = sum(v["G_W_per_K"] for k, v in iso.paths(s, DT).items() if k not in ("TOTAL",))
        load = cb.breakdown(278.15, 0.2, P, et.EnclosureAssumptions(), s)
        d5 = iso.deflection(5.0, iso.axial_stiffness(s)) * 1e6
        dl1 = iso.deflection(1.0, iso.lateral_stiffness(s)) * 1e6
        fd = iso.focus_drift_um(s, 0.5 * 20.0, 20.0)
        rows.append({"config": name, "support_conduction_W_at_17K": g_sup * DT, "total_load_W_rail_5C": load["TOTAL_W"], "axial_defl_5N_um": d5,
                     "lateral_defl_1N_um": dl1, "focus_drop_20K_um": fd, "focus_drop_in_DOF": fd / o.OBJ_DOF_UM})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "isolation_config_comparison.csv", index=False)
    print("\n== 3. Insulation configurations: heat load, mechanical deflection, thermal expansion, optical stability (DOF 0.65 um, manufacturer)")
    for _, r in df.iterrows():
        print(f"  {r['config']:34s} support {r.support_conduction_W_at_17K:.2f} W | total load {r.total_load_W_rail_5C:.2f} W | axial {r.axial_defl_5N_um:.2f} um/5 N | lateral {r.lateral_defl_1N_um:.2f} um/N | "
              f"focus drop {r.focus_drop_20K_um:.1f} um = {r.focus_drop_in_DOF:.1f} x DOF")
    print("  Lower conduction costs focus stability: every config drops the focus by several depths of field on a 20 K cool-down, so refocus after cool-down is mandatory;")
    print("  longer spacers cut conduction but add focus drift (about 0.05 um per mm of spacer length per K of mean spacer temperature); deflection under load is negligible for all.")
    print("  Lateral thermal expansion: Cu rail 60 mm x 20 K = 20 um along the groove (the capillary slides), 4 um across; against the 440 um field this is 5 % along the axis.")


def wd_and_stack():
    print("\n== 4. Objective working distance and stack clearance (stepped envelope from the Olympus drawing)")
    for m in o.WD_MODELS:
        pts = o.WD_MODELS[m]
        print(f"  {m:22s}: " + ", ".join(f"collar {c:.1f} mm -> {w:.2f} mm" for c, w in pts) + (f"; at 1.0 mm total glass {o.wd_model_mm(1.0, m):.2f} mm" if m != 'evident_china' else f"; at 1.0 mm {o.wd_model_mm(1.0, m):.2f} mm"))
    print(f"  Conservative clearance reference {o.OBJ_WD_CONSERVATIVE_MM} mm (cover top + WD): front plane +{P.z_front_lens:.2f} mm above the focus; alternative placement WD + glass = +{P.z_front_lens_alt:.2f} mm.")
    print(f"  Lid top +{P.z_lid_top:.2f} mm: margin {P.z_front_lens - P.z_lid_top:.2f} mm (placeholder requirement {P.obj_margin} mm; frame thinned 1.6 -> 1.4 mm to keep it).")
    print(f"  The objective is IR-corrected ({o.OBJ_WAVELENGTH_RANGE_NM[0]}-{o.OBJ_WAVELENGTH_RANGE_NM[1]} nm): visible bright-field and a 532 nm Raman laser are outside that range -> UNVERIFIED (laser unknown).")


def main():
    inventory()
    covers()
    configs()
    wd_and_stack()


if __name__ == "__main__":
    main()
