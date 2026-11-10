"""Primary 10x MPlanN (published historical Raman objective, Chen 2017) versus the existing 50x LCPLN50XIR: geometry, focus, glass, field, laser.
Run: PYTHONPATH=src python -m mh100.validation.objectives_report
The 10x envelope is a PLACEHOLDER (no drawing), its OFN is UNKNOWN (FOV is shown per mm of OFN), and the laser wavelength is published evidence only."""
import math
import pathlib

import pandas as pd

from mh100.calculations import optics as o, raman_power as rp, isolation_supports as iso, enclosure_thermal as et
from mh100.cad import assembly as A
from mh100.cad.parameters import Params

OUT = pathlib.Path(__file__).resolve().parents[3] / "outputs" / "calculations"
OUT.mkdir(parents=True, exist_ok=True)
LAM = 532.0   # published historical wavelength (NOT confirmed for the installed laser)


def compare():
    rows = []
    for name in ("10x", "50x"):
        p = Params.for_objective(name)
        parts = A.build_parts(p)
        clr = A.clearance_summary(p, parts)
        na = p.obj_na
        glass = p.total_glass_in_path
        sa = o.plate_spherical_aberration_waves(glass, 1.46, na, LAM)
        sa_wall = o.plate_spherical_aberration_waves(glass + 0.18, 1.46, na, LAM)
        dof = o.dof_wave_um(LAM, na)
        drift = iso.focus_drift_um(iso.Supports(), 10.0, 20.0)
        rows.append({
            "objective": name, "NA": na, "WD_mm": p.obj_wd_min, "front_plane_mm": round(p.z_front_lens, 2), "lid_top_mm": round(p.z_lid_top, 2),
            "margin_to_front_plane_mm": round(clr["margin_to_front_plane"], 2), "spare_stack_mm": round(clr["margin_to_front_plane"] - p.obj_margin, 2),
            "interference": len(A.interference(parts)), "cone_hits": len(A.cone_vignetting(p, parts)), "barrel_hits": len(A.barrel_collisions(p, parts)),
            "scan_limit_through_30mm_frame_mm": round(p.scan_limit_frame, 2), "frame_opening_for_30mm_scan_mm": round(Params.for_objective(name, visible_length=30.0).window_length_for_visible, 2),
            "rayleigh_um_532": round(rp.spot_radius_um(LAM, na), 3), "DOF_wave_um_532": round(dof, 2), "focus_drop_20K_um": round(drift, 2), "focus_drop_in_DOF": round(drift / dof, 2),
            "glass_in_path_mm": glass, "SA_waves_glass_532": round(sa, 3), "SA_waves_glass_plus_wall": round(sa_wall, 3),
            "Strehl_glass_uncorrected_refocused": round(o.strehl_from_sa(sa), 3), "paraxial_focus_shift_mm": round(o.paraxial_focus_shift_mm(glass, 1.46), 3),
            "collection_vs_10x": round(rp.collection_ratio(na, 0.25), 2), "envelope": o.OBJECTIVE_PROFILE_STATUS[name]})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "objective_comparison_10x_vs_50x.csv", index=False)
    print("== 1. 10x MPlanN (primary, published) vs 50x LCPLN50XIR (secondary, existing) on the same cooled stack")
    for r in rows:
        print(f"  {r['objective']}: NA {r['NA']}, WD {r['WD_mm']} mm -> front plane +{r['front_plane_mm']} mm, lid +{r['lid_top_mm']} mm, margin {r['margin_to_front_plane_mm']} mm (spare {r['spare_stack_mm']} mm); "
              f"interference {r['interference']}, cone hits {r['cone_hits']}, envelope hits {r['barrel_hits']}   [{r['envelope']}]")
        print(f"      observation: vignetting-free scan through the 30 mm frame {r['scan_limit_through_30mm_frame_mm']} mm (frame opening for a full 30 mm scan {r['frame_opening_for_30mm_scan_mm']} mm)")
        print(f"      focus: Rayleigh {r['rayleigh_um_532']} um, DOF {r['DOF_wave_um_532']} um (532 nm); cool-down focus drop {r['focus_drop_20K_um']} um = {r['focus_drop_in_DOF']} x DOF")
        print(f"      glass in path {r['glass_in_path_mm']} mm: primary SA {r['SA_waves_glass_532']} waves ({r['SA_waves_glass_plus_wall']} with the capillary wall), Strehl {r['Strehl_glass_uncorrected_refocused']} if uncorrected; "
              f"paraxial focus shift {r['paraxial_focus_shift_mm']} mm")
    print("  10x: WD 10.6 mm leaves ~7 mm of spare stack height, the 3.9 um focus drop is within its DOF (no mandatory refocus), 1 mm of glass costs ~0.3 wave of SA (Chen used a 1 mm Pyrex lid with this objective).")
    print("  50x: only 0.06 mm spare, a focus drop of 3.1 x the wave DOF (6 x the manufacturer's 0.65 um), and ~15 waves of uncorrected SA at 1 mm glass: it REQUIRES the correction collar (0-1.2 mm) and is corrected for 700-1300 nm only; a 532 nm pathway is UNVERIFIED.")
    print("  FOV per objective = OFN/M: 50x = 0.44 mm (OFN 22 confirmed); 10x = 0.1 mm per mm of OFN (2.2 mm only IF OFN = 22; MPlanN OFN is UNKNOWN here) -> tiles for 30 mm: 68 vs 13.6 (if OFN 22).")


