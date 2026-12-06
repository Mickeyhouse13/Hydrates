"""Experimental Portal API: record resolution, bound-source telemetry, evidence, annotations, run package. Read-only."""
from __future__ import annotations

import asyncio
import io
import json
import pathlib
import zipfile

import numpy as np
import pytest

from mh100_app import portal_api
from mh100_app.models import ExperimentCreate, Mode

from .test_run_control import CSV, SIM, ITEMS, confirm_all, create, ready_run, save_source

PNG_META = {"source": "fixture-microscope", "kind": "measured"}


async def finished_sim_run(client, bus, name="Run A", key="k1"):
    rev = await save_source(client, SIM)
    rid = await ready_run(client, key)
    run = (await client.post(f"/api/lab-runs/{rid}/start")).json()["run"]
    await asyncio.sleep(0.8)                                    # let the bus record some samples inside the window
    done = (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "done"})).json()["run"]
    return rid, run["experiment_id"], rev, done


def add_evidence(storage, eid, hardware_sync=False, with_sidecar=True):
    capture = {"t_s": 12.5, "capture_wall_unix_s": 1_800_000_000.0, "clock_basis": "host_monotonic_poll_not_camera_exposure_trigger",
               "mode": "SIMULATION", "experiment_id": eid, "requested_by": "operator_explicit_click"}
    img = storage.save_image_evidence(eid, np.full((8, 8), 7, dtype=np.uint8), {**PNG_META, "file_mtime_unix_s": 1_799_999_990.0}, capture)
    spec = {"x_cm1": [1.0, 2.0], "y": [3.0, 4.0], "kind": "measured", "source": "fixture-raman",
            "source_file_mtime_unix_s": 1_799_999_995.0, "timestamp_source": "host_poll_relative_and_file_mtime_not_hardware_trigger"}
    ram = storage.save_raman_evidence(eid, spec, {**capture, "t_s": 13.5})
    if hardware_sync:
        p = storage._exp_dir(eid) / ram["metadata"]
        m = json.loads(p.read_text())
        m.update({"hardware_synchronized": True, "clock_basis": "hardware_trigger", "requested_by": "hardware_sync",
                  "acquired_unix_s": 1_799_999_996.0, "acquisition_timestamp_source": "instrument_clock"})
        p.write_text(json.dumps(m))
    return img, ram


@pytest.mark.asyncio
async def test_simulation_run_resolves_by_run_id_and_experiment_id(client, bus):
    rid, eid, rev, _ = await finished_sim_run(client, bus)
    a = (await client.get(f"/api/portal/runs/{rid}")).json()["record"]
    b = (await client.get(f"/api/portal/runs/{eid}")).json()["record"]
    diff = [(x, y) for x, y in zip(a["summary"]["protocol"]["steps"], b["summary"]["protocol"]["steps"]) if x != y][:1]
    assert a == b, diff
    assert a["run_id"] == rid and a["experiment_id"] == eid and a["key"] == rid
    assert a["header"]["bound_revision"] == rev and a["header"]["run_status"] == "ended" and a["header"]["source_mode"] == "SIMULATION"
    proto = a["summary"]["protocol"]
    assert proto["id"] == "B" and proto["steps"] and proto["params"]["pressure_bar"] == 50
    assert a["summary"]["setup"]["revision"] == rev and a["summary"]["setup"]["pressure_basis"] == "absolute"
    assert a["summary"]["meta"]["gas"] == "CH4" and a["summary"]["meta"]["capillary"]
    assert a["summary"]["timing"]["started_utc"] and a["summary"]["timing"]["ended_utc"]
    assert a["summary"]["review_summary"] is None                                   # not an imported-data review
    assert (await client.get("/api/portal/runs/nope")).status_code == 404


@pytest.mark.asyncio
async def test_simulation_telemetry_is_the_bound_revision_inside_the_recorded_window(client, bus, storage):
    rid, eid, rev, _ = await finished_sim_run(client, bus)
    # a frame of another revision and one outside the window land in the same recording file: neither may be shown
    d = storage._exp_dir(eid) / "telemetry_samples.jsonl"
    rows = [json.loads(l) for l in d.read_text().splitlines() if l.strip()]
    assert rows and all(r["config_revision"] == rev for r in rows)
    foreign = {**rows[0], "config_revision": rev + 5}
    early = {**rows[0], "sampled_wall_unix_s": rows[0]["sampled_wall_unix_s"] - 3600}
    with d.open("a") as f:
        f.write(json.dumps(foreign) + "\n" + json.dumps(early) + "\n")
    t = (await client.get(f"/api/portal/runs/{rid}/telemetry")).json()
    assert t["available"] and t["source_mode"] == "SIMULATION" and t["bound_revision"] == rev and t["pressure_basis"] == "absolute"
    assert t["n_samples"] == len(rows) and t["excluded"] == {"other_revision": 1, "outside_window": 1}
    assert t["time_basis"]["kind"] == "elapsed" and "no source timestamps" in t["time_basis"]["label"].lower()
    assert all(s["source_timestamp_utc"] is None and s["t_run_s"] is not None and s["t_run_s"] >= -0.01 for s in t["samples"])
    assert t["units"] == {"rail_temperature": "°C", "upstream_pressure": "bar"}


