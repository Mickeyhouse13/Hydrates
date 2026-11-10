"""Phase 5a: thermal topology (cold vs hot side), hot-side heat path, TEC and PT100 electrical routing, lid/notch seal leak budget.
Run: PYTHONPATH=src python -m mh100.validation.phase5_report
No TEC module is selected: COP is swept. Sink coefficients, lead data and seal gaps are ASSUMED where flagged; the seals are NOT designed."""
import pathlib

import pandas as pd
import CoolProp.CoolProp as CP

from mh100.calculations import (cooling_budget as cb, isolation_supports as iso, enclosure_thermal as et, hot_side as hs, seal_leak as sl)
from mh100.cad.parameters import Params

OUT = pathlib.Path(__file__).resolve().parents[3] / "outputs" / "calculations"
OUT.mkdir(parents=True, exist_ok=True)
P = Params()
A = et.EnclosureAssumptions()


def topology():
    rows = []
    for tc_c in (5.0, -5.0):
        for topo in ("T1", "T2"):
            for fm in ("stainless", "peek"):
                r = cb.breakdown(tc_c + 273.15, 0.2, P, A, iso.Supports(fastener_material=fm), topology=topo)
                rows.append({"T_rail_C": tc_c, "topology": topo, "fasteners": fm, "cold_load_W": r["TOTAL_W"], "supports_in_cold_load_W": r["conduction_supports_W"],
                             "hot_side_support_leak_W": r["hot_side_support_leak_W"]})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "thermal_topology.csv", index=False)
    print("== 1. Thermal topology: where do the PEEK spacers sit?  rail(cold) -> TEC -> heat block(HOT) -> PEEK spacers -> base")
    print("  CORRECTION to Phase 4c: the spacers under the heat block link the HOT block to the base. They are not a cold-node load; counting them as one overstated the cold load.")
    for tc in (5.0, -5.0):
        d = df[df.T_rail_C == tc]
        t1 = d[d.topology == "T1"].iloc[0]
        t2s = d[(d.topology == "T2") & (d.fasteners == "stainless")].iloc[0]
        t2p = d[(d.topology == "T2") & (d.fasteners == "peek")].iloc[0]
        print(f"  rail {tc:+.0f} C: T1 (as built) cold load {t1.cold_load_W:.2f} W (spacers not included); hot-side loss into the base {df[(df.T_rail_C==tc)&(df.topology=='T1')&(df.fasteners=='stainless')].hot_side_support_leak_W.iloc[0]:.2f} W (stainless screws) / "
              f"{df[(df.T_rail_C==tc)&(df.topology=='T1')&(df.fasteners=='peek')].hot_side_support_leak_W.iloc[0]:.2f} W (PEEK screws) at +10 K hot-block excess")
        print(f"             T2 (rail carried from warm structure on PEEK, parallel to the TEC; the 17 K framing): cold load {t2p.cold_load_W:.2f} W (PEEK screws) / {t2s.cold_load_W:.2f} W (stainless)")
    print("  Which topology is intended must be decided: T1 isolates the hot block from the base (protects the microscope-mounted base from heat; the heat leaves through the strap),")
    print("  T2 isolates the cold rail from warm structure. A real design may need BOTH: spacers under the hot block AND PEEK locators for any cold part touching a warm frame.")


