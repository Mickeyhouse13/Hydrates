"""V0.2 item 1: the real print-plate arrangement (v0_1_plate_layout.py). Unlike the rest of the V0.1/V0.2
release pipeline (v0_1_release.py, v0_1_mesh_checks.py), which this repo has so far only verified by
direct Python invocation, this module's correctness is load-bearing enough (a real geometric transform +
a packer an owner's print job depends on) to warrant dedicated automated tests, not just manual checks."""
from __future__ import annotations

import pathlib

import pytest

pytest.importorskip("cadquery")

from mh100.cad import v0_1_mesh_checks as M
from mh100.cad import v0_1_plate_layout as PL
from mh100.cad import v0_classification as C
from mh100.cad import v0_print as V
from mh100.cad.common import Part, box


def _box_part(name, dx, dy, dz):
    return Part(name=name, wp=box(0, dx, 0, dy, 0, dz), material="aluminium", role="structure")


def test_resolve_build_volume_falls_back_to_placeholder_when_no_profile():
    vol, is_placeholder = PL.resolve_build_volume(None)
    assert vol == M.PRINTER_VOLUME_MM
    assert is_placeholder is True


def test_resolve_build_volume_uses_real_profile_when_complete():
    profile = M.PrinterProfile(printer_model="Prusa MK4S", process="FDM, 0.4mm nozzle",
                                build_volume_mm=(250.0, 210.0, 220.0), material="PETG",
                                slicer_preview_confirmed=True, slicer_preview_reference="screenshot.png")
    vol, is_placeholder = PL.resolve_build_volume(profile)
    assert vol == (250.0, 210.0, 220.0)
    assert is_placeholder is False


def test_resolve_build_volume_falls_back_when_profile_incomplete():
    profile = M.PrinterProfile(printer_model="", process="FDM", build_volume_mm=(250.0, 210.0, 220.0),
                                material="PETG", slicer_preview_confirmed=True, slicer_preview_reference="x")
    vol, is_placeholder = PL.resolve_build_volume(profile)
    assert vol == M.PRINTER_VOLUME_MM
    assert is_placeholder is True


@pytest.mark.parametrize("dx,dy,dz,expect_note_contains", [
    (10, 10, 1, "as-modelled"),      # Z already thinnest -- no rotation
    (1, 10, 10, "about Y"),          # X thinnest -> rotate about Y to bring X-extent to Z
    (10, 1, 10, "about X"),          # Y thinnest -> rotate about X to bring Y-extent to Z
])
def test_reorient_for_printing_picks_the_smallest_extent_as_new_z(dx, dy, dz, expect_note_contains):
    part = _box_part("p", dx, dy, dz)
    rwp, note = PL._reorient_for_printing(part)
    assert expect_note_contains in note
    new_dx, new_dy, new_dz = PL._footprint(rwp)
    # Whatever the original smallest extent was, it must now be the Z extent, and the footprint area
    # (the other two extents) must be preserved (a rotation changes orientation, not size).
    assert new_dz == pytest.approx(min(dx, dy, dz))
    assert sorted([new_dx, new_dy]) == pytest.approx(sorted([d for d in (dx, dy, dz) if d != min(dx, dy, dz)]))


def test_place_puts_the_bbox_min_corner_exactly_at_the_target_xy_and_z0():
    part = _box_part("p", 10, 20, 5)
    placed = PL._place(part.wp, 37.5, -12.0)
    b = placed.val().BoundingBox()
    assert b.xmin == pytest.approx(37.5)
    assert b.ymin == pytest.approx(-12.0)
    assert b.zmin == pytest.approx(0.0)


def test_pack_footprints_enforces_the_part_margin_between_adjacent_items():
    items = [("a", 10, 10), ("b", 10, 10)]
    plates = PL.pack_footprints(items, bed_w=100, bed_h=100, part_margin=5.0)
    assert len(plates) == 1
    row = {k: (x, y) for k, x, y in plates[0]}
    # Same shelf (same y); x-separation must be at least width + margin.
    assert row["a"][1] == row["b"][1]
    assert abs(row["b"][0] - row["a"][0]) >= 10 + 5.0 - 1e-9


