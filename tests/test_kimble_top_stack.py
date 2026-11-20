"""KIMBLE cold cap: geometry follows the tested sleeves/platform; report stays fail-closed."""
from __future__ import annotations

import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "kimble_top_stack"


def _r():
    return json.loads((OUT / "kimble_top_stack_report.json").read_text(encoding="utf-8"))


def test_outputs_exist_and_planning_only():
    assert (OUT / "kimble_cold_cap.step").stat().st_size > 1000
    assert (OUT / "kimble_cold_cap.stl").stat().st_size > 1000
    assert _r()["release_state"] == "PLANNING_ONLY"


def test_capillary_height_set_by_tested_sleeve_bore():
    for h in _r()["stack_heights_mm"].values():
        assert h["capillary_center_z"] == 28.0


def test_lapped_tec_selected_because_standard_tec_overstresses_glass():
    r = _r()
    stress = r["glass_bend_stress_MPa_if_tec_lifts_capillary"]
    assert stress["-01/-01S"]["ref"] > 10 * r["glass_allowable_MPa_ASM"] / 2
    assert stress["-01L/-01LS (lapped)"]["ref"] == 0.0
    assert r["selected_tec"].endswith("-01LS") or r["selected_tec"].endswith("-01L/-01LS")


def test_cap_groove_and_view_slot():
    cap = _r()["cold_cap"]
    assert cap["groove_w_mm"] > 2.2
    assert cap["view_slot_retains_capillary"] and cap["view_slot_vs_id_min"]
    # cap bottom sits on the lapped TEC top
    assert abs(cap["bbox_mm"][2] - 26.91) < 1e-3


def test_controller_covers_marlow_and_pressure_limited():
    r = _r()
    assert r["controller_requirements"]["min_current_A"] >= r["marlow_tr060_6_5_40"]["datasheet"]["Imax_A"]
    assert r["controller_requirements"]["recommended_limits"]["current_A"] < 6.5
    assert "NONPRESSURIZED" in r["pressure"]
