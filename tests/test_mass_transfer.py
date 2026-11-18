"""Tests for src/mh100/calculations/mass_transfer.py — axial dissolved-CH₄ balance.

Organised by function / class under test, with hand-calculation cross-checks,
conservation checks, limiting-case tests, and consistency with solubility primitives.
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from mh100.calculations import mass_transfer as mt, solubility as sol, hydrodynamics as hd


# ════════════════════════════════════════════════════════════════ constants

class TestConstants:
    """Verify physical constants are sane."""

    def test_D_CH4_order_of_magnitude(self):
        """Literature D_CH4 in water is 0.6–1.9 × 10⁻⁹ m²/s."""
        assert 0.5e-9 < mt.D_CH4_WATER < 2.0e-9

    def test_hydration_number(self):
        """sI methane hydrate: 5.75 mol H₂O per mol CH₄ (Sloan & Koh)."""
        assert mt.HYDRATION_NUMBER == 5.75


# ════════════════════════════════════════════════════════════════ kl_film_theory

class TestKLFilmTheory:
    """Film-theory kL = D / δ."""

    def test_hand_calculation(self):
        """At Ca = 5.7e-5, d = 100 µm:
        δ = bretherton_film(100e-6, 5.7e-5) ≈ 9.87e-8 m
        kL = 1e-9 / 9.87e-8 ≈ 1.013e-2 m/s."""
        delta = hd.bretherton_film(100e-6, 5.7e-5)
        expected_kl = mt.D_CH4_WATER / delta
        ft = mt.kl_film_theory(100e-6, 5.7e-5)
        assert ft.kL_m_s == pytest.approx(expected_kl, rel=1e-10)
        assert ft.delta_m == pytest.approx(delta, rel=1e-10)

    def test_custom_diffusivity(self):
        """kL scales linearly with D."""
        ft1 = mt.kl_film_theory(100e-6, 1e-4, D=1e-9)
        ft2 = mt.kl_film_theory(100e-6, 1e-4, D=2e-9)
        assert ft2.kL_m_s == pytest.approx(2.0 * ft1.kL_m_s, rel=1e-10)

    def test_kl_decreases_with_Ca(self):
        """Higher Ca → thicker film → lower kL."""
        ft_lo = mt.kl_film_theory(100e-6, 1e-5)
        ft_hi = mt.kl_film_theory(100e-6, 1e-3)
        assert ft_hi.kL_m_s < ft_lo.kL_m_s

    def test_kl_increases_with_smaller_diameter(self):
        """Smaller d → thinner film at same Ca → higher kL."""
        ft_big = mt.kl_film_theory(200e-6, 5e-5)
        ft_small = mt.kl_film_theory(100e-6, 5e-5)
        assert ft_small.kL_m_s > ft_big.kL_m_s

    def test_status_tag_unvalidated(self):
        """Status must flag the estimate as UNVALIDATED."""
        ft = mt.kl_film_theory(100e-6, 5e-5)
        assert "UNVALIDATED" in ft.status

    def test_namedtuple_fields(self):
        """All expected fields present."""
        ft = mt.kl_film_theory(100e-6, 5e-5)
        assert hasattr(ft, "kL_m_s")
        assert hasattr(ft, "delta_m")
        assert hasattr(ft, "D_m2s")
        assert hasattr(ft, "Ca")
        assert hasattr(ft, "status")

    def test_design_point_kl_order(self):
        """At design Ca ~ 5.7e-5: kL should be order 10⁻² m/s."""
        ft = mt.kl_film_theory(100e-6, 5.7e-5)
        assert 1e-3 < ft.kL_m_s < 1e-1


# ════════════════════════════════════════════════════════════════ specific_area

class TestSpecificArea:
    """Geometric specific area a = 4 ε_g / d."""

    def test_hand_calculation(self):
        """a = 4 × 0.155 / 100e-6 = 6200 1/m."""
        assert mt.specific_area(100e-6, 0.155) == pytest.approx(6200.0, rel=1e-10)

    def test_scales_with_holdup(self):
        """a is proportional to gas holdup."""
        a1 = mt.specific_area(100e-6, 0.1)
        a2 = mt.specific_area(100e-6, 0.2)
        assert a2 == pytest.approx(2.0 * a1, rel=1e-10)

    def test_inversely_proportional_to_diameter(self):
        """a is inversely proportional to d."""
        a1 = mt.specific_area(100e-6, 0.15)
        a2 = mt.specific_area(200e-6, 0.15)
        assert a1 == pytest.approx(2.0 * a2, rel=1e-10)

    def test_zero_holdup_raises(self):
        with pytest.raises(ValueError, match="gas_holdup"):
            mt.specific_area(100e-6, 0.0)

    def test_negative_holdup_raises(self):
        with pytest.raises(ValueError, match="gas_holdup"):
            mt.specific_area(100e-6, -0.1)

    def test_unity_holdup_raises(self):
        with pytest.raises(ValueError, match="gas_holdup"):
            mt.specific_area(100e-6, 1.0)


# ════════════════════════════════════════════════════════════════ c_star

class TestCStar:
    """C* wrapper consistency with solubility module."""

    def test_matches_solubility(self):
        """Must give the same value as sol.concentration_mol_m3."""
        p, t = 50e5, 278.15
        assert mt.c_star(p, t) == pytest.approx(sol.concentration_mol_m3(p, t), rel=1e-12)

    def test_increases_with_pressure(self):
        """Henry's law: higher P → more dissolved gas."""
        c_lo = mt.c_star(30e5, 283.0)
        c_hi = mt.c_star(80e5, 283.0)
        assert c_hi > c_lo

    def test_design_point_value(self):
        """C*(50 bar, 278.15 K) ≈ 86.5 mol/m³ (from solubility investigation)."""
        c = mt.c_star(50e5, 278.15)
        assert 80.0 < c < 100.0

    def test_extrapolation_flag(self):
        """278.15 K is below Böttger data range → extrapolated."""
        assert mt.c_star_extrapolated(278.15) is True
        assert mt.c_star_extrapolated(290.0) is False


