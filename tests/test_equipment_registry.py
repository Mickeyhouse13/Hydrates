import copy
import pytest
from mh100 import equipment as eq


def test_registry_validates_and_has_the_published_values():
    reg = eq.load()
    assert eq.validate(reg)
    r = eq.historical_raman(reg)
    assert r["instrument"].startswith("Horiba LabRAM HR Evolution")
    assert r["laser"]["wavelength_nm"] == 532 and r["laser"]["reported_source_power_mw"] == 48
    assert r["objective"] == {"model": "Olympus MPlanN", "magnification": 10, "na": 0.25, "working_distance_mm": 10.6}
    assert r["detector"] == "Synapse EM CCD" and r["grating_grooves_per_mm"] == 1800 and r["spectral_exposure_s"] == 10
    assert r["spectral_processing"]["baseline"] == "linear" and "GSTools" in r["spectral_processing"]["software"] and "ipf" in r["spectral_processing"]["software"]
    f = reg["published_historical_apparatus"]["fluid_delivery"]
    assert f["pumps"]["model"] == "Teledyne ISCO 65DM" and f["pumps"]["count"] == 2
    assert f["back_pressure_regulator"] == {"model": "Equilibar ZF1SNN8", "reported_max_bar": 200}
    assert f["pressure_transducers"]["reported_range_bar"] == 207 and f["pressure_transducers"]["reported_accuracy_percent"] == 0.5


def test_provenance_is_historical_not_current_and_source_power_is_labelled():
    reg = eq.load()
    ent = eq.entries(reg)
    assert ent["published_historical_apparatus.raman_system"]["provenance"] == "PUBLISHED_HISTORICAL_APPARATUS"
    assert ent["current_laboratory.objective_50x"]["provenance"] == "CONFIRMED_CURRENT"
    assert not any(k.startswith("current_laboratory") and n["provenance"] == "PUBLISHED_HISTORICAL_APPARATUS" for k, n in ent.items())
    note = eq.historical_raman(reg)["laser_note"]
    assert "SOURCE power" in note and "not the power at the sample" in note


def test_unknowns_stay_null_and_are_listed():
    u = eq.unresolved()
    # These unknowns must remain null until physically identified.
    # Design-basis correction 2026-11-16: owner confirmed the historical apparatus is the existing
    # lab, so "existing_raman_instrument_installed" and "historical_instruments_still_installed"
    # are no longer unknowns — they are answered by owner_confirmed_reuse.
    for k in ("raman_laser_wavelength_installed_nm", "raman_laser_power_at_sample_mw",
              "live_video_camera.model", "camera_relay_magnification", "brightfield_illumination",
              "raman_control_interface_or_api", "camera_trigger_and_synchronization",
              "simultaneous_video_and_raman", "ni_cdaq_installed_modules",
              "isco_pump_communication_ports", "wika_a10_installed_range_bar"):
        assert k in u


def test_owner_confirmed_reuse_tier():
    """Owner-confirmed reuse is a distinct provenance tier — not CONFIRMED_CURRENT."""
    reg = eq.load()
    ent = eq.entries(reg)
    # All items in owner_confirmed_reuse must have the correct provenance
    reuse_items = {k: n for k, n in ent.items() if k.startswith("owner_confirmed_reuse")}
    assert len(reuse_items) >= 10  # at least the 11 confirmed items
    for k, n in reuse_items.items():
        assert n["provenance"] == "OWNER_CONFIRMED_REUSE", f"{k} has wrong provenance"
    # The confirmed apparatus accessor works
    ca = eq.confirmed_apparatus(reg)
    assert ca["methane_pump"]["model"] == "Teledyne ISCO 65DM"
    assert ca["pressure_transducers"]["model"] == "WIKA A-10"
    assert ca["raman_spectrometer"]["instrument"].startswith("HORIBA LabRAM HR Evolution")
    assert ca["daq_system"]["chassis"] == "National Instruments cDAQ-9171"


def test_owner_confirmed_reuse_cannot_be_mislabelled():
    """Validation rejects owner_confirmed_reuse entries with wrong provenance."""
    reg = eq.load()
    bad = copy.deepcopy(reg)
    bad["owner_confirmed_reuse"]["methane_pump"]["provenance"] = "CONFIRMED_CURRENT"
    with pytest.raises(ValueError, match="owner-confirmed reuse"):
        eq.validate(bad)


def test_mh100_microsystem_section_exists():
    """The microsystem section defines what MH-100 is actually designing."""
    reg = eq.load()
    ms = reg["mh100_microsystem"]
    assert "capillary_reactor" in ms
    assert "peek_cartridge" in ms
    assert "inlet_transition" in ms
    assert "cooling_assembly" in ms
    assert ms["capillary_reactor"]["id_um"] == 100
    assert ms["capillary_reactor"]["od_um"] == 375


def test_validation_rejects_promoting_history_or_filling_unknowns():
    reg = eq.load()
    bad = copy.deepcopy(reg)
    bad["current_laboratory"]["raman_system"] = copy.deepcopy(reg["published_historical_apparatus"]["raman_system"])
    with pytest.raises(ValueError):
        eq.validate(bad)
    bad = copy.deepcopy(reg)
    bad["unknown"]["raman_laser_wavelength_installed_nm"] = 532
    with pytest.raises(ValueError):
        eq.validate(bad)
    bad = copy.deepcopy(reg)
    bad["published_historical_apparatus"]["raman_system"]["provenance"] = "CONFIRMED_CURRENT"
    with pytest.raises(ValueError):
        eq.validate(bad)
