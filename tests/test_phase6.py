import math
import pathlib

import pytest

from mh100.calculations import (cartridge_paths as cp, illumination as il, isolation_supports as iso, moisture_balance as mb, tec_model as tm,
                                seal_leak as sl)
from mh100.cad.parameters import Params

ROOT = pathlib.Path(__file__).resolve().parents[1]
P10 = Params.for_objective("10x")


# ---------- TEC model ----------
def test_verified_candidates_reproduce_their_rated_qmax_within_a_few_percent():
    for m in tm.CANDIDATES[:2]:
        assert "UNVERIFIED" not in m.status
        assert abs(m.rating_check()[1]) < 0.08
    assert all(m.status == "UNVERIFIED" for m in tm.CANDIDATES[2:])


def test_operating_point_energy_balance_and_infeasible_case():
    m = tm.CANDIDATES[0]
    r = tm.operating_point(m, 2, 0.84, 275.15, 293.15)
    assert r["feasible"] and r["Qh_W"] == pytest.approx(0.84 + r["P_el_W"], rel=1e-6)
    assert 0.0 < r["I_over_Imax"] < 0.3 and r["capacity_ratio"] > 20
    assert not tm.operating_point(m, 1, 80.0, 275.15, 293.15)["feasible"]               # 80 W is far beyond a 30 x 30 module at this dT


def test_module_size_has_an_optimum_below_the_30mm_part():
    pel = {}
    for f in (1.0, 0.5, 0.25, 0.125, 0.0625):
        r = tm.operating_point(tm.area_scaled(tm.CANDIDATES[0], f), 1, 0.84, 275.15, 293.15)
        pel[f] = r["P_el_W"] if r["feasible"] else float("inf")
    assert min(pel, key=pel.get) in (0.25, 0.125) and pel[0.25] < 0.5 * pel[1.0]       # the oversized module wastes power fighting its own back-conduction
    assert tm.area_scaled(tm.CANDIDATES[0], 0.25).status.startswith("HYPOTHETICAL")


# ---------- T1 vs T2 ----------
def test_carrier_paths_and_the_stainless_penalty():
    c = cp.carrier_paths(P10)
    assert c["adjusters_W"] < 0.015 and 0.05 < c["TOTAL_W"] < 0.15
    assert cp.stainless_adjuster_penalty(P10) > 40 * c["adjusters_W"]                    # why the adjuster screws are PEEK


def test_t2_costs_cold_load_and_focus_but_wins_setup_repeatability():
    f1, f2 = cp.focus_drop_um(P10, "T1", dT_hot_above_base=2.0), cp.focus_drop_um(P10, "T2")
    assert 1.0 < f1 < 3.5 and 5.0 < f2 < 9.0
    assert f2 / iso.depth_of_focus_um(532, 0.25) < 1.0 < f2 / iso.depth_of_focus_um(532, 0.65)    # inside the 10x DOF, many DOF at 50x
    assert cp.chain_rss_um(cp.T2_CHAIN_UM) < 0.2 * cp.chain_rss_um(cp.T1_CHAIN_UM)
    assert cp.end_loads(P10, include_carriers=True) > 100 * cp.end_loads(P10, include_carriers=False)
    assert cp.rail_end_rise_k(0.04, 419) > cp.rail_end_rise_k(0.02, 419)


def test_comparison_table_is_produced_and_not_a_foregone_conclusion(tmp_path):
    pytest.importorskip("cadquery")
    from mh100.validation import phase6_report as r6
    rows = {r["criterion"]: r for r in r6.comparison()}
    load = rows["cold-side load at rail 5 C [W]"]
    assert load["T2"] > load["T1"] and 0.3 < load["T1"] < 0.5                            # T2 is NOT better on cooling load
    assert rows["rail height set-up repeatability, RSS [um]"]["T2"] < rows["rail height set-up repeatability, RSS [um]"]["T1"]
    assert rows["capillary drop on cooling 17 K [um]"]["T2"] > rows["capillary drop on cooling 17 K [um]"]["T1"]


