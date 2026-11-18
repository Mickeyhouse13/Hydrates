import pathlib

import pytest
import yaml

from mh100 import equipment as eq
from mh100.cad.parameters import Params
from mh100.imaging.interfaces import InstrumentationConfig

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_active_capillary_is_363_coated_od():
    p = Params()
    assert p.od_scenario == "A"
    assert (p.capillary_id, p.finished_od, p.silica_od) == (0.100, 0.363, pytest.approx(0.333))
    assert p.silica_wall == pytest.approx(0.1165)
    assert p.finished_od_max == pytest.approx(0.373)


def test_393_is_not_in_the_active_config():
    cfg = yaml.safe_load((ROOT / "config" / "rev_a.yaml").read_text(encoding="utf-8"))["capillary"]
    assert cfg["finished_od_um"]["value"] == 363 and cfg["finished_od_um"]["status"] == "supplier-confirmed"
    assert cfg["silica_wall_um"]["value"] == 116.5
    assert "393" not in str({k: v["value"] for k, v in cfg.items() if isinstance(v, dict)})
    assert "393" in (ROOT / "docs" / "assumptions_register.md").read_text(encoding="utf-8")   # interpretation preserved


def test_registry_has_three_categories_and_empty_verified_installed():
    reg = eq.load()
    assert eq.validate(reg)
    assert reg["verified_installed_config"] == {}
    assert reg["manufacturer_reference_config"]["standard_microscope"]["provenance"] == "MANUFACTURER_DOCUMENT"
    assert "UNVERIFIED" in reg["manufacturer_reference_config"]["standard_microscope"]["note"]
    assert "python_control_of_labspec6_supported" in eq.unresolved(reg)


def test_registry_rejects_manufacturer_defaults_promoted_to_installed():
    reg = eq.load()
    reg["verified_installed_config"] = {"camera": {"provenance": "MANUFACTURER_DOCUMENT", "model": "x"}}
    with pytest.raises(ValueError):
        eq.validate(reg)


def test_manufacturer_and_historical_data_never_populate_installed_optics():
    c = InstrumentationConfig()
    assert c.video_fov_mm()[:2] == (None, None) and c.um_per_px()[0] is None
    assert c.published_historical_config.spectroscopic_detector == "Synapse EM CCD"
    assert c.published_historical_config.reported_source_power_mw == 48.0
    assert c.verified_installed_config.camera.pixel_um is None and c.verified_installed_config.raman.laser_nm is None
    assert c.manufacturer_reference_config.simultaneous_video_and_raman == "UNVERIFIED"
    assert "UNVERIFIED" in c.laser_check("LCPLN50XIR 50x") and "do not assume" in c.laser_check("LCPLN50XIR 50x")
    assert "not verified installed" in c.laser_check("MPlanN 10x")
    assert "NOT documented" in c.automation_note and "labspec6_automation_interface" in c.unresolved()
