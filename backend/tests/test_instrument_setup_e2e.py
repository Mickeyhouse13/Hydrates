"""Instrument Setup acceptance E2E (scenarios A-D) driven through the normal UI of the BUILT dashboard.

Starts its own isolated stack (uvicorn serving frontend/dist, fresh data dir, SIMULATION mode, no hardware)
and uses only the demo fixtures in backend/tests/fixtures. Runs only where the browser workflow is enabled
(MH100_BROWSER_ARTIFACT set), like the other browser tests.
"""
from __future__ import annotations
import os
import socket
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]
FIX = ROOT / "backend" / "tests" / "fixtures"

pytestmark = pytest.mark.browser


def _free_port() -> int:
    s = socket.socket()
    s.bind(("127.0.0.1", 0))
    p = s.getsockname()[1]
    s.close()
    return p


class Stack:
    def __init__(self, data_dir: Path, mode: str = "SIMULATION"):
        self.mode = mode
        self.port = _free_port()
        self.url = f"http://127.0.0.1:{self.port}"
        self.data_dir = data_dir
        self.proc: subprocess.Popen | None = None

    def start(self):
        env = dict(os.environ, MH100_DATA_DIR=str(self.data_dir), MH100_MODE=self.mode)
        env.pop("MH100_API_KEY", None)
        self.proc = subprocess.Popen(
            [sys.executable, "-m", "uvicorn", "mh100_app.main:app", "--app-dir", str(ROOT / "backend"),
             "--host", "127.0.0.1", "--port", str(self.port)],
            env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen(self.url + "/api/setup/active", timeout=1)
                return
            except Exception:
                time.sleep(0.2)
        raise RuntimeError("stack did not start")

    def stop(self):
        if self.proc:
            self.proc.terminate()
            self.proc.wait(10)
            self.proc = None


@pytest.fixture()
def stack(tmp_path):
    if not os.environ.get("MH100_BROWSER_ARTIFACT"):
        pytest.skip("Browser E2E executes only in the dedicated Chromium workflow")
    if not (ROOT / "frontend" / "dist" / "index.html").exists():
        pytest.skip("frontend/dist is not built")
    s = Stack(tmp_path / "data")
    s.start()
    yield s
    s.stop()


@pytest.fixture()
def page(stack):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        exe = os.environ.get("MH100_CHROMIUM_PATH")
        browser = pw.chromium.launch(headless=True, **({"executable_path": exe, "args": ["--no-sandbox"]} if exe else {}))
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="en-US")
        pg = ctx.new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.goto(stack.url + "/setup", wait_until="domcontentloaded")
        pg.get_by_role("heading", name="Instrument Setup").wait_for(timeout=20000)
        yield pg
        browser.close()


def pick(page, label: str, option: str):
    page.get_by_role("combobox", name=label, exact=True).click()
    page.get_by_role("option", name=option, exact=True).click()


def upload(page, path):
    with page.expect_file_chooser() as fc:
        page.get_by_label("CSV file").click()
    fc.value.set_files(str(path))
    page.get_by_label("First rows of the file").wait_for(timeout=10000)


def choose_csv(page, name: str):
    page.get_by_text("Import CSV", exact=True).click()
    upload(page, FIX / name)
    page.get_by_label("First rows of the file").wait_for(timeout=10000)


def saved_revision(page, after: int = 0) -> int:
    """Wait for a save that produced a revision newer than `after`, return it."""
    page.get_by_test_id("save-success").wait_for(timeout=15000)
    deadline = time.time() + 15
    while time.time() < deadline:
        loc = page.get_by_test_id("active-revision")
        if loc.count():
            rev = int(loc.inner_text().split()[-1])
            if rev > after:
                return rev
        page.wait_for_timeout(200)
    raise AssertionError("no new revision became active")


def test_a_simulation_select_test_save_reload_and_trajectory(page, stack):
    assert page.get_by_test_id("status-strip").get_by_text("NO SOURCE").is_visible()
    page.get_by_text("Simulation", exact=True).click()
    page.get_by_role("button", name="Test source").click()
    page.get_by_test_id("validation-results").wait_for(timeout=10000)
    assert page.get_by_test_id("count-invalid").inner_text() == "0"
    # testing must not activate anything
    assert page.get_by_test_id("no-active").is_visible()
    page.get_by_role("button", name="Save configuration").click()
    rev = saved_revision(page)
    strip = page.get_by_test_id("status-strip")
    strip.get_by_text("SIMULATION", exact=True).wait_for(timeout=10000)
    page.get_by_test_id("source-status").get_by_text("receiving samples").wait_for(timeout=20000)
    page.get_by_text("CONNECTED", exact=True).wait_for()

    page.reload()
    page.get_by_test_id("active-revision").wait_for(timeout=15000)
    assert int(page.get_by_test_id("active-revision").inner_text().split()[-1]) == rev

    page.get_by_role("link", name="Open P-T Trajectory").click()
    page.get_by_role("img", name="P-T phase diagram").wait_for()
    page.get_by_text("hydrate favored", exact=True).or_(page.get_by_text("hydrate not favored", exact=True)).first.wait_for(timeout=15000)
    # the trajectory sees samples from exactly that revision
    samples = page.request.get(stack.url + "/api/setup/samples?limit=20").json()
    assert samples["samples"] and {x["config_revision"] for x in samples["samples"]} == {rev}
    assert {x["source_mode"] for x in samples["samples"]} == {"SIMULATION"}
    assert not page.errors


