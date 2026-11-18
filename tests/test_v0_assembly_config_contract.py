"""Configuration-sensitive V0 mechanical dry-fit instructions must match actual V0.2 prints."""
import pytest

pytest.importorskip("cadquery")
from mh100.cad import v0_assembly as A
from mh100.cad.v0_1_release import CONFIG


def test_selected_path_a_single_tec_mockup_references_one_correct_dummy():
    rows = A.assembly_sequence_rows(**CONFIG)
    names = [r["part_name"] for r in rows]
    assert "tec_envelope_HP127_single" in names
    assert names.count("tec_envelope_HP127_single") == 1
    assert not any(n.startswith("tec_module_") for n in names)
    assert rows[names.index("tec_envelope_HP127_single")]["step"] < rows[names.index("heat_rejection_block")]["step"]
    form = A.fit_check_form_markdown(**CONFIG)
    manual = A.assembly_manual_markdown(**CONFIG)
    assert "ONE single-TEC footprint dummy" in form
    assert "drop-fit each of 3 dummies" not in form
    assert "Kinematic adjuster ball diameter" not in form
    assert "ONE \`tec_envelope_HP127_single\`" in manual
    assert "There are NO T2 carrier or kinematic seats" in manual
    assert "225 N/module" not in manual


def test_three_module_t2_and_t1_legacy_forms_remain_explicitly_three():
    for p in ("A", "B"):
        rows=A.assembly_sequence_rows(path=p, tec_module="array")
        names={r["part_name"] for r in rows}
        assert {"tec_module_1","tec_module_2","tec_module_3"} <= names
        form=A.fit_check_form_markdown(path=p, tec_module="array")
        assert "THREE separate TEC footprint dummies" in form
        if p=="B":
            assert "Kinematic adjuster ball diameter" in form
        else:
            assert "Kinematic adjuster ball diameter" not in form
