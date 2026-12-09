"""Protocols & Run Control acceptance E2E (Step 2), driven through the normal UI of the BUILT dashboard.

Isolated stack per test (fresh data dir, demo fixtures only). Simulation / imported-data review only.
Runs only where the browser workflow is enabled (MH100_BROWSER_ARTIFACT set), like the other browser tests.
"""
from __future__ import annotations

import os
import tempfile
from pathlib import Path

import pytest

from .test_instrument_setup_e2e import FIX, Stack, choose_csv, pick, saved_revision, upload  # noqa: F401  (shared helpers)

pytestmark = pytest.mark.browser


@pytest.fixture()
def stack(tmp_path):
    if not os.environ.get("MH100_BROWSER_ARTIFACT"):
        pytest.skip("Browser E2E executes only in the dedicated Chromium workflow")
    root = Path(__file__).resolve().parents[2]
    if not (root / "frontend" / "dist" / "index.html").exists():
        pytest.skip("frontend/dist is not built")
    s = Stack(tmp_path / "data")
    s.start()
    yield s
    s.stop()


def _launch(pw):
    exe = os.environ.get("MH100_CHROMIUM_PATH")
    return pw.chromium.launch(headless=True, **({"executable_path": exe, "args": ["--no-sandbox"]} if exe else {}))


@pytest.fixture()
def page(stack):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser = _launch(pw)
        pg = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="en-US").new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e) + " | " + str(getattr(e, "stack", ""))[:600]))
        pg.goto(stack.url + "/setup", wait_until="domcontentloaded")
        pg.get_by_role("heading", name="Instrument Setup").wait_for(timeout=20000)
        yield pg
        browser.close()


def save_sim(page):
    page.get_by_text("Simulation", exact=True).click()
    page.get_by_role("button", name="Save configuration").click()
    return saved_revision(page)


def save_csv(page, after=0):
    choose_csv(page, "demo_rail_csv_ts.csv")
    page.get_by_text("Absolute timestamp", exact=True).click()
    pick(page, "Timezone of the timestamps", "UTC")
    pick(page, "Rail temperature source unit", "°F")
    pick(page, "Upstream pressure source unit", "psi")
    pick(page, "Pressure basis", "Absolute")
    page.get_by_role("button", name="Save configuration").click()
    return saved_revision(page, after=after)


def goto_protocols(page):
    page.get_by_text("Protocols & Run Control", exact=True).first.click()
    page.get_by_role("heading", name="Protocols & Run Control").wait_for()


def create_run(page, name="Demo run"):
    page.get_by_label("Run name").fill(name)
    page.get_by_test_id("gas-select").click()                          # the form defaults to CO2; these runs stay CH4
    page.get_by_role("option", name="CH₄ (methane)").click()
    page.get_by_label("Liquid").fill("deionized water")
    page.get_by_label("unregistered capillary ID").fill("cap-demo-1")   # the registry picker's free-text fallback
    page.get_by_test_id("create-run").click()
    page.get_by_test_id("run-id").wait_for(timeout=15000)
    return page.get_by_test_id("run-id").inner_text()


def complete_checklist(page):
    for item in ("calibration_reviewed", "configuration_reviewed", "scope_acknowledged"):
        page.get_by_test_id(f"check-{item}").click()
        page.wait_for_function("(id) => document.querySelector(`[data-testid=check-${id}]`).checked", arg=item)


def api(page, stack, path):
    return page.request.get(stack.url + path).json()


