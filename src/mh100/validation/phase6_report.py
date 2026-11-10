"""Phase 6: T1 vs T2 comparison, cold/hot-side budgets, TEC candidate matrix, transmitted-illumination options, moisture-balance requirements.

Run:  PYTHONPATH=src python -m mh100.validation.phase6_report      (needs the CAD environment for part counts)
Every ASSUMED input is named in the module that uses it. Nothing here selects a TEC, wiring, connector or coolant hardware.
"""
from __future__ import annotations

import csv
import math
import pathlib

from mh100.calculations import (cartridge_paths as cp, cooling_budget as cb, illumination as il, isolation_supports as iso, moisture_balance as mb,
                                tec_model as tm, seal_leak as sl)
from mh100.cad.parameters import Params

OUT = pathlib.Path(__file__).resolve().parents[3] / "outputs" / "calculations"
P = Params.for_objective("10x")
T_AMB = 295.15
MARGIN = 1.5          # design margin on the cold-side budget (ASSUMED; uncertainty in h, emissivity, insulation k, contacts)


def _write(name, rows):
    OUT.mkdir(parents=True, exist_ok=True)
    keys = list(dict.fromkeys(k for r in rows for k in r))
    with open(OUT / name, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=keys)
        w.writeheader()
        w.writerows(rows)


def cold_budget(t_rail_k):
    b1 = cb.breakdown(t_rail_k, 0.2, P, topology="T1")
    dT = T_AMB - t_rail_k
    car = cp.carrier_paths(P, dT)
    t1 = b1["TOTAL_W"]
    return b1, car, t1, t1 + car["TOTAL_W"]


