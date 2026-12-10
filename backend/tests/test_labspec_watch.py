"""LabSpec 6 watch folder: new auto-saved exports become live spectra and, while a run records, Raman evidence of that run."""
from __future__ import annotations

import asyncio
import json
import os
import time

import numpy as np
import pytest

from mh100_app import evidence_import as ei
from mh100_app import labspec_watch as lw

from . import ls6_fixtures as ls6f
from .test_portal_api import SIM, ready_run, save_source

AXIS = [100.0 + i * 2.5 for i in range(400)]


def single_txt(peak=1000.0) -> bytes:
    return "".join(f"{x}\t{100 + 900 * (abs(x - peak) < 5):g}\n" for x in AXIS).encode()


def array_txt(positions=(-200, -180, -160)) -> bytes:
    rows = ["\t" + "\t".join(f"{x:g}" for x in AXIS)]
    rows += [f"{p}\t" + "\t".join(str(150 + k + i) for i in range(len(AXIS))) for k, p in enumerate(positions)]
    return ("\n".join(rows) + "\n").encode()


def write(folder, rel, raw, age_s=5.0):
    p = folder / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(raw)
    t = time.time() - age_s
    os.utime(p, (t, t))
    return p


def scan_twice():
    lw.scan_once()            # first sight: wait until size and time have stopped changing
    lw.scan_once()


@pytest.fixture
def watch(tmp_path, monkeypatch):
    monkeypatch.setenv("MH100_LABSPEC_SETTINGS", str(tmp_path / "no-labspec-here.bin"))   # never this PC's real LabSpec
    lw.configure(tmp_path / "data")
    lw._state.update({"latest": None, "latest_image": None, "events": [], "scan_error": None, "format_seen": None})
    lw._pending.clear()
    folder = tmp_path / "LabSpec Data"
    folder.mkdir()
    return folder


async def configure_folder(client, folder, **kw):
    return await client.post("/api/labspec/config", json={"folder": str(folder), "units_cm1_confirmed": True, **kw})


async def running_run(client):
    await save_source(client, SIM)
    rid = await ready_run(client, "lw1")
    run = (await client.post(f"/api/lab-runs/{rid}/start")).json()["run"]
    await asyncio.sleep(0.3)
    return rid, run["experiment_id"]


# -- parser -------------------------------------------------------------------------------------------------

def test_array_export_parses_one_spectrum_per_row():
    p = ei.parse_labspec_export(array_txt())
    assert p["layout"] == "array" and p["n_spectra"] == 3 and p["n_points"] == len(AXIS)
    assert [s["position"] for s in p["spectra"]] == [-200, -180, -160]
    assert p["spectra"][1]["y"][0] == 151


def test_single_export_still_parses_and_manual_import_explains_scans():
    assert ei.parse_labspec_export(single_txt())["layout"] == "single"
    with pytest.raises(ei.ImportError_) as e:
        ei.parse_labspec_text(array_txt())
    assert e.value.code == "array_export" and "3 spectra" in e.value.message


def test_ragged_array_row_is_rejected():
    raw = array_txt().decode().splitlines()
    raw[2] = raw[2].rsplit("\t", 1)[0]
    with pytest.raises(ei.ImportError_) as e:
        ei.parse_labspec_array(("\n".join(raw)).encode())
    assert e.value.code == "wrong_column_count"


# -- configuration -------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_status_is_not_connected_until_a_folder_is_set(client, watch):
    s = (await client.get("/api/labspec/status")).json()
    assert s["state"] == "not_configured" and s["latest"] is None


@pytest.mark.asyncio
async def test_config_needs_an_existing_folder_and_the_units_confirmed(client, watch, tmp_path):
    r = await client.post("/api/labspec/config", json={"folder": str(tmp_path / "nope"), "units_cm1_confirmed": True})
    assert r.status_code == 422 and r.json()["code"] == "folder_not_found"
    r = await client.post("/api/labspec/config", json={"folder": str(watch)})
    assert r.status_code == 422 and r.json()["code"] == "units_not_confirmed"
    r = await configure_folder(client, watch)
    assert r.status_code == 200 and r.json()["state"] == "watching" and r.json()["folder"] == str(watch)