def test_pack_footprints_spills_onto_a_new_plate_when_the_bed_is_too_small():
    # Two 60x60 items on a 100x100 bed: side by side (60+margin) exceeds 100, and stacked (60+margin)
    # also exceeds 100 -- so they cannot share one plate no matter how they're arranged.
    items = [("a", 60, 60), ("b", 60, 60)]
    plates = PL.pack_footprints(items, bed_w=100, bed_h=100, part_margin=5.0)
    assert len(plates) == 2
    assert {k for k, _, _ in plates[0]} | {k for k, _, _ in plates[1]} == {"a", "b"}


def test_pack_footprints_raises_for_a_single_item_too_large_for_the_bed():
    with pytest.raises(ValueError):
        PL.pack_footprints([("huge", 500, 10)], bed_w=100, bed_h=100)


def test_build_layout_on_two_identical_boxes_is_non_overlapping_and_passes():
    a = _box_part("box_a", 10, 10, 5)
    b = _box_part("box_b", 10, 10, 5)
    layout = PL.build_layout([a, b], build_volume_mm=(220.0, 220.0, 250.0))
    assert layout["pass"] is True
    assert layout["n_overlap_fails"] == 0
    assert layout["too_tall"] == []
    assert set(layout["placements"]) == {"box_a", "box_b"}
    # Exact OCC check on the real placed solids -- not just trusting the packer's own bookkeeping.
    for check in layout["interference"]:
        assert check["pass"] is True
        assert check["intersection_volume_mm3"] < 1e-6


def test_build_layout_detects_too_tall_parts_against_a_shallow_build_volume():
    # All three extents equal and larger than the build volume's Z: reorientation picks the smallest
    # extent as the new Z (here, any face -- they're all the same), so this part is genuinely too tall
    # in EVERY orientation, unlike a part with one short axis that reorientation could rescue.
    tall = _box_part("tall_box", 50, 50, 50)
    layout = PL.build_layout([tall], build_volume_mm=(220.0, 220.0, 20.0))
    assert layout["pass"] is False
    assert len(layout["too_tall"]) == 1
    assert layout["too_tall"][0]["part_name"] == "tall_box"


def test_forced_overlap_is_actually_caught_by_the_exact_occ_check():
    """Sanity check on the checking mechanism itself, not the packer: two shapes placed at the SAME
    position must show a nonzero, correctly-sized intersection volume, so a real defeat (e.g. two
    non-convex parts whose bboxes clear but whose real shapes touch) would not be silently missed."""
    a = _box_part("a", 10, 10, 5)
    b = _box_part("b", 10, 10, 5)
    wa = PL._place(a.wp, 0, 0)
    wb = PL._place(b.wp, 0, 0)
    inter = wa.intersect(wb)
    vol = inter.val().Volume() if inter.vals() else 0.0
    assert vol == pytest.approx(10 * 10 * 5)


def test_export_plates_writes_one_stl_and_step_per_plate_covering_every_part(tmp_path):
    a = _box_part("a", 60, 60, 5)
    b = _box_part("b", 60, 60, 5)
    layout = PL.build_layout([a, b], build_volume_mm=(80.0, 80.0, 250.0), bed_edge_margin=5.0)
    assert layout["n_plates"] == 2   # forced to spill, same reasoning as the bed-too-small test above
    written = PL.export_plates(layout, tmp_path, "test_tag")
    assert len(written) == 2
    all_names = set()
    for w in written:
        stl = pathlib.Path(w["stl"])
        step = pathlib.Path(w["step"])
        assert stl.exists() and stl.stat().st_size > 0
        assert step.exists() and step.stat().st_size > 0
        all_names.update(w["part_names"])
    assert all_names == {"a", "b"}


def test_build_layout_on_the_real_v0_print_only_part_set_is_non_overlapping_and_fits_the_placeholder_bed():
    """Integration check against the actual, current V0.2 configuration (the one v0_1_release.py ships),
    not just synthetic boxes -- this is the exact part set the real print-readiness report lays out."""
    p, parts = V.v0_parts(path="A", window_variant="extended_50mm", objective="50x", tec_module="single", interposer=True)
    print_only = [x for x in parts if C.print_category(x.name) == C.PRINT_ONLY]
    assert len(print_only) > 0
    vol, _ = PL.resolve_build_volume(None)
    layout = PL.build_layout(print_only, vol)
    assert layout["n_overlap_fails"] == 0
    assert set(layout["placements"]) == {x.name for x in print_only}
    for check in layout["interference"]:
        assert check["pass"] is True
