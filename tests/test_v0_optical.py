"""Part C: the V0 optical verification checklist for mounting on the actual HORIBA microscope."""
from __future__ import annotations

import pytest

pytest.importorskip("cadquery")

from mh100.cad import v0_optical as O


def test_stage_fit_check_does_not_compare_base_footprint_to_the_travel_range():
    """CORRECTED 2026-11-17: stage_configuration ("75x50mm") is the stage's XY travel range (standard
    nomenclature on motorized microscope stages), not a physical plate/insert size -- comparing the V0
    base footprint (120x70mm) against it is a units/quantity mismatch, not a real fit check. This test
    locks in the corrected behavior: no fits_as_drawn/fits_rotated_90deg claim, no false "DOES NOT FIT"."""
    r = O.stage_fit_check()
    assert r["base_mm"] == "120 x 70"
    assert r["observed_stage_travel_range_mm"] == "75x50mm"
    assert "fits_as_drawn" not in r
    assert "fits_rotated_90deg" not in r
    assert "DOES NOT FIT" not in r["verdict"]
    assert "UNDETERMINED" in r["verdict"]
    assert "travel range" in r["known_open_item"] or "travel range" in r["verdict"]


def test_objective_clearance_rows_cite_both_objectives_with_known_open_items():
    rows = O.objective_clearance_rows()
    names = [r["objective"] for r in rows]
    assert any("10x" in n for n in names)
    assert any("50x" in n for n in names)
    for r in rows:
        assert r["known_open_item"]   # every objective row must carry forward an open item, never silently closed


def test_fov_rows_do_not_claim_a_verified_fov():
    rows = O.fov_check_rows()
    for r in rows:
        assert "stage micrometer" in r["method"]
    ten_x = next(r for r in rows if "10x" in r["objective"])
    assert "unconfirmed" in ten_x["reference_fov"].lower() or "assumed" in ten_x["reference_fov"].lower()


def test_illumination_rows_flag_transmitted_light_as_blocked_by_design():
    rows = O.illumination_check_rows()
    trans = next(r for r in rows if "Transmitted" in r["check"])
    assert "BLOCKED" in trans["observed_state"]
    assert "not a v0-specific limitation" in trans["v0_action"].lower()


def test_window_rows_never_claim_acrylic_surrogate_validates_real_optics():
    rows = O.window_compatibility_rows("B", "baseline_30mm", "10x")
    cover = next(r for r in rows if "Cover glass" in r["check"])
    assert "does not" in cover["v0_action"].lower() or "does NOT validate" in cover["v0_action"]


def test_window_rows_laser_objective_mismatch_not_resolved_by_v0():
    rows = O.window_compatibility_rows("B", "baseline_30mm", "10x")
    laser_row = next(r for r in rows if "laser" in r["check"].lower())
    assert "OPEN" in laser_row["v0_action"] or "unresolved_dependencies" in laser_row["v0_action"]


def test_capillary_visibility_rows_state_the_dummy_rod_limitation():
    rows = O.capillary_visibility_rows("B", "baseline_30mm", "10x")
    assert all("limitation" in r and r["limitation"] for r in rows)
    main = rows[0]
    assert "no bore" in main["limitation"] and "real" in main["limitation"]


def test_real_capillary_row_offers_an_actual_imaging_path_without_pressure():
    """Added 2026-11-17: the opaque dummy rod can never itself produce a real image (milestone: 'optical
    integration'). This row must offer the real, dry, unpressurized capillary as the way to actually
    capture one -- and must not let that be mistaken for pressure qualification (Part F PB-01 stays open)."""
    rows = O.capillary_visibility_rows("B", "baseline_30mm", "10x")
    real_row = next(r for r in rows if "Real capillary image" in r["check"])
    assert "dry" in real_row["v0_action"] and "unpressurized" in real_row["v0_action"]
    assert "NOT connected" in real_row["v0_action"] or "not connected" in real_row["v0_action"].lower()
    assert "PB-01" in real_row["limitation"]
    assert "pressure" in real_row["limitation"].lower()


def test_recording_section_uses_direct_not_inferred():
    text = O.recording_storage_section()
    assert 'kind="direct"' in text
    assert "nothing here is" in text and "inferred" in text   # explicitly says nothing in this checklist is an inference


@pytest.mark.parametrize("path", ["A", "B"])
@pytest.mark.parametrize("wv", ["baseline_30mm", "extended_48mm"])
def test_checklist_renders_for_every_config(path, wv):
    text = O.optical_checklist_markdown(path, wv, "10x")
    assert "## 8. What this checklist does not authorize" in text
    assert "Raman" in text
    assert "## 0. Stage fit" in text


def test_write_optical_checklist(tmp_path):
    out = O.write_optical_checklist("B", "baseline_30mm", out=tmp_path / "checklist.md")
    assert out.exists() and out.stat().st_size > 0
