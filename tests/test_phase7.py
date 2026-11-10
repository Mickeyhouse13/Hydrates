import csv
import hashlib
import json
import math
import pathlib

import numpy as np
import pytest

from mh100 import equipment as eq_reg
from mh100.cad.parameters import Params
from mh100.calculations import (equilibrium as eq, fluid_temperature as ft, moisture_balance as mb, rail_profile as rpf, raman_wavelengths as rw,
                                seal_leak as sl, subcooling_budget as sb, tec_model as tm)
from mh100.imaging.interfaces import InstrumentationConfig

ROOT = pathlib.Path(__file__).resolve().parents[1]
P = Params.for_objective("10x")


# ---------- fluid-rail offset: equations, units, independent checks ----------
def test_phase4_offset_is_reproduced_and_traced():
    ph = ft.offset_phase4(P)
    assert ph["offset_K"] == pytest.approx(2.186, abs=0.01)
    assert ph["R_contact"] / ph["R_total"] == pytest.approx(0.889, abs=0.01)          # the assumed 50 um film is 89 % of the resistance
    geo = ft.geometry(P)
    q = ph["q_amb_W_m"] + ph["q_hyd_W_m"]
    assert q * ph["R_total"] == pytest.approx(ph["offset_K"])                          # dT = q' R'  [W/m * K.m/W = K]
    assert ph["q_amb_W_m"] == pytest.approx(10.0 * math.pi * geo["r_f"] * (295.15 - 277.7))


def test_bore_resistance_formula():
    assert ft.r_water(ft.geometry(P)) == pytest.approx(1 / (math.pi * 4.36 * 0.6))


def test_wedge_integral_matches_an_independent_quadrature():
    from scipy.integrate import quad
    geo = ft.geometry(P)
    r, d0, k, a_w, hcut = geo["r_f"], 2e-6, ft.K_N2, ft.a_wall(geo), 200e-6
    th_c = math.acos(1 - (hcut - d0) / r)
    ref = 2 * quad(lambda t: 1.0 / (a_w + (r * (1 - math.cos(t)) + d0) / (k * r)), 0, th_c)[0]
    assert ft.g_wedge(geo, d0, groove_half_width_m=1.0) == pytest.approx(ref, rel=2e-3)      # far walls: plane only


def test_wedge_offset_is_much_smaller_than_the_uniform_film_and_monotonic_in_gap():
    off = [ft.offset_wedge(P, d)["offset_K"] for d in (0.3e-6, 2e-6, 10e-6, 55e-6)]
    assert off == sorted(off) and off[1] < ft.offset_phase4(P)["offset_K"] / 4
    assert 0.9 < off[3] < 1.2                                                          # a floating capillary (55 um) is the bound, about 1 K
    assert ft.offset_wedge(P, 2e-6, xs_m=0.055e-3)["offset_K"] < ft.offset_wedge(P, 2e-6)["offset_K"]    # seating against a wall helps


def test_offset_trends_with_ambient_gain_cooling_temperature_and_pressure_independence():
    a = [ft.offset_wedge(P, 2e-6, h_amb=h)["offset_K"] for h in (5.0, 10.0, 30.0)]
    assert a[0] < a[1] < a[2]
    assert ft.offset_wedge(P, 2e-6, t_fluid_k=273.15)["offset_K"] > ft.offset_wedge(P, 2e-6, t_fluid_k=288.15)["offset_K"]
    assert ft.offset_wedge(P, 2e-6) == ft.offset_wedge(P, 2e-6)                          # no hidden state; pressure is not an input at all


def test_monte_carlo_distribution_is_reproducible_and_bounded():
    d1, d2 = ft.offset_distribution(P, 300, seed=3), ft.offset_distribution(P, 300, seed=3)
    assert np.array_equal(d1, d2)
    assert 0.25 < d1.mean() < 0.45 and 0.04 < d1.std() < 0.12 and d1.max() < 1.0


