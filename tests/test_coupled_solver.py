"""Tests for the coupled multiphysics solver (roadmap item 8).

Coverage:
    - Helper functions (thermal profile, thermal length)
    - Snapshot structure and field shapes
    - t=0 clean-channel consistency
    - Time evolution (monotonicity, bounds)
    - Design-point integration
    - Consistency across submodels
    - Limiting cases
"""
from __future__ import annotations

import math

import numpy as np
import pytest

from mh100.calculations.coupled_solver import (
    V_R_CHEN_49_5BAR, N_AXIAL_DEFAULT,
    CoupledState, CoupledTimeline,
    _simple_thermal_profile, _estimate_thermal_length,
    solve_snapshot, solve_timeline, design_point,
)


# ═══════════════════════════════════════════════════════════════ Constants

# Design case
P_PA = 50e5
T_K = 278.15
Q_G = 0.1 / 60 * 1e-6    # 0.1 sccm
Q_L = 1.0 / 60 * 1e-9     # 1 µL/min
D_M = 100e-6
L_M = 0.05


# ═══════════════════════════════════════════════════════════════ Helpers


class TestThermalProfile:

    def test_inlet_temperature(self):
        x = np.linspace(0, 0.05, 100)
        T = _simple_thermal_profile(x, 280.0, 275.0, 1e-3)
        assert T[0] == pytest.approx(280.0)

    def test_far_field_reaches_rail(self):
        x = np.linspace(0, 0.05, 100)
        T = _simple_thermal_profile(x, 280.0, 275.0, 1e-3)
        assert T[-1] == pytest.approx(275.0, abs=0.01)

    def test_monotonically_decreasing_when_hot_inlet(self):
        x = np.linspace(0, 0.05, 100)
        T = _simple_thermal_profile(x, 280.0, 275.0, 1e-3)
        assert np.all(np.diff(T) <= 0)

    def test_uniform_when_inlet_equals_rail(self):
        x = np.linspace(0, 0.05, 100)
        T = _simple_thermal_profile(x, 275.0, 275.0, 1e-3)
        np.testing.assert_allclose(T, 275.0)

    def test_zero_thermal_length_instant_cooldown(self):
        x = np.linspace(0, 0.05, 100)
        T = _simple_thermal_profile(x, 280.0, 275.0, 1e-15)
        # Should be rail temp everywhere except maybe x=0
        assert T[-1] == pytest.approx(275.0)


class TestThermalLength:

    def test_positive(self):
        L = _estimate_thermal_length(Q_L, D_M)
        assert L > 0

    def test_proportional_to_flow(self):
        L1 = _estimate_thermal_length(Q_L, D_M)
        L2 = _estimate_thermal_length(2 * Q_L, D_M)
        assert L2 == pytest.approx(2 * L1, rel=1e-10)

    def test_design_case_order_of_magnitude(self):
        """L_th at 1 µL/min with R_total=1700 → ~0.12 m (long vs 50 mm cooled)."""
        L = _estimate_thermal_length(Q_L, D_M)
        # ρ Cp Q_l R = 999.9 × 4205 × 1.667e-11 × 1700 ≈ 0.119 m
        assert 0.05 < L < 0.5


# ═══════════════════════════════════════════════════════════════ Snapshot


