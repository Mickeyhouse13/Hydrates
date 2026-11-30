"""V3 trial geometry checks (CAD optional; full rebuild needs cadquery)."""
from __future__ import annotations

import importlib.util
import pathlib
import sys

import pytest

ROOT = pathlib.Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/build_platform_v3_xrr1.py"

def _module():
    pytest.importorskip("cadquery")
    spec = importlib.util.spec_from_file_location("build_platform_v3_xrr1", SCRIPT)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module

def test_v3_source_is_existing_v2_platform():
    m = _module()
    assert m.V2_STEP.name == "platform_v2.step"
    assert m.DEFAULT_PRINT_DIAMETERS == (78.5,79.5,80.5)
    assert m.SQUARE_CENTRE_PROVISIONAL == (9.0, 7.0)

def test_trial_boss_is_additive_and_retains_upper_body():
    cq = pytest.importorskip("cadquery")
    m = _module()
    if not m.V2_STEP.exists():
        pytest.skip("Existing V2 STEP not included in current checkout")
    base = cq.importers.importStep(str(m.V2_STEP))
    initial_vol=base.val().Volume()
    trial=m.build_variant(base,9.0,7.0,79.5)
    assert trial.val().isValid()
    assert trial.val().Volume() > initial_vol
    assert base.cut(trial).val().Volume() < 0.01
    assert m.extent(trial)[4] < m.extent(base)[4]

def test_no_oversized_unverified_interface():
    m = _module()
    if not m.V2_STEP.exists():
        pytest.skip("V2 STEP missing")
    import cadquery as cq
    base=cq.importers.importStep(str(m.V2_STEP))
    with pytest.raises(ValueError):
        m.build_variant(base,9,7,83)