# ════════════════════════════════════════════════════════════════ concentration_profile

class TestConcentrationProfile:
    """Axial C(x) integration."""

    # --- fixtures ---
    @pytest.fixture(scope="class")
    def isothermal_200(self):
        """200-point isothermal dissolution-only profile."""
        x = np.linspace(0, 0.05, 200)
        T = np.full(200, 278.15)
        kL = 0.01
        a = 6200.0
        return mt.concentration_profile(
            p_pa=50e5, x_m=x, T_K=T,
            kL_m_s=kL, a_1_m=a,
            C_in_mol_m3=0.0, r_hyd_mol_m3s=0.0,
            u_liq_ms=2.12e-3,
        )

    # --- basic shape ---
    def test_monotonically_increasing_dissolution(self, isothermal_200):
        """C(x) should increase monotonically when dissolving (C_in < C*)."""
        C = isothermal_200.C_mol_m3
        assert np.all(np.diff(C) >= -1e-15)

    def test_bounded_by_c_star(self, isothermal_200):
        """C(x) ≤ C* everywhere (no supersaturation without r_hyd)."""
        C = isothermal_200.C_mol_m3
        Cs = isothermal_200.C_star_mol_m3
        assert np.all(C <= Cs + 1e-10)

    def test_approaches_c_star(self, isothermal_200):
        """With high kLa and 50 mm, C should reach ~C* at exit."""
        C_exit = isothermal_200.C_mol_m3[-1]
        C_star_exit = isothermal_200.C_star_mol_m3[-1]
        assert C_exit == pytest.approx(C_star_exit, rel=1e-4)

    def test_inlet_condition_honoured(self, isothermal_200):
        """C(0) should equal the specified C_in."""
        assert isothermal_200.C_mol_m3[0] == pytest.approx(0.0, abs=1e-15)

    # --- C_in = C* → no change ---
    def test_saturated_inlet_no_change(self):
        """If C_in = C* and r_hyd = 0, C(x) = C* everywhere."""
        x = np.linspace(0, 0.05, 50)
        T = np.full(50, 285.0)
        C_star_val = mt.c_star(50e5, 285.0)
        res = mt.concentration_profile(
            p_pa=50e5, x_m=x, T_K=T,
            kL_m_s=0.01, a_1_m=6000.0,
            C_in_mol_m3=C_star_val, r_hyd_mol_m3s=0.0,
            u_liq_ms=2e-3,
        )
        np.testing.assert_allclose(res.C_mol_m3, C_star_val, rtol=1e-8)

    # --- default inlet = saturated at inlet T ---
    def test_default_inlet_is_saturated(self):
        """When C_in is None, it defaults to C*(P, T_in)."""
        x = np.linspace(0, 0.05, 50)
        T = np.full(50, 285.0)
        res = mt.concentration_profile(
            p_pa=50e5, x_m=x, T_K=T,
            kL_m_s=0.01, a_1_m=6000.0,
            C_in_mol_m3=None, r_hyd_mol_m3s=0.0,
            u_liq_ms=2e-3,
        )
        assert res.C_mol_m3[0] == pytest.approx(mt.c_star(50e5, 285.0), rel=1e-10)

    # --- analytical cross-check: isothermal, constant C*, no r_hyd ---
    def test_analytical_exponential(self):
        """Isothermal, r_hyd=0: C(x) = C* (1 − exp(−kLa x / u)).
        Check at x = L/2."""
        kL, a, u = 0.005, 5000.0, 2e-3
        kLa = kL * a
        L = 0.05
        x = np.linspace(0, L, 1000)  # fine grid for accuracy
        T = np.full(1000, 285.0)
        C_star_val = mt.c_star(50e5, 285.0)
        res = mt.concentration_profile(
            p_pa=50e5, x_m=x, T_K=T,
            kL_m_s=kL, a_1_m=a,
            C_in_mol_m3=0.0, r_hyd_mol_m3s=0.0,
            u_liq_ms=u,
        )
        # Analytical: C(x) = C* (1 - exp(-kLa x / u))
        x_mid = L / 2
        C_analytical = C_star_val * (1 - math.exp(-kLa * x_mid / u))
        idx_mid = len(x) // 2
        assert res.C_mol_m3[idx_mid] == pytest.approx(C_analytical, rel=1e-3)

    # --- with r_hyd: steady-state below C* ---
    def test_consumption_lowers_steady_state(self):
        """With r_hyd > 0, steady-state C_ss = C* − r_hyd / kLa < C*."""
        kL, a, u = 0.01, 6000.0, 2e-3
        kLa = kL * a
        r_hyd = 10.0  # mol/m³·s (arbitrary)
        x = np.linspace(0, 0.05, 500)
        T = np.full(500, 285.0)
        C_star_val = mt.c_star(50e5, 285.0)
        res = mt.concentration_profile(
            p_pa=50e5, x_m=x, T_K=T,
            kL_m_s=kL, a_1_m=a,
            C_in_mol_m3=0.0, r_hyd_mol_m3s=r_hyd,
            u_liq_ms=u,
        )
        C_ss_expected = C_star_val - r_hyd / kLa
        # Last point should approach C_ss (< C*)
        assert res.C_mol_m3[-1] < C_star_val
        assert res.C_mol_m3[-1] == pytest.approx(C_ss_expected, rel=0.01)

    # --- temperature coupling: cooling increases C* ---
    def test_cooling_raises_c_star(self):
        """C* increases as T decreases (retrograde solubility of CH₄ in water at high P).
        A cooling ramp should show C_star increasing along x."""
        x = np.linspace(0, 0.05, 100)
        T = np.linspace(290.0, 280.0, 100)  # cooling from 290 to 280 K
        res = mt.concentration_profile(
            p_pa=50e5, x_m=x, T_K=T,
            kL_m_s=0.005, a_1_m=5000.0,
            C_in_mol_m3=0.0, r_hyd_mol_m3s=0.0,
            u_liq_ms=2e-3,
        )
        # C* should increase (CH4 is more soluble in colder water at high P)
        assert res.C_star_mol_m3[-1] > res.C_star_mol_m3[0]

    # --- supersaturation diagnostics ---
    def test_supersaturation_negative_when_dissolving(self, isothermal_200):
        """Undersaturated liquid → negative supersaturation everywhere (except endpoint)."""
        # First point: C=0, C*>0 → supersaturation < 0
        assert isothermal_200.supersaturation[0] < 0

    def test_supersaturation_zero_at_saturation(self, isothermal_200):
        """At the exit (fully saturated), supersaturation → 0."""
        assert isothermal_200.supersaturation[-1] == pytest.approx(0.0, abs=1e-4)

    # --- validation errors ---
    def test_no_velocity_raises(self):
        x = np.linspace(0, 0.05, 10)
        T = np.full(10, 280.0)
        with pytest.raises(ValueError, match="u_liq_ms"):
            mt.concentration_profile(50e5, x, T, 0.01, 6000.0,
                                     C_in_mol_m3=0.0, u_liq_ms=None)

    def test_negative_velocity_raises(self):
        x = np.linspace(0, 0.05, 10)
        T = np.full(10, 280.0)
        with pytest.raises(ValueError, match="u_liq_ms"):
            mt.concentration_profile(50e5, x, T, 0.01, 6000.0,
                                     C_in_mol_m3=0.0, u_liq_ms=-1e-3)

    def test_mismatched_lengths_raises(self):
        x = np.linspace(0, 0.05, 10)
        T = np.full(5, 280.0)  # wrong length
        with pytest.raises(ValueError, match="length"):
            mt.concentration_profile(50e5, x, T, 0.01, 6000.0,
                                     C_in_mol_m3=0.0, u_liq_ms=2e-3)

    # --- status dict completeness ---
    def test_status_keys(self, isothermal_200):
        """Status dict must have all expected keys."""
        expected = {"kL", "a", "C_star", "r_hyd", "coupling", "pressure_drop"}
        assert set(isothermal_200.status.keys()) == expected

    # --- result fields ---
    def test_result_fields(self, isothermal_200):
        """MassTransferResult has all expected fields."""
        assert hasattr(isothermal_200, "x_m")
        assert hasattr(isothermal_200, "C_mol_m3")
        assert hasattr(isothermal_200, "C_star_mol_m3")
        assert hasattr(isothermal_200, "T_K")
        assert hasattr(isothermal_200, "kLa_s")
        assert hasattr(isothermal_200, "supersaturation")


