"""Instrument Setup API: test/save/activate, atomicity, idempotency, source switching and revision stamping."""
from __future__ import annotations

import asyncio
import json
import pathlib

import pytest

FIX = pathlib.Path(__file__).parent / "fixtures"
TS_CSV = (FIX / "demo_rail_csv_ts.csv").read_text(encoding="utf-8")


def csv_body(**over):
    csv = dict(filename="demo_rail_csv_ts.csv", content=TS_CSV, time_column="timestamp", time_kind="timestamp", timezone="UTC",
               temperature_column="rail_temp_F", temperature_unit="degF", pressure_column="p_up_psi", pressure_unit="psi",
               pressure_basis="absolute")
    csv.update(over)
    body = {"mode": "CSV_IMPORT", "csv": csv}
    return body


SIM = {"mode": "SIMULATION"}


async def active(client):
    return (await client.get("/api/setup/active")).json()["active"]


@pytest.mark.asyncio
async def test_no_source_until_saved(client):
    assert await active(client) is None
    s = (await client.get("/api/setup/samples")).json()
    assert s["samples"] == [] and s["active_revision"] is None


@pytest.mark.asyncio
async def test_test_never_changes_the_active_configuration(client):
    r = await client.post("/api/setup/test", json=SIM)
    d = r.json()
    assert d["ok"] and d["preview"] and d["preview"][0]["kind"] == "simulated" and d["preview"][0]["pressure_basis"] == "absolute"
    assert (await client.post("/api/setup/test", json=csv_body())).json()["ok"]
    assert await active(client) is None


@pytest.mark.asyncio
async def test_simulation_save_stamps_streamed_frames_with_the_revision(client, bus):
    r = await client.post("/api/setup/config", json=SIM)
    assert r.status_code == 200 and r.json()["created"] and r.json()["revision"] == 1
    await asyncio.sleep(0.45)
    frames = bus.ring.last(2)
    f = frames[-1]
    assert f["config_revision"] == 1 and f["source_mode"] == "SIMULATION"
    n = f["normalized"]
    assert n["kind"] == "simulated" and n["config_revision"] == 1 and n["pressure_basis"] == "absolute"
    assert n["rail_temperature_c"] == f["values"]["t_rail_c"]["value"] and n["upstream_pressure_bar"] == f["values"]["p_up_bar"]["value"]
    assert n["delivered_unix_s"] is not None and n["source_timestamp_utc"] is None
    samples = (await client.get("/api/setup/samples")).json()
    assert samples["source_mode"] == "SIMULATION" and samples["samples"] and all(s["config_revision"] == 1 for s in samples["samples"])
    # existing channel contract untouched
    assert "t_rail_c" in f["values"] and "p_up_bar" in f["values"]


@pytest.mark.asyncio
async def test_csv_save_serves_historical_samples_and_survives_restart(client, bus, storage):
    r = await client.post("/api/setup/config", json=csv_body())
    assert r.status_code == 200 and r.json()["revision"] == 1
    d = (await client.get("/api/setup/samples")).json()
    assert d["complete"] and d["source_mode"] == "CSV_IMPORT" and len(d["samples"]) == 4
    assert d["samples"][0]["rail_temperature_c"] == pytest.approx(15.0) and d["samples"][0]["config_revision"] == 1
    assert d["samples"][-1]["source_timestamp_utc"] == "2026-03-02T10:01:30Z"
    # a new bus bound to the same storage restores the same active revision
    from mh100_app import setup_api
    bus.source_config = None
    setup_api.configure(bus, storage)
    assert bus.source_config.revision == 1 and bus.source_config.mode == "CSV_IMPORT"
    assert (await client.get("/api/setup/active")).json()["active"]["config"]["source"]["filename"] == "demo_rail_csv_ts.csv"
    # imported timestamps are not the delivery time
    assert d["samples"][0]["delivered_unix_s"] is None


@pytest.mark.asyncio
async def test_invalid_save_returns_422_and_keeps_the_previous_revision(client):
    assert (await client.post("/api/setup/config", json=SIM)).status_code == 200
    for bad in (csv_body(temperature_column=None), csv_body(content=TS_CSV.replace("59.0", "oops")),
                csv_body(content=TS_CSV.replace("2026-03-02T10:00:30", "yesterday")), csv_body(timezone=None)):
        r = await client.post("/api/setup/config", json=bad)
        assert r.status_code == 422 and r.json()["issues"], bad
    a = await active(client)
    assert a["revision"] == 1 and a["mode"] == "SIMULATION"
    assert len((await client.get("/api/setup/revisions")).json()["revisions"]) == 1


