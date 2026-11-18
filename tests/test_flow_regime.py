"""Tests for the flow-regime assessment module (gap-assessment §3).

Two concerns dominate here: (1) the pure `classify()` logic must put synthetic operating points in
the right zone and, crucially, must NEVER silently claim slug flow where it is not supported; and
(2) the honesty flags (UNVALIDATED-for-MH-100, placeholder-threshold) must always be present, since
the whole point of the module is to stop the unflagged "assume slug a priori" behaviour.
"""
import math

import pytest

from mh100.calculations import flow_regime as fr
from mh100.calculations import reactor_hydro


@pytest.fixture(scope="module")
def dc():
    return reactor_hydro.design_case()


class TestClassifyPureLogic:
    def test_design_like_point_supports_slug(self):
        # tiny Eo, tiny gas Weber -> surface-tension-dominated, slug supported
        label, st_dom, slug, flags = fr.classify(We_gs=1e-6, We_ls=1e-4, Eo=2e-3)
        assert st_dom is True
        assert slug is True
        assert "supported" in label

    def test_high_gas_weber_withdraws_slug_support(self):
        # surface-tension-dominated but gas inertia above the crossover -> NOT slug
        label, st_dom, slug, flags = fr.classify(We_gs=5.0, We_ls=1e-3, Eo=1e-2)
        assert st_dom is True
        assert slug is False
        assert "annular" in label.lower()
        # the explicit "assumption NOT supported" flag must appear
        assert any("NOT supported" in f for f in flags)

    def test_large_eotvos_leaves_surface_tension_regime(self):
        # Eo above (2π)^2 -> gravity-influenced, slug not supported regardless of Weber
        label, st_dom, slug, flags = fr.classify(We_gs=1e-9, We_ls=1e-9, Eo=50.0)
        assert st_dom is False
        assert slug is False
        assert "gravity" in label.lower()

    def test_eo_crit_is_four_pi_squared(self):
        assert fr.EO_SURFACE_TENSION_CRIT == pytest.approx((2 * math.pi) ** 2)

    def test_onset_threshold_is_overridable(self):
        # with a stricter onset, a point that passed at 1.0 now fails
        _, _, slug_default, _ = fr.classify(We_gs=0.5, We_ls=1e-3, Eo=1e-2)
        _, _, slug_strict, _ = fr.classify(We_gs=0.5, We_ls=1e-3, Eo=1e-2, we_gs_annular_onset=0.1)
        assert slug_default is True
        assert slug_strict is False

    def test_honesty_flags_always_present(self):
        for args in [(1e-6, 1e-4, 2e-3), (5.0, 1e-3, 1e-2), (1e-9, 1e-9, 50.0)]:
            _, _, _, flags = fr.classify(*args)
            assert any("UNVALIDATED" in f for f in flags), args
            assert any("placeholder" in f for f in flags), args


class TestAssessFromState:
    def test_design_case_is_surface_tension_dominated(self, dc):
        a = fr.assess(dc)
        assert a.surface_tension_dominated is True
        assert a.gravity_strongly_negligible is True   # Eo << 1 at 100 µm
        assert a.Eo < 1e-2

    def test_design_case_supports_slug(self, dc):
        a = fr.assess(dc)
        assert a.taylor_slug_supported is True
        assert a.slug_assumption_holds is True
        assert a.We_gs < 1.0

    def test_per_phase_weber_matches_primitive(self, dc):
        # We_gs reconstructed in assess() must equal the hydrodynamics.weber primitive
        from mh100.calculations import hydrodynamics as hd
        a = fr.assess(dc)
        expect_gs = hd.weber(dc.rho_g, dc.j_g_ms, dc.d_m, dc.sigma_Nm)
        expect_ls = hd.weber(dc.rho_w, dc.j_l_ms, dc.d_m, dc.sigma_Nm)
        assert a.We_gs == pytest.approx(expect_gs)
        assert a.We_ls == pytest.approx(expect_ls)


class TestAssessPoint:
    def test_design_point_matches_state_assessment(self):
        from mh100.calculations import fluids
        a_pt = fr.assess_point(
            P_pa=50e5, T_K=273.15 + 5,
            Q_g_std_m3s=0.1 * fluids.SCCM_TO_M3S,
            Q_l_m3s=1.0 * fluids.ULMIN_TO_M3S,
            d_m=100e-6,
        )
        a_st = fr.assess(reactor_hydro.design_case())
        # same physics, same conclusion
        assert a_pt.taylor_slug_supported == a_st.taylor_slug_supported
        assert a_pt.We_gs == pytest.approx(a_st.We_gs, rel=1e-9)

    def test_rejects_bad_geometry(self):
        with pytest.raises(ValueError):
            fr.assess_point(50e5, 278.15, 1e-10, 1e-10, d_m=0.0)


def test_verify_clean():
    assert fr.verify() == []
