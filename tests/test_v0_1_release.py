"""V0.2 item 8: the corrected release package must contain ONLY approved printable parts -- a
PRINT_ONLY-classified part that fails its own mesh_checks (a known thin-wall defect) must never reach a
print plate just because it happens to pack. This is the one piece of v0_1_release.py's behaviour that
isn't already covered by test_v0_1_plate_layout.py (which tests the packer/arrangement in isolation,
not this filtering step), so it gets a dedicated, if minimal, test of its own.

print_readiness_report() rebuilds the whole CAD tree and writes STL/STEP files for every part -- genuinely
slow (order 15s). Session-scoped fixture so the suite pays that cost once, not once per assertion."""
from __future__ import annotations

import pytest

pytest.importorskip("cadquery")

from mh100.cad import v0_1_release as R


@pytest.fixture(scope="module")
def report():
    return R.print_readiness_report()


def test_report_runs_end_to_end_without_error(report):
    assert isinstance(report["v0_mechanical_print_pass"], bool)
    assert isinstance(report["v1_interposer_fabrication_pass"], bool)


def test_approved_plus_excluded_accounts_for_every_print_only_part(report):
    assert report["n_approved_for_plate"] + len(report["excluded_mesh_fail_parts"]) == report["n_print_only"]


def test_no_mesh_check_failing_part_is_ever_placed_on_a_plate(report):
    failing_names = {r["part_name"] for r in report["mesh_check_detail"] if not r["pass"]}
    placed_names = set(report["plate_layout_detail"]["placements"])
    # After a successful printability repair this set is correctly EMPTY; do not
    # make the tests assert that a known defect must remain forever.
    assert failing_names & placed_names == set(), (
        f"mesh_checks-failing part(s) {failing_names & placed_names} were placed on a print plate -- "
        "V0.2 item 8 requires the plates to contain only approved printable parts"
    )


def test_excluded_parts_match_the_mesh_checks_failures_exactly(report):
    failing_names = {r["part_name"] for r in report["mesh_check_detail"] if not r["pass"]}
    assert set(report["excluded_mesh_fail_parts"]) == failing_names


def test_excluded_parts_individual_stls_still_exist_for_review(report):
    import pathlib
    stl_dir = pathlib.Path(report["outputs"]["category_tree"]) / "PRINT_ONLY" / "stl"
    for name in report["excluded_mesh_fail_parts"]:
        assert (stl_dir / f"{name}.stl").exists(), f"{name}.stl should still be kept for engineering review"


def test_package_readme_is_written_and_names_every_excluded_part(report):
    import pathlib
    readme = pathlib.Path(report["outputs"]["category_tree"]) / "README.md"
    assert readme.exists()
    text = readme.read_text(encoding="utf-8")
    assert "approved printable parts" in text
    for name in report["excluded_mesh_fail_parts"]:
        assert name in text
    # The package must never claim readiness it hasn't earned.
    if not report["v0_mechanical_print_pass"]:
        assert "FAIL" in text
        assert "Do not send" in text


def test_print_plate_files_contain_exactly_the_approved_parts(report):
    import trimesh
    all_vertices_count = 0
    for f in report["plate_files"]:
        mesh = trimesh.load_mesh(f["stl"], process=True)
        assert mesh.vertices.shape[0] > 0
        all_vertices_count += mesh.vertices.shape[0]
    assert all_vertices_count > 0
    # Every exported plate's part_names list, taken together, must equal the approved set exactly --
    # neither short (an approved part silently dropped) nor long (an excluded part silently included).
    all_plate_part_names = set()
    for f in report["plate_files"]:
        all_plate_part_names.update(f["part_names"])
    assert all_plate_part_names == set(report["plate_layout_detail"]["placements"])
    assert all_plate_part_names.isdisjoint(set(report["excluded_mesh_fail_parts"]))
