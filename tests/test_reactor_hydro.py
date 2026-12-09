"""Tests for the reactor-level hydrodynamics driver (roadmap item 3).

Verifies that compute() reproduces the design-basis numbers from
docs/design_basis.md §3 and that sweep/envelope functions run cleanly
with correct flags and physics checks.
"""
import math
import pytest

from mh100.calculations import fluids
from mh100.calculations.reactor_hydro import (
    ReactorState, compute, design_case, sweep, chen_envelope_sweep,
    CHEN_P_BAR, CHEN_DT_K,
)


# ---------------------------------------------------------------------------
# §3 design case: 50 bar, 5 °C, 100 µm, 50 mm, 0.1 sccm CH₄, 1 µL/min H₂O
# ---------------------------------------------------------------------------

@pytest.fixture
def dc():
    return design_case()


class TestDesignCase:
    """Numbers must match docs/design_basis.md §3 within tolerance."""

    def test_volume(self, dc):
        assert dc.V_m3 == pytest.approx(0.3927e-9, rel=1e-3)

    def test_z_factor(self, dc):
        # §3: "0.891 CoolProp"
        assert dc.Z == pytest.approx(0.891, abs=0.002)

    def test_gas_flow_actual(self, dc):
        # §3: 1.844 µL/min (CoolProp Z) or 1.862 (Z=0.90)
        assert dc.Q_g_r_m3s * 1e9 * 60 == pytest.approx(1.84, abs=0.03)

    def test_residence_time(self, dc):
        # §3: "8.23 / 8.28 s"
        assert dc.tau_s == pytest.approx(8.28, abs=0.1)

    def test_liquid_dp(self, dc):
        # §3: "5.09 (µ=1.5 mPa·s) / 5.13"
        assert dc.dp_liq_mbar == pytest.approx(5.1, abs=0.2)

    def test_re_liquid(self, dc):
        # §3: "0.14"
        assert dc.Re_l == pytest.approx(0.14, abs=0.01)

    def test_subcooling(self, dc):
        # §3: "1.57 K subcooling"
        assert dc.subcooling_K == pytest.approx(1.57, abs=0.05)

    def test_t_eq(self, dc):
        # §3: "50 bar 6.56 °C"
        assert dc.T_eq_K - 273.15 == pytest.approx(6.56, abs=0.05)

    def test_not_below_freezing(self, dc):
        assert not dc.below_freezing

    def test_methane_limited(self, dc):
        # §3: "methane-limited; max water conversion 46 %"
        assert not dc.water_limited  # water is in excess → gas is limiting

    def test_stoich_ratio(self, dc):
        # §3: "water:CH₄ 12.4:1 vs 5.75"
        ratio = dc.n_w_mol / dc.n_g_mol
        assert ratio == pytest.approx(12.4, rel=0.15)  # rough check vs §3


class TestDesignCasePhysics:
    """Physics consistency checks on the design-case numbers."""

    def test_ca_in_bretherton_range(self, dc):
        # Bretherton valid for Ca < ~5e-3
        assert dc.Ca < 5e-3

    def test_laminar(self, dc):
        assert dc.Re_l < 2000
        assert dc.Re_g < 2000

    def test_gravity_negligible(self, dc):
        # Bo << 1 means surface tension dominates gravity
        assert dc.Bo < 0.01

    def test_film_thin(self, dc):
        # Film should be much thinner than the capillary radius
        assert dc.film_m < dc.d_m / 10

    def test_gas_holdup_bounded(self, dc):
        assert 0 < dc.eps_g < 1
        assert dc.eps_g <= dc.beta  # Bretherton slip reduces holdup vs no-slip

    def test_sigma_positive(self, dc):
        assert dc.sigma_Nm > 0

    def test_bubble_cap_dp_positive(self, dc):
        assert dc.dp_bubble_cap_Pa > 0


class TestDesignCaseFlags:
    """Verify that the driver correctly flags known issues."""

    def test_slug_flow_flag(self, dc):
        assert any("ASSUMED slug flow" in f for f in dc.flags)

    def test_ift_extrapolation_flag(self, dc):
        # 278.15 K is at/beyond the boundary of the Yasuda 2016 data
        assert any("IFT extrapolated" in f for f in dc.flags)

    def test_2ph_dp_artifact_flag(self, dc):
        # At the design case the homogeneous 2-phase ΔP is below liquid-only
        assert any("gas-rich mixture viscosity artifact" in f for f in dc.flags)


# ---------------------------------------------------------------------------
# Edge cases and input validation
# ---------------------------------------------------------------------------

class TestInputValidation:

    def test_negative_pressure_raises(self):
        with pytest.raises(ValueError, match="positive"):
            compute(-1e5, 278.15, 1e-9, 1e-12)

    def test_negative_temperature_raises(self):
        with pytest.raises(ValueError, match="positive"):
            compute(50e5, -10.0, 1e-9, 1e-12)

    def test_zero_flow_raises(self):
        with pytest.raises(ValueError, match="at least one flow"):
            compute(50e5, 278.15, 0.0, 0.0)

    def test_negative_flow_raises(self):
        with pytest.raises(ValueError, match="non-negative"):
            compute(50e5, 278.15, -1e-9, 1e-12)

    def test_gas_only_works(self):
        """Pure gas flow (Q_l=0) should compute without error."""
        s = compute(50e5, 278.15, 0.1 * fluids.SCCM_TO_M3S, 0.0)
        assert s.beta == pytest.approx(1.0)
        assert s.j_l_ms == 0.0

    def test_liquid_only_works(self):
        """Pure liquid flow (Q_g=0) should compute without error."""
        s = compute(50e5, 278.15, 0.0, 1.0 * fluids.ULMIN_TO_M3S)
        assert s.beta == pytest.approx(0.0)
        assert s.j_g_ms == 0.0


