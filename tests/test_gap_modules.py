import math

import pytest

from mh100.calculations import (detection as det, induction_statistics as ist, safety_release as sr, solubility as sol,
                                 startup as su, stopped_flow as sf)


# solubility
def test_solubility_reproduces_boettger_within_scatter():
    f = sol.fit()
    assert f["n"] == 14 and f["rel_rms"] < 0.08
    assert sol.molality(5.701e6, 283.14) == pytest.approx(0.0920, rel=0.06)


def test_solubility_matches_chen_ratio():
    assert 1 / sol.mole_fraction(50e5, 273.15) == pytest.approx(571, rel=0.08)   # chen_model CH4_TO_H2O_SOLUBILITY_RATIO


def test_solubility_trends_and_flags():
    assert sol.molality(80e5, 278.15) > sol.molality(50e5, 278.15) > sol.molality(30e5, 278.15)
    assert sol.is_extrapolated(278.15) and not sol.is_extrapolated(283.14)


# stopped flow
def test_charge_stoichiometry_gas_limited():
    v = math.pi * (50e-6) ** 2 * 0.05
    c = sf.charge(v, 0.648, 2425.0)
    assert c["gas_limited"] and 0.4 < c["water_convertible_frac"] < 0.5


def test_film_consumption_hand_calc():
    # 2 pi r v delta rho_h/M_h : 2pi*50e-6*124e-6*10e-6*920/(0.016043+5.75*0.01801528)
    expect = 2 * math.pi * 50e-6 * 124e-6 * 10e-6 * 920 / (0.016043 + 5.75 * 0.01801528)
    assert sf.film_consumption_mol_s(50e-6, 124e-6, 10e-6) == pytest.approx(expect)


def test_isolated_pressure_drop_linear():
    assert sf.isolated_pressure_drop(0.01, 1.0, 50e5) == pytest.approx(5e4)


# induction statistics
def test_exponential_ci_contains_mean_and_matches_normal_limit():
    mean, lo, hi = ist.exponential_mean_ci(400, 400.0)
    assert lo < 1.0 < hi and (hi - 1.0) == pytest.approx(0.105, abs=0.01)     # ~1.96/sqrt(400)=0.098 plus skew
    assert ist.weibull_cv(1.0) == pytest.approx(1.0)
    assert ist.runs_for_mean(0.2, 1.0) == pytest.approx(97, abs=1)


def test_campaign_censoring_increases_runs():
    c = ist.campaign(1800.0, 2.0, 0.2)
    assert c["runs"] > c["events_needed"] and c["p_event"] == pytest.approx(1 - math.exp(-2))
    assert c["expected_run_s"] < 2 * 1800.0


# safety
def test_choked_flow_hand_calc():
    g = 1.31
    expect = 0.7 * math.pi * (50e-6) ** 2 * 50e5 * math.sqrt(g / (518.28 * 278.15)) * (2 / (g + 1)) ** ((g + 1) / (2 * (g - 1)))
    assert sr.choked_mass_flow(50e5, 278.15, 50e-6) == pytest.approx(expect)


def test_lfl_timing():
    assert sr.time_to_lfl(1e-9, 0.2e-3 / 60, 0.12e-3) == math.inf          # tiny leak diluted by purge
    t = sr.time_to_lfl(60e-6, 0.2e-3 / 60, 0.12e-3)
    assert 0.05 < t < 0.2
    assert sr.max_leak_for_lfl(1.0) == pytest.approx(0.044 / 0.956)


def test_stored_energy_positive_and_scales():
    assert sr.stored_energy_j(1e-6, 50e5) > 0
    assert sr.stored_energy_j(2e-6, 50e5) == pytest.approx(2 * sr.stored_energy_j(1e-6, 50e5))


# startup
def test_gas_capacitance():
    v, q = 65e-6, 1.84e-9 / 60
    assert su.gas_time_constant_s(v, q) == pytest.approx(v / q)
    assert su.pressure_step_time_s(v, q, 45e5, 50e5) == pytest.approx(v / q * math.log(50 / 45))
    assert su.dp_dt_pa_s(50e5, q, v) == pytest.approx(50e5 * q / v)


# detection
def test_detection_pixels_and_annulus():
    assert det.pixels_across_film(10e-6, 3.45e-6, 10) == pytest.approx(29, abs=0.5)
    assert det.min_film_optical_m(3.45e-6, 10, 0.25) == pytest.approx(0.61 * 550e-9 / 0.25)
    dp = det.annulus_dp_pa(3.1e-11, 1.5e-3, 0.7e-3, 50e-6, 0.18e-6)
    assert dp > 1e7
    assert det.constriction_dp_ratio(10e-6, 50e-6, 1.0) == pytest.approx((50 / 40) ** 4)
    assert det.min_film_pressure_m(1000.0, 100.0, 50e-6, 1.0) < det.min_film_pressure_m(1000.0, 100.0, 50e-6, 0.1)


def test_schematic_sizing_keeps_vent_below_lfl():
    from mh100.validation import fluidic_schematic as fs
    s = fs.sizing()
    assert s["std_line"] < 0.5 * s["v_lfl"]                 # full vent of the gas line < 50 % of enclosure LFL
    assert fs.MFC_FS_SCCM < 0.2 * s["lfl_leak_sccm"]        # wide-open MFC far below the purge-dilutable leak
    assert s["tau"] < 600                                   # gas-side time constant under 10 min