class TestSnapshot:

    @pytest.fixture(scope="class")
    def snap_t0(self):
        return solve_snapshot(P_PA, T_K, Q_G, Q_L, D_M, L_M, t_s=0.0,
                              n_axial=100)

    def test_returns_coupled_state(self, snap_t0):
        assert isinstance(snap_t0, CoupledState)

    def test_array_lengths(self, snap_t0):
        n = len(snap_t0.x_m)
        assert n == 100
        assert len(snap_t0.T_x_K) == n
        assert len(snap_t0.C_x_mol_m3) == n
        assert len(snap_t0.C_star_x_mol_m3) == n
        assert len(snap_t0.J_x_m3s) == n
        assert len(snap_t0.cumulative_hazard) == n
        assert len(snap_t0.P_nucleation) == n
        assert len(snap_t0.delta_H_m) == n
        assert len(snap_t0.r_eff_m) == n
        assert len(snap_t0.dp_ratio_x) == n

    def test_t0_not_blocked(self, snap_t0):
        assert snap_t0.blocked is False

    def test_t0_dp_ratio_1(self, snap_t0):
        assert snap_t0.total_dp_ratio == pytest.approx(1.0)

    def test_t0_no_deposit(self, snap_t0):
        np.testing.assert_allclose(snap_t0.delta_H_m, 0.0)

    def test_t0_no_hydrate(self, snap_t0):
        assert snap_t0.hydrate_volume_m3 == 0.0
        assert snap_t0.hydrate_mass_kg == 0.0

    def test_subcooling_positive(self, snap_t0):
        assert snap_t0.subcooling_K > 0

    def test_teq_stored(self, snap_t0):
        assert snap_t0.T_eq_K > 273

    def test_temperature_bounded(self, snap_t0):
        """T(x) stays between inlet and rail (rail may be > inlet)."""
        T_min = min(T_K, snap_t0.T_x_K[-1])
        T_max = max(T_K, snap_t0.T_x_K[-1])
        assert np.all(snap_t0.T_x_K >= T_min - 0.1)
        assert np.all(snap_t0.T_x_K <= T_max + 0.1)

    def test_concentration_positive(self, snap_t0):
        assert np.all(snap_t0.C_x_mol_m3 >= 0)

    def test_kla_positive(self, snap_t0):
        assert snap_t0.kLa_s > 0

    def test_nucleation_rate_nonnegative(self, snap_t0):
        assert np.all(snap_t0.J_x_m3s >= 0)

    def test_cumulative_hazard_nonnegative(self, snap_t0):
        assert np.all(snap_t0.cumulative_hazard >= 0)

    def test_p_nucleation_bounded(self, snap_t0):
        assert np.all(snap_t0.P_nucleation >= 0)
        assert np.all(snap_t0.P_nucleation <= 1.0 + 1e-10)

    def test_status_dict(self, snap_t0):
        assert "coupling" in snap_t0.status
        assert "ONE-WAY" in snap_t0.status["coupling"]

    def test_hydro_state_present(self, snap_t0):
        assert snap_t0.hydro_state is not None
        assert hasattr(snap_t0.hydro_state, "P_pa")


class TestSnapshotWithDeposit:

    def test_half_blockage_dp_ratio(self):
        """At t = t_block/2, uniform deposit → 16× ΔP."""
        r0 = D_M / 2
        t_half = r0 / V_R_CHEN_49_5BAR / 2
        snap = solve_snapshot(P_PA, T_K, Q_G, Q_L, D_M, L_M, t_s=t_half,
                              n_axial=100)
        assert snap.total_dp_ratio == pytest.approx(16.0, rel=0.05)

    def test_full_blockage(self):
        r0 = D_M / 2
        t_full = r0 / V_R_CHEN_49_5BAR
        snap = solve_snapshot(P_PA, T_K, Q_G, Q_L, D_M, L_M, t_s=t_full,
                              n_axial=100)
        assert snap.blocked is True
        assert snap.total_dp_ratio == float("inf")

    def test_deposit_increases_with_time(self):
        snap1 = solve_snapshot(P_PA, T_K, Q_G, Q_L, D_M, L_M, t_s=0.1,
                               n_axial=50)
        snap2 = solve_snapshot(P_PA, T_K, Q_G, Q_L, D_M, L_M, t_s=0.5,
                               n_axial=50)
        assert snap2.hydrate_mass_kg > snap1.hydrate_mass_kg

    def test_dp_increases_with_time(self):
        snap1 = solve_snapshot(P_PA, T_K, Q_G, Q_L, D_M, L_M, t_s=0.1,
                               n_axial=50)
        snap2 = solve_snapshot(P_PA, T_K, Q_G, Q_L, D_M, L_M, t_s=0.5,
                               n_axial=50)
        assert snap2.total_dp_ratio > snap1.total_dp_ratio


# ═══════════════════════════════════════════════════════════════ Timeline


