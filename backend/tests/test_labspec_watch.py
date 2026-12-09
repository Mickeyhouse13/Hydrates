"""LabSpec 6 watch folder: new auto-saved exports become live spectra and, while a run records, Raman evidence of that run."""
from __future__ import annotations

import asyncio
import json
import os
import time

import pytest

from mh100_app import evidence_import as ei
from mh100_app import labspec_watch as lw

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
    lw._state.update({"latest": None, "events": [], "scan_error": None, "ls6": None})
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


@pytest.mark.asyncio
async def test_ls6_files_get_a_clear_notice_to_switch_to_txt(client, watch):
    await configure_folder(client, watch)
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 60})
    write(watch, "Forming Ice/water_01.l6s", b"LabSpec6\x00\x00binary")
    scan_twice()
    s = (await client.get("/api/labspec/status")).json()
    assert s["ls6_files"] == {"count": 1, "latest_name": "water_01.l6s"}
    notices = [e for e in s["events"] if e.get("code") == "ls6_format"]
    assert len(notices) == 1 and "Data format to TXT" in notices[0]["text"]
    assert s["latest"] is None