@pytest.mark.asyncio
async def test_imported_review_keeps_using_its_bound_revision_after_the_source_changes(client, bus, storage):
    rev1 = await save_source(client, CSV)
    rid = await ready_run(client)
    await client.post(f"/api/lab-runs/{rid}/start")
    await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "reviewed"})
    eid = (await client.get(f"/api/lab-runs/{rid}")).json()["run"]["experiment_id"]
    rev2 = await save_source(client, SIM)
    assert rev2 > rev1
    rec = (await client.get(f"/api/portal/runs/{rid}")).json()["record"]
    assert rec["header"]["bound_revision"] == rev1 and rec["summary"]["setup"]["differs_from_current_setup"] is True
    assert rec["summary"]["setup"]["active_revision"] == rev2
    rs = rec["summary"]["review_summary"]
    assert rs["available"] and rs["stored"] and rs["n_samples"] == 4 and rs["first_source_timestamp_utc"].startswith("2026-03-02T10:00:00")
    t = (await client.get(f"/api/portal/runs/{rid}/telemetry")).json()
    assert t["available"] and t["bound_revision"] == rev1 and t["source_mode"] == "CSV_IMPORT" and t["n_samples"] == 4
    assert t["time_basis"]["kind"] == "source_timestamp"
    assert t["samples"][0]["source_timestamp_utc"].startswith("2026-03-02T10:00:00") and t["samples"][-1]["source_timestamp_utc"] == "2026-03-02T10:01:30Z"
    assert t["samples"][0]["rail_temperature_c"] == pytest.approx(15.0)
    # the package of the old run still carries its own revision and original timestamps
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert man["source"]["bound_revision"] == rev1 and man["source"]["mode"] == "CSV_IMPORT" and man["time_basis"]["kind"] == "source_timestamp"
    csv_text = z.read("run/samples.csv").decode()
    assert "2026-03-02T10:00:00" in csv_text and f",{rev1}" in csv_text


@pytest.mark.asyncio
async def test_missing_review_summary_is_not_a_zero_sample_dataset(client, bus, storage):
    rev = await save_source(client, CSV)
    rid = await ready_run(client)
    await client.post(f"/api/lab-runs/{rid}/start")
    await client.post(f"/api/lab-runs/{rid}/finish", json={})
    # an older run whose finished event has no stored summary: recomputed from the saved revision, and marked as such
    storage.db.execute("DELETE FROM run_events WHERE run_id=? AND kind='finished'", (rid,))
    storage.db.commit()
    rs = (await client.get(f"/api/portal/runs/{rid}")).json()["record"]["summary"]["review_summary"]
    assert rs["available"] and rs["stored"] is False and rs["n_samples"] == 4
    # the saved revision's files are gone: unavailable, with a reason, NOT n_samples == 0
    (storage._source_dir(rev) / "samples.json").unlink()
    rec = (await client.get(f"/api/portal/runs/{rid}")).json()["record"]
    rs = rec["summary"]["review_summary"]
    assert rs["available"] is False and "n_samples" not in rs and "missing" in rs["reason"]
    t = (await client.get(f"/api/portal/runs/{rid}/telemetry")).json()
    assert t["available"] is False and "missing" in t["reason"] and t["samples"] == []
    assert any(m["item"] == "telemetry" for m in rec["missing"])


