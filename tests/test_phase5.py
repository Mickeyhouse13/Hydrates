import math
import pytest

from mh100.calculations import (hot_side as hs, cooling_budget as cb, isolation_supports as iso, seal_leak as sl, raman_power as rp, optics as o,
                                enclosure_thermal as et)
from mh100.cad.parameters import Params

P = Params()


# ---------- thermal topology (corrects Phase 4c) ----------
def test_topology_T1_excludes_spacers_from_the_cold_load():
    t1 = cb.breakdown(278.15, 0.2, P, s=iso.Supports(fastener_material="stainless"), topology="T1")
    t1p = cb.breakdown(278.15, 0.2, P, s=iso.Supports(fastener_material="peek"), topology="T1")
    assert t1["TOTAL_W"] == pytest.approx(t1p["TOTAL_W"])                       # fastener material cannot change the cold load in T1
    assert 0.3 < t1["TOTAL_W"] < 0.5
    assert t1["conduction_supports_W"] < 0.02                                   # only the PT100 leads
    assert t1["hot_side_support_leak_W"] > t1p["hot_side_support_leak_W"] > 0.1


def test_topology_T2_counts_the_supports_as_cold_load():
    t2s = cb.breakdown(278.15, 0.2, P, s=iso.Supports(fastener_material="stainless"), topology="T2")
    t2p = cb.breakdown(278.15, 0.2, P, s=iso.Supports(fastener_material="peek"), topology="T2")
    t1 = cb.breakdown(278.15, 0.2, P, topology="T1")
    assert t2s["TOTAL_W"] > t2p["TOTAL_W"] > t1["TOTAL_W"] + 0.2
    assert t2s["hot_side_support_leak_W"] == 0.0
    with pytest.raises(ValueError):
        cb.breakdown(278.15, 0.2, P, topology="T3")


# ---------- hot side ----------
def test_hot_side_energy_balance():
    p_el, qh = hs.tec_hot_side(0.4, 0.5)
    assert p_el == pytest.approx(0.8) and qh == pytest.approx(1.2)
    assert hs.sink_resistance_required(1.2, 10.0) == pytest.approx(8.33, abs=0.01)
    assert hs.fin_area_for(5.0, 40.0) < hs.fin_area_for(5.0, 8.0) / 4              # forced air needs far less area


def test_strap_and_base_heating():
    r = hs.strap_resistance(0.025, 20e-3 * 4.5e-3)
    assert r == pytest.approx(0.71, abs=0.01)
    assert hs.strap_area_for(r, 0.025) == pytest.approx(20e-3 * 4.5e-3, rel=1e-9)
    assert hs.base_temperature_rise(0.39) > 2 * hs.base_temperature_rise(0.15) * 0.9


def test_tec_lead_joule_and_optimum():
    assert hs.lead_joule_w(3.0, 0.644, 0.15) == pytest.approx(0.070, abs=0.003)
    assert hs.lead_voltage_drop_v(3.0, 0.644, 0.15) * 1e3 == pytest.approx(46, abs=2)
    i, L, dT = 3.0, 0.15, 17.0
    a_opt = hs.optimal_cold_lead_area_m2(i, L, dT)
    d_opt = 2 * math.sqrt(a_opt / math.pi) * 1e3
    q = lambda d: hs.cold_end_lead_heat_w(i, d, L, dT)
    assert q(d_opt) < q(0.8 * d_opt) and q(d_opt) < q(1.25 * d_opt)               # a true minimum
    assert 0.6 < d_opt < 1.0


def test_manganin_pt100_leads_cut_conduction_by_more_than_10x():
    cu = hs.K_CU * 12 * math.pi / 4 * 0.127e-3**2 / 0.1
    mn = hs.K_MANGANIN * 12 * math.pi / 4 * 0.127e-3**2 / 0.1
    assert cu / mn > 15


# ---------- seals ----------
def test_slit_leak_scaling_and_budget_consistency():
    assert sl.slit_flow_m3_s(20e-6, 0.3, 1.2e-3, 50) == pytest.approx(8 * sl.slit_flow_m3_s(10e-6, 0.3, 1.2e-3, 50))
    d1 = sl.diffusion_ingress_kg_s(10e-6, 0.364, 1.2e-3)
    assert sl.diffusion_ingress_kg_s(20e-6, 0.364, 1.2e-3) == pytest.approx(2 * d1)
    per = sl.perimeter_m(P)
    assert per == pytest.approx(0.364, abs=0.002)
    # an ingress equal to the -20 C budget gives a -20 C dew point
    import CoolProp.CoolProp as CP
    w = CP.HAPropsSI("W", "T", 295.15, "P", sl.P_ATM, "D", 253.15)
    mdot = 0.2e-3 / 60 * 1.2504
    assert sl.dew_point_from_ingress(0.2, w * mdot) - 273.15 == pytest.approx(-20.0, abs=0.3)
    assert sl.dew_point_from_ingress(0.2, 1e-8) > sl.dew_point_from_ingress(0.2, 1e-10)


