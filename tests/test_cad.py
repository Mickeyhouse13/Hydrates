"""Phase 3 CAD checks on the real solids. Skips where CadQuery/OCP cannot load (e.g. default py3.14 under Application Control)."""
import json
import math

import pytest

cq = pytest.importorskip("cadquery", exc_type=ImportError, reason="CadQuery unavailable in this interpreter")

from mh100.cad import assembly as A  # noqa: E402
from mh100.cad.parameters import Params  # noqa: E402
from mh100.calculations import optics as o  # noqa: E402


@pytest.fixture(scope="module")
def built():
    out = {}
    for s in "AB":
        p = Params(od_scenario=s)
        out[s] = (p, A.build_parts(p))
    return out


def part(parts, name):
    return next(x for x in parts if x.name == name)


@pytest.mark.parametrize("s", ["A", "B"])
def test_all_parts_are_valid_solids(built, s):
    p, parts = built[s]
    assert len(parts) == 34
    for x in parts:
        assert x.wp.val().isValid(), x.name
        assert x.volume > 0, x.name


@pytest.mark.parametrize("s", ["A", "B"])
def test_no_interference(built, s):
    p, parts = built[s]
    assert A.interference(parts) == []


@pytest.mark.parametrize("s", ["A", "B"])
def test_objective_cone_not_vignetted_over_scan(built, s):
    p, parts = built[s]
    assert A.cone_vignetting(p, parts) == {}


def test_30mm_scan_through_30mm_opening_is_vignetted():
    """Finding: the README 30 mm opening supports only ~27.3 mm of vignetting-free scan at NA 0.65."""
    p = Params(visible_length=30.0)
    assert p.scan_limit_frame == pytest.approx(27.28, abs=0.05)
    assert p.window_length_for_visible == pytest.approx(32.72, abs=0.05)
    hits = A.cone_vignetting(p, A.build_parts(p))
    assert "retaining_frame" in hits


def test_window_length_for_visible_removes_vignetting():
    p0 = Params(visible_length=30.0)
    p = p0.replace(window_length=round(p0.window_length_for_visible + 0.1, 2))
    assert A.cone_vignetting(p, A.build_parts(p)) == {}


@pytest.mark.parametrize("s", ["A", "B"])
def test_barrel_envelope_clear_with_margin(built, s):
    p, parts = built[s]
    assert A.barrel_collisions(p, parts) == {}
    c = A.clearance_summary(p, parts)
    assert c["margin_to_front_plane"] >= p.obj_margin


def test_barrel_envelope_detects_a_tall_part(built):
    p, parts = built["A"]
    tall = A.Part("tall", cq.Workplane("XY").box(10, 10, 20, centered=(True, True, False)).translate((0, 0, 0)), "aluminium", "structure")
    assert "tall" in A.barrel_collisions(p, parts + [tall])


def test_edmund_wd_conflict_is_survivable():
    """If the smaller listing WD (3.76 mm) were right, the margin shrinks but the envelope still clears the lid."""
    p = Params(obj_wd_min=o.OBJ_WD_EDMUND_CONFLICT_MM[0])
    parts = A.build_parts(p)
    assert A.barrel_collisions(p, parts, margin=0.0) == {}
    assert A.clearance_summary(p, parts)["margin_to_front_plane"] > 0


def test_glass_in_path_within_collar_range(built):
    p, _ = built["A"]
    assert p.total_glass_in_path <= o.OBJ_COVER_RANGE_MM[1]


def test_cone_solid_matches_optics_formula(built):
    p, _ = built["A"]
    cone = A.objective_cone(p)
    bb = cone.val().BoundingBox()
    assert (bb.xmax - bb.xmin) / 2 == pytest.approx(p.z_front_lens * math.tan(math.asin(o.OBJ_NA)), rel=1e-3)
    assert p.cone_radius_at_z(1.0) == pytest.approx(o.cone_radius_at_height(0.0, 1.0), rel=1e-9)


# ---------- parameter-driven regeneration ----------
def test_capillary_id_drives_geometry():
    for d in (0.050, 0.100, 0.150):
        p = Params(capillary_id=d)
        x = part(A.build_parts(p), "capillary_silica")
        expect = math.pi / 4 * (p.silica_od**2 - d**2) * p.capillary_total_length
        assert x.volume == pytest.approx(expect, rel=1e-3)


def test_cooled_length_drives_rail_and_checks_still_pass():
    for lc in (30.0, 50.0, 70.0):
        p = Params(cooled_length=lc, visible_length=min(27.0, lc - 4.0), window_length=min(30.0, lc + 2.0))
        parts = A.build_parts(p)
        bb = part(parts, "cold_rail").bbox()
        assert bb[1] - bb[0] == pytest.approx(lc + p.rail_margin, abs=1e-6)
        assert A.interference(parts) == []


