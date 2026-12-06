"""Experimental Portal acceptance E2E (Step 3), driven through the normal UI of the BUILT dashboard.

A simulated run finished in Run Control -> portal; B imported-data review reopened after a source switch; C legacy record and a run
with missing evidence, highlight links; D stored microscope / Raman evidence with no instrument connection (LIVE mode, nothing attached).
Isolated stack per test, demo fixtures only. Runs only where the browser workflow is enabled.
"""
from __future__ import annotations

import io
import json
import os
import re
import time
import zipfile
from pathlib import Path

import pytest

from .test_instrument_setup_e2e import Stack
from .test_run_control_e2e import (  # noqa: F401  (fixtures + shared helpers)
    _launch, api, complete_checklist, create_run, goto_protocols, page, save_csv, save_sim, stack)

pytestmark = pytest.mark.browser

CAPTURE_WALL = 1_800_000_000.0      # 2027-01-15T08:00:00Z


def finish_via_ui(page):
    page.get_by_role("button", name="Finish run").click()
    page.get_by_test_id("run-status").get_by_text("ended").wait_for(timeout=15000)


def open_portal(page, rid):
    page.get_by_test_id("open-portal").click()
    page.wait_for_url(re.compile(rf"/experiments/{rid}$"))
    page.get_by_test_id("run-detail").wait_for(timeout=15000)


def add_evidence_files(data_dir: Path, eid: str):
    """Existing evidence on disk, exactly as the capture endpoints write it (plus one hardware-synchronized spectrum)."""
    import numpy as np
    from mh100_app.storage import Storage
    st = Storage(data_dir)
    cap = {"t_s": 12.5, "capture_wall_unix_s": CAPTURE_WALL, "clock_basis": "host_monotonic_poll_not_camera_exposure_trigger",
           "mode": "SIMULATION", "experiment_id": eid, "requested_by": "operator_explicit_click"}
    img = st.save_image_evidence(eid, (np.arange(64 * 64).reshape(64, 64) % 255).astype(np.uint8),
                                 {"source": "fixture-microscope", "kind": "measured", "file_mtime_unix_s": CAPTURE_WALL - 10}, cap)
    spec = {"x_cm1": [float(x) for x in range(2800, 2900, 5)], "y": [float(abs(x - 2850)) for x in range(2800, 2900, 5)],
            "kind": "measured", "source": "fixture-raman", "source_file_mtime_unix_s": CAPTURE_WALL - 5,
            "timestamp_source": "host_poll_relative_and_file_mtime_not_hardware_trigger"}
    st.save_raman_evidence(eid, spec, {**cap, "t_s": 13.5})
    hw = st.save_raman_evidence(eid, spec, {**cap, "t_s": 14.5})
    meta = st._exp_dir(eid) / hw["metadata"]
    m = json.loads(meta.read_text())
    m.update({"hardware_synchronized": True, "clock_basis": "hardware_trigger", "requested_by": "hardware_sync",
              "acquired_unix_s": CAPTURE_WALL - 2, "acquisition_timestamp_source": "instrument_clock"})
    meta.write_text(json.dumps(m))
    return img, hw


