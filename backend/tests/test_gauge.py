"""Reactor pressure read by eye: what is kept, when it counts as measured, and what it does not claim."""
from __future__ import annotations

import csv
import io
import zipfile
from datetime import datetime, timezone

import pytest

from mh100_app import gauge
from mh100_app import onset as on
from mh100_app import portal_api as pa
from mh100_app import run_control as rc

from .co2_baseline import T0
from .test_analysis_eligibility import by, elig, review
from .test_home_workspace import at_home, open_package
from .test_onset import watch  # noqa: F401
from .test_run_review import _run_with_spectra

DAY = 86000                         # the spectra are acquired during this day, at a local clock time
GOOD = {"id": "PG-1", "location": "on the reactor outlet tee", "unit": "psig", "range_max": 1000, "division": 10, "accuracy": 5,
        "calibration_reference": "cert 2026-114", "reads_reactor": True}


@pytest.fixture()
def clock(monkeypatch):
    now = {"t": T0}
    monkeypatch.setattr(rc, "_now", lambda: datetime.fromtimestamp(now["t"], timezone.utc).isoformat())
    return now


async def by_eye(client, watch, monkeypatch, clock, **over):
    """The CO₂ baseline run without a pressure sensor, and one registered gauge."""
    measured = on._pressure
    rid = await _run_with_spectra(client, watch, monkeypatch)
    monkeypatch.setattr(on, "_pressure", measured)
    recorded = pa._telemetry

    def without_pressure(exp, ctx):                                     # the simulator has a pressure sensor, the lab does not
        t = recorded(exp, ctx)
        return {**t, "samples": [{**s, "upstream_pressure_bar": None} for s in t["samples"]]} if t.get("available") else t
    monkeypatch.setattr(pa, "_telemetry", without_pressure)
    r = await client.post("/api/gauges", json={**GOOD, **over})
    assert r.status_code == 200, r.text
    return rid


async def log(client, rid, value, request_id=None, **kw):
    return await client.post(f"/api/lab-runs/{rid}/gauge-readings", json={"gauge_id": "PG-1", "value": value, "request_id": request_id, **kw})


async def log_through(client, clock, rid, start, stop, every=600, value=370):
    for t in range(int(start), int(stop) + 1, every):
        clock["t"] = t
        assert (await log(client, rid, value, f"r{t}")).status_code == 200


@pytest.mark.asyncio
async def test_readings_through_the_window_count_and_carry_their_uncertainty(client, watch, monkeypatch, clock):
    rid = await by_eye(client, watch, monkeypatch, clock)
    e = await elig(client, rid)
    assert "PRESSURE_NOT_VERIFIED" in by(e)["measured_subcooling"]["codes"]
    await log_through(client, clock, rid, T0, T0 + DAY)
    await review(client, rid, "onset_confirmed")
    e = await elig(client, rid)
    m = by(e)["measured_subcooling"]
    assert m["status"] == "eligible" and by(e)["induction_statistics"]["status"] == "eligible", m["reasons"]
    assert m["pressure"]["basis"] == "gauge" and "read by eye from gauge PG-1" in m["pressure"]["source"]
    assert m["pressure"]["bar_abs"] == pytest.approx(370 * 0.0689475729 + 1.01325, abs=1e-3)
    u = m["pressure"]["uncertainty"]                                   # 5 psi accuracy, 5 psi half division, 0.03 bar assumed atmosphere
    assert u["pressure_bar"] == pytest.approx(0.488, abs=0.002) and u["subcooling_k"] == pytest.approx(0.15, abs=0.02)
    assert m["coverage"]["pressure"]["gap_limit_s"] == 900
    s = (await client.get(f"/api/run-review/runs/{rid}")).json()["series"]["pressure"]
    assert s["kind"] == "readings" and "read by eye" in s["label"] and s["reference_only"] == []


@pytest.mark.asyncio
async def test_a_gap_is_not_filled_in(client, watch, monkeypatch, clock):
    rid = await by_eye(client, watch, monkeypatch, clock)
    await log_through(client, clock, rid, T0, T0 + 3600)
    await log_through(client, clock, rid, T0 + 7200, T0 + DAY)
    await review(client, rid, "onset_confirmed")
    m = by(await elig(client, rid))["measured_subcooling"]
    assert m["codes"] == ["PRESSURE_GAP_IN_WINDOW"] and "no gauge reading for 60 min" in m["reasons"][0]["text"]


@pytest.mark.asyncio
@pytest.mark.parametrize("missing, says", [({"reads_reactor": False}, "read the reactor itself"), ({"accuracy": None}, "no accuracy"),
                                           ({"calibration_reference": ""}, "no calibration")])
