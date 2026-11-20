"""Fail-closed tests for the custom-stage mechanical interface registry."""
from __future__ import annotations

import copy
import csv

import pytest

from mh100.cad import custom_stage_interfaces as I


def test_registry_preserves_supplied_platform_v5_digital_baseline():
    data = I.load_registry()
    baseline = data["existing_digital_baseline"]
    assert baseline["platform_v5_overall_envelope_mm"]["value"] == [102.0, 135.0, 19.0]
    assert baseline["platform_v5_through_opening_detected"]["value"] is False
    assert data["source_artifacts"]["platform_v5"]["sha256"] == (
        "566886F43FA5A11CB98926391A3177EEA3C344F88654D54FC457DC7DD9303781"
    )


def test_current_registry_is_planning_only_and_fail_closed():
    report = I.readiness_report()
    assert report["release_state"] == "PLANNING_ONLY"
    assert report["required_interface_count"] == 9
    assert set(report["missing_required_interfaces"]) == {
        "M-010_horiba_stage_envelope",
        "M-011_mount_hole_centers",
        "M-012_clamp_and_no_go_zones",
        "M-013_optical_axis_to_mount",
        "O-010_selected_objective_envelope",
        "O-011_lower_optics_envelope",
        "C-007_capillary_centerline_to_datums",
        "F-007_connector_and_tool_envelopes",
        "T-006_heat_sink_tec_interface",
    }
    assert report["final_interface_ready"] is False
    assert report["fabrication_ready"] is False
    assert report["pressure_or_methane_authorized"] is False


def test_final_interface_state_rejects_missing_measurements():
    data = I.load_registry()
    data["release_state"] = "FINAL_INTERFACE"
    with pytest.raises(ValueError, match="FINAL_INTERFACE is blocked"):
        I.validate_registry(data)


def test_assumed_value_cannot_close_a_required_final_interface():
    data = I.load_registry()
    record = data["required_final_interfaces"]["M-011_mount_hole_centers"]
    record["value"] = [[0.0, 0.0]]
    record["evidence_class"] = "ASM"
    report = I.readiness_report(data)
    assert "M-011_mount_hole_centers" in report["inadmissible_evidence_interfaces"]


def test_final_interface_schema_can_close_only_with_admissible_evidence():
    data = copy.deepcopy(I.load_registry())
    for record in data["required_final_interfaces"].values():
        record["value"] = {"test_fixture_only": True}
        record["evidence_class"] = record["allowed_final_evidence"][0]
    data["release_state"] = "FINAL_INTERFACE"
    I.validate_registry(data)
    report = I.readiness_report(data)
    assert report["final_interface_ready"] is True
    assert report["fabrication_ready"] is False


def test_unknown_release_label_cannot_bypass_rules():
    data = I.load_registry()
    data["release_state"] = "FABRICATION_READY"
    with pytest.raises(ValueError, match="release_state must be one of"):
        I.validate_registry(data)


def test_measurement_template_covers_every_required_interface():
    template = I.ROOT / "docs" / "qualification" / "templates" / "custom_stage_interface_measurements.csv"
    with template.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert all(None not in row for row in rows), "every CSV row must match the declared columns"
    template_ids = [row["interface_id"] for row in rows]
    required_ids = list(I.load_registry()["required_final_interfaces"])
    assert template_ids == required_ids