def test_1_simulation_run_from_setup_to_portal(page, stack):
    rev = save_sim(page)
    goto_protocols(page)
    rid = create_run(page)
    assert page.get_by_test_id("run-status").inner_text().lower() == "not started"
    assert page.get_by_test_id("run-source-label").inner_text().lower().startswith("simulation")
    assert not page.get_by_role("button", name="Start", exact=True).is_enabled()      # checklist first
    complete_checklist(page)
    page.get_by_role("button", name="Start", exact=True).click()
    page.get_by_test_id("run-status").get_by_text("running").wait_for(timeout=10000)
    assert f"revision {rev}" in page.get_by_test_id("run-source-label").inner_text().lower()

    # the same run id and revision are visible in monitoring (Overview and P-T Trajectory)
    page.get_by_text("Overview", exact=True).first.click()
    page.get_by_test_id("run-context").get_by_text(f"Run {rid}").wait_for()
    assert f"source revision {rev}" in page.get_by_test_id("run-context").inner_text().lower()
    page.get_by_text("P-T Trajectory", exact=True).first.click()
    page.get_by_test_id("run-context").get_by_text(f"Run {rid}").wait_for()

    # pause pauses the workflow only: the stream keeps running; survives a reload
    goto_protocols(page)
    page.get_by_role("button", name="Pause", exact=True).click()
    page.get_by_test_id("run-status").get_by_text("paused").wait_for()
    page.get_by_test_id("source-status").get_by_text("receiving samples").wait_for(timeout=20000)
    page.reload()
    page.get_by_test_id("run-id").wait_for(timeout=15000)
    assert page.get_by_test_id("run-id").inner_text() == rid and page.get_by_test_id("run-status").inner_text().lower() == "paused"
    assert page.get_by_test_id("log-paused").count() == 1
    page.get_by_role("button", name="Resume", exact=True).click()
    page.get_by_test_id("run-status").get_by_text("running").wait_for()

    # confirm a step (evidence ticked in the UI), add a note, finish
    step = api(page, stack, f"/api/lab-runs/{rid}")["run"]["protocol"]["steps"][0]
    for ev in step["required_evidence"]:
        if ev != "operator_confirmation":
            page.get_by_label({"pressure_stable": "Pressure stable at target", "temperature_stable": "Temperature stable at target",
                               "microscope_observation": "Microscope observation"}[ev]).check()
    page.get_by_test_id("confirm-step").click()
    page.get_by_test_id("log-step_confirmed").wait_for()
    page.get_by_label("Operator note (added to the run log)").fill("bubble seen at inlet")
    page.get_by_test_id("add-note").click()
    page.get_by_test_id("log-note").wait_for()
    page.get_by_role("button", name="Finish run").click()
    page.get_by_test_id("run-status").get_by_text("ended").wait_for()
    assert page.get_by_test_id("log-finished").count() == 1

    # the same record opens in the Experimental Portal
    eid = page.get_by_test_id("run-experiment-id").inner_text()
    page.get_by_test_id("open-portal").click()
    row = page.get_by_test_id(f"experiment-row-{eid}")
    row.wait_for()
    assert row.get_attribute("aria-current") == "true" and f"run {rid}" in row.inner_text().lower()
    state = api(page, stack, f"/api/lab-runs/{rid}")["run"]
    assert state["status"] == "ended" and state["source"]["bound_revision"] == rev
    exp = api(page, stack, f"/api/experiments/{eid}")["experiment"]
    assert exp["status"] == "stopped" and exp["data_sources"]["source_revision"] == rev
    assert not page.errors


def test_2_imported_data_review_session(page, stack):
    rev = save_csv(page)
    goto_protocols(page)
    rid = create_run(page, "CSV review")
    assert page.get_by_test_id("run-source-label").inner_text().lower().startswith("imported data (review session)")
    complete_checklist(page)
    page.get_by_role("button", name="Start review").click()
    page.get_by_test_id("run-status").get_by_text("running").wait_for()
    assert "review session" in page.get_by_test_id("log-started").inner_text().lower()
    s = api(page, stack, f"/api/lab-runs/{rid}/samples")
    assert s["bound_revision"] == rev and len(s["samples"]) == 4 and s["samples"][0]["source_timestamp_utc"].startswith("2026-03-02T10:00:00")
    assert s["samples"][-1]["source_timestamp_utc"].startswith("2026-03-02T10:01:30")      # original timestamps, not run time
    page.reload()
    page.get_by_test_id("run-id").wait_for(timeout=15000)
    assert page.get_by_test_id("run-id").inner_text() == rid
    assert f"revision {rev}" in page.get_by_test_id("run-source-label").inner_text().lower()
    assert page.get_by_test_id("readiness").get_by_text("demo_rail_csv_ts.csv", exact=False).is_visible()
    assert not api(page, stack, "/api/status")["recording"]                                 # imported data is never "recorded live"
    summary = page.get_by_test_id("review-summary")
    summary.wait_for(timeout=10000)
    assert "4 imported samples" in summary.inner_text() and "no new samples are recorded" in summary.inner_text().lower()
    # P-T Trajectory offers the run-window switch and, with it on, plots only the bound revision's imported samples
    page.get_by_text("P-T Trajectory", exact=True).first.click()
    page.get_by_test_id("run-window-toggle").wait_for(timeout=10000)
    assert page.get_by_test_id("run-window-toggle").is_checked()
    assert page.request.post(f"{stack.url}/api/lab-runs/{rid}/finish", data={"final_notes": "reviewed"}).status == 200
    done = api(page, stack, f"/api/lab-runs/{rid}")["run"]
    assert [e for e in done["events"] if e["kind"] == "finished"][0]["detail"]["review_summary"]["n_samples"] == 4
    assert done["review_summary"]["n_samples"] == 4
    assert not page.errors