def stack_freedom():
    p10 = Params.for_objective("10x")
    spare = p10.z_front_lens - p10.obj_margin - p10.z_lid_top
    print(f"\n== 2. What the 10x primary allows (placeholder 10x envelope; margin {p10.obj_margin} mm kept): spare stack height {spare:.1f} mm above the current lid")
    print("  Possible, if the 10x is the primary objective: a larger frame-lid gap or 5 mm spacers under the optical frame, insulation on the frame top, a thicker lid with a seal;")
    print("  but the 50x then needs a lower profile: option = a swappable low-profile window insert (50x) in the lid. Both modes must be checked; no design change was made.")
    for gap in (0.5, 1.0, 2.0, 5.0):
        p = Params(enclosure_lid_gap=gap)
        a = et.EnclosureAssumptions()
        r = et.cold_load(278.15, 0.2, p, a)
        print(f"  frame-lid gap {gap:.1f} mm: frame-top conduction {r['Q_frame_top_W']:.3f} W (lid top +{p.z_lid_top:.2f} mm; fits 10x: {p.z_lid_top < p10.z_front_lens - 1.0}; fits 50x: {p.z_lid_top < Params().z_front_lens - 1.0})")


def laser():
    print("\n== 3. Laser power: reported SOURCE power vs SAMPLE power (532 nm and 48 mW are published historical values)")
    p_src = 48.0
    p, why = rp.sample_power_mw(p_src)
    print(f"  sample power with unknown attenuation: {p} ({why})")
    print(f"  hard upper bound from the windows alone (4 uncoated glass surfaces, T={rp.window_transmission():.3f}): {rp.upper_bound_sample_power_mw(p_src):.1f} mW; the real value is lower by unknown filter/objective/other losses and MUST be measured at the sample plane")
    rows = []
    for obj, na in (("10x", 0.25), ("50x", 0.65)):
        a = rp.spot_radius_um(LAM, na)
        for ps in (0.1, 1.0, 5.0, 10.0, 41.6):
            for f in (1e-4, 1e-3, 1e-2):
                rows.append({"objective": obj, "spot_radius_um": a, "P_sample_mW": ps, "absorbed_fraction_ASSUMED": f, "irradiance_W_cm2": rp.irradiance_w_cm2(ps, a), "dT_K_order_of_magnitude": rp.heating_rise_k(ps, f, a)})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "raman_heating_sweep.csv", index=False)
    for obj in ("10x", "50x"):
        d = df[(df.objective == obj) & (df.absorbed_fraction_ASSUMED == 1e-3)]
        print(f"  {obj} (spot radius {d.spot_radius_um.iloc[0]:.2f} um, absorbed fraction 1e-3 ASSUMED): " + "; ".join(f"{r.P_sample_mW:g} mW -> {r.irradiance_W_cm2:.1e} W/cm2, dT {r.dT_K_order_of_magnitude:.2f} K" for _, r in d.iterrows()))
    print("  At the same sample power the 50x irradiance is ~6.8x higher (smaller spot) while it collects ~6.8x more signal per photon; with 1-2 K subcooling a laser rise of a kelvin matters.")
    print("  The absorbed fraction is UNKNOWN: measure the sample-plane power and test for hydrate dissociation versus power before relying on any spectrum.")


def main():
    compare()
    stack_freedom()
    laser()


if __name__ == "__main__":
    main()
