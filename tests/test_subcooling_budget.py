"""Dedicated tests for subcooling_budget.py — the uncertainty budget that
underpins the MH-100 subcooling claims.

Each public function is tested against hand-calculated values and physical
constraints.  Cross-checks are run against the equilibrium and
fluid_temperature primitives so internal wiring is verified.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from mh100.cad.parameters import Params
from mh100.calculations import (
    equilibrium as eq,
    fluid_temperature as ft,
    subcooling_budget as sb,
)

P = Params.for_objective("10x")
BAR = 1e5


# =====================================================================
# model_error_stats  —  P2F cached curve vs published experiment
# =====================================================================
class TestModelErrorStats:
    """Verify the structure, counts and plausibility of model-vs-experiment
    residuals."""

    @pytest.fixture(scope="class")
    def stats(self):
        return sb.model_error_stats()

    def test_returns_both_datasets(self, stats):
        assert "boettger2016" in stats
        assert "chen2017_measured" in stats

    def test_boettger_count(self, stats):
        # Boettger 2016: 13 data points within the cached-curve range
        assert stats["boettger2016"]["n"] == 13

    def test_chen_count(self, stats):
        # Chen 2017 measured: 6 points
        assert stats["chen2017_measured"]["n"] == 6

    def test_dictionary_keys(self, stats):
        for ds in stats.values():
            assert set(ds.keys()) == {"n", "mean_K", "rms_K", "max_abs_K"}

    def test_rms_dominates_mean_magnitude(self, stats):
        """RMS >= |mean| by definition of RMS."""
        for ds in stats.values():
            assert ds["rms_K"] >= abs(ds["mean_K"]) - 1e-12

    def test_max_abs_dominates_rms(self, stats):
        """max|residual| >= RMS."""
        for ds in stats.values():
            assert ds["max_abs_K"] >= ds["rms_K"] - 1e-12

    def test_boettger_mean_positive_bias(self, stats):
        # Historical regression: Boettger mean ~ +0.17 K (model above experiment)
        assert stats["boettger2016"]["mean_K"] == pytest.approx(0.166, abs=0.02)

    def test_chen_near_zero_bias(self, stats):
        # Chen 2017 mean is near zero
        assert abs(stats["chen2017_measured"]["mean_K"]) < 0.10

    def test_both_rms_below_0p3_K(self, stats):
        """Model error should be well below the total uncertainty budget."""
        for ds in stats.values():
            assert ds["rms_K"] < 0.30

    def test_residuals_computed_against_cached_curve(self, stats):
        """Reproduce the Boettger residuals by hand from the CachedCurve and
        the boettger2016 table."""
        m = eq.CachedCurve()
        tab = eq.boettger2016()
        d = []
        for T, P_ in zip(tab.T, tab.P):
            if m.p_min <= P_ <= m.p_max:
                d.append(m.t_eq(P_) - T)
        d = np.array(d)
        assert len(d) == stats["boettger2016"]["n"]
        assert float(d.mean()) == pytest.approx(stats["boettger2016"]["mean_K"], abs=1e-10)
        assert float(np.sqrt((d**2).mean())) == pytest.approx(stats["boettger2016"]["rms_K"], abs=1e-10)


# =====================================================================
# dteq_dp_k_per_bar  —  equilibrium slope (numerical derivative)
# =====================================================================
class TestDteqDp:
    """The Clausius-Clapeyron slope dT_eq/dP must be positive and
    monotonically decreasing with pressure (for methane hydrate sI)."""

    def test_positive_at_operating_point(self):
        assert sb.dteq_dp_k_per_bar(50) > 0

    def test_monotonically_decreasing(self):
        pressures = [30, 40, 50, 60, 80]
        slopes = [sb.dteq_dp_k_per_bar(p) for p in pressures]
        for i in range(len(slopes) - 1):
            assert slopes[i] > slopes[i + 1], f"slope not decreasing at {pressures[i+1]} bar"

    def test_magnitude_at_50_bar(self):
        # Historical regression: ~0.199 K/bar at 50 bar
        assert sb.dteq_dp_k_per_bar(50) == pytest.approx(0.199, abs=0.005)

    def test_symmetric_finite_difference(self):
        """Verify the central-difference formula by comparing with an
        independent one-sided estimate."""
        m = eq.CachedCurve()
        p_bar, h = 50.0, 0.1
        one_sided = (m.t_eq((p_bar + h) * BAR) - m.t_eq(p_bar * BAR)) / (h)
        central = sb.dteq_dp_k_per_bar(p_bar, h_bar=h)
        # Central and one-sided should agree to ~O(h^2) for a smooth curve
        assert central == pytest.approx(one_sided, rel=0.05)

    def test_physical_order_of_magnitude(self):
        """dT_eq/dP for methane hydrate is roughly 0.1-0.4 K/bar across the
        experimental range."""
        for p in [30, 50, 80]:
            s = sb.dteq_dp_k_per_bar(p)
            assert 0.05 < s < 0.5, f"slope {s} K/bar at {p} bar outside physical range"


# =====================================================================
# rail_setpoint  —  inversion of T_rail from T_fluid target
# =====================================================================
class TestRailSetpoint:
    """rail_setpoint must invert the offset so that
    T_rail + offset(T_fluid) == T_fluid."""

    def test_closure_at_4C(self):
        t_target_k = 277.15  # 4 C
        offset_fn = lambda tf: ft.offset_wedge(P, 2e-6, t_fluid_k=tf)["offset_K"]
        t_rail = sb.rail_setpoint(P, t_target_k, offset_fn)
        # Rail + offset(target) must recover the target
        assert t_rail + offset_fn(t_target_k) == pytest.approx(t_target_k, abs=0.02)

    def test_rail_below_target(self):
        """Rail must be below the fluid target because offset > 0 (heat flows
        in from above)."""
        t_target_k = 278.15  # 5 C
        offset_fn = lambda tf: ft.offset_wedge(P, 2e-6, t_fluid_k=tf)["offset_K"]
        t_rail = sb.rail_setpoint(P, t_target_k, offset_fn)
        assert t_rail < t_target_k

    def test_matches_fluid_temperature_solver(self):
        """rail_setpoint delegates to ft.solve_rail_setpoint; verify the
        results agree."""
        t_target_k = 277.15
        offset_fn = lambda tf: ft.offset_wedge(P, 2e-6, t_fluid_k=tf)["offset_K"]
        via_sb = sb.rail_setpoint(P, t_target_k, offset_fn)
        via_ft = ft.solve_rail_setpoint(offset_fn, t_target_k)
        assert via_sb == pytest.approx(via_ft, abs=1e-10)

    def test_different_offsets_give_different_rails(self):
        """A larger offset pushes the rail further below the target."""
        t_target_k = 277.15
        small = lambda tf: 0.1   # 0.1 K constant offset
        large = lambda tf: 0.5   # 0.5 K constant offset
        r_small = sb.rail_setpoint(P, t_target_k, small)
        r_large = sb.rail_setpoint(P, t_target_k, large)
        assert r_large < r_small


# =====================================================================
# uncertainty_budget  —  the core RSS of 6 components
# =====================================================================
class TestUncertaintyBudget:
    """Verify component formulas, RSS algebra, and physical bounds."""

    @pytest.fixture()
    def default_budget(self):
        return sb.uncertainty_budget(50, 0.3)

    def test_contains_six_components_plus_rss(self, default_budget):
        assert len(default_budget) == 7
        assert "RSS" in default_budget

    def test_rss_is_root_sum_square(self, default_budget):
        comp = {k: v for k, v in default_budget.items() if k != "RSS"}
        expected = math.sqrt(sum(v**2 for v in comp.values()))
        assert default_budget["RSS"] == pytest.approx(expected, rel=1e-12)

    def test_offset_sigma_passthrough(self, default_budget):
        assert default_budget["offset (contact/seating, MC sigma)"] == 0.3

    def test_pt100_class_a_formula(self):
        """IEC 60751 class A: ±(0.15 + 0.002|T|), uniform -> /sqrt(3)."""
        t_rail_c = 5.0
        u = sb.uncertainty_budget(50, 0.1, t_rail_c=t_rail_c)
        expected = (0.15 + 0.002 * abs(t_rail_c)) / math.sqrt(3)
        assert u["rail sensor (PT100 class A, uniform)"] == pytest.approx(expected, abs=1e-10)

    def test_pt100_custom_bound(self):
        """When pt100_bound_k is supplied, it replaces the IEC formula."""
        u = sb.uncertainty_budget(50, 0.1, pt100_bound_k=0.5)
        assert u["rail sensor (PT100 class A, uniform)"] == pytest.approx(0.5 / math.sqrt(3), abs=1e-10)

    def test_controller_sigma_passthrough(self):
        u = sb.uncertainty_budget(50, 0.1, control_sigma_k=0.25)
        assert u["controller regulation (ASSUMED)"] == 0.25

    def test_axial_uniform_formula(self):
        """Axial span uniform: span / sqrt(12)."""
        span = 0.09
        u = sb.uncertainty_budget(50, 0.1, axial_span_k=span)
        assert u["axial non-uniformity over the visible length (uniform)"] == pytest.approx(span / math.sqrt(12), abs=1e-12)

    def test_pressure_term_uses_dteq_dp(self):
        """pressure component = |dT_eq/dP| * pressure_bound / sqrt(3)."""
        p_bar = 50
        bound = 1.035
        u = sb.uncertainty_budget(p_bar, 0.1, pressure_bound_bar=bound)
        expected = abs(sb.dteq_dp_k_per_bar(p_bar)) * bound / math.sqrt(3)
        assert u["pressure reading x dT_eq/dP (uniform)"] == pytest.approx(expected, abs=1e-10)

    def test_model_sigma_default_uses_pooled_rms(self):
        """Default model sigma = sqrt(0.5 * (rms_boettger^2 + rms_chen^2))."""
        st = sb.model_error_stats()
        expected = math.sqrt(0.5 * (st["boettger2016"]["rms_K"]**2 + st["chen2017_measured"]["rms_K"]**2))
        u = sb.uncertainty_budget(50, 0.1)
        assert u["equilibrium model vs experiment (RMS)"] == pytest.approx(expected, abs=1e-10)

    def test_model_sigma_custom(self):
        u = sb.uncertainty_budget(50, 0.1, model_sigma_k=0.42)
        assert u["equilibrium model vs experiment (RMS)"] == 0.42

    def test_all_components_non_negative(self, default_budget):
        for v in default_budget.values():
            assert v >= 0

    def test_rss_at_design_point(self, default_budget):
        # Historical regression at 50 bar, offset_sigma=0.3
        assert default_budget["RSS"] == pytest.approx(0.392, abs=0.005)

    def test_offset_dominates_at_large_sigma(self):
        """When offset sigma is large, it should be the biggest contributor."""
        u = sb.uncertainty_budget(50, 1.0)
        comp = {k: v for k, v in u.items() if k != "RSS"}
        assert max(comp, key=comp.get) == "offset (contact/seating, MC sigma)"

    def test_rss_increases_with_offset_sigma(self):
        u1 = sb.uncertainty_budget(50, 0.1)
        u2 = sb.uncertainty_budget(50, 0.5)
        assert u2["RSS"] > u1["RSS"]

    def test_higher_pressure_reduces_pressure_term(self):
        """dT_eq/dP decreases with P, so pressure contribution shrinks."""
        u30 = sb.uncertainty_budget(30, 0.1)
        u80 = sb.uncertainty_budget(80, 0.1)
        assert u30["pressure reading x dT_eq/dP (uniform)"] > u80["pressure reading x dT_eq/dP (uniform)"]

    def test_zero_offset_sigma(self):
        """Budget still works with zero offset (hypothetical perfect contact)."""
        u = sb.uncertainty_budget(50, 0.0)
        assert u["offset (contact/seating, MC sigma)"] == 0.0
        assert u["RSS"] > 0  # other terms are still non-zero
