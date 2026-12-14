"""Home mode: a run exported at the lab joins a separate workspace, with the same evidence, review, eligibility, fits and figures;
nothing in the workspace is ever replaced, and what cannot be added says why."""
from __future__ import annotations

import io
import json
import os
import pathlib
import socket
import subprocess
import sys
import time
import zipfile

import httpx
import pytest

from mh100_app import data_home
from mh100_app import home_workspace as hw
from mh100_app.api import configure
from mh100_app.protocol_api import configure as configure_protocols
from mh100_app.storage import Storage

from . import test_analysis_eligibility as te
from . import test_front_analysis as tfa
from .test_acceptance_baseline_run import _figure
from .test_onset import co2_run, watch  # noqa: F401  (watch is a fixture)
from .test_run_control import SIM, save_source
from .test_run_review import _run_with_spectra

ZIP = {"content-type": "application/zip"}
NOTE = "Frost ring at 3 o'clock; heater label B-7 (distinctive)"


async def export(client, watch, monkeypatch, other_run=None):
    """A reviewed baseline run with a note and a figure, exported. `other_run` adds a figure that also needs that run."""
    rid = await _run_with_spectra(client, watch, monkeypatch)
    sp = (await client.get(f"/api/run-review/runs/{rid}")).json()["spectra"]
    r = await client.post(f"/api/run-review/runs/{rid}/outcomes", json={
        "outcome": "hydrate onset", "verdict": "onset_confirmed", "reason": "3150 band rises and stays", "detection": "raman",
        "links": [{"kind": "spectrum", "id": sp[5]["id"]}], "onset_observation": sp[5]["id"], "last_negative_observation": sp[4]["id"],
        "confidence": "high", "method": "O-H band ratio"})
    assert r.status_code == 200, r.text
    assert (await client.post(f"/api/portal/runs/{rid}/notes", json={"text": NOTE, "request_id": f"n-{rid}"})).status_code in (200, 201)
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "done"})).status_code == 200
    fig = (await _figure(client, rid, f"f-{rid}")).json()["figure"]
    if other_run:
        r = await client.post(f"/api/portal/runs/{rid}/figures", json={"request_id": f"g-{rid}", "spec": {"title": "Both", "series": [
            {"run": k, "field": "rail_temperature_c", "offset_s": 0} for k in (rid, other_run)]}})
        assert r.status_code in (200, 201), r.text
    return rid, fig, (await client.get(f"/api/portal/runs/{rid}/package")).content


def at_home(monkeypatch, bus, folder) -> Storage:
    """From here on the app is the one at home, with its own empty workspace."""
    monkeypatch.setenv("MH100_HOME", "1")
    home = Storage(folder)
    hw.prepare(home)
    configure(bus, home)
    configure_protocols(home)
    return home


async def open_package(client, content):
    return await client.post("/api/packages/reopen?filename=run.zip", content=content, headers=ZIP)


def repack(content: bytes, change: dict[str, bytes]) -> bytes:
    """The package with files replaced and its checksums made right again."""
    import hashlib
    z, out = zipfile.ZipFile(io.BytesIO(content)), io.BytesIO()
    man = json.loads(z.read("MH100_EXPERIMENT_MANIFEST.json"))
    man["run_package_sha256"] |= {n: hashlib.sha256(b).hexdigest() for n, b in change.items()}
    change = change | {"MH100_EXPERIMENT_MANIFEST.json": json.dumps(man).encode()}
    with zipfile.ZipFile(out, "w") as w:
        for n in z.namelist():
            w.writestr(n, change.get(n, z.read(n)))
    return out.getvalue()


def dump(storage) -> list[str]:
    return [line for line in storage.db.iterdump() if "home_package:" not in line]


