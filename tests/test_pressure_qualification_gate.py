"""Part F: the pressure-system qualification gate checklist. This module must never prescribe an
operating pressure and must keep the enclosure classified as a dry-gas housing, not a pressure vessel."""
from __future__ import annotations

from mh100.cad import pressure_qualification_gate as G

SOURCE_DOC = G.ROOT / "docs" / "physics_design" / "08_pressure_boundary_blockage_safety.md"


def test_enclosure_classification_states_dry_gas_housing_not_pressure_vessel():
    cls = G.enclosure_classification_gate()
    assert "DRY-GAS HOUSING" in cls["classification"]
    assert "NOT a pressure vessel" in cls["classification"]


def test_all_eight_pb_blockers_quoted_verbatim_from_source_doc():
    text = SOURCE_DOC.read_text(encoding="utf-8")
    blockers = G.pressure_boundary_blockers()
    assert len(blockers) == 8
    for pb in blockers:
        assert pb["id"].startswith("PB-")
        assert pb["requirement"] in text, f"{pb['id']} requirement text not found verbatim in source doc"
        assert pb["status"] in text, f"{pb['id']} status text not found verbatim in source doc"


def test_no_blocker_is_marked_as_resolved_by_parts_a_through_e():
    for pb in G.pressure_boundary_blockers():
        assert pb["touched_by_a_e"].strip().startswith("No.")
        assert "BLOCKER" in pb["status"]


def test_module_never_emits_a_numeric_pressure_value():
    """The module must not prescribe an operating pressure, pump limit, or relief set point anywhere in
    its own generated text (values quoted FROM the source doc's own prose, e.g. inside 'requirement'
    strings that are copied verbatim, are the source doc's numbers, not a new prescription -- so this
    checks the markdown's new sections only: overall status, classification gate, and checklist verdicts)."""
    import re
    md = G.gate_checklist_markdown()
    # isolate sections 1, 3, 4, 5 (classification / checklist / overall status / what-it-doesn't-do) --
    # section 2 legitimately quotes the source doc's own PB-0x pressure numbers verbatim
    before_sec2 = md.split("## 2.")[0]
    after_sec2 = md.split("## 3.", 1)[1]
    for chunk in (before_sec2, after_sec2):
        assert not re.search(r"\b\d+(\.\d+)?\s*(bar|psi|MPa)\b", chunk), "found a numeric pressure value outside the cited blocker table"


def test_overall_status_is_never_fabrication_ready():
    status = G.overall_gate_status()
    assert status["fabrication_ready_for_methane_pressure"] is False
    assert status["open_gates"] > 0
    assert "NOT READY" in status["verdict"]


def test_classification_and_no_pressure_gates_hold():
    rows = G.gate_checklist_rows()
    cls_row = next(r for r in rows if "dry-gas housing" in r["gate"].lower())
    assert cls_row["verdict"].startswith("HOLDS")
    no_pressure_row = next(r for r in rows if "prescribes no operating pressure" in r["gate"])
    assert no_pressure_row["verdict"].startswith("HOLDS")


def test_markdown_states_what_this_gate_does_not_do():
    text = G.gate_checklist_markdown()
    assert "What this gate explicitly does not do" in text
    assert "does not authorize pressurised operation" in text


def test_write_gate_checklist(tmp_path):
    out = G.write_gate_checklist(out=tmp_path / "gate.md")
    assert out.exists() and out.stat().st_size > 0