def hot_side():
    r = cb.breakdown(278.15, 0.2, P, A, iso.Supports(fastener_material="peek"), topology="T1")
    qc = r["TOTAL_W"]
    print(f"\n== 2. Hot-side heat path (no TEC selected; cold load {qc:.2f} W at a 5 C rail, T1, PEEK screws)")
    rows = []
    for cop in (0.3, 0.5, 1.0):
        p_el, qh = hs.tec_hot_side(qc, cop)
        for dth in (10.0, 20.0):
            rows.append({"COP": cop, "P_el_W": p_el, "Qh_W": qh, "hot_excess_K": dth, "R_sink_req_K_W": hs.sink_resistance_required(qh, dth),
                         "fin_area_natural_cm2": hs.fin_area_for(hs.sink_resistance_required(qh, dth), sum(hs.H_NAT) / 2) * 1e4,
                         "fin_area_forced_cm2": hs.fin_area_for(hs.sink_resistance_required(qh, dth), sum(hs.H_FORCED) / 2) * 1e4})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "hot_side_requirements.csv", index=False)
    for _, x in df.iterrows():
        print(f"  COP {x.COP}: P_el {x.P_el_W:.2f} W, Qh {x.Qh_W:.2f} W; for the hot block <= +{x.hot_excess_K:.0f} K: sink R <= {x.R_sink_req_K_W:.1f} K/W "
              f"(finned area {x.fin_area_natural_cm2:.0f} cm2 natural / {x.fin_area_forced_cm2:.0f} cm2 forced air)")
    strap = hs.strap_resistance((P.strap_end_y - P.heat_block[1] / 2) * 1e-3, P.strap_w * P.strap_t * 1e-6)
    print(f"  CAD strap ({P.strap_w:.0f} x {P.strap_t:.1f} mm Cu, {P.strap_end_y - P.heat_block[1]/2:.1f} mm): {strap:.2f} K/W before contact resistances (unknown), against the sink requirement above.")
    print("  A natural-convection sink is large for 2-6 W; forced air or a liquid cold plate (outside the enclosure) is the realistic route. The sink must be OUTSIDE the sealed enclosure (strap penetration seal not designed).")
    leak_p = df  # silence linters
    base_dT = hs.base_temperature_rise(cb.breakdown(278.15, 0.2, P, A, iso.Supports(fastener_material='stainless'))['hot_side_support_leak_W'])
    print(f"  Heat leaking from the hot block into the base through stainless-screw spacers would warm the base by ~{base_dT:.1f} K (base natural convection ASSUMED): a stage-drift source for the independently mounted microscope; PEEK screws cut it by 2.5x.")


def electrical():
    print("\n== 3. TEC and PT100 electrical routing (TEC current UNKNOWN: swept)")
    rows = []
    for i in (1.0, 2.0, 3.0, 5.0):
        for awg, d in hs.AWG_MM.items():
            if awg in (20, 22, 24, 26, 28):
                rows.append({"I_A": i, "AWG": awg, "d_mm": d, "joule_per_lead_W": hs.lead_joule_w(i, d, 0.15), "dV_2leads_mV": 1e3 * hs.lead_voltage_drop_v(i, d, 0.15),
                             "cold_end_heat_if_cold_attached_W": hs.cold_end_lead_heat_w(i, d, 0.15, 17.0)})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "tec_lead_sweep.csv", index=False)
    for i in (1.0, 3.0, 5.0):
        d22 = df[(df.I_A == i) & (df.AWG == 22)].iloc[0]
        d26 = df[(df.I_A == i) & (df.AWG == 26)].iloc[0]
        a_opt = hs.optimal_cold_lead_area_m2(i, 0.15, 17.0)
        print(f"  I = {i:.0f} A, 150 mm Cu leads: AWG22 Joule {d22.joule_per_lead_W*1e3:.0f} mW/lead, drop {d22.dV_2leads_mV:.0f} mV; AWG26 {d26.joule_per_lead_W*1e3:.0f} mW/lead, drop {d26.dV_2leads_mV:.0f} mV; "
              f"if a lead attached COLD the optimum would be {2*(a_opt/3.14159)**0.5*1e3:.2f} mm diameter")
    print("  TEC leads attach to the HOT side: their Joule heat adds to the hot node (a few % of Qh) and they are NOT a cold-node conduction path. The 0.043 W 'TEC leads' item in Phase 4d was mislabelled as cold-stack conduction.")
    g_cu = hs.K_CU * 12 * 3.1416 / 4 * (0.127e-3) ** 2 / 0.1
    g_mn = hs.K_MANGANIN * 12 * 3.1416 / 4 * (0.127e-3) ** 2 / 0.1
    print(f"  PT100 leads (3 sensors x 4, AWG36, 100 mm) attach COLD: Cu {g_cu*1e3:.2f} mW/K = {g_cu*17*1e3:.1f} mW at 17 K; manganin {g_mn*1e3:.3f} mW/K = {g_mn*17*1e3:.2f} mW: use manganin (4-wire measurement makes lead resistance irrelevant).")
    print("  CAD: strap + sink envelope, two TEC leads and terminal (hot side, +Y), three PT100 cables and terminal (-Y); wall penetrations: strap notch, TEC slot, 3 PT100 holes; none sealed.")


