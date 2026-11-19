"""V0 3D-print prototype package: classification coverage, the dummy capillary rod, V0 STL/STEP export,
the print manifest, and the printability report/BOM."""
from __future__ import annotations

import pathlib

import pytest

pytest.importorskip("cadquery")

from mh100.cad import v0_classification as C
from mh100.cad import v0_print as V
from mh100.cad.parameters import Params
from mh100.cad import assembly as A


@pytest.mark.parametrize("topo", ["T1", "T2"])
def test_every_live_part_is_classified_for_both_thermal_topologies(topo):
    p = Params.for_objective("10x", od_scenario="A", thermal_topology=topo)
    parts = A.build_parts(p)
    missing, _extra = C.audit_coverage([x.name for x in parts])
    assert missing == []


def test_classification_values_are_from_the_fixed_taxonomy():
    valid = {C.PRINTABLE_MOCKUP, C.PRINTABLE_POTENTIAL, C.PURCHASE, C.MACHINE, C.BLOCKED}
    for name, row in C.TABLE.items():
        assert row[0] in valid, name


def test_pressure_boundary_and_tec_preload_parts_are_blocked():
    # these sit explicitly on the undesigned pressure boundary or the unresolved 675 N TEC preload path --
    # the instruction is unambiguous that neither may ever be treated as a completed/functional print.
    for name in ("fitting_inlet", "fitting_outlet", "tee_junction", "pressure_tap",
                 "cold_plate_spring_1", "cold_plate_spring_2", "cold_plate_spring_3", "cold_plate_spring_4",
                 "lid_gasket", "notch_seal_lower_inlet"):
        assert C.classify(name)[0] == C.BLOCKED, name


def test_real_capillary_and_optics_are_purchase_never_printed():
    for name in ("capillary_silica", "capillary_coating", "optical_cover", "enclosure_window"):
        cls, *_ = C.classify(name)
        assert cls == C.PURCHASE, name


def test_tec_modules_are_printable_mockup_dummies():
    cls, why, *_ = C.classify("tec_module_1")
    assert cls == C.PRINTABLE_MOCKUP and "dummy" in why.lower()
    for name in ("tec_module_2", "tec_module_3"):
        cls, why, *_ = C.classify(name)
        assert cls == C.PRINTABLE_MOCKUP and "tec_module_1" in why


def test_unknown_part_raises_rather_than_silently_passing():
    with pytest.raises(KeyError):
        C.classify("not_a_real_part")


def test_capillary_dummy_rod_is_solid_and_sized_to_conservative_od():
    p = Params.for_objective("10x", od_scenario="A")
    rod = V.capillary_dummy_rod(p)
    x0, x1, y0, y1, z0, z1 = rod.bbox()
    assert x1 - x0 == pytest.approx(p.capillary_total_length, abs=1e-6)
    assert (y1 - y0) == pytest.approx(p.finished_od_max, abs=1e-6)
    assert "never" in rod.notes.lower() or "stand-in" in rod.notes.lower()


@pytest.mark.parametrize("path", ["A", "B"])
def test_v0_parts_excludes_real_capillary_and_includes_dummy_rod(path):
    p, parts = V.v0_parts(path, "baseline_30mm")
    names = {x.name for x in parts}
    assert "capillary_silica" not in names and "capillary_coating" not in names
    assert "capillary_dummy_rod" in names


def test_window_comparison_extended_variant_reduces_unobserved_margin():
    rows = {(r["variant"], r["objective"]): r for r in V.window_comparison()}
    base = rows[("baseline_30mm", "50x")]
    ext = rows[("extended_48mm", "50x")]
    assert ext["unobserved_margin_mm"] < base["unobserved_margin_mm"]
    assert ext["cooled_length_mm"] == base["cooled_length_mm"] == 50.0   # Option B: cooled length untouched