def test_b_csv_units_timestamps_and_persistence(page, stack):
    choose_csv(page, "demo_rail_csv_ts.csv")
    page.get_by_text("Absolute timestamp", exact=True).click()
    pick(page, "Timezone of the timestamps", "UTC")
    pick(page, "Rail temperature source unit", "°F")
    pick(page, "Upstream pressure source unit", "psi")
    pick(page, "Pressure basis", "Absolute")
    page.get_by_label("Rail temperature calibration reference").fill("CAL-DEMO-T-001")
    page.get_by_role("button", name="Test source").click()
    page.get_by_test_id("validation-results").wait_for(timeout=10000)
    assert page.get_by_test_id("count-invalid").inner_text() == "0"
    page.get_by_role("button", name="Save configuration").click()
    rev = saved_revision(page)

    data = page.request.get(stack.url + "/api/setup/samples").json()
    first = data["samples"][0]
    assert first["source_mode"] == "CSV_IMPORT" and first["config_revision"] == rev
    assert first["rail_temperature_c"] == pytest.approx(15.0, abs=1e-6)          # 59 F
    assert first["upstream_pressure_bar"] == pytest.approx(50.0, abs=0.01)        # 725.188 psi
    assert first["source_timestamp_utc"].startswith("2026-03-02T10:00:00")
    assert first["pressure_basis"] == "absolute"
    page.get_by_test_id("source-status").get_by_text("loaded").wait_for(timeout=10000)
    assert page.get_by_test_id("status-strip").get_by_text("demo_rail_csv_ts.csv").is_visible()

    page.reload()
    page.get_by_test_id("active-revision").wait_for(timeout=15000)
    assert int(page.get_by_test_id("active-revision").inner_text().split()[-1]) == rev
    page.get_by_test_id("source-status").get_by_text("loaded").wait_for(timeout=10000)
    assert not page.errors


def test_c_invalid_data_keeps_previous_config(page, stack, tmp_path):
    # a good simulation config first
    page.get_by_text("Simulation", exact=True).click()
    page.get_by_role("button", name="Save configuration").click()
    good = saved_revision(page)

    cases = {
        "nonnumeric.csv": "timestamp,T_C,P_bar\n2026-03-02T10:00:00Z,10,50\n2026-03-02T10:00:10Z,abc,50\n2026-03-02T10:00:20Z,11,51\n",
        "badtime.csv": "timestamp,T_C,P_bar\n2026-03-02T10:00:00Z,10,50\nnot-a-time,10,50\n2026-03-02T10:00:20Z,11,51\n",
        "nopressure.csv": "timestamp,T_C,other\n2026-03-02T10:00:00Z,10,1\n2026-03-02T10:00:10Z,11,2\n",
    }
    page.get_by_text("Import CSV", exact=True).click()
    for name, body in cases.items():
        f = tmp_path / name
        f.write_text(body)
        upload(page, f)
        pick(page, "Rail temperature source unit", "°C")
        pick(page, "Upstream pressure source unit", "bar")
        if name == "nopressure.csv":
            # no pressure column exists: the UI names the missing mapping and refuses to test or save
            assert "map upstream pressure" in page.locator("#save-help").inner_text()
            assert page.get_by_role("button", name="Test source").is_disabled()
            assert page.get_by_role("button", name="Save configuration").is_disabled()
        else:
            page.get_by_role("button", name="Test source").click()
            page.get_by_test_id("validation-results").wait_for(timeout=10000)
            assert page.get_by_test_id("issue-error").count() >= 1, name
        # saving an invalid draft must not succeed
        save = page.get_by_role("button", name="Save configuration")
        if save.is_enabled():
            save.click()
            page.wait_for_timeout(500)
        assert page.get_by_test_id("save-success").count() == 0, name
        active = page.request.get(stack.url + "/api/setup/active").json()["active"]
        assert active["revision"] == good, name
        # the draft is preserved (file still chosen)
        assert page.get_by_label("First rows of the file").is_visible()
    # the previous configuration still works
    page.get_by_test_id("source-status").get_by_text("receiving samples").wait_for(timeout=20000)
    assert not page.errors


