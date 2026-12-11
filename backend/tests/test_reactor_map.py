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


# -- the run's actual stage revision, measured on one axis ---------------------------------------------------------------------

@pytest.mark.asyncio
async def test_map_opens_on_the_runs_revision_measured_from_its_own_files_on_one_axis(client, bus):
    rid, rev = await stage_run(client)
    m = (await client.get(f"/api/portal/runs/{rid}/reactor-map")).json()
    g = m["geometry"]
    assert g["available"] and g["source"].startswith("stored with the run") and m["stage_revision"]["id"] == rev["id"]
    assert "files" not in m["stage_revision"] and m["run_serial"].startswith("MH100-")
    f = {x["id"]: x for x in g["features"]}
    cooled, cap, probe = f["cooled_length"], f["capillary"], f["block_probe"]
    assert cooled["from_mm"] == 0 and cooled["length_mm"] > 0                      # axis zero is the upstream edge of the cooled block
    assert cap["from_mm"] < 0 < cooled["to_mm"] < cap["to_mm"]                     # the capillary runs through the cooled length
    assert f["inlet_fitting"]["to_mm"] <= cap["from_mm"] + 15 and f["outlet_fitting"]["from_mm"] >= cooled["to_mm"]   # flow inlet -> outlet
    assert cooled["from_mm"] < probe["at_mm"] < cooled["to_mm"]                   # the block probe sits inside the cooled length
    files = {e["path"]: e["sha256"] for e in rev["files"]}
    assert all(x["file_sha256"] == files[x["file"]] for x in g["features"])        # each feature names the exact file it came from
    on = (await client.post(loc(rid), json={"request_id": "fov", "kind": "viewing_window", "label": "10x field of view", "on_stage_axis": True,
                                            "x_mm": 18, "width_mm": 2.2})).json()["location"]
    off = (await client.post(loc(rid), json={"request_id": "o", "kind": "raman_spot", "label": "spot", "reference": "tape mark", "x_mm": 3})).json()["location"]
    assert on["on_axis"] is True and on["reference"] == m["axis_reference"] and off["on_axis"] is False
    assert "listed but not drawn" in (await client.get(f"/api/portal/runs/{rid}/reactor-map")).json()["coordinates"]


@pytest.mark.asyncio
async def test_a_run_without_stored_geometry_never_gets_another_revisions(client, bus, monkeypatch):
    from mh100_app import reactor_map_api as rm
    from mh100_app import stage_api
    now = stage_api.current_revision()
    old = {k: v for k, v in now.items() if k != "geometry"}
    assert rm.run_geometry(old)["source"].startswith("measured now")             # same files: measured from them now
    g = rm.run_geometry({**old, "id": "revb-000000000000"})
    assert g["available"] is False and "revb-000000000000" in g["reason"] and g["features"] == []
    assert rm.run_geometry(None)["available"] is False


def test_stl_reader_handles_binary_and_ascii(tmp_path):
    import struct
    from mh100_app.stage_geometry import stl_bbox
    a = tmp_path / "a.stl"
    a.write_text("solid t\nfacet normal 0 0 1\nouter loop\nvertex 0 0 0\nvertex 5 1 0\nvertex 0 2 3\nendloop\nendfacet\nendsolid t\n")
    assert stl_bbox(a) == ([0, 0, 0], [5, 2, 3])
    b = tmp_path / "b.stl"
    b.write_bytes(b"\0" * 80 + struct.pack("<I", 1) + struct.pack("<12fH", 0, 0, 1, -1, 0, 0, 4, 0, 0, 0, 7, 2, 0))
    assert stl_bbox(b) == ([-1, 0, 0], [4, 7, 2])
