import math
import numpy as np
import pytest
from mh100.calculations import heat_transfer as ht, equilibrium as eq, crystal_growth as cg


def test_cyl_resistance_matches_formula():
    r = ht.r_cond_cyl(181.5e-6, 50e-6, 1.4, 0.05)
    assert r == pytest.approx(math.log(181.5 / 50) / (2 * math.pi * 1.4 * 0.05))


def test_coating_dominates_wall_resistance():
    r_si = ht.r_cond_cyl(181.5e-6, 50e-6, 1.4, 0.05)
    r_all = ht.wall_resistance(100e-6, 363e-6, 393e-6, 1.4, 0.15, 0.05)
    assert r_all > r_si


def test_equilibrium_interp_and_range_check():
    T = np.array([274.0, 279.0, 284.0])
    P = 1e5 * np.exp(np.array([2.0, 3.0, 4.0]))  # synthetic, test only
    m = eq.HydrateEquilibrium(T, P, source="synthetic-test")
    assert m.t_eq(P[1]) == pytest.approx(279.0)
    with pytest.raises(ValueError):
        m.t_eq(P[2] * 2)
    assert eq.subcooling(279.0, 276.0) == 3.0


def test_stoichiometry_limits():
    s = cg.stoich_summary(0.1e-6 / 60, 1e-9 / 60, 999.9)
    assert s["limiting"] == "methane"  # 1 uL/min water is in excess of 5.75 mol/mol for 0.1 sccm
    assert s["water_to_methane_ratio"] > cg.HYDRATION_NUMBER_SI
