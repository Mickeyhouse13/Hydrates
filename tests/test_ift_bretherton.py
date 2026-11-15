import pytest

from mh100.calculations import hydrodynamics as hd, interfacial_tension as it


def test_ift_data_loaded():
    assert it.fit()["n"] == 57


def test_ift_reproduces_data_within_scatter():
    f = it.fit()
    assert f["rms"] < 1.0e-3 and f["max_abs"] < 2.5e-3          # single-point u95 is 1.5-3.9 mN/m


def test_ift_design_point_and_trends():
    s = it.sigma(50e5, 278.15)
    assert s == pytest.approx(0.0667, abs=5e-4)
    assert it.sigma(80e5, 278.15) < s < it.sigma(30e5, 278.15)   # decreases with pressure (paper)
    assert it.sigma_std_error(50e5, 278.15) < 5e-4


def test_ift_envelope_flag():
    assert it.in_measured_envelope(30e5, 278.15)
    assert not it.in_measured_envelope(50e5, 278.15)               # above the 4.3 MPa hydrate-free limit at 278 K


def test_bretherton_dp_coefficient():
    # Bretherton 1961: P = 3.58 (3Ca)^(2/3) sigma/r  ==  7.16 (3Ca)^(2/3) sigma/D
    ca, s, r = 1e-4, 0.0667, 50e-6
    assert hd.bretherton_bubble_dp(ca, s, r) == pytest.approx(7.16 * (3 * ca) ** (2 / 3) * s / (2 * r))


def test_bretherton_slip_consistent_with_film():
    # bubble speed from continuity with a stagnant film ~ 1/(1 - 2 delta/r) ~ 1 + 2*0.643 (3Ca)^(2/3) = 1 + 1.286 (3Ca)^(2/3)
    ca = 1e-5
    film_ratio = 0.643 * (3 * ca) ** (2 / 3)
    assert hd.bretherton_slip(ca) == pytest.approx(2 * film_ratio, rel=0.01)
    assert hd.gas_holdup(0.5, ca) < 0.5


def test_feed_capacity_rate_matches_budget_constant():
    from mh100.calculations import cooling_budget as cb, heat_transfer as ht
    assert ht.feed_capacity_rate() == pytest.approx(cb.FEED_W_PER_K, rel=2e-3)
    assert ht.feed_capacity_rate() * 17.0 == pytest.approx(1.24e-3, rel=0.01)    # 22 -> 5 C
