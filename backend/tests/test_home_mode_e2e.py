"""Home mode acceptance, through the BUILT dashboard: lab app -> exported .zip -> a separate home app with its own empty folder.

At the lab a simulated CO2 run gets a calibrated image sequence of KNOWN front rate (50 µm/s), a reviewed onset bracket, an operator
note, a saved front fit and a figure. At home, with the lab app stopped and every request that is not to this computer refused, the
run opens from the package alone: same identity, evidence, note, review, eligibility, calibration, fit and figure. A second figure
is saved there and both survive a restart. Synthetic images only. Set MH100_SHOT_DIR to write screenshots.
"""
from __future__ import annotations

import hashlib
import io
import json
import zipfile

import pytest

from .test_evidence_review_e2e import shot
from .test_front_propagation_e2e import sequence
from .test_instrument_setup_e2e import Stack
from .test_run_control_e2e import api, page, save_sim, stack  # noqa: F401

pytestmark = pytest.mark.browser
NOTE = "Frost ring at 3 o'clock; heater label B-7 (distinctive)"


def post(page, url, body, ok=(200, 201)):
    r = page.request.post(url, data=body)
    assert r.status in ok, r.text()
    return r.json()


def lab_run(page, url, name, seconds=4):
    body = {"template_id": "B", "name": name, "gas": "CO2", "liquid": "water", "capillary": {"id": "cap-1"},
            "params": {"pressure_bar": 26.5, "subcooling_k": 3}, "idempotency_key": name}
    rid = post(page, f"{url}/api/lab-runs", body)["run"]["run_id"]
    for item in ("calibration_reviewed", "configuration_reviewed", "scope_acknowledged"):
        post(page, f"{url}/api/lab-runs/{rid}/checklist", {"item": item, "confirmed": True})
    post(page, f"{url}/api/lab-runs/{rid}/start", {})
    page.wait_for_timeout(seconds * 1000)
    post(page, f"{url}/api/lab-runs/{rid}/finish", {"final_notes": "done"})
    return rid


def figure(page, url, rid, title, runs):
    return post(page, f"{url}/api/portal/runs/{rid}/figures", {"request_id": title, "spec": {"title": title, "series": [
        {"run": r, "field": "rail_temperature_c", "offset_s": 0} for r in runs]}})["figure"]


def what_the_run_says(page, url, rid):
    run = f"/api/portal/runs/{rid}"
    stack = type("S", (), {"url": url})
    detail = api(page, stack, run)["record"]
    return {"identity": [detail[k] for k in ("run_id", "experiment_id", "title", "serial")], "notes": [a["text"] for a in detail["annotations"]],
            "telemetry": api(page, stack, f"{run}/telemetry")["samples"], "evidence": api(page, stack, f"{run}/evidence")["evidence"],
            "review": api(page, stack, f"/api/run-review/runs/{rid}")["outcomes"], "eligibility": api(page, stack, f"{run}/eligibility")["analyses"],
            "fits": api(page, stack, f"{run}/front-analyses")["analyses"], "timeline": api(page, stack, f"{run}/timeline")}


class HomeStack(Stack):
    def start(self):
        with pytest.MonkeyPatch.context() as m:
            m.setenv("MH100_HOME", "1")
            super().start()


def choose(pg, name, content):
    pg.locator("input[type=file]").set_input_files({"name": name, "mimeType": "application/zip", "buffer": content})


def message(pg, text):
    pg.wait_for_function("(t) => document.querySelector('[data-testid=reopen-message]')?.innerText.includes(t)", arg=text, timeout=30000)