class TestTimeline:

    @pytest.fixture(scope="class")
    def tl(self):
        return solve_timeline(P_PA, T_K, Q_G, Q_L, D_M, L_M,
                              n_time=10, n_axial=50)

    def test_returns_namedtuple(self, tl):
        assert isinstance(tl, CoupledTimeline)

    def test_snapshot_count(self, tl):
        assert len(tl.snapshots) == 10
        assert len(tl.t_s) == 10

    def test_starts_at_zero(self, tl):
        assert tl.t_s[0] == 0.0

    def test_blockage_time_finite(self, tl):
        assert math.isfinite(tl.t_block_s)
        assert tl.t_block_s > 0

    def test_dp2x_less_than_block(self, tl):
        assert tl.t_dp2x_s < tl.t_block_s

    def test_dp_ratio_monotonic(self, tl):
        dps = [s.total_dp_ratio for s in tl.snapshots]
        finite_dps = [d for d in dps if math.isfinite(d)]
        for i in range(1, len(finite_dps)):
            assert finite_dps[i] >= finite_dps[i - 1] - 1e-10

    def test_hydrate_mass_monotonic(self, tl):
        masses = [s.hydrate_mass_kg for s in tl.snapshots]
        for i in range(1, len(masses)):
            assert masses[i] >= masses[i - 1] - 1e-15

    def test_first_snapshot_clean(self, tl):
        assert tl.snapshots[0].total_dp_ratio == pytest.approx(1.0)
        assert tl.snapshots[0].blocked is False

    def test_zero_growth_no_blockage(self):
        tl = solve_timeline(P_PA, T_K, Q_G, Q_L, D_M, L_M,
                            v_r_ms=0.0, t_max_s=5.0, n_time=5, n_axial=30)
        assert tl.t_block_s == float("inf")
        for snap in tl.snapshots:
            assert snap.total_dp_ratio == pytest.approx(1.0)
            assert snap.blocked is False


# ═══════════════════════════════════════════════════════════════ Design point


class TestDesignPoint:

    def test_returns_dict(self):
        dp = design_point()
        assert isinstance(dp, dict)
        assert "design_case" in dp
        assert "timescales" in dp
        assert "snapshots" in dp

    def test_timescales(self):
        dp = design_point()
        assert dp["timescales"]["t_block_s"] == pytest.approx(2.62, rel=0.01)
        assert dp["timescales"]["t_dp2x_s"] < dp["timescales"]["t_block_s"]

    def test_t0_clean(self):
        dp = design_point()
        assert dp["snapshots"]["t=0"]["total_dp_ratio"] == pytest.approx(1.0)
        assert dp["snapshots"]["t=0"]["blocked"] is False

    def test_half_blocked(self):
        dp = design_point()
        assert dp["snapshots"]["t=t_block/2"]["total_dp_ratio"] == pytest.approx(16.0, rel=0.1)

    def test_full_blocked(self):
        dp = design_point()
        assert dp["snapshots"]["t=t_block"]["blocked"] is True

    def test_status_flags(self):
        dp = design_point()
        assert "coupling" in dp["status"]
        assert "UNVALIDATED" in dp["status"]["model"]


# ═══════════════════════════════════════════════════════════════ Cross-checks


class TestCrossChecks:

    def test_subcooling_matches_hydro(self):
        """Coupled subcooling should match reactor_hydro."""
        snap = solve_snapshot(P_PA, T_K, Q_G, Q_L, D_M, L_M, t_s=0, n_axial=50)
        assert snap.subcooling_K == pytest.approx(snap.hydro_state.subcooling_K)

    def test_teq_matches_hydro(self):
        snap = solve_snapshot(P_PA, T_K, Q_G, Q_L, D_M, L_M, t_s=0, n_axial=50)
        assert snap.T_eq_K == pytest.approx(snap.hydro_state.T_eq_K)

    def test_mass_density_ratio(self):
        """hydrate_mass = hydrate_volume × RHO_HYDRATE."""
        from mh100.calculations.dynamic_plugging import RHO_HYDRATE
        snap = solve_snapshot(P_PA, T_K, Q_G, Q_L, D_M, L_M, t_s=1.0, n_axial=50)
        assert snap.hydrate_mass_kg == pytest.approx(
            snap.hydrate_volume_m3 * RHO_HYDRATE, rel=1e-10
        )

    def test_ch4_proportional_to_mass(self):
        """CH₄ consumed ∝ hydrate mass / M_hydrate."""
        from mh100.calculations.dynamic_plugging import M_HYDRATE
        snap = solve_snapshot(P_PA, T_K, Q_G, Q_L, D_M, L_M, t_s=1.0, n_axial=50)
        expected_mol = snap.hydrate_mass_kg / M_HYDRATE
        assert snap.ch4_consumed_mol == pytest.approx(expected_mol, rel=1e-10)