async def test_an_unqualified_gauge_is_for_reference_only(client, watch, monkeypatch, clock, missing, says):
    rid = await by_eye(client, watch, monkeypatch, clock, **missing)
    await log_through(client, clock, rid, T0, T0 + DAY)
    await review(client, rid, "onset_confirmed")
    m = by(await elig(client, rid))["measured_subcooling"]
    assert m["codes"] == ["PRESSURE_NOT_VERIFIED"] and "reference only" in m["reasons"][0]["text"] and says in m["reasons"][0]["text"]
    # describing the gauge better later does not change what the readings were logged with
    assert (await client.put("/api/gauges/PG-1", json=GOOD)).status_code == 200
    assert not by(await elig(client, rid))["measured_subcooling"]["eligible"]


@pytest.mark.asyncio
async def test_refusals_retries_withdrawals_and_the_reminder(client, watch, monkeypatch, clock):
    rid = await by_eye(client, watch, monkeypatch, clock)
    for bad in ("", "high", -1, 1001, True):
        assert (await log(client, rid, bad)).status_code == 422
    assert (await log(client, rid, 370, barometric_bar=14.7)).status_code == 422       # psi typed into a bar field
    assert (await client.post("/api/gauges", json=GOOD)).status_code == 409
    assert (await client.post("/api/gauges", json={**GOOD, "id": "x", "division": 0})).status_code == 422
    clock["t"] = T0
    r = (await log(client, rid, 370, "a", barometric_bar=0.99, read_by="N. Operator")).json()["run"]["gauge"]
    assert r["readings"][0]["read_by"] == "N. Operator"
    assert r["readings"][0]["barometric_assumed"] is False and r["due_utc"].startswith("2026-12-09T00:10")
    assert (await log(client, rid, 370, "a")).json()["duplicate"] is True               # a retry is not a second reading
    clock["t"] = T0 + 60
    second = (await log(client, rid, 730, "b")).json()["run"]["gauge"]["readings"][1]["id"]
    path = f"/api/lab-runs/{rid}/gauge-readings/{second}/withdraw"
    assert (await client.post(path, json={})).status_code == 422
    g = (await client.post(path, json={"reason": "typed 730 for 370"})).json()["run"]["gauge"]
    assert g["readings"][1]["withdrawn"] == "typed 730 for 370" and g["due_utc"].startswith("2026-12-09T00:10")
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={})).status_code == 200
    assert (await log(client, rid, 370)).status_code == 409


@pytest.mark.asyncio
async def test_readings_travel_in_the_package_and_count_the_same_at_home(client, bus, watch, monkeypatch, clock, tmp_path):
    rid = await by_eye(client, watch, monkeypatch, clock)
    await log_through(client, clock, rid, T0, T0 + DAY)
    await review(client, rid, "onset_confirmed")
    clock["t"] = T0 + DAY + 60
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={})).status_code == 200
    lab = (await elig(client, rid))["analyses"]
    package = (await client.get(f"/api/portal/runs/{rid}/package")).content
    rows = list(csv.DictReader(io.StringIO(zipfile.ZipFile(io.BytesIO(package)).read("run/gauge_readings.csv").decode())))
    assert len(rows) == 144 and rows[0]["value"] == "370.0" and rows[0]["unit"] == "psig" and rows[0]["counts_as_measured"] == "yes"
    at_home(monkeypatch, bus, tmp_path / "home")
    assert (await open_package(client, package)).json()["workspace"]["status"] == "added"
    assert (await elig(client, rid))["analyses"] == lab and by({"analyses": lab})["measured_subcooling"]["eligible"]


def test_coverage_ends_and_units():
    pts = [(t, 26.5) for t in range(0, 3601, 600)]
    assert gauge.coverage(pts, 0, 3600)["ok"] and gauge.coverage(pts, 100, 3600 + gauge.EDGE_S)["ok"]
    assert not gauge.coverage(pts, 0, 3601 + gauge.EDGE_S)["ok"] and not gauge.coverage([], 0, 60)["ok"]
    assert not gauge.coverage(pts, 60, 60)["assessed"]
    g = {"division": 0.2, "accuracy": 0.3}
    assert gauge.convert(25.5, {**g, "unit": "bar g"}, 1.0)["bar_abs"] == 26.5
    assert gauge.convert(26.5, {**g, "unit": "bar a"}, None) == {"bar_abs": 26.5, "uncertainty_bar": 0.3162, "barometric_bar": None, "barometric_assumed": False}
