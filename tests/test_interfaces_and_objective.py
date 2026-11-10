import pytest

from mh100.imaging.interfaces import MicroscopeConfig, CameraSpec, RelaySpec, RamanSpec
from mh100.calculations import optics as o


# ---------- configurable, unknown-by-default interfaces ----------
def test_everything_unconfirmed_is_unknown():
    c = MicroscopeConfig()
    u = c.unresolved()
    assert c.objective.na == 0.65 and c.objective.ofn_mm == 22.0 and c.objective.magnification == 50.0
    for k in ("camera.manufacturer", "camera.model", "camera.sensor_w_mm", "camera.pixel_um", "relay.magnification", "relay.adapter_model",
              "illumination.source_type", "raman.spectrometer", "raman.laser_nm", "raman.sdk_or_automation", "raman.trigger_interface"):
        assert k in u
    assert c.simultaneous_raman_video == "UNVERIFIED" and "simultaneous_raman_video" in u


def test_derived_quantities_stay_none_with_a_reason_until_inputs_exist():
    c = MicroscopeConfig()
    assert c.video_fov_mm()[0] is None and "sensor" in c.video_fov_mm()[2]
    assert c.um_per_px()[0] is None and "pixel" in c.um_per_px()[1]
    c.camera.sensor_w_mm, c.camera.sensor_h_mm = 8.0, 6.0               # TEST VALUES ONLY, not lab hardware
    assert c.video_fov_mm()[0] is None and "relay" in c.video_fov_mm()[2]
    c.relay.magnification = 1.0
    w, h, why = c.video_fov_mm()
    assert (w, h) == pytest.approx((0.16, 0.12)) and why == "ok"
    c.camera.pixel_um = 3.45
    assert c.um_per_px()[0] == pytest.approx(0.069)
    ok, msg = c.nyquist_ok()
    assert ok is True and "Rayleigh" in msg


def test_raman_laser_check_is_unverified_then_flags_visible_lasers():
    c = MicroscopeConfig()
    assert c.laser_vs_objective().startswith("UNVERIFIED")
    c.raman = RamanSpec(laser_nm=532.0)                                  # Chen used 532 nm; the lab laser is unknown
    assert "OUTSIDE" in c.laser_vs_objective()
    c.raman = RamanSpec(laser_nm=785.0)
    assert "inside" in c.laser_vs_objective()


def test_json_round_trip_lists_unresolved():
    import json
    d = json.loads(MicroscopeConfig().to_json())
    assert d["camera"]["model"] is None and "camera.model" in d["unresolved"]


# ---------- Olympus drawing: stepped envelope ----------
def test_profile_matches_the_drawing_dimensions():
    assert o.OBJ_D_FRONT == 25.0 and o.OBJ_D_LOWER == 29.5 and o.OBJ_D_COLLAR == 31.0 and o.OBJ_D_UPPER == 28.0
    assert o.OBJ_THREAD_NECK[0] == pytest.approx(20.32) and o.OBJ_PARFOCAL_MM == 45.0 and o.OBJ_BODY_LEN_MM == 40.5
    assert o.OBJ_H_CHAMFER == pytest.approx(1.85, abs=1e-9) and o.OBJ_H_COLLAR == pytest.approx((15.5, 20.7))
    assert o.OBJ_FRONT_FEATURE_D_MM == 17.7


def test_envelope_is_stepped_not_a_cylinder_and_does_not_use_the_front_feature():
    assert o.objective_radius_at(0.0) == pytest.approx(12.5)              # nose face is 25 mm, NOT 31 and NOT 17.7
    assert o.objective_radius_at(5.0) == pytest.approx(14.75)             # 29.5 barrel
    assert o.objective_radius_at(18.0) == pytest.approx(15.5)             # 31 collar
    assert o.objective_radius_at(30.0) == pytest.approx(14.0)             # 28 upper body
    assert o.objective_radius_at(43.0) < 10.5                             # thread neck
    assert o.objective_radius_at(0.0) > o.OBJ_FRONT_FEATURE_D_MM / 2      # clearance not reduced to the 17.7 feature


def test_working_distance_models_preserve_collar_dependence():
    assert o.wd_model_mm(0.0, "guide_1100nm") == 4.5 and o.wd_model_mm(0.6, "guide_1100nm") == pytest.approx(4.3) and o.wd_model_mm(1.2, "guide_1100nm") == pytest.approx(4.1)
    assert o.wd_model_mm(1.2, "evident_edmund_glass") == pytest.approx(3.76)
    assert o.wd_model_mm(0.0, "evident_china") == pytest.approx(5.09)
    assert o.wd_model_mm(1.0, "evident_edmund_glass") < o.wd_model_mm(1.0, "guide_1100nm") < o.wd_model_mm(1.0, "evident_china")
    with pytest.raises(ValueError):
        o.wd_model_mm(1.5)
    assert o.OBJ_WD_CONSERVATIVE_MM == 3.76 and o.OBJ_DOF_UM == 0.65
    assert o.OBJ_WAVELENGTH_RANGE_NM == (700, 1300)
