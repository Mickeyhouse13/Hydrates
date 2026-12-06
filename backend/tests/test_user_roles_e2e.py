"""Per-user roles through the BUILT dashboard: a Viewer signs in, reviews a record and sees who did what, and cannot change anything
(controls are disabled and the server answers 403); an Operator signs in and can. Isolated stack with two accounts."""
from __future__ import annotations

import os
import time
from pathlib import Path

import pytest

from .test_instrument_setup_e2e import ROOT, Stack
from .test_run_control_e2e import _live_run_via_api, _start_via_api

pytestmark = pytest.mark.browser
PW = "correct-horse-battery"


class AuthStack(Stack):
    """The same isolated server; readiness is the public auth status because /api/setup/active now needs a sign-in."""
    def start(self):
        import subprocess
        import sys
        import urllib.request
        env = dict(os.environ, MH100_DATA_DIR=str(self.data_dir), MH100_MODE=self.mode)
        env.pop("MH100_API_KEY", None)
        self.proc = subprocess.Popen([sys.executable, "-m", "uvicorn", "mh100_app.main:app", "--app-dir", str(ROOT / "backend"),
                                      "--host", "127.0.0.1", "--port", str(self.port)], env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(100):
            try:
                urllib.request.urlopen(self.url + "/api/auth/status", timeout=1)
                return
            except Exception:
                time.sleep(0.2)
        raise RuntimeError("stack did not start")


@pytest.fixture()
def users_stack(tmp_path):
    if not os.environ.get("MH100_BROWSER_ARTIFACT"):
        pytest.skip("Browser E2E executes only in the dedicated Chromium workflow")
    if not (ROOT / "frontend" / "dist" / "index.html").exists():
        pytest.skip("frontend/dist is not built")
    from mh100_app.storage import Storage
    from mh100_app.users import add_user
    data = Path(tmp_path / "data")
    st = Storage(data)
    add_user(st, "alice", "operator", PW)
    add_user(st, "vera", "viewer", PW)
    st.db.close()
    s = AuthStack(data)
    s.start()
    yield s
    s.stop()


@pytest.fixture()
def page(users_stack):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        exe = os.environ.get("MH100_CHROMIUM_PATH")
        browser = pw.chromium.launch(headless=True, **({"executable_path": exe, "args": ["--no-sandbox"]} if exe else {}))
        ctx = browser.new_context(viewport={"width": 1440, "height": 1000}, locale="en-US")
        pg = ctx.new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        yield pg
        browser.close()


def ui_login(page, stack, user, password=PW, path="/"):
    page.context.clear_cookies()
    page.goto(stack.url + path)
    page.get_by_test_id("login-user").fill(user)
    page.get_by_test_id("login-password").fill(password)
    page.get_by_test_id("login-submit").click()


def test_viewer_reviews_and_sees_who_acted_but_cannot_change_anything(page, users_stack):
    stack = users_stack
    page.goto(stack.url + "/")
    page.get_by_test_id("login-submit").wait_for(timeout=20000)             # individual sign-in is offered, not the shared key
    assert page.get_by_label("Monitoring access key").count() == 0

    # a wrong password is refused and says so
    ui_login(page, stack, "alice", "not-the-password")
    page.get_by_text("Sign-in failed").wait_for(timeout=15000)

    # alice (operator) records a run with a note
    assert page.request.post(f"{stack.url}/api/auth/login", data={"username": "alice", "password": PW}).status == 200
    assert page.request.post(f"{stack.url}/api/setup/config", data={"mode": "SIMULATION"}).status == 200
    rid = _live_run_via_api(page, stack, "roles-run")
    _start_via_api(page, stack, rid)
    time.sleep(3)
    assert page.request.post(f"{stack.url}/api/lab-runs/{rid}/finish", data={"final_notes": "done"}).status == 200
    ui_login(page, stack, "alice", path=f"/experiments/{rid}?tab=log")
    page.get_by_test_id("auth-badge").wait_for(timeout=20000)
    assert page.get_by_test_id("auth-badge").get_attribute("data-role") == "operator" and "alice" in page.get_by_test_id("auth-badge").inner_text().lower()
    page.get_by_test_id("portal-note-input").fill("checked the seal by hand")
    page.get_by_test_id("portal-add-note").click()
    page.get_by_test_id("log-review_note").wait_for(timeout=15000)
    assert "by alice" in page.get_by_test_id("log-review_note").inner_text()

    # vera (viewer): reviews the same record, sees who did what, controls are off, the server refuses
    ui_login(page, stack, "vera", path=f"/experiments/{rid}?tab=log")
    page.get_by_test_id("auth-badge").wait_for(timeout=20000)
    assert page.get_by_test_id("auth-badge").get_attribute("data-role") == "viewer" and "vera" in page.get_by_test_id("auth-badge").inner_text().lower()
    page.get_by_test_id("log-review_note").wait_for(timeout=15000)
    assert "by alice" in page.get_by_test_id("log-review_note").inner_text()
    assert "by alice" in page.get_by_test_id("log-started").inner_text() and "by alice" in page.get_by_test_id("log-finished").inner_text()
    assert page.get_by_test_id("portal-add-note").is_disabled() and page.get_by_test_id("portal-flag-open").is_disabled()
    assert page.request.get(f"{stack.url}/api/portal/runs/{rid}/package").status == 200                 # export still works
    for method, path, body in (("post", f"/api/portal/runs/{rid}/notes", {"text": "x", "request_id": "v1"}),
                               ("post", f"/api/lab-runs/{rid}/finish", {"final_notes": "x"}),
                               ("post", "/api/lab-runs", {"template_id": "B", "name": "v"})):
        r = getattr(page.request, method)(stack.url + path, data=body)
        assert r.status == 403 and r.json()["code"] == "read_only_role", (path, r.status)
    page.goto(stack.url + "/runs")
    page.get_by_role("button", name="New run").wait_for(timeout=20000) if page.get_by_role("button", name="New run").count() else None
    page.goto(stack.url + f"/thermal?run={rid}&from=0&to=1")
    page.get_by_test_id("thermal-data-info").wait_for(timeout=20000)
    assert page.get_by_test_id("selection-note-save").is_disabled() if page.get_by_test_id("selection-note-save").count() else True
    # nothing the viewer tried was saved
    notes = page.request.get(f"{stack.url}/api/portal/runs/{rid}").json()["record"]["annotations"]
    assert [n["text"] for n in notes] == ["checked the seal by hand"] and notes[0]["actor"] == "alice"
    assert not page.errors
