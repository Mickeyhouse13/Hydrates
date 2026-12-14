"""Reactor pressure read by eye, through the BUILT dashboard: a Lab Controller run with no pressure sensor, its readings typed in, one
withdrawn, and the rest shown as separate points in Run Review. The instrument feed is made up. Set MH100_SHOT_DIR for screenshots."""
from __future__ import annotations

import json
import os
import threading
import time
from datetime import datetime

import pytest

from .test_evidence_review_e2e import shot
from .test_instrument_setup_e2e import ROOT, Stack
from .test_run_control_e2e import api

pytestmark = pytest.mark.browser


@pytest.fixture()
def lab(tmp_path):
    if not os.environ.get("MH100_BROWSER_ARTIFACT") or not (ROOT / "frontend" / "dist" / "index.html").exists():
        pytest.skip("Browser E2E executes only in the dedicated Chromium workflow")
    from mh100_app.lab_bridge import ENV
    from playwright.sync_api import sync_playwright
    feed, stop = tmp_path / "feed", threading.Event()
    feed.mkdir()
    (feed / "temperature.json").write_text(json.dumps({"connected": True, "identity": "TE (made up)", "port": "SIM", "details": {}}))

    def write():
        with open(feed / "temperature.csv", "w", encoding="utf-8") as f:
            f.write("time,te_control_temp_c,te_setpoint_c,te_output_on,te_output_power_pct,te_alarm_count\n")
            while not stop.is_set():
                f.write(f"{datetime.now().astimezone().isoformat(timespec='milliseconds')},3.2,3.2,1,40,0\n")
                f.flush()
                stop.wait(0.5)
    threading.Thread(target=write, daemon=True).start()
    with pytest.MonkeyPatch.context() as m:
        m.setenv(ENV, str(feed))
        s = Stack(tmp_path / "data", mode="LIVE")
        s.start()
    with sync_playwright() as pw:
        exe = os.environ.get("MH100_CHROMIUM_PATH")
        browser = pw.chromium.launch(headless=True, **({"executable_path": exe, "args": ["--no-sandbox"]} if exe else {}))
        pg = browser.new_context(viewport={"width": 1440, "height": 1300}, locale="en-US").new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        yield s, pg
        browser.close()
    s.stop()
    stop.set()


def test_gauge_readings_are_logged_withdrawn_and_reviewed(lab):
    stack, page = lab

    def post(path, body):
        r = page.request.post(stack.url + path, data=body)
        assert r.status in (200, 201), r.text()
        return r.json()
    rid = post("/api/lab-runs", {"template_id": "B", "name": "CO2 baseline", "gas": "CO2", "liquid": "water", "capillary": {"id": "cap-1"},
                                 "params": {"pressure_bar": 26.5, "subcooling_k": 3}, "idempotency_key": "g"})["run"]["run_id"]
    for item in ("calibration_reviewed", "configuration_reviewed", "scope_acknowledged"):
        post(f"/api/lab-runs/{rid}/checklist", {"item": item, "confirmed": True})
    post(f"/api/lab-runs/{rid}/start", {})
    page.goto(f"{stack.url}/protocols?embedded=1")
    page.get_by_test_id("gauge-add").click()
    for label, value in (("Name or serial number", "PG-1"), ("Where it is", "reactor outlet tee"), ("Full scale (psig)", "1000"),
                         ("Smallest division (psig)", "10"), ("Accuracy (± psig)", "5"), ("Calibration (certificate or check)", "cert 2026-114")):
        page.get_by_label(label, exact=True).fill(value)
    page.get_by_test_id("gauge-reads-reactor").check()
    page.get_by_test_id("gauge-save").click()
    for value in ("370", "730", "371"):
        page.get_by_test_id("gauge-value").fill(value)
        page.get_by_test_id("gauge-by").fill("Operator A")
        page.get_by_test_id("gauge-log").click()
        page.wait_for_function("(v) => document.querySelector('[data-testid=gauge-row]')?.innerText.includes(v + ' psig')", arg=value, timeout=15000)
        time.sleep(1)
    page.get_by_test_id("gauge-row").nth(1).get_by_role("button", name="Withdraw").click()
    page.get_by_test_id("gauge-withdraw-reason").fill("typed 730 for 370")
    page.get_by_test_id("gauge-withdraw").click()
    page.get_by_test_id("gauge-card").get_by_text("withdrawn: typed 730 for 370").wait_for(timeout=15000)
    assert "Next gauge reading in 10 min" in page.get_by_test_id("gauge-reminder").inner_text()
    page.get_by_test_id("gauge-card").scroll_into_view_if_needed()
    shot(page, "gauge-run.png")
    post(f"/api/lab-runs/{rid}/finish", {"final_notes": ""})

    page.goto(f"{stack.url}/experiments/{rid}?tab=review")
    page.get_by_test_id("review-timeline").wait_for(timeout=20000)
    assert page.get_by_test_id("review-reading").count() == 2
    assert page.get_by_test_id("review-panel-pressure").locator("path").count() == 0          # separate readings, no trace
    card = page.get_by_test_id("eligibility").inner_text()
    assert "read by eye from gauge PG-1" in card and "K of subcooling" in card
    shot(page, "gauge-review.png")
    m = next(a for a in api(page, stack, f"/api/portal/runs/{rid}/eligibility")["analyses"] if a["analysis"] == "measured_subcooling")
    assert m["pressure"]["basis"] == "gauge" and m["pressure"]["bar_abs"] == pytest.approx(26.558, abs=0.01)
    assert not page.errors
