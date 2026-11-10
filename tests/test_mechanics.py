import pytest
from mh100.calculations import mechanical as m


def test_lame_factor_bare_silica():
    assert m.lame_hoop_factor(50e-6, 181.5e-6) == pytest.approx(1.164, abs=1e-3)


def test_lame_matches_factor():
    assert m.lame_hoop_inner(1e6, 50e-6, 181.5e-6) == pytest.approx(1e6 * m.lame_hoop_factor(50e-6, 181.5e-6))


def test_free_expansion():
    assert m.free_expansion(5.5e-7, 0.05, 20) == pytest.approx(5.5e-7 * 0.05 * 20)
