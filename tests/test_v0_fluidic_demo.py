"""Part D-fluidic: the nonpressurized flow + imaging demonstration plan, added 2026-11-17 to fill the
'fluidic integration' milestone gap (the audit found zero deliverable for this milestone anywhere)."""
from __future__ import annotations

from mh100.cad import v0_fluidic_demo as D


def test_equipment_list_introduces_no_new_mechanical_part():
    rows = D.equipment_rows()
    items = " ".join(r["item"] for r in rows).lower()
    sources = " ".join(r["source"] for r in rows).lower()
    assert "capillary" in items
    assert "dyed water" in items or "dye" in sources
    # must not name a new catalogue part number for a fitting, pump, or regulator (unlike
    # docs/fluidic_schematic.md's MFC-1/BPR-1/ISCO, nothing here is a pressurized component)
    for forbidden in ("pump", "regulator", "ferrule"):
        assert forbidden not in items
        assert forbidden not in sources
    assert "no new mechanical part is designed" in sources


def test_procedure_never_mentions_methane_and_disclaims_applied_pressure():
    rows = D.procedure_rows()
    text = " ".join(r["action"] for r in rows).lower()
    assert "methane" not in text
    assert "apply no pressure" in text
    assert "pump" not in text
    assert "capillary action" in text or "dyed water" in text


def test_acceptance_criteria_flag_this_as_wicking_only_not_pressurized_flow():
    rows = D.acceptance_criteria_rows()
    assert any("WICKING" in r["caveat"] or "CAPILLARY-ACTION" in r["caveat"] for r in rows)
    assert any("fluidic_schematic" in r["caveat"] for r in rows)


def test_what_this_does_not_authorize_covers_methane_pressure_and_part_f_gate():
    items = D.what_this_does_not_authorize_rows()
    text = " ".join(items)
    assert "methane" in text.lower()
    assert "Part F" in text
    assert "PB-01" in text
    assert "fluidic_schematic.md" in text


def test_markdown_renders_all_sections_and_the_no_pump_rationale():
    md = D.fluidic_demo_markdown()
    assert "# MH-100 V0/V1 fluidic + imaging demonstration plan" in md
    assert "## 0. Why capillary action, not a pump" in md
    assert "## 1. Equipment" in md
    assert "## 2. Procedure" in md
    assert "## 3. Acceptance criteria" in md
    assert "## 4. What this plan does not authorize" in md
    assert "No methane, no pressure, no pump, no fitting anywhere in this plan." in md


def test_write_fluidic_demo(tmp_path):
    out = D.write_fluidic_demo(out=tmp_path / "demo.md")
    assert out.exists()
    assert "fluidic + imaging demonstration" in out.read_text(encoding="utf-8")