def comparison():
    rows = []
    for t_c in (2.0, 5.0):
        tk = t_c + 273.15
        b1, car, t1, t2 = cold_budget(tk)
        rows.append({"criterion": f"cold-side load at rail {t_c:.0f} C [W]", "T1": round(t1, 4), "T2": round(t2, 4),
                     "note": f"T2 = T1 + cartridge carriers {car['TOTAL_W']:.3f} W (adjusters {car['adjusters_W']*1e3:.1f} mW + air gap {car['gas_gap_W']*1e3:.1f} mW + exposed faces {car['exposed_W']*1e3:.1f} mW, isothermal upper bound)"})
    b1, car, t1, t2 = cold_budget(278.15)
    rows.append({"criterion": "cold-side load increase T2 vs T1 [%]", "T1": 0.0, "T2": round(100 * (t2 - t1) / t1, 1), "note": "range: exposed-face term is an upper bound; lower bound drops it"})
    rows.append({"criterion": "stainless adjusters instead of PEEK [W added to T2]", "T1": "", "T2": round(cp.stainless_adjuster_penalty(P), 3), "note": "why the adjuster screws are PEEK (ceramic ball ASSUMED)"})
    # hot side leak to the base (liquid-cooled hot plate sits ~2-4 K above ambient)
    for exc in (2.0, 4.0):
        lk = cb.breakdown(278.15, 0.2, P, topology="T1", t_hot_excess=exc)["hot_side_support_leak_W"]
        rows.append({"criterion": f"hot-plate to base leak, hot plate {exc:.0f} K above base [W]", "T1": round(lk, 4), "T2": 0.0,
                     "note": "T1 spacers/gas under the hot plate; T2 springs are warm-to-warm and the cold plate floats (no cold-node path)"})
    # uniformity
    g_area = tm.CANDIDATES[0].k_w_per_k / (0.03 * 0.03)
    for topo in ("T1", "T2"):
        qe = cp.end_loads(P, include_carriers=(topo == "T2"))
        rows.append({"criterion": f"rail end temperature rise ({topo}) [K]", "T1": round(cp.rail_end_rise_k(cp.end_loads(P, include_carriers=False), g_area), 4) if topo == "T1" else "",
                     "T2": round(cp.rail_end_rise_k(qe, g_area), 4) if topo == "T2" else "",
                     "note": f"end load {qe*1e3:.1f} mW per end; rail as a fin on the passive TEC conductance K/A = {g_area:.0f} W/m2K (CP040 K)"})
    # focus drift and alignment
    f1, f2 = cp.focus_drop_um(P, "T1", dT_hot_above_base=2.0), cp.focus_drop_um(P, "T2")
    d10, d50 = iso.depth_of_focus_um(532, 0.25), iso.depth_of_focus_um(532, 0.65)
    rows.append({"criterion": "capillary drop on cooling 17 K [um]", "T1": round(f1, 2), "T2": round(f2, 2),
                 "note": f"wave DOF at 532 nm: 10x {d10:.1f} um, 50x {d50:.2f} um (manufacturer 50x DOF 0.65 um): T2 drop = {f2/d10:.2f} DOF at 10x, {f2/d50:.1f} DOF at 50x; refocus after cool-down in both, mandatory for 50x"})
    rows.append({"criterion": "rail height set-up repeatability, RSS [um]", "T1": round(cp.chain_rss_um(cp.T1_CHAIN_UM), 1), "T2": round(cp.chain_rss_um(cp.T2_CHAIN_UM), 1),
                 "note": "ASSUMED tolerance chains (TEC thickness/interface in T1; ball-seat + thread backlash in T2); replace with datasheet/measured values"})
    adj = P.cart_ball_r
    k_axial = iso.E_PEEK * math.pi / 4 * (P.cart_adjuster_d * 1e-3) ** 2 / 15.0e-3
    rows.append({"criterion": "carrier axial stiffness / compression under 0.5 N [N/um | um]", "T1": "TEC stack stiffness UNKNOWN (module datasheet)", "T2": f"{3*k_axial*1e-6:.2f} | {0.5/(3*k_axial)*1e6:.2f}",
                 "note": "three PEEK screws in parallel; creep not included (PEEK under sustained load: verify)"})
    # complexity from the CAD
    from mh100.cad import assembly as A
    names = {}
    for topo in ("T1", "T2"):
        parts = A.build_parts(Params.for_objective("10x", thermal_topology=topo))
        names[topo] = [x for x in parts if x.role in ("thermal", "structure") and not x.name.startswith(("capillary_", "end_bracket", "fitting"))]
    rows.append({"criterion": "thermal+structural part count in the cooled stack (CAD)", "T1": len(names["T1"]), "T2": len(names["T2"]),
                 "note": "T2 adds carriers, adjusters, springs, three seats; removes spacers/fasteners/strap/sink; counts are model parts, not fasteners or hose"})
    rows.append({"criterion": "assembly steps (qualitative)", "T1": "rail clamped onto the TEC stack; sensors and rail removed together with the stack", "T2": "cartridge lifts out on three adjusters; TEC and cold plate stay; needs spring preload and thermal-interface re-seat each time",
                 "note": "qualitative; no assembly time estimate"})
    _write("t1_vs_t2_comparison.csv", rows)
    return rows


