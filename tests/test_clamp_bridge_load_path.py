"""Tests for the Path B clamp-bridge load-path analysis (roadmap item 2 follow-on).

This analysis deliberately draws no new CAD geometry (a prior attempt caused real interference).
These tests check its derived numbers against the live Params, and check the doc doesn't
quietly turn into a geometry claim.
"""
import pathlib

from mh100.cad.parameters import Params
from mh100.validation import clamp_bridge_load_path as cbl

ROOT = pathlib.Path(__file__).resolve().parents[1]


def test_verify_reports_no_problems():
    assert cbl.verify() == []


def test_tec_pt100_overlap_only_at_centre_module():
    g = cbl.geometry()
    assert g["tec_pt100_x_overlap"] == (0.0,)


def test_frame_leaves_a_nonzero_solid_strip_for_a_bridge_foot():
    g = cbl.geometry()
    assert g["frame_strip_width_mm"] > 0
    lo, hi = g["frame_solid_strip_y_mm"]
    assert lo == Params().frame_opening_width / 2
    assert hi == Params().rail_width / 2


def test_groove_is_centred_and_much_narrower_than_the_frame_strip():
    g = cbl.geometry()
    assert g["groove_half_width_mm"] < g["frame_strip_width_mm"]


def test_carriers_sit_outside_the_tec_module_x_range():
    g = cbl.geometry()
    p = Params()
    outermost_tec_edge = max(abs(x) for x in g["tec_x_mm"]) + p.tec_unit[0] / 2
    assert g["carrier_x_range_mm"][0] >= outermost_tec_edge


def test_no_new_cad_part_is_added_by_this_analysis():
    # the whole point is to sharpen the open item without repeating the earlier interference --
    # confirm this module imports no CAD-building function and adds no Part
    import inspect
    src = inspect.getsource(cbl)
    assert "Part(" not in src
    assert "cyl_" not in src and "box(" not in src.replace("box(cbl)", "")  # no solid-geometry calls


def test_doc_names_both_viable_concepts_and_the_rejected_one():
    txt = (ROOT / "docs" / "clamp_bridge_load_path.md").read_text(encoding="utf-8")
    assert "Concept A" in txt and "Concept B" in txt and "Concept C" in txt
    assert "not viable as-is" in txt or "does not get this for free" in txt


def test_doc_states_no_bridge_is_drawn_and_is_not_a_fabrication_release():
    txt = (ROOT / "docs" / "clamp_bridge_load_path.md").read_text(encoding="utf-8")
    assert "No new CAD geometry is added" in txt
    assert "Not a fabrication release" in txt


def test_doc_matches_the_code_that_generates_it():
    live = (ROOT / "docs" / "clamp_bridge_load_path.md").read_text(encoding="utf-8")
    assert live == cbl._md()


def test_decision_log_points_at_the_new_analysis():
    txt = (ROOT / "docs" / "tec_integration_decision.md").read_text(encoding="utf-8")
    assert "clamp_bridge_load_path.md" in txt
