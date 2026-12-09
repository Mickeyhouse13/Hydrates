"""Gibbs-Thomson pore estimate: scales as 1/pore size and with the interfacial energy; reported as a range."""
import pytest

from mh100.calculations import confinement as c, equilibrium as eq


def test_pore_shift_scales_inversely_with_pore_size_and_carries_its_range():
    m = eq.co2_curve()
    dh = c.enthalpy_from_curve(m.T, m.P)
    assert 50e3 < dh < 110e3
    t = m.t_eq(26.5e5)
    small, large = c.pore_estimate(t, 5.0, dh), c.pore_estimate(t, 10.0, dh)
    assert small["shift_k"] == pytest.approx(2 * large["shift_k"])
    lo, hi = small["shift_range_k"]
    assert lo < small["shift_k"] < hi and hi == pytest.approx(4 * lo)          # gamma 0.010-0.040 J/m²
    assert small["t_eq_pore_c"] == pytest.approx(t - small["shift_k"] - 273.15)
    assert "ESTIMATE" in small["basis"] and c.is_finite_estimate(small)
    with pytest.raises(ValueError):
        c.pore_shift_k(t, 0, dh)
