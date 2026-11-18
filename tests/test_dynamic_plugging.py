"""Tests for the dynamic plugging module.

Coverage:
    - Constants
    - Geometry (effective radius, constriction, area ratio)
    - Deposit thickness (linear growth)
    - Pressure drop (Hagen-Poiseuille, r⁻⁴ scaling)
    - Blockage time estimates
    - Axial plugging profile (uniform & varying growth)
    - Plugging timeline (time evolution)
    - Hydrate volume / mass / CH₄ conservation
    - Consistency with pressure_drop.py at t=0
    - Design-point integration
    - Physical bounds and limiting cases
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from mh100.calculations.dynamic_plugging import (
    RHO_HYDRATE, M_HYDRATE,
    effective_radius, constriction_ratio, area_ratio,
    deposit_thickness_m,
    dp_hagen_poiseuille, dp_ratio,
    blockage_time_s, dp_doubling_time_s,
    axial_plugging_profile,
    plugging_timeline,
    hydrate_volume_m3, hydrate_mass_kg, methane_consumed_mol,
    design_point_plugging,
    PluggingResult, PluggingTimeline,
)


# ═══════════════════════════════════════════════════════════════ Constants


class TestConstants:

    def test_rho_hydrate(self):
        """sI hydrate density ~910-920 kg/m³."""
        assert 900 < RHO_HYDRATE < 930

    def test_molar_mass(self):
        """M = 16.043 + 5.75 × 18.015 ≈ 119.63 g/mol."""
        expected = 16.043e-3 + 5.75 * 18.015e-3
        assert M_HYDRATE == pytest.approx(expected, rel=1e-6)


# ═══════════════════════════════════════════════════════════════ Geometry


class TestGeometry:

    def test_effective_radius_clean(self):
        assert effective_radius(50e-6, 0.0) == 50e-6

    def test_effective_radius_partial(self):
        assert effective_radius(50e-6, 20e-6) == pytest.approx(30e-6)

    def test_effective_radius_full_block(self):
        assert effective_radius(50e-6, 50e-6) == 0.0

    def test_effective_radius_over_block(self):
        """Deposit > radius → clamped to 0."""
        assert effective_radius(50e-6, 100e-6) == 0.0

    def test_constriction_clean(self):
        assert constriction_ratio(50e-6, 0.0) == 0.0

    def test_constriction_half(self):
        assert constriction_ratio(50e-6, 25e-6) == pytest.approx(0.5)

    def test_constriction_full(self):
        assert constriction_ratio(50e-6, 50e-6) == 1.0

    def test_constriction_over(self):
        assert constriction_ratio(50e-6, 100e-6) == 1.0

    def test_constriction_zero_radius(self):
        assert constriction_ratio(0.0, 1e-6) == 1.0

    def test_area_ratio_clean(self):
        assert area_ratio(50e-6, 0.0) == pytest.approx(1.0)

    def test_area_ratio_half_constriction(self):
        """50% radius reduction → 25% area."""
        assert area_ratio(50e-6, 25e-6) == pytest.approx(0.25)

    def test_area_ratio_full_block(self):
        assert area_ratio(50e-6, 50e-6) == 0.0

    def test_area_ratio_is_square_of_radius_ratio(self):
        r0, dH = 50e-6, 15e-6
        r_eff = effective_radius(r0, dH)
        assert area_ratio(r0, dH) == pytest.approx((r_eff / r0) ** 2)


# ═══════════════════════════════════════════════════════════════ Deposit growth


class TestDepositThickness:

    def test_zero_time(self):
        assert deposit_thickness_m(1e-5, 0.0) == 0.0

    def test_zero_rate(self):
        assert deposit_thickness_m(0.0, 100.0) == 0.0

    def test_linear_growth(self):
        v = 1.9e-5  # 19 µm/s
        t = 1.0
        assert deposit_thickness_m(v, t) == pytest.approx(1.9e-5)

    def test_negative_values_clamped(self):
        assert deposit_thickness_m(-1e-5, 1.0) == 0.0
        assert deposit_thickness_m(1e-5, -1.0) == 0.0

    def test_proportional_to_time(self):
        v = 1e-5
        d1 = deposit_thickness_m(v, 1.0)
        d2 = deposit_thickness_m(v, 2.0)
        assert d2 == pytest.approx(2.0 * d1)


# ═══════════════════════════════════════════════════════════════ Pressure drop


class TestPressureDrop:

    def test_hp_known_value(self):
        """ΔP = 8μLQ/(πr⁴) for known parameters."""
        mu = 1e-3
        L = 0.05
        Q = 1e-11
        r = 50e-6
        expected = 8 * mu * L * Q / (math.pi * r ** 4)
        assert dp_hagen_poiseuille(mu, L, Q, r) == pytest.approx(expected)

    def test_hp_blocked(self):
        assert dp_hagen_poiseuille(1e-3, 0.05, 1e-11, 0.0) == float("inf")

    def test_hp_scales_as_r_minus4(self):
        """ΔP ∝ r⁻⁴."""
        dp1 = dp_hagen_poiseuille(1e-3, 0.05, 1e-11, 50e-6)
        dp2 = dp_hagen_poiseuille(1e-3, 0.05, 1e-11, 25e-6)
        assert dp2 / dp1 == pytest.approx(16.0, rel=1e-10)

    def test_dp_ratio_clean(self):
        assert dp_ratio(50e-6, 0.0) == pytest.approx(1.0)

    def test_dp_ratio_half_constriction(self):
        """50% radius → (r₀/(r₀/2))⁴ = 16."""
        assert dp_ratio(50e-6, 25e-6) == pytest.approx(16.0)

    def test_dp_ratio_blocked(self):
        assert dp_ratio(50e-6, 50e-6) == float("inf")

    def test_dp_ratio_quarter_constriction(self):
        """25% → (1/0.75)⁴ ≈ 3.16."""
        assert dp_ratio(50e-6, 12.5e-6) == pytest.approx((50 / 37.5) ** 4, rel=1e-6)


# ═══════════════════════════════════════════════════════════════ Blockage time


class TestBlockageTime:

    def test_full_blockage(self):
        r0 = 50e-6
        v = 1.9e-5
        t = blockage_time_s(r0, v)
        assert t == pytest.approx(r0 / v, rel=1e-10)

    def test_partial_blockage(self):
        r0 = 50e-6
        v = 1.9e-5
        t = blockage_time_s(r0, v, fraction=0.5)
        assert t == pytest.approx(0.5 * r0 / v, rel=1e-10)

    def test_zero_growth_infinite(self):
        assert blockage_time_s(50e-6, 0.0) == float("inf")

    def test_dp_doubling_time_formula(self):
        r0 = 50e-6
        v = 1.9e-5
        expected = r0 * (1 - 2 ** (-0.25)) / v
        assert dp_doubling_time_s(r0, v) == pytest.approx(expected, rel=1e-10)

    def test_dp_doubling_less_than_full_blockage(self):
        r0 = 50e-6
        v = 1.9e-5
        assert dp_doubling_time_s(r0, v) < blockage_time_s(r0, v)

    def test_dp_at_doubling_time_is_2(self):
        """At t = t_dp2x, ΔP/ΔP₀ should be exactly 2."""
        r0 = 50e-6
        v = 1.9e-5
        t = dp_doubling_time_s(r0, v)
        delta = deposit_thickness_m(v, t)
        assert dp_ratio(r0, delta) == pytest.approx(2.0, rel=1e-6)


# ═══════════════════════════════════════════════════════════════ Axial profile


class TestAxialPluggingProfile:

    @pytest.fixture(scope="class")
    def uniform_case(self):
        x = np.linspace(0, 0.05, 200)
        r0 = 50e-6
        v = 1.9e-5
        t = 0.5 * r0 / v  # 50% constriction
        return axial_plugging_profile(x, v, t, r0)

    def test_returns_namedtuple(self, uniform_case):
        assert isinstance(uniform_case, PluggingResult)

    def test_array_lengths(self, uniform_case):
        n = len(uniform_case.x_m)
        assert len(uniform_case.delta_H_m) == n
        assert len(uniform_case.r_eff_m) == n
        assert len(uniform_case.dp_ratio) == n

    def test_uniform_gives_uniform_constriction(self, uniform_case):
        """Uniform v_r → all positions have same δ_H."""
        np.testing.assert_allclose(
            uniform_case.delta_H_m, uniform_case.delta_H_m[0], rtol=1e-10
        )

    def test_uniform_dp_ratio_all_same(self, uniform_case):
        """Uniform deposit → same ΔP ratio at all positions."""
        np.testing.assert_allclose(
            uniform_case.dp_ratio, uniform_case.dp_ratio[0], rtol=1e-10
        )

    def test_total_dp_ratio_matches_local(self, uniform_case):
        """For uniform deposit, total ΔP ratio = local ΔP ratio."""
        assert uniform_case.total_dp_ratio == pytest.approx(
            uniform_case.dp_ratio[0], rel=1e-3
        )

    def test_at_t0_dp_ratio_is_1(self):
        x = np.linspace(0, 0.05, 50)
        res = axial_plugging_profile(x, 1.9e-5, 0.0, 50e-6)
        assert res.total_dp_ratio == pytest.approx(1.0, rel=1e-10)
        np.testing.assert_allclose(res.dp_ratio, 1.0)

    def test_blocked_flag(self):
        x = np.linspace(0, 0.05, 50)
        r0 = 50e-6
        t = r0 / 1.9e-5  # exactly blockage time
        res = axial_plugging_profile(x, 1.9e-5, t, r0)
        assert res.blocked is True

    def test_not_blocked_before(self):
        x = np.linspace(0, 0.05, 50)
        res = axial_plugging_profile(x, 1.9e-5, 0.5, 50e-6)
        assert res.blocked is False

    def test_varying_growth_rate(self):
        """Non-uniform v_r → non-uniform deposit."""
        x = np.linspace(0, 0.05, 100)
        # Growth rate increases along capillary (more subcooling)
        v_r = np.linspace(0, 2e-5, 100)
        res = axial_plugging_profile(x, v_r, 1.0, 50e-6)
        assert res.delta_H_m[0] == 0.0
        assert res.delta_H_m[-1] > res.delta_H_m[0]
        # ΔP ratio should be higher at exit
        assert res.dp_ratio[-1] > res.dp_ratio[0]

    def test_deposit_clamped_to_radius(self):
        """Deposit can't exceed bore radius."""
        x = np.linspace(0, 0.05, 50)
        res = axial_plugging_profile(x, 1e-4, 10.0, 50e-6)  # way past blockage
        assert np.all(res.delta_H_m <= 50e-6)
        assert np.all(res.r_eff_m >= 0)

    def test_mismatched_lengths_raises(self):
        x = np.linspace(0, 0.05, 10)
        v = np.ones(5)
        with pytest.raises(ValueError, match="v_r_ms length"):
            axial_plugging_profile(x, v, 1.0, 50e-6)

    def test_status_dict(self, uniform_case):
        assert "geometry" in uniform_case.status
        assert "flow_model" in uniform_case.status


