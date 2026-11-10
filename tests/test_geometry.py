import math
import pytest
from mh100.calculations import geometry as g

D = 100e-6


@pytest.mark.parametrize("L_mm,V_uL", [(10, 0.07854), (25, 0.19635), (50, 0.39270), (100, 0.78540), (200, 1.57080)])
def test_readme_volumes(L_mm, V_uL):
    assert g.volume(D, L_mm * 1e-3) * 1e9 == pytest.approx(V_uL, rel=1e-4)  # m^3 -> uL = 1e9


def test_area():
    assert g.area(D) == pytest.approx(7.854e-9, rel=1e-4)


def test_finished_od_is_393_not_375():
    assert g.finished_od(363e-6, 15e-6) == pytest.approx(393e-6)


def test_volume_uncertainty():
    lo, nom, hi = g.volume_bounds(D, 4e-6, 0.05)
    assert lo < nom < hi
    assert g.relative_volume_uncertainty(D, 4e-6) == pytest.approx(0.08)
    assert (hi - lo) / 2 / nom == pytest.approx(0.08)            # half-range is exactly 2 tol/d
    assert (hi - nom) / nom == pytest.approx(0.0816)             # upper bound asymmetry (1.04^2 - 1)
    assert (nom - lo) / nom == pytest.approx(0.0784)


def test_rejects_bad_input():
    with pytest.raises(ValueError):
        g.area(0)
