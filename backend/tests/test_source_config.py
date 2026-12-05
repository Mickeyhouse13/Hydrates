"""Instrument Setup: server-side validation and normalization (pure functions, demo fixtures only)."""
from __future__ import annotations

import pathlib

import pytest

from mh100_app import source_config as sc

FIX = pathlib.Path(__file__).parent / "fixtures"


def _read(name: str) -> str:
    return (FIX / name).read_text(encoding="utf-8")


def ts_draft(**kw) -> sc.SourceDraft:
    csv = dict(filename="demo_rail_csv_ts.csv", content=_read("demo_rail_csv_ts.csv"), time_column="timestamp", time_kind="timestamp",
               timezone="UTC", temperature_column="rail_temp_F", temperature_unit="degF", pressure_column="p_up_psi",
               pressure_unit="psi", pressure_basis="absolute")
    csv.update(kw)
    return sc.SourceDraft(mode="CSV_IMPORT", csv=sc.CsvSpec(**csv))


def test_timestamps_and_unit_conversions_are_exact():
    res = sc.validate_csv(ts_draft())
    assert res.ok, res.issues
    s = res.samples
    assert [x["rail_temperature_c"] for x in s] == pytest.approx([15.0, 10.0, 5.0, 2.0])
    assert [x["upstream_pressure_bar"] for x in s] == pytest.approx([50.0, 50.0, 60.0, 60.0], rel=1e-4)
    assert s[0]["source_timestamp_utc"] == "2026-03-02T10:00:00Z"
    assert [x["elapsed_s"] for x in s] == [0.0, 30.0, 60.0, 90.0]
    assert all(x["pressure_basis"] == "absolute" and x["source_mode"] == "CSV_IMPORT" for x in s)
    assert set(sc.NORMALIZED_FIELDS) <= set(s[0])
    assert s[0]["raw"]["temperature"] == 59.0           # original value preserved next to the normalized one
    assert res.summary["first_source_timestamp_utc"] == "2026-03-02T10:00:00Z"
    assert res.summary["last_source_timestamp_utc"] == "2026-03-02T10:01:30Z"


def test_elapsed_semicolon_kelvin_mpa():
    d = sc.SourceDraft(mode="CSV_IMPORT", csv=sc.CsvSpec(
        filename="x.csv", content=_read("demo_elapsed_k_mpa.csv"), time_column="t_min", time_kind="elapsed", elapsed_unit="min",
        temperature_column="T_K", temperature_unit="K", pressure_column="P_MPa", pressure_unit="MPa", pressure_basis="absolute"))
    res = sc.validate_csv(d)
    assert res.ok, res.issues
    assert [x["elapsed_s"] for x in res.samples] == [0.0, 30.0, 60.0]
    assert res.samples[0]["rail_temperature_c"] == pytest.approx(15.0)
    assert res.samples[2]["upstream_pressure_bar"] == pytest.approx(55.0)
    assert res.samples[0]["source_timestamp_utc"] is None


def test_naive_timestamps_require_a_timezone_and_offsets_are_honoured():
    res = sc.validate_csv(ts_draft(timezone=None))
    assert not res.ok
    assert any(i["code"] == "timezone_required" for i in res.issues)
    plus3 = sc.validate_csv(ts_draft(timezone="+03:00"))
    assert plus3.ok and plus3.samples[0]["source_timestamp_utc"] == "2026-03-02T07:00:00Z"
    assert not sc.validate_csv(ts_draft(timezone="Mars/Olympus")).ok
    aware = _read("demo_rail_csv_ts.csv").replace("T10:00:00", "T10:00:00+02:00", 1)
    r2 = sc.validate_csv(ts_draft(content=aware, timezone="UTC"))
    assert r2.ok and r2.samples[0]["source_timestamp_utc"] == "2026-03-02T08:00:00Z"


def test_missing_mapping_unit_and_unknown_column_are_reported():
    res = sc.validate_csv(ts_draft(temperature_column=None, pressure_unit=None))
    codes = {i["code"] for i in res.issues}
    assert not res.ok and {"mapping_missing", "unit_missing"} <= codes
    assert any(i["code"] == "mapping_unknown_column" for i in sc.validate_csv(ts_draft(pressure_column="nope")).issues)
    assert any(i["code"] == "mapping_duplicate" for i in sc.validate_csv(ts_draft(pressure_column="rail_temp_F")).issues)


