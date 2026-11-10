import pytest
from mh100.calculations import optics as o, crystal_growth as cg


def test_object_field():
    assert o.object_field(22, 50) == pytest.approx(0.44)


@pytest.mark.parametrize("t,mm", [(10, 1.963), (30, 5.889), (60, 11.778), (120, 23.556)])
def test_readme_growth_distance(t, mm):
    assert cg.growth_distance(cg.V_GROWTH_MAX, t) * 1e3 == pytest.approx(mm, rel=1e-3)


def test_camera_fov_needs_inputs():
    assert o.camera_fov(6.0, 50, 1.0) == pytest.approx(0.12)
