"""Added 2026-11-17 in response to the audit finding: the V0 print package previously only ever produced
a dummy TEC for the 3-module CP50141 array, never for the single HP-127 module V1 actually commits to
(docs/tec_integration_decision.md Sec.2). This locks in the new tec_module="single" axis across
v0_print/v0_report/v0_assembly: it must build without error (at a lengthened rail), classify correctly,
and produce a complete, non-duplicated, contiguous assembly sequence -- for BOTH rail topologies, since
the array-vs-single TEC choice is independent of the T1/T2 rail-topology axis."""
from __future__ import annotations

import pytest

pytest.importorskip("cadquery")

from mh100.cad import v0_print as V
from mh100.cad import v0_classification as C
from mh100.cad import v0_report as R
from mh100.cad import v0_assembly as AS


def test_default_array_configs_are_unchanged_by_the_new_axis():
    """The pre-existing 4 default configs must not shift tags or part counts now that tec_module exists."""
    for path in ("A", "B"):
        tag_default = V.config_tag(path, "baseline_30mm")
        tag_explicit = V.config_tag(path, "baseline_30mm", "array")
        assert tag_default == tag_explicit
        assert "tec-" not in tag_default
        p, parts = V.v0_parts(path, "baseline_30mm")
        assert p.tec_module == "CP50141x3"
        names = {x.name for x in parts}
        assert {"tec_module_1", "tec_module_2", "tec_module_3"} <= names
        assert "tec_envelope_HP127_single" not in names


def test_single_tec_module_builds_at_the_same_default_rail_as_array():
    """CORRECTED 2026-11-17: "HP127_single" now represents the real Tark CP14-127-06-L1-W4.5 (40x40 mm),
    which fits at the SAME default rail length as the array configs -- the previous rail-lengthening
    workaround (for the wrong, previously-assumed 62x62 mm HP-127-1.4-1.5-74 footprint) is gone."""
    for path in ("A", "B"):
        p_array, _ = V.v0_parts(path, "baseline_30mm", "10x", "array")
        p, parts = V.v0_parts(path, "baseline_30mm", "10x", "single")
        assert p.tec_module == "HP127_single"
        assert p.rail_length == pytest.approx(p_array.rail_length)
        assert p.tec_size == pytest.approx((40.0, 40.0, 3.81))
        names = {x.name for x in parts}
        assert "tec_envelope_HP127_single" in names
        assert "tec_module_1" not in names and "tec_module_2" not in names and "tec_module_3" not in names


def test_single_tec_module_is_classified_as_printable_mockup():
    cls, why, final_stage, mockup_ok, material = C.classify("tec_envelope_HP127_single")
    assert cls == C.PRINTABLE_MOCKUP
    assert mockup_ok is True
    assert "Tark" in why and "CP14-127" in why


def test_config_tag_distinguishes_single_from_array():
    tag_array = V.config_tag("A", "baseline_30mm", "array")
    tag_single = V.config_tag("A", "baseline_30mm", "single")
    assert tag_array != tag_single
    assert tag_single == tag_array + "_tec-single"


def test_print_manifest_for_single_tec_excludes_the_array_modules():
    for path in ("A", "B"):
        rows = R.print_manifest_rows(path, "baseline_30mm", "10x", "single")
        names = {r["part_name"] for r in rows}
        assert "tec_envelope_HP127_single" in names
        assert "tec_module_1" not in names


def test_assembly_sequence_for_single_tec_has_no_duplicate_or_gap_in_steps():
    for path in ("A", "B"):
        rows = AS.assembly_sequence_rows(path, "baseline_30mm", "10x", "single")
        steps = sorted(r["step"] for r in rows)
        assert steps == list(range(1, len(steps) + 1)), f"non-contiguous/duplicate steps for path {path}"
        names = [r["part_name"] for r in rows]
        assert len(names) == len(set(names)), f"duplicate part placed twice for path {path}"
        assert "tec_envelope_HP127_single" in names
        assert "tec_module_1" not in names


def test_assembly_sequence_covers_every_printed_part_for_single_tec_config():
    """Same coverage guarantee test_v0_assembly.py enforces for the array configs, re-run for the new axis."""
    NEVER_IN_V0_BUILD = {"cold_plate_spring_1", "cold_plate_spring_2", "cold_plate_spring_3", "cold_plate_spring_4",
                          "tec_lead_1", "tec_lead_2", "pt100_cable_inlet", "pt100_cable_mid", "pt100_cable_outlet"}
    for path in ("A", "B"):
        p, parts = V.v0_parts(path, "baseline_30mm", "10x", "single")
        seq = AS.assembly_sequence_rows(path, "baseline_30mm", "10x", "single")
        placed = {r["part_name"] for r in seq}
        for part in parts:
            if part.name in NEVER_IN_V0_BUILD or part.name == "capillary_dummy_rod":
                continue
            cls, why, final_stage, mockup_ok, mat = C.classify(part.name)
            if not mockup_ok:
                continue
            assert part.name in placed, f"{part.name} missing from the single-TEC assembly sequence for path {path}"


def test_export_and_write_functions_succeed_for_single_tec(tmp_path):
    exp = V.export_v0("A", "baseline_30mm", "10x", out=tmp_path, tec_module="single")
    assert exp["n_parts"] > 0
    out, rows = R.write_print_manifest("A", "baseline_30mm", "10x", out=tmp_path / "manifest.csv", tec_module="single")
    assert out.exists() and len(rows) > 0
    man = AS.write_assembly_manual("A", "baseline_30mm", "10x", out=tmp_path / "manual.md", tec_module="single")
    form = AS.write_fit_check_form("A", "baseline_30mm", "10x", out=tmp_path / "form.md", tec_module="single")
    assert man.exists() and man.stat().st_size > 0
    assert form.exists() and form.stat().st_size > 0