def test_a_simulated_run_to_portal_with_notes_flags_and_package(page, stack, tmp_path):
    rev = save_sim(page)
    goto_protocols(page)
    rid = create_run(page, "Portal sim run")
    complete_checklist(page)
    page.get_by_role("button", name="Start", exact=True).click()
    page.get_by_test_id("run-status").get_by_text("running").wait_for(timeout=10000)
    time.sleep(4)
    page.get_by_label("Operator note (added to the run log)").fill("bubble seen at inlet")
    page.get_by_test_id("add-note").click()
    page.get_by_test_id("log-note").wait_for()
    finish_via_ui(page)
    eid = page.get_by_test_id("run-experiment-id").inner_text()

    open_portal(page, rid)
    assert page.get_by_test_id("portal-run-id").inner_text().lower() == f"run {rid}"
    assert page.get_by_test_id("portal-revision").inner_text().lower() == f"setup revision {rev}"
    assert page.get_by_test_id("portal-source").inner_text().lower() == "simulation"
    assert page.get_by_test_id("portal-status").inner_text().lower() == "ended"
    assert eid in page.get_by_test_id("portal-experiment-id").inner_text()
    # the list keeps the row selected, with the canonical run id
    assert page.get_by_test_id(f"experiment-row-{eid}").get_attribute("aria-current") == "true"
    # summary: protocol snapshot, setup, timing, recorded metadata
    assert "B" in page.get_by_test_id("summary-protocol").inner_text() and page.get_by_test_id("summary-steps").is_visible()
    assert page.get_by_test_id("summary-revision").inner_text() == f"Revision {rev}"
    assert page.get_by_test_id("summary-gas").inner_text() == "CH4" and page.get_by_test_id("summary-capillary").inner_text()
    assert page.get_by_test_id("summary-started").inner_text() != "Not recorded" and page.get_by_test_id("summary-ended").inner_text() != "Not recorded"
    if os.environ.get("MH100_SCREENSHOT_DIR"):
        pass                                        # the screenshot is taken after telemetry and notes are visible (below)

    # telemetry of the run window, bound revision only
    page.get_by_test_id("tab-telemetry").click()
    page.get_by_test_id("telemetry-tab").wait_for()
    page.get_by_test_id("portal-chart").wait_for()
    assert page.get_by_test_id("telemetry-source").inner_text().lower() == "simulation"
    assert page.get_by_test_id("telemetry-revision").inner_text().lower() == f"setup revision {rev}"
    assert "no source timestamps" in page.get_by_test_id("telemetry-time-label").inner_text().lower()
    assert page.get_by_test_id("telemetry-time-basis").inner_text().lower() == "elapsed time"
    assert "absolute" in page.get_by_test_id("telemetry-pressure-basis").inner_text().lower()
    tele = api(page, stack, f"/api/portal/runs/{rid}/telemetry")
    assert tele["available"] and tele["n_samples"] > 0 and tele["bound_revision"] == rev
    assert page.get_by_test_id("telemetry-count").inner_text().startswith(str(tele["n_samples"]))
    run = api(page, stack, f"/api/lab-runs/{rid}")["run"]
    assert all(s["t_run_s"] is not None and -0.01 <= s["t_run_s"] <= run["elapsed_s"] + 1 for s in tele["samples"])

    # event log, then a note and a flag that survive a reload and do not change the run status
    page.get_by_test_id("tab-log").click()
    for kind in ("created", "started", "note", "finished"):
        page.get_by_test_id(f"log-{kind}").first.wait_for()
    page.get_by_test_id("portal-note-input").fill("Reviewed: consistent with the simulated scenario")
    page.get_by_test_id("portal-add-note").click()
    page.get_by_test_id("log-review_note").wait_for()
    page.get_by_test_id("portal-flag-open").click()
    page.get_by_test_id("portal-flag-input").fill("No Raman spectrum saved at induction")
    page.get_by_test_id("portal-flag-submit").click()
    page.get_by_test_id("log-review_flag").wait_for()
    page.get_by_test_id("portal-needs-review").wait_for()
    assert page.get_by_test_id("portal-status").inner_text().lower() == "ended"
    if os.environ.get("MH100_SCREENSHOT_DIR"):
        page.get_by_test_id("tab-telemetry").click()
        page.get_by_test_id("portal-chart").wait_for()
        page.set_viewport_size({"width": 1440, "height": 1500})
        time.sleep(0.5)
        page.screenshot(path=str(Path(os.environ["MH100_SCREENSHOT_DIR"]) / "portal_run_detail.png"))
        page.set_viewport_size({"width": 1440, "height": 1000})
        page.get_by_test_id("tab-log").click()
    page.reload()
    page.get_by_test_id("log-review_note").wait_for(timeout=15000)
    page.get_by_test_id("log-review_flag").wait_for()
    assert page.get_by_test_id("portal-needs-review").is_visible() and page.get_by_test_id("portal-status").inner_text().lower() == "ended"
    ann = api(page, stack, f"/api/portal/runs/{rid}")["record"]["annotations"]
    assert [a["kind"] for a in ann] == ["note", "flag"] and all(a["created_utc"] for a in ann)
    assert api(page, stack, f"/api/lab-runs/{rid}")["run"]["status"] == "ended"

    # the package: manifest + files
    with page.expect_download() as dl:
        page.get_by_test_id("download-package").click()
    path = dl.value.path()
    z = zipfile.ZipFile(path)
    assert dl.value.suggested_filename == f"MH100_run_{rid}_package.zip"
    names = set(z.namelist())
    assert {"run/MH100_RUN_PACKAGE_MANIFEST.json", "run/run.json", "run/timeline.json", "run/notes.json", "run/samples.csv",
            "MH100_EXPERIMENT_MANIFEST.json"} <= names
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert man["run_id"] == rid and man["experiment_id"] == eid and man["source"]["bound_revision"] == rev and man["protocol"]["id"] == "B"
    assert man["time_basis"]["kind"] == "elapsed" and man["needs_review"] is True and man["hardware_commands_issued"] is False
    assert len(json.loads(z.read("run/notes.json"))) == 2
    assert "evidence/telemetry.csv" in names and "evidence/telemetry_samples.jsonl" in names   # the recorded samples travel with the package too
    assert not page.errors


