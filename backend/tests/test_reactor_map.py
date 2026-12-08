"""Reactor Map: stage revision + operator-entered locations (viewing window, Raman spot, sensors) saved with the run, linked to evidence."""
from __future__ import annotations

import asyncio
import io
import json
import zipfile

import pytest

from .test_evidence_import import frame
from .test_run_control import CSV, SIM, confirm_all, create, save_source


async def stage_run(client):
    await save_source(client, SIM)
    rev = (await client.get("/api/stage/revision")).json()
    r = await create(client, key="rm", capillary={"kind": "stage", "label": "stage-1"}, stage_revision=rev["id"])
    rid = r.json()["run"]["run_id"]
    await confirm_all(client, rid)
    await client.post(f"/api/lab-runs/{rid}/start")
    await asyncio.sleep(0.6)
    await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "done"})
    return rid, rev


def loc(rid):
    return f"/api/portal/runs/{rid}/reactor-map/locations"


@pytest.mark.asyncio
async def test_locations_survive_finish_source_switch_and_export_with_evidence_link(client, bus):
    rid, rev = await stage_run(client)
    item = (await frame(client, rid)).json()["evidence"]["id"]
    w = await client.post(loc(rid), json={"request_id": "w", "kind": "viewing_window", "label": "window A", "reference": "inlet end", "x_mm": 12, "y_mm": 0,
                                          "width_mm": 2.5, "height_mm": 1.8, "uncertainty_mm": 0.5, "evidence_id": item})
    assert w.status_code == 201, w.text
    assert (await client.post(loc(rid), json={"request_id": "r", "kind": "raman_spot", "label": "spot 1", "reference": "inlet end", "x_mm": 12.4, "spot_um": 50})).status_code == 201
    assert (await client.post(loc(rid), json={"request_id": "s", "kind": "sensor", "label": "rail RTD", "reference": "inlet end", "x_mm": 5, "channel": "t_rail_c"})).status_code == 201
    assert (await client.post(loc(rid), json={"request_id": "w", "kind": "viewing_window", "label": "window A", "reference": "inlet end", "x_mm": 12})).json()["duplicate"] is True
    await save_source(client, CSV)
    m = (await client.get(f"/api/portal/runs/{rid}/reactor-map")).json()
    assert m["stage_revision"]["id"] == rev["id"] and len(m["locations"]) == 3
    win = m["locations"][0]
    assert win["evidence_id"] == item and "tab=evidence" in win["open_link"] and win["stage_revision"] == rev["id"] and win["origin"] == "operator-entered"
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    saved = json.loads(z.read(next(n for n in z.namelist() if n.endswith("run/reactor_map.json"))))
    assert saved["stage_revision"]["id"] == rev["id"] and [l["label"] for l in saved["locations"]] == ["window A", "spot 1", "rail RTD"]


@pytest.mark.asyncio
async def test_correction_supersedes_without_overwriting(client, bus):
    rid, _ = await stage_run(client)
    a = (await client.post(loc(rid), json={"request_id": "a", "kind": "raman_spot", "label": "spot", "reference": "inlet", "x_mm": 10})).json()["location"]
    b = await client.post(loc(rid), json={"request_id": "b", "kind": "raman_spot", "label": "spot", "reference": "inlet", "x_mm": 11, "supersedes": a["id"]})
    assert b.status_code == 201
    locs = (await client.get(f"/api/portal/runs/{rid}/reactor-map")).json()["locations"]
    assert [(l["x_mm"], l["superseded"]) for l in locs] == [(10.0, True), (11.0, False)]


@pytest.mark.asyncio
@pytest.mark.parametrize("patch", [{"kind": "oven"}, {"label": ""}, {"reference": ""}, {"x_mm": None}, {"x_mm": "nan"}, {"kind": "sensor", "channel": "nope"},
                                   {"kind": "viewing_window", "width_mm": -1}, {"evidence_id": "images/other.png"}, {"supersedes": 999}])
async def test_bad_locations_are_refused_and_nothing_saved(client, bus, patch):
    rid, _ = await stage_run(client)
    body = {"kind": "raman_spot", "label": "s", "reference": "inlet", "x_mm": 1, **patch}
    r = await client.post(loc(rid), json=body)
    assert r.status_code in (400, 404, 422), r.text
    assert (await client.get(f"/api/portal/runs/{rid}/reactor-map")).json()["locations"] == []