# ---------- transmitted illumination ----------
def test_aperture_geometry_and_options():
    assert il.aperture_width_mm(4.0, 0.25) == pytest.approx(2 * 4.0 * math.tan(math.asin(0.25)))
    assert il.max_na_through(il.aperture_width_mm(7.0, 0.25), 7.0) == pytest.approx(0.25)
    rows, need = il.options(P10)
    by = {r["option"][:2]: r for r in rows}
    assert by["O0"]["optical_access"].startswith("none") and by["O3"]["optical_access"].startswith("none")
    assert by["O1"]["fluid_offset_K"] > 1.8 * by["O0"]["fluid_offset_K"]                 # edge contact doubles the dry-contact offset
    assert by["O2"]["fluid_offset_K"] == pytest.approx(by["O0"]["fluid_offset_K"], rel=0.01)
    assert need["base"] > need["hot_side_plate"] > need["tec"] > need["rail"] > 0
    assert il.aperture_width_mm(26.5, 0.65) > 40.0                                        # a 50x-matched condenser cannot be accommodated by the stack


# ---------- moisture balance ----------
def test_peclet_relations_and_limits():
    h, dp = 100e-6, 2.625
    assert mb.pe_gap(h, dp) == pytest.approx(5.0, rel=0.01)
    assert mb.dp_for_pe(h, 5.0) == pytest.approx(dp, rel=0.01)
    c_o, c_p = mb.vapour_conc_kg_m3(295.15, 0.5), mb.conc_from_ppmv(5.0)
    big = mb.Path("p", 1e-5, 2e-3, q_out_m3_s=1e-3)
    assert mb.enclosure_concentration([big], 1e-3, c_p, c_o) == pytest.approx(c_p, rel=1e-3)           # strong outflow: enclosure follows the purge gas
    diff = mb.Path("d", 1e-5, 2e-3, q_out_m3_s=0.0)
    assert c_p < mb.enclosure_concentration([diff], 3e-6, c_p, c_o) < c_o


def test_gap_limit_is_derived_not_fixed_and_depends_on_the_airflow_layout():
    per = sl.perimeter_m(P10)
    g_over, g_diff = mb.max_gap_um(-20, 0.2, per), mb.max_gap_um(-20, 0.2, per, mode="diffusion_only")
    assert g_over > 3 * g_diff > 0                                                       # outflow through the gap relaxes the limit several-fold
    assert mb.max_gap_um(-20, 0.2, per, mode="diffusion_only", rh_amb=0.8) < g_diff < mb.max_gap_um(-20, 0.2, per, mode="diffusion_only", rh_amb=0.3)
    assert mb.max_gap_um(-40, 0.2, per, mode="diffusion_only") < g_diff
    assert mb.max_gap_um(-20, 0.2, per, purge_ppmv=1000) is None                          # purge gas too wet to reach -20 C
    a, b = mb.lid_state(100e-6, 0.2, per), mb.lid_state(100e-6, 0.2, per, other_open_area_m2=31e-6)
    assert a["dew_point_C"] < -50 and b["dew_point_C"] > a["dew_point_C"] + 30           # a large unplugged opening steals the outflow


def test_purge_down_time_scales_with_volume_over_flow():
    c0, c1 = mb.vapour_conc_kg_m3(295.15, 0.5), mb.conc_at_dew_point(-20.0)
    t = mb.purge_down_time_s(142e-6, 0.2, c0, c1)
    assert 60 < t < 200 and mb.purge_down_time_s(142e-6, 0.4, c0, c1) == pytest.approx(t / 2, rel=1e-6)
    assert mb.purge_down_time_s(142e-6, 0.2, c1, c0) == 0.0


# ---------- CAD: T2 cartridge, kinematic seats, modular lid ----------
@pytest.fixture(scope="module")
def t2():
    pytest.importorskip("cadquery")
    from mh100.cad import assembly as A
    return P10, A.build_parts(P10)