def test_b_imported_review_reopens_with_its_bound_revision_after_a_source_switch(page, stack):
    rev1 = save_csv(page)
    goto_protocols(page)
    rid = create_run(page, "Portal review")
    complete_checklist(page)
    page.get_by_role("button", name="Start review").click()
    page.get_by_test_id("run-status").get_by_text("running").wait_for(timeout=10000)
    finish_via_ui(page)
    # Instrument Setup moves on to another source
    r = page.request.post(f"{stack.url}/api/setup/config", data={"mode": "SIMULATION"})
    assert r.status == 200 and r.json()["revision"] > rev1
    rev2 = r.json()["revision"]

    page.goto(f"{stack.url}/experiments/{rid}?tab=summary")                 # reopened directly, not through Run Control
    page.get_by_test_id("run-detail").wait_for(timeout=20000)
    assert page.get_by_test_id("portal-run-id").inner_text().lower() == f"run {rid}"
    assert page.get_by_test_id("portal-revision").inner_text().lower() == f"setup revision {rev1}"
    assert "imported data" in page.get_by_test_id("portal-source").inner_text().lower()
    assert page.get_by_test_id("summary-revision").inner_text() == f"Revision {rev1}"
    assert f"revision {rev2}" in page.get_by_test_id("differs-from-current").inner_text().lower()
    assert f"revision {rev1}" in page.get_by_test_id("differs-from-current").inner_text().lower()
    assert "4 imported samples" in page.get_by_test_id("review-summary-text").inner_text()
    assert "2026-03-02 10:00:00" in page.get_by_test_id("review-summary-text").inner_text()
    page.get_by_test_id("tab-telemetry").click()
    page.get_by_test_id("telemetry-table").wait_for()
    assert page.get_by_test_id("telemetry-source").inner_text().lower().startswith("imported data")
    assert page.get_by_test_id("telemetry-revision").inner_text().lower() == f"setup revision {rev1}"
    assert "original source timestamps" in page.get_by_test_id("telemetry-time-label").inner_text().lower()
    table = page.get_by_test_id("telemetry-table").inner_text()
    assert "2026-03-02T10:00:00" in table and "2026-03-02T10:01:30" in table          # original timestamps, not run time
    assert page.get_by_test_id("telemetry-count").inner_text().startswith("4 samples")

    z = zipfile.ZipFile(io.BytesIO(page.request.get(f"{stack.url}/api/portal/runs/{rid}/package").body()))
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert man["source"]["bound_revision"] == rev1 and man["source"]["mode"] == "CSV_IMPORT" and man["time_basis"]["kind"] == "source_timestamp"
    assert man["review_summary"]["available"] and man["review_summary"]["n_samples"] == 4
    csv_text = z.read("run/samples.csv").decode()
    assert "2026-03-02T10:00:00" in csv_text and "2026-03-02T10:01:30" in csv_text
    assert api(page, stack, "/api/setup/active")["active"]["revision"] == rev2            # nothing was switched back
    assert not page.errors