def hot_side_and_tec():
    tr_k = 2.0 + 273.15
    b1, car, t1, t2 = cold_budget(tr_k)
    q_design = MARGIN * t2
    rows, tec_rows = [], []
    for m in tm.CANDIDATES:
        for n in (1, 2):
            for t_cool_c in (15.0, 20.0, 25.0):
                r = tm.operating_point(m, n, q_design, tr_k, t_cool_c + 273.15)
                row = {"module": m.name, "status": m.status, "n_modules": n, "coolant_C": t_cool_c, "design_Qc_W": round(q_design, 3), "rail_C": tr_k - 273.15}
                if r["feasible"]:
                    row.update({"I_A": round(r["I_A"], 3), "I_over_Imax": round(r["I_over_Imax"], 3), "V_total_V": round(r["V_total_V"], 2), "P_el_W": round(r["P_el_W"], 3),
                                "COP": round(r["COP"], 3), "Qh_W": round(r["Qh_W"], 3), "dT_module_K": round(r["dT_K"], 2), "capacity_at_Imax_over_load": round(r["capacity_ratio"], 1),
                                "model_Qmax_error_pct": round(100 * m.rating_check()[1], 1), "footprint_mm": f"{m.size_mm[0]}x{m.size_mm[1]}x{m.size_mm[2]}",
                                "sealed": m.sealed, "source": m.source})
                else:
                    row.update({"I_A": "infeasible"})
                tec_rows.append(row)
    for f in (1.0, 0.5, 0.25, 0.125, 0.0625):                     # how module size should be chosen (hypothetical scaling of the CP040 family)
        m = tm.area_scaled(tm.CANDIDATES[0], f)
        r = tm.operating_point(m, 1, q_design, tr_k, 293.15)
        row = {"module": m.name, "status": m.status, "n_modules": 1, "coolant_C": 20.0, "design_Qc_W": round(q_design, 3), "rail_C": tr_k - 273.15,
               "footprint_mm": f"{m.size_mm[0]}x{m.size_mm[1]}x{m.size_mm[2]}"}
        if r["feasible"]:
            row.update({"I_A": round(r["I_A"], 3), "I_over_Imax": round(r["I_over_Imax"], 3), "V_total_V": round(r["V_total_V"], 2), "P_el_W": round(r["P_el_W"], 3),
                        "COP": round(r["COP"], 3), "Qh_W": round(r["Qh_W"], 3), "dT_module_K": round(r["dT_K"], 2), "capacity_at_Imax_over_load": round(r["capacity_ratio"], 1)})
        else:
            row["I_A"] = "infeasible"
        tec_rows.append(row)
    _write("tec_selection_matrix.csv", tec_rows)
    # hot-side budget for the reference operating point (CP040, n=2, coolant 20 C)
    ref = tm.operating_point(tm.CANDIDATES[0], 2, q_design, tr_k, 293.15)
    qh = ref["Qh_W"]
    cp_w = 4180.0
    for ml_min in (10, 25, 50, 100):
        mdot = ml_min * 1e-6 / 60 * 998
        rows.append({"item": f"coolant flow {ml_min} mL/min", "value": f"coolant rise {qh/(mdot*cp_w):.2f} K for Qh {qh:.2f} W", "note": "water; pump/chiller not selected"})
    rows += [
        {"item": "design cold-side load (budget x margin) [W]", "value": round(q_design, 3), "note": f"budget {t2:.3f} W (T2, rail 2 C) x {MARGIN}"},
        {"item": "reference TEC operating point (UNSELECTED, CP040-3032 x2, coolant 20 C)", "value": f"I {ref['I_A']:.2f} A, V {ref['V_total_V']:.1f} V, P {ref['P_el_W']:.2f} W, Qh {qh:.2f} W, hot face {ref['Th_K']-273.15:.1f} C",
         "note": "series array; rated-parameter model, curves not extracted"},
        {"item": "hot-face to coolant resistance assumed [K/W]", "value": 0.35, "note": "interface 0.10 + plate-to-coolant 0.25 (ASSUMED); required plate performance = hot-face rise target / Qh"},
        {"item": "maximum hot-face rise allowed for Th <= 25 C with 20 C coolant [K]", "value": 5.0, "note": f"=> total R <= {5.0/qh:.2f} K/W at Qh {qh:.2f} W"},
    ]
    _write("cold_hot_side_budget.csv", rows)
    return tec_rows, rows


def illumination_table():
    rows = []
    for obj, na in (("10x primary", 0.25), ("50x provisional", 0.65), ("stopped-down condenser", 0.10)):
        opt, need = il.options(P, na_condenser=na)
        for r in opt:
            rows.append({"condenser_for": obj, "NA_condenser": na, **{k: (round(v, 3) if isinstance(v, float) else v) for k, v in r.items()},
                         "needed_rail_underside_mm": round(need["rail"], 2), "needed_TEC_underside_mm": round(need["tec"], 2), "needed_hot_plate_underside_mm": round(need["hot_side_plate"], 2),
                         "needed_base_underside_mm": round(need["base"], 2)})
        eff = il.split_tec_effects(P, need["tec"])
        rows.append({"condenser_for": obj, "NA_condenser": na, "option": "split-TEC side effects", "fluid_offset_K": "", "note": f"air bridging the gap adds {eff['gap_gas_W']*1e3:.1f} mW; TEC active area lost {100*eff['tec_area_lost_fraction']:.0f} % of the 30 mm module width"})
    _write("illumination_options.csv", rows)
    return rows