def test_row_specific_errors_for_bad_values():
    bad = ("timestamp,rail_temp_F,p_up_psi\n2026-03-02T10:00:00,59.0,725\n2026-03-02T10:00:30,abc,725\n"
           "not-a-time,50,725\n2026-03-02T10:01:30,,725\n2026-03-02T10:02:00,41,nan\n2026-03-02T09:59:00,41,725\n")
    res = sc.validate_csv(ts_draft(content=bad))
    assert not res.ok and res.config is None
    by_row = {i["row"]: i for i in res.issues if i["row"]}
    assert by_row[2]["code"] == "temperature_invalid" and by_row[2]["value"] == "abc" and by_row[2]["line"] == 3
    assert by_row[3]["code"] == "timestamp_invalid"
    assert by_row[4]["code"] == "temperature_invalid" and "empty" in by_row[4]["message"]
    assert by_row[5]["code"] == "pressure_invalid"
    assert by_row[6]["code"] == "time_backwards"
    assert res.summary["n_invalid_rows"] == 5 and res.summary["n_valid"] == 1
    assert res.summary["n_missing_values"] >= 1


def test_infinite_and_short_rows_rejected():
    bad = "t,T,P\n0,inf,5\n1,20\n2,20,5\n"
    d = sc.SourceDraft(mode="CSV_IMPORT", csv=sc.CsvSpec(content=bad, time_column="t", temperature_column="T", pressure_column="P",
                                                         temperature_unit="degC", pressure_unit="bar", pressure_basis="absolute"))
    res = sc.validate_csv(d)
    assert not res.ok
    assert {i["code"] for i in res.issues} >= {"temperature_invalid", "row_short"}


def test_pressure_basis_is_preserved_and_gates_equilibrium():
    unk = sc.validate_csv(ts_draft(pressure_basis="unknown"))
    assert unk.ok and unk.config["pressure_basis"] == "unknown"
    assert unk.config["equilibrium_gate"]["usable"] is False
    assert all(s["pressure_basis"] == "unknown" for s in unk.samples)
    assert any(i["code"] == "pressure_basis_unknown" for i in unk.issues)
    gauge = sc.validate_csv(ts_draft(pressure_basis="gauge"))
    assert gauge.config["equilibrium_gate"]["usable"] is False
    assert gauge.samples[0]["upstream_pressure_bar"] == pytest.approx(50.0, rel=1e-4)    # no atmospheric offset applied
    assert sc.validate_csv(ts_draft(pressure_basis="absolute")).config["equilibrium_gate"]["usable"] is True


def test_calibration_references_are_recorded_and_never_applied():
    d = ts_draft()
    d.calibration = {"rail_temperature": sc.ChannelCalibration(reference="PT100 cert 42", status="corrected")}
    cal = sc.validate_csv(d).config["calibration"]
    assert cal["rail_temperature"] == {"reference": "PT100 cert 42", "status": "corrected", "correction_applied_by_app": False}
    assert cal["upstream_pressure"]["status"] == "unknown" and cal["upstream_pressure"]["correction_applied_by_app"] is False
    assert sc.validate_csv(d).samples[0]["rail_temperature_c"] == pytest.approx(15.0)


def test_inspect_suggests_mapping_and_samples():
    info = sc.inspect_csv("a.csv", _read("demo_rail_csv_ts.csv"))
    assert info["ok"] and info["headers"] == ["timestamp", "rail_temp_F", "p_up_psi", "note"] and info["n_rows"] == 4
    assert info["suggested"] == {"time_column": "timestamp", "temperature_column": "rail_temp_F", "pressure_column": "p_up_psi"}
    assert len(info["sample_rows"]) == 4
    assert not sc.inspect_csv("e.csv", "")["ok"]


def test_bom_and_blank_lines_and_size_limit():
    content = "﻿ts,T,P\n\n0,20,5\n\n1,21,5\n"
    d = sc.SourceDraft(mode="CSV_IMPORT", csv=sc.CsvSpec(content=content, time_column="ts", temperature_column="T", pressure_column="P",
                                                         temperature_unit="degC", pressure_unit="bar", pressure_basis="absolute"))
    assert sc.validate_csv(d).ok
    huge = "t,T,P\n" + "0,1,1\n" * (sc.MAX_CSV_BYTES // 6 + 10)
    assert not sc.validate_csv(sc.SourceDraft(mode="CSV_IMPORT", csv=sc.CsvSpec(content=huge, time_column="t", temperature_column="T",
                                              pressure_column="P", temperature_unit="degC", pressure_unit="bar"))).ok