def test_thermal_entrance_scales_with_flow_and_sapphire_costs_little():
    assert ft.thermal_length_m(40, 2.0) == pytest.approx(2 * ft.thermal_length_m(20, 2.0))
    x = np.array([0.0, 0.02, 0.2])
    e = ft.fluid_minus_rail_along(x, 20, 2.0, 0.36, 17.0)
    assert e[0] == pytest.approx(17.0) and e[-1] == pytest.approx(0.36, abs=1e-6) and e[0] > e[1] > e[2]
    s = ft.offset_sapphire(P)
    assert abs(s["offset_K"] - ft.offset_wedge(P, 2e-6)["offset_K"]) < 0.05
    assert s["R_sapphire"] < 0.05 and s["R_joint"] < 0.2


def test_rail_setpoint_inverts_the_offset():
    tf = 277.0
    fn = lambda t: ft.offset_wedge(P, 2e-6, t_fluid_k=t)["offset_K"]
    tr = ft.solve_rail_setpoint(fn, tf)
    assert tr + fn(tf) == pytest.approx(tf, abs=1e-6) and tr < tf


# ---------- rail axial profile ----------
def test_rail_profile_matches_the_analytic_full_length_case_and_the_old_number_is_not_a_gradient():
    x, T = rpf.profile(module_span_m=None, q_dist_w=0.4, q_end_w=0.043)
    s = rpf.summary(x, T)
    assert s["end_minus_centre_K"] == pytest.approx(rpf.analytic_full_length(0.043), rel=0.03)
    assert s["end_minus_centre_K"] < 0.05 and s["visible_span_K"] < 0.01                 # NOT 0.36 K
    gx = rpf.summary(*rpf.profile(module_span_m=0.015))
    assert gx["visible_span_K"] > 5 * s["visible_span_K"]                                 # a single 15 mm module costs a visible-length gradient
    assert rpf.summary(*rpf.profile(q_end_w=0.086, module_span_m=None))["end_minus_centre_K"] == pytest.approx(2 * s["end_minus_centre_K"], rel=0.05)


# ---------- equilibrium, subcooling, uncertainty ----------
def test_model_error_statistics_and_pressure_slope():
    st = sb.model_error_stats()
    assert st["boettger2016"]["n"] == 13 and st["boettger2016"]["mean_K"] == pytest.approx(0.166, abs=0.01)
    assert st["chen2017_measured"]["rms_K"] < 0.25
    assert sb.dteq_dp_k_per_bar(30) > sb.dteq_dp_k_per_bar(50) > sb.dteq_dp_k_per_bar(80) > 0


def test_uncertainty_is_the_root_sum_square_of_its_components():
    u = sb.uncertainty_budget(50, 0.075, axial_span_k=0.09, t_rail_c=5.0)
    comp = {k: v for k, v in u.items() if k != "RSS"}
    assert u["RSS"] == pytest.approx(math.sqrt(sum(v * v for v in comp.values())))
    assert 0.2 < u["RSS"] < 0.35
    assert comp["rail sensor (PT100 class A, uniform)"] == pytest.approx((0.15 + 0.002 * 5) / math.sqrt(3))


def test_subcooling_table_closure_ice_limit_and_achievable_range():
    rows = list(csv.DictReader(open(ROOT / "outputs" / "calculations" / "subcooling_vs_pressure.csv", encoding="utf-8")))
    m = eq.CachedCurve()
    for r in rows[::7]:
        tf = float(r["T_fluid_target_C"]) + 273.15
        rail = float(r["rail_setpoint_C_wedge"]) + 273.15
        off = ft.offset_wedge(P, 2e-6, t_fluid_k=tf)["offset_K"]
        assert rail + off == pytest.approx(tf, abs=0.02)
        assert float(r["T_eq_C"]) - float(r["T_fluid_target_C"]) == pytest.approx(float(r["target_subcooling_K"]), abs=0.02)
        assert float(r["U_expanded_k2_K"]) == pytest.approx(2 * float(r["u_total_1sigma_K"]), abs=0.002)
    ach = {int(float(r["target_subcooling_K"])): float(r["min_pressure_bar_for_fluid_above_0C"]) for r in csv.DictReader(open(ROOT / "outputs" / "calculations" / "subcooling_achievable_range.csv", encoding="utf-8"))}
    assert ach[1] < 30.0 < ach[3] < ach[5] and 42 < ach[5] < 44
    assert m.t_eq(ach[5] * 1e5) - 5 >= 273.15 - 0.01