@pytest.mark.asyncio
async def test_legacy_experiments_are_listed_opened_and_exported(client, bus, storage):
    exp = storage.create_experiment(ExperimentCreate(title="Legacy dry run", operator="Ada", notes="old"), Mode.SIMULATION)
    storage.append_telemetry(exp.id, {"t_s": 1.0, "mode": "SIMULATION", "values": {
        "t_rail_c": {"value": 5.5, "kind": "simulated"}, "p_up_bar": {"value": 61.0, "kind": "simulated"}}})
    rows = (await client.get("/api/portal/runs")).json()["runs"]
    row = next(r for r in rows if r["experiment_id"] == exp.id)
    assert row["legacy"] and row["run_id"] is None and row["key"] == exp.id and row["source_mode"] == "LEGACY" and row["protocol"] is None
    rec = (await client.get(f"/api/portal/runs/{exp.id}")).json()["record"]
    assert rec["legacy"] and rec["summary"]["protocol"] is None and rec["summary"]["setup"] is None
    assert any(m["item"] == "run_context" for m in rec["missing"])
    assert rec["summary"]["meta"]["operator"] == "Ada" and rec["summary"]["experiment"]["notes"] == "old"
    t = (await client.get(f"/api/portal/runs/{exp.id}/telemetry")).json()
    assert t["available"] and t["bound_revision"] is None and t["pressure_basis"] == "unknown" and t["samples"][0]["upstream_pressure_bar"] == 61.0
    # existing exports and the evidence archive keep working, and the archive gains the run package files
    assert (await client.get(f"/api/experiments/{exp.id}/export/json")).json()["title"] == "Legacy dry run"
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/experiments/{exp.id}/export/archive")).content))
    names = z.namelist()
    assert "MH100_EXPERIMENT_MANIFEST.json" in names and "run/MH100_RUN_PACKAGE_MANIFEST.json" in names
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert man["legacy_record"] and man["run_id"] is None and man["experiment_id"] == exp.id
    assert any(m["artifact"] == "protocol_snapshot" for m in man["missing_artifacts"])
    empty = ExperimentCreate(title="Empty")
    e2 = storage.create_experiment(empty, Mode.SIMULATION)
    t2 = (await client.get(f"/api/portal/runs/{e2.id}/telemetry")).json()
    assert t2["available"] is False and "No telemetry" in t2["reason"]


@pytest.mark.asyncio
async def test_list_search_and_filters(client, bus, storage):
    rid, eid, rev, _ = await finished_sim_run(client, bus, key="a")
    legacy = storage.create_experiment(ExperimentCreate(title="Old bench note"), Mode.SIMULATION)
    allrows = (await client.get("/api/portal/runs")).json()["runs"]
    assert {r["experiment_id"] for r in allrows} == {eid, legacy.id}
    assert [r["key"] for r in (await client.get("/api/portal/runs", params={"q": rid.upper()})).json()["runs"]] == [rid]
    assert [r["key"] for r in (await client.get("/api/portal/runs", params={"q": "bench"})).json()["runs"]] == [legacy.id]
    assert [r["key"] for r in (await client.get("/api/portal/runs", params={"source": "SIMULATION"})).json()["runs"]] == [rid]
    assert [r["key"] for r in (await client.get("/api/portal/runs", params={"source": "LEGACY"})).json()["runs"]] == [legacy.id]
    assert [r["key"] for r in (await client.get("/api/portal/runs", params={"status": "ended"})).json()["runs"]] == [rid]
    row = next(r for r in allrows if r["key"] == rid)
    assert row["protocol"]["id"] == "B" and row["source_revision"] == rev and row["status"] == "ended" and row["date_utc"]
    assert row["evidence"] == {"images": 0, "raman": 0} and row["needs_review"] is False


