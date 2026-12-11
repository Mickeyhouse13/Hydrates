"""Run serial numbers: MH100-YYYYMMDD-HHMMSSZ-NNNN."""
from __future__ import annotations

import re

import pytest

from mh100_app import run_names as rs

from .test_run_control import SIM, create, save_source

PATTERN = re.compile(r"^MH100-\d{8}-\d{6}Z-\d{4}$")


def test_make_and_derive_for_runs_created_before_serials():
    assert rs.make("2026-12-10T00:41:20.8+00:00", 7) == "MH100-20261210-004120Z-0007"
    old = [{"run_id": "b", "created_utc": "2026-12-09T00:51:08+00:00", "meta": {}},
           {"run_id": "a", "created_utc": "2026-12-10T00:41:20+00:00", "meta": {}}]
    assert rs.serial_of(old[1], old) == "MH100-20261210-004120Z-0002"            # second by creation time
    assert rs.serial_of(old[0], old) == "MH100-20261209-005108Z-0001"
    stored = old + [{"run_id": "c", "created_utc": "2026-12-11T09:00:00+00:00", "meta": {"serial": "MH100-20261211-090000Z-0005"}}]
    assert rs.serial_of(stored[2], stored) == "MH100-20261211-090000Z-0005"       # a stored serial is never re-derived
    assert rs.next_for(stored, "2026-12-11T10:00:00+00:00") == "MH100-20261211-100000Z-0006"


@pytest.mark.asyncio
async def test_new_runs_store_a_serial_shown_everywhere_and_usable_as_a_key(client):
    await save_source(client, SIM)
    a = (await create(client, "s1")).json()["run"]
    b = (await create(client, "s2")).json()["run"]
    assert PATTERN.match(a["serial"]) and PATTERN.match(b["serial"])
    assert a["serial"].endswith("-0001") and b["serial"].endswith("-0002")
    assert a["meta"]["serial"] == a["serial"]                                    # stored with the run
    assert a["serial"][6:14] == a["created_utc"][:10].replace("-", "")            # the creation date, UTC
    rows = (await client.get("/api/portal/runs")).json()["runs"]
    assert {r["serial"] for r in rows} == {a["serial"], b["serial"]}
    assert [r["key"] for r in (await client.get("/api/portal/runs", params={"q": b["serial"][-4:]})).json()["runs"]] == [b["run_id"]]
    rec = (await client.get(f"/api/portal/runs/{a['serial']}")).json()["record"]  # a serial opens the run
    assert rec["run_id"] == a["run_id"] and rec["serial"] == a["serial"]
    assert {r["serial"] for r in (await client.get("/api/lab-runs")).json()["runs"]} == {a["serial"], b["serial"]}