# ═══════════════════════════════════════════════════════════════ Timeline


class TestPluggingTimeline:

    def test_returns_namedtuple(self):
        tl = plugging_timeline(50e-6, 1.9e-5)
        assert isinstance(tl, PluggingTimeline)

    def test_starts_clean(self):
        tl = plugging_timeline(50e-6, 1.9e-5)
        assert tl.delta_H_m[0] == 0.0
        assert tl.r_eff_m[0] == pytest.approx(50e-6)
        assert tl.dp_ratio[0] == pytest.approx(1.0)

    def test_monotonic_constriction(self):
        tl = plugging_timeline(50e-6, 1.9e-5)
        diffs = np.diff(tl.constriction)
        assert np.all(diffs >= -1e-15)

    def test_monotonic_dp(self):
        tl = plugging_timeline(50e-6, 1.9e-5)
        finite_dp = tl.dp_ratio[np.isfinite(tl.dp_ratio)]
        diffs = np.diff(finite_dp)
        assert np.all(diffs >= -1e-10)

    def test_dp_bounded_below_by_1(self):
        tl = plugging_timeline(50e-6, 1.9e-5)
        assert np.all(tl.dp_ratio >= 1.0 - 1e-10)

    def test_constriction_bounded(self):
        tl = plugging_timeline(50e-6, 1.9e-5)
        assert np.all(tl.constriction >= 0)
        assert np.all(tl.constriction <= 1.0 + 1e-10)

    def test_blockage_time_stored(self):
        tl = plugging_timeline(50e-6, 1.9e-5)
        assert math.isfinite(tl.t_block_s)
        assert tl.t_block_s == pytest.approx(50e-6 / 1.9e-5)

    def test_zero_growth(self):
        tl = plugging_timeline(50e-6, 0.0)
        assert tl.t_block_s == float("inf")
        np.testing.assert_allclose(tl.dp_ratio, 1.0)

    def test_custom_t_max(self):
        tl = plugging_timeline(50e-6, 1.9e-5, t_max_s=1.0, n_points=50)
        assert len(tl.t_s) == 50
        assert tl.t_s[-1] == pytest.approx(1.0)


