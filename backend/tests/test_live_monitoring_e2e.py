"""Live Monitoring and Run Timeline acceptance E2E (Step 4), driven through the normal UI of the BUILT dashboard.

A same run / revision / eligible samples on Overview, P-T Trajectory and Thermal & Pressure, with the run-only switch on and off.
B demo fixture with a known excursion and a data gap: Overview alert -> chart window, P-T scrubbing with the plan state intact.
C interval note in Thermal & Pressure -> finished run -> Experimental Portal record -> reload -> reopen the same window -> package.
D imported run reopened from the portal after the active source changed (timestamps, revision, missing channels, unknown basis).
E stale / disconnected / no-eligible-sample states from fixtures. Isolated stack per test, demo fixtures only.
"""
from __future__ import annotations

import io
import json
import re
import time
import zipfile
from datetime import datetime, timezone

import pytest

from .test_instrument_setup_e2e import choose_csv, pick, saved_revision
from .test_run_control_e2e import (  # noqa: F401  (fixtures + shared helpers)
    _live_run_via_api, _start_via_api, api, complete_checklist, create_run, goto_protocols, page, save_sim, stack)

pytestmark = pytest.mark.browser

T0 = datetime(2026, 3, 2, 10, 0, 0, tzinfo=timezone.utc).timestamp()


def save_fixture_csv(page, name="demo_excursion_gap.csv", basis="Absolute", after=0):
    choose_csv(page, name)
    page.get_by_text("Absolute timestamp", exact=True).click()
    pick(page, "Timezone of the timestamps", "UTC")
    pick(page, "Rail temperature source unit", "°F")
    pick(page, "Upstream pressure source unit", "psi")
    pick(page, "Pressure basis", basis)
    page.get_by_role("button", name="Save configuration").click()
    return saved_revision(page, after=after)


def attrs(page, testid, *names):
    """The element's data-* attributes, read together in one snapshot once it has left the 'loading' state.

    Reading them one call at a time could mix renders: a count from while the record was loading with gaps and
    state from after it had loaded."""
    el = page.get_by_test_id(testid)
    el.wait_for(timeout=15000)
    page.wait_for_function("(id) => { const e = document.querySelector(`[data-testid=${id}]`); "
                           "return !!e && e.dataset.state !== 'loading'; }", arg=testid, timeout=15000)
    return el.evaluate("(e, names) => Object.fromEntries(names.map((n) => [n, e.getAttribute('data-' + n)]))", list(names))


def wait_availability(page, text: str, timeout: int = 15000) -> None:
    """The availability line starts as "...: loading" and settles once the record is read: wait for the settled text."""
    page.wait_for_function(
        "(t) => (document.querySelector('[data-testid=status-availability]')?.innerText || '').toLowerCase().trim() === t",
        arg=text, timeout=timeout)


def wait_state(page, state):
    """The state banner starts as 'loading'; wait for the settled state before asserting on it."""
    page.wait_for_function("(s) => document.querySelector('[data-testid=monitor-state]')?.dataset.state === s", arg=state, timeout=15000)
    return page.get_by_test_id("monitor-state")


def set_only(page, on):
    sw = page.get_by_label("Only this run's data")
    sw.wait_for(timeout=15000)
    if sw.is_checked() != on:
        sw.click()
        page.wait_for_function("(on) => document.querySelector('[data-testid=run-window-toggle]').checked === on", arg=on)


