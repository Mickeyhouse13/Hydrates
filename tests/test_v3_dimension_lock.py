"""Protect exact V2/V3 source-defined envelope, not guessed 3D-print dimensions."""
from mh100.cad.xrr1_adapter_v3 import InterfaceInputs
from mh100.cad.v3_release import OPTICAL_BASELINE, default_evidence

def test_dimensions_match_recorded_v3_models():
    p=InterfaceInputs()
    p.validate_baseline()
    assert p.xrr1_platform_nominal_d_mm==81.0
    assert p.xrr1_platform_nominal_height_mm==23.0
    assert p.v3_print_body_xy_mm==(102.0,135.0)
    assert p.v3_print_body_height_mm==21.0
    assert p.humidity_case_xy_mm==(78.0,83.0)
    assert p.humidity_case_top_z_mm-p.humidity_case_bottom_z_mm==37.5
    assert p.humidity_split_z_mm==40.0
    assert p.v2_window_top_z_mm-p.v2_window_bottom_z_mm==1.0

def test_v2_optical_open_zone_not_replaced():
    assert OPTICAL_BASELINE=="V2_SPLIT_KEEPER_OPEN_OBSERVATION_ZONE"
    assert default_evidence().qualified_for_methane_pressure() is False

def test_current_stage_not_mount_approved():
    p=InterfaceInputs()
    assert p.xrr1_holes is None
    assert not p.ready_for_fabrication()
