"""Independent reproduction of numbers stated in Chen, Pinho, Hartman (2017) main text."""
import pytest
from mh100.calculations import chen_model as c, fluids as f, equilibrium as eq, optics as o

BAR = 1e5


def test_residence_times_0p4_to_16p1_min():
    assert c.residence_time_min(80.0) == pytest.approx(0.4, abs=0.01)
    assert c.residence_time_min(2.0) == pytest.approx(16.1, abs=0.05)


def test_crystallization_zone_equivalent_length():
    assert c.channel_length_equivalent() * 1e3 == pytest.approx(692.5, rel=1e-3)  # mm, serpentine


def test_methane_mass_flow_matches_paper():
    rho = f.density(60.8 * BAR, 279.35, "Methane")
    m_ug_min = rho * 2e-9 / 60 * 60 * 1e9   # kg/m^3 * m^3/min -> kg/min -> ug/min
    assert m_ug_min == pytest.approx(98.0, rel=0.08)  # paper: 2 uL/min = 98 ug/min


@pytest.mark.parametrize("q_ul_min,re_paper", [(2.0, 0.7), (200.0, 69.0)])
def test_reynolds_range_reproduced(q_ul_min, re_paper):
    p, t = 60.8 * BAR, 279.35  # T_eq(60.8 bar) - 2 K, the stated flow-rate-study condition
    re = c.channel_reynolds(f.density(p, t, "Methane"), f.viscosity(p, t, "Methane"), q_ul_min * f.ULMIN_TO_M3S)
    assert re == pytest.approx(re_paper, rel=0.12)


def test_film_diffusivity_is_physical():
    d = c.diffusivity_from_film(5.98e-3)
    assert 5e-10 < d < 1.5e-9  # methane in water ~1e-9 m^2/s


def test_hydrate_enthalpy_and_weight_fraction():
    assert c.ch4_weight_fraction() == pytest.approx(c.OMEGA_CH4, abs=0.006)
    assert c.dh_per_mol_hydrate_ch4() / 1e3 == pytest.approx(52.2, abs=0.2)  # kJ/mol CH4


def test_cm_from_beta_consistent_between_1K_and_4K():
    for r in c.TABLE2:
        a4, a1 = c.cm_row(r)
        assert a1 == pytest.approx(a4, rel=0.03)      # Cm does not depend on subcooling, as the paper's model assumes


def test_cm_at_60bar_matches_paper_stated_dC():
    assert c.cm_at(60.8) == pytest.approx(c.DC_STATED, rel=0.05)   # paper: dC ~ 1.5e3 mol/m3 at 60 bar, 2 K


def test_hatta_matches_table2():
    for r in c.TABLE2:
        d = dict(zip(c.TABLE2_KEYS, r))
        assert c.hatta(d["k_prime"], d["kC"]) == pytest.approx(d["M_H"], abs=0.006)


def test_lewis_lower_bound_reproduced_upper_not():
    d = c.diffusivity_from_film(c.params_at(80.9)["kC"])
    assert c.lewis(d) == pytest.approx(128, rel=0.02)             # paper range 128-207
    assert c.lewis(c.diffusivity_from_film(c.params_at(30.0)["kC"])) < 207   # upper end needs D at subcooled T (not reproduced)


def test_diffusivity_matches_fig_S3_by_eye():
    assert c.diffusivity_from_film(c.params_at(30.0)["kC"]) == pytest.approx(0.79e-9, rel=0.03)
    assert c.diffusivity_from_film(c.params_at(80.9)["kC"]) == pytest.approx(1.10e-9, rel=0.03)


def test_eq10_reconstruction_vs_published_extremes():
    d = c.params_at(80.9)
    v = c.r_total(d["h_prime"], d["k_prime"], d["kC"], 4.0, c.cm_at(80.9))
    assert v == pytest.approx(c.V_PROP_RANGE[1], rel=0.06)        # 203 vs published 196.3 um/s (3.5 %)
    d = c.params_at(30.0)
    v1 = c.r_total(d["h_prime"], d["k_prime"], d["kC"], 1.0, c.cm_at(30.0))
    assert 3.0e-6 < v1 < 7.0e-6                                   # 5.6 vs published min 3.1 (residual scale ~ few um/s)


def test_eq10_at_60bar_2K():
    p = c.params_at(60.8)
    v = c.r_total(p["h_prime"], p["k_prime"], p["kC"], 2.0, c.cm_at(60.8)) * 1e6
    assert 35 < v < 45


def test_blockage_geometry_worse_in_smaller_bore():
    assert c.hp_dp_factor(50e-6, 20e-6) > c.hp_dp_factor(100e-6, 20e-6) * 3
    assert c.annular_flow_area_fraction(50e-6, 20e-6) == pytest.approx(0.36)


def test_esi_constants_recorded():
    assert c.IR_UNIFORMITY_K == pytest.approx(0.1033)
    assert c.CLOG_ONSET_MIN == 4.0


def test_heat_term_exceeds_total():
    p = c.params_at(49.5)
    assert c.r_total(p["h_prime"], p["k_prime"], p["kC"], 3.0, 1.5e3) < c.r_heat(p["h_prime"], 3.0)


def test_table1_agreement_within_0p65K():
    m, n = eq.chen2017_measured(), eq.nist156()
    for P in m.P:
        assert abs(m.t_eq(P) - n.t_eq(P)) < 0.65


def test_equilibrium_interpolation_at_50_bar():
    t = eq.chen2017_measured().t_eq(50e5)
    assert 279.6 < t < 279.9
    assert eq.subcooling(t, 278.15) == pytest.approx(1.6, abs=0.15)  # 5 C is NOT 5 K subcooling at 50 bar


def test_freezing_flag_at_30_bar():
    teq = eq.chen2017_measured().t_eq(30e5)
    assert eq.below_freezing(teq - 2.0)
    assert not eq.below_freezing(teq - 1.0)


def test_cone_geometry_na_065():
    assert o.cone_half_angle_deg(0.65) == pytest.approx(40.5, abs=0.1)
    assert o.cone_radius(4.0, 0.65) == pytest.approx(3.42, abs=0.02)