def test_a_run_goes_home_is_analysed_offline_and_survives_a_restart(page, stack, tmp_path):
    # ---- at the lab
    save_sim(page)
    other = lab_run(page, stack.url, "second coating")
    rid = lab_run(page, stack.url, "CO2 baseline")
    frames, marks = sequence(page, stack, rid)
    portal = f"{stack.url}/api/portal/runs/{rid}"
    post(page, f"{portal}/notes", {"text": NOTE, "request_id": "n"})
    post(page, f"{stack.url}/api/run-review/runs/{rid}/outcomes", {
        "outcome": "hydrate onset", "verdict": "onset_confirmed", "reason": "front seen", "links": [{"kind": "frame", "id": frames[1]}],
        "detection": "optical_candidate", "confidence": "moderate", "method": "dark front", "onset_observation": frames[1], "last_negative_observation": frames[0]})
    post(page, f"{portal}/front-analyses", {"mark_ids": marks, "shared_reference": True, "request_id": "fit"})
    first = figure(page, stack.url, rid, "Baseline temperature", [rid])
    figure(page, stack.url, rid, "Both coatings", [rid, other])
    lab = what_the_run_says(page, stack.url, rid)
    assert lab["fits"][0]["result"]["physical"]["v_um_s"] == pytest.approx(50.0)
    page.goto(f"{stack.url}/experiments/{rid}")
    with page.expect_download(timeout=60000) as d:                                     # exported from the Experimental Portal
        page.get_by_test_id("download-package").click()
    package = open(d.value.path(), "rb").read()
    z = zipfile.ZipFile(io.BytesIO(package))
    stack.stop()

    # ---- at home
    home = HomeStack(tmp_path / "home")
    home.start()
    outside = []
    ctx = page.context.browser.new_context(viewport={"width": 1440, "height": 1000}, locale="en-US")
    ctx.route(lambda url: not url.startswith(home.url), lambda r: (outside.append(r.request.url), r.abort()))
    pg = ctx.new_page()
    pg.errors = []
    pg.on("pageerror", lambda e: pg.errors.append(str(e)))
    try:
        pg.goto(home.url)
        pg.get_by_test_id("home-banner").wait_for(timeout=20000)
        pg.get_by_test_id("reopen-none").wait_for(timeout=20000)                         # starts here, empty
        assert pg.get_by_text("Instrument Setup", exact=True).count() == 0 and pg.get_by_text("Protocols & Run Control", exact=True).count() == 0

        # a damaged package: said so, and nothing shows up
        bad = bytearray(package)
        at = z.getinfo("run/run.json").header_offset + 80
        bad[at:at + 40] = bytes(b ^ 0xFF for b in bad[at:at + 40])
        choose(pg, "damaged.zip", bytes(bad))
        message(pg, "damaged")
        assert api(pg, home, "/api/portal/runs")["runs"] == []

        choose(pg, "run.zip", package)
        message(pg, "Added to your home workspace")
        pg.get_by_test_id("home-open-run").wait_for()
        assert "second coating" in pg.get_by_test_id("home-missing").inner_text()         # the other run is named, not silently left out
        pg.get_by_test_id("home-check").click()
        pg.get_by_test_id("home-check-result").wait_for(timeout=20000)
        text = pg.get_by_test_id("home-check-result").inner_text()
        assert "original files match the package" in text and "eligibility is the same" in text
        shot(pg, "home-package.png")
        assert what_the_run_says(pg, home.url, rid) == lab and NOTE in lab["notes"]
        for f in json.loads(z.read("MH100_EXPERIMENT_MANIFEST.json"))["files"]:
            stored = home.data_dir / "experiments" / lab["identity"][1] / f["path"]
            assert hashlib.sha256(stored.read_bytes()).hexdigest() == f["sha256"]

        # the saved fit, with its calibration share of the uncertainty
        pg.goto(f"{home.url}/hydrate?view=run-analysis&run={rid}&analysis={lab['fits'][0]['id']}")
        pg.wait_for_function("() => document.querySelector('[data-testid=ra-rate]')?.innerText.includes('50.00 ± 1.00 µm/s')", timeout=30000)
        shot(pg, "home-growth.png")

        # the figure again from its recipe, then a second one made here
        pg.goto(f"{home.url}/kinetics?run={rid}")
        saved = pg.get_by_test_id("rf-saved")
        saved.first.wait_for(timeout=20000)
        saved.filter(has_text="Baseline temperature").get_by_role("button", name="Reopen").click()
        pg.wait_for_function("() => document.querySelector('[data-testid=rf-match]')?.innerText.includes('data matches what was saved')", timeout=20000)
        pg.get_by_test_id("rf-title").fill("Made at home")
        pg.get_by_test_id("rf-field-0").select_option("rail_temperature_c")
        pg.get_by_test_id("rf-offset-0").fill("5")
        pg.get_by_test_id("rf-save").click()
        saved.filter(has_text="Made at home").wait_for(timeout=20000)
        shot(pg, "home-figures.png")

        # the same package again, and a different record under the same run id
        pg.goto(f"{home.url}/packages")
        choose(pg, "run.zip", package)
        message(pg, "already in your home workspace")
        from .test_home_workspace import repack
        rec = json.loads(z.read("run/record.json"))
        rec["tables"]["experiments"][0]["title"] = "Another run with this id"
        choose(pg, "conflict.zip", repack(package, {"run/record.json": json.dumps(rec).encode()}))
        message(pg, "already has a different record for run " + rid)
        shot(pg, "home-conflict.png")
        figures = {f["spec"]["title"]: f["id"] for f in api(pg, home, f"/api/portal/runs/{rid}/figures")["figures"]}
        assert figures["Baseline temperature"] == first["id"] and len(figures) == 3

        # restart: both figures open again
        home.stop()
        home.start()
        for title in ("Baseline temperature", "Made at home"):
            assert api(pg, home, f"/api/portal/runs/{rid}/figures/{figures[title]}")["matches_saved"] is True
        assert "second coating" in json.dumps(api(pg, home, "/api/packages")) and not pg.errors
        assert outside == []                                                              # nothing was fetched from anywhere else
        assert (home.data_dir / "reopened_packages").is_dir()
    finally:
        home.stop()
        ctx.close()
    assert not page.errors
