"""CO2 + water hydrate equilibrium (L-H-V, Klauda-Sandler via P2F, cached): range, shape, provenance, gas selection."""
import json
import math

import numpy as np
import pytest

from mh100.calculations import equilibrium as eq


def test_cached_co2_curve_is_smooth_increasing_and_inside_lhv():
    m = eq.co2_curve()
    assert (m.p_min, m.p_max) == (15e5, 44.5e5)
    assert np.all(np.diff(m.T) > 0) and np.max(np.abs(np.diff(m.T, 2))) < 0.02
    assert m.T.min() > eq.WATER_FREEZE_K                          # above the ice point
    assert m.T.max() < 283.2                                      # below the Q2 quadruple point (~283 K)
    # Clausius-Clapeyron slope of the curve: a CO2 hydrate dissociation enthalpy in the expected tens of kJ/mol
    slope = np.polyfit(1 / m.T, np.log(m.P), 1)[0]
    assert 50e3 < -slope * 8.314 < 110e3


def test_co2_curve_refuses_outside_its_range_and_records_its_provenance():
    m = eq.co2_curve()
    with pytest.raises(ValueError):
        m.t_eq(10e5)                                              # ice side
    with pytest.raises(ValueError):
        m.t_eq(50e5)                                              # CO2 liquid above Q2
    meta = m.metadata()
    assert "CO2" in meta["provenance"]["source"] and "MODEL ONLY" in meta["validation_status"]
    assert json.loads(eq.CO2_CACHE_JSON.read_text(encoding="utf-8"))["call"].startswith("model.KlaudaSandler2003([7]")


def test_co2_hydrate_is_stable_at_a_higher_temperature_than_needed_for_methane_at_the_same_pressure():
    # at 30 bar CO2 hydrate is stable to ~280 K, while methane hydrate at 30 bar is only stable to ~273-275 K
    t_co2 = eq.co2_curve().t_eq(30e5)
    assert 279.5 < t_co2 < 281.0
    t_ch4 = eq.CachedCurve().t_eq(30e5)
    assert t_co2 - t_ch4 > 4


def test_gas_selection_never_falls_back_to_another_gas():
    assert eq.gas_key("CO2") == eq.gas_key("co₂") == eq.gas_key("Carbon dioxide") == "CO2"
    assert eq.gas_key("CH4") == eq.gas_key("Methane") == "CH4"
    assert eq.gas_key("N2") is None and eq.gas_key("") is None
    assert math.isclose(eq.model_for_gas("CO2").t_eq(26.5e5), eq.co2_curve().t_eq(26.5e5))
    with pytest.raises(eq.EquilibriumError, match="no hydrate equilibrium curve"):
        eq.model_for_gas("N2")