def moisture_table():
    per = sl.perimeter_m(P)
    rows = []
    for td in (-5, -10, -20, -40):
        for q in (0.05, 0.1, 0.2, 0.5):
            g_op = mb.max_gap_um(td, q, per)
            g_df = mb.max_gap_um(td, q, per, mode="diffusion_only")
            rows.append({"target_dew_point_C": td, "purge_slpm": q, "max_uniform_lid_gap_um_with_outflow_through_gap": round(g_op, 1) if g_op else "none", "max_gap_um_diffusion_only_bound": round(g_df, 1) if g_df else "none",
                         "assumptions": f"22 C, 50 % RH room, purge gas 5 ppmv H2O, path 2 mm, perimeter {per:.3f} m, dp cap 200 Pa; D = {mb.D_H2O:.1e} m2/s"})
    for rh in (0.3, 0.5, 0.8):
        g = mb.max_gap_um(-20, 0.2, per, rh_amb=rh)
        gd = mb.max_gap_um(-20, 0.2, per, mode="diffusion_only", rh_amb=rh)
        rows.append({"target_dew_point_C": -20, "purge_slpm": 0.2, "max_uniform_lid_gap_um_with_outflow_through_gap": round(g, 1) if g else "none", "max_gap_um_diffusion_only_bound": round(gd, 1) if gd else "none", "assumptions": f"room RH {rh:.0%}"})
    for ppmv in (5, 100, 1000):
        g = mb.max_gap_um(-20, 0.2, per, purge_ppmv=ppmv)
        rows.append({"target_dew_point_C": -20, "purge_slpm": 0.2, "max_uniform_lid_gap_um_with_outflow_through_gap": round(g, 1) if g else "none (purge gas too wet)", "assumptions": f"purge gas {ppmv} ppmv H2O"})
    # unplugged notches and Pe criterion
    st = mb.lid_state(100e-6, 0.2, per, other_open_area_m2=31e-6)
    rows.append({"item": "100 um lid gap + 31 mm2 unplugged notches, 0.2 sL/min", "dew_point_C": round(st["dew_point_C"], 1), "dp_Pa": round(st["dp_Pa"], 4), "Pe_lid": round(st["Pe_lid"], 4),
                 "note": "outflow goes through the big opening, leaving the lid gap diffusion-only"})
    st = mb.lid_state(100e-6, 0.2, per)
    rows.append({"item": "100 um lid gap, no other path, 0.2 sL/min", "dew_point_C": round(st["dew_point_C"], 1), "dp_Pa": round(st["dp_Pa"], 3), "Pe_lid": round(st["Pe_lid"], 2), "note": "all purge exits through the gap: overpressure suppresses diffusion"})
    for h in (30e-6, 100e-6, 300e-6):
        rows.append({"item": f"overpressure for Pe=5 at gap {h*1e6:.0f} um [Pa]", "value": round(mb.dp_for_pe(h, 5.0), 3), "note": "Pe = h^2 dp / (12 mu D), independent of path length"})
    vol = (P.base[0] - 2 * P.enclosure_inset - 2 * P.enclosure_wall) * (P.base[1] - 2 * P.enclosure_inset - 2 * P.enclosure_wall) * (P.z_lid_bottom - P.z_base_top) * 1e-9
    c0, c1 = mb.vapour_conc_kg_m3(T_AMB, 0.5), mb.conc_at_dew_point(-20.0)
    rows.append({"item": "purge-down time, room air to -20 C dew point, 0.2 sL/min [s]", "value": round(mb.purge_down_time_s(vol, 0.2, c0, c1), 0),
                 "note": f"enclosure free volume ~{vol*1e6:.0f} cm3 (empty box, parts not subtracted); tau = V/Q = {vol/(0.2e-3/60*295.15/273.15):.0f} s; wall desorption NOT included"})
    _write("moisture_requirements.csv", rows)
    return rows


def main():
    for fn in (comparison, hot_side_and_tec, illumination_table, moisture_table):
        fn()
    print("written to", OUT)


if __name__ == "__main__":
    main()
