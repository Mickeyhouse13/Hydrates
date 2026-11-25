"""V3 humidity case is a fit prototype, not a validated seal or pressure container."""
from pathlib import Path
import importlib.util
import pytest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT=ROOT/"scripts/build_humidity_case_v3.py"

def loaded():
    pytest.importorskip("cadquery")
    spec=importlib.util.spec_from_file_location("build_humidity_case_v3", SCRIPT)
    m=importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)
    return m

def test_v2_window_height_and_source():
    m=loaded()
    assert m.WINDOW_BOTTOM_V2==31.31
    assert m.WINDOW_TOP_V2==32.31
    assert m.V2_CARRIER.name=="window_carrier_v2.step"
    assert "FIT_ONLY" in m.FIT_ONLY

def test_a_b_c_import_geometry():
    m=loaded()
    import cadquery as cq
    if not m.SOURCE.is_file():
        pytest.skip("Original lid STEP not available in checkout")
    lid=cq.importers.importStep(str(m.SOURCE))
    sample=m.cut_rev_b_ledge(lid)
    a=m.trim_objective_rim(sample,43)
    c=m.trim_objective_rim(sample,39)
    lo=sample.intersect(m.halfspace(10,m.SPLIT_Z))
    hi=m.trim_objective_rim(sample,41.5).intersect(m.halfspace(m.SPLIT_Z,60))
    assert all(v.val().isValid() and v.val().Volume()>0 for v in (a,c,lo,hi))
    assert c.val().Volume() <= a.val().Volume()
    assert m.limits(lo)[5] <= m.SPLIT_Z+0.02
    assert m.limits(hi)[4] >= m.SPLIT_Z-0.02