@pytest.mark.asyncio
async def test_evidence_listing_provenance_files_and_zero_evidence(client, bus, storage):
    rid, eid, rev, _ = await finished_sim_run(client, bus)
    assert (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"] == []        # zero evidence is fine
    rec = (await client.get(f"/api/portal/runs/{rid}")).json()["record"]
    assert any(m["item"] == "evidence" for m in rec["missing"]) and rec["evidence_counts"] == {"images": 0, "raman": 0}
    img, ram = add_evidence(storage, eid, hardware_sync=True)
    # a legacy raman csv with no provenance sidecar
    (storage._exp_dir(eid) / "raman" / "99.000.csv").write_text("x_cm1,y\n1,2\n")
    ev = {e["file"]: e for e in (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"]}
    i = ev[img["file"]]
    assert i["kind"] == "image" and i["requested_by"] == "operator" and i["synchronization"] == "not_hardware_synchronized"
    assert i["captured_utc"].startswith("2027-01-15") and i["acquired_utc"] and i["acquisition_timestamp_source"] == "source_file_mtime"
    assert i["source"] == "fixture-microscope" and i["provenance"] == "recorded"
    r = ev[ram["file"]]
    assert r["kind"] == "raman" and r["synchronization"] == "hardware_synchronized" and r["requested_by"] == "hardware_sync"
    assert r["acquisition_timestamp_source"] == "instrument_clock" and r["acquired_utc"].startswith("2027-01-15")
    legacy = ev["raman/99.000.csv"]
    assert legacy["provenance"] == "missing" and "sidecar" in legacy["provenance_note"] and legacy["captured_utc"] is None
    # files open (PNG bytes / CSV) without any instrument; traversal and non-evidence paths are refused
    f = await client.get(f"/api/portal/runs/{rid}/evidence/file", params={"path": img["file"]})
    assert f.status_code == 200 and f.headers["content-type"] == "image/png" and f.content[:4] == b"\x89PNG"
    assert (await client.get(f"/api/portal/runs/{rid}/evidence/file", params={"path": ram["file"]})).status_code == 200
    for bad in ("../experiments.db", "images/../../x", "/etc/passwd", "telemetry.csv", "images/missing.png", "images"):
        assert (await client.get(f"/api/portal/runs/{rid}/evidence/file", params={"path": bad})).status_code in (400, 404), bad
    # evidence counts and the package include the evidence files with their sync status
    rec = (await client.get(f"/api/portal/runs/{rid}")).json()["record"]
    assert rec["evidence_counts"] == {"images": 1, "raman": 2}
    assert any(m["item"].startswith("evidence:raman/99.000") for m in rec["missing"])
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    assert "evidence/" + img["file"] in z.namelist() and "evidence/" + ram["file"] in z.namelist()
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    inc = {a["path"]: a for a in man["included_artifacts"]}
    assert inc["evidence/" + ram["file"]]["synchronization"] == "hardware_synchronized"
    assert any(m["artifact"].startswith("evidence/raman/99.000") for m in man["missing_artifacts"])


@pytest.mark.asyncio
async def test_notes_and_flags_persist_with_server_timestamps_and_do_not_change_the_lifecycle(client, bus, storage):
    rid, eid, rev, done = await finished_sim_run(client, bus)
    n = await client.post(f"/api/portal/runs/{rid}/notes", json={"text": "  Looks stable  ", "request_id": "r1"})
    assert n.status_code == 200 and n.json()["annotation"]["text"] == "Looks stable" and n.json()["annotation"]["created_utc"]
    again = await client.post(f"/api/portal/runs/{rid}/notes", json={"text": "Looks stable", "request_id": "r1"})
    assert again.json()["duplicate"] is True and again.json()["annotation"]["id"] == n.json()["annotation"]["id"]
    fl = await client.post(f"/api/portal/runs/{rid}/flags", json={"text": "No Raman spectrum saved", "flag_type": "missing_evidence", "request_id": "f1"})
    flag = fl.json()["annotation"]
    assert flag["open"] and flag["flag_type"] == "missing_evidence" and fl.json()["record"]["review"]["needs_review"] is True
    # lifecycle is untouched
    run = (await client.get(f"/api/lab-runs/{rid}")).json()["run"]
    assert run["status"] == "ended" and run["actions"]["finish"] is False
    assert (await client.get(f"/api/portal/runs/{rid}")).json()["record"]["header"]["run_status"] == "ended"
    rows = (await client.get("/api/portal/runs")).json()["runs"]
    assert next(r for r in rows if r["key"] == rid)["needs_review"] is True
    tl = (await client.get(f"/api/portal/runs/{rid}/timeline")).json()["timeline"]
    kinds = [t["kind"] for t in tl]
    assert {"created", "started", "finished", "review_note", "review_flag"} <= set(kinds)
    assert [t["ts_utc"] for t in tl] == sorted(t["ts_utc"] for t in tl)                      # chronological
    # persisted: a new storage object on the same data dir sees both
    from mh100_app.storage import Storage
    assert len(Storage(storage.base).list_annotations(eid)) == 2
    res = await client.post(f"/api/portal/runs/{rid}/flags/{flag['id']}/resolve")
    assert res.json()["annotation"]["open"] is False and res.json()["annotation"]["resolved_utc"] and res.json()["record"]["review"]["needs_review"] is False
    # validation
    assert (await client.post(f"/api/portal/runs/{rid}/notes", json={"text": "   "})).status_code == 422
    assert (await client.post(f"/api/portal/runs/{rid}/flags", json={"text": "x", "flag_type": "bogus"})).status_code == 422
    assert (await client.post(f"/api/portal/runs/{rid}/flags/9999/resolve")).status_code == 404
    assert (await client.post("/api/portal/runs/nope/notes", json={"text": "x"})).status_code == 404


@pytest.mark.asyncio
async def test_timeline_includes_step_confirmations_notes_and_deviations(client, bus):
    await save_source(client, SIM)
    rid = await ready_run(client)
    await client.post(f"/api/lab-runs/{rid}/start")
    await client.post(f"/api/lab-runs/{rid}/notes", json={"note": "bubble at inlet", "request_id": "n1"})
    sk = await client.post(f"/api/lab-runs/{rid}/steps/skip", json={"reason": "no gas available"})
    await client.post(f"/api/lab-runs/{rid}/finish", json={})
    tl = (await client.get(f"/api/portal/runs/{rid}/timeline")).json()["timeline"]
    kinds = [t["kind"] for t in tl]
    assert "note" in kinds and (sk.status_code != 200 or "step_skipped" in kinds)
    assert all(t["source"] in ("run", "experiment", "review") for t in tl)


@pytest.mark.asyncio
async def test_package_manifest_and_refusal_while_recording(client, bus, storage):
    await save_source(client, SIM)
    rid = await ready_run(client)
    await client.post(f"/api/lab-runs/{rid}/start")
    await asyncio.sleep(0.6)
    busy = await client.get(f"/api/portal/runs/{rid}/package")
    assert busy.status_code == 409 and busy.json()["code"] == "still_recording"
    await client.post(f"/api/lab-runs/{rid}/finish", json={})
    eid = (await client.get(f"/api/lab-runs/{rid}")).json()["run"]["experiment_id"]
    resp = await client.get(f"/api/portal/runs/{rid}/package")
    assert resp.status_code == 200 and f"MH100_run_{rid}_package.zip" in resp.headers["content-disposition"]
    z = zipfile.ZipFile(io.BytesIO(resp.content))
    assert {"run/MH100_RUN_PACKAGE_MANIFEST.json", "run/run.json", "run/timeline.json", "run/notes.json", "run/samples.csv",
            "MH100_EXPERIMENT_MANIFEST.json"} <= set(z.namelist())
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert man["run_id"] == rid and man["experiment_id"] == eid and man["protocol"]["id"] == "B" and man["source"]["bound_revision"]
    assert man["time_basis"]["kind"] == "elapsed" and man["hardware_commands_issued"] is False and man["legacy_record"] is False
    assert {"run/run.json", "run/timeline.json", "run/notes.json", "run/samples.csv"} <= {a["path"] for a in man["included_artifacts"]}
    assert any(m["artifact"] == "evidence/" for m in man["missing_artifacts"])
    inner = json.loads(z.read("MH100_EXPERIMENT_MANIFEST.json"))
    assert "run/run.json" in inner["run_package_files"]
    # the existing archive route returns the same package content, run id and experiment id resolve identically
    z2 = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/experiments/{eid}/export/archive")).content))
    assert set(z2.namelist()) == set(z.namelist())
    # existing exports are unchanged
    assert (await client.get(f"/api/experiments/{eid}/export/json")).json()["id"] == eid
    assert (await client.get(f"/api/experiments/{eid}/export/csv")).status_code == 200


def test_portal_has_no_instrument_command_path():
    import ast
    tree = ast.parse(pathlib.Path(portal_api.__file__).read_text())
    attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute)}
    names = {n.id for n in ast.walk(tree) if isinstance(n, ast.Name)}
    banned = {"camera", "raman", "sensors", "frame", "spectrum", "connect", "disconnect", "send_command", "set_setpoint", "write_command",
              "record_event", "subscribe"}
    assert not (attrs | names) & banned, (attrs | names) & banned
    # the only bus attributes read are the recording flags used to refuse a package while a run is still recording
    bus_attrs = {n.attr for n in ast.walk(tree) if isinstance(n, ast.Attribute) and isinstance(n.value, ast.Name) and n.value.id == "_bus"}
    assert bus_attrs <= {"recording", "experiment_id"}, bus_attrs


@pytest.mark.asyncio
async def test_portal_works_with_no_instrument_connection(client, bus, storage):
    rid, eid, rev, _ = await finished_sim_run(client, bus)
    img, ram = add_evidence(storage, eid)

    class Dead:
        connected = False
        touched: list = []
        async def disconnect(self):                      # only the fixture teardown may call this
            return None
        def __getattr__(self, name):
            Dead.touched.append(name)
            raise AssertionError(f"portal touched an instrument: {name}")

    real = bus.camera, bus.raman
    bus.camera = bus.raman = Dead()
    for url in ("/api/portal/runs", f"/api/portal/runs/{rid}", f"/api/portal/runs/{rid}/telemetry", f"/api/portal/runs/{rid}/evidence",
                f"/api/portal/runs/{rid}/timeline", f"/api/portal/runs/{rid}/package"):
        assert (await client.get(url)).status_code == 200, url
    assert (await client.get(f"/api/portal/runs/{rid}/evidence/file", params={"path": img["file"]})).status_code == 200
    assert (await client.post(f"/api/portal/runs/{rid}/notes", json={"text": "ok"})).status_code == 200
    assert Dead.touched == []
    bus.camera, bus.raman = real


# --- Step 4: monitoring annotations -------------------------------------------------------------------------

async def _mon(client, rid, **over):
    body = {"request_id": "r1", "chart": "thermal", "channel": "both", "time_basis": "elapsed", "x_from": 0.1, "x_to": 0.3, "text": "excursion"}
    return await client.post(f"/api/portal/runs/{rid}/monitoring-annotations", json={**body, **over})


@pytest.mark.asyncio
async def test_monitoring_annotation_is_validated_against_the_runs_data_and_idempotent(client, bus, storage):
    rid, eid, rev, _ = await finished_sim_run(client, bus)
    tele = (await client.get(f"/api/portal/runs/{rid}/telemetry")).json()
    hi = max(s["t_run_s"] for s in tele["samples"])
    r = await _mon(client, rid, x_from=0.1, x_to=min(hi, 0.5), source_revision=rev)
    assert r.status_code == 200
    a = r.json()["annotation"]
    assert a["kind"] == "note" and a["monitor"]["run_id"] == rid and a["monitor"]["source_revision"] == rev
    assert a["monitor"]["chart"] == "thermal" and a["monitor"]["time_basis"] == "elapsed" and a["monitor"]["selection"] in ("interval", "point")
    assert a["created_utc"] and a["monitor"]["link"].startswith("/thermal?") and f"run={rid}" in a["monitor"]["link"] and "from=0.100" in a["monitor"]["link"]
    again = (await _mon(client, rid, x_from=0.1, x_to=0.2, text="changed on retry")).json()
    assert again["duplicate"] is True and again["annotation"]["id"] == a["id"] and again["annotation"]["text"] == "excursion"
    assert len([x for x in _annotations_of(storage, eid)]) == 1
    point = (await _mon(client, rid, request_id="r2", x_from=0.2, x_to=0.2)).json()["annotation"]["monitor"]
    assert point["selection"] == "point"
    # rejected: outside the data, backwards, wrong basis, wrong revision, bad chart, empty text
    assert (await _mon(client, rid, request_id="r3", x_from=hi + 100, x_to=hi + 101)).json()["code"] == "selection_outside_data"
    assert (await _mon(client, rid, request_id="r4", x_from=0.3, x_to=0.1)).json()["code"] == "invalid_selection"
    assert (await _mon(client, rid, request_id="r5", time_basis="timestamp")).json()["code"] == "time_basis_mismatch"
    assert (await _mon(client, rid, request_id="r6", source_revision=rev + 9)).json()["code"] == "revision_mismatch"
    assert (await _mon(client, rid, request_id="r7", chart="nope")).status_code == 422
    assert (await _mon(client, rid, request_id="r8", text="  ")).status_code == 422
    assert len(_annotations_of(storage, eid)) == 2
    # the timeline and the package carry it, with the link that reopens the interval
    tl = (await client.get(f"/api/portal/runs/{rid}/timeline")).json()["timeline"]
    item = [i for i in tl if i["kind"] == "monitor_note"]
    assert len(item) == 2 and item[0]["detail"]["monitor"]["link"].startswith("/thermal?")
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    notes = json.loads(z.read("run/notes.json"))
    assert [n["monitor"]["x_from"] for n in notes] == [0.1, 0.2]
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert [m["id"] for m in man["monitoring_annotations"]] == [n["id"] for n in notes]


def _annotations_of(storage, eid):
    return storage.list_annotations(eid)


@pytest.mark.asyncio
async def test_imported_review_annotations_use_source_timestamps(client, bus, storage):
    await save_source(client, CSV)
    rid = await ready_run(client)
    await client.post(f"/api/lab-runs/{rid}/start")
    await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "r"})
    t0 = 1772445600.0                                               # 2026-03-02T10:00:00Z
    ok = await _mon(client, rid, time_basis="timestamp", x_from=t0 + 30, x_to=t0 + 60)
    assert ok.status_code == 200 and ok.json()["annotation"]["monitor"]["time_basis"] == "source_timestamp"
    assert "basis=timestamp" in ok.json()["annotation"]["monitor"]["link"]
    assert (await _mon(client, rid, request_id="x", time_basis="elapsed", x_from=0, x_to=1)).json()["code"] == "time_basis_mismatch"
    assert (await _mon(client, rid, request_id="y", time_basis="timestamp", x_from=t0 - 3600, x_to=t0 - 3000)).json()["code"] == "selection_outside_data"


