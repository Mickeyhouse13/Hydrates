"""KIMBLE Assembly V2: review changes for the LCPLN50XIR objective, keeper retention, thermal calibration.

Analyses are re-run from src/mh100/cad/kimble_stack_v2.py; drawings/CAD/report checked from the committed build.
"""
from __future__ import annotations

import json
import pathlib

import pytest

from mh100.cad import kimble_stack as K
from mh100.cad import kimble_stack_v2 as V

OUT = pathlib.Path(__file__).resolve().parents[1] / "outputs" / "kimble_stack_v2"


@pytest.fixture(scope="module")
def report():
    return json.loads((OUT / "v2_report.json").read_text(encoding="utf-8"))


def test_gates_stay_closed(report):
    for g in (V.gates(), report):
        assert g["release_state"] == "PLANNING_ONLY"
        assert g["pressure_classification"].startswith("NONPRESSURIZED")
        assert g["fabrication_approved"] is False
        assert g["methane_pressure_qualified"] is False
        assert g["pressure_items"].startswith("BLOCKED")


def test_revb_defaults_unchanged():
    assert K.P.slot_w == 1.4 and K.P.slot_l == 12.0 and K.P.ledge_gap == 1.5
    assert K.P.shim_fitted and K.P.metal == "copper" and not K.P.keeper_split and K.nominal_stack()["shim"] == 0.4
    assert K.nominal_stack()["ledge_bottom"] == pytest.approx(K.nominal_stack()["keeper_top"] + 1.5)
    assert K.INPUTS["kimble_od"][0] == (1.9, 2.2) and K.INPUTS["sleeve_bore_d"][0] == 2.2


def test_corrected_kimble_inputs():
    assert [(c["od"], c["id"]) for c in V.KIMBLE["corners"]] == [(1.9, 1.5), (2.2, 1.8)]
    assert "unverified" in V.KIMBLE["evidence"].lower()


def test_residence_times_corrected():
    t = {(r["region_mm"], r["id_mm"]): r["tau_s"] for r in V.residence_times(10.0)}
    assert t[(40.0, 1.5)] == pytest.approx(424, abs=1) and t[(40.0, 1.8)] == pytest.approx(611, abs=1)
    assert t[(12.0, 1.5)] == pytest.approx(127, abs=1) and t[(12.0, 1.8)] == pytest.approx(183, abs=1)


def test_objectives_as_specified():
    o = V.OBJECTIVES["LCPLN50XIR"]
    assert (o["mag"], o["na"], o["ofn"], o["wd_design_mm"]) == (50, 0.65, 22.0, 3.76)
    assert o["wd_range_mm"] == (3.76, 4.50) and o["cover_correction_mm"] == (0.0, 1.2)
    assert o["barrel_d_mm"] is None                       # not assumed
    assert o["raman_532nm"].startswith("UNVERIFIED")
    m = V.OBJECTIVES["MPLN10X"]
    assert (m["na"], m["wd_design_mm"]) == (0.25, 10.6) and m["role"].startswith("SECONDARY")


def test_revb_fails_50x_and_v2_passes():
    s = V.optical_summary()
    assert not s["revb_primary_pass"] and s["revb_primary_na"] < 0.45 and s["revb_primary_min_free_mm"] < 0
    assert s["v2_primary_all_pass"]
    assert s["v2_primary_min_na"] >= 0.65
    assert s["v2_primary_min_free_mm"] >= V.TIP_CLEARANCE
    assert s["nose_requirement"]["status"].startswith("MEASURE")


def test_glass_path_within_collar_range():
    for r in V.optical_matrix(V.V2, V.V2_EXTRA["groove_lip_chamfer_mm"]):
        if r["objective"] == "LCPLN50XIR":
            assert r["collar_range_ok"] and r["glass_in_path_mm"] <= 1.2 + 1e-9


def test_keeper_is_travel_stop_not_clamp():
    k = V.keeper_retention()
    assert all(r["lift_to_solid_keeper_mm"] >= 0.4 for r in k["per_corner"])
    assert k["build_case"] == "pocket_matched"
    assert k["p_keeper_contact_build"] == 0.0 and k["tolerance_stack_top_clearance_build_min_mm"] > 0.2
    assert k["p_floor_contact_build"] == 0.0 and k["tolerance_stack_floor_clearance_build_min_mm"] > 0.2
    assert k["allowable_forced_displacement_um"] < 10           # contact must be avoided, not designed for
    assert V.V2.keeper_split and V.V2.keeper_l > V.V2.slot_l    # pads either side of the open observation zone


