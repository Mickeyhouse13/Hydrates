"""Equilibrium interface, primary-model behaviour and validation. Live-P2F tests skip outside the pinned py<=3.12 env."""
import json
import math
import numpy as np
import pytest

from mh100.calculations import equilibrium as eq
from mh100.validation import equilibrium_validation as val
from mh100.validation import subcooling_points as sp

BAR = 1e5


def live_or_skip():
    try:
        return eq.P2FKlaudaSandler()
    except eq.EquilibriumError as e:
        pytest.skip(f"pinned p2f not importable here: {e}")


# ---------- interface / units ----------
def test_interface_rejects_bad_pressure():
    m = eq.CachedCurve()
    for bad in (0.0, -1.0, float("nan"), float("inf")):
        with pytest.raises(ValueError):
            m.t_eq(bad)


def test_rejects_out_of_range_no_extrapolation():
    m = eq.CachedCurve()
    with pytest.raises(ValueError):
        m.t_eq(5 * BAR)
    with pytest.raises(ValueError):
        m.t_eq(200 * BAR)


def test_gauge_vs_absolute_confusion_is_visible():
    m = eq.CachedCurve()
    # treating 50 bar GAUGE as absolute would be ~1 bar low: ~0.2 K error, which matters at 1 K subcooling
    assert m.t_eq(51.01325 * BAR) - m.t_eq(50 * BAR) > 0.1


def test_subcooling_sign_and_difference():
    m = eq.CachedCurve()
    te = m.t_eq(50 * BAR)
    assert m.subcooling(50 * BAR, te - 3.0) == pytest.approx(3.0)
    assert m.t_fluid_for_subcooling(50 * BAR, 5.0) == pytest.approx(te - 5.0)


# ---------- cached curve provenance ----------
def test_cache_provenance_and_pin():
    meta = json.loads(eq.CACHE_JSON.read_text(encoding="utf-8"))
    assert meta["p2f_version"] == eq.PINNED_P2F_VERSION
    assert meta["python"].startswith("3.12")
    assert meta["validation_status"].startswith("CHECKED vs experiment")
    assert "pure methane" in " ".join(meta["assumptions"])


def test_curve_monotonic_and_above_quadruple_region():
    m = eq.CachedCurve()
    P = np.linspace(30 * BAR, 80 * BAR, 51)
    T = np.array([m.t_eq(p) for p in P])
    assert np.all(np.diff(T) > 0)
    assert T.min() > eq.WATER_FREEZE_K


def test_primary_model_returns_metadata_with_status():
    md = eq.primary_model().metadata()
    assert "CSMGem" in md["validation_status"] and "NOT available" in md["validation_status"]


# ---------- live model ----------
@pytest.mark.parametrize("P_bar,lo,hi", [(30, 274.3, 274.7), (50, 279.5, 279.9), (80, 284.0, 284.4)])
def test_live_values_in_expected_bands(P_bar, lo, hi):
    assert lo < live_or_skip().t_eq(P_bar * BAR) < hi


def test_live_guess_independence():
    m = live_or_skip()
    for P in (30e5, 50e5, 80e5):
        r = [m._solve(P, g) for g in (273.5, 276.0, 280.0, 284.0, 290.0)]
        assert max(r) - min(r) < 1e-3


def test_live_library_hazard_ice_branch_guess_is_rejected():
    """p2f picks the ice branch when the initial guess is < 273.15 K and returns garbage (T~299 K at 50 bar)
    without raising; the wrapper must reject it."""
    with pytest.raises(eq.EquilibriumError):
        live_or_skip()._solve(50e5, 270.0)


def test_live_matches_cache_offgrid():
    m, c = live_or_skip(), eq.CachedCurve()
    for P in (31.3e5, 44.7e5, 57.9e5, 66.1e5, 73.3e5, 79.4e5):
        assert abs(m.t_eq(P) - c.t_eq(P)) < 1e-3


def test_live_rejects_below_freezing_branch():
    with pytest.raises(eq.EquilibriumError):
        live_or_skip().t_eq(20 * BAR)


# ---------- validation vs experiment (quantified, not tuned) ----------
# Acceptance criteria: max |dT| <= 0.5 K and |bias| <= 0.25 K, i.e. no worse than the disagreement between
# experimental datasets themselves (Chen vs NIST 0.38 K mean / 0.63 K max; Boettger vs Chen 0.19 K mean / 0.43 K max).
def _metrics(name):
    ds, _ = val.datasets()
    return val.summarize(val.errors(eq.CachedCurve(), {name: ds[name]}))[name]


def test_validation_vs_boettger2016():
    s = _metrics("boettger2016")
    assert s["n"] == 13
    assert s["max_abs_K"] < 0.5 and abs(s["bias_K"]) < 0.25 and s["RMSE_K"] < 0.3
    assert abs(s["pressure_equiv_bias_pct"]) < 3.0          # observed -1.7 %: model pressure low at fixed T


def test_validation_vs_chen_measured():
    s = _metrics("chen2017_measured")
    assert s["max_abs_K"] < 0.5 and s["RMSE_K"] < 0.3 and abs(s["bias_K"]) < 0.15


def test_validation_vs_nist156_within_dataset_scatter():
    s = _metrics("nist156_via_chen")
    assert s["max_abs_K"] < 0.65


def test_boettger_table3_transcription():
    b = eq.boettger2016()
    assert len(b.T) == 13 and b.T.min() == pytest.approx(274.19) and b.P.max() == pytest.approx(8.895e6)
    # transcription check against the paper's own fit eq.(1) (mean/max abs dev 0.034/0.076 MPa)
    dev = np.array([abs(p - eq.boettger2016_eq1(t)) / 1e6 for t, p in zip(b.T, b.P)])
    assert dev.mean() < 0.05 and dev.max() < 0.09


def test_model_vs_boettger_own_fit_within_literature_scatter():
    f = val.boettger_fit_comparison(eq.CachedCurve())
    assert f["max_abs_dP_MPa"] < 0.25


def test_validation_report_marks_missing_benchmark():
    _, status = val.datasets()
    assert status["csmgem"].startswith("NOT AVAILABLE")
    assert status["boettger2016"] == "used"


# ---------- operating points ----------
def test_operating_point_grid_and_flags():
    df = sp.operating_points(eq.CachedCurve())
    assert len(df) == len(sp.PRESSURES_BAR) * len(sp.SUBCOOLING_K)
    assert set(df.dT_sub_K) == {1, 2, 3, 4, 5}
    r = df[(df.P_bar_abs == 30) & (df.dT_sub_K == 1)].iloc[0]
    assert r.T_fluid_K == pytest.approx(r.Teq_K - 1.0, abs=1e-3)
    assert df[(df.P_bar_abs == 30) & (df.dT_sub_K >= 2)]["below_273.15K_ice_risk"].all()  # 30 bar: >=2 K is below 0 C
    assert not df[(df.P_bar_abs == 50)]["below_273.15K_ice_risk"].any()
    assert (df["validation_status"].str.contains("CSMGem")).all()
