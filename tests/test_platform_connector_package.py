"""SI-001 platform + connector print package: complete, hash-traceable, watertight, interfaces unchanged."""
from __future__ import annotations

import hashlib
import json
import pathlib

OUT = pathlib.Path(__file__).resolve().parents[1] / "outputs" / "platform_connector_package"


def _m():
    return json.loads((OUT / "package_manifest.json").read_text(encoding="utf-8"))


def test_package_files_present_and_hashes_match():
    m = _m()
    assert m["release_state"] == "PLANNING_ONLY"
    for name, rec in m["parts"].items():
        assert hashlib.sha256((OUT / name).read_bytes()).hexdigest().upper() == rec["sha256"]
    for name in ("platform_v5_si001_PRINT.stl", "coupon_A_insert_rail.stl", "coupon_B_outlet_end.stl",
                 "coupon_C_inlet_end.stl", "ConnectorSleveForThickerCapillary.stl", "ConnectorSleveForThickerCapillaryREDUCED.stl"):
        assert name in m["parts"]
    assert (OUT / "platform_insert_reinforcement_modifier.stl").exists()
    assert (OUT / "PRINT_AND_FIT_GUIDE.md").exists() and (OUT / "platform_drawing.png").exists()


def test_sleeves_copied_unchanged():
    m = _m()
    assert m["parts"]["ConnectorSleveForThickerCapillaryREDUCED.stl"]["sha256"].startswith("CE6CBBC3")
    assert m["parts"]["ConnectorSleveForThickerCapillary.stl"]["sha256"].startswith("7B57FD82")


def test_printed_meshes_watertight_and_fit():
    for name, rec in _m()["parts"].items():
        if name.startswith(("platform", "coupon")):
            assert rec["watertight_manifold"] and rec["fits_placeholder_volume"], name


def test_platform_envelope_unchanged_from_v5():
    assert _m()["parts"]["platform_v5_si001_PRINT.stl"]["bbox_mm"] == [102.0, 135.0, 19.0]


def test_tested_connector_interfaces_preserved():
    i = _m()["interfaces_mm"]
    assert i["outlet_sleeve_gap"]["width"] == 12.6 and i["outlet_sleeve_gap"]["floor_z"] == 11.0
    assert i["inlet_sleeve_seat"]["floor_z"] == 11.0
    assert i["sleeve_bore"]["center_z_installed"] == 28.0
    assert i["channel"]["floor_z_pocket"] == 9.0
