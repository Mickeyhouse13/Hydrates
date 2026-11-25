"""Tests for the read-only Rev B stage file API (backend/mh100_app/stage_api.py)."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_manifest_lists_groups_and_files(client):
    r = await client.get("/api/stage/manifest")
    assert r.status_code == 200
    body = r.json()
    assert body["status"] == "PLANNING_ONLY"
    names = {f["name"] for g in body["groups"] for f in g["files"]}
    assert {"capillary.stl", "humidity_purge_lid.stl", "main_body_all_other_parts.stl",
            "platform_v5_si001_PRINT.stl", "clamp_bar_1.stl",
            "cold_block_revb_CU.stl", "mp2444_thermistor_REF.stl"} <= names
    grouped = next(g for g in body["groups"] if g["id"] == "grouped")
    assert grouped["print_ready"] is False


@pytest.mark.asyncio
async def test_download_known_file_and_reject_unknown(client):
    r = await client.get("/api/stage/files/capillary.stl")
    assert r.status_code == 200 and len(r.content) > 100
    for bad in ("../../README.md", "nope.stl", "..%2F..%2Fpyproject.toml"):
        assert (await client.get(f"/api/stage/files/{bad}")).status_code == 404


@pytest.mark.asyncio
async def test_bom_and_calibration(client):
    rows = (await client.get("/api/stage/bom")).json()["rows"]
    assert any("Marlow" in r["part"] for r in rows)
    md = (await client.get("/api/stage/calibration")).json()["markdown"]
    assert "NONPRESSURIZED" in md