# ---------- TEC candidates ----------
def test_tec_sources_are_traceable_and_flagged():
    for c in tm.PHASE7_CANDIDATES:
        assert c.source and ("curves" in c.status or "datasheet" in c.status)
    names = [c.name for c in tm.PHASE7_CANDIDATES]
    assert "Same Sky CP50141" in names and any("56760-505" in n for n in names)
    assert all("UNVERIFIED" not in c.status for c in tm.PHASE7_CANDIDATES)


def test_linear_model_error_against_the_tark_figure_is_quantified():
    chk = tm.figure_check(tm.PHASE7_CANDIDATES[3])
    assert all(abs(dq) / q < 0.10 for dt, (mq, q, dq) in chk.items() if dt <= 50)
    assert chk[0][2] > 0                                                                  # the model is optimistic at low dT


def test_small_module_beats_the_40mm_module_at_the_design_load():
    small, big = tm.PHASE7_CANDIDATES[0], tm.PHASE7_CANDIDATES[3]
    rs = tm.operating_point(small, 1, 0.92, 273.15, 293.15, r_if_cold=0.4, r_if_hot=0.4)
    rb = tm.operating_point(big, 1, 0.92, 273.15, 293.15, r_if_cold=0.056, r_if_hot=0.056)
    assert rs["feasible"] and rb["feasible"]
    assert rs["P_el_W"] < 0.6 * rb["P_el_W"] and rs["capacity_ratio"] > 3.0


# ---------- humidity layouts ----------
def test_annulus_conductance_matches_the_existing_flow_formula():
    od, c, L, dp = 0.363e-3, 30e-6, 3e-3, 10.0
    assert mb.annulus_conductance(od, c, L) * dp == pytest.approx(sl.annulus_leak_m3_s(od, c, L, dp))


def test_tight_layout_needs_a_vent_and_the_vent_holds_the_overpressure():
    per = sl.perimeter_m(P)
    paths = [mb.slit_path("lid", 30e-6, per, 2e-3), mb.annulus_path("plug", 0.363e-3, 30e-6, 3e-3)]
    free = mb.layout_state(paths, 0.2, dp_max_pa=50.0)
    assert free["dp_capped"] and free["dp_Pa"] > 50
    cv = mb.vent_conductance_for_dp(0.2, 20.0, leak_conductance=sum(p["conductance"] for p in paths))
    held = mb.layout_state(paths, 0.2, vent_conductance=cv, dp_max_pa=60.0)
    assert held["dp_Pa"] == pytest.approx(20.0, rel=1e-6) and not held["dp_capped"]
    assert held["dew_point_C"] < -20 and held["Pe_min"] > 1.0
    leaky = [mb.slit_path("lid", 300e-6, per, 2e-3)]
    assert mb.vent_conductance_for_dp(0.2, 20.0, leak_conductance=sum(p["conductance"] for p in leaky)) == 0.0


# ---------- Raman wavelengths ----------
def test_stokes_and_range_flags():
    assert rw.stokes_nm(532, 2904) == pytest.approx(629.2, abs=0.1) and rw.stokes_nm(785, 2904) == pytest.approx(1016.8, abs=0.2)
    rows = {(r["objective"][:3], r["excitation_nm"]): r for r in rw.table() if "stokes_2904_nm" in r}
    assert rows[("x50", 785.0)]["excitation_in_corrected_range"] is True and rows[("x50", 785.0)]["stokes_in_corrected_range"] is True
    assert rows[("x50", 532.0)]["excitation_in_corrected_range"] is False
    assert rows[("x50", 633.0)]["excitation_in_corrected_range"] is False and rows[("x50", 633.0)]["stokes_in_corrected_range"] is True
    assert rows[("10x", 532.0)]["excitation_in_corrected_range"] is None                  # range not stated: not assumed
    assert rows[("x50", 785.0)]["spot_radius_um"] > rows[("x50", 532.0)]["spot_radius_um"]


