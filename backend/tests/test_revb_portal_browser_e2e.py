"""Headless browser contract: Rev B assembly never presents an empty black viewport.

Runs only in the browser E2E job (Playwright installed there), with static
engineering assets served over localhost and no live laboratory controller.
"""
from __future__ import annotations

from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from shutil import copy2
from threading import Thread

import pytest

ROOT = Path(__file__).resolve().parents[2]


@pytest.mark.browser
def test_revb_portal_and_full_page_3d_viewer(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    assets = {
        "engineering-portal/index.html": "index.html",
        "engineering-portal/monitoring.css": "monitoring.css",
        "engineering-portal/monitoring.js": "monitoring.js",
        "engineering-portal/revb_viewer.html": "revb_viewer.html",
        "outputs/revb/stage/revb_stage.glb": "revb_stage.glb",
        "outputs/revb/revb_stage_assembled.png": "revb_stage_assembled.png",
        "outputs/revb/revb_stage_exploded.png": "revb_stage_exploded.png",
        "outputs/revb/revb_inlet_p712.png": "revb_inlet_p712.png",
        "src/mh100/viz/vendor/three/three.module.js": "vendor/three/three.module.js",
        "src/mh100/viz/vendor/three/addons/controls/OrbitControls.js": "vendor/three/addons/controls/OrbitControls.js",
        "src/mh100/viz/vendor/three/addons/loaders/GLTFLoader.js": "vendor/three/addons/loaders/GLTFLoader.js",
        "src/mh100/viz/vendor/three/addons/utils/BufferGeometryUtils.js": "vendor/three/addons/utils/BufferGeometryUtils.js",
    }
    for src, dest in assets.items():
        target = tmp_path / dest
        target.parent.mkdir(parents=True, exist_ok=True)
        copy2(ROOT / src, target)
        assert target.stat().st_size > 0

    class QuietHandler(SimpleHTTPRequestHandler):
        def log_message(self, *args):
            pass

    handler = partial(QuietHandler, directory=str(tmp_path))
    server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}"
    try:
        with playwright.sync_playwright() as pw:
            browser = pw.chromium.launch(headless=True, args=["--use-gl=angle", "--use-angle=swiftshader"])
            page = browser.new_page(viewport={"width": 1200, "height": 900})
            page.goto(url + "/index.html", wait_until="domcontentloaded")
            # A single site contains the read-only engineering pages and an honest
            # browser-generated SIMULATION monitor, with no live instrument feed.
            page.locator('button[data-tab="monitor"]').click()
            assert page.locator("#monitor").is_visible()
            assert page.get_by_text("SIMULATION / NOT CONNECTED TO LABORATORY INSTRUMENTS").is_visible()
            page.locator("#monitor-start").click()
            page.wait_for_function(
                "() => Number(document.querySelector('#monitor-samples')?.textContent || 0) >= 1",
                timeout=5000,
            )
            assert page.locator("#monitor-temp").inner_text() != "—"
            with page.expect_download() as dl:
                page.locator("#monitor-export").click()
            assert "SIMULATED" in dl.value.suggested_filename
            page.locator('[data-monitor-view="raman"]').click()
            assert page.locator("#monitor-raman-spectrum").is_visible()
            page.locator('[data-monitor-view="imaging"]').click()
            assert page.get_by_text("No microscope video feed").is_visible()
            page.locator("#monitor-reset").click()
            page.locator('button[data-tab="assembly"]').click()
            assert page.locator("#assembly").is_visible()
            assert page.locator('img[src="./revb_stage_assembled.png"]').is_visible()
            assert page.locator('a[href="./revb_viewer.html"]').count() > 0
            assert page.locator("#assembly iframe").count() == 0

            page.goto(url + "/revb_viewer.html", wait_until="domcontentloaded")
            page.wait_for_function(
                """() => {
                  const s = document.getElementById('status');
                  return s && !s.textContent.includes('Loading Rev B geometry');
                }""", timeout=20000,
            )
            status = page.locator("#status").inner_text()
            assert "loaded" in status.lower() or "preview" in status.lower() or "unavailable" in status.lower()
            assert page.locator("#fallback img").count() == 1
            assert page.locator("#fallback").is_visible() or page.locator("canvas").is_visible()
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