# ---------------------------------------------------------------------------
# Below-freezing flag
# ---------------------------------------------------------------------------

class TestBelowFreezing:

    def test_below_freezing_flagged(self):
        # CoolProp refuses liquid water below the melting curve, so we can't
        # actually run compute() at T < 273 K.  Instead, test that the flag
        # logic works by checking a point just above freezing (where CoolProp
        # still works) and verifying the flag is NOT set, then verify the
        # below_freezing helper itself.
        from mh100.calculations.equilibrium import below_freezing
        assert below_freezing(272.0)
        assert not below_freezing(274.0)
        # At 30 bar, dT=5K → T ≈ 269.5 K → below freezing. The design_basis
        # §4 notes 8 of 55 points are below 0°C. We just can't compute water
        # properties there with CoolProp.
        # Verify the chen_envelope_sweep skips such points (T < 263.15 K):
        results = chen_envelope_sweep(Q_l_ulmin_list=(1.0,))
        valid = [r for r in results if r is not None]
        # All valid results should have T ≥ 263.15 K
        for r in valid:
            assert r.T_K >= 263.15

    def test_above_freezing_not_flagged(self):
        s = design_case()
        assert not s.below_freezing


# ---------------------------------------------------------------------------
# Sweep
# ---------------------------------------------------------------------------

class TestSweep:

    def test_basic_sweep(self):
        results = sweep(
            [50e5], [278.15], [0.1 * fluids.SCCM_TO_M3S], [1.0 * fluids.ULMIN_TO_M3S]
        )
        assert len(results) == 1
        assert results[0] is not None

    def test_sweep_cartesian_size(self):
        results = sweep([30e5, 50e5], [275.0, 278.0], [1e-9], [1e-11, 5e-11])
        assert len(results) == 2 * 2 * 1 * 2


class TestChenEnvelope:

    def test_runs(self):
        results = chen_envelope_sweep()
        valid = [r for r in results if r is not None]
        # 6 pressures × 5 subcoolings × 4 flows = 120 max; some skipped for T < 263.15 K
        assert len(results) <= 120
        assert len(valid) > 50  # most should work

    def test_subcoolings_match_requested(self):
        results = chen_envelope_sweep(Q_l_ulmin_list=(1.0,))
        valid = [r for r in results if r is not None]
        for r in valid:
            # subcooling should be one of the CHEN_DT_K values
            assert any(abs(r.subcooling_K - dT) < 0.05 for dT in CHEN_DT_K)

    def test_no_extreme_re(self):
        """All Chen-envelope points should be safely laminar."""
        results = chen_envelope_sweep()
        for r in [r for r in results if r is not None]:
            assert r.Re_l < 100  # well below transition

    def test_all_have_slug_flow_flag(self):
        results = chen_envelope_sweep(Q_l_ulmin_list=(1.0,))
        for r in [r for r in results if r is not None]:
            assert any("ASSUMED slug flow" in f for f in r.flags)


# ---------------------------------------------------------------------------
# Frozen dataclass
# ---------------------------------------------------------------------------

class TestFrozen:

    def test_immutable(self):
        s = design_case()
        with pytest.raises(AttributeError):
            s.P_pa = 1.0

    def test_convenience_properties(self):
        s = design_case()
        assert s.P_bar == pytest.approx(50.0)
        assert s.T_C == pytest.approx(5.0)
        assert s.tau_min == pytest.approx(s.tau_s / 60)
        assert s.dp_liq_mbar == pytest.approx(s.dp_liq_Pa / 100)


# ---------------------------------------------------------------------------
# Cross-checks with individual primitives (no double-counting)
# ---------------------------------------------------------------------------

class TestPrimitiveCrossCheck:
    """Verify the driver is calling the right primitive with the right args."""

    def test_hagen_poiseuille_matches(self, dc):
        from mh100.calculations.pressure_drop import hagen_poiseuille
        expected = hagen_poiseuille(dc.mu_w, dc.L_m, dc.Q_l_m3s, dc.d_m)
        assert dc.dp_liq_Pa == pytest.approx(expected)

    def test_bretherton_film_matches(self, dc):
        from mh100.calculations.hydrodynamics import bretherton_film
        expected = bretherton_film(dc.d_m, dc.Ca)
        assert dc.film_m == pytest.approx(expected)

    def test_gas_holdup_matches(self, dc):
        from mh100.calculations.hydrodynamics import gas_holdup
        from mh100.calculations.residence_time import no_slip_gas_fraction
        beta = no_slip_gas_fraction(dc.Q_g_r_m3s, dc.Q_l_m3s)
        expected = gas_holdup(beta, dc.Ca)
        assert dc.eps_g == pytest.approx(expected)

    def test_volume_matches(self, dc):
        from mh100.calculations.geometry import volume
        assert dc.V_m3 == pytest.approx(volume(dc.d_m, dc.L_m))


# ---------------------------------------------------------------------------
# Doc matches generator
# ---------------------------------------------------------------------------

class TestDocMatchesGenerator:

    def test_doc_matches_generator(self):
        from mh100.calculations.reactor_hydro import _md, _DOC
        expected = _md()
        assert _DOC.exists(), f"Doc not found at {_DOC}"
        actual = _DOC.read_text(encoding="utf-8")
        assert actual == expected, (
            "docs/reactor_hydrodynamics.md is stale — regenerate with:\n"
            "  python -m mh100.calculations.reactor_hydro"
        )

    def test_verify_zero_problems(self):
        from mh100.calculations.reactor_hydro import verify
        problems = verify()
        assert problems == [], f"Verification problems: {problems}"