@pytest.mark.asyncio
async def test_monitoring_annotation_requires_the_api_key_when_one_is_configured(client, bus, storage, monkeypatch):
    rid, eid, rev, _ = await finished_sim_run(client, bus)
    monkeypatch.setenv("MH100_API_KEY", "test-secret")
    denied = await _mon(client, rid, request_id="auth1")
    assert denied.status_code == 401
    assert (await client.get(f"/api/portal/runs/{rid}/monitor-samples")).status_code == 401
    assert storage.list_annotations(eid) == []                                  # nothing was written
    ok = await client.post(f"/api/portal/runs/{rid}/monitoring-annotations", headers={"X-API-Key": "test-secret"},
                           json={"request_id": "auth2", "chart": "thermal", "channel": "both", "time_basis": "elapsed", "x_from": 0.1, "x_to": 0.2, "text": "ok"})
    assert ok.status_code == 200, ok.text


@pytest.mark.asyncio
async def test_monitor_samples_window_and_envelope_reduction(client, bus, storage):
    rid, eid, rev, _ = await finished_sim_run(client, bus)
    d = storage._exp_dir(eid) / "telemetry_samples.jsonl"
    base = json.loads(d.read_text().splitlines()[0])
    n = 9000
    with d.open("w") as f:
        for i in range(n):
            norm = {**base["normalized"], "rail_temperature_c": 5.0 + (i % 7) * 0.01 + (40.0 if i == 4321 else 0.0)}
            f.write(json.dumps({**base, "normalized": norm}) + "\n")
    full = (await client.get(f"/api/portal/runs/{rid}/monitor-samples?max_points=1000")).json()
    assert full["n_window"] == n and full["reduced"] is True and len(full["samples"]) <= 1500
    assert max(s["rail_temperature_c"] for s in full["samples"]) > 45.0                  # the spike survives the envelope
    small = (await client.get(f"/api/portal/runs/{rid}/monitor-samples?max_points=20000")).json()
    assert small["reduced"] is False and len(small["samples"]) == n
    none = (await client.get(f"/api/portal/runs/{rid}/monitor-samples?from=99999&to=100000")).json()
    assert none["n_window"] == 0 and none["samples"] == [] and none["available"] is True
    assert (await client.get("/api/portal/runs/nosuch/monitor-samples")).json()["code"] == "record_not_found"