def test_c_legacy_record_missing_evidence_and_highlight_links(page, stack):
    # a legacy experiment: recorded telemetry, no run context
    created = page.request.post(f"{stack.url}/api/experiments", data={"title": "Legacy bench note", "operator": "Ada", "notes": "old record"})
    leg = created.json()["experiment"]["id"]
    assert page.request.post(f"{stack.url}/api/experiments/{leg}/start").ok
    time.sleep(2.5)
    assert page.request.post(f"{stack.url}/api/experiments/{leg}/stop").ok
    # a Run Control run that never had any evidence saved
    assert page.request.post(f"{stack.url}/api/setup/config", data={"mode": "SIMULATION"}).status == 200
    rid = page.request.post(f"{stack.url}/api/lab-runs", data={"template_id": "B", "name": "No evidence run", "gas": "CH4", "liquid": "water",
                            "capillary": {"id": "cap-1"}}).json()["run"]["run_id"]
    for item in ("calibration_reviewed", "configuration_reviewed", "scope_acknowledged"):
        page.request.post(f"{stack.url}/api/lab-runs/{rid}/checklist", data={"item": item, "confirmed": True})
    assert page.request.post(f"{stack.url}/api/lab-runs/{rid}/start").ok
    time.sleep(1.5)
    assert page.request.post(f"{stack.url}/api/lab-runs/{rid}/finish", data={}).ok
    eid = api(page, stack, f"/api/lab-runs/{rid}")["run"]["experiment_id"]

    # legacy highlight link -> its detail view (no canonical run id, honest about what was never saved)
    page.goto(f"{stack.url}/experiments?highlight={leg}")
    page.wait_for_url(re.compile(rf"/experiments/{leg}$"))
    page.get_by_test_id("run-detail").wait_for(timeout=15000)
    assert page.get_by_test_id("portal-run-id").inner_text().lower() == "no run id (legacy record)"
    assert "legacy" in page.get_by_test_id("portal-source").inner_text().lower()
    page.get_by_test_id("legacy-note").wait_for()
    page.get_by_test_id("summary-protocol-empty").wait_for()
    page.get_by_test_id("summary-setup-empty").wait_for()
    assert page.get_by_test_id(f"experiment-row-{leg}").get_attribute("aria-current") == "true"
    page.get_by_test_id("tab-telemetry").click()
    page.get_by_test_id("telemetry-tab").wait_for()
    assert page.get_by_test_id("telemetry-source").inner_text().lower().startswith("legacy record")
    assert "unknown" in page.get_by_test_id("telemetry-pressure-basis").inner_text().lower()
    page.get_by_test_id("portal-chart").wait_for()
    # existing exports of the legacy record still work
    assert page.request.get(f"{stack.url}/api/experiments/{leg}/export/json").json()["title"] == "Legacy bench note"
    assert page.request.get(f"{stack.url}/api/experiments/{leg}/export/csv").ok
    z = zipfile.ZipFile(io.BytesIO(page.request.get(f"{stack.url}/api/experiments/{leg}/export/archive").body()))
    assert "MH100_EXPERIMENT_MANIFEST.json" in z.namelist() and "run/MH100_RUN_PACKAGE_MANIFEST.json" in z.namelist()
    assert any(m["artifact"] == "protocol_snapshot" for m in json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))["missing_artifacts"])

    # the run's highlight link resolves to its canonical run address; missing evidence is visible, flaggable and does not break exports
    page.goto(f"{stack.url}/experiments?highlight={eid}")
    page.wait_for_url(re.compile(rf"/experiments/{rid}$"))
    page.get_by_test_id("run-detail").wait_for(timeout=15000)
    assert page.get_by_test_id("portal-run-id").inner_text().lower() == f"run {rid}"
    assert "no microscope images or raman spectra" in page.get_by_test_id("missing-items").inner_text().lower()
    page.get_by_test_id("tab-evidence").click()
    page.get_by_test_id("evidence-empty").wait_for()
    page.get_by_test_id("tab-log").click()
    page.get_by_test_id("portal-flag-open").click()
    page.get_by_test_id("portal-flag-input").fill("Microscope image should exist for this run")
    page.get_by_test_id("portal-flag-submit").click()
    page.get_by_test_id("portal-needs-review").wait_for()
    page.get_by_test_id(f"experiment-row-{eid}").get_by_test_id("row-needs-review").wait_for()
    z = zipfile.ZipFile(io.BytesIO(page.request.get(f"{stack.url}/api/portal/runs/{rid}/package").body()))
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert any(m["artifact"] == "evidence/" for m in man["missing_artifacts"]) and man["needs_review"] is True
    # search and filters
    page.goto(f"{stack.url}/experiments")
    page.get_by_test_id("run-search").fill(rid)
    page.get_by_test_id(f"experiment-row-{leg}").wait_for(state="detached", timeout=10000)      # the search filters the list
    assert page.get_by_test_id(f"experiment-row-{eid}").count() == 1
    page.get_by_test_id("run-search").fill("")
    page.get_by_test_id(f"experiment-row-{leg}").wait_for()
    # unknown highlight / unknown run
    page.goto(f"{stack.url}/experiments?highlight=zzzzzzzz")
    page.get_by_test_id("highlight-missing").wait_for(timeout=15000)
    page.goto(f"{stack.url}/experiments/zzzzzzzz")
    page.get_by_test_id("detail-error").wait_for(timeout=15000)
    assert not page.errors


