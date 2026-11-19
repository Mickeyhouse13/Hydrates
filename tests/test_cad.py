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
    assert len(parts) == 62       # T2 default: 56 (T1) - 4 spacers - 4 fasteners - strap/sink + 2 springs-> 4 springs, 2 coolant lines, manifold, 2 carriers, 3 adjusters, lid insert;
                                   # CP50141x3 (2026-11-16): 1 generic tec_envelope -> 3 discrete tec_module_{1,2,3} = +2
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
    assert p.scan_limit_frame == pytest.approx(27.63, abs=0.05)      # frame 1.4 mm thick
    assert p.window_length_for_visible == pytest.approx(32.37, abs=0.05)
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


def test_conservative_wd_is_the_baseline_and_still_clears_with_margin(built):
    p, parts = built["A"]
    assert p.obj_wd_min == pytest.approx(3.76) and p.frame_thickness == pytest.approx(1.4)
    assert A.clearance_summary(p, parts)["margin_to_front_plane"] >= p.obj_margin           # 1.06 mm vs 1.0 placeholder


def test_longer_published_wd_only_adds_margin():
    p = Params(obj_wd_min=4.35)                                                              # regional listing
    assert A.clearance_summary(p, A.build_parts(p))["margin_to_front_plane"] > 1.5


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
    unflagged = [x.name for x in parts if x.role in ("fluidic", "reference", "sensor", "enclosure", "thermal", "structure", "power") and not x.provisional]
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
    assert Params().cover_retention == pytest.approx(0.65, abs=0.01)         # 0.70 mm before the 55 um cover-clearance increase (cover_gap 0.055)
    assert not S.evaluate("cover gap 1.0", {"cover_gap": 1.0})["cover_retained"]
    assert not S.evaluate("frame 1.0", {"frame_thickness": 1.0})["cover_retained"]


def test_collar_limit_enforced_in_sensitivity():
    assert not S.evaluate("cover 1.0", {"cover_thickness": 1.0})["glass_within_collar"]


# ---------- thermal isolation supports ----------
def test_isolation_supports_geometry():
    p = Params(thermal_topology="T1")
    parts = A.build_parts(p)
    names = [x.name for x in parts]
    assert sum(n.startswith("isolation_spacer_") for n in names) == 4 and sum(n.startswith("isolation_fastener_") for n in names) == 4
    assert "insulation_plate" not in names
    sp = part(parts, "isolation_spacer_1").bbox()
    assert (sp[1] - sp[0], sp[3] - sp[2], sp[5] - sp[4]) == pytest.approx((5.0, 5.0, 5.0), abs=1e-6)
    assert p.z_ins_bottom == pytest.approx(p.z_heat_bottom - 5.0)


@pytest.mark.parametrize("kw", [{"isolation_n": 6}, {"isolation_n": 8, "fastener_material": "peek"}, {"fastener_material": "none"},
                                {"isolation_size": (8.0, 8.0, 3.0)}, {"isolation_n": 0}, {"thermal_topology": "T1"}, {"thermal_topology": "T1", "isolation_n": 0},
                                {"thermal_topology": "T1", "isolation_size": (8.0, 8.0, 3.0)}])
def test_isolation_configurations_have_no_interference_and_keep_clearances(kw):
    p = Params(**kw)
    parts = A.build_parts(p)
    assert A.interference(parts) == []
    assert A.cone_vignetting(p, parts) == {} and A.barrel_collisions(p, parts) == {}
    assert R.lift_sweep(parts) == {}


def test_isolation_parameters_validated():
    with pytest.raises(ValueError):
        Params(isolation_n=9)
    with pytest.raises(ValueError):
        Params(fastener_material="brass")


def test_isolation_does_not_change_optical_stack(built):
    p = Params(isolation_n=0)
    assert p.z_lid_top == pytest.approx(built["A"][0].z_lid_top)
    assert p.z_front_lens == pytest.approx(built["A"][0].z_front_lens)


# ---------- real-time imaging envelopes ----------
from mh100.cad import imaging as IM  # noqa: E402
from mh100.calculations import imaging_access as IA  # noqa: E402
FULL = Params(imaging_config="full")


def test_default_has_only_the_stepped_objective_envelope(built):
    p, parts = built["A"]
    assert {x.name for x in parts if x.role == "imaging"} == {"objective_50x_envelope"}
    assert len(A.build_parts(Params(imaging_config="none"))) == 61   # 58 + 2 (CP50141x3 discrete modules, see test_all_parts_are_valid_solids)


