"""Tests for the nucleation hazard module.

Coverage:
    - Constants and thermodynamic consistency
    - Supersaturation from subcooling (Clausius-Clapeyron)
    - Supersaturation from concentration
    - Critical barrier ΔG* and critical radius r*
    - CNT nucleation rate J
    - Axial hazard integral and survival probability
    - Induction time estimate
    - Sensitivity diagnostic
    - Physical bounds and limiting cases
    - Coupling readiness (interface compatibility)
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from mh100.calculations.nucleation_hazard import (
    KB, NA, R_GAS, DH_HYD, V_HYD, N_HYD, SIGMA_SL, J0_DEFAULT,
    supersaturation_from_subcooling,
    supersaturation_from_concentration,
    critical_barrier_J,
    critical_radius_m,
    nucleation_rate,
    axial_nucleation_hazard,
    induction_time_estimate,
    sensitivity_to_sigma_sl,
    NucleationResult,
)


# ═══════════════════════════════════════════════════════════════ Constants


class TestConstants:
    """Verify physical constants and hydrate parameters."""

    def test_boltzmann(self):
        assert KB == pytest.approx(1.380649e-23, rel=1e-6)

    def test_avogadro(self):
        assert NA == pytest.approx(6.02214076e23, rel=1e-8)

    def test_gas_constant_consistency(self):
        """R = kB × NA."""
        assert R_GAS == pytest.approx(KB * NA, rel=1e-10)

    def test_gas_constant_value(self):
        assert R_GAS == pytest.approx(8.314, rel=1e-3)

    def test_hydration_number(self):
        assert N_HYD == 5.75

    def test_sigma_sl_in_literature_range(self):
        """σ_sl should be within the Kashchiev-Firoozabadi range."""
        assert 0.010 <= SIGMA_SL <= 0.040

    def test_dh_hyd_order_of_magnitude(self):
        """ΔH_hyd ≈ 50-55 kJ/mol CH₄."""
        assert 45e3 < DH_HYD < 60e3

    def test_v_hyd_order_of_magnitude(self):
        """Molecular volume ~ 10⁻²⁸ m³."""
        assert 1e-29 < V_HYD < 1e-27


# ═══════════════════════════════════════════════════════════════ Supersaturation


class TestSupersaturationFromSubcooling:
    """Test the Clausius-Clapeyron supersaturation."""

    @pytest.fixture(scope="class")
    def t_eq(self):
        return 279.72  # T_eq at 50 bar

    def test_zero_subcooling(self, t_eq):
        assert supersaturation_from_subcooling(0.0, t_eq) == 0.0

    def test_negative_subcooling_returns_zero(self, t_eq):
        """Above equilibrium → no driving force."""
        assert supersaturation_from_subcooling(-2.0, t_eq) == 0.0

    def test_positive_subcooling_positive_sigma(self, t_eq):
        sigma = supersaturation_from_subcooling(1.57, t_eq)
        assert sigma > 0

    def test_design_point_value(self, t_eq):
        """ΔT=1.57 K → σ ≈ ΔH ΔT / (R T²) ≈ 52200×1.57/(8.314×279.72²) ≈ 0.126."""
        sigma = supersaturation_from_subcooling(1.57, t_eq)
        expected = DH_HYD * 1.57 / (R_GAS * t_eq**2)
        assert sigma == pytest.approx(expected, rel=1e-10)

    def test_monotonic_in_subcooling(self, t_eq):
        """Higher subcooling → higher supersaturation."""
        s1 = supersaturation_from_subcooling(1.0, t_eq)
        s2 = supersaturation_from_subcooling(5.0, t_eq)
        s3 = supersaturation_from_subcooling(10.0, t_eq)
        assert s1 < s2 < s3

    def test_linear_in_subcooling(self, t_eq):
        """σ ∝ ΔT at fixed T_eq."""
        s1 = supersaturation_from_subcooling(2.0, t_eq)
        s2 = supersaturation_from_subcooling(4.0, t_eq)
        assert s2 == pytest.approx(2.0 * s1, rel=1e-10)

    def test_decreases_with_teq(self):
        """σ ∝ 1/T_eq² at fixed ΔT."""
        dT = 5.0
        s1 = supersaturation_from_subcooling(dT, 280.0)
        s2 = supersaturation_from_subcooling(dT, 300.0)
        assert s1 > s2  # lower T_eq → higher σ for same ΔT


class TestSupersaturationFromConcentration:
    """Test the concentration-based supersaturation."""

    def test_equal_concentrations(self):
        assert supersaturation_from_concentration(50.0, 50.0) == 0.0

    def test_below_equilibrium(self):
        assert supersaturation_from_concentration(30.0, 50.0) == 0.0

    def test_supersaturated(self):
        sigma = supersaturation_from_concentration(100.0, 50.0)
        assert sigma == pytest.approx(math.log(2.0), rel=1e-10)

    def test_zero_concentration(self):
        assert supersaturation_from_concentration(0.0, 50.0) == 0.0

    def test_zero_equilibrium(self):
        assert supersaturation_from_concentration(50.0, 0.0) == 0.0

    def test_negative_values(self):
        assert supersaturation_from_concentration(-10.0, 50.0) == 0.0

    def test_large_ratio(self):
        sigma = supersaturation_from_concentration(1000.0, 10.0)
        assert sigma == pytest.approx(math.log(100.0), rel=1e-10)


# ═══════════════════════════════════════════════════════════════ CNT barrier


class TestCriticalBarrier:
    """Test ΔG* calculation."""

    def test_zero_supersaturation(self):
        assert critical_barrier_J(0.0, 280.0) == float("inf")

    def test_negative_supersaturation(self):
        assert critical_barrier_J(-0.1, 280.0) == float("inf")

    def test_positive_finite(self):
        dG = critical_barrier_J(0.5, 280.0)
        assert 0 < dG < float("inf")

    def test_sigma_sl_cubed_scaling(self):
        """ΔG* ∝ σ_sl³ at fixed supersaturation and T."""
        dG1 = critical_barrier_J(0.5, 280.0, sigma_sl=0.010)
        dG2 = critical_barrier_J(0.5, 280.0, sigma_sl=0.020)
        ratio = dG2 / dG1
        assert ratio == pytest.approx(8.0, rel=1e-10)  # (0.020/0.010)³ = 8

    def test_supersaturation_squared_scaling(self):
        """ΔG* ∝ 1/σ² at fixed T and σ_sl."""
        dG1 = critical_barrier_J(0.5, 280.0)
        dG2 = critical_barrier_J(1.0, 280.0)
        ratio = dG1 / dG2
        assert ratio == pytest.approx(4.0, rel=1e-10)  # (1.0/0.5)² = 4

    def test_decreases_with_supersaturation(self):
        """Higher supersaturation → lower barrier."""
        dG1 = critical_barrier_J(0.1, 280.0)
        dG2 = critical_barrier_J(1.0, 280.0)
        assert dG2 < dG1

    def test_analytical_formula(self):
        """Direct check against the formula."""
        sigma = 0.5
        T = 280.0
        expected = 16 * math.pi * SIGMA_SL**3 * V_HYD**2 / (3 * (KB * T * sigma)**2)
        assert critical_barrier_J(sigma, T) == pytest.approx(expected, rel=1e-12)

    def test_design_point_barrier_very_large(self):
        """At ΔT=1.57 K, σ_sl=0.020, the barrier should be >> kBT."""
        sigma = supersaturation_from_subcooling(1.57, 279.72)
        dG = critical_barrier_J(sigma, 278.15)
        kBT = KB * 278.15
        assert dG / kBT > 1000  # barrier is thousands of kBT


class TestCriticalRadius:
    """Test r* calculation."""

    def test_zero_supersaturation(self):
        assert critical_radius_m(0.0, 280.0) == float("inf")

    def test_positive_finite(self):
        r = critical_radius_m(0.5, 280.0)
        assert 0 < r < float("inf")

    def test_inversely_proportional_to_sigma(self):
        """r* ∝ 1/σ."""
        r1 = critical_radius_m(0.5, 280.0)
        r2 = critical_radius_m(1.0, 280.0)
        assert r1 / r2 == pytest.approx(2.0, rel=1e-10)

    def test_nanometre_scale(self):
        """At moderate supersaturation, r* should be nanometre-scale."""
        r = critical_radius_m(0.5, 280.0)
        assert 1e-10 < r < 1e-6  # sub-micron

    def test_analytical_formula(self):
        sigma = 0.5
        T = 280.0
        expected = 2 * SIGMA_SL * V_HYD / (KB * T * sigma)
        assert critical_radius_m(sigma, T) == pytest.approx(expected, rel=1e-12)


# ═══════════════════════════════════════════════════════════════ Nucleation rate


class TestNucleationRate:
    """Test J = J0 exp(−ΔG*/kBT)."""

    def test_zero_supersaturation(self):
        assert nucleation_rate(0.0, 280.0) == 0.0

    def test_negative_supersaturation(self):
        assert nucleation_rate(-0.1, 280.0) == 0.0

    def test_positive_rate_at_low_barrier(self):
        """With σ_sl low enough that ΔG*/kBT < 100, J should be finite."""
        sigma = supersaturation_from_subcooling(10.0, 279.72)
        J = nucleation_rate(sigma, 269.72, sigma_sl=0.010)
        assert J > 0

    def test_bounded_by_J0(self):
        """J ≤ J0 always (exponential factor ≤ 1)."""
        sigma = supersaturation_from_subcooling(10.0, 279.72)
        J = nucleation_rate(sigma, 269.72, J0=1e30, sigma_sl=0.005)
        assert J <= 1e30

    def test_monotonic_in_supersaturation(self):
        """Higher σ → lower barrier → higher J."""
        J1 = nucleation_rate(0.5, 280.0, sigma_sl=0.005)
        J2 = nucleation_rate(1.0, 280.0, sigma_sl=0.005)
        assert J2 >= J1

    def test_exponential_sensitivity_to_sigma_sl(self):
        """Halving σ_sl should change J by many orders of magnitude."""
        sigma = supersaturation_from_subcooling(10.0, 279.72)
        T_K = 269.72
        J1 = nucleation_rate(sigma, T_K, sigma_sl=0.010)
        J2 = nucleation_rate(sigma, T_K, sigma_sl=0.005)
        # J2 should be much larger than J1 (lower barrier)
        if J1 > 0 and J2 > 0:
            assert math.log10(J2) - math.log10(J1) > 5

    def test_consistent_with_barrier(self):
        """J = J0 exp(−ΔG*/kBT) explicit check."""
        sigma = 0.8
        T = 275.0
        J0 = 1e25
        sl = 0.008
        dG = critical_barrier_J(sigma, T, sigma_sl=sl)
        expected = J0 * math.exp(-dG / (KB * T))
        actual = nucleation_rate(sigma, T, J0=J0, sigma_sl=sl)
        assert actual == pytest.approx(expected, rel=1e-6)

    def test_underflow_guard(self):
        """Very large barrier should return 0, not raise."""
        # Default σ_sl at tiny supersaturation → huge barrier
        J = nucleation_rate(0.001, 280.0)
        assert J == 0.0


# ═══════════════════════════════════════════════════════════════ Axial hazard


class TestAxialNucleationHazard:
    """Test the axial integration of nucleation hazard."""

    @pytest.fixture(scope="class")
    def uniform_case(self):
        """Uniform-T case with finite J (low σ_sl)."""
        T_eq = 279.72
        dT = 10.0
        T_K = T_eq - dT
        x = np.linspace(0, 0.05, 200)
        T_profile = np.full_like(x, T_K)
        V_elem = 1e-13
        u_liq = 2.12e-3
        return axial_nucleation_hazard(
            x, T_profile, T_eq, V_elem, u_liq, sigma_sl=0.010
        )

    def test_returns_namedtuple(self, uniform_case):
        assert isinstance(uniform_case, NucleationResult)

    def test_array_lengths(self, uniform_case):
        n = len(uniform_case.x_m)
        assert len(uniform_case.J_m3s) == n
        assert len(uniform_case.sigma_driving) == n
        assert len(uniform_case.dG_star_J) == n
        assert len(uniform_case.r_star_m) == n
        assert len(uniform_case.cumulative_hazard) == n
        assert len(uniform_case.P_nucleation) == n
        assert len(uniform_case.dG_star_over_kT) == n

    def test_cumulative_hazard_monotonic(self, uniform_case):
        """Λ(x) must be non-decreasing."""
        diffs = np.diff(uniform_case.cumulative_hazard)
        assert np.all(diffs >= -1e-30)

    def test_cumulative_hazard_starts_at_zero(self, uniform_case):
        assert uniform_case.cumulative_hazard[0] == 0.0

    def test_p_nuc_bounded(self, uniform_case):
        """0 ≤ P(x) ≤ 1."""
        assert np.all(uniform_case.P_nucleation >= 0)
        assert np.all(uniform_case.P_nucleation <= 1.0)

    def test_p_nuc_monotonic(self, uniform_case):
        """P(x) must be non-decreasing."""
        diffs = np.diff(uniform_case.P_nucleation)
        assert np.all(diffs >= -1e-15)

    def test_p_nuc_zero_at_inlet(self, uniform_case):
        assert uniform_case.P_nucleation[0] == 0.0

    def test_status_dict_present(self, uniform_case):
        assert "CNT" in uniform_case.status
        assert "sigma_sl" in uniform_case.status
        assert "J0" in uniform_case.status

    def test_uniform_J_gives_linear_hazard(self):
        """Uniform conditions → J constant → Λ linear in x."""
        T_eq = 279.72
        T_K = 269.72
        x = np.linspace(0, 0.05, 500)
        T_profile = np.full_like(x, T_K)
        res = axial_nucleation_hazard(
            x, T_profile, T_eq, 1e-13, 2.12e-3, sigma_sl=0.010
        )
        # With constant J, Λ(x) = J * V_elem / u * x  → linear
        # Check R² of linear fit
        if res.cumulative_hazard[-1] > 0:
            coeffs = np.polyfit(x, res.cumulative_hazard, 1)
            fitted = np.polyval(coeffs, x)
            ss_res = np.sum((res.cumulative_hazard - fitted)**2)
            ss_tot = np.sum((res.cumulative_hazard - res.cumulative_hazard.mean())**2)
            r_squared = 1 - ss_res / ss_tot if ss_tot > 0 else 1.0
            assert r_squared > 0.9999

    def test_no_subcooling_no_nucleation(self):
        """T(x) = T_eq everywhere → ΔT_sub = 0 → J = 0 → Λ = 0."""
        T_eq = 279.72
        x = np.linspace(0, 0.05, 50)
        T_profile = np.full_like(x, T_eq)
        res = axial_nucleation_hazard(x, T_profile, T_eq, 1e-13, 2.12e-3)
        assert np.all(res.J_m3s == 0.0)
        assert np.all(res.cumulative_hazard == 0.0)
        assert np.all(res.P_nucleation == 0.0)

    def test_above_equilibrium_no_nucleation(self):
        """T(x) > T_eq → no subcooling → J = 0."""
        T_eq = 279.72
        x = np.linspace(0, 0.05, 50)
        T_profile = np.full_like(x, T_eq + 5.0)  # above eq
        res = axial_nucleation_hazard(x, T_profile, T_eq, 1e-13, 2.12e-3)
        assert np.all(res.J_m3s == 0.0)

    def test_varying_temperature_profile(self):
        """Non-uniform T → non-uniform J."""
        T_eq = 279.72
        x = np.linspace(0, 0.05, 100)
        # Linear T ramp from T_eq to T_eq − 10 K
        T_profile = T_eq - (10.0 * x / 0.05)
        res = axial_nucleation_hazard(
            x, T_profile, T_eq, 1e-13, 2.12e-3, sigma_sl=0.010
        )
        # J should increase along the capillary as subcooling increases
        # (at least in the region where J becomes finite)
        # J at inlet should be 0 (ΔT=0) and increase
        assert res.J_m3s[0] == 0.0
        # At the end, with 10K subcooling and σ_sl=0.010, J should be finite
        assert res.J_m3s[-1] > 0

    def test_negative_velocity_raises(self):
        x = np.linspace(0, 0.05, 10)
        T = np.full(10, 275.0)
        with pytest.raises(ValueError, match="u_liq_ms must be positive"):
            axial_nucleation_hazard(x, T, 280.0, 1e-13, -1.0)

    def test_mismatched_lengths_raises(self):
        x = np.linspace(0, 0.05, 10)
        T = np.full(5, 275.0)  # wrong length
        with pytest.raises(ValueError, match="T_K length"):
            axial_nucleation_hazard(x, T, 280.0, 1e-13, 1.0)

    def test_concentration_mode(self):
        """When C(x) and C_eq provided, uses concentration-based σ."""
        T_eq = 279.72
        x = np.linspace(0, 0.05, 50)
        T_profile = np.full_like(x, 275.0)
        C_eq = 50.0
        C_profile = np.full_like(x, 100.0)  # C/C_eq = 2 → σ = ln(2)
        res = axial_nucleation_hazard(
            x, T_profile, T_eq, 1e-13, 2.12e-3,
            C_mol_m3=C_profile, C_eq_mol_m3=C_eq, sigma_sl=0.005
        )
        expected_sigma = math.log(2.0)
        assert res.sigma_driving[0] == pytest.approx(expected_sigma, rel=1e-10)
        assert res.status["driving_force"] == "from concentration"

    def test_subcooling_mode_flag(self):
        """Default (no C) → subcooling mode."""
        x = np.linspace(0, 0.05, 10)
        T = np.full(10, 275.0)
        res = axial_nucleation_hazard(x, T, 280.0, 1e-13, 1.0)
        assert res.status["driving_force"] == "from subcooling"

    def test_c_without_ceq_raises(self):
        x = np.linspace(0, 0.05, 10)
        T = np.full(10, 275.0)
        C = np.full(10, 100.0)
        with pytest.raises(ValueError, match="C_eq_mol_m3 is required"):
            axial_nucleation_hazard(x, T, 280.0, 1e-13, 1.0, C_mol_m3=C)

    def test_c_length_mismatch_raises(self):
        x = np.linspace(0, 0.05, 10)
        T = np.full(10, 275.0)
        C = np.full(5, 100.0)
        with pytest.raises(ValueError, match="C_mol_m3 length"):
            axial_nucleation_hazard(x, T, 280.0, 1e-13, 1.0,
                                    C_mol_m3=C, C_eq_mol_m3=50.0)


# ═══════════════════════════════════════════════════════════════ Induction time


class TestInductionTimeEstimate:
    """Test the convenience induction-time function."""

    def test_zero_subcooling_infinite(self):
        assert induction_time_estimate(0.0, 280.0, 1e-10) == float("inf")

    def test_finite_at_strong_driving(self):
        """With low σ_sl and high ΔT, t_ind should be finite."""
        t = induction_time_estimate(10.0, 279.72, 1e-10, sigma_sl=0.010)
        assert 0 < t < float("inf")

    def test_inversely_proportional_to_volume(self):
        """t_ind ∝ 1/V."""
        t1 = induction_time_estimate(10.0, 279.72, 1e-10, sigma_sl=0.010)
        t2 = induction_time_estimate(10.0, 279.72, 2e-10, sigma_sl=0.010)
        assert t1 / t2 == pytest.approx(2.0, rel=1e-6)

    def test_decreases_with_subcooling(self):
        """More subcooling → faster nucleation → shorter induction time."""
        t1 = induction_time_estimate(5.0, 279.72, 1e-10, sigma_sl=0.008)
        t2 = induction_time_estimate(10.0, 279.72, 1e-10, sigma_sl=0.008)
        assert t2 < t1


# ═══════════════════════════════════════════════════════════════ Sensitivity


class TestSensitivity:
    """Test the diagnostic sensitivity function."""

    def test_returns_dict(self):
        result = sensitivity_to_sigma_sl(5.0, 279.72)
        assert isinstance(result, dict)

    def test_array_lengths(self):
        result = sensitivity_to_sigma_sl(5.0, 279.72, n=15)
        assert len(result["sigma_sl_Jm2"]) == 15
        assert len(result["J_m3s"]) == 15
        assert len(result["log10_J"]) == 15

    def test_sigma_sl_range(self):
        result = sensitivity_to_sigma_sl(5.0, 279.72,
                                          sigma_sl_range=(0.005, 0.030))
        assert result["sigma_sl_Jm2"][0] == pytest.approx(0.005)
        assert result["sigma_sl_Jm2"][-1] == pytest.approx(0.030)

    def test_j_nonincreasing_with_sigma_sl(self):
        """Higher σ_sl → higher barrier → lower J."""
        result = sensitivity_to_sigma_sl(10.0, 279.72, n=50)
        # J should be non-increasing (or at least: at higher σ_sl, J ≤ at lower σ_sl)
        for i in range(1, len(result["J_m3s"])):
            assert result["J_m3s"][i] <= result["J_m3s"][i-1] + 1e-100

    def test_status_diagnostic(self):
        result = sensitivity_to_sigma_sl(5.0, 279.72)
        assert "DIAGNOSTIC" in result["status"]


# ═══════════════════════════════════════════════════════════════ Physical cross-checks


class TestPhysicalCrossChecks:
    """Cross-check consistency between functions."""

    def test_dg_star_from_barrier_matches_rate(self):
        """exp(−ΔG*/kBT) in nucleation_rate consistent with critical_barrier_J."""
        sigma = 0.8
        T = 275.0
        J0 = 1e28
        sl = 0.008
        dG = critical_barrier_J(sigma, T, sigma_sl=sl)
        J = nucleation_rate(sigma, T, J0=J0, sigma_sl=sl)
        expected_J = J0 * math.exp(-dG / (KB * T))
        assert J == pytest.approx(expected_J, rel=1e-8)

    def test_barrier_and_radius_relationship(self):
        """ΔG* = (4/3)π r*² σ_sl   (for spherical nucleus from Gibbs relation)."""
        sigma = 0.5
        T = 280.0
        dG = critical_barrier_J(sigma, T)
        r = critical_radius_m(sigma, T)
        # ΔG* = (16π/3) σ_sl³ v² / (kBTσ)²
        # Also: ΔG* = (4π/3) r*² σ_sl  for a spherical nucleus
        # Let's verify the second form
        dG_from_r = (4.0 / 3.0) * math.pi * r**2 * SIGMA_SL
        # These should be equal by CNT
        # Actually: ΔG* = (16π/3)σ³v²/(kTσ)² and r* = 2σv/(kTσ)
        # So ΔG* = (16π/3)σ³v²/(kTσ)²
        # and (4π/3)r*²σ = (4π/3)(2σv/(kTσ))²σ = (16π/3)σ³v²/(kTσ)²
        # They ARE equal.
        assert dG == pytest.approx(dG_from_r, rel=1e-10)

    def test_supersaturation_methods_agree_at_equilibrium(self):
        """Both supersaturation methods give 0 at equilibrium."""
        assert supersaturation_from_subcooling(0.0, 280.0) == 0.0
        assert supersaturation_from_concentration(50.0, 50.0) == 0.0

    def test_hazard_integral_analytical(self):
        """For uniform J, the integral Λ = J V L / u analytically."""
        T_eq = 279.72
        dT = 10.0
        T_K = T_eq - dT
        L = 0.05
        V = 1e-13
        u = 2.12e-3

        sigma = supersaturation_from_subcooling(dT, T_eq)
        J = nucleation_rate(sigma, T_K, sigma_sl=0.010)

        x = np.linspace(0, L, 1000)
        T_profile = np.full_like(x, T_K)
        res = axial_nucleation_hazard(
            x, T_profile, T_eq, V, u, sigma_sl=0.010
        )

        expected_lambda = J * V * L / u
        assert res.cumulative_hazard[-1] == pytest.approx(expected_lambda, rel=1e-3)

    def test_p_nuc_consistent_with_hazard(self):
        """P = 1 − exp(−Λ) at every point."""
        x = np.linspace(0, 0.05, 100)
        T = np.full(100, 270.0)
        res = axial_nucleation_hazard(x, T, 280.0, 1e-13, 1e-3, sigma_sl=0.005)
        expected_P = 1.0 - np.exp(-res.cumulative_hazard)
        np.testing.assert_allclose(res.P_nucleation, expected_P, atol=1e-15)