@pytest.mark.asyncio
async def test_large_record_is_paged_and_reduced_for_the_chart_but_the_package_keeps_every_sample(client, bus, storage):
    rid, eid, rev, _ = await finished_sim_run(client, bus)
    d = storage._exp_dir(eid) / "telemetry_samples.jsonl"
    base = json.loads(d.read_text().splitlines()[0])
    n = 30000
    with d.open("w") as f:
        for i in range(n):
            norm = {**base["normalized"], "seq": i, "rail_temperature_c": 5.0 + (i % 7) * 0.01 + (40.0 if i == 12345 else 0.0)}
            f.write(json.dumps({**base, "normalized": norm}) + "\n")
    t = (await client.get(f"/api/portal/runs/{rid}/telemetry?limit=100")).json()
    assert t["n_samples"] == n and len(t["samples"]) == 100 and t["offset"] == 0
    assert t["downsampled"] is True and len(t["chart"]) < n and len(t["chart"]) <= 2500
    assert max(s["rail_temperature_c"] for s in t["chart"]) > 45.0            # the one spike survives the reduction
    nxt = (await client.get(f"/api/portal/runs/{rid}/telemetry?offset=100&limit=100")).json()
    assert nxt["offset"] == 100 and abs(nxt["samples"][0]["rail_temperature_c"] - (5.0 + (100 % 7) * 0.01)) < 1e-9 and abs(t["samples"][-1]["rail_temperature_c"] - (5.0 + (99 % 7) * 0.01)) < 1e-9
    tail = (await client.get(f"/api/portal/runs/{rid}/telemetry?offset={n - 10}&limit=500")).json()
    assert len(tail["samples"]) == 10 and abs(tail["samples"][-1]["rail_temperature_c"] - (5.0 + ((n - 1) % 7) * 0.01)) < 1e-9
    assert (await client.get(f"/api/portal/runs/{rid}/telemetry?limit=999999")).status_code == 422
    # the list and detail do not parse the samples to answer availability
    assert (await client.get(f"/api/portal/runs/{rid}")).json()["record"]["missing"] == [
        {"item": "evidence", "reason": "No microscope images or Raman spectra are saved with this record."}]   # telemetry is present
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    csv_rows = z.read("run/samples.csv").decode().strip().splitlines()
    assert len(csv_rows) == n + 1                                               # header + every sample, no cap