def test_a_same_run_revision_and_samples_across_the_three_views(page, stack):
    rev = save_sim(page)
    page.wait_for_function("fetch('/api/setup/samples').then(r=>r.json()).then(d=>d.samples.length>=3)", timeout=20000)
    page.goto(stack.url + "/thermal")                                         # open before the run exists: pre-run samples are collected
    page.get_by_test_id("thermal-data-info").wait_for(timeout=20000)
    time.sleep(4)
    rid = _live_run_via_api(page, stack, "mon-sim")
    time.sleep(3)                                                             # created, not started: outside the window
    _start_via_api(page, stack, rid)
    time.sleep(6)

    # Thermal & Pressure: same run id, bound revision, only this run's samples when the switch is on
    page.wait_for_function("(id) => document.querySelector('[data-testid=thermal-data-info]')?.dataset.run === id", arg=rid, timeout=15000)
    set_only(page, True)
    on = attrs(page, "thermal-data-info", "run", "revisions", "count", "first-x", "state")
    assert on["run"] == rid and on["revisions"] == str(rev) and int(on["count"]) > 0 and on["state"] == "ready"
    assert float(on["first-x"]) >= -0.01                                      # run-relative observation time: nothing before the run start
    set_only(page, False)
    off = attrs(page, "thermal-data-info", "run", "revisions", "count", "first-x")
    assert int(off["count"]) > int(on["count"]) and float(off["first-x"]) < 0     # the switch really widens the scope
    set_only(page, True)

    # Overview through the shared links: same run, revision, eligible samples
    page.get_by_test_id("monitor-link-overview").click()
    page.get_by_test_id("run-status-panel").wait_for()
    assert page.get_by_test_id("status-run-id").inner_text() == rid
    assert page.get_by_test_id("status-run-state").inner_text().lower() == "running"
    assert page.get_by_test_id("status-revision").inner_text().startswith(str(rev))
    assert re.search(r"Step 1\b|1\.", page.get_by_test_id("status-step").inner_text())
    assert page.get_by_test_id("status-transport").inner_text().lower() == "stream: connected"
    assert page.get_by_test_id("status-freshness").inner_text().lower().startswith("samples: receiving")
    assert "°C" in page.get_by_test_id("status-t").inner_text() and "bar" in page.get_by_test_id("status-p").inner_text()
    ov_on = attrs(page, "run-window-info", "count", "revisions", "first-ms")
    assert ov_on["revisions"] == str(rev) and int(ov_on["count"]) > 0
    started_ms = int(datetime.fromisoformat(api(page, stack, f"/api/lab-runs/{rid}")["run"]["started_utc"].replace("Z", "+00:00")).timestamp() * 1000)
    assert int(ov_on["first-ms"]) >= started_ms - 1
    set_only(page, False)
    ov_off = attrs(page, "run-window-info", "count", "first-ms")
    assert int(ov_off["count"]) > int(ov_on["count"]) and int(ov_off["first-ms"]) < started_ms
    set_only(page, True)

    # P-T Trajectory: same run and revision, scoped the same way
    page.get_by_test_id("monitor-link-pt-trajectory").click()
    page.get_by_test_id("pt-data-info").wait_for(timeout=15000)
    assert page.get_by_test_id("run-context").inner_text().lower().count(rid) == 1
    time.sleep(3)
    pt_on = attrs(page, "pt-data-info", "count", "revisions", "first-ms")
    assert pt_on["revisions"] == str(rev) and int(pt_on["count"]) > 0 and int(pt_on["first-ms"]) >= started_ms - 1
    assert f"run={rid}" in page.url
    assert not page.errors


def start_review_run(page, name):
    goto_protocols(page)
    rid = create_run(page, name)
    complete_checklist(page)
    page.get_by_role("button", name="Start review").click()
    page.get_by_test_id("run-status").get_by_text("running").wait_for(timeout=10000)
    return rid


