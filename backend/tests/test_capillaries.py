"""Capillary registry: coatings (bare / SBA-15 / SBA-16 / other), validation, the snapshot a run keeps, cycle counts."""
from __future__ import annotations

import pytest

from mh100_app.capillaries import coating_label

from .test_run_control import SIM, create, save_source


@pytest.mark.asyncio
async def test_register_validate_and_list_capillaries(client):
    r = await client.post("/api/capillaries", json={"id": "SBA15-01", "coating": "SBA-15", "coating_method": "dip coat, 3 layers",
                                                     "pore_size_nm": 7.8, "bet_area_m2_g": 720, "contact_angle_deg": 22, "inner_diameter_um": 500})
    assert r.status_code == 200, r.text
    assert r.json()["capillary"]["label"] == "SBA-15" and r.json()["capillary"]["runs"] == 0
    assert (await client.post("/api/capillaries", json={"id": "sba15-01", "coating": "SBA-15"})).json()["code"] == "duplicate_id"
    assert (await client.post("/api/capillaries", json={"id": "X1", "coating": "PTFE"})).json()["code"] == "invalid_capillary"
    bad = await client.post("/api/capillaries", json={"id": "X2", "coating": "none", "contact_angle_deg": 200})
    assert bad.status_code == 422 and "between 0 and 180" in bad.json()["error"]
    assert (await client.post("/api/capillaries", json={"id": "X3", "coating": "other"})).status_code == 422
    assert (await client.post("/api/capillaries", json={"id": "bad/id", "coating": "none"})).json()["code"] == "invalid_id"
    assert (await client.post("/api/capillaries", json={"id": "GL-01", "coating": "none", "coating_method": "x"})).status_code == 200
    caps = (await client.get("/api/capillaries")).json()
    assert [c["id"] for c in caps["capillaries"]] == ["GL-01", "SBA15-01"]
    assert caps["capillaries"][0]["label"] == "bare glass" and caps["capillaries"][0]["coating_method"] is None
    assert "SBA-16" in caps["coatings"]


@pytest.mark.asyncio
async def test_a_run_keeps_its_capillary_as_it_was_and_counts_cycles(client):
    await save_source(client, SIM)
    await client.post("/api/capillaries", json={"id": "SBA16-02", "coating": "SBA-16", "pore_size_nm": 5.4})
    assert (await create(client, "k-unknown", capillary={"registry_id": "nope"})).json()["code"] == "capillary_unknown"
    r1 = await create(client, "k1", gas="CO2", params={"pressure_bar": 26.5, "subcooling_k": 3}, capillary={"registry_id": "SBA16-02"})
    assert r1.status_code == 200, r1.text
    cap = r1.json()["run"]["meta"]["capillary"]
    assert cap["coating"] == "SBA-16" and cap["pore_size_nm"] == 5.4 and cap["cycle"] == 1 and cap["label"] == "SBA16-02"
    # editing the registry changes later runs, never the one already made
    assert (await client.put("/api/capillaries/SBA16-02", json={"pore_size_nm": 6.1})).status_code == 200
    r2 = await create(client, "k2", gas="CO2", params={"pressure_bar": 26.5, "subcooling_k": 3}, capillary={"registry_id": "SBA16-02"})
    assert r2.json()["run"]["meta"]["capillary"]["cycle"] == 2 and r2.json()["run"]["meta"]["capillary"]["pore_size_nm"] == 6.1
    run1 = (await client.get(f"/api/lab-runs/{r1.json()['run']['run_id']}")).json()["run"]
    assert run1["meta"]["capillary"]["pore_size_nm"] == 5.4
    assert (await client.get("/api/capillaries")).json()["capillaries"][0]["runs"] == 2
    assert (await client.put("/api/capillaries/none-such", json={})).status_code == 404


def test_coating_label_for_grouping():
    assert coating_label(None) == "coating not recorded"
    assert coating_label({"id": "cap-1"}) == "coating not recorded"           # a run from before the registry
    assert coating_label({"registry_id": "a", "coating": "none"}) == "bare glass"
    assert coating_label({"registry_id": "a", "coating": "SBA-15"}) == "SBA-15"
    assert coating_label({"registry_id": "a", "coating": "other", "coating_name": "PDMS"}) == "PDMS"