# ════════════════════════════════════════════════════════════════ design_point_kla

class TestDesignPointKLa:
    """Convenience function for order-of-magnitude screening."""

    def test_returns_dict_with_expected_keys(self):
        dp = mt.design_point_kla()
        for key in ("kL_m_s", "delta_m", "a_1_m", "kLa_1_s", "D_m2s",
                     "Ca", "gas_holdup", "d_m", "status_kL", "status_a"):
            assert key in dp

    def test_kla_order_of_magnitude(self):
        """kLa should be order 10–1000 s⁻¹ (film theory, design point)."""
        dp = mt.design_point_kla()
        assert 1.0 < dp["kLa_1_s"] < 5000.0

    def test_kla_equals_kl_times_a(self):
        dp = mt.design_point_kla()
        assert dp["kLa_1_s"] == pytest.approx(dp["kL_m_s"] * dp["a_1_m"], rel=1e-10)

    def test_unvalidated_flags(self):
        dp = mt.design_point_kla()
        assert "UNVALIDATED" in dp["status_kL"]
        assert "ASSUMED" in dp["status_a"]


# ════════════════════════════════════════════════════════════════ dissolution_length

class TestDissolutionLength:
    """L = −u / kLa · ln(1 − f)."""

    def test_hand_calculation(self):
        """kLa = 60 s⁻¹, u = 2e-3 m/s, f = 0.95:
        L = -2e-3 / 60 * ln(0.05) = 2e-3/60 * 2.9957 ≈ 9.986e-5 m."""
        L = mt.dissolution_length_m(60.0, 2e-3, 0.95)
        expected = -2e-3 / 60.0 * math.log(0.05)
        assert L == pytest.approx(expected, rel=1e-10)

    def test_higher_kla_shorter_length(self):
        L1 = mt.dissolution_length_m(10.0, 2e-3, 0.95)
        L2 = mt.dissolution_length_m(100.0, 2e-3, 0.95)
        assert L2 < L1

    def test_higher_velocity_longer_length(self):
        L1 = mt.dissolution_length_m(60.0, 1e-3, 0.95)
        L2 = mt.dissolution_length_m(60.0, 5e-3, 0.95)
        assert L2 > L1

    def test_fraction_zero_raises(self):
        with pytest.raises(ValueError, match="fraction"):
            mt.dissolution_length_m(60.0, 2e-3, 0.0)

    def test_fraction_one_raises(self):
        with pytest.raises(ValueError, match="fraction"):
            mt.dissolution_length_m(60.0, 2e-3, 1.0)

    def test_fraction_99_longer_than_95(self):
        L95 = mt.dissolution_length_m(60.0, 2e-3, 0.95)
        L99 = mt.dissolution_length_m(60.0, 2e-3, 0.99)
        assert L99 > L95