def test_3_validation_and_isolation(page, stack):
    # no saved source: the run cannot be created and the page points to Instrument Setup
    goto_protocols(page)
    page.get_by_test_id("no-source-alert").wait_for()
    page.get_by_label("Run name").fill("blocked")
    assert page.get_by_test_id("create-run").is_disabled()
    page.get_by_test_id("no-source-alert").get_by_role("link", name="Open Instrument Setup").click()
    page.get_by_role("heading", name="Instrument Setup").wait_for()

    rev1 = save_sim(page)
    goto_protocols(page)
    rid = create_run(page, "isolation")
    # start is rejected by the server until the checklist is done, even when called directly
    r = page.request.post(f"{stack.url}/api/lab-runs/{rid}/start")
    assert r.status == 409 and r.json()["code"] == "checklist_incomplete"
    complete_checklist(page)

    # duplicate and concurrent requests create no duplicate records or events
    rs = [page.request.post(f"{stack.url}/api/lab-runs/{rid}/start") for _ in range(4)]
    assert all(x.status == 200 for x in rs) and sum(1 for x in rs if x.json()["duplicate"]) == 3
    run = api(page, stack, f"/api/lab-runs/{rid}")["run"]
    assert [e["kind"] for e in run["events"]].count("started") == 1
    assert len(api(page, stack, "/api/experiments")["experiments"]) == 1
    dup = page.request.post(f"{stack.url}/api/lab-runs", data={"template_id": "B", "name": "x", "idempotency_key": "same"})
    assert dup.status == 200
    dup2 = page.request.post(f"{stack.url}/api/lab-runs", data={"template_id": "B", "name": "x", "idempotency_key": "same"})
    assert dup2.json()["duplicate"] is True    # (a second run is refused to START while this one is live, but creation is idempotent)

    # switch the active source in Instrument Setup while the run is live: the run is flagged, samples are not attributed
    page.get_by_text("Instrument Setup", exact=True).first.click()
    rev2 = save_csv(page, after=rev1)
    goto_protocols(page)
    page.get_by_test_id("source-mismatch").wait_for(timeout=10000)
    assert f"revision {rev2}" in page.get_by_test_id("source-mismatch").inner_text()
    samples = api(page, stack, f"/api/lab-runs/{rid}/samples")
    assert samples["mismatch"] and {x["config_revision"] for x in samples["samples"]} <= {rev1}
    assert all(x["source_mode"] == "SIMULATION" for x in samples["samples"])
    # P-T Trajectory says the run's data is not what is shown
    page.get_by_text("P-T Trajectory", exact=True).first.click()
    page.get_by_test_id("pt-run-mismatch").wait_for()
    assert not page.errors


def test_4_existing_protocols_and_records_still_open(page, stack):
    save_sim(page)
    goto_protocols(page)
    page.get_by_text("Direct protocol explorer", exact=False).click()
    page.get_by_label("Protocol template").nth(1).wait_for()
    templates = api(page, stack, "/api/protocols/templates")["templates"]
    assert {t["id"] for t in templates} >= {"A", "B", "C", "D"}
    # a run made through the original endpoint still opens and exports exactly as before
    old = page.request.post(f"{stack.url}/api/protocols/runs", data={"template_id": "A", "pressure_bar": 60.8}).json()["run"]["run_id"]
    got = api(page, stack, f"/api/protocols/runs/{old}")["run"]
    assert got["run_id"] == old and got["template"]["id"] == "A"
    assert "lab_run" not in api(page, stack, f"/api/protocols/runs/{old}/export/json")
    page.get_by_text("Experimental Portal", exact=True).first.click()
    page.get_by_role("button", name="New Experiment").wait_for()
    assert not page.errors