def test_b_excursion_and_gap_overview_alert_to_window_and_pt_scrubbing(page, stack):
    save_fixture_csv(page)
    rid = start_review_run(page, "excursion fixture")
    page.get_by_text("Overview", exact=True).first.click()
    page.get_by_test_id("run-status-panel").wait_for()
    wait_availability(page, "imported data: 14 samples available")
    gap = page.get_by_test_id("alert-gap")
    gap.wait_for(timeout=15000)
    assert "180 s" in gap.inner_text() and "10:04:00" in gap.inner_text() and "10:07:00" in gap.inner_text()
    gap.get_by_test_id("alert-link").click()

    # the link carries the run, the time basis and a window around the gap, and it survives a reload
    page.get_by_test_id("thermal-data-info").wait_for(timeout=15000)
    def window():
        m = re.search(r"run=([0-9a-f]+)&basis=timestamp&from=([0-9.]+)&to=([0-9.]+)", page.url)
        assert m, page.url
        return m.group(1), float(m.group(2)), float(m.group(3))
    assert window() == (rid, T0 + 240 - 180, T0 + 420 + 180)
    page.reload()
    page.wait_for_function("document.querySelector('[data-testid=thermal-data-info]')?.dataset.count === '14'", timeout=15000)
    info = attrs(page, "thermal-data-info", "run", "count", "gaps", "basis", "state")
    assert info == {"run": rid, "count": "14", "gaps": "1", "basis": "timestamp", "state": "ready"}
    assert window() == (rid, T0 + 240 - 180, T0 + 420 + 180)
    item = page.get_by_test_id("gap-item")
    assert "180 s" in item.inner_text() and "2026-03-02T10:04:00Z" in item.inner_text() and "2026-03-02T10:07:00Z" in item.inner_text()
    assert page.get_by_test_id("chart-temperature").get_attribute("data-gaps") == "1"

    # the same sample inspected on Thermal & Pressure ...
    exc = T0 + 120                                                      # 10:02:00 — the excursion (59 °F = 15 °C, 870.226 psi = 60 bar)
    page.goto(f"{stack.url}/thermal?run={rid}&basis=timestamp&at={exc}")
    page.get_by_test_id("cursor-readout").wait_for(timeout=15000)
    assert page.get_by_test_id("cursor-observed").inner_text() == "2026-03-02T10:02:00Z"
    assert page.get_by_test_id("cursor-t").inner_text() == "15.00 °C"
    assert page.get_by_test_id("cursor-p").inner_text().startswith("60.00 bar (absolute)")
    assert float(page.get_by_test_id("chart-temperature").get_attribute("data-cursor")) == exc

    # ... and scrubbed on P-T Trajectory with the plan state left alone
    page.get_by_test_id("monitor-link-pt-trajectory").click()
    page.get_by_test_id("pt-cursor").wait_for(timeout=15000)
    clock0 = attrs(page, "plan-clock", "elapsed-min")
    step0 = attrs(page, "plan-step", "step-index")
    step_text0 = page.get_by_test_id("plan-step").inner_text()
    assert page.get_by_test_id("pt-cursor").get_attribute("data-active") == "true"             # the link's cursor is honoured
    page.get_by_test_id("pt-cursor-latest").click()
    page.wait_for_function("document.querySelector('[data-testid=pt-cursor]').dataset.active === 'false'", timeout=10000)
    latest_t = page.get_by_test_id("kpi-t-rail").inner_text()
    assert "5.00" in latest_t                                                                    # 41 °F is the latest sample
    slider = page.get_by_role("slider", name="Scrub through recorded samples")
    slider.focus()
    page.keyboard.press("Home")
    for _ in range(4):
        page.keyboard.press("ArrowRight")
    page.wait_for_function("Math.abs(parseFloat(document.querySelector('[data-testid=pt-cursor]').dataset.t) - 15) < 0.01", timeout=10000)
    cur = attrs(page, "pt-cursor", "x", "t", "p", "active")
    assert cur["active"] == "true" and float(cur["x"]) == exc and float(cur["t"]) == pytest.approx(15.0) and float(cur["p"]) == pytest.approx(60.0, abs=0.01)
    assert "2026-03-02T10:02:00Z" in page.get_by_test_id("pt-cursor").inner_text()
    assert "15.00" in page.get_by_test_id("kpi-t-rail").inner_text() and "60.00" in page.get_by_test_id("kpi-p-upstream").inner_text()
    d = attrs(page, "pt-diagram", "point-kind", "point-t", "point-p")
    assert d["point-kind"] == "cursor" and float(d["point-t"]) == pytest.approx(15.0) and float(d["point-p"]) == pytest.approx(60.0, abs=0.01)
    xs = {float(e.get_attribute("data-x")) for e in page.get_by_test_id("chart-cursor").all()}
    assert xs == {2.0}                                                                           # 120 s of series time = 2 min on both history charts
    assert page.get_by_test_id("plan-clock").get_attribute("data-elapsed-min") == clock0["elapsed-min"]
    assert page.get_by_test_id("plan-step").get_attribute("data-step-index") == step0["step-index"]
    assert page.get_by_test_id("plan-step").inner_text() == step_text0
    assert f"at={exc}" in page.url or f"at={int(exc)}" in page.url
    page.get_by_test_id("pt-cursor-latest").click()
    page.wait_for_function("document.querySelector('[data-testid=pt-cursor]').dataset.active === 'false'", timeout=10000)
    assert "5.00" in page.get_by_test_id("kpi-t-rail").inner_text()
    assert not page.errors