# -- watching -----------------------------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_old_files_are_ignored_and_new_ones_are_shown_without_a_run(client, watch):
    old = write(watch, "Project/Sample/old.txt", single_txt(), age_s=3600)
    await configure_folder(client, watch)
    cfg = lw.load_config()
    cfg["since_unix"] = time.time() - 60          # watching began a minute ago
    lw._save_config(cfg)
    write(watch, "Project/Sample/Site/new.txt", single_txt(peak=800))
    scan_twice()
    s = (await client.get("/api/labspec/status")).json()
    assert s["latest"]["name"] == "new.txt" and s["latest"]["saved"] is None and s["saving_to"] is None
    rec = s["latest_received"]
    assert rec["kind"] == "spectrum" and rec["name"] == "new.txt" and rec["attached_to"] is None and rec["not_saved_reason"] == "no_run"
    assert any("not saved (no run is recording)" in e["text"] for e in s["events"])
    assert not any(e.get("file") == str(old) for e in s["events"])
    latest = (await client.get("/api/labspec/latest")).json()["latest"]
    assert len(latest["x"]) == len(AXIS) and max(latest["y"]) == 1000


@pytest.mark.asyncio
async def test_a_file_still_being_written_is_not_read_yet(client, watch):
    await configure_folder(client, watch)
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 60})
    write(watch, "fresh.txt", single_txt(), age_s=0)
    lw.scan_once()
    assert lw._state["latest"] is None
    s = (await client.get("/api/labspec/status")).json()
    assert [p["name"] for p in s["pending_files"]] == ["fresh.txt"] and s["latest_received"] is None   # seen, not read yet


