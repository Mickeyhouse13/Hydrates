"""Engineering regression checks for the V0.2 NONFUNCTIONAL print-only repairs."""
from __future__ import annotations

import pytest

pytest.importorskip("cadquery")
from mh100.cad import v0_print as V
from mh100.cad.parameters import Params
from mh100.cad.common import box
from mh100.cad import v0_classification as C


def _v0():
    return V.v0_parts(path="A", window_variant="extended_50mm",
                      objective="50x", tec_module="single", interposer=True)


def test_v0_fixes_are_opt_in_and_do_not_change_authoritative_cad_defaults():
    assert Params().pt100_v0_exit_drop_mm == 0.0
    p, parts = _v0()
    assert p.pt100_v0_exit_drop_mm == pytest.approx(3.0)
    assert p.window_length == pytest.approx(50.0)
    assert p.cooled_length == pytest.approx(50.0)
    assert {x.name for x in parts} >= {"retaining_frame", "enclosure_shell", "cold_rail", "cold_spreader"}


def test_print_inspection_frame_removes_thin_integrated_glass_lip():
    p, parts = _v0()
    frame = next(x for x in parts if x.name == "retaining_frame")
    cx = p.window_length / 2 + p.cover_margin
    cy = p.frame_opening_width / 2 + p.cover_margin
    # The cap above the glass pocket is deliberately absent in V0 ONLY.
    probe = box(-cx, cx, -cy, cy, p.z_cover_top, p.z_frame_top)
    overlap = frame.wp.intersect(probe)
    assert sum(s.Volume() for s in overlap.vals()) < 1e-6
    assert "NONRETENTIVE" in frame.notes or "OPEN-TOP" in frame.notes
    # Frame still has its full external rails for optical/packaging fit.
    assert frame.bbox()[1] - frame.bbox()[0] == pytest.approx(p.rail_length)


def test_v0_pt100_glass_gasket_separation_exceeds_fdm_threshold():
    p, parts = _v0()
    zs = (p.z_rail_top + p.z_rail_bottom) / 2
    z_port_top = zs - p.pt100_v0_exit_drop_mm + p.pt100_mount_hole_d / 2
    z_groove_bottom = p.z_lid_bottom - p.gasket_groove[1]
    assert z_groove_bottom - z_port_top >= 0.8
    assert all(any(x.name == f"pt100_cable_{suffix}" for x in parts)
               for suffix in ("inlet", "mid", "outlet"))


def test_fit_dummies_remain_machine_class_and_blocked_parts_stay_blocked():
    for name in ("cold_rail", "cold_spreader", "heat_rejection_block"):
        assert C.classify(name)[0] == C.MACHINE
        assert C.print_category(name) == C.REFERENCE_ONLY
    for name in ("fitting_inlet", "fitting_outlet", "tee_junction", "pressure_tap"):
        assert C.print_category(name) == C.BLOCKED_DO_NOT_PRINT
