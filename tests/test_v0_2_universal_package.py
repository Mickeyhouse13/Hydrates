"""MH-100 Independent STL Verification and Universal Printer Compatibility task: the restructured
V0.2 package (UNIVERSAL_STL/, STEP_REFERENCE/, BAMBU_STUDIO/, OTHER_SLICERS/, hashed manifest,
per-part mesh/dimension report, cross-slicer matrix, two separate V0/V1 PASS-FAIL reports) must never
silently include a mesh-check-FAIL part as if it were approved for print, and must never claim a
slicer compatibility result it did not actually obtain. Those two properties are this test file's
main concern -- the rest is a smoke test that the builder runs end to end and produces the files the
owner's instruction asked for.

build() rebuilds outputs/prototype_v0_2/ from the already-generated outputs/prototype_v0_1/ package
(it does not re-export CAD geometry itself) -- genuinely slow since the dimension report re-walks
every part's live CadQuery bbox. Session-scoped fixture so the suite pays that cost once.

Deliberately reads the EXISTING committed outputs/prototype_v0_1/print_readiness_report.json rather
than calling v0_1_release.print_readiness_report() itself: that function rewrites every STEP file in
outputs/prototype_v0_1/ (OCC's STEP writer embeds a generation timestamp in the header, so every
re-export is a byte-level diff against git even though the geometry is identical) -- a test file has
no business touching those committed outputs as a side effect of merely checking v0_2's packaging
logic."""
from __future__ import annotations

import json
import pathlib

import pytest

pytest.importorskip("cadquery")
pytest.importorskip("trimesh")

from mh100.cad import v0_2_universal_package as P


@pytest.fixture(scope="module")
def v0_1_report():
    path = pathlib.Path("outputs/prototype_v0_1/print_readiness_report.json")
    if not path.exists():
        pytest.skip("outputs/prototype_v0_1/print_readiness_report.json not present -- run "
                     "v0_1_release.print_readiness_report() at least once to generate the v0.1 "
                     "package this test packages from")
    return json.loads(path.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def built(v0_1_report):
    return P.build()


def test_mesh_fail_parts_never_reach_universal_stl_or_step(built, v0_1_report):
    mesh_fail_parts = set(v0_1_report["excluded_mesh_fail_parts"])
    # Zero failing parts is a successful repair outcome; exclusion logic must still
    # agree with the actual computed report rather than requiring old defects.
    universal_names = {f.stem.replace("_V0.2", "") for f in (built / "UNIVERSAL_STL").glob("*.stl")}
    step_names = {f.stem.replace("_V0.2", "") for f in (built / "STEP_REFERENCE").glob("*.step")}
    assert universal_names.isdisjoint(mesh_fail_parts), (
        f"mesh-check FAIL part(s) {mesh_fail_parts & universal_names} leaked into UNIVERSAL_STL/ -- "
        "this is exactly the 'silently mark compatibility as verified' failure mode the owner's "
        "instruction forbids")
    assert step_names.isdisjoint(mesh_fail_parts)
    manifest = json.loads((built / "MANIFEST_V0.2.json").read_text(encoding="utf-8"))
    assert set(manifest["excluded_from_universal_stl"]) == mesh_fail_parts


def test_universal_stl_and_step_reference_are_1to1(built):
    universal_names = {f.stem for f in (built / "UNIVERSAL_STL").glob("*.stl")}
    step_names = {f.stem for f in (built / "STEP_REFERENCE").glob("*.step")}
    assert universal_names == step_names
    assert len(universal_names) > 0


def test_manifest_hashes_are_real_sha256_of_the_actual_shipped_files(built):
    import hashlib
    manifest = json.loads((built / "MANIFEST_V0.2.json").read_text(encoding="utf-8"))
    assert manifest["files_sha256"], "manifest must record a hash for every shipped file"
    for rel_path, claimed_hash in manifest["files_sha256"].items():
        actual = hashlib.sha256((built / rel_path).read_bytes()).hexdigest()
        assert actual == claimed_hash, f"{rel_path}: manifest hash does not match the actual file on disk"
    assert manifest["git_commit_at_generation"]


def test_cross_slicer_matrix_never_claims_pass_for_an_untested_slicer(built):
    # No slicer binary or GUI is installed in this build environment -- the owner's instruction is
    # explicit: "If a slicer is unavailable, mark it NOT TESTED rather than PASS." This asserts the
    # matrix actually honors that, rather than trusting the generator's own docstring.
    import csv
    with open(built / "cross_slicer_compatibility_matrix.csv", encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    assert rows
    status_fields = ["import_without_errors", "retains_original_dimensions", "orientable_and_positionable",
                      "valid_layer_preview", "no_unintended_missing_walls_or_fused_components",
                      "nozzle_or_resolution_feature_check"]
    for row in rows:
        for field in status_fields:
            assert row[field] == "NOT TESTED", (
                f"{row['slicer']}/{row['file']}: {field} = {row[field]!r} -- no slicer is installed in "
                "this environment, so nothing here may read PASS")


def test_separate_v0_and_v1_pass_fail_reports_exist_and_are_distinct(built):
    v0 = json.loads((built / "V0_mechanical_print_PASS_FAIL.json").read_text(encoding="utf-8"))
    v1 = json.loads((built / "V1_functional_fabrication_PASS_FAIL.json").read_text(encoding="utf-8"))
    assert isinstance(v0["pass"], bool)
    assert isinstance(v1["pass"], bool)
    assert set(v0["gates"].keys()).isdisjoint(v1["gates"].keys()), (
        "the V0 mechanical-print and V1 functional-fabrication reports must cover disjoint gate sets, "
        "per the owner's instruction to keep them separate")
    assert "interposer_fabrication_readiness" in v1["gates"]
    assert "mesh_checks" in v0["gates"]


def test_per_part_mesh_and_dimension_report_covers_every_print_only_part(built, v0_1_report):
    report = json.loads((built / "per_part_mesh_and_dimension_report.json").read_text(encoding="utf-8"))
    reported_names = {row["part_name"] for row in report["parts"]}
    assert reported_names == set(v0_1_report["mesh_check_detail"] and
                                  [d["part_name"] for d in v0_1_report["mesh_check_detail"]])
    for row in report["parts"]:
        assert "sha256" in row and len(row["sha256"]) == 64


def test_package_readme_discloses_actual_exclusions_and_fabrication_restriction(built, v0_1_report):
    readme = (built / "README.md").read_text(encoding="utf-8")
    actual_exclusions = set(v0_1_report["excluded_mesh_fail_parts"])
    for name in actual_exclusions:
        assert name in readme, f"{name}: current failed part omitted from README"
    if not actual_exclusions:
        assert "NONE" in readme, "when defects are corrected, package must declare zero exclusions"
    assert "not authorized" in readme.lower()