@pytest.mark.asyncio
async def test_scan_saves_every_spectrum_to_the_recording_run_once(client, storage, watch):
    rid, eid = await running_run(client)
    await configure_folder(client, watch)
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 60})
    src = write(watch, "Project/Sample/Site/depth_01.txt", array_txt())
    for _ in range(2):        # as the server does: the run is looked up here, the folder is read in a worker thread
        await asyncio.to_thread(lw.scan_once, lw._recording_run())
    st = (await client.get("/api/labspec/status")).json()
    assert st["saving_to"]["run_id"] == rid
    assert st["latest"]["saved"]["run_id"] == rid and len(st["latest"]["saved"]["evidence_ids"]) == 3
    assert st["latest_received"]["attached_to"]["run_id"] == rid and st["latest_received"]["not_saved_reason"] is None
    assert st["pending_files"] == []
    ev = (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"]
    spectra = [e for e in ev if e["kind"] == "raman"]
    assert len(spectra) == 3 and all(e["origin"] == "import" and e["run_id"] == rid for e in spectra)
    assert all(e["acquisition_timestamp_source"] == "labspec_file_written" for e in spectra)
    assert "position -180" in spectra[1]["sample_location"]
    meta = json.loads((storage._exp_dir(eid) / "raman" / spectra[0]["file"].split("/")[1].replace(".csv", ".json")).read_text())
    assert meta["units_assumed"] is True and "cm-1" in meta["units_basis"] and meta["labspec"]["scan"]["count"] == 3
    originals = [p for p in (storage._exp_dir(eid) / "raman").iterdir() if ".original." in p.name]
    assert len(originals) == 1 and originals[0].read_bytes() == src.read_bytes()
    # the same file again (e.g. after a restart that lost the seen list) does not duplicate the record
    lw._seen_path().unlink()
    scan_twice()
    assert len([e for e in (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"] if e["kind"] == "raman"]) == 3


@pytest.mark.asyncio
async def test_map_profiles_and_unreadable_files_are_skipped_with_a_reason(client, watch):
    await configure_folder(client, watch)
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 60})
    write(watch, "Blue map.txt", "".join(f"{-1000 + i * 51:g}\t{i}\n" for i in range(50)).encode())
    write(watch, "broken.txt", b"\tabc\tdef\tghi\tjkl\n1\t2\t3\t4\t5\n")
    scan_twice()
    events = {e["file"].split(os.sep)[-1]: e for e in lw._state["events"] if e.get("file")}
    assert events["Blue map.txt"]["code"] == "not_a_spectrum"
    assert events["broken.txt"]["kind"] == "skipped"
    assert lw._state["latest"] is None


@pytest.mark.asyncio
async def test_turning_watching_off_stops_reading(client, watch):
    await configure_folder(client, watch, enabled=False)
    write(watch, "x.txt", single_txt())
    scan_twice()
    assert (await client.get("/api/labspec/status")).json()["state"] == "off" and lw._state["latest"] is None


# -- set up from LabSpec's own settings ------------------------------------------------------------------------

def fake_settings(tmp_path, folder) -> str:
    """Laid out like LabSpec 6's OLLabSpec.bin: binary header, then the Auto save folder as a UTF-16 path, then recent files."""
    p = tmp_path / "OLLabSpec.bin"
    p.write_bytes(b"\x00\x01\x02)" * 200 + str(folder).encode("utf-16-le") + b"\x00\x00" * 40
                  + (str(folder) + r"\Old\x_01.l6s").encode("utf-16-le") + b"\x00" * 64)
    return str(p)


@pytest.mark.skipif(os.name != "nt", reason="LabSpec 6 settings hold Windows paths")
@pytest.mark.asyncio
async def test_detects_labspecs_auto_save_folder_and_sets_itself_up(client, watch, tmp_path, monkeypatch):
    monkeypatch.setenv("MH100_LABSPEC_SETTINGS", fake_settings(tmp_path, watch))
    assert (await client.get("/api/labspec/detect")).json()["detected"]["folder"] == str(watch)
    assert lw.auto_configure() is True
    s = (await client.get("/api/labspec/status")).json()
    assert s["state"] == "watching" and s["folder"] == str(watch) and s["source"] == "labspec_settings" and s["units_cm1_confirmed"]
    assert lw.auto_configure() is False                     # nothing changed


def test_the_watch_never_takes_labspecs_folder_on_its_own():
    assert lw.AUTO_CONFIGURE is False       # LabSpec is shared: its last-saved folder may be another user's


@pytest.mark.skipif(os.name != "nt", reason="LabSpec 6 settings hold Windows paths")
@pytest.mark.asyncio
async def test_an_operator_chosen_folder_is_never_overridden(client, watch, tmp_path, monkeypatch):
    other = tmp_path / "Elsewhere"
    other.mkdir()
    await configure_folder(client, other)
    monkeypatch.setenv("MH100_LABSPEC_SETTINGS", fake_settings(tmp_path, watch))
    assert lw.auto_configure() is False
    assert lw.load_config()["folder"] == str(other)


@pytest.mark.asyncio
async def test_no_labspec_means_nothing_is_set(client, watch):
    assert lw.detect_autosave_folder() is None and lw.auto_configure() is False
    assert (await client.get("/api/labspec/status")).json()["state"] == "not_configured"


# -- LabSpec's own LS6 format, and camera images ----------------------------------------------------------------

@pytest.mark.asyncio
async def test_an_unreadable_ls6_file_is_skipped_with_the_reason(client, watch):
    await configure_folder(client, watch)
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 60})
    write(watch, "Forming Ice/water_01.l6s", b"LabSpec6\x00\x00binary")
    scan_twice()
    s = (await client.get("/api/labspec/status")).json()
    skipped = [e for e in s["events"] if e.get("code") == "ls6_unreadable"]
    assert len(skipped) == 1 and "no spectral axis" in skipped[0]["text"]
    assert s["latest"] is None and s["format_seen"] is None