def test_d_stored_evidence_opens_with_no_instrument_connection(page, stack, tmp_path):
    save_sim(page)
    goto_protocols(page)
    rid = create_run(page, "Evidence run")
    complete_checklist(page)
    page.get_by_role("button", name="Start", exact=True).click()
    page.get_by_test_id("run-status").get_by_text("running").wait_for(timeout=10000)
    time.sleep(1.5)
    finish_via_ui(page)
    eid = page.get_by_test_id("run-experiment-id").inner_text()
    add_evidence_files(stack.data_dir, eid)
    stack.stop()

    live = Stack(stack.data_dir, mode="LIVE")          # LIVE mode, no instruments attached: nothing can be commanded or sampled
    live.start()
    try:
        requests = []
        page.on("request", lambda r: requests.append((r.method, r.url)))
        page.goto(f"{live.url}/experiments/{rid}?tab=evidence")
        page.get_by_test_id("evidence-tab").wait_for(timeout=20000)
        assert page.request.get(live.url + "/api/mode").json()["mode"] == "LIVE"
        assert not any(i["connected"] for i in page.request.get(live.url + "/api/instruments").json()["instruments"] if i.get("connected"))
        assert page.get_by_test_id("evidence-image").count() == 1 and page.get_by_test_id("evidence-raman").count() == 2
        img = page.get_by_test_id("evidence-image")
        assert "not hardware-synchronized" in img.get_by_test_id("evidence-sync").inner_text().lower()
        assert "Operator-requested" in img.get_by_test_id("evidence-request").inner_text()
        assert "2027-01-15 07:59:50 UTC" in img.get_by_test_id("evidence-acquired").inner_text()
        assert "2027-01-15 08:00:00 UTC" in img.get_by_test_id("evidence-captured").inner_text()
        assert "fixture-microscope" in img.get_by_test_id("evidence-source").inner_text()
        ramans = page.get_by_test_id("evidence-raman")
        texts = [ramans.nth(i).inner_text() for i in range(2)]
        sync = [t for t in texts if "hardware-synchronized" in t.lower() and "not hardware" not in t.lower()]
        plain = [t for t in texts if "not hardware-synchronized" in t.lower()]
        assert len(sync) == 1 and len(plain) == 1
        assert "instrument clock" in sync[0] and "2027-01-15 07:59:58 UTC" in sync[0] and "hardware sync" in sync[0].lower()
        assert "2027-01-15 07:59:55 UTC" in plain[0] and "Operator-requested" in plain[0]
        # open an image and a spectrum from disk
        img.get_by_role("button", name="Open").click()
        viewer = page.get_by_test_id("evidence-viewer")
        viewer.wait_for()
        page.wait_for_function("() => { const i = document.querySelector('[data-testid=evidence-viewer] img'); return i && i.complete && i.naturalWidth > 0; }")
        page.keyboard.press("Escape")
        viewer.wait_for(state="detached")
        ramans.first.get_by_role("button", name="Open").click()
        page.get_by_test_id("spectrum-plot").wait_for()
        page.keyboard.press("Escape")
        # nothing but read requests went to the server while the evidence was opened, and none touched an instrument endpoint
        assert all(m == "GET" for m, _ in requests if "/api/" in _), [r for r in requests if r[0] != "GET" and "/api/" in r[1]]
        assert not any("/capture/" in u or "/api/lab-runs" in u and m != "GET" for m, u in requests)
        # the same record still resolves with the old source gone: package includes the evidence files and their sync status
        z = zipfile.ZipFile(io.BytesIO(page.request.get(f"{live.url}/api/portal/runs/{rid}/package").body()))
        assert sum(1 for n in z.namelist() if n.startswith("evidence/images/") and n.endswith(".png")) == 1
        man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
        syncs = {a["path"]: a.get("synchronization") for a in man["included_artifacts"] if a["path"].startswith("evidence/")}
        assert sorted(syncs.values()) == ["hardware_synchronized", "not_hardware_synchronized", "not_hardware_synchronized"]
        assert not page.errors
    finally:
        live.stop()


def test_e_portal_is_usable_on_a_narrow_screen(page, stack):
    save_sim(page)
    goto_protocols(page)
    rid = create_run(page, "Narrow screen run")
    complete_checklist(page)
    page.get_by_role("button", name="Start", exact=True).click()
    page.get_by_test_id("run-status").get_by_text("running").wait_for(timeout=10000)
    time.sleep(2)
    finish_via_ui(page)
    page.set_viewport_size({"width": 390, "height": 844})
    page.goto(f"{stack.url}/experiments/{rid}")
    page.get_by_test_id("run-detail").wait_for(timeout=20000)
    page.get_by_role("link", name="← All runs").wait_for()                       # the list collapses away; one column
    assert not page.get_by_test_id("run-list").is_visible()
    for tab in ("summary", "telemetry", "evidence", "log"):
        page.get_by_test_id(f"tab-{tab}").click()
        page.wait_for_timeout(400)
        overflow = page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth")
        assert overflow <= 1, (tab, overflow)
    page.get_by_role("link", name="← All runs").click()
    page.get_by_test_id("run-list").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth - document.documentElement.clientWidth") <= 1
    assert not page.errors