def test_c_interval_note_survives_in_the_portal_reopens_the_window_and_is_in_the_package(page, stack):
    rev = save_sim(page)
    rid = _live_run_via_api(page, stack, "mon-note")
    _start_via_api(page, stack, rid)
    page.goto(stack.url + f"/thermal?run={rid}")
    page.wait_for_function("(n) => +(document.querySelector('[data-testid=thermal-data-info]')?.dataset.count ?? 0) >= n", arg=8, timeout=30000)
    # mark an interval with the keyboard-reachable controls: start at one sample, end three samples earlier
    page.get_by_test_id("cursor-prev").click()
    page.get_by_test_id("mark-start").click()
    for _ in range(3):
        page.get_by_test_id("cursor-prev").click()
        page.wait_for_timeout(150)
    page.get_by_test_id("mark-end").click()
    chart = page.get_by_test_id("chart-temperature")
    page.wait_for_function("document.querySelector('[data-testid=chart-temperature]').dataset.selTo !== document.querySelector('[data-testid=chart-temperature]').dataset.selFrom")
    sel = (float(chart.get_attribute("data-sel-from")), float(chart.get_attribute("data-sel-to")))
    assert 0 <= sel[0] < sel[1]
    assert "Interval" in page.get_by_test_id("selection-summary").inner_text()
    page.get_by_test_id("selection-note-text").fill("pressure dip while the regulator was adjusted")
    page.get_by_test_id("selection-note-save").click()
    assert page.get_by_test_id("selection-note-msg").inner_text() == "Saved to the run record."
    page.get_by_test_id("saved-notes").wait_for()
    assert page.get_by_test_id("chart-temperature").get_attribute("data-bands") == "1"

    r = page.request.post(f"{stack.url}/api/lab-runs/{rid}/finish", data={"final_notes": "done"})
    assert r.status == 200, r.text()

    # the Experimental Portal timeline carries it, with the saved selection, and it survives a reload
    page.goto(stack.url + f"/experiments/{rid}?tab=log")
    row = page.get_by_test_id("log-monitor_note")
    row.wait_for(timeout=20000)
    txt = row.inner_text()
    assert "pressure dip while the regulator was adjusted" in txt and "Thermal & Pressure" in txt and f"source revision {rev}" in txt and " → " in txt
    page.reload()
    page.get_by_test_id("log-monitor_note").wait_for(timeout=20000)
    page.get_by_test_id("log-open-chart").click()
    page.wait_for_url(re.compile(r"/thermal\?"))
    assert f"run={rid}" in page.url and "basis=elapsed" in page.url and "note=" in page.url
    page.get_by_test_id("thermal-data-info").wait_for(timeout=20000)
    chart = page.get_by_test_id("chart-temperature")
    chart.wait_for(timeout=20000)
    page.wait_for_function("document.querySelector('[data-testid=chart-temperature]').dataset.selFrom !== ''")
    assert float(chart.get_attribute("data-sel-from")) == pytest.approx(sel[0], abs=0.002)        # the same chart interval
    assert float(chart.get_attribute("data-sel-to")) == pytest.approx(sel[1], abs=0.002)
    assert chart.get_attribute("data-bands") == "1"
    assert page.get_by_test_id("thermal-data-info").get_attribute("data-review") == "true"
    page.reload()                                                                                # and the window survives a reload too
    page.wait_for_function("document.querySelector('[data-testid=chart-temperature]')?.dataset.selFrom !== ''")
    assert float(page.get_by_test_id("chart-temperature").get_attribute("data-sel-from")) == pytest.approx(sel[0], abs=0.002)

    z = zipfile.ZipFile(io.BytesIO(page.request.get(f"{stack.url}/api/portal/runs/{rid}/package").body()))
    notes = json.loads(z.read("run/notes.json"))
    m = [n for n in notes if n.get("monitor")]
    assert len(m) == 1 and m[0]["text"] == "pressure dip while the regulator was adjusted"
    assert m[0]["monitor"]["run_id"] == rid and m[0]["monitor"]["source_revision"] == rev and m[0]["monitor"]["chart"] == "thermal"
    assert m[0]["monitor"]["x_from"] == pytest.approx(sel[0], abs=1e-6) and m[0]["monitor"]["x_to"] == pytest.approx(sel[1], abs=1e-6)
    assert m[0]["monitor"]["link"].startswith("/thermal?") and f"run={rid}" in m[0]["monitor"]["link"] and m[0]["created_utc"]
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert [a["id"] for a in man["monitoring_annotations"]] == [m[0]["id"]]
    assert not page.errors