def test_t2_parts_present_and_t1_parts_absent(t2):
    p, parts = t2
    n = {x.name for x in parts}
    assert {"cartridge_end_inlet", "cartridge_end_outlet", "cartridge_adjuster_1", "cartridge_adjuster_2", "cartridge_adjuster_3", "liquid_cold_plate",
            "coolant_line_supply", "coolant_line_return", "external_coolant_manifold", "lid_port_insert_10x", "cold_plate_spring_1", "cold_plate_spring_4"} <= n
    assert not any(s.startswith(("isolation_spacer", "isolation_fastener", "hot_side_strap", "external_sink", "heat_rejection_block", "lid_port_insert_50x")) for s in n)
    assert all(x.provisional for x in parts if x.name.startswith(("cartridge_", "lid_port_insert", "coolant_", "liquid_cold_plate", "cold_plate_spring")))


def test_kinematic_set_is_cone_vee_flat_with_tangent_seats():
    adj = P10.cart_adjusters
    assert [a[2] for a in adj] == ["cone", "vee", "flat"]
    r, d = P10.cart_ball_r, P10.cart_seat_depth
    assert adj[0][3] == pytest.approx(P10.z_base_top - d + math.sqrt(2) * r + 0.02) and adj[1][3] == pytest.approx(adj[0][3])
    assert adj[2][3] == pytest.approx(P10.z_base_top + r + 0.02) and adj[2][3] > adj[0][3]
    assert adj[0][0] < 0 < adj[1][0] and adj[1][0] == adj[2][0] and adj[1][1] == -adj[2][1]


def test_seats_are_cut_from_the_base_and_nothing_collides(t2):
    from mh100.cad import assembly as A, cartridge as C, replacement as R
    from mh100.cad.common import overlap_volume
    p, parts = t2
    base = next(x for x in parts if x.name == "base")
    cuts = C.seat_cuts(p)
    assert len(cuts) == 2
    slab = Params().base[0] * Params().base[1] * Params().base[2]
    assert all(overlap_volume(c, base.wp) < 1e-6 for c in cuts)                           # seats are void in the base
    assert A.interference(parts) == []
    assert R.lift_sweep(parts) == {}                                                      # rail, carriers, adjusters, sensors and capillary lift clear
    assert base.volume < slab


def test_both_objectives_build_clean_and_the_lid_insert_follows_the_objective():
    pytest.importorskip("cadquery")
    from mh100.cad import assembly as A
    for obj, name in (("10x", "lid_port_insert_10x"), ("50x", "lid_port_insert_50x")):
        p = Params.for_objective(obj)
        parts = A.build_parts(p)
        assert name in {x.name for x in parts}
        assert A.interference(parts) == [] and A.barrel_collisions(p, parts) == {} and A.cone_vignetting(p, parts) == {}
    p10, p50 = Params.for_objective("10x"), Params.for_objective("50x")
    assert A.clearance_summary(p10, A.build_parts(p10))["margin_to_front_plane"] > 7.0
    assert p50.z_front_lens < 5.0                                                         # the 50x stack stays provisional


def test_topology_validation_and_t1_still_builds():
    pytest.importorskip("cadquery")
    with pytest.raises(ValueError):
        Params(thermal_topology="T3")
    from mh100.cad import assembly as A
    parts = A.build_parts(Params(thermal_topology="T1"))
    assert A.interference(parts) == [] and any(x.name == "hot_side_strap" for x in parts)


# ---------- documentation consistency ----------
def test_superseded_results_are_preserved_and_flagged():
    d = ROOT / "docs"
    for f in ("thermal_phase4c.md", "thermal_phase4d.md"):
        t = (d / f).read_text(encoding="utf-8")
        assert "CORRECTION (2026-11-10)" in t and "SUPERSEDED" in t
    assert "0.716" in (d / "thermal_phase4c.md").read_text(encoding="utf-8")            # the original table was kept, not deleted
    er = (d / "engineering_review.md").read_text(encoding="utf-8")
    for n in ("25.", "26.", "27.", "33."):
        line = next(l for l in er.splitlines() if l.startswith(n))
        assert "SUPERSEDED" in line


def test_unresolved_dependencies_register_lists_the_tracked_items():
    t = (ROOT / "docs" / "unresolved_dependencies.md").read_text(encoding="utf-8").lower()
    for key in ("molex", "camera", "relay", "synchron", "labspec", "python", "mplann", "equilibrium", "tec", "curves"):
        assert key in t
