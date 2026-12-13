"""Nucleation cycling: the simulated controller's cycles, through the event lines, to the survival statistics."""
import asyncio
import ctypes
import json
import sys
from pathlib import Path
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "Controller"))
with pytest.MonkeyPatch.context() as _patch:
    if sys.platform != "win32":   # the serial driver is Windows only; these tests open no port, so importing it is enough
        _patch.setitem(sys.modules, "winreg", mock.MagicMock())
        _patch.setattr(ctypes, "WinDLL", mock.MagicMock(), raising=False)
    import cycling
    from simulators import SimThermalStage

from mh100_app import nucleation, run_timing  # noqa: E402


def run_events(mean_s, cycles, seed=1, **program):
    lines = []
    original = cycling.Cycler.__init__

    def recorded(self, *args, **kwargs):
        original(self, *args, **kwargs)
        self.on_event = lines.append
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(cycling.Cycler, "__init__", recorded)
        cycling.simulate(cycling.Program(cycles=cycles, melt_s=60, **program), SimThermalStage(virtual=True, seed=seed, nucleation_mean_s=mean_s))
    return [run_timing.interlock_run_event(line, "R1", "cycling", "x") for line in lines]


def test_the_known_rate_is_inside_the_interval_and_the_process_reads_as_memoryless():
    out = nucleation.analyse(run_events(600.0, 100))
    group = out["groups"][0]
    assert sum(group["n"].values()) == 100 and group["simulated"] and group["subcooling_k"] == 5.0
    lo, hi = group["rate"]["mean_ci"]
    assert lo < 600 < hi and hi / lo < 2
    lo, hi = group["weibull"]["k_ci"]
    assert lo < 1 < hi
    assert group["survival"]["events"] == group["n"]["nucleated"]


def test_nothing_formed_gives_a_bound_not_a_rate():
    group = nucleation.analyse(run_events(1e12, 3))["groups"][0]
    assert group["n"] == {"nucleated": 0, "censored": 3, "void": 0}
    assert group["rate"]["mean_s"] is None and group["rate"]["lambda_ci"][1] > 0


def test_nucleation_too_fast_for_the_program_is_said():
    group = nucleation.analyse(run_events(40.0, 30))["groups"][0]
    assert any("too fast" in w for w in group["warnings"])


def test_a_change_during_the_cycles_is_flagged():
    program = {"target_c": 3.0, "t_eq_c": 8.0, "cycles": 40}
    rows = [{"outcome": "nucleated", "watched_s": s, "program": program} for s in [900 + 10 * i for i in range(20)] + [50 + 5 * i for i in range(20)]]
    group = nucleation.analyse([{"kind": "cycling_result", "detail": {"data": r}} for r in rows])["groups"][0]
    assert group["halves"]["p"] < 0.05 and any("memory effect" in w for w in group["warnings"])


def test_no_cycles():
    assert nucleation.analyse([{"kind": "note", "detail": None}])["available"] is False


@pytest.mark.asyncio
async def test_cycles_recorded_during_a_run_reach_its_page(client, tmp_path, monkeypatch):
    from tests.test_run_control import SIM, confirm_all, create, save_source
    monkeypatch.setattr(run_timing, "bridge_folder", lambda: str(tmp_path))
    old = {"kind": "result", "detail": "before the run", "data": {"outcome": "nucleated", "watched_s": 1.0, "program": {}},
           "received_qpc_s": 1.0, "received_wall_unix_s": 1.7e9}
    path = tmp_path / run_timing.CYCLING_FILE
    path.write_text(json.dumps(old) + "\n", encoding="utf-8")
    await save_source(client, SIM)
    rid = (await create(client, "nuc-1")).json()["run"]["run_id"]
    await confirm_all(client, rid)
    assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
    program = {"target_c": 3.0, "t_eq_c": 8.0, "cycles": 2}
    with path.open("a", encoding="utf-8") as out:
        for i, (outcome, seconds) in enumerate((("nucleated", 400.0), ("censored", 1800.0))):
            out.write(json.dumps({**old, "detail": f"cycle {i}", "received_qpc_s": 2.0 + i,
                                  "data": {"outcome": outcome, "watched_s": seconds, "program": program, "simulated": True}}) + "\n")
    for _ in range(60):
        body = (await client.get(f"/api/portal/runs/{rid}/nucleation")).json()
        if body["available"]:
            break
        await asyncio.sleep(0.25)
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={})).status_code == 200
    group, = body["groups"]                              # the cycle from before the run is not in it
    assert group["n"] == {"nucleated": 1, "censored": 1, "void": 0}
    assert group["rate"]["mean_s"] == 2200.0
    assert (await client.get("/api/portal/runs/nope/nucleation")).status_code == 404
