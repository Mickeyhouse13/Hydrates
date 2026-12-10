"""Per-channel coverage of a saved run: valid readings, first/last valid reading and every gap with its times."""
from __future__ import annotations

import pathlib
import sys

ROOT = pathlib.Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from mh100_app.portal_api import _coverage, _lab_channels_csv

START = "2026-12-09T10:00:00+00:00"


def lab(samples, end="2026-12-09T10:00:20+00:00"):
    return {"available": True, "run_id": "r1", "source_mode": "LAB_CONTROLLER", "window": {"from_utc": START, "to_utc": end},
            "channel_units": {"te_control_temp_c": "°C", "bronkhorst_water_mass_flow": "g/h"}, "samples": samples}


def s(t, temp="ok", flow="ok", tv=7.0, fv=-0.064):
    return {"t_run_s": t, "sampled_utc": f"t{t}", "channels": {
        "te_control_temp_c": {"value": tv, "quality": temp, "collected_utc": f"c{t}", "source": "controller-feed:temperature.csv"},
        "bronkhorst_water_mass_flow": {"value": fv, "quality": flow, "collected_utc": f"c{t}", "source": "controller-feed:flow.csv"}}}


def test_stale_readings_and_missing_samples_are_gaps_with_run_and_utc_times():
    rows = [s(0), s(1), s(2, temp="stale"), s(3, temp="stale"), s(4), s(5), s(15), s(16), s(17), s(18), s(19), s(20)]
    cov = _coverage(lab(rows))
    ch = {c["channel"]: c for c in cov["channels"]}
    temp, flow = ch["te_control_temp_c"], ch["bronkhorst_water_mass_flow"]
    assert (temp["n_samples"], temp["n_valid"], temp["n_stale"]) == (12, 10, 2)
    assert [(g["from_s"], g["to_s"], g["reason"]) for g in temp["gaps"]] == [(1, 4, "stale"), (5, 15, "no sample")]
    assert temp["gaps"][0]["from_utc"] == "2026-12-09T10:00:01.000+00:00"
    assert [(g["from_s"], g["to_s"]) for g in flow["gaps"]] == [(5, 15)]
    assert [(g["from_s"], g["to_s"]) for g in cov["frame_gaps"]] == [(5, 15)]
    assert temp["first_valid"]["t_run_s"] == 0 and temp["last_valid"] == {"t_run_s": 20, "collected_utc": "c20", "value": 7.0}
    assert flow["last_valid"]["value"] == -0.064 and flow["unit"] == "g/h"


def test_a_genuine_zero_is_valid_and_a_channel_never_valid_is_one_gap():
    rows = [s(t, flow="missing", fv=None, tv=0.0) for t in range(0, 21)]
    ch = {c["channel"]: c for c in _coverage(lab(rows))["channels"]}
    assert ch["te_control_temp_c"]["n_valid"] == 21 and ch["te_control_temp_c"]["gaps"] == []
    flow = ch["bronkhorst_water_mass_flow"]
    assert flow["n_valid"] == 0 and flow["n_missing"] == 21 and flow["last_valid"] is None
    assert [(g["from_s"], g["to_s"], g["reason"]) for g in flow["gaps"]] == [(0, 20, "no valid reading in the run")]


def test_invalid_readings_at_the_start_and_end_are_gaps():
    rows = [s(0, temp="stale"), s(1), s(2), s(3, temp="stale")]
    temp = {c["channel"]: c for c in _coverage(lab(rows, end="2026-12-09T10:00:03+00:00"))["channels"]}["te_control_temp_c"]
    assert [(g["from_s"], g["to_s"], g["reason"]) for g in temp["gaps"]] == [(0, 1, "stale"), (2, 3, "stale")]


def test_unavailable_record_says_why():
    cov = _coverage({"available": False, "reason": "This run recorded no samples", "run_id": "r1", "source_mode": "LAB_CONTROLLER"})
    assert cov == {"run_id": "r1", "source_mode": "LAB_CONTROLLER", "window": None, "available": False,
                   "reason": "This run recorded no samples", "channels": [], "frame_gaps": []}


def test_lab_channels_csv_keeps_every_reading_with_unit_and_times():
    text = _lab_channels_csv(lab([s(0), s(1, flow="stale")])).decode("utf-8").splitlines()
    assert text[0] == "t_run_s,sampled_utc,channel,unit,value,quality,collected_utc,source"
    assert "1,t1,bronkhorst_water_mass_flow,g/h,-0.064,stale,c1,controller-feed:flow.csv" in text
    assert len(text) == 5