def test_no_shim_pocket_sized_to_heat_sink():
    n2, nb = K.nominal_stack(V.V2), K.nominal_stack(K.P)
    assert not V.V2.shim_fitted and n2["shim"] == 0.0 and V.V2.pocket_depth == pytest.approx(1.6)
    for key in ("block_bottom", "groove_floor", "cb_top"):          # same heights as the shimmed Rev B stack
        assert n2[key] == pytest.approx(nb[key])


def test_aluminium_block():
    assert V.V2.metal == "aluminium" and V.MAT["grade"] == "6061-T6"
    th = V.thermal_gradient(2.0)
    assert th["block_internal_dT_K"] < 0.01
    assert V.equilibration()["block_thermal_mass_J_K"] < 20


def test_lateral_alignment_needs_jig():
    lat = V.lateral_stack(n=6000)
    assert lat["free_block"]["p_side_contact"] > 0.0
    assert lat["dummy_rod_jig"]["p_side_contact"] == 0.0 and lat["dummy_rod_jig"]["min_side_clearance_mm"] > 0.0


def test_thermal_offset_and_calibration():
    th = V.thermal_gradient(2.0)
    ok = [r for r in th["rows"] if r["interface"] == "grease_ok_k0.7"]
    void = [r for r in th["rows"] if r["interface"] == "void_air"]
    assert all(r["dT_fluid_minus_block_K"] < 0.3 for r in ok)
    assert all(r["dT_fluid_minus_block_K"] > 0.5 for r in void)          # why calibration is required
    assert th["window"]["heater_W_for_dew_plus_3C"] > 0                   # lowered window needs a heater
    assert len(V.CALIBRATION) >= 6 and any("ice" in s for s in V.CALIBRATION)


def test_equilibration_before_observation_zone():
    for r in V.equilibration()["rows"]:
        assert r["length_to_99pct_mm"] < r["block_edge_to_obs_zone_mm"]
        assert r["time_to_99pct_s"] < r["transit_to_obs_zone_s"]


def test_crystal_displacement_50x():
    rows = {(r["objective"], r["id"]): r for r in V.crystal_displacement()}
    r = rows[("LCPLN50XIR", 1.5)]
    assert r["fov_mm"] == pytest.approx(0.44)
    assert r["fov_transit_centre_s"] < 5
    assert r["max_q_uL_min_to_hold_free_crystal_30s"] < 1.0


def test_second_sensor_geometry():
    s = V.second_sensor()
    assert s["entry"] == "-X face" and s["tip_to_capillary_axis_mm"] == pytest.approx(1.9)
    assert s["bore_depth"] == pytest.approx(s["sensor_1"]["bore_depth"])
    assert s["clear_to_keeper_taps_mm"] > 5


def test_clamp_matched_springs():
    c = V.clamp_check()
    assert c["margin_to_solid_mm"] > 2 and c["max_min_ratio_unmatched"] > 1.2
    assert "Marlow" in c["open_item"]


def test_build_outputs(report):
    for f in ("v2_1_cross_section.png", "v2_2_heat_transfer.png", "v2_3_optical_clearance.png"):
        assert (OUT / "drawings" / f).stat().st_size > 50_000
    for part in ("keeper_v2", "cold_block_v2", "window_carrier_v2", "platform_v2"):
        assert (OUT / "step" / f"{part}.step").exists() and (OUT / "stl" / f"{part}.stl").exists()
        assert report["cad"][part]["valid"] is True
    kb = report["cad"]["keeper_v2"]["bbox"]
    assert kb[3] - kb[2] == pytest.approx(V.V2.keeper_l, abs=0.01)   # two pads spanning the full keeper length
    assert report["v2_changes"]["shim_fitted"] is False and report["v2_changes"]["metal"] == "aluminium"
    md = (OUT / "ENGINEERING_REPORT_V2.md").read_text(encoding="utf-8")
    assert "fabrication_approved = **false**" in md and "3.76" in md and "UNVERIFIED" in md


def test_report_matches_analysis(report):
    assert report["residence_times"] == V.residence_times()
    assert report["optical"]["v2_primary_min_free_mm"] == V.optical_summary()["v2_primary_min_free_mm"]
