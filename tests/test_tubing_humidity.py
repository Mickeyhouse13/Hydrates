import math

import pytest

from mh100.calculations import humidity as hu, tubing as tb


# ---- tubing ----
def test_barrer_conversion():
    # 1 Barrer = 3.35e-16 mol m / (m2 s Pa)
    assert tb.BARRER_SI == pytest.approx(3.346e-16, rel=1e-3)


def test_permeation_hand_calc():
    # AF2400, 545 Barrer, 50 mm, 50 bar, r_o/r_i = 2: 2*pi*0.05*545*3.346e-16*5e6/ln2
    expect = 2 * math.pi * 0.05 * 545 * 3.346e-16 * 5e6 / math.log(2)
    assert tb.permeation_mol_s(545, 0.05, 5e6, 50e-6, 100e-6) == pytest.approx(expect, rel=1e-3)


def test_permeation_scales_linearly_with_length_and_dp():
    base = tb.permeation_mol_s(10, 0.05, 1e6, 50e-6, 100e-6)
    assert tb.permeation_mol_s(10, 0.10, 1e6, 50e-6, 100e-6) == pytest.approx(2 * base)
    assert tb.permeation_mol_s(10, 0.05, 2e6, 50e-6, 100e-6) == pytest.approx(2 * base)


def test_permeation_rejects_bad_geometry():
    with pytest.raises(ValueError):
        tb.permeation_mol_s(10, 0.05, 1e6, 100e-6, 50e-6)


def test_wall_sensitivity_is_logarithmic():
    s = tb.wall_sensitivity(545, 0.05, 5e6, 50e-6)
    assert s[2.0] / s[4.0] == pytest.approx(math.log(4) / math.log(2))


def test_af2400_exceeds_feed_at_design_point():
    rows = {r["tube"]: r for r in tb.compare(50e5, 7.454e-8, 2425.0, 0.648, 873.0, 9.273e-7)}
    assert rows["AF2400"]["CH4_loss_over_feed"][0] > 1.0
    assert rows["TSU100375"]["CH4_loss_over_feed"] == (0.0, 0.0)
    assert rows["PFA"]["CH4_loss_over_feed"][1] < 0.05


def test_coated_tube_uses_silica_wall_not_coating():
    t = tb.TUBE_DATA["TSU100375"]
    assert t.r_o_wall == pytest.approx(166.5e-6)       # 333 um silica OD (A10), not the 363 um coated OD
    assert t.wetted == "fused silica"


def test_hoop_factor_matches_design_basis():
    assert tb.compare(50e5, 1e-7, 2425.0, 0.6, 873.0, 1e-6)[0]["hoop_factor"] == pytest.approx(1.198, abs=1e-3)


def test_index_mismatch_sign():
    assert tb.index_mismatch(1.458) > 0 > tb.index_mismatch(1.29)


# ---- humidity ----
def test_room_dew_point_reference():
    # 20 C / 50 % RH -> 9.3 C (standard psychrometric value)
    assert hu.room_dew_point_K(293.15, 0.5) - 273.15 == pytest.approx(9.3, abs=0.1)


def test_ice_vapour_pressure_reference():
    # Murphy & Koop at 273.16 K ~ 611.7 Pa; at 253.15 K ~ 103.3 Pa
    assert hu.p_sat_ice(273.16) == pytest.approx(611.7, rel=2e-3)
    assert hu.p_sat_ice(253.15) == pytest.approx(103.3, rel=5e-3)


def test_feed_frost_point_round_trip():
    tf = hu.feed_frost_point_K(2e-6, 50e5)
    assert hu.p_sat(tf) == pytest.approx(2e-6 * 50e5, rel=1e-6)
    assert tf < 273.15 - 30


def test_saturated_water_fraction_design():
    # p_sat(5 C) = 872 Pa / 50 bar = 174 ppmv
    assert hu.saturated_gas_water_fraction(278.15, 50e5) * 1e6 == pytest.approx(174.5, rel=5e-3)


def test_water_carried_by_gas_negligible():
    assert hu.water_carried_by_gas_ratio(7.454e-8, 9.273e-7, 278.15, 50e5) < 1e-4


def test_condensation_margin_sign():
    assert hu.condensation_margin_K(273.15, 295.15, 0.5) < 0
    assert hu.condensation_margin_K(293.15, 295.15, 0.3) > 0


# ---- capillary routing ----
from mh100.calculations import capillary_routing as cr, mechanical as mech


def test_s_bend_geometry_consistent():
    b = cr.s_bend(5e-3, 84.2e-3)
    assert b["axial_m"] == pytest.approx(b["axial_check_m"], rel=1e-9)
    assert 2 * 84.2e-3 * (1 - math.cos(b["theta_rad"])) == pytest.approx(5e-3, rel=1e-9)


def test_lift_limit_formula():
    a = 0.048
    d = cr.max_lift_with_ends_held(a)
    assert 6 * d / a**2 == pytest.approx(1 / mech.MIN_BEND_RADIUS_M)


def test_fin_and_cold_extension():
    m = cr.fin_parameter(20.0, 363e-6, 333e-6, 100e-6)
    assert 400 < m < 500
    assert cr.cold_extension_m(m, 22.0, 10.0, 5.0) == 0.0
    assert cr.cold_extension_m(m, 22.0, 0.0, 5.0) == pytest.approx(math.log(22 / 17) / m)


def test_advective_length_scales_with_flow():
    l1 = cr.advective_length_m(1e-9 / 60, 20.0, 363e-6)
    assert cr.advective_length_m(20e-9 / 60, 20.0, 363e-6) == pytest.approx(20 * l1)
    assert l1 == pytest.approx(4.2e6 * 1e-9 / 60 / (20 * math.pi * 363e-6))