# ════════════════════════════════════════════════════════════════ mass conservation

class TestMassConservation:
    """Global mass conservation: total CH₄ transferred = ∫ kLa (C* − C) dx / u."""

    def test_total_transferred_matches_exit_concentration(self):
        """For isothermal, no consumption, C_in = 0:
        total transferred = C(L) · u · A  (all dissolved CH₄ came from the gas).
        And ∫ kLa (C* − C) dx / u = C(L) by the governing equation.
        Numerical check: trapezoidal integration of the source term."""
        kL, a, u = 0.005, 5000.0, 2e-3
        kLa = kL * a
        x = np.linspace(0, 0.05, 2000)  # fine grid
        T = np.full(2000, 285.0)
        C_star_val = mt.c_star(50e5, 285.0)
        res = mt.concentration_profile(
            p_pa=50e5, x_m=x, T_K=T,
            kL_m_s=kL, a_1_m=a,
            C_in_mol_m3=0.0, r_hyd_mol_m3s=0.0,
            u_liq_ms=u,
        )
        # ∫ kLa (C* - C) dx / u should equal C(L) - C(0) = C(L)
        source = kLa * (res.C_star_mol_m3 - res.C_mol_m3)
        integral = np.trapezoid(source, x) / u
        assert integral == pytest.approx(res.C_mol_m3[-1], rel=1e-2)

    def test_consumption_mass_balance(self):
        """With constant r_hyd, at steady state:
        C_exit = C_ss = C* − r_hyd / kLa  (all transfer balances consumption).
        Total dissolved = C_exit · u, total consumed = r_hyd · L · u (per unit area).
        Mass in = kLa (C* − C) integrated → should balance."""
        kL, a, u = 0.01, 6000.0, 2e-3
        kLa = kL * a
        r_hyd = 5.0
        x = np.linspace(0, 0.05, 2000)
        T = np.full(2000, 285.0)
        C_star_val = mt.c_star(50e5, 285.0)
        res = mt.concentration_profile(
            p_pa=50e5, x_m=x, T_K=T,
            kL_m_s=kL, a_1_m=a,
            C_in_mol_m3=0.0, r_hyd_mol_m3s=r_hyd,
            u_liq_ms=u,
        )
        # Far-downstream: transfer rate = r_hyd (what goes in = what gets consumed)
        # So: kLa (C* - C_ss) = r_hyd → C_ss = C* - r_hyd/kLa
        C_ss_expected = C_star_val - r_hyd / kLa
        assert C_ss_expected > 0, "r_hyd too large for this kLa — no physical steady state"
        # Check exit approaches C_ss
        assert res.C_mol_m3[-1] == pytest.approx(C_ss_expected, rel=0.02)

    def test_zero_kla_with_positive_consumption_decreases_concentration(self):
        """Audit fix, 2026-11-17: with kLa=0 (no gas-to-liquid transfer) and r_hyd>0 (hydrate
        consuming dissolved CH4), the concentration integrator used to freeze C at its current
        value every step (clamping C_ss to C* regardless of r_hyd, then multiplying by a decay
        factor of exactly 1.0 since kLa*dx/u=0) -- a conservation violation: methane was being
        consumed with no transfer in, so dissolved concentration MUST decrease, not stay flat.
        u dC/dx = -r_hyd (no restoring term at all when kLa=0) integrates exactly to a linear
        drop over a constant-r_hyd segment."""
        u, r_hyd = 2e-3, 5.0
        x = np.linspace(0, 0.05, 5)
        T = np.full(5, 285.0)
        res = mt.concentration_profile(
            p_pa=50e5, x_m=x, T_K=T,
            kL_m_s=0.0, a_1_m=1.0,   # kLa = 0: no gas-to-liquid transfer
            C_in_mol_m3=10.0, r_hyd_mol_m3s=r_hyd,
            u_liq_ms=u,
        )
        assert res.kLa_s == 0.0
        # Strictly decreasing, never frozen at the inlet value
        assert np.all(np.diff(res.C_mol_m3) < 0)
        dx = x[1] - x[0]
        expected = 10.0 - r_hyd * dx / u * np.arange(5)
        np.testing.assert_allclose(res.C_mol_m3, expected, rtol=1e-10)

    def test_zero_kla_with_zero_consumption_leaves_concentration_unchanged(self):
        """kLa=0 and r_hyd=0: genuinely no source or sink, so C(x) staying flat IS correct --
        this confirms the fix above only changes behaviour when r_hyd>0."""
        u = 2e-3
        x = np.linspace(0, 0.05, 5)
        T = np.full(5, 285.0)
        res = mt.concentration_profile(
            p_pa=50e5, x_m=x, T_K=T,
            kL_m_s=0.0, a_1_m=1.0,
            C_in_mol_m3=10.0, r_hyd_mol_m3s=0.0,
            u_liq_ms=u,
        )
        np.testing.assert_allclose(res.C_mol_m3, 10.0)
