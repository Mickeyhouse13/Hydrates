"""Software-only regression tests for V3 mounting and corrected KIMBLE geometry."""
import math
import pytest

from mh100.cad.xrr1_adapter_v3 import (
    DEFAULT, InterfaceInputs, MountMeasurement,
    HAMMOND_IN_ASSEMBLY, PRESSURE_RATED, RELEASE_STATE,
)

def test_status_and_bom_exclusion():
    assert RELEASE_STATE == "PLANNING_ONLY"
    assert not HAMMOND_IN_ASSEMBLY and not PRESSURE_RATED

def test_existing_receiver_and_sleeves_protected():
    DEFAULT.validate_baseline()
    with pytest.raises(ValueError):
        InterfaceInputs(receiver_preserved=False).validate_baseline()
    with pytest.raises(ValueError):
        InterfaceInputs(sleeve_parts_separate=False).validate_baseline()

def test_correct_kimble_dimensions():
    assert DEFAULT.view_slot_wh == (1.4, 12.0)
    assert DEFAULT.sleeve_radial_clearance_range_mm()[0] == pytest.approx(0)
    assert DEFAULT.sleeve_radial_clearance_range_mm()[1] == pytest.approx(0.15)
    t40 = DEFAULT.residence_time_range_s(40)
    assert t40[0] == pytest.approx(424.115, abs=0.01)
    assert t40[1] == pytest.approx(610.726, abs=0.01)
    t12 = DEFAULT.observation_transit_range_s()
    assert t12[0] == pytest.approx(127.235, abs=0.01)
    assert t12[1] == pytest.approx(183.218, abs=0.01)

def test_no_unverified_hole_pattern():
    assert not DEFAULT.ready_for_fabrication()
    assert any("XRR1" in gate for gate in DEFAULT.outstanding_gates())
    with pytest.raises(ValueError):
        MountMeasurement(((0,0),(10,0),(0,10)),"1/4-20",5.0,"photo",False).validate()
    MountMeasurement(((0,0),(10,0),(0,10)),"1/4-20",5.0,"measured example",True).validate()

def test_optical_and_motion_are_not_unfounded_claims():
    assert math.degrees(DEFAULT.optical_half_angle_rad()) == pytest.approx(40.54,abs=0.02)
    assert DEFAULT.displacement_mm(100, 120) == pytest.approx(12)
    assert any("turret" in s for s in DEFAULT.outstanding_gates())
