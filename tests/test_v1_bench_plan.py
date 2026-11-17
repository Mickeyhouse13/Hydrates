"""Part D: the V1 hybrid functional bench stage thermal/electrical commissioning plan."""
from __future__ import annotations

import pytest

pytest.importorskip("cadquery")

from mh100.cad import v1_bench_plan as P


def test_tec_geometry_matches_the_documented_46_2mm_span():
    geo = P.tec_geometry_live()
    assert geo["tec_span_mm"] == pytest.approx(46.2, abs=0.01)
    assert geo["rail_length_mm"] == pytest.approx(60.0, abs=0.01)


def test_metal_components_rows_only_contains_machine_class_parts():
    from mh100.cad import v0_classification as C
    rows = P.metal_components_rows()
    assert len(rows) > 0
    for r in rows:
        cls, *_ = C.classify(r["part"])
        assert cls == C.MACHINE
        assert r["v1_becomes"] != ""


def test_tec_install_requirements_selects_path_a_not_path_b():
    """CORRECTED 2026-11-17: Path A's real module is the Tark CP14-127-06-L1-W4.5 (owner-supplied
    datasheet), not the previously-assumed TE Technology HP-127-1.4-1.5-74 -- the row must name the real
    part, not just mention the superseded assumption in passing."""
    rows = P.tec_install_requirements()
    path_row = next(r for r in rows if r["item"] == "TEC path")
    assert "Path A" in path_row["detail"]
    assert "Tark" in path_row["detail"] and "CP14-127" in path_row["detail"]
    assert "DECIDED" in path_row["status"]


def test_tec_install_requirements_carries_forward_open_items_not_resolving_them():
    rows = P.tec_install_requirements()
    for r in rows:
        if "OPEN" in r["status"]:
            assert "not resolved" in r["status"].lower() or "not designed" in r["status"].lower()


def test_no_printed_component_reacts_the_tec_load():
    rows = P.tec_install_requirements()
    load_row = next(r for r in rows if "load" in r["item"].lower())
    assert "never through a printed part" in load_row["detail"]


def test_sensor_architecture_matches_tec_integration_decision():
    rows = P.sensor_rows()
    pt100 = next(r for r in rows if "PT100" in r["sensor"])
    assert "MONITORING" in pt100["role"] and "NOT the control loop" in pt100["role"]
    thermistor = next(r for r in rows if "thermistor" in r["sensor"].lower())
    assert "CONTROL" in thermistor["role"]


def test_acceptance_criteria_covers_all_six_named_items():
    rows = P.acceptance_criteria_rows()
    names = {r["criterion"] for r in rows}
    expected = {"Rail-temperature uniformity", "Cooling response", "Sensor calibration",
                "Thermal-contact repeatability", "Optical stability", "Condensation control"}
    assert names == expected


def test_acceptance_criteria_flag_path_b_model_as_not_applicable_to_path_a():
    rows = P.acceptance_criteria_rows()
    uniformity = next(r for r in rows if r["criterion"] == "Rail-temperature uniformity")
    assert "Path B" in uniformity["caveat"]
    assert "no equivalent model" in uniformity["caveat"].lower()
    cooling = next(r for r in rows if r["criterion"] == "Cooling response")
    assert "not as a Path A target" in cooling["caveat"]


def test_condensation_criterion_requires_the_purge_not_assumed_adequate():
    rows = P.acceptance_criteria_rows()
    cond = next(r for r in rows if r["criterion"] == "Condensation control")
    assert "MUST run the purge" in cond["caveat"]
    assert "never measured" in cond["caveat"].lower() or "adequacy has never been measured" in cond["caveat"]


def test_plan_renders_and_does_not_authorize_pressure_or_methane():
    text = P.v1_plan_markdown()
    assert "NONPRESSURIZED" in text
    assert "No methane, no pressure" in text
    assert "## 8. What this plan explicitly does not authorize" in text


def test_write_v1_plan(tmp_path):
    out = P.write_v1_plan(out=tmp_path / "v1_plan.md")
    assert out.exists() and out.stat().st_size > 0
