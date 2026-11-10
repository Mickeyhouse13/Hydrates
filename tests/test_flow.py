import pytest
from mh100.calculations import fluids, geometry as g, residence_time as rt, pressure_drop as pd, hydrodynamics as h

D = 100e-6
P = 50e5
T = 278.15


def test_readme_gas_flow_with_assumed_z():
    q = fluids.gas_flow_actual(0.1 * fluids.SCCM_TO_M3S, P, T, z_r=0.90, z_std=1.0)
    assert q / fluids.ULMIN_TO_M3S == pytest.approx(1.86, abs=0.01)


def test_coolprop_z_close_to_assumption():
    z = fluids.z_factor(P, T)
    assert 0.85 < z < 0.95  # README assumed 0.90; replaced by CoolProp value


def test_readme_residence_time():
    qg = fluids.gas_flow_actual(0.1 * fluids.SCCM_TO_M3S, P, T, z_r=0.90, z_std=1.0)
    ql = 1.0 * fluids.ULMIN_TO_M3S
    tau = rt.nominal_residence_time(g.volume(D, 0.05), qg, ql)
    assert tau == pytest.approx(8.25, abs=0.05)


def test_readme_pressure_drop():
    dp = pd.hagen_poiseuille(1.5e-3, 0.05, 1.0 * fluids.ULMIN_TO_M3S, D)
    assert dp / 100.0 == pytest.approx(5.09, abs=0.01)  # mbar


def test_dp_d_minus4():
    a = pd.hagen_poiseuille(1e-3, 0.05, 1e-11, D)
    b = pd.hagen_poiseuille(1e-3, 0.05, 1e-11, D / 2)
    assert b / a == pytest.approx(16.0)


def test_water_viscosity_5C_near_1p5mPas():
    mu = fluids.viscosity(P, T, "Water")
    assert mu == pytest.approx(1.5e-3, rel=0.05)


def test_gauge_to_abs():
    assert fluids.gauge_to_abs(0.0) == pytest.approx(101325.0)


def test_bretherton_thin_film():
    assert 0 < h.bretherton_film(D, 1e-3) < D / 2