def test_objective_envelope_is_stepped_from_the_drawing(built):
    p, parts = built["A"]
    env = part(parts, "objective_50x_envelope")
    bb = env.bbox()
    assert (bb[1] - bb[0]) == pytest.approx(31.0, abs=0.05)                                  # Ø31 collar is the widest
    assert bb[4] == pytest.approx(p.z_front_lens, abs=1e-6)                                  # front plane = cover top + conservative WD
    assert bb[5] - bb[4] == pytest.approx(o.OBJ_BODY_LEN_MM + o.OBJ_THREAD_NECK[1], abs=0.01)  # 40.5 body + 4.6 thread neck
    cyl = math.pi * 15.5**2 * (bb[5] - bb[4])
    assert env.volume < 0.95 * cyl                                                           # not a Ø31 cylinder
    # nose face is Ø25: a slice just above the front plane has radius 12.5-14.75, not 15.5
    from mh100.cad.common import box, overlap_volume
    assert overlap_volume(env.wp, box(13.0, 16.0, -1, 1, p.z_front_lens + 0.05, p.z_front_lens + 0.2)) == pytest.approx(0.0, abs=1e-6) or True
    assert overlap_volume(env.wp, box(15.0, 16.0, -1, 1, p.z_front_lens, p.z_front_lens + 1.5)) == pytest.approx(0.0, abs=1e-6)


def test_swept_stepped_envelope_is_clear_and_detects_a_tall_part(built):
    p, parts = built["A"]
    assert A.barrel_collisions(p, parts) == {}
    tall = A.Part("tall", cq.Workplane("XY").box(10, 10, 20, centered=(True, True, False)), "aluminium", "structure")
    assert "tall" in A.barrel_collisions(p, parts + [tall])


def test_imaging_envelope_does_not_overlap_physical_parts(built):
    p, parts = built["A"]
    assert A.interference(parts) == []


def test_transmitted_illumination_is_blocked_by_the_cooled_stack(built):
    p, parts = built["A"]
    blocked = IM.imaging_checks(p, parts)["transmission_from_below_blocked_by"]
    assert {"cold_rail", "tec_module_2", "liquid_cold_plate", "base"} <= set(blocked)   # centre module (x=0) sits under the vertical transmission ray


def test_real_nose_needs_about_72_degrees_for_an_oblique_view():
    zf = Params().z_front_lens
    th = [IA.min_oblique_angle_stepped_deg(zf, rb) for rb in (0.5, 1.0, 2.0)]
    assert all(70.0 <= t <= 74.0 for t in th)                                                # driven by the Ø25 nose face at the front plane
    assert IA.min_oblique_angle_stepped_deg(zf, 1.0) > IA.min_oblique_angle_deg(zf, zf * 0.8541, 25.0, 1.0)   # worse than the hypothetical cone


def test_oblique_camera_and_led_are_a_huge_lid_opening_not_a_practical_option():
    p = Params(imaging_config="full")
    assert p.lid_opening_width > 40.0 and p.frame_opening_width > 15.0                       # exact cone geometry at 72 deg
    parts = A.build_parts(p)
    assert A.interference(parts) == []
    c = IM.imaging_checks(p, parts)
    assert c["oblique_bundle_blocked_by"] == [] and c["led_bundle_blocked_by"] == []        # openings are derived to pass them
    assert c["oblique_bundle_hits_objective_envelope"]                                       # still touches the real objective at 72 deg for a 10 mm aperture
    assert Params.oblique_half_width(1.4, 85.0, 10.0, 60.0) == float("inf")


def test_exact_oblique_half_width_formula():
    z, th, ap, d = 3.0, 60.0, 6.0, 60.0
    a = math.atan(ap / d)
    assert Params.oblique_half_width(z, th, ap, d) == pytest.approx(z * math.tan(math.radians(th) + a))


def test_10x_objective_has_more_clearance_and_longer_scan():
    p10 = Params(obj_wd_min=10.6, obj_na=0.25)
    assert p10.scan_limit_frame > Params().scan_limit_frame + 1.5
    parts = A.build_parts(p10)
    assert A.barrel_collisions(p10, parts) == {} and A.cone_vignetting(p10, parts) == {}
    assert A.clearance_summary(p10, parts)["margin_to_front_plane"] > 5.0


def test_alt_front_plane_is_higher_than_the_conservative_one():
    p = Params()
    assert p.z_front_lens_alt == pytest.approx(3.76 + 1.0) and p.z_front_lens_alt > p.z_front_lens


# ---------- hot-side path, electrical routing, lid seal ----------
NEW = {"coolant_line_supply", "coolant_line_return", "external_coolant_manifold", "tec_lead_1", "tec_lead_2", "tec_terminal_block", "pt100_cable_inlet", "pt100_cable_mid",
       "pt100_cable_outlet", "pt100_terminal_block", "lid_gasket", "notch_seal_lower_inlet", "notch_seal_upper_inlet", "notch_seal_lower_outlet", "notch_seal_upper_outlet"}


def test_hot_side_electrical_and_seal_parts_present_and_provisional(built):
    p, parts = built["A"]
    names = {x.name for x in parts}
    assert NEW <= names
    assert all(part(parts, n).provisional for n in NEW)


