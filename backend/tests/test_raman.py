"""Raman classification and physics bridge tests."""
from __future__ import annotations

import numpy as np
import pytest


def test_classify_gas_only():
    from mh100_app.physics import classify_raman
    x = np.linspace(2880, 2940, 200).tolist()
    y = (80 * np.exp(-0.5 * ((np.array(x) - 2916) / 3) ** 2) + np.random.normal(0, 0.3, 200)).tolist()
    result = classify_raman(x, y, resolution_cm1=4.0)
    # should NOT be "hydrate" — gas or inconclusive both acceptable
    assert result["label"] != "hydrate"


def test_classify_hydrate():
    from mh100_app.physics import classify_raman
    x = np.linspace(2880, 2940, 200).tolist()
    xarr = np.array(x)
    y = (60 * np.exp(-0.5 * ((xarr - 2904) / 2.5) ** 2)
         + 15 * np.exp(-0.5 * ((xarr - 2915) / 2) ** 2)
         + 20 * np.exp(-0.5 * ((xarr - 2916) / 3) ** 2)
         + np.random.normal(0, 0.3, 200)).tolist()
    result = classify_raman(x, y, resolution_cm1=4.0)
    assert result["label"] == "hydrate"
    assert result["kind"] == "inferred"
    assert "limitation" in result or "limitations" in result or "note" in result


def test_equilibrium_temperature():
    from mh100_app.physics import t_eq_c
    teq = t_eq_c(50.0)
    assert 5 < teq < 10, f"Teq at 50 bar should be ~7 °C, got {teq}"


def test_fluid_estimate():
    from mh100_app.physics import fluid_estimate_c
    t_fluid, sigma = fluid_estimate_c(4.4)
    assert abs(t_fluid - 4.74) < 0.2
    assert sigma > 0


def test_plugging_unavailable():
    from mh100_app.physics import plugging_prediction
    p = plugging_prediction()
    assert p["available"] is False


def test_restriction_indicator():
    from mh100_app.physics import restriction_indicator
    r = restriction_indicator(3.0, 3.0)
    assert r["level"] == "none"
    r = restriction_indicator(9.0, 3.0)
    assert r["level"] in ("developing", "severe")