def test_d_imported_run_reopened_from_the_portal_after_the_source_changed(page, stack):
    rev1 = save_fixture_csv(page, basis="Unknown / not stated")
    rid = start_review_run(page, "imported unknown basis")
    assert page.request.post(f"{stack.url}/api/lab-runs/{rid}/finish", data={"final_notes": "r"}).status == 200
    r = page.request.post(f"{stack.url}/api/setup/config", data={"mode": "SIMULATION"})
    assert r.status == 200
    rev2 = r.json()["revision"]
    assert rev2 > rev1

    page.goto(stack.url + f"/experiments/{rid}")
    page.get_by_test_id("run-detail").wait_for(timeout=20000)
    page.get_by_test_id("open-thermal").click()
    info = attrs(page, "thermal-data-info", "run", "revisions", "count", "basis", "review", "first-x", "last-x", "state")
    assert info["run"] == rid and info["revisions"] == str(rev1) and info["review"] == "true" and info["basis"] == "timestamp"
    assert info["count"] == "14" and float(info["first-x"]) == T0 and float(info["last-x"]) == T0 + 540 and info["state"] == "ready"
    assert f"source revision {rev1}" in page.get_by_test_id("run-context").inner_text()
    assert f"revision {rev2} is the active source now" in page.get_by_test_id("monitor-review-note").inner_text()
    page.goto(stack.url + f"/thermal?run={rid}&basis=timestamp&at={T0 + 30}")                    # original timestamps, not run time
    page.get_by_test_id("cursor-readout").wait_for(timeout=15000)
    assert page.get_by_test_id("cursor-observed").inner_text() == "2026-03-02T10:00:30Z"
    assert "received by the app" in page.get_by_test_id("cursor-readout").inner_text().lower() and "not applicable (imported file)" in page.get_by_test_id("cursor-readout").inner_text()
    assert "basis unknown" in page.get_by_test_id("cursor-p").inner_text()
    page.get_by_test_id("thermal-pressure-basis").wait_for()
    assert "ambient temperature and differential pressure are not part of" in page.get_by_test_id("extra-channels-empty").inner_text().lower()

    # P-T Trajectory: unknown pressure basis suppresses every equilibrium result, from the run's own record
    page.get_by_test_id("monitor-link-pt-trajectory").click()
    page.get_by_test_id("pt-no-eq").wait_for(timeout=15000)
    assert "unknown" in page.get_by_test_id("pt-no-eq").inner_text().lower()
    pt = attrs(page, "pt-data-info", "count", "revisions", "first-source-ts", "review")
    assert pt["review"] == "true" and pt["revisions"] == str(rev1) and pt["count"] == "14" and pt["first-source-ts"].startswith("2026-03-02T10:00:00")
    assert page.get_by_text("Hydrate thermodynamically favored").count() == 0 and page.get_by_text("equilibrium (").count() == 0
    assert page.get_by_test_id("kpi-subcooling").inner_text().startswith("SUBCOOLING\n—") or "—" in page.get_by_test_id("kpi-subcooling").inner_text()
    assert "needs absolute pressure basis" in page.get_by_test_id("kpi-phase-region").inner_text().lower()

    # Overview: the same run, revision and saved samples although the active source is a simulation
    page.get_by_test_id("monitor-link-overview").click()
    page.get_by_test_id("run-status-panel").wait_for()
    assert page.get_by_test_id("status-run-id").inner_text() == rid
    assert page.get_by_test_id("status-revision").inner_text().startswith(str(rev1))
    wait_availability(page, "saved record: 14 samples available")
    assert page.get_by_test_id("status-run-state").inner_text().lower() == "ended"
    assert "(basis unknown)" in page.get_by_test_id("status-p").inner_text()
    assert "2026-03-02T10:09:00Z" in page.get_by_test_id("status-latest").inner_text()
    assert page.get_by_test_id("alert-gap").inner_text().count("180 s") == 1
    page.get_by_test_id("overview-tC").wait_for()
    assert not page.errors