# ---------- registry and instrumentation ----------
def test_observed_software_settings_are_recorded_but_not_promoted():
    reg = eq_reg.load()
    assert eq_reg.validate(reg)
    o = reg["current_laboratory_observations"]
    assert o["labspec6"]["laser_dropdown_options"] == ["532nm_Edge", "633nm_Edge", "785nm_Edge"] and o["labspec6"]["selected_objective"] == "x50_Nir"
    assert o["te_technology_software"]["com_port"] == "COM9" and o["te_technology_software"]["controller_address"] == 99
    assert all(v["provenance"] == "OBSERVED_SOFTWARE_SETTING" for v in o.values())
    assert reg["verified_installed_config"] == {}
    for k in ("te_technology_controller_model", "lavolta_bps305_function_in_thermal_system", "laser_physical_operating_status_532_633_785"):
        assert reg["unknown"][k] is None
    reg["current_laboratory_observations"]["labspec6"]["provenance"] = "CONFIRMED_CURRENT"
    with pytest.raises(ValueError):
        eq_reg.validate(reg)


def test_instrument_config_keeps_observations_separate_from_verified_hardware():
    c = InstrumentationConfig()
    assert c.observed_software_config.labspec_selected_laser_nm == 532 and c.observed_software_config.physical_status_verified is False
    assert c.verified_installed_config.raman.laser_nm is None and c.verified_installed_config.camera.model is None
    assert c.video_fov_mm()[:2] == (None, None)


# ---------- generated CAD artifacts ----------
def test_manifest_matches_the_files_and_no_stale_geometry_remains():
    from mh100.cad import clean as C
    man = json.loads((ROOT / "outputs" / "cad" / "MANIFEST.json").read_text(encoding="utf-8"))
    assert man["n_files"] == len(man["files_sha256"]) and man["n_files"] >= 300
    assert {v["tag"] for v in man["variants"]} == {"scenarioA", "scenarioB", "scenarioA_50x_provisional"}
    assert all(v["thermal_topology"] == "T2" for v in man["variants"])
    for rel in list(man["files_sha256"])[::25]:
        assert hashlib.sha256((ROOT / rel).read_bytes()).hexdigest() == man["files_sha256"][rel]
    assert C.stale_files(set(man["files_sha256"])) == []
    assert not list((ROOT / "outputs" / "cad" / "step").glob("isolation_spacer*")) and not list((ROOT / "outputs" / "cad" / "step").glob("hot_side_strap*"))
    assert (ROOT / "outputs" / "cad" / "archive_superseded" / "step").exists()


def test_archive_moves_only_unexpected_generated_files(tmp_path, monkeypatch):
    from mh100.cad import clean as C
    cad, plots = tmp_path / "outputs" / "cad", tmp_path / "outputs" / "plots"
    for d in (cad / "step", cad / "stl", plots):
        d.mkdir(parents=True)
    (cad / "step" / "keep_scenarioA.step").write_text("x")
    (cad / "step" / "old_scenarioA.step").write_text("x")
    (plots / "cad_plan_scenarioA.png").write_text("x")
    (plots / "equilibrium_pt_curve.png").write_text("x")                                  # a non-CAD plot must never move
    monkeypatch.setattr(C, "ROOT", tmp_path); monkeypatch.setattr(C, "CAD", cad); monkeypatch.setattr(C, "PLOTS", plots); monkeypatch.setattr(C, "ARCHIVE", cad / "archive_superseded")
    moved = C.archive_stale({"outputs/cad/step/keep_scenarioA.step", "outputs/plots/cad_plan_scenarioA.png"})
    assert [m[0] for m in moved] == ["outputs/cad/step/old_scenarioA.step"]
    assert (cad / "archive_superseded" / "step" / "old_scenarioA.step").exists() and (plots / "equilibrium_pt_curve.png").exists()


# ---------- documentation ----------
def test_phase7_docs_and_registers_exist():
    t = (ROOT / "docs" / "phase7_fluid_temperature_tec.md").read_text(encoding="utf-8").lower()
    for key in ("2.19", "wedge", "subcooling", "uncertainty", "curves", "fabrication blocker"):
        assert key in t
    u = (ROOT / "docs" / "unresolved_dependencies.md").read_text(encoding="utf-8").lower()
    for key in ("te technology", "lavolta", "633", "785", "cold plate"):
        assert key in u