STEPS = [{"id": "a", "name": "Cool", "t0C": 8, "t1C": 4, "p0Bar": 60, "p1Bar": 60, "minutes": 1.0},
         {"id": "b", "name": "Hold", "t0C": 4, "t1C": 4, "p0Bar": 60, "p1Bar": 70, "minutes": 2.0}]


@pytest.mark.asyncio
async def test_plan_tracking_is_explicit_validated_idempotent_and_listed_everywhere(client, bus, storage):
    rid, eid, rev, _ = await finished_sim_run(client, bus)
    base = f"/api/portal/runs/{rid}/plan-tracking"
    assert (await client.get(base)).json() == {"tracking": None, "history": []}            # nothing tracked until the operator asks
    body = {"request_id": "t1", "plan": STEPS, "plan_name": "demo", "tol_t": 0.5, "tol_p": 2, "time_basis": "elapsed", "source_revision": rev}
    r = (await client.post(base, json=body)).json()
    t = r["tracking"]
    assert t["active"] and t["origin_kind"] == "run_start" and t["origin_x"] == 0 and t["source_revision"] == rev and len(t["plan"]) == 2
    again = (await client.post(base, json={**body, "tol_t": 3})).json()
    assert again["duplicate"] is True and again["tracking"]["id"] == t["id"] and again["tracking"]["tol_t"] == 0.5
    assert (await client.get(base)).json()["tracking"]["plan_revision"] == t["plan_revision"]
    # rejected inputs
    bad = lambda **o: client.post(base, json={**body, "request_id": "x" + str(len(o)) + next(iter(o)), **o})
    assert (await bad(plan=[])).json()["code"] == "invalid_plan"
    assert (await bad(plan=[{**STEPS[0], "minutes": 0}])).json()["code"] == "invalid_plan"
    assert (await bad(tol_t=0)).json()["code"] == "invalid_tolerance"
    assert (await bad(time_basis="timestamp")).json()["code"] == "time_basis_mismatch"
    assert (await bad(source_revision=rev + 9)).json()["code"] == "revision_mismatch"
    assert (await bad(origin_x=1e9)).json()["code"] == "origin_outside_data"
    # a new tracking closes the old one; stopping keeps the history
    new = (await client.post(base, json={**body, "request_id": "t2", "tol_t": 1.0, "origin_x": 0.2})).json()
    assert new["tracking"]["origin_kind"] == "operator_aligned" and new["tracking"]["id"] != t["id"]
    assert [h["active"] for h in new["history"]] == [False, True]
    stopped = (await client.delete(base)).json()
    assert stopped["tracking"] is None and len(stopped["history"]) == 2
    kinds = [i["kind"] for i in (await client.get(f"/api/portal/runs/{rid}/timeline")).json()["timeline"]]
    assert kinds.count("plan_tracking_started") == 2 and kinds.count("plan_tracking_stopped") == 2
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    assert len(json.loads(z.read("run/plan_tracking.json"))) == 2
    assert len(json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))["plan_tracking"]) == 2
    assert (await client.get("/api/portal/runs/nosuch/plan-tracking")).json()["code"] == "record_not_found"


@pytest.mark.asyncio
async def test_plan_tracking_for_an_imported_run_needs_an_operator_aligned_origin(client, bus, storage):
    await save_source(client, CSV)
    rid = await ready_run(client)
    await client.post(f"/api/lab-runs/{rid}/start")
    await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "r"})
    t0 = 1772445600.0
    base = f"/api/portal/runs/{rid}/plan-tracking"
    body = {"request_id": "i1", "plan": STEPS, "tol_t": 0.5, "tol_p": 2, "time_basis": "timestamp"}
    assert (await client.post(base, json=body)).json()["code"] == "origin_required"          # never guessed for imported data
    assert (await client.post(base, json={**body, "request_id": "i2", "origin_x": t0 - 7200})).json()["code"] == "origin_outside_data"
    ok = (await client.post(base, json={**body, "request_id": "i3", "origin_x": t0 + 30})).json()["tracking"]
    assert ok["origin_kind"] == "operator_aligned" and ok["origin_x"] == t0 + 30 and ok["time_basis"] == "source_timestamp"