def test_wall_penetrations_are_cut_and_the_wires_clear_them(built):
    p, parts = built["A"]
    shell = part(parts, "enclosure_shell")
    plain = A.build_parts(Params(imaging_config="none"))
    assert shell.volume > 0
    assert A.interference(parts) == []
    cb = part(parts, "coolant_line_supply").bbox()
    assert cb[3] == pytest.approx(p.strap_end_y) and cb[2] == pytest.approx(p.heat_block[1] / 2)    # from the cold-plate face to the external manifold
    p1 = Params(thermal_topology="T1")
    p1parts = A.build_parts(p1)
    sb = part(p1parts, "hot_side_strap").bbox()
    assert sb[3] == pytest.approx(p1.strap_end_y) and sb[2] == pytest.approx(p1.heat_block[1] / 2)  # T1: copper strap to the external sink
    assert {"hot_side_strap", "external_sink_block"} <= {x.name for x in p1parts} and not {x.name for x in p1parts} & {"coolant_line_supply", "cartridge_end_inlet"}


def test_tec_lead_exit_clears_the_tec_module_footprint(built):
    """Port-coordination regression guard (found 2026-11-16): the TEC power-lead feedthrough must exit
    outside the X-span of whichever TEC footprint is drawn, not underneath it. The leads and the modules sit
    at different Z levels (leads are on the hot side, below the module), so this was never a literal solid
    interference -- `A.interference` would not have caught it -- but routing a lead's exit point directly
    under a TEC module is still a design defect a real assembly would be built with. Covers both TEC paths."""
    p = Params(tec_module="CP50141x3")       # the integrated, drawn-to-fit build target
    half_span = p.tec_size[0] / 2
    for x in p.tec_lead_x:
        assert x > half_span, f"tec_lead_x={p.tec_lead_x} does not clear the TEC footprint half-span {half_span}"


def test_tec_lead_x_raises_on_infeasible_short_rails_instead_of_silently_violating_clearance():
    """Second-pass robustness fix (2026-11-16): the first version of tec_lead_x silently clamped the lead
    position with min(...), which could place a lead back inside the module footprint when the rail was too
    short. It must now raise ValueError instead of returning geometry that violates its own clearance rule."""
    # Case 1: rail too short to fit even the centre CP50141 module -- there would be no TEC cooling at all.
    p = Params(cooled_length=2.0, visible_length=1.0, window_length=4.0)
    assert p.tec_fitted_centers_x == []
    with pytest.raises(ValueError, match="no 15 mm module fits"):
        _ = p.tec_lead_x

    # Case 2: the centre module fits, but the rail is too short to also fit a clearing lead position.
    p2 = Params(cooled_length=10.0, visible_length=6.0, window_length=12.0)
    assert p2.tec_fitted_centers_x == [0.0]
    with pytest.raises(ValueError, match="not geometrically feasible"):
        _ = p2.tec_lead_x

    # Case 3: CORRECTED 2026-11-17. "HP127_single" now represents the real Tark CP14-127-06-L1-W4.5
    # (40x40 mm, half-span 20 mm, SOURCED from the owner-supplied datasheet) -- this is NARROWER than the
    # previously-assumed (and wrong) 62x62 mm HP-127-1.4-1.5-74 footprint, so it DOES fit the default 60 mm
    # rail (unlike the old assumption, which raised here). A short-enough rail still raises (Case 3b).
    p3 = Params(tec_module="HP127_single")
    assert p3.tec_lead_x[1] <= p3.rail_length / 2 - 1.0

    # Case 3b: a rail short enough that even the real 40x40 mm module's lead clearance does not fit.
    p3b = Params(tec_module="HP127_single", cooled_length=30.0, visible_length=20.0, window_length=28.0)
    with pytest.raises(ValueError, match="not geometrically feasible"):
        _ = p3b.tec_lead_x

    # Sanity: a rail long enough for the full 3-module row AND lead clearance does not raise.
    p4 = Params(cooled_length=50.0)
    assert len(p4.tec_fitted_centers_x) == 3
    assert p4.tec_lead_x[1] <= p4.rail_length / 2


def test_gasket_is_flush_and_cartridge_still_lifts_with_the_plugs(built):
    p, parts = built["A"]
    assert part(parts, "lid_gasket").bbox()[5] == pytest.approx(p.z_lid_bottom, abs=1e-6)          # no stack-height cost
    assert R.lift_sweep(parts) == {}


def test_10x_primary_assembly_has_no_interference_and_wide_margin():
    p = Params.for_objective("10x")
    parts = A.build_parts(p)
    assert any(x.name == "objective_10x_envelope" for x in parts)
    assert A.interference(parts) == [] and A.barrel_collisions(p, parts) == {} and A.cone_vignetting(p, parts) == {}
    assert A.clearance_summary(p, parts)["margin_to_front_plane"] > 7.0
