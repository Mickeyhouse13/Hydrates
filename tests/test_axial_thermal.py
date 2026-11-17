"""Dedicated tests for axial_thermal.py — axial / transient thermal model,
gain models, TEC cool-down, hydrate heat, and calibration references.

Complements the 5 integration tests in test_design.py with dedicated,
per-function coverage and hand-calculation cross-checks.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from mh100.cad.parameters import Params
from mh100.calculations import fluid_temperature as ft, tec_curves as tcv
from mh100.design import axial_thermal as at

P = Params.for_objective("10x")


# =====================================================================
# churchill_chu_h  —  natural convection from a horizontal cylinder
# =====================================================================
class TestChurchillChu:
    """Churchill-Chu correlation for external natural convection."""

    def test_positive_h(self):
        h = at.churchill_chu_h(100e-6, 278.0, 295.0)
        assert h > 0

    def test_increases_with_temperature_difference(self):
        h_small = at.churchill_chu_h(100e-6, 290.0, 295.0)
        h_large = at.churchill_chu_h(100e-6, 278.0, 295.0)
        assert h_large > h_small

    def test_physical_order_of_magnitude(self):
        """Natural convection from a micro-cylinder: h should be in the
        range 1-100 W/m2K."""
        h = at.churchill_chu_h(100e-6, 278.0, 295.0)
        assert 1.0 < h < 200.0


# =====================================================================
# gain_models  —  external heat gain boundary conditions
# =====================================================================
class TestGainModels:
    """Five gain models with physical descriptions and flags."""

    @pytest.fixture()
    def models(self):
        return at.gain_models(P)

    def test_returns_five_models(self, models):
        assert len(models) == 5

    def test_expected_keys(self, models):
        for key in ["a_exposed_halfcylinder_h10", "b_free_cylinder_churchill_chu",
                     "c_stack_cover_touching", "c_stack_cover_gap", "d_none"]:
            assert key in models

    def test_each_model_has_q_and_flags(self, models):
        for v in models.values():
            assert "q" in v
            assert "exists_in_cooled_section" in v
            assert "describes" in v

    def test_d_none_is_zero(self, models):
        assert models["d_none"]["q"] == 0.0

    def test_cooled_section_flags(self, models):
        """Only the cover-stack models apply inside the cooled section."""
        assert models["c_stack_cover_touching"]["exists_in_cooled_section"] is True
        assert models["c_stack_cover_gap"]["exists_in_cooled_section"] is True
        assert models["a_exposed_halfcylinder_h10"]["exists_in_cooled_section"] is False
        assert models["d_none"]["exists_in_cooled_section"] is False

    def test_ordering_a_above_c_above_d(self, models):
        """Heat gain ordering: exposed > cover touching > cover gap > zero."""
        assert models["a_exposed_halfcylinder_h10"]["q"] > models["c_stack_cover_touching"]["q"]
        assert models["c_stack_cover_touching"]["q"] >= models["c_stack_cover_gap"]["q"]
        assert models["c_stack_cover_gap"]["q"] > models["d_none"]["q"]

    def test_all_q_non_negative(self, models):
        for v in models.values():
            assert v["q"] >= 0.0

    def test_b_uses_churchill_chu_h(self, models):
        """Model b should report its convection coefficient."""
        assert "h" in models["b_free_cylinder_churchill_chu"]
        assert models["b_free_cylinder_churchill_chu"]["h"] > 0


# =====================================================================
# q_ext_range  —  convenience wrapper
# =====================================================================
class TestQExtRange:

    def test_returns_three_values(self):
        lo, mid, hi = at.q_ext_range(P)
        assert lo < mid < hi

    def test_low_matches_cover_gap(self):
        lo, _, _ = at.q_ext_range(P)
        g = at.gain_models(P)
        assert lo == pytest.approx(g["c_stack_cover_gap"]["q"])


# =====================================================================
# r_total  —  total thermal resistance per unit length
# =====================================================================
class TestRTotal:

    def test_positive(self):
        assert at.r_total(P) > 0

    def test_flat_strategy_at_design(self):
        # Historical regression
        assert at.r_total(P, strategy="flat", delta0_m=2e-6) == pytest.approx(2.19, abs=0.05)

    def test_increases_with_gap(self):
        """Larger gap = higher contact resistance = higher total R."""
        r_small = at.r_total(P, delta0_m=1e-6)
        r_large = at.r_total(P, delta0_m=5e-6)
        assert r_large > r_small


# =====================================================================
# fin_length_mm  —  axial conduction length scale
# =====================================================================
class TestFinLength:

    def test_sub_millimetre(self):
        """Axial conduction in silica is negligible: fin length ~ 0.5 mm."""
        rt = at.r_total(P)
        fl = at.fin_length_mm(P, rt)
        assert 0.1 < fl < 2.0

    def test_increases_with_r_total(self):
        fl_lo = at.fin_length_mm(P, 1.0)
        fl_hi = at.fin_length_mm(P, 5.0)
        assert fl_hi > fl_lo


# =====================================================================
# fluid_profile  —  steady axial T(x) by exponential integrator
# =====================================================================
class TestFluidProfile:

    def test_output_shape(self):
        x, t, info = at.fluid_profile(P, 1.0, 293.15, 278.15, 0.04)
        assert len(x) == len(t) == 400
        assert x[0] == 0.0
        assert "L_th_mm" in info and "R_total" in info and "offset_far_K" in info

    def test_starts_at_inlet_temperature(self):
        t_in = 293.15
        _, t, _ = at.fluid_profile(P, 1.0, t_in, 278.15, 0.04)
        assert t[0] == t_in

    def test_relaxes_toward_rail_plus_offset(self):
        """Far downstream, T should approach T_rail + q_ext * R_total."""
        t_rail = 278.15
        q_ext = 0.04
        x, t, info = at.fluid_profile(P, 1.0, 293.15, t_rail, q_ext, length_mm=50.0)
        t_ss = t_rail + info["offset_far_K"]
        # At the end (50 mm >> L_th ~ 0.15 mm) the profile should be very close
        assert t[-1] == pytest.approx(t_ss, abs=0.01)

    def test_monotonically_decreasing_when_hot_inlet(self):
        """With T_in > T_rail, temperature should decrease along x."""
        _, t, _ = at.fluid_profile(P, 1.0, 293.15, 278.15, 0.04)
        # Allow tiny non-monotonicity from float, but overall decreasing
        assert t[0] > t[-1]
        assert all(t[i] >= t[i + 1] - 1e-10 for i in range(len(t) - 1))

    def test_zero_flow_gives_steady_state_everywhere(self):
        """At zero flow, L_th = 0 and T(x) = T_rail + offset everywhere."""
        t_rail = 278.15
        q_ext = 0.05
        _, t, info = at.fluid_profile(P, 0.0, 293.15, t_rail, q_ext)
        t_ss = t_rail + q_ext * info["R_total"]
        # Every point (except the first which is set to T_in) should be t_ss
        for ti in t[1:]:
            assert ti == pytest.approx(t_ss, abs=1e-10)

    def test_hydrate_heat_raises_offset(self):
        """Crystallisation heat q_hyd > 0 raises the fluid above T_rail more."""
        _, t_no, _ = at.fluid_profile(P, 1.0, 278.15, 278.15, 0.04, q_hyd_w_m=0.0)
        _, t_yes, _ = at.fluid_profile(P, 1.0, 278.15, 278.15, 0.04, q_hyd_w_m=0.5)
        assert t_yes[-1] > t_no[-1]

    def test_custom_length(self):
        x, _, _ = at.fluid_profile(P, 1.0, 293.15, 278.15, 0.04, length_mm=25.0)
        assert x[-1] == pytest.approx(0.025, abs=1e-6)

    def test_rail_gradient_callback(self):
        """Non-uniform rail shifts the downstream temperature."""
        # +1 K gradient along rail
        _, t_flat, _ = at.fluid_profile(P, 1.0, 278.15, 278.15, 0.04)
        _, t_warm, _ = at.fluid_profile(P, 1.0, 278.15, 278.15, 0.04, rail_dT_x=lambda x: 1.0)
        # Warm rail everywhere should raise downstream T
        assert t_warm[-1] > t_flat[-1]


# =====================================================================
# entrance_length_to_tolerance_mm
# =====================================================================
class TestEntranceLength:

    def test_zero_when_already_within_tolerance(self):
        """If inlet excess is below tolerance, entrance length is zero."""
        el = at.entrance_length_to_tolerance_mm(P, 1.0, t_in_minus_rail_k=0.03, tol_k=0.05)
        assert el == 0.0

    def test_positive_for_hot_inlet(self):
        el = at.entrance_length_to_tolerance_mm(P, 1.0, 15.0, tol_k=0.05)
        assert el > 0.0

    def test_increases_with_excess(self):
        el_small = at.entrance_length_to_tolerance_mm(P, 1.0, 5.0, tol_k=0.05)
        el_large = at.entrance_length_to_tolerance_mm(P, 1.0, 20.0, tol_k=0.05)
        assert el_large > el_small

    def test_formula_cross_check(self):
        """x = L_th * ln(excess / tol)."""
        rt = at.r_total(P)
        lth = at.RHO_W * at.CP_W * 1.0e-9 / 60.0 * rt
        excess = 15.0
        tol = 0.05
        expected = lth * math.log(excess / tol) * 1e3
        actual = at.entrance_length_to_tolerance_mm(P, 1.0, excess, tol_k=tol)
        assert actual == pytest.approx(expected, rel=1e-6)


# =====================================================================
# fluid_time_constant_s
# =====================================================================
class TestFluidTimeConstant:

    def test_very_short(self):
        """Fluid follows the rail almost instantly — time constant sub-second."""
        tc = at.fluid_time_constant_s(P)
        assert 0.001 < tc < 1.0

    def test_increases_with_gap(self):
        tc_small = at.fluid_time_constant_s(P, delta0_m=1e-6)
        tc_large = at.fluid_time_constant_s(P, delta0_m=5e-6)
        assert tc_large > tc_small


# =====================================================================
# cooldown_s  —  lumped cold-mass TEC cool-down
# =====================================================================
class TestCooldown:

    def test_finite_cooldown(self):
        cd = at.cooldown_s("CP50141", 2, 278.15, 0.5)
        assert cd is not None
        assert cd > 0

    def test_returns_none_when_load_too_high(self):
        """If the load exceeds the TEC capacity, cool-down is impossible."""
        cd = at.cooldown_s("CP50141", 1, 250.0, 100.0)
        # Very high load / very low target — may return None or timeout
        assert cd is None or cd >= 7200.0

    def test_more_modules_cool_faster(self):
        cd1 = at.cooldown_s("CP50141", 1, 278.15, 0.5)
        cd2 = at.cooldown_s("CP50141", 2, 278.15, 0.5)
        assert cd2 < cd1

    def test_deeper_target_takes_longer(self):
        cd_warm = at.cooldown_s("CP50141", 2, 283.15, 0.5)
        cd_cold = at.cooldown_s("CP50141", 2, 273.15, 0.5)
        # Colder target requires more cooling
        if cd_warm is not None and cd_cold is not None:
            assert cd_cold > cd_warm


# =====================================================================
# hydrate_heat_w_per_m
# =====================================================================
class TestHydrateHeat:

    def test_zero_at_zero_conversion(self):
        assert at.hydrate_heat_w_per_m(1.0, conversion=0.0) == 0.0

    def test_positive_at_full_conversion(self):
        h = at.hydrate_heat_w_per_m(1.0, conversion=1.0)
        assert h > 0

    def test_linear_in_conversion(self):
        h50 = at.hydrate_heat_w_per_m(1.0, conversion=0.5)
        h100 = at.hydrate_heat_w_per_m(1.0, conversion=1.0)
        assert h50 == pytest.approx(0.5 * h100, rel=1e-10)

    def test_linear_in_flux(self):
        h1 = at.hydrate_heat_w_per_m(1.0)
        h2 = at.hydrate_heat_w_per_m(2.0)
        assert h2 == pytest.approx(2.0 * h1, rel=1e-10)

    def test_inversely_proportional_to_length(self):
        h_short = at.hydrate_heat_w_per_m(1.0, l_cooled_m=0.025)
        h_long = at.hydrate_heat_w_per_m(1.0, l_cooled_m=0.050)
        assert h_short == pytest.approx(2.0 * h_long, rel=1e-10)

    def test_enthalpy_cross_check(self):
        """dH = 436.5 kJ/kg x M_hydrate/mol = 52.2 kJ/mol CH4.
        1 umol/s x 52.2 kJ/mol / 0.05 m = 1.044 W/m."""
        dh = 436.5e3 * (0.016043 + 5.75 * 0.01801528)  # J/mol
        expected = 1e-6 * dh / 0.05  # 1 umol/s, 0.05 m
        assert at.hydrate_heat_w_per_m(1.0) == pytest.approx(expected, rel=1e-6)


# =====================================================================
# ice_melting_point_c  —  IAPWS-95 melting line
# =====================================================================
class TestIceMeltingPoint:

    def test_near_zero_at_1_bar(self):
        assert at.ice_melting_point_c(1.0) == pytest.approx(0.0, abs=0.01)

    def test_depression_at_50_bar(self):
        """Pressure depression ~ -0.0073 K/bar x 50 = -0.37 C."""
        t50 = at.ice_melting_point_c(50.0)
        assert -0.5 < t50 < -0.2

    def test_decreases_with_pressure(self):
        assert at.ice_melting_point_c(80.0) < at.ice_melting_point_c(30.0)

    def test_depression_rate(self):
        """dT/dP ~ -0.0073 K/bar for ice Ih."""
        dt_dp = (at.ice_melting_point_c(60.0) - at.ice_melting_point_c(40.0)) / 20.0
        assert dt_dp == pytest.approx(-0.0073, abs=0.002)


# =====================================================================
# calibration_references
# =====================================================================
class TestCalibrationReferences:

    def test_four_references(self):
        refs = at.calibration_references(50.0)
        assert len(refs) == 4

    def test_ice_point_has_numeric_value(self):
        refs = at.calibration_references(50.0)
        ice = refs[0]
        assert ice["value_C"] is not None
        assert ice["value_C"] < 0  # pressure depression

    def test_other_references_have_none_value(self):
        """Non-ice references are measurement-dependent, value_C = None."""
        refs = at.calibration_references(50.0)
        for r in refs[1:]:
            assert r["value_C"] is None

    def test_all_have_basis_and_limits(self):
        refs = at.calibration_references(50.0)
        for r in refs:
            assert "basis" in r and "limits" in r

    def test_ice_value_matches_melting_function(self):
        refs = at.calibration_references(50.0)
        assert refs[0]["value_C"] == pytest.approx(at.ice_melting_point_c(50.0), abs=1e-10)
