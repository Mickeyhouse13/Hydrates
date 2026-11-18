"""Tests for the TEC-power / rail-sensing connector-terminal selection (roadmap item 2 follow-on)."""
import pathlib

import pytest

from mh100.validation import connector_selection as cs
from mh100.validation import port_map as pm

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_all_three_gated_ports_are_covered():
    assert set(cs.CONNECTORS) == {"PW-01", "IN-03", "IN-03b"}


def test_verify_reports_no_problems():
    assert cs.verify() == []


def test_pw01_clears_the_series_array_full_rating_ceiling_not_just_the_operating_point():
    c = cs.CONNECTORS["PW-01"]
    # the rating must clear the worst case (FULL_RATED), which is stricter than the nominal OP point
    assert c["rated_a"] >= pm.FULL_RATED_I > pm.OP_I
    assert c["rated_v"] >= pm.FULL_RATED_V > pm.OP_V


def test_wire_ranges_cover_the_supplied_tec_lead_gauge():
    lead_awg = pm.CP["lead_awg"]
    for pid in ("PW-01", "IN-03b"):
        lo, hi = cs.CONNECTORS[pid]["wire_awg_range"]
        assert hi <= lead_awg <= lo, f"{pid} wire range {(lo, hi)} does not cover {lead_awg} AWG"


def test_in03_has_twelve_positions_for_three_four_wire_pt100():
    assert cs.CONNECTORS["IN-03"]["positions"] == 12


def test_in03_and_in03b_are_distinct_blocks_with_distinct_destinations():
    # same co-located -Y wall (tec_integration_decision.md §6), but NOT the same cable/destination
    a, b = cs.CONNECTORS["IN-03"], cs.CONNECTORS["IN-03b"]
    assert a["destination"] != b["destination"]
    assert "DAQ" in a["destination"] and "TC-720" in b["destination"]


def test_doc_states_what_is_not_resolved_and_is_not_a_fabrication_release():
    txt = (ROOT / "docs" / "connector_terminal_selection.md").read_text(encoding="utf-8")
    assert "Not a fabrication release" in txt
    assert "breakout" in txt.lower()  # mounting the PCB header is flagged, not silently assumed to fit
    assert "IN-04" in txt and "TH-01" in txt  # explicitly scopes out the ports this decision didn't gate


def test_doc_matches_the_code_that_generates_it(tmp_path):
    live = (ROOT / "docs" / "connector_terminal_selection.md").read_text(encoding="utf-8")
    assert live == cs._md()


def test_port_map_no_longer_calls_these_connectors_undecided():
    txt = (ROOT / "docs" / "interface_control_port_map.md").read_text(encoding="utf-8")
    assert "connector UNDECIDED" not in txt
    assert "connector_terminal_selection.md" in txt