def test_5_run_actions_are_refused_in_hardware_mode(tmp_path):
    if not os.environ.get("MH100_BROWSER_ARTIFACT"):
        pytest.skip("Browser E2E executes only in the dedicated Chromium workflow")
    import urllib.request, json
    s = Stack(tmp_path / "live", mode="LIVE")
    s.start()
    try:
        from playwright.sync_api import sync_playwright
        with sync_playwright() as pw:
            browser = _launch(pw)
            pg = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="en-US").new_page()
            r = pg.request.post(f"{s.url}/api/lab-runs", data={"template_id": "B", "name": "nope"})
            assert r.status == 403 and r.json()["code"] == "hardware_mode_not_supported"
            seen = []
            pg.on("pageerror", lambda e: seen.append(f"pageerror: {e}"))
            pg.on("console", lambda m: seen.append(f"console.{m.type}: {m.text[:200]}"))
            pg.on("requestfailed", lambda r: seen.append(f"requestfailed: {r.url}"))
            resp = pg.goto(s.url + "/protocols")
            try:
                pg.get_by_test_id("mode-blocked").wait_for(timeout=30000)
            except Exception:
                raise AssertionError(f"mode-blocked never shown; page text: {pg.inner_text('body')[:1200]!r}; "
                                     f"goto={resp.status if resp else None} html={pg.content()[:400]!r} events={seen[:15]}")
            assert pg.get_by_test_id("create-run").is_disabled()
            assert pg.request.get(s.url + "/api/lab-runs").json()["runs"] == []
            assert json.loads(urllib.request.urlopen(s.url + "/api/experiments").read())["experiments"] == []
            browser.close()
    finally:
        s.stop()


# -- "Only this run's data" on Overview and P-T Trajectory -------------------------------------------------------------

def _info(page, testid):
    el = page.get_by_test_id(testid)
    el.wait_for(timeout=15000)
    g = lambda k: el.get_attribute(f"data-{k}")
    num = lambda v: int(float(v)) if v not in (None, "") else None
    return {"count": int(g("count")), "revisions": g("revisions"), "first_ms": num(g("first-ms")), "last_ms": num(g("last-ms")),
            "first_ts": g("first-source-ts"), "last_ts": g("last-source-ts")}


def _set_window(page, on):
    sw = page.get_by_label("Only this run's data")
    sw.wait_for(timeout=15000)
    if sw.is_checked() != on:
        sw.click()
        page.wait_for_function("(on) => document.querySelector('[data-testid=run-window-toggle]').checked === on", arg=on)


def _live_run_via_api(page, stack, name):
    r = page.request.post(f"{stack.url}/api/lab-runs", data={"template_id": "B", "name": name, "gas": "CH4", "liquid": "water",
                          "capillary": {"id": "cap-1"}, "idempotency_key": name})
    assert r.status == 200, r.text()
    return r.json()["run"]["run_id"]


def _start_via_api(page, stack, rid):
    for item in ("calibration_reviewed", "configuration_reviewed", "scope_acknowledged"):
        assert page.request.post(f"{stack.url}/api/lab-runs/{rid}/checklist", data={"item": item, "confirmed": True}).status == 200
    r = page.request.post(f"{stack.url}/api/lab-runs/{rid}/start")
    assert r.status == 200, r.text()
    return r.json()["run"]