# ═══════════════════════════════════════════════════════════════ Hydrate volume


class TestHydrateVolume:

    def test_zero_deposit(self):
        x = np.linspace(0, 0.05, 100)
        delta = np.zeros(100)
        assert hydrate_volume_m3(x, delta, 50e-6) == 0.0

    def test_full_bore_plug(self):
        """Full bore → annular volume = π r₀² L (whole bore)."""
        x = np.linspace(0, 0.05, 1000)
        r0 = 50e-6
        delta = np.full(1000, r0)  # full blockage
        expected = math.pi * r0 ** 2 * 0.05
        assert hydrate_volume_m3(x, delta, r0) == pytest.approx(expected, rel=1e-3)

    def test_half_constriction_volume(self):
        """δ_H = r₀/2 → V = π(2r₀·r₀/2 − (r₀/2)²)L = π(3/4)r₀²L."""
        x = np.linspace(0, 0.05, 1000)
        r0 = 50e-6
        delta = np.full(1000, r0 / 2)
        expected = math.pi * (2 * r0 * r0 / 2 - (r0 / 2) ** 2) * 0.05
        assert hydrate_volume_m3(x, delta, r0) == pytest.approx(expected, rel=1e-3)

    def test_mass_density_consistent(self):
        x = np.linspace(0, 0.05, 100)
        delta = np.full(100, 25e-6)
        r0 = 50e-6
        vol = hydrate_volume_m3(x, delta, r0)
        mass = hydrate_mass_kg(x, delta, r0)
        assert mass == pytest.approx(vol * RHO_HYDRATE, rel=1e-10)

    def test_methane_moles_positive(self):
        x = np.linspace(0, 0.05, 100)
        delta = np.full(100, 25e-6)
        mol = methane_consumed_mol(x, delta, 50e-6)
        assert mol > 0


