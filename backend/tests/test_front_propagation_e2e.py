"""Hydrate front propagation (Step 6) acceptance E2E, through the normal UI of the BUILT dashboard.

A a simulated run with a saved image sequence of KNOWN rate (50 µm/s): Run Analysis plots position against elapsed time, the fitted
  rate and its uncertainty parts match, the interval and included marks change the fit, the analysis is saved, reopened after reload and
  after the server restarts, and travels in the run package.
B an uncalibrated sequence stays reviewable in pixels and never shows a physical rate.
Isolated stack per test, synthetic images only. Set MH100_SHOT_DIR to write the desktop screenshot.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import os
import pathlib
import zipfile
from datetime import datetime, timezone

import pytest
from PIL import Image, ImageDraw

from .test_evidence_review_e2e import finished_run, shot
from .test_instrument_setup_e2e import Stack
from .test_run_control_e2e import api, page, stack  # noqa: F401

pytestmark = pytest.mark.browser

CAL = {"um_per_px": 2.5, "um_per_px_sigma": 0.05, "reference": "stage micrometer 2026-02-01"}
V_PX_S, X0, DT, N = 20.0, 30.0, 2.0, 7                  # 20 px/s * 2.5 µm/px = 50 µm/s


def png(x_front, w=400, h=100) -> str:
    im = Image.new("L", (w, h), 30)
    ImageDraw.Draw(im).rectangle([0, 30, int(x_front), 70], fill=180)
    b = io.BytesIO()
    im.save(b, format="PNG")
    return base64.b64encode(b.getvalue()).decode()


def sequence(page, stack, rid, calibration=CAL, tag="q"):
    ids, marks = [], []
    for i in range(N):
        x = X0 + V_PX_S * i * DT
        body = {"request_id": f"{tag}f{i}", "filename": f"seq_{i}.png", "content_base64": png(x),
                "acquired_utc": datetime.fromtimestamp(1_772_532_000.0 + i * DT, timezone.utc).isoformat()}
        if calibration:
            body["calibration"] = calibration
        r = page.request.post(f"{stack.url}/api/portal/runs/{rid}/evidence/frames", data=body)
        assert r.status == 201, r.text()
        fid = r.json()["evidence"]["id"]
        o = page.request.post(f"{stack.url}/api/portal/runs/{rid}/observations", data={"request_id": f"{tag}m{i}", "evidence_id": fid, "kind": "front_position", "x_px": x, "y_px": 50})
        assert o.status == 201, o.text()
        ids.append(fid)
        marks.append(o.json()["observation"]["id"])
    on = page.request.post(f"{stack.url}/api/portal/runs/{rid}/observations", data={"request_id": f"{tag}on", "evidence_id": ids[0], "kind": "candidate_onset", "x_px": 12, "y_px": 50})
    assert on.status == 201
    return ids, marks


def rate_text(page):
    return page.get_by_test_id("ra-rate").inner_text()


def wait_points(page, n):
    page.wait_for_function("(n) => document.querySelectorAll('[data-testid=front-point]').length === n", arg=n, timeout=15000)


def test_a_known_rate_fit_save_reopen_restart_and_package(page, stack, tmp_path):
    rid = finished_run(page, stack)
    ids, marks = sequence(page, stack, rid)
    page.goto(f"{stack.url}/hydrate")
    page.get_by_test_id("growth-view").get_by_text("Run Analysis").click()
    page.get_by_test_id("run-analysis").wait_for()
    page.get_by_test_id("ra-sequence").wait_for(timeout=15000)             # opens on the run in focus, with nothing to pick
    assert page.get_by_test_id("ra-pick-run").count() == 0
    assert page.get_by_test_id("evidence-run-select").input_value() == rid
    assert page.get_by_test_id("ra-mark-row").count() == N
    wait_points(page, N)

    # review the candidate onset and its frame, then pick it as time zero
    page.get_by_test_id("ra-onset-select").select_option(index=1)
    page.wait_for_function("() => document.querySelector('[data-testid=ra-time-zero]')?.innerText.includes('candidate onset')")
    assert page.get_by_test_id("ra-onset-review").get_attribute("href").startswith("/raman-microscope?section=microscope&run=")

    # without the shared-reference declaration: pixels only, with the reason
    assert page.get_by_test_id("ra-rate-card").get_attribute("data-physical") == "no"
    assert "px/s" in rate_text(page) and "share one spatial reference" in page.get_by_test_id("ra-rate-card").inner_text()
    assert page.get_by_test_id("front-chart").get_attribute("data-unit") == "px"
    page.get_by_test_id("ra-shared").check()
    page.wait_for_function("() => document.querySelector('[data-testid=ra-rate-card]')?.dataset.physical === 'yes'", timeout=15000)
    assert rate_text(page) == "50.00 ± 1.00 µm/s"                         # known rate; the 1.00 is the pixel-scale calibration's share
    card = page.get_by_test_id("ra-rate-card").inner_text()
    assert "pixel-scale calibration ±1.00 µm/s" in card and "fit scatter ±0.00 µm/s" in card
    assert page.get_by_test_id("front-chart").get_attribute("data-unit") == "µm"
    assert page.get_by_test_id("front-fit-line").count() == 1 and page.get_by_test_id("residual-point").count() == N
    assert max(abs(float(p.get_attribute("data-residual"))) for p in page.get_by_test_id("residual-point").all()) < 1e-6
    pts = page.get_by_test_id("front-point").all()
    assert abs(float(pts[3].get_attribute("data-pos")) - (X0 + V_PX_S * 6) * 2.5) < 1e-6
    assert abs(float(pts[3].get_attribute("data-t")) - 6.0) < 1e-6                 # elapsed from the onset frame (the first frame here)
    shot(page, "step6-run-analysis.png")

    # an interval and a de-selected mark change the points in the fit
    page.get_by_test_id("ra-from").fill("2")
    page.get_by_test_id("ra-to").fill("10")
    page.wait_for_function("() => document.querySelector('[data-testid=ra-fit-facts]')?.innerText.includes('n = 5 points')", timeout=15000)
    assert page.locator("[data-testid=front-point][data-in-fit=no]").count() == 2
    page.get_by_test_id("ra-include").nth(2).uncheck()
    page.wait_for_function("() => document.querySelector('[data-testid=ra-fit-facts]')?.innerText.includes('n = 4 points')", timeout=15000)
    assert rate_text(page) == "50.00 ± 1.00 µm/s"
    page.get_by_test_id("ra-include").nth(2).check()
    page.wait_for_function("() => document.querySelector('[data-testid=ra-fit-facts]')?.innerText.includes('n = 5 points')", timeout=15000)

    # save, reload, reopen
    page.get_by_test_id("ra-save").click()
    page.get_by_test_id("ra-saved-item").wait_for(timeout=15000)
    assert "analysis=" in page.url
    saved_url = page.url
    page.reload()
    page.get_by_test_id("ra-saved-item").wait_for(timeout=15000)
    page.wait_for_function("() => document.querySelector('[data-testid=ra-fit-facts]')?.innerText.includes('n = 5 points')", timeout=15000)
    assert page.get_by_test_id("ra-from").input_value() == "2" and page.get_by_test_id("ra-shared").is_checked()
    assert rate_text(page) == "50.00 ± 1.00 µm/s"
    saved = api(page, stack, f"/api/portal/runs/{rid}/front-analyses")["analyses"]
    assert len(saved) == 1 and saved[0]["result"]["interval"] == {"t_from_s": 2.0, "t_to_s": 10.0} and saved[0]["result"]["fit"]["n"] == 5

    # the package carries plotted points, interval, rate and the source frame ids
    pkg = page.request.get(f"{stack.url}/api/portal/runs/{rid}/package")
    z = zipfile.ZipFile(io.BytesIO(pkg.body()))
    aid = saved[0]["id"]
    meta = json.loads(z.read(f"run/front_propagation/analysis_{aid}.json"))
    assert meta["physical"]["v_um_s"] == pytest.approx(50.0) and meta["interval"] == {"t_from_s": 2.0, "t_to_s": 10.0} and meta["fit_frame_ids"] == ids[1:6]
    rows = list(csv.DictReader(io.StringIO(z.read(f"run/front_propagation/analysis_{aid}_points.csv").decode())))
    assert len(rows) == N and [r["frame_id"] for r in rows] == ids and [r["in_fit"] for r in rows].count("yes") == 5

    # the server restarts; the finished run's analysis reopens from the stored record
    stack.stop()
    again = Stack(stack.data_dir)
    again.start()
    try:
        pg = page.context.new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.goto(f"{again.url}/hydrate?view=run-analysis&run={rid}&analysis={aid}")
        pg.wait_for_function("() => document.querySelector('[data-testid=ra-rate]')?.innerText.includes('50.00 ± 1.00 µm/s')", timeout=30000)
        assert pg.get_by_test_id("ra-from").input_value() == "2" and pg.get_by_test_id("ra-shared").is_checked()
        assert not pg.errors
    finally:
        again.stop()
    assert not page.errors


def test_b_uncalibrated_sequence_is_reviewable_in_pixels_only(page, stack):
    rid = finished_run(page, stack)
    sequence(page, stack, rid, calibration=None, tag="u")
    page.goto(f"{stack.url}/hydrate?view=run-analysis&run={rid}")
    page.get_by_test_id("ra-sequence").wait_for(timeout=15000)
    page.get_by_test_id("ra-shared").check()
    page.wait_for_function("() => document.querySelector('[data-testid=ra-rate]')?.innerText.includes('px/s')", timeout=15000)
    assert page.get_by_test_id("ra-rate-card").get_attribute("data-physical") == "no"
    txt = page.get_by_test_id("ra-rate-card").inner_text()
    assert "pixel scale" in txt and "µm/s" not in page.get_by_test_id("ra-rate").inner_text()
    assert page.get_by_test_id("front-chart").get_attribute("data-unit") == "px"
    assert "µm" not in page.get_by_test_id("ra-chart-card").inner_text()
    assert "20.000" in rate_text(page)                                         # 20 px/s, reviewable without a scale
    assert not page.errors
