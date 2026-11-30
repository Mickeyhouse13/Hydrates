"""Imperial XRR1 mount generator refuses guessed geometry and metric drawings."""
import importlib.util
from pathlib import Path
import pytest

ROOT=Path(__file__).resolve().parents[1]
SPEC=importlib.util.spec_from_file_location("mount",ROOT/"scripts/build_v3_xrr1_measured_mount.py")
module=importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(module)

def evidence():
    return {
        "stage_model":"XRR1",
        "source_type":"owner_measured",
        "source_reference":"dated caliper worksheet / manufacturer-checked drawing",
        "verified":True,
        "axis_verified":True,
        "stage_axis_body_xy_mm":[9.0,7.0],
        "thread_spec":"owner_verified_imperial_thread",
        "engagement_mm":5.0,
        "clearance_d_mm":4.4,
        # Dummy layout only for validator unit tests -- NEVER ship as hardware.
        "hole_centres_rotor_xy_mm":[[-15.,-15.],[15.,-15.],[0.,15.]]
    }

def test_good_data_passes_geometry_validation_not_fabrication():
    h,d,center=module.parse_evidence(evidence())
    assert len(h)==3 and d==4.4 and center==(9.0,7.0)

@pytest.mark.parametrize("field,value",[
    ("stage_model","XRR1/M"),
    ("verified",False),
    ("axis_verified",False),
    ("source_reference",""),
    ("source_type","guessed_from_photo"),
    ("engagement_mm",0),
    ("hole_centres_rotor_xy_mm",[[0,0],[1,1],[2,2]]),
    ("hole_centres_rotor_xy_mm",[[0,0],[0,0],[2,2]]),
    ("hole_centres_rotor_xy_mm",[[45,0],[0,15],[15,0]]),
])
def test_fails_closed(field,value):
    e=evidence();e[field]=value
    with pytest.raises(ValueError):
        module.parse_evidence(e)

def test_actual_mount_generation_requires_verifiable_body_center():
    e=evidence(); e["stage_axis_body_xy_mm"]=[8.0,7.0]
    with pytest.raises(ValueError,match="center"):
        module.build(e)


def test_square_only_source_and_receiver_preservation_guard():
    assert module.V2_STEP.name=="platform_v2.step"
    assert module.RECEIVER_Y==(-77.0,-44.0)
    assert module.SQUARE_Y==(-44.0,58.0)
    # Existing body must not be drilled without measured local wall thickness.
    e=evidence()
    with pytest.raises(ValueError,match="mounting-web thickness"):
        module.build(e)