def test_e_stale_disconnected_and_no_eligible_sample_states(page, stack):
    from mh100_app.storage import Storage
    save_sim(page)
    # a wrapper around the page's own WebSocket lets the test mute the stream (connected but silent) or drop it
    page.add_init_script("""(() => { const R = window.WebSocket; window.__ws = [];
      window.WebSocket = class extends R {
        constructor(u, p) { super(window.__blockWs ? 'ws://127.0.0.1:1/blocked' : u, p); window.__ws.push(this); }
        set onmessage(fn) { super.onmessage = (ev) => { if (!window.__mute) fn(ev); }; }
        get onmessage() { return super.onmessage; }
      }; })();""")
    rid = _live_run_via_api(page, stack, "mon-states")
    _start_via_api(page, stack, rid)
    page.goto(stack.url + f"/?run={rid}")
    page.get_by_test_id("run-status-panel").wait_for(timeout=20000)
    page.wait_for_function("document.querySelector('[data-testid=status-freshness]')?.textContent.toLowerCase().includes('receiving')", timeout=20000)
    page.wait_for_timeout(1500)
    assert page.get_by_test_id("alerts-none").count() == 1

    # connected but silent: the sample freshness badge and a stale alert, with the stream still reported connected
    page.evaluate("window.__mute = true")
    page.get_by_test_id("alert-stale").wait_for(timeout=20000)
    assert page.get_by_test_id("status-transport").inner_text().lower() == "stream: connected"
    assert page.get_by_test_id("status-freshness").inner_text().lower().startswith("samples: waiting")
    assert page.get_by_test_id("alert-stale").get_attribute("data-level") == "warning"
    href = page.get_by_test_id("alert-stale").get_by_test_id("alert-link").get_attribute("href")
    assert href.startswith("/thermal?") and f"run={rid}" in href

    # the connection drops: transport and freshness are distinct states, and the alert links to the run's chart
    page.evaluate("window.__blockWs = true; window.__ws.forEach((x) => x.close())")
    page.get_by_test_id("alert-transport").wait_for(timeout=30000)
    assert page.get_by_test_id("status-transport").inner_text().lower() == "stream: disconnected"
    assert page.get_by_test_id("alert-transport").get_attribute("data-level") == "error"
    page.get_by_test_id("alert-transport").get_by_test_id("alert-link").click()
    page.get_by_test_id("thermal-data-info").wait_for(timeout=15000)
    assert f"run={rid}" in page.url

    # finished run whose record has no usable samples: explicit states, never an empty chart
    assert page.request.post(f"{stack.url}/api/lab-runs/{rid}/finish", data={"final_notes": "x"}).status == 200
    eid = api(page, stack, f"/api/lab-runs/{rid}")["run"]["experiment_id"]
    path = Storage(stack.data_dir)._exp_dir(eid) / "telemetry_samples.jsonl"
    rows = [json.loads(l) for l in path.read_text().splitlines() if l.strip()]
    assert rows
    path.write_text("".join(json.dumps({**r, "config_revision": r["config_revision"] + 7}) + "\n" for r in rows))   # all of another revision
    page.goto(stack.url + f"/thermal?run={rid}")
    st = wait_state(page, "no-eligible")
    assert "no samples inside its recorded window" in st.inner_text().lower()
    assert page.get_by_test_id("chart-temperature").count() == 0 and page.get_by_test_id("cursor-card").count() == 0
    page.get_by_test_id("monitor-link-overview").click()
    wait_availability(page, "saved record: no eligible samples")
    path.unlink()
    page.goto(stack.url + f"/thermal?run={rid}")
    st = wait_state(page, "unavailable")
    assert "recorded no samples" in st.inner_text().lower()
    page.goto(stack.url + "/thermal?run=nosuchrun")
    wait_state(page, "unavailable")


