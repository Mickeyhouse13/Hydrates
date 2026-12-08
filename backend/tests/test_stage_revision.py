"""Stage revision linkage: the exact Rev B file set is frozen into the run record and survives finish, reopen, a source switch and export."""
from __future__ import annotations

import asyncio
import io
import json
import zipfile

import pytest

from .test_run_control import CSV, SIM, confirm_all, create, save_source


async def revision(client):
    return (await client.get("/api/stage/revision")).json()


@pytest.mark.asyncio
async def test_revision_is_reproducible_and_hashes_every_file(client):
    a, b = await revision(client), await revision(client)
    assert a == b and a["id"].startswith("revb-") and a["n_files"] == len(a["files"]) > 3 and a["status"] == "PLANNING_ONLY"
    assert all(len(f["sha256"]) == 64 for f in a["files"])


@pytest.mark.asyncio
async def test_a_stage_run_must_record_the_revision_and_a_stale_one_is_refused(client):
    await save_source(client, SIM)
    r = await create(client, capillary={"kind": "stage", "label": "stage-1"})
    assert r.status_code == 422 and r.json()["code"] == "stage_revision_required"
    r = await create(client, key="k2", capillary={"kind": "stage", "label": "stage-1"}, stage_revision="revb-000000000000")
    assert r.status_code == 409 and r.json()["code"] == "stage_revision_changed"
    assert (await client.get("/api/experiments")).json()["experiments"] == []                 # nothing half-created


@pytest.mark.asyncio
async def test_the_revision_survives_finish_reopen_a_source_switch_and_the_package(client, bus):
    await save_source(client, SIM)
    rev = await revision(client)
    r = await create(client, key="k9", capillary={"kind": "stage", "label": "stage-1"}, stage_revision=rev["id"])
    assert r.status_code == 200, r.text
    rid = r.json()["run"]["run_id"]
    assert r.json()["run"]["meta"]["stage_revision"]["id"] == rev["id"]
    await confirm_all(client, rid)
    assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
    await asyncio.sleep(0.6)
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "done"})).status_code == 200
    await save_source(client, CSV)                                                              # switch the ACTIVE data source
    rec = (await client.get(f"/api/portal/runs/{rid}")).json()["record"]
    sr = rec["stage_revision"]
    assert sr["id"] == rev["id"] and sr["manifest_sha256"] == rev["manifest_sha256"] and sr["n_files"] == rev["n_files"]
    assert rec["header"]["source_mode"] == "SIMULATION"                                       # still the run's own source
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    run_json = json.loads(z.read(next(n for n in z.namelist() if n.endswith("run/run.json"))))
    assert run_json["stage_revision"]["id"] == rev["id"] and run_json["stage_revision"]["files"][0]["sha256"]
    exps = (await client.get("/api/experiments")).json()["experiments"]
    assert [e for e in exps if e["id"] == rec["experiment_id"]][0]["conditions"]["stage_revision"] == rev["id"]


@pytest.mark.asyncio
async def test_a_capillary_run_without_a_stage_revision_still_works(client):
    await save_source(client, SIM)
    r = await create(client, key="k3")
    assert r.status_code == 200 and "stage_revision" not in r.json()["run"]["meta"]