def test_window_dimensions_drive_frame_opening():
    p = Params(window_length=36.0, window_width=10.0)
    v_default = part(A.build_parts(Params()), "retaining_frame").volume
    v_big = part(A.build_parts(p), "retaining_frame").volume
    assert v_big < v_default                                 # larger opening removes more material


def test_od_scenarios_change_groove_and_cover_height(built):
    pa, parts_a = built["A"]
    pb, parts_b = built["B"]
    assert pb.groove_width > pa.groove_width
    assert pb.z_cover_bottom > pa.z_cover_bottom
    assert pa.silica_od == pytest.approx(0.333) and pb.silica_od == pytest.approx(0.363)
    assert pa.finished_od == pytest.approx(0.363) and pb.finished_od == pytest.approx(0.393)
    assert part(parts_b, "capillary_silica").volume > part(parts_a, "capillary_silica").volume


def test_groove_sized_from_larger_od_bound(built):
    for s in "AB":
        p, _ = built[s]
        assert p.groove_width == pytest.approx(p.finished_od + p.od_tol + 2 * p.groove_clearance)


def test_cold_rail_volume_matches_analytic(built):
    p, parts = built["A"]
    gd = p.groove_depth
    pocket = 3 * math.pi * 0.85**2 * (p.rail_width / 2 - p.groove_width / 2 - 0.6)
    expect = p.rail_length * p.rail_width * p.rail_thickness - p.rail_length * p.groove_width * gd - pocket
    assert part(parts, "cold_rail").volume == pytest.approx(expect, rel=2e-3)


def test_stack_levels_are_consistent(built):
    p, _ = built["A"]
    assert p.z_rail_top > p.z_rail_bottom > p.z_tec_bottom > p.z_heat_bottom > p.z_ins_bottom == p.z_base_top > p.z_base_bottom
    assert p.z_frame_top < p.z_lid_bottom < p.z_lid_top < p.z_front_lens


# ---------- validation of inputs ----------
def test_parameter_validation():
    with pytest.raises(ValueError):
        Params(od_scenario="C")
    with pytest.raises(ValueError):
        Params(capillary_id=0.4)
    with pytest.raises(ValueError):
        Params(cooled_length=20.0)                              # rail shorter than the window


# ---------- provisional flags and status ----------
def test_provisional_parts_flagged_and_status_text(built):
    _, parts = built["A"]
    unflagged = [x.name for x in parts if x.role in ("fluidic", "reference", "sensor", "enclosure", "thermal") and not x.provisional]
    assert unflagged == ["capillary_silica", "capillary_coating"]   # datasheet-based, but their OD is still scenario-dependent
    assert part(parts, "cold_rail").notes.lower().count("provisional") >= 1


# ---------- round trip ----------
def test_step_round_trip_preserves_volume(built, tmp_path):
    _, parts = built["A"]
    for name in ("cold_rail", "retaining_frame", "capillary_silica"):
        f = tmp_path / f"{name}.step"
        cq.exporters.export(part(parts, name).wp, str(f))
        back = cq.importers.importStep(str(f))
        assert back.val().Volume() == pytest.approx(part(parts, name).volume, rel=1e-6)


# ---------- Phase 4: replacement and sensitivity ----------
from mh100.cad import replacement as R  # noqa: E402
from mh100.cad import sensitivity as S  # noqa: E402


def test_cartridge_lifts_out_vertically_with_open_top_notches(built):
    _, parts = built["A"]
    assert R.lift_sweep(parts) == {}


def test_closed_end_slots_trap_the_capillary():
    p = Params(enclosure_slot_open_top=False)
    blocked = R.lift_sweep(A.build_parts(p))
    assert set(blocked) == {"capillary_silica", "capillary_coating"}
    assert all(set(v) == {"enclosure_shell"} for v in blocked.values())


def test_sensitivity_thick_frame_breaks_cone_and_barrel():
    r = S.evaluate("frame 3.0", {"frame_thickness": 3.0})
    assert r["cone_vignetted_parts"] >= 1 and r["barrel_collisions"] >= 1 and not r["scan_ok"]


def test_sensitivity_tall_lid_stack_breaks_barrel_margin():
    r = S.evaluate("lid gap 2.0", {"enclosure_lid_gap": 2.0})
    assert r["barrel_collisions"] >= 1 and not r["margin_ok_vs_placeholder"]


def test_cover_retention_flags_high_cover():
    assert Params().cover_retention == pytest.approx(0.90, abs=0.01)
    assert not S.evaluate("cover gap 1.0", {"cover_gap": 1.0})["cover_retained"]
    assert not S.evaluate("frame 1.0", {"frame_thickness": 1.0})["cover_retained"]


def test_collar_limit_enforced_in_sensitivity():
    assert not S.evaluate("cover 1.0", {"cover_thickness": 1.0})["glass_within_collar"]
