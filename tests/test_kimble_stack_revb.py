"""KIMBLE Rev B stack: floating capillary, SI-001 inserts, stop-limited spring clamp, purged lid.

Analyses are re-run from src/mh100/cad/kimble_stack.py; CAD outputs are checked from the committed build.
"""
from __future__ import annotations

import csv
import json
import pathlib

import pytest

from mh100.cad import kimble_stack as K

OUT = pathlib.Path(__file__).resolve().parents[1] / "outputs" / "kimble_stack_revb"


@pytest.fixture(scope="module")
def report():
    return json.loads((OUT / "revb_report.json").read_text(encoding="utf-8"))


def test_safety_classification(report):
    assert report["release_state"] == "PLANNING_ONLY"
    assert report["pressure_classification"].startswith("NONPRESSURIZED")
    assert report["fabrication_approved"] is False
    assert report["methane_pressure_qualified"] is False


def test_capillary_is_supported_only_by_sleeves():
    n = K.nominal_stack()
    assert n["capillary_bottom"] == pytest.approx(26.9)            # tested sleeve bore bottom
    assert n["clear_floor_to_capillary"] > 0.3
    assert n["clear_capillary_top_to_keeper_min"] > 0.2


def test_cad_capillary_touches_nothing_but_sleeves(report):
    assert report["cad_capillary_clashes_mm3"] == {}
    assert report["cad_keeper_bar_overlap_mm3"] == 0.0
    assert report["cad_lid_clashes_mm3"] == {}


@pytest.mark.parametrize("case", ["blind", "shimmed", "tec_swap"])
def test_tolerance_stack_no_glass_contact(case):
    c = K.tolerance_stack(n=4000)["cases"][case]
    assert c["p_floor_contact"] == 0.0 and c["p_keeper_contact"] == 0.0
    assert c["worst_glass_stress_MPa"] == 0.0


def test_tec_swap_does_not_load_glass_without_reshim():
    c = K.tolerance_stack(n=4000)["cases"]["tec_swap"]
    assert c["floor_clearance_mm"]["min"] > 0.0


def test_spring_clamp_is_geometry_limited():
    n = K.nominal_stack()
    assert n["spring_margin_to_solid"] > 2.0
    f = K.tolerance_stack(n=4000)["cases"]["shimmed"]["spring_force_per_screw_N"]
    assert 30.0 < f["min"] <= f["max"] < 40.0


def test_inserts_si001():
    i = K.insert_checks()
    assert i["edge_distance_ok"] and i["flange_under_inserts"]
    assert i["pullout_margin"] > 4
    assert i["pattern_center"] == [K.P.axis_x, K.P.center_y]


def test_thermal_within_controller_limits():
    for t in (-30, -20, 0, 4, 25, 40):
        op = K.tec_operating_point(t)
        assert op["feasible"] and op["within_limits_5p5A_15V"], op
    assert K.min_temperature_at_current(5.5) < -30


def test_window_needs_heater_in_conservative_case():
    assert K.window_temperature(-20) < K.room_dew_point_c()
    assert 0 < K.window_heater_required_w(-30) < 0.25


def test_optical_clearance_reported_honestly():
    o = K.optical_clearance()
    assert o["slot_retains_capillary"]
    assert 0.35 < o["na_limit"] < 0.5
    assert o["objective_wd_required_mm"] > 6.0


def test_purge_reaches_dew_point_margin():
    rows = {r["purge_slpm"]: r for r in K.purge_performance()["table"]}
    assert rows[0.5]["dew_point_C"] < -40


def test_outputs_and_bom(report):
    for name in ("platform_v5_si001_PRINT", "lid_PRINT", "cold_block_revb_CU", "keeper_CU", "clamp_bar_1", "gasket_FOAM"):
        assert (OUT / "step" / f"{name}.step").stat().st_size > 1000
        assert (OUT / "stl" / f"{name}.stl").stat().st_size > 1000
    assert (OUT / "step" / "ASSEMBLY_kimble_stack_revb.step").stat().st_size > 10000
    assert (OUT / "assembly_drawing.png").exists() and (OUT / "assembly_render.png").exists()
    rows = list(csv.DictReader((OUT / "bom.csv").open(encoding="utf-8")))
    parts = " ".join(r["part"] for r in rows)
    for needed in ("TR060-6.5-40-01LS", "MP-2444", "TE Technology", "water-cooling block", "Dew-point", "heat-set insert"):
        assert needed in parts


def test_printed_parts_mesh_checks(report):
    for part in ("platform_v5_si001_PRINT", "lid_PRINT"):
        c = report["printable_checks"][part]
        assert c["watertight_manifold"] and c["wall_ok_0p4_nozzle_x3"] and c["fits_placeholder_volume"]


def test_thermistor_beside_capillary(report):
    s = K.sensor_placement()
    assert s["y_from_sample_centre_mm"] == 0.0 and 0.5 <= s["copper_to_groove_mm"] <= 1.0
    assert s["tip_to_capillary_axis_mm"] <= 2.0
    n = K.nominal_stack()
    assert n["cb_bottom"] + K.P.thermistor_d / 2 < s["z"] < n["cb_top"] - K.P.thermistor_d / 2
    assert report["thermal"]["sensor_placement"] == s
