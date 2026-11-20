"""Standalone platform part: V5 body carried over unchanged, accessories kept separate."""
from __future__ import annotations

import importlib.util
import json
import pathlib

import numpy as np

ROOT = pathlib.Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs" / "interface_reconciliation" / "standalone_platform"
_spec = importlib.util.spec_from_file_location("bsp", ROOT / "scripts" / "build_standalone_platform.py")
bsp = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bsp)


def _report():
    return json.loads((OUT / "standalone_platform_features.json").read_text(encoding="utf-8"))


def test_platform_is_single_unmodified_shell():
    body = bsp.load_stl(OUT / "platform_standalone_from_v5.stl")
    assert len(np.unique(bsp.connected_face_components(body))) == 1
    report = _report()
    assert report["release_state"] == "PLANNING_ONLY"
    assert report["source"]["sha256"] == bsp.V5_SHA256
    assert report["platform_body"]["geometry_modified"] is False
    assert report["platform_body"]["triangles"] == len(body)


def test_detached_v5_shell_is_not_platform_material():
    report = _report()
    assert len(report["detached_shells_removed_from_platform"]) == 1
    assert (OUT / "v5_detached_shell_1_at_inlet_sleeve_position.stl").exists()
    # Platform envelope stops at 15.5 mm; the detached 12x8x8 shell reached 19 mm.
    assert report["platform_body"]["envelope_max_mm"][2] == 15.5


def test_receivers_preserved_and_fit_checks():
    report = _report()
    rx = report["decoded_receivers_mm"]
    assert abs(rx["heat_sink_channel"]["width"] - 40.5) < 0.01
    assert abs(rx["connector_sleeve_gap"]["width"] - 12.6) < 0.01
    fit = report["fit_checks_mm"]
    assert fit["water_block_width_clearance_total"] > 0
    assert fit["water_block_length_fits_channel"] is True
    assert fit["sleeve_reduced_width_clearance_total"] > 0
    assert "physically fit-tested" in fit["basis"]  # owner test controls over mesh numbers
    assert fit["photo_estimate_UR"]["nozzle_center_spacing"] >= fit["min_nozzle_center_spacing_to_straddle_full_sleeve"]


def test_reference_parts_are_separate_files():
    for name in ("ref_water_block_40x80x12_ENVELOPE.stl", "ref_marlow_tr060_6_5_40_ENVELOPE.stl",
                 "ref_outlet_sleeve_reduced_insertion_body_ENVELOPE.stl", "ref_inlet_sleeve_reduced_insertion_body_ENVELOPE.stl"):
        tris = bsp.load_stl(OUT / name)
        assert len(tris) == 12


def test_top_lit_optics_and_inlet_sleeve_between_nozzles():
    report = _report()
    assert report["platform_body"]["optical_through_opening"] is False
    assert "from above" in report["platform_body"]["optical_access"]
    fit = report["fit_checks_mm"]
    assert fit["inlet_sleeve_backed_by_detached_shell"] is True
    assert 0 <= fit["inlet_sleeve_to_block_face_gap"] < 1.0
    assert abs(fit["sleeve_inner_face_span"] - 80.5) < 0.1
    assert fit["min_nozzle_center_spacing_to_straddle_inlet_sleeve"] == 21.5
    assert fit["photo_estimate_UR"]["nozzle_center_spacing"] >= fit["min_nozzle_center_spacing_to_straddle_inlet_sleeve"]