@pytest.mark.asyncio
async def test_failed_storage_write_leaves_previous_revision_active(client, storage, monkeypatch):
    assert (await client.post("/api/setup/config", json=SIM)).status_code == 200
    real = storage.db

    class Boom:
        def __getattr__(self, n):
            return getattr(real, n)

        def execute(self, sql, *a):
            if "INSERT INTO source_config_active" in sql:
                raise RuntimeError("disk full")
            return real.execute(sql, *a)

    monkeypatch.setattr(storage, "db", Boom())
    r = await client.post("/api/setup/config", json=csv_body())
    assert r.status_code == 500 and r.json()["issues"][0]["code"] == "save_failed"
    monkeypatch.setattr(storage, "db", real)
    a = await active(client)
    assert a["revision"] == 1 and a["mode"] == "SIMULATION"
    assert len(storage.list_source_configs()) == 1                       # the half-written revision was rolled back
    assert not list((storage.base / "source_configs").glob("rev_000002"))
    assert not list((storage.base / "source_configs").glob(".tmp-*"))


@pytest.mark.asyncio
async def test_repeat_submissions_are_consistent(client):
    body = {**csv_body(), "idempotency_key": "draft-1"}
    a = (await client.post("/api/setup/config", json=body)).json()
    b = (await client.post("/api/setup/config", json=body)).json()
    assert a["created"] and not b["created"] and a["revision"] == b["revision"] == 1 and b["duplicate_of"] == "idempotency_key"
    # a different key but identical content: still no new revision
    c = (await client.post("/api/setup/config", json={**csv_body(), "idempotency_key": "draft-2"})).json()
    assert not c["created"] and c["revision"] == 1 and c["duplicate_of"] == "active_configuration"
    # a genuine change creates revision 2
    d = (await client.post("/api/setup/config", json={**csv_body(pressure_basis="gauge"), "idempotency_key": "draft-3"})).json()
    assert d["created"] and d["revision"] == 2
    revs = (await client.get("/api/setup/revisions")).json()["revisions"]
    assert [r["revision"] for r in revs] == [2, 1]


@pytest.mark.asyncio
async def test_switching_sources_never_mixes_samples_and_old_frames_are_stamped_old(client, bus):
    await client.post("/api/setup/config", json=SIM)
    await asyncio.sleep(0.35)
    assert (await client.get("/api/setup/samples")).json()["source_mode"] == "SIMULATION"
    await client.post("/api/setup/config", json=csv_body())
    mark = len(bus.ring)
    await asyncio.sleep(0.35)
    s = (await client.get("/api/setup/samples")).json()
    assert s["source_mode"] == "CSV_IMPORT" and all(x["source_mode"] == "CSV_IMPORT" and x["config_revision"] == 2 for x in s["samples"])
    newer = bus.ring.all()[mark:]
    assert newer and all(f["config_revision"] == 2 and f["normalized"] is None for f in newer)
    older = [f for f in bus.ring.all() if f["config_revision"] == 1]
    assert older and all(f["normalized"]["config_revision"] == 1 for f in older)        # stamped, so clients can discard them
    # back to simulation: revision 3, only revision-3 frames are served
    await client.post("/api/setup/config", json={"mode": "SIMULATION", "calibration": {"rail_temperature": {"reference": "r2", "status": "unknown"}}})
    await asyncio.sleep(0.35)
    s3 = (await client.get("/api/setup/samples")).json()
    assert s3["active_revision"] == 3 and s3["samples"] and {x["config_revision"] for x in s3["samples"]} == {3}


@pytest.mark.asyncio
async def test_simulation_source_refused_outside_simulation_mode(client, bus):
    from mh100_app.models import Mode
    bus.mode = Mode.LIVE
    r = await client.post("/api/setup/test", json=SIM)
    assert not r.json()["ok"] and r.json()["issues"][0]["code"] == "simulation_unavailable"
    assert (await client.post("/api/setup/config", json=SIM)).status_code == 422
    bus.mode = Mode.SIMULATION


@pytest.mark.asyncio
async def test_inspect_endpoint_and_malformed_request(client):
    r = (await client.post("/api/setup/inspect", json={"filename": "a.csv", "content": TS_CSV})).json()
    assert r["ok"] and r["headers"][0] == "timestamp"
    assert (await client.post("/api/setup/config", json={"mode": "BOGUS"})).status_code == 422