def test_export_v0_writes_step_and_stl_for_every_part_under_its_print_category(tmp_path):
    r = V.export_v0(path="B", window_variant="baseline_30mm", out=tmp_path)
    step_dir, stl_dir = pathlib.Path(r["step_dir"]), pathlib.Path(r["stl_dir"])
    for part in r["parts"]:
        category = r["categories"][part.name]
        assert category in (C.PRINT_ONLY, C.REFERENCE_ONLY, C.BLOCKED_DO_NOT_PRINT)
        assert (stl_dir / category / f"{part.name}.stl").exists()
        assert (step_dir / category / f"{part.name}.step").exists()
    assembly_steps = list(step_dir.glob("MH100_V0_assembly_*.step"))
    print_plate_stls = list(stl_dir.glob("MH100_V0_print_plate_*.stl"))
    reference_all_stls = list(stl_dir.glob("MH100_V0_all_parts_REFERENCE_ONLY_NOT_A_PRINT_PLATE_*.stl"))
    assert len(assembly_steps) == 1 and assembly_steps[0].stat().st_size > 0
    assert len(print_plate_stls) == 1 and print_plate_stls[0].stat().st_size > 0
    assert len(reference_all_stls) == 1 and reference_all_stls[0].stat().st_size > 0


def test_export_v0_clears_stale_files_from_a_prior_flat_layout(tmp_path):
    """Audit fix, 2026-11-17: before the print_category subfolders existed, every part's STEP/STL was
    written flat into step_dir/stl_dir. Re-exporting into the same directory must not leave that old,
    now-orphaned layout sitting next to the new one forever -- step_dir/stl_dir are fully regenerated
    output, so a stale file from a previous layout or a removed/renamed part must not survive a re-export."""
    r = V.export_v0(path="B", window_variant="baseline_30mm", out=tmp_path)
    step_dir, stl_dir = pathlib.Path(r["step_dir"]), pathlib.Path(r["stl_dir"])
    stale_step, stale_stl = step_dir / "some_removed_part.step", stl_dir / "some_removed_part.stl"
    stale_step.write_text("stale")
    stale_stl.write_text("stale")
    V.export_v0(path="B", window_variant="baseline_30mm", out=tmp_path)
    assert not stale_step.exists() and not stale_stl.exists()


def test_export_v0_print_plate_never_includes_blocked_or_reference_parts(tmp_path):
    # the specific risk the audit flagged: a pressure fitting or TEC-preload spring STL being
    # indistinguishable from an approved, ready-to-print part on the combined plate.
    r = V.export_v0(path="B", window_variant="baseline_30mm", out=tmp_path)
    assert r["categories"]["cold_plate_spring_1"] == C.BLOCKED_DO_NOT_PRINT
    assert r["categories"]["fitting_inlet"] == C.BLOCKED_DO_NOT_PRINT
    assert r["categories"]["optical_cover"] == C.REFERENCE_ONLY
    assert r["categories"]["capillary_dummy_rod"] == C.REFERENCE_ONLY
    assert r["n_print_only_parts"] < r["n_parts"]


def test_print_category_matches_classification_buckets():
    assert C.print_category("cold_plate_spring_1") == C.BLOCKED_DO_NOT_PRINT
    assert C.print_category("fitting_inlet") == C.BLOCKED_DO_NOT_PRINT
    assert C.print_category("optical_cover") == C.REFERENCE_ONLY      # PURCHASE
    assert C.print_category("cold_rail") == C.REFERENCE_ONLY          # MACHINE
    assert C.print_category("tec_module_1") == C.PRINT_ONLY           # PRINTABLE_MOCKUP
    assert C.print_category("enclosure_shell") == C.PRINT_ONLY        # PRINTABLE_POTENTIAL
    assert C.print_category("capillary_dummy_rod") == C.REFERENCE_ONLY


def test_print_manifest_never_lists_a_part_with_mockup_ok_false():
    from mh100.cad import v0_report as R
    rows = R.print_manifest_rows("B", "baseline_30mm")
    names = {r["part_name"] for r in rows}
    assert "cold_plate_spring_1" not in names    # v0_mockup_ok=False: not even a non-functional mockup


def test_print_manifest_includes_coupons_and_machine_class_mockups():
    from mh100.cad import v0_report as R
    rows = R.print_manifest_rows("B", "baseline_30mm")
    names = {r["part_name"] for r in rows}
    assert "coupon_screw_ladder" in names
    assert "cold_rail" in names        # MACHINE class, but v0_mockup_ok=True (fit-check envelope)
    cold_rail_row = next(r for r in rows if r["part_name"] == "cold_rail")
    assert cold_rail_row["classification"] == C.MACHINE


def test_printability_report_and_bom_render_without_error():
    from mh100.cad import v0_report as R
    text = R.printability_report()
    assert "BLOCKED" in text and "675 N" in text
    rows = R.bom_rows()
    assert len(rows) == 61   # Path B / T2: 62 live parts (+cots_connection_transition), capillary_silica+coating collapsed into 1 dummy rod