@pytest.mark.asyncio
async def test_an_ls6_depth_scan_is_saved_with_its_unit_axis_and_a_time_per_point(client, storage, watch):
    rid, eid = await running_run(client)
    await configure_folder(client, watch)
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 600})
    x = ls6f.axis()
    Y = np.vstack([100 + 50 * k + 900 * np.exp(-((x - 1285) / 3) ** 2) for k in range(4)])
    write(watch, "Proj/Sample/Site/Z scan_01.l6m", ls6f.spectra_file(x, Y, [-30, -20, -10, 0], full_time="02:00"), age_s=30)
    for _ in range(2):
        await asyncio.to_thread(lw.scan_once, lw._recording_run())
    s = (await client.get("/api/labspec/status")).json()
    assert s["format_seen"]["format"] == "LS6" and s["format_seen"]["name"] == "Z scan_01.l6m"
    assert s["latest"]["position_unit"] == "um" and s["latest"]["position_axis"] == "Z" and len(s["latest"]["saved"]["evidence_ids"]) == 4
    ev = [e for e in (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"] if e["kind"] == "raman"]
    assert len(ev) == 4 and "Z -20 µm" in ev[1]["sample_location"]
    assert {e["acquisition_timestamp_source"] for e in ev} == {"labspec_start_plus_full_time"}
    metas = sorted((json.loads(p.read_text()) for p in (storage._exp_dir(eid) / "raman").glob("*.json")), key=lambda m: m["labspec"]["scan"]["index"])
    assert [m["acquired_unix_s"] - metas[0]["acquired_unix_s"] for m in metas] == [0.0, 30.0, 60.0, 90.0]
    assert metas[0]["units_stated"] is True and metas[0]["labspec"]["format"] == "LS6" and metas[0]["labspec"]["scan"]["position_unit"] == "um"
    assert len({m["labspec"]["scan"]["scan_id"] for m in metas}) == 1
    assert any(p.name.endswith(".original.l6m") for p in (storage._exp_dir(eid) / "raman").iterdir())


@pytest.mark.asyncio
async def test_a_camera_image_is_saved_with_its_spectrum_and_shown_live(client, storage, watch):
    rid, eid = await running_run(client)
    await configure_folder(client, watch)
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 600})
    x = ls6f.axis()
    write(watch, "Site/spot_01.l6s", ls6f.spectra_file(x, 100 + np.sin(x)), age_s=20)
    raw, rgb = ls6f.image_file(40, 30)
    write(watch, "Site/spot_01.l6v", raw, age_s=20)
    for _ in range(2):
        await asyncio.to_thread(lw.scan_once, lw._recording_run())
    s = (await client.get("/api/labspec/status")).json()
    assert s["latest_image"]["name"] == "spot_01.l6v" and s["latest_image"]["width_px"] == 40 and "png" not in s["latest_image"]
    r = await client.get("/api/labspec/latest-image")
    assert r.status_code == 200 and r.headers["content-type"] == "image/png" and r.content.startswith(b"\x89PNG")
    images = [e for e in (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"] if e["kind"] == "image"]
    assert len(images) == 1
    meta = json.loads((storage._exp_dir(eid) / images[0]["file"]).with_suffix(".json").read_text())
    spectrum = s["latest"]["saved"]["evidence_ids"][0]
    assert meta["linked_spectrum"] == spectrum and meta["frame_metadata"]["um_per_px"] > 0 and meta["labspec"]["format"] == "LS6"


@pytest.mark.asyncio
async def test_files_already_in_the_folder_can_be_imported_into_a_run_once(client, storage, watch):
    rid, eid = await running_run(client)
    await configure_folder(client, watch)            # watching starts now: these files are older and are not read on their own
    x = ls6f.axis()
    write(watch, "old_01.l6s", ls6f.spectra_file(x, 100 + np.cos(x)), age_s=3600)
    write(watch, "old_02.txt", single_txt(), age_s=3600)
    scan_twice()
    assert lw._state["latest"] is None
    r = (await client.post("/api/labspec/import-existing", json={"run": rid})).json()
    assert r["files"] == 2 and r["saved"] == 2 and r["run_id"] == rid
    again = (await client.post("/api/labspec/import-existing", json={})).json()       # the recording run; nothing duplicated
    assert again["run_id"] == rid
    assert len([e for e in (await client.get(f"/api/portal/runs/{rid}/evidence")).json()["evidence"] if e["kind"] == "raman"]) == 2
    assert (await client.post("/api/labspec/import-existing", json={"run": "nope"})).status_code == 404