# ═══════════════════════════════════════════════════════════════ Consistency


class TestConsistency:

    def test_clean_channel_matches_pressure_drop_module(self):
        """At t=0, our ΔP should match pressure_drop.hagen_poiseuille."""
        from mh100.calculations.pressure_drop import hagen_poiseuille as hp_ref

        mu = 1.52e-3
        L = 0.05
        Q = 1.667e-11
        d = 100e-6
        r0 = d / 2

        # Reference from pressure_drop.py
        dp_ref = hp_ref(mu, L, Q, d)

        # Our HP with radius
        dp_ours = dp_hagen_poiseuille(mu, L, Q, r0)

        # HP: 128μLQ/(πd⁴) = 8μLQ/(πr⁴) — same formula different variables
        assert dp_ours == pytest.approx(dp_ref, rel=1e-10)

    def test_axial_dp_at_t0_matches_hp(self):
        """Total axial ΔP at t=0 should match single HP calculation."""
        mu = 1.52e-3
        L = 0.05
        Q = 1.667e-11
        r0 = 50e-6

        dp_single = dp_hagen_poiseuille(mu, L, Q, r0)
        x = np.linspace(0, L, 500)
        res = axial_plugging_profile(x, 0.0, 0.0, r0, mu, Q)
        # At t=0 with v=0, all segments clean
        assert res.total_dp_Pa == pytest.approx(dp_single, rel=1e-3)


# ═══════════════════════════════════════════════════════════════ Design point


class TestDesignPoint:

    def test_returns_dict(self):
        dp = design_point_plugging()
        assert isinstance(dp, dict)
        assert "t_block_s" in dp
        assert "snapshots" in dp

    def test_snapshots_present(self):
        dp = design_point_plugging()
        assert "0%" in dp["snapshots"]
        assert "100%" in dp["snapshots"]

    def test_clean_at_0pct(self):
        dp = design_point_plugging()
        assert dp["snapshots"]["0%"]["total_dp_ratio"] == pytest.approx(1.0)
        assert dp["snapshots"]["0%"]["blocked"] is False

    def test_blocked_at_100pct(self):
        dp = design_point_plugging()
        assert dp["snapshots"]["100%"]["blocked"] is True

    def test_dp_ratio_increases(self):
        dp = design_point_plugging()
        snaps = dp["snapshots"]
        # Finite values should increase
        finite = [
            snaps[k]["total_dp_ratio"]
            for k in ["0%", "25%", "50%", "75%"]
        ]
        for i in range(1, len(finite)):
            assert finite[i] > finite[i - 1]

    def test_status_flags(self):
        dp = design_point_plugging()
        assert "ASSUMED" in dp["status"]["v_r"]
        assert "UNVALIDATED" in dp["status"]["model"]

    def test_status_flags_the_axial_vs_radial_substitution_explicitly(self):
        # audit fix, 2026-11-17: the v_r caveat must name the specific substitution (axial plug-front
        # rate standing in for radial wall-growth rate) and say the resulting t_block/t_dp2x are not a
        # predicted operating limit -- a generic "ASSUMED" is not enough for this one.
        dp = design_point_plugging()
        v_r_status = dp["status"]["v_r"]
        assert "AXIAL" in v_r_status and "radial" in v_r_status.lower()
        assert "operating limit" in v_r_status