def test_f_real_server_loss_reports_disconnected(page, stack):
    """A real network fault (the server process is killed), not a mocked socket: the stream is reported disconnected."""
    save_sim(page)
    rid = _live_run_via_api(page, stack, "mon-fault")
    _start_via_api(page, stack, rid)
    page.goto(stack.url + f"/?run={rid}")
    page.get_by_test_id("run-status-panel").wait_for(timeout=20000)
    page.wait_for_function("document.querySelector('[data-testid=status-freshness]')?.textContent.toLowerCase().includes('receiving')", timeout=20000)
    stack.proc.kill()
    stack.proc.wait(10)
    stack.proc = None
    page.get_by_test_id("alert-transport").wait_for(timeout=40000)
    assert page.get_by_test_id("status-transport").inner_text().lower() == "stream: disconnected"
    assert page.get_by_test_id("alert-transport").get_attribute("data-level") == "error"


def _compare_attrs(page, testid):
    el = page.get_by_test_id(testid)
    el.wait_for(timeout=20000)
    return {n: el.get_attribute(f"data-{n}") for n in ("dt", "dp", "step")}


def test_g_tracked_plan_is_run_level_not_a_page_local_rehearsal(page, stack):
    """Explicit plan tracking: Overview compares the run's own samples with the stored plan even with P-T closed; a rehearsal
    alone never makes an Overview alert; unavailable states say why; the values agree after closing and reloading both pages."""
    save_sim(page)
    rid = _live_run_via_api(page, stack, "mon-plan")
    _start_via_api(page, stack, rid)
    time.sleep(4)

    # 1. a rehearsal alone (plan clock running, nothing tracked) never creates an Overview alert or comparison
    page.goto(stack.url + f"/pt-trajectory?run={rid}")
    page.get_by_test_id("plan-track-state").wait_for(timeout=20000)
    assert page.get_by_test_id("plan-track-state").get_attribute("data-state") == "off"
    page.get_by_role("button", name="Start", exact=True).click()
    page.get_by_label("T tolerance (K)").fill("0.05")
    time.sleep(2)
    page.goto(stack.url + f"/?run={rid}")
    page.get_by_test_id("run-status-panel").wait_for(timeout=20000)
    time.sleep(2)
    assert page.get_by_test_id("plan-compare").count() == 0 and page.get_by_test_id("alert-plan").count() == 0

    # 2. track the plan explicitly (a very tight temperature tolerance guarantees a known deviation from the demo plan)
    page.goto(stack.url + f"/pt-trajectory?run={rid}")
    page.get_by_label("T tolerance (K)").fill("0.05")
    page.get_by_test_id("plan-track-start").click()
    page.wait_for_function("document.querySelector('[data-testid=plan-track-state]')?.dataset.state === 'tracking'", timeout=15000)
    page.get_by_test_id("tracked-compare").wait_for(timeout=20000)

    # 3. close P-T entirely: Overview still shows the comparison and the tolerance alert, labelled as a comparison
    page.goto(stack.url + f"/?run={rid}")
    page.get_by_test_id("plan-compare-values").wait_for(timeout=20000)
    page.get_by_test_id("alert-plan").wait_for(timeout=20000)
    assert "not a safety limit" in page.get_by_test_id("alert-plan").inner_text()
    assert page.get_by_test_id("alert-plan").get_attribute("data-level") == "warning"

    # 4. finish the run so the latest sample is fixed, then both pages (reloaded) show the same numbers
    assert page.request.post(f"{stack.url}/api/lab-runs/{rid}/finish", data={"final_notes": "x"}).status == 200
    page.goto(stack.url + f"/?run={rid}")
    ov = _compare_attrs(page, "plan-compare-values")
    page.goto(stack.url + f"/pt-trajectory?run={rid}")
    pt = _compare_attrs(page, "tracked-compare")
    assert ov == pt and ov["dt"] not in ("", None)
    page.reload()
    assert _compare_attrs(page, "tracked-compare") == pt
    page.goto(stack.url + f"/?run={rid}")
    assert _compare_attrs(page, "plan-compare-values") == ov

    # 5. the saved record lists it; stopping removes the comparison and the alert
    tl = api(page, stack, f"/api/portal/runs/{rid}/timeline")["timeline"]
    assert [i["kind"] for i in tl if i["kind"].startswith("plan_tracking")] == ["plan_tracking_started"]
    page.goto(stack.url + f"/pt-trajectory?run={rid}")
    page.get_by_test_id("plan-track-stop").click()
    page.wait_for_function("document.querySelector('[data-testid=plan-track-state]')?.dataset.state === 'off'", timeout=15000)
    page.goto(stack.url + f"/?run={rid}")
    page.get_by_test_id("run-status-panel").wait_for(timeout=15000)
    time.sleep(1.5)
    assert page.get_by_test_id("plan-compare").count() == 0 and page.get_by_test_id("alert-plan").count() == 0