def test_open_notches_cannot_hold_an_overpressure_but_plugged_annulus_diffusion_is_small():
    a_open = 2 * 4.0e-3 * (P.z_lid_bottom + 2.0) * 1e-3
    q = 0.2e-3 / 60
    dp = 1.2 / 2 * (q / (0.6 * a_open)) ** 2
    assert dp < 0.1                                                              # Pa: effectively no overpressure
    bore = P.finished_od_max * 1e-3 + 0.1e-3
    a_ann = math.pi / 4 * (bore**2 - (P.finished_od * 1e-3) ** 2)
    ing = 2 * sl.D_H2O_AIR * a_ann * sl.vapour_density_kg_m3() / 2e-3
    assert ing < 1e-10


# ---------- Raman power: source vs sample ----------
def test_source_power_is_not_sample_power():
    v, why = rp.sample_power_mw(48.0)
    assert v is None and "NOT the sample power" in why and "filters/ND" in why
    v, why = rp.sample_power_mw(48.0, t_filters=0.1, t_objective=0.5, t_windows=0.85)
    assert v is None                                                              # 'other optics' still unknown
    v, why = rp.sample_power_mw(48.0, 0.1, 0.5, 0.85, 1.0)
    assert v == pytest.approx(48 * 0.1 * 0.5 * 0.85) and why == "ok"
    with pytest.raises(ValueError):
        rp.sample_power_mw(48.0, 1.2, 1.0, 1.0, 1.0)


def test_window_transmission_upper_bound_and_heating_scaling():
    assert rp.window_transmission() == pytest.approx(0.867, abs=0.003)
    assert rp.upper_bound_sample_power_mw(48.0) == pytest.approx(41.6, abs=0.2)
    assert rp.upper_bound_sample_power_mw(48.0) < 48.0
    a = rp.spot_radius_um(532, 0.65)
    assert a == pytest.approx(0.499, abs=0.003)
    base = rp.heating_rise_k(1.0, 1e-3, a)
    assert rp.heating_rise_k(2.0, 1e-3, a) == pytest.approx(2 * base) and rp.heating_rise_k(1.0, 1e-3, 2 * a) == pytest.approx(base / 2)
    assert rp.collection_ratio(0.65, 0.25) == pytest.approx(6.76, abs=0.01)
    assert rp.irradiance_w_cm2(1.0, a) > rp.irradiance_w_cm2(1.0, rp.spot_radius_um(532, 0.25))


# ---------- 10x vs 50x ----------
def test_10x_published_values_and_placeholder_envelope():
    assert o.OBJ10_NA == 0.25 and o.OBJ10_WD_MM == 10.6 and o.OBJ10_OFN_MM is None
    assert "PLACEHOLDER" in o.OBJECTIVE_PROFILE_STATUS["10x"] and "published" in o.OBJECTIVE_PROFILE_STATUS["50x"]
    assert o.objective_radius_at(5.0, o.OBJECTIVE_PROFILES["10x"]) == pytest.approx(o.OBJ10_D_MAX_ASSUMED_MM / 2)


def test_objective_parameter_sets():
    p10, p50 = Params.for_objective("10x"), Params.for_objective("50x")
    assert (p10.obj_wd_min, p10.obj_na, p10.objective) == (10.6, 0.25, "10x")
    assert (p50.obj_wd_min, p50.obj_na, p50.objective) == (3.76, 0.65, "50x")
    assert p10.scan_limit_frame > p50.scan_limit_frame
    with pytest.raises(ValueError):
        Params.for_objective("20x")


def test_spherical_aberration_focus_and_strehl_comparison():
    sa10 = o.plate_spherical_aberration_waves(1.0, 1.46, 0.25, 532)
    sa50 = o.plate_spherical_aberration_waves(1.0, 1.46, 0.65, 532)
    assert sa10 == pytest.approx(0.334, abs=0.005) and sa50 > 40 * sa10
    assert o.strehl_from_sa(sa10) > 0.9 and o.strehl_from_sa(sa50) < 0.01
    assert o.paraxial_focus_shift_mm(1.0, 1.46) == pytest.approx(0.315, abs=0.002)
    assert o.dof_wave_um(532, 0.25) / o.dof_wave_um(532, 0.65) == pytest.approx((0.65 / 0.25) ** 2)
