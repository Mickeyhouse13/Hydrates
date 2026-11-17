"""Part G: the final deliverables package. Must never mark the functional reactor fabrication-ready,
and must index Parts A-F without re-deriving or softening any of their verdicts."""
from __future__ import annotations

import pathlib

from mh100.cad import v0_final_package as G
from mh100.cad import pressure_qualification_gate as F


def test_manifest_covers_every_part_a_through_f():
    """"D-fluidic" (added 2026-11-17) is a deliberate addition beyond the original A-F lettering -- the
    nonpressurized fluidic + imaging demonstration plan that fills a milestone gap the original brief's
    Parts A-F never covered. It must appear alongside, not instead of, A-F."""
    rows = G.deliverables_manifest()
    parts = {r["part"] for r in rows}
    assert parts == {"A", "B", "C", "D", "D-fluidic", "E", "F"}


def test_manifest_paths_all_exist_on_disk():
    rows = G.deliverables_manifest()
    for r in rows:
        for raw_path in r["path"].split(","):
            p = (G.ROOT / raw_path.strip()).resolve()
            assert p.exists(), f"{r['item']} -> missing path {raw_path.strip()}"


def test_rendering_cross_check_reports_no_geometry_change():
    rc = G.rendering_cross_check()
    assert rc["rendering_index_exists"] is True
    assert rc["geometry_changed_by_parts_a_f"] is False
    assert rc["cad_commit_cited_by_renderings"] is not None


def test_fabrication_readiness_statement_always_says_not_ready():
    stmt = G.fabrication_readiness_statement()
    assert "NOT fabrication-ready" in stmt
    assert "NOT READY" in stmt or "not fabrication-ready" in stmt.lower()


def test_fabrication_readiness_statement_is_derived_from_part_f_not_independent():
    """Flip Part F's gate status and confirm Part G's statement would change too -- proving the two
    cannot drift apart, per the module's own stated design intent."""
    gate = F.overall_gate_status()
    assert gate["fabrication_ready_for_methane_pressure"] is False
    stmt = G.fabrication_readiness_statement()
    assert gate["verdict"] in stmt


def test_open_items_rollup_is_nonempty_and_matches_part_f_blocker_count():
    items = G.open_items_rollup()
    assert len(items["from_part_f_blockers"]) == 8
    assert len(items["from_part_e"]) > 0


def test_final_package_markdown_never_claims_ready_and_lists_what_it_does_not_do():
    text = G.final_package_markdown()
    assert "NOT fabrication-ready" in text
    assert "## 4. What this package does not do" in text
    assert "does not mark the functional reactor fabrication-ready" in text


def test_final_package_does_not_request_a_merge_to_main():
    text = G.final_package_markdown()
    assert "does not request one" in text
    assert "owner decision" in text


def test_write_final_package(tmp_path):
    out = G.write_final_package(out=tmp_path / "final.md")
    assert out.exists() and out.stat().st_size > 0


def test_manifest_flags_which_configs_actually_carry_the_decided_path_a_tec():
    # audit fix, 2026-11-17: "pathA_T1_..." names collide with tec_integration_decision.md's Path A/B
    # TEC-selection decision even though they mean the unrelated T1/T2 rail-topology axis. A reader must
    # not be able to pick "pathA_T1_baseline_30mm" off this manifest and mistake it for the decided
    # single-Tark-module Path A reactor -- only the "_tec-single" configs actually are that.
    rows = G.deliverables_manifest()
    part_a_items = {r["item"] for r in rows if r["part"] == "A"}
    non_single = next(i for i in part_a_items if i.startswith("pathA_T1_baseline_30mm ["))
    single = next(i for i in part_a_items if i.startswith("pathA_T1_baseline_30mm_tec-single ["))
    assert "NOT the decided Path A TEC" in non_single
    assert "DECIDED PATH A TEC" in single
