"""Exercise the BUILT React dashboard against the running FastAPI app using Chromium.

This is a simulation-only E2E test: no lab hardware and no pressurization.
Run by the dedicated GitHub Actions browser job after frontend npm build.
"""
from __future__ import annotations
import os
import time
from pathlib import Path
import io
import json
import zipfile
import hashlib
import pytest

BASE = "http://127.0.0.1:8100"
DUMMY_KEY = "mh100-ci-simulation-only"

@pytest.mark.browser
def test_real_browser_login_websocket_recording_export_and_spa_routes(tmp_path):
    if not os.environ.get('MH100_BROWSER_ARTIFACT'):
        pytest.skip('Browser E2E executes only in dedicated Chromium workflow, never regular backend tests')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width": 1280, "height": 820}, locale="en-US")
        errors = []
        page.on("pageerror", lambda err: errors.append("PAGE ERROR: " + str(err)))
        page.on("console", lambda msg: errors.append("CONSOLE: " + msg.text) if msg.type == "error" else None)
        response = page.goto(BASE, wait_until="domcontentloaded")
        page.wait_for_timeout(1200)
        auth_response = page.request.get(BASE + "/api/auth/status")
        print("BROWSER DIAGNOSTICS: root HTTP", response.status if response else None,
              "title", page.title(), "auth endpoint", auth_response.status,
              "auth response", auth_response.json(), flush=True)
        print("BROWSER BODY (unauthed, 700 chars):", page.locator("body").inner_text()[:700], flush=True)
        print("BROWSER JS ERRORS:", errors[:12], flush=True)
        try:
            page.get_by_label("Monitoring access key").fill(DUMMY_KEY, timeout=12000)
        except Exception:
            path = os.environ.get("MH100_BROWSER_ARTIFACT")
            if path:
                dest = Path(path)
                dest.parent.mkdir(parents=True, exist_ok=True)
                page.screenshot(path=str(dest), full_page=True)
                dest.with_suffix(".html").write_text(page.content(), encoding="utf-8")
                dest.with_suffix(".txt").write_text(
                    "Response=" + str(response.status if response else "none") +
                    "\\nAuth=" + str(auth_response.status) +
                    "\\nBody=" + page.locator("body").inner_text()[:2000] +
                    "\\nErrors=" + str(errors[:30]), encoding="utf-8")
            raise
        page.get_by_role("button", name="Unlock dashboard").click()
        page.get_by_test_id("status-strip").get_by_text("NO SOURCE").wait_for(timeout=30000)
        page.get_by_test_id("transport-status").get_by_text("CONNECTED", exact=True).wait_for(timeout=20000)

        # A direct deep-link must return SPA HTML, not an old StaticFiles 404.
        page.goto(BASE+"/experiments", wait_until="domcontentloaded")
        page.get_by_role("button",name="New Experiment").wait_for(timeout=15000)
        page.get_by_role("button",name="New Experiment").click()
        dialog = page.get_by_role("dialog")
        dialog.wait_for(state="visible", timeout=15000)
        title = "CI browser dry run"
        # Mantine's "required" label exposes an asterisk, so exact "Name"
        # is not a stable accessibility selector. Select inside the confirmed modal.
        dialog.locator("input").first.fill(title)
        dialog.get_by_role("button", name="Create", exact=True).click()
        page.get_by_text(title).wait_for(timeout=15000)
        page.locator('[title="Start recording"]').first.click()
        page.locator('[title="Stop recording"]').first.wait_for(timeout=15000)
        page.wait_for_timeout(1000)
        page.locator('[title="Save microscope snapshot"]').first.click()
        page.get_by_text("Saved image snapshot:", exact=False).wait_for(timeout=15000)
        page.locator('[title="Save Raman snapshot"]').first.click()
        page.get_by_text("Saved raman snapshot:", exact=False).wait_for(timeout=15000)
        page.locator('[title="Stop recording"]').first.click()
        page.locator('[title="Start recording"]').first.wait_for(state="detached",timeout=15000)

        records=page.request.get(BASE+"/api/experiments")
        assert records.ok
        experiments=records.json()["experiments"]
        eid=next(row["id"] for row in experiments if row["title"]==title)
        export=page.request.get(BASE+"/api/experiments/"+eid+"/export/json")
        assert export.ok
        data=export.json()
        assert data["mode"]=="SIMULATION"
        assert data["status"]=="stopped"
        assert len(data.get("telemetry",[]))>=2
        assert data["telemetry_metadata"]["kind"]=="simulated"
        assert len(data["telemetry_samples"])==len(data["telemetry"])
        first=data["telemetry_samples"][0]
        assert first["recording"] is True
        assert first["values"]["p_up_bar"]["kind"]=="simulated"
        assert isinstance(first.get("sampled_wall_unix_s"),(int,float))
        assert page.request.get(BASE+"/api/experiments/"+eid+"/export/csv").ok
        assert page.request.get(BASE+"/api/experiments/"+eid+"/export/samples").ok
        file_manifest = page.request.get(BASE+"/api/experiments/"+eid+"/files")
        assert file_manifest.ok
        evidence_paths = [f["path"] for f in file_manifest.json()["files"]]
        assert any(p.startswith("images/") and p.endswith(".png") for p in evidence_paths)
        assert any(p.startswith("raman/") and p.endswith(".csv") for p in evidence_paths)
        assert any(p.startswith("raman/") and p.endswith(".json") for p in evidence_paths)
        archive_response = page.request.get(BASE+"/api/experiments/"+eid+"/export/archive")
        assert archive_response.ok
        with zipfile.ZipFile(io.BytesIO(archive_response.body())) as package:
            manifest=json.loads(package.read("MH100_EXPERIMENT_MANIFEST.json"))
            assert manifest["experiment_id"]==eid
            for evidence in manifest["files"]:
                raw=package.read("evidence/"+evidence["path"])
                assert len(raw)==evidence["size_bytes"]
                assert hashlib.sha256(raw).hexdigest()==evidence["sha256"]
            assert any(i["path"].startswith("images/") for i in manifest["files"])
            assert any(i["path"].startswith("raman/") for i in manifest["files"])

        # The browser must be able to revoke its session, not merely close a tab.
        page.get_by_role("button", name="Sign out").click()
        page.get_by_label("Monitoring access key").wait_for(timeout=15000)
        assert page.request.get(BASE+"/api/status").status == 401

        image = os.environ.get("MH100_BROWSER_ARTIFACT")
        if image:
            path = Path(image)
            path.parent.mkdir(parents=True,exist_ok=True)
            page.screenshot(path=str(path),full_page=True)
        browser.close()


@pytest.mark.browser
def test_mobile_navigation_without_horizontal_scrolling():
    """A 390px lab phone viewport must reach the navigation and data pages."""
    if not os.environ.get("MH100_BROWSER_ARTIFACT"):
        pytest.skip("Dedicated browser CI only")
    from playwright.sync_api import sync_playwright
    with sync_playwright() as playwright:
        browser = playwright.chromium.launch(headless=True)
        page = browser.new_page(viewport={"width":390,"height":844}, locale="en-US")
        page.goto(BASE, wait_until="domcontentloaded")
        page.get_by_label("Monitoring access key").fill(DUMMY_KEY)
        page.get_by_role("button",name="Unlock dashboard").click()
        page.get_by_test_id("status-strip").wait_for(timeout=30000)
        page.get_by_role("button",name="Open navigation").click()
        page.get_by_text("Instrument Setup",exact=True).click()
        page.get_by_role("heading",name="Instrument Setup").wait_for(timeout=15000)
        assert page.evaluate(
            "() => document.documentElement.scrollWidth <= window.innerWidth + 2"
        ), "Mobile app forces horizontal page scrolling"
        browser.close()
