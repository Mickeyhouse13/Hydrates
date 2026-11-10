import pytest
from mh100.calculations import geometry as g, optics as o, mechanical as m


def test_od_scenarios_are_both_kept_and_flagged_unconfirmed():
    s = g.od_scenarios()
    assert s["A_od_is_coated"]["finished_od"] == pytest.approx(363e-6)
    assert s["A_od_is_coated"]["silica_od"] == pytest.approx(333e-6)
    assert s["B_od_is_bare"]["finished_od"] == pytest.approx(393e-6)
    assert all(v["status"].startswith("UNCONFIRMED") for v in s.values())


def test_od_tolerance_carried():
    a = g.od_scenarios()["A_od_is_coated"]
    assert a["finished_od_max"] - a["finished_od_min"] == pytest.approx(20e-6)


def test_wall_and_lame_differ_by_scenario():
    s = g.od_scenarios()
    assert s["A_od_is_coated"]["wall"] < s["B_od_is_bare"]["wall"]
    assert m.lame_hoop_factor(50e-6, s["A_od_is_coated"]["silica_od"] / 2) > m.lame_hoop_factor(50e-6, s["B_od_is_bare"]["silica_od"] / 2)


def test_datasheet_temperature_range():
    assert g.TSU_TEMP_RANGE_C == (-65.0, 125.0)


def test_objective_constants():
    assert o.OBJ_WD_GLASS_MM == (4.35, 5.09) and o.OBJ_BARREL_D_MAX_MM == 31.0 and o.OBJ_LENGTH_MM == 40.5
    assert o.object_field(o.OBJ_OFN_MM, o.OBJ_M) == pytest.approx(0.44)
    assert o.OBJ_WD_EDMUND_CONFLICT_MM != o.OBJ_WD_GLASS_MM        # the conflict is preserved, not hidden


def test_wd_interpolation_endpoints_and_range():
    assert o.wd_at_cover(0.0) == pytest.approx(5.09) and o.wd_at_cover(1.2) == pytest.approx(4.35)
    assert o.wd_at_cover(0.5) == pytest.approx(4.78, abs=0.01)
    with pytest.raises(ValueError):
        o.wd_at_cover(1.5)


def test_cone_and_opening_limit():
    depth = 0.681
    assert o.cone_radius_at_height(0.0, depth) == pytest.approx(0.58, abs=0.01)
    assert o.max_feature_height_for_opening(8.0, depth) == pytest.approx(4.0, abs=0.02)
    # a feature at the front-lens plane (WD 4.78 mm) is NOT cleared by an 8 mm opening
    assert 2 * o.cone_radius_at_height(o.wd_at_cover(0.5), depth) > 8.0


def test_collision_envelope():
    assert o.barrel_flat_zone_mm(30.0) == (61.0, 31.0)


def test_net_weight_on_product_page_favours_scenario_A_if_per_metre():
    """WEAK evidence only: weight basis is unstated and densities are assumed. Does not confirm the OD."""
    sc = g.od_scenarios()
    for rho in g.RHO_AF_RANGE:
        a = g.mass_per_length_g_per_m(sc["A_od_is_coated"]["silica_od"], sc["A_od_is_coated"]["finished_od"], rho_af=rho)
        b = g.mass_per_length_g_per_m(sc["B_od_is_bare"]["silica_od"], sc["B_od_is_bare"]["finished_od"], rho_af=rho)
        assert abs(a - g.TSU_NET_WEIGHT_PAGE) / g.TSU_NET_WEIGHT_PAGE < 0.08
        assert (b - g.TSU_NET_WEIGHT_PAGE) / g.TSU_NET_WEIGHT_PAGE > 0.15