def test_6_run_window_simulation_excludes_outside_samples_and_other_revisions(page, stack):
    import time
    rev1 = save_sim(page)
    page.wait_for_function("fetch('/api/setup/samples').then(r=>r.json()).then(d=>d.samples.length>=3)", timeout=20000)
    # P-T Trajectory stays open from before the run exists, so it records pre-run points of the same source
    page.get_by_text("P-T Trajectory", exact=True).first.click()
    page.get_by_test_id("pt-data-info").wait_for()
    time.sleep(3)
    rid = _live_run_via_api(page, stack, "window-sim")
    time.sleep(4)                                                            # created, not started: still outside the window
    run = _start_via_api(page, stack, rid)
    from datetime import datetime
    started_ms = int(datetime.fromisoformat(run["started_utc"].replace("Z", "+00:00")).timestamp() * 1000)
    time.sleep(6)
    _set_window(page, True)
    on = _info(page, "pt-data-info")
    assert on["count"] > 0 and on["revisions"] == str(rev1) and on["first_ms"] >= started_ms - 1
    _set_window(page, False)
    off = _info(page, "pt-data-info")
    assert off["count"] > on["count"] and off["first_ms"] < started_ms        # the switch really removes pre-run / pre-start points
    _set_window(page, True)

    # Overview, same run, before any source change
    page.get_by_text("Overview", exact=True).first.click()
    page.get_by_test_id("run-window-info").wait_for()
    on_o = _info(page, "run-window-info")
    assert on_o["count"] > 0 and on_o["revisions"] == str(rev1) and on_o["first_ms"] >= started_ms - 1
    _set_window(page, False)
    off_o = _info(page, "run-window-info")
    assert off_o["count"] > on_o["count"] and off_o["first_ms"] < started_ms
    _set_window(page, True)

    # a second source revision becomes active while the run is live: its samples never enter the run's view
    r = page.request.post(f"{stack.url}/api/setup/config", data={"mode": "SIMULATION", "calibration": {"rail_temperature": {"reference": "other", "status": "unknown"}}})
    assert r.status == 200 and r.json()["revision"] > rev1
    rev2 = r.json()["revision"]
    page.wait_for_function("(rev) => fetch('/api/setup/samples').then(r=>r.json()).then(d=>d.active_revision===rev && d.samples.length>=3)", arg=rev2, timeout=20000)
    time.sleep(3)
    assert page.get_by_test_id("run-window-toggle").is_checked()
    on_o2 = _info(page, "run-window-info")
    assert on_o2["count"] == 0 and on_o2["revisions"] == ""                    # only the other revision is streaming: nothing is attributed
    _set_window(page, False)
    off_o2 = _info(page, "run-window-info")
    assert off_o2["count"] > 0 and off_o2["revisions"] == str(rev2)
    _set_window(page, True)
    page.get_by_text("P-T Trajectory", exact=True).first.click()
    page.get_by_test_id("pt-data-info").wait_for()
    time.sleep(4)
    on_p2 = _info(page, "pt-data-info")
    assert on_p2["count"] == 0 and on_p2["revisions"] == ""
    _set_window(page, False)
    off_p2 = _info(page, "pt-data-info")
    assert off_p2["count"] > 0 and off_p2["revisions"] == str(rev2)
    assert not page.errors


def test_7_run_window_imported_data_uses_bound_revision_and_original_timestamps(page, stack):
    import time
    rev1 = save_csv(page)
    rid = _live_run_via_api(page, stack, "window-csv")
    _start_via_api(page, stack, rid)
    page.get_by_text("P-T Trajectory", exact=True).first.click()
    page.get_by_test_id("pt-data-info").wait_for()
    _set_window(page, True)
    on = _info(page, "pt-data-info")
    assert on["count"] == 4 and on["revisions"] == str(rev1)
    assert on["first_ts"].startswith("2026-03-02T10:00:00") and on["last_ts"].startswith("2026-03-02T10:01:30")   # not the run time
    _set_window(page, False)
    off = _info(page, "pt-data-info")
    assert off["count"] == 4 and off["first_ts"] == on["first_ts"] and off["last_ts"] == on["last_ts"]
    _set_window(page, True)
    page.get_by_text("Overview", exact=True).first.click()
    page.get_by_test_id("run-window-info").wait_for()
    o_on = _info(page, "run-window-info")
    assert o_on["count"] == 4 and o_on["revisions"] == str(rev1)

    # save a different imported revision (same file, gauge basis): the run stays bound to revision 1
    import pathlib
    csv = (pathlib.Path(__file__).parent / "fixtures" / "demo_rail_csv_ts.csv").read_text(encoding="utf-8")
    r = page.request.post(f"{stack.url}/api/setup/config", data={"mode": "CSV_IMPORT", "csv": dict(
        filename="demo_rail_csv_ts.csv", content=csv, time_column="timestamp", time_kind="timestamp", timezone="UTC",
        temperature_column="rail_temp_F", temperature_unit="degF", pressure_column="p_up_psi", pressure_unit="psi", pressure_basis="gauge")})
    assert r.status == 200 and r.json()["revision"] > rev1
    rev2 = r.json()["revision"]
    page.reload()
    page.get_by_test_id("run-window-toggle").wait_for(timeout=15000)
    time.sleep(2)
    o2 = _info(page, "run-window-info")
    assert o2["count"] == 0                                                   # revision 2 samples are not the run's
    _set_window(page, False)
    o2off = _info(page, "run-window-info")
    assert o2off["count"] == 4 and o2off["revisions"] == str(rev2)
    page.get_by_text("P-T Trajectory", exact=True).first.click()
    page.get_by_test_id("pt-data-info").wait_for()
    _set_window(page, True)
    p2 = _info(page, "pt-data-info")
    assert p2["count"] == 0
    _set_window(page, False)
    p2off = _info(page, "pt-data-info")
    assert p2off["count"] == 4 and p2off["revisions"] == str(rev2) and p2off["first_ts"].startswith("2026-03-02T10:00:00")
    assert not page.errors