@pytest.mark.asyncio
async def test_lab_run_joins_the_home_workspace_unchanged_and_work_is_saved_beside_it(client, bus, storage, watch, monkeypatch, tmp_path):
    rid, fig, package = await export(client, watch, monkeypatch)
    portal = f"/api/portal/runs/{rid}"
    async def seen():
        detail = (await client.get(portal)).json()["record"]
        return {"notes": [n["text"] for n in detail["annotations"]],
                "eligibility": (await client.get(f"{portal}/eligibility")).json()["analyses"],
                "onset": (await client.get(f"/api/onset/runs/{rid}")).json()["final"],
                "samples": (await client.get(f"{portal}/telemetry")).json()["samples"],
                "review": (await client.get(f"/api/run-review/runs/{rid}")).json()["outcomes"],
                "header": detail["header"], "protocol": detail["summary"]["protocol"],
                "setup": {k: v for k, v in detail["summary"]["setup"].items() if k != "active_revision"}}
    lab = await seen()
    lab_rows = dump(storage)

    home = at_home(monkeypatch, bus, tmp_path / "home")
    assert (await client.get(portal)).status_code == 404                               # nothing shared with the lab
    up = await open_package(client, package)
    assert up.status_code == 201 and up.json()["workspace"]["status"] == "added", up.text
    pid = up.json()["package"]["id"]
    assert up.json()["package"]["home"]["added"] and up.json()["package"]["home"]["run_id"] == rid
    here = await seen()
    for part in lab:
        assert here[part] == lab[part], part
    assert NOTE in here["notes"]

    # the figure drawn again from its recipe gives the very data that was exported
    again = (await client.get(f"{portal}/figures/{fig['id']}")).json()
    assert again["matches_saved"] is True
    # new work is numbered apart from the lab's and kept beside the originals
    second = (await _figure(client, rid, "home-1")).json()["figure"]
    assert second["id"] > hw.HOME_NUMBERS
    unpacked = tmp_path / "home" / "reopened_packages" / pid
    z = zipfile.ZipFile(io.BytesIO(package))
    assert all((unpacked / n).read_bytes() == z.read(n) for n in z.namelist())
    check = (await client.get(f"/api/packages/{pid}/check")).json()
    assert check["originals"] > 0 and not check["changed"] and not check["eligibility_differs"]
    # a review made at home extends the history; it does not count as a changed original
    sp = (await client.get(f"/api/run-review/runs/{rid}")).json()["spectra"]
    r = await client.post(f"/api/run-review/runs/{rid}/outcomes", json={"outcome": "hydrate onset", "verdict": "inconclusive", "category": "ambiguous_spectra", "reason": "second look at home",
                                                                        "links": [{"kind": "spectrum", "id": sp[2]["id"]}]})
    assert r.status_code == 200, r.text
    check = (await client.get(f"/api/packages/{pid}/check")).json()
    assert check["reviewed_here"] == ["outcome_reviews.json"] and not check["changed"]
    # a changed original is named
    original = home._exp_dir(json.loads(z.read(hw.RECORD))["experiment_id"]) / sp[0]["id"]
    original.write_bytes(original.read_bytes() + b"0")
    assert (await client.get(f"/api/packages/{pid}/check")).json()["changed"] == [sp[0]["id"]]
    assert dump(storage) == lab_rows                                                      # the lab record never noticed


