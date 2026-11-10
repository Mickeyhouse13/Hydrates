import math
import pytest

from mh100.calculations import thermal_network as tn, mechanical as m, fluidics as fl, geometry as g

SC = g.od_scenarios()
GEO_A = {"r_i": 50e-6, "r_si": SC["A_od_is_coated"]["silica_od"] / 2, "r_f": SC["A_od_is_coated"]["finished_od"] / 2}
GEO_B = {"r_i": 50e-6, "r_si": SC["B_od_is_bare"]["silica_od"] / 2, "r_f": SC["B_od_is_bare"]["finished_od"] / 2}
T_F = 277.7   # ~4.6 C


def test_wall_resistance_matches_earlier_cylindrical_calc():
    # 50 mm full-circumference wall resistance was 4.62 K/W (k_si 1.4, k_af 0.15) for scenario B -> 0.231 K.m/W per metre
    r = tn.r_wall(GEO_B["r_i"], GEO_B["r_si"], GEO_B["r_f"], 1.4, 0.15, 1.0)
    assert r == pytest.approx(4.62 * 0.05, abs=0.003)


def test_dry_contact_dominates_and_paste_cuts_offset():
    dry = tn.fluid_rail_offset(GEO_A, tn.Assumptions(), T_F)
    paste = tn.fluid_rail_offset(GEO_A, tn.Assumptions(k_fill=1.0), T_F)
    assert dry["contact_fraction_of_resistance"] > 0.8
    assert dry["dT_ambient_K"] > 5 * paste["dT_ambient_K"]
    assert 0.5 < dry["dT_ambient_K"] < 5.0          # order of the 1 K subcooling target: the key finding


def test_offset_increases_with_h_and_decreases_with_arc():
    base = tn.fluid_rail_offset(GEO_A, tn.Assumptions(), T_F)["dT_ambient_K"]
    assert tn.fluid_rail_offset(GEO_A, tn.Assumptions(h_amb=30.0), T_F)["dT_ambient_K"] == pytest.approx(3 * base)
    assert tn.fluid_rail_offset(GEO_A, tn.Assumptions(contact_arc_deg=120.0), T_F)["dT_ambient_K"] < base


def test_hydrate_heat_adds_offset_linearly():
    a = tn.Assumptions()
    r0 = tn.fluid_rail_offset(GEO_A, a, T_F)
    r1 = tn.fluid_rail_offset(GEO_A, a, T_F, hydrate_power_w=3.89e-3)
    assert r1["dT_hydrate_K"] == pytest.approx(3.89e-3 / 0.05 * r0["R_total"])
    assert r1["dT_total_K"] == pytest.approx(r1["dT_ambient_K"] + r1["dT_hydrate_K"])


def test_thermal_length_is_millimetres():
    mdot_cp = 1e-9 / 60 * 1000 * 4182          # 1 uL/min water
    L = tn.thermal_length(mdot_cp, tn.fluid_rail_offset(GEO_A, tn.Assumptions(), T_F)["R_total"])
    assert 1e-4 < L < 5e-3


def test_cooling_load_scales_and_sums():
    lo = tn.cooling_load(1.8e-3, 10, 26, 1.2e-3, 7e-3, tn.K_INS_RANGE[0])
    hi = tn.cooling_load(1.8e-3, 10, 26, 1.2e-3, 7e-3, tn.K_INS_RANGE[1])
    assert hi["total_W"] > lo["total_W"] > 0.3
    assert lo["total_W"] == pytest.approx(lo["convection_exposed_metal_W"] + lo["insulation_leak_W"])


def test_lumped_cooldown():
    assert tn.lumped_cooldown_time(13.6, 26, 1.0) == pytest.approx(353.6)
    with pytest.raises(ValueError):
        tn.lumped_cooldown_time(13.6, 26, 0.0)


def test_mechanical_bending_and_deflection():
    assert m.bending_stress(0.333e-3, 0.05) == pytest.approx(243e6, rel=0.01)
    assert m.min_radius_for_stress(0.333e-3, 243e6) == pytest.approx(0.05, rel=0.01)
    assert m.simply_supported_mid_deflection_self_weight(0.333e-3, 0.1e-3, 0.104) == pytest.approx(5e-5, rel=0.3)
    assert m.cantilever_tip_deflection_self_weight(0.333e-3, 0.1e-3, 0.034) == pytest.approx(6.5e-6, rel=0.05)
    assert m.differential_expansion(0.06, 26, m.CTE_CU, m.CTE_SILICA) == pytest.approx(25e-6, rel=0.02)


def test_dead_volume_dominated_by_open_bore():
    bore = SC["A_od_is_coated"]["finished_od_max"] + 0.1e-3
    per_mm = fl.bore_volume_per_mm(bore)
    assert per_mm == pytest.approx(0.176, abs=0.01)                 # uL per mm of open bore
    assert fl.dead_volume_fraction(per_mm) > 0.4                    # 1 mm of open bore ~ 45 % of the cooled volume
    assert fl.length_for_fraction(bore, 0.05) < 0.15                # <0.15 mm of open bore keeps dead volume under 5 %
    assert fl.dead_volume_fraction(fl.MICROTEE_P888_NL * 1e-3) == pytest.approx(0.074, abs=0.003)
