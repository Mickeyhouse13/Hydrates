"""Part E: the instrument-integration verification matrix."""
from __future__ import annotations

from mh100.cad import instrument_integration_matrix as M


def test_matrix_covers_every_system_named_in_integration_architecture():
    rows = M.integration_rows()
    systems = " ".join(r["system"] for r in rows)
    for expected in ("LabRAM", "LabSpec", "cDAQ", "ISCO", "TC-720", "WIKA"):
        assert expected in systems


def test_every_row_has_all_required_fields_nonempty():
    required = ("system", "integration_path", "mechanical_status", "data_status", "covered_by", "action_items", "gates")
    for r in M.integration_rows():
        for field in required:
            assert r[field], f"{r['system']} missing {field}"


def test_microscope_mount_row_does_not_overclaim_a_blocker():
    """Corrected 2026-11-17: the stage-footprint comparison this row used to cite was invalid (travel
    range vs plate size, not an actual fit measurement) -- the row must not claim BLOCKER status from it,
    and must point to a physical measurement, not a redesign."""
    rows = M.integration_rows()
    mic = next(r for r in rows if "microscope" in r["system"].lower())
    assert "OPEN -- BLOCKER" not in mic["mechanical_status"]
    assert "UNDETERMINED" in mic["mechanical_status"]
    assert "travel range" in mic["mechanical_status"]
    assert "test-fit" in mic["action_items"] or "Measure" in mic["action_items"]


def test_tc720_row_reflects_the_resolved_protocol_and_the_open_rs485_discrepancy():
    """UPDATED 2026-11-17: the register-level protocol this row used to call UNKNOWN is now RESOLVED --
    TE Technology's own manual documents it (USB/FTDI ASCII packets, not Modbus), implemented in
    tc720_protocol.py and verified against the manual's worked examples. The row must still flag the
    separate, NOT-resolved discrepancy that the source paper describes the controller as "RS485"."""
    rows = M.integration_rows()
    tc = next(r for r in rows if "TC-720" in r["system"])
    assert "RESOLVED 2026-11-17" in tc["data_status"]
    assert "tec_current_a" in tc["data_status"] and "unmapped" in tc["data_status"]
    assert "RS485" in tc["data_status"] and "discrepancy" in tc["data_status"].lower()


def test_new_v1_sensors_row_is_distinguished_from_existing_instrument_rows():
    rows = M.integration_rows()
    new_row = next(r for r in rows if "NEW in Part D" in r["system"])
    assert "NOT DESIGNED" in new_row["data_status"]


def test_summary_counts_match_row_contents():
    rows = M.integration_rows()
    counts = M.summary_counts()
    assert counts["total_systems"] == len(rows)
    assert counts["mechanical_open"] == sum(1 for r in rows if r["mechanical_status"].upper().startswith("OPEN"))


def test_matrix_markdown_does_not_claim_to_perform_verifications_itself():
    text = M.matrix_markdown()
    assert "What this matrix does not do" in text
    assert "stays OPEN until" in text


def test_matrix_does_not_reopen_the_tec_path_decision():
    text = M.matrix_markdown()
    assert "Path A" in text
    assert "re-decide" in text.lower()


def test_write_matrix(tmp_path):
    out = M.write_matrix(out=tmp_path / "matrix.md")
    assert out.exists() and out.stat().st_size > 0


def test_integration_architecture_doc_updated_for_tc720_identification():
    text = (M.ROOT / "docs" / "integration_architecture.md").read_text()
    assert "TC-720" in text
    assert "IDENTIFIED 2026-11-16" in text
    # the controller line itself must now name TC-720, not sit on the old "model unknown" claim
    assert '- Controller: **TE Technology TC-720**' in text