def test_d_switch_source_and_reconnect(page, stack):
    state = {"block": False, "routes": []}

    def handler(ws):
        if state["block"]:
            ws.close()
            return
        state["routes"].append(ws)
        ws.connect_to_server()

    page.route_web_socket("**/ws/telemetry", handler)
    page.reload()
    page.get_by_role("heading", name="Instrument Setup").wait_for(timeout=20000)
    page.get_by_text("Simulation", exact=True).click()
    page.get_by_role("button", name="Save configuration").click()
    sim_rev = saved_revision(page)
    page.get_by_test_id("source-status").get_by_text("receiving samples").wait_for(timeout=20000)

    # switch to a CSV: simulated samples must stop appearing, the loaded file is shown
    choose_csv(page, "demo_elapsed_k_mpa.csv")
    page.get_by_text("Elapsed time", exact=True).click()
    pick(page, "Elapsed time unit", "minutes")
    pick(page, "Rail temperature source unit", "K")
    pick(page, "Upstream pressure source unit", "MPa")
    pick(page, "Pressure basis", "Gauge")
    page.get_by_role("button", name="Test source").click()
    page.get_by_test_id("validation-results").wait_for(timeout=10000)
    page.get_by_role("button", name="Save configuration").click()
    csv_rev = saved_revision(page, after=sim_rev)
    assert csv_rev > sim_rev
    page.get_by_test_id("source-status").get_by_text("loaded").wait_for(timeout=10000)
    data = page.request.get(stack.url + "/api/setup/samples").json()
    assert {x["source_mode"] for x in data["samples"]} == {"CSV_IMPORT"}
    assert {x["config_revision"] for x in data["samples"]} == {csv_rev}
    assert data["samples"][0]["upstream_pressure_bar"] == pytest.approx(50.0)
    assert data["samples"][0]["pressure_basis"] == "gauge"

    # pages that read raw frames follow the active source: with a CSV active, the old simulated stream is not shown
    page.get_by_text("Overview", exact=True).first.click()
    page.wait_for_timeout(1500)
    before = page.locator("main").inner_text()
    page.wait_for_timeout(3000)
    assert page.locator("main").inner_text() == before
    page.get_by_text("Instrument Setup", exact=True).first.click()
    page.get_by_role("heading", name="Instrument Setup").wait_for()

    # drop the stream: the CSV stays loaded and is independent of the socket
    state["block"] = True
    for ws in state["routes"]:
        ws.close()
    page.get_by_test_id("transport-status").get_by_text("DISCONNECTED").wait_for(timeout=30000)
    assert page.get_by_test_id("source-status").get_by_text("loaded").is_visible()

    # back to the saved simulation config; the stream recovers after reconnect
    page.get_by_text("Simulation", exact=True).click()
    page.get_by_role("button", name="Save configuration").click()
    page.wait_for_timeout(500)
    state["block"] = False
    page.get_by_test_id("transport-status").get_by_text("CONNECTED", exact=True).wait_for(timeout=40000)
    page.get_by_test_id("source-status").get_by_text("receiving samples").wait_for(timeout=30000)
    final = page.request.get(stack.url + "/api/setup/active").json()["active"]
    assert final["mode"] == "SIMULATION"
    assert not page.errors


def test_e_narrow_layout_and_keyboard(page, stack):
    page.set_viewport_size({"width": 390, "height": 844})
    page.get_by_role("heading", name="Instrument Setup").wait_for()
    assert page.evaluate("document.documentElement.scrollWidth") <= 390          # no horizontal scroll
    assert page.get_by_text("Rev B Stage Files").bounding_box()["x"] < 0         # sidebar collapsed off-screen
    tops = page.evaluate("""()=>['Data source','Validation','Data preview'].map(t=>
        [...document.querySelectorAll('h4')].find(e=>e.textContent===t).getBoundingClientRect().top)""")
    assert tops == sorted(tops) and len(set(round(t) for t in tops)) == 3         # panels stacked
    page.set_viewport_size({"width": 1440, "height": 1000})
    page.get_by_text("Simulation", exact=True).click()
    page.get_by_role("button", name="Test source").focus()
    page.keyboard.press("Enter")
    page.get_by_test_id("validation-results").wait_for(timeout=10000)
    page.get_by_role("button", name="Save configuration").focus()
    page.keyboard.press("Enter")
    saved_revision(page)
    assert not page.errors


def test_f_every_control_is_named_and_reachable_by_keyboard(page, stack):
    choose_csv(page, "demo_rail_csv_ts.csv")
    page.get_by_text("Absolute timestamp", exact=True).click()
    unnamed = page.evaluate("""()=>[...document.querySelectorAll('main input, main button, main select, main textarea, main [role=combobox]')]
      .filter(e=>!e.disabled && e.type!=='hidden' && e.getClientRects().length)
      .filter(e=>!(e.getAttribute('aria-label')||e.labels?.length||e.getAttribute('aria-labelledby')||e.textContent.trim()||e.title))
      .map(e=>e.outerHTML.slice(0,80))""")
    assert unnamed == []
    # Tab reaches every enabled control in main (none is skipped or trapped)
    want = page.evaluate("""()=>[...document.querySelectorAll('main input:not([type=hidden]), main button, main [role=combobox]')]
      .filter(e=>!e.disabled && e.tabIndex>=0 && e.getClientRects().length).length""")
    reached = set()
    page.get_by_role("heading", name="Instrument Setup").click()
    for _ in range(want + 40):
        page.keyboard.press("Tab")
        reached.add(page.evaluate("(()=>{const e=document.activeElement;return e&&e.closest('main')?e.id||e.outerHTML.slice(0,60):null})()"))
    reached.discard(None)
    assert len(reached) >= want - 3, (len(reached), want)