@pytest.mark.asyncio
async def test_again_conflicting_missing_and_damaged_packages_say_so_and_change_nothing(client, bus, watch, monkeypatch, tmp_path):
    await save_source(client, SIM)
    other = await co2_run(client, "other", {"id": "cap-2"})
    await _figure(client, other, "wait-for-samples")
    assert (await client.post(f"/api/lab-runs/{other}/finish", json={"final_notes": "x"})).status_code == 200
    rid, _fig, package = await export(client, watch, monkeypatch, other_run=other)
    second_export = (await client.get(f"/api/portal/runs/{rid}/package")).content
    others = await client.get(f"/api/portal/runs/{other}/package")                        # a run with no evidence file exports too
    assert others.status_code == 200, others.text
    z = zipfile.ZipFile(io.BytesIO(package))
    assert [(d["title"], d["run_id"], d["present_at_export"]) for d in json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))["dependencies"]] \
        == [("Both", other, True)]

    home = at_home(monkeypatch, bus, tmp_path / "home")
    # damaged: refused before anything becomes visible, whichever file was hit
    run_json = z.getinfo("run/run.json")
    cut = bytearray(package)
    for i in range(40):
        cut[run_json.header_offset + 60 + i] ^= 0xFF
    changed, out = io.BytesIO(), {n: z.read(n) for n in z.namelist()}
    out["run/run.json"] += b" "
    with zipfile.ZipFile(changed, "w") as w:
        for n, b in out.items():
            w.writestr(n, b)
    for content, code in ((bytes(cut), "damaged"), (package[:len(package) // 2], "not_a_zip"), (changed.getvalue(), "integrity_failed")):
        r = await open_package(client, content)
        assert r.status_code == 422 and r.json()["code"] == code, r.text
    assert (await client.get("/api/packages")).json()["packages"] == [] and (await client.get("/api/portal/runs")).json()["runs"] == []

    # missing dependency: the run is added, the figure that needs another run says which
    r = (await open_package(client, package)).json()
    assert r["workspace"]["status"] == "added"
    assert [(d["run_id"], d["in_workspace"]) for d in r["package"]["home"]["dependencies"]] == [(other, False)]
    figures = {f["spec"]["title"]: f["id"] for f in (await client.get(f"/api/portal/runs/{rid}/figures")).json()["figures"]}
    both = (await client.get(f"/api/portal/runs/{rid}/figures/{figures['Both']}")).json()
    assert other in json.dumps(both.get("error") or both)

    # the same package, and the same run exported once more: already here
    before = dump(home)
    assert (await open_package(client, package)).json()["workspace"]["status"] == "already"
    assert (await open_package(client, second_export)).json()["workspace"]["status"] == "already"
    # the same run id with a different record: not added, still readable, and the one in the workspace is untouched
    rec = json.loads(z.read(hw.RECORD))
    rec["tables"]["experiments"][0]["title"] = "Another run with this id"
    r = await open_package(client, repack(package, {hw.RECORD: json.dumps(rec).encode()}))
    assert r.json()["workspace"]["status"] == "conflict" and rid in r.json()["workspace"]["message"]
    assert r.json()["package"]["run"]["run_id"] == rid and not r.json()["package"]["home"]["added"]
    # a record that reaches outside its own run is not taken in
    rec["tables"]["experiments"][0]["id"] = rec["experiment_id"] = "../../elsewhere"
    assert (await open_package(client, repack(package, {hw.RECORD: json.dumps(rec).encode()}))).json()["workspace"]["status"] == "not_portable"
    assert dump(home) == before
    assert not list((tmp_path / "home").glob(".adding-*"))
    # a package from a newer version of the app
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json")) | {"format_version": 99}
    r = await open_package(client, repack(package, {"run/MH100_RUN_PACKAGE_MANIFEST.json": json.dumps(man).encode()}))
    assert r.json()["code"] == "newer_package"
    # once the missing run's own package is opened too, the figure is drawn again
    assert (await open_package(client, others.content)).json()["workspace"]["status"] == "added"
    assert (await client.get(f"/api/portal/runs/{rid}/figures/{figures['Both']}")).json()["matches_saved"] is True


CASES = {"confirmed onset bracket": te.test_confirmed_onset_bracket_and_the_three_results_judged_independently,
         "reviewed no onset": te.test_reviewed_no_onset_is_right_censored_at_its_evidence,
         "rejected candidate with frost": te.test_rejected_candidate_with_frost_is_not_censored_until_a_separate_outcome,
         "declared pressure only": te.test_declared_pressure_only_keeps_the_onset_but_not_measured_subcooling,
         "pressure lost in the window": te.test_losing_valid_pressure_inside_the_analysis_window_is_caught,
         "front fit, calibration missing": lambda c, _w, _m: tfa.test_uncalibrated_analysis_can_be_saved_and_exports_pixels_only(c, None),
         "simulated run": None}


@pytest.mark.asyncio
@pytest.mark.parametrize("case", CASES)
async def test_every_kind_of_run_keeps_its_verdicts_at_home(case, client, bus, watch, monkeypatch, tmp_path):
    """Each run the lab-side test leaves behind is taken home: same verdicts, codes, reasons, fits and marks."""
    if CASES[case]:
        await CASES[case](client, watch, monkeypatch)
    else:
        await save_source(client, SIM)
        await _figure(client, await co2_run(client, "sim", {"id": "cap-s"}), "s")
    taken = {}
    for row in (await client.get("/api/portal/runs")).json()["runs"]:
        key = row["key"]
        await client.post(f"/api/lab-runs/{key}/finish", json={"final_notes": "x"})
        package = await client.get(f"/api/portal/runs/{key}/package")
        assert package.status_code == 200, package.text
        taken[key] = (package.content, await everything(client, key))
    assert taken
    at_home(monkeypatch, bus, tmp_path / "home")
    for key, (package, _lab) in taken.items():
        r = await open_package(client, package)
        assert r.json().get("workspace", {}).get("status") == "added", r.text
    for key, (_p, lab) in taken.items():
        assert await everything(client, key) == lab


async def everything(client, key) -> dict:
    out = {"eligibility": (await client.get(f"/api/portal/runs/{key}/eligibility")).json()}
    for name, url in (("fits", "front-analyses"), ("evidence", "evidence"), ("figures", "figures"), ("timeline", "timeline")):
        r = await client.get(f"/api/portal/runs/{key}/{url}")
        out[name] = (r.status_code, r.json())
    return out


@pytest.mark.asyncio
async def test_lab_computer_never_adds_a_package_to_its_record(client, storage, watch, monkeypatch):
    rid, _fig, package = await export(client, watch, monkeypatch)
    before = dump(storage)
    r = (await open_package(client, package)).json()
    assert r["workspace"] is None and r["package"]["home"] is None and dump(storage) == before
    assert (await client.get(f"/api/packages/{r['package']['id']}/check")).status_code == 404


def test_home_mode_never_opens_the_lab_record(monkeypatch):
    monkeypatch.setenv("MH100_HOME", "1")
    monkeypatch.delenv("MH100_DATA_DIR", raising=False)
    assert pathlib.Path(data_home.data_dir()) == data_home.HOME_DATA
    monkeypatch.setenv("MH100_DATA_DIR", str(data_home.LAB_DATA))
    with pytest.raises(data_home.FolderInUse):
        data_home.data_dir()


class HomeApp:
    """The app started the way the Lab Controller starts it at home, as its own process."""

    def __init__(self, folder: pathlib.Path):
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        # a lab's instrument settings left in the environment must not matter
        env = {**os.environ, "MH100_HOME": "1", "MH100_DATA_DIR": str(folder), "MH100_MODE": "SIMULATION", "MH100_LIVE_PHD_PORT": "COM3",
               "PYTHONPATH": os.pathsep.join([str(data_home.REPO / "src"), str(data_home.REPO / "backend")])}
        env.pop("MH100_API_KEY", None)
        self.url = f"http://127.0.0.1:{port}"
        self.log = open(folder.parent / "home.log", "a")
        self.process = subprocess.Popen([sys.executable, "-m", "uvicorn", "mh100_app.main:app", "--host", "127.0.0.1", "--port", str(port)],
                                        env=env, stdout=self.log, stderr=self.log)

    def __enter__(self) -> httpx.Client:
        client = httpx.Client(base_url=self.url, timeout=60, trust_env=False)
        for _ in range(300):
            try:
                client.get("/api/mode")
                return client
            except httpx.TransportError:
                assert self.process.poll() is None, "the home app stopped"
                time.sleep(0.2)
        raise AssertionError("the home app did not start")

    def __exit__(self, *_):
        self.process.terminate()
        self.process.wait(20)
        self.log.close()


@pytest.mark.asyncio
async def test_acceptance_home_process_opens_the_run_and_keeps_both_figures_over_a_restart(client, watch, tmp_path):
    with pytest.MonkeyPatch.context() as lab_only:                     # the stand-in reactor pressure exists only while the run is reviewed
        rid, fig, package = await export(client, watch, lab_only)
    lab = (await client.get(f"/api/portal/runs/{rid}/eligibility")).json()["analyses"]
    folder = tmp_path / "workspace"
    with HomeApp(folder) as home:
        assert home.get("/api/mode").json()["home"] is True
        assert home.get("/api/lab/instruments").json() == {"bridged": False, "instruments": {}}
        assert home.post("/api/packages/reopen?filename=run.zip", content=package, headers=ZIP).json()["workspace"]["status"] == "added"
        assert home.get(f"/api/portal/runs/{rid}/eligibility").json()["analyses"] == lab
        second = home.post(f"/api/portal/runs/{rid}/figures", json={"request_id": "home", "spec": {"title": "Made at home", "series": [
            {"run": rid, "field": "rail_temperature_c", "offset_s": 5}]}}).json()["figure"]
        r = home.post("/api/lab-runs", json={"template_id": "isothermal_hold", "name": "x", "params": {}, "request_id": "r"})
        assert r.status_code >= 400                                                        # home mode records no runs
    with HomeApp(folder) as home:
        for f in (fig, second):
            assert home.get(f"/api/portal/runs/{rid}/figures/{f['id']}").json()["matches_saved"] is True
        assert home.post("/api/packages/reopen", content=package, headers=ZIP).json()["workspace"]["status"] == "already"