def seals():
    print("\n== 4. Lid and penetration seals: humidity-ingress budget (purge keeps a small overpressure; ingress is by DIFFUSION against the purge outflow)")
    rows = []
    for purge in (0.05, 0.2):
        for dew_c in (-10.0, -20.0, -40.0):
            w = CP.HAPropsSI("W", "T", 295.15, "P", sl.P_ATM, "D", dew_c + 273.15)
            mdot = purge * 1e-3 / 60 * 1.2504
            rows.append({"purge_slpm": purge, "dew_target_C": dew_c, "w_kg_kg": w, "ingress_budget_kg_s": w * mdot})
    df = pd.DataFrame(rows)
    df.to_csv(OUT / "seal_ingress_budget.csv", index=False)
    b = df[(df.purge_slpm == 0.2) & (df.dew_target_C == -20.0)].ingress_budget_kg_s.iloc[0]
    print(f"  Budget for a -20 C enclosure dew point at 0.2 sL/min purge: {b:.1e} kg/s of water vapour in total (at 0.05 sL/min: {df[(df.purge_slpm==0.05)&(df.dew_target_C==-20.0)].ingress_budget_kg_s.iloc[0]:.1e}).")
    per = sl.perimeter_m(P)
    lid_gap = lambda g: sl.diffusion_ingress_kg_s(g, per, 1.2e-3)
    for g in (10e-6, 35e-6, 100e-6):
        print(f"  Lid-shell perimeter {per*1e3:.0f} mm, 1.2 mm seal width, uniform gap {g*1e6:.0f} um: ingress {lid_gap(g):.1e} kg/s ({lid_gap(g)/b*100:.0f} % of the budget); "
              f"pressure-driven outflow at 50 Pa {sl.slit_flow_slpm(g, per, 1.2e-3, 50.0):.2e} sL/min")
    h_max = b * 1.2e-3 / (sl.D_H2O_AIR * per * sl.vapour_density_kg_m3())
    print(f"  Gap that alone uses the whole budget: {h_max*1e6:.0f} um over the full perimeter -> lid flatness/compression must hold well below ~35 um, and the other penetrations share the same budget.")
    bore = P.finished_od_max * 1e-3 + 0.1e-3
    a_ann = 3.14159 / 4 * (bore**2 - (P.finished_od * 1e-3) ** 2)
    ing_ann = 2 * sl.D_H2O_AIR * a_ann * sl.vapour_density_kg_m3() / (P.enclosure_wall * 1e-3)
    print(f"  Plugged notch (annulus around the capillary, bore {bore*1e3:.3f} mm vs OD {P.finished_od:.3f} mm, {P.enclosure_wall:.0f} mm long): diffusion {ing_ann:.1e} kg/s for both = {ing_ann/b*100:.1f} % of the -20 C budget (dew point {sl.dew_point_from_ingress(0.2, ing_ann)-273.15:.0f} C): not a humidity problem by itself.")
    notch_w, notch_h = 4.0e-3, (P.z_lid_bottom + 2.0) * 1e-3
    a_open = 2 * notch_w * notch_h
    q = 0.2e-3 / 60 * 1.2504 / 1.2
    dp_open = 1.2 / 2 * (q / (0.6 * a_open)) ** 2
    print(f"  UNPLUGGED notches are two {notch_w*1e3:.0f} x {notch_h*1e3:.1f} mm through-ducts ({a_open*1e6:.0f} mm2 total): the whole 0.2 sL/min purge leaves through them at only {dp_open:.3f} Pa of enclosure overpressure (orifice flow) - effectively none;")
    print("     any room draft or pressure swing then pushes humid air in. The split plugs are REQUIRED to hold an overpressure (the vent/purge-out port should set it), not because of the annulus gap.")
    print("  Pressure-driven leak through the plug annulus is tiny; the real requirement is that the plug closes the 4 mm duct (a compliant plug with a groove, not interference on the soft coating).")
    print("  Penetrations to seal (none designed): lid perimeter, lid window glass, 2 capillary notches, strap notch, TEC slot, 3 PT100 holes (or one multi-pin connector), humidity probe port; purge inlet/outlet are the intended gas ports.")


def provisions():
    print("\n== 5. Cartridge and mounting provisions (no camera or instrument interface specified)")
    print("  Cartridge = capillary + two fitting blocks; verified removable by a vertical lift after parking the objective and removing lid, frame and cover (cad/replacement.py).")
    print("  Open: cartridge carrier, alignment/datum features, union release, seal on the capillary coating.")
    print(f"  Microscope interface: base stage-mount holes (4 x M3 clearance placeholders); keep-out envelopes for the 10x (placeholder) and 50x (drawing) objectives and their cones; stage-plate not designed;")
    print("  the microscope stays independently mounted and never rests on the cooled stack; illumination, camera port and Raman fibre/laser access are UNKNOWN and left open.")


def main():
    topology()
    hot_side()
    electrical()
    seals()
    provisions()


if __name__ == "__main__":
    main()
