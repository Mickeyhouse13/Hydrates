import pytest
from mh100.calculations import mechanical as m


def test_lame_factor_bare_silica():
    assert m.lame_hoop_factor(50e-6, 181.5e-6) == pytest.approx(1.164, abs=1e-3)


def test_lame_matches_factor():
    assert m.lame_hoop_inner(1e6, 50e-6, 181.5e-6) == pytest.approx(1e6 * m.lame_hoop_factor(50e-6, 181.5e-6))


def test_free_expansion():
    assert m.free_expansion(5.5e-7, 0.05, 20) == pytest.approx(5.5e-7 * 0.05 * 20)


def test_molex_bend_radius_matches_40_kpsi():
    # Molex 2026-11-15: min bend radius 42.1 mm <-> 40 kpsi; silica target OD 333 um, E textbook 73 GPa
    s = m.bending_stress(333e-6, m.MIN_BEND_RADIUS_M)
    assert s == pytest.approx(m.BEND_STRESS_LIMIT_PA, rel=0.06)
    assert m.bend_radius_ok(0.05) and not m.bend_radius_ok(0.03)