def test_h_plan_comparison_unavailable_states_name_the_reason(page, stack):
    save_sim(page)
    rid = _live_run_via_api(page, stack, "mon-plan-na")
    _start_via_api(page, stack, rid)
    time.sleep(5)
    short = [{"id": "s", "name": "Tiny", "t0C": 8, "t1C": 4, "p0Bar": 60, "p1Bar": 60, "minutes": 0.01}]     # 0.6 s plan window
    r = page.request.post(f"{stack.url}/api/portal/runs/{rid}/plan-tracking",
                          data={"request_id": "na1", "plan": short, "tol_t": 0.5, "tol_p": 2, "time_basis": "elapsed"})
    assert r.status == 200, r.text()
    page.goto(stack.url + f"/?run={rid}")
    na = page.get_by_test_id("plan-compare-unavailable")
    na.wait_for(timeout=20000)
    assert "Plan comparison unavailable" in na.inner_text() and "outside the plan window" in na.inner_text()
    time.sleep(1.5)
    assert page.get_by_test_id("alert-plan").count() == 0                       # unavailable never alerts
    # an imported-style origin is never guessed: a run on an elapsed axis accepts the explicit origin only when it lies in the data
    bad = page.request.post(f"{stack.url}/api/portal/runs/{rid}/plan-tracking",
                            data={"request_id": "na2", "plan": short, "tol_t": 0.5, "tol_p": 2, "time_basis": "elapsed", "origin_x": 1e7})
    assert bad.status == 422 and bad.json()["code"] == "origin_outside_data"


def test_i_imported_run_plan_origin_is_operator_aligned_never_guessed(page, stack):
    save_fixture_csv(page, basis="Absolute")                                    # a known absolute basis: pressure is compared too
    rid = start_review_run(page, "imported plan")
    assert page.request.post(f"{stack.url}/api/lab-runs/{rid}/finish", data={"final_notes": "r"}).status == 200
    page.goto(stack.url + f"/pt-trajectory?run={rid}&basis=timestamp")
    page.get_by_test_id("plan-track-start").wait_for(timeout=20000)
    page.get_by_test_id("plan-track-start").click()                              # no cursor chosen: refused, nothing saved
    assert "never guessed" in page.get_by_test_id("plan-track-error").inner_text()
    assert api(page, stack, f"/api/portal/runs/{rid}/plan-tracking")["tracking"] is None
    page.goto(stack.url + f"/pt-trajectory?run={rid}&basis=timestamp&at={T0 + 60}")
    page.get_by_test_id("plan-track-start").click()
    page.wait_for_function("document.querySelector('[data-testid=plan-track-state]')?.dataset.state === 'tracking'", timeout=15000)
    assert "aligned by the operator" in page.get_by_test_id("plan-track-state").inner_text()
    saved = api(page, stack, f"/api/portal/runs/{rid}/plan-tracking")["tracking"]
    assert saved["origin_kind"] == "operator_aligned" and saved["origin_x"] == T0 + 60 and saved["time_basis"] == "source_timestamp"
    pt = _compare_attrs(page, "tracked-compare")
    page.goto(stack.url + f"/?run={rid}&basis=timestamp")
    assert _compare_attrs(page, "plan-compare-values") == pt
