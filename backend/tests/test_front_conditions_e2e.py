"""Step 7 acceptance E2E, through the normal UI of the BUILT dashboard.

Three imported-data review runs with KNOWN pressure and a known temperature ramp, each with a saved image sequence of known rate:
  cold   3 degC start, 50 um/s     warm   6 degC start, 25 um/s     bare   uncalibrated (pixels only)
Run Analysis shows the conditions of the saved fit interval and opens exactly that window in Thermal & Pressure; Kinetics & Figure Studio
plots rate against subcooling with uncertainty bars, leaves the px/s analysis out, and exports the traceable CSV.
Isolated stack per test, synthetic images only. Set MH100_SHOT_DIR to write the desktop screenshots."""
from __future__ import annotations

import base64
import csv
import io
from datetime import datetime, timezone

import pytest
from PIL import Image, ImageDraw

from .test_evidence_review_e2e import shot
from .test_run_control_e2e import _start_via_api, api, page, stack  # noqa: F401

pytestmark = pytest.mark.browser

CAL = {"um_per_px": 2.5, "um_per_px_sigma": 0.05, "reference": "stage micrometer 2026-02-01"}
X0, DT, N = 30.0, 2.0, 7
START = 1_772_532_000                                   # 2026-03-03T10:00:00Z
P_BAR = 60.0


def png(x_front, w=400, h=100) -> str:
    im = Image.new("L", (w, h), 30)
    ImageDraw.Draw(im).rectangle([0, 30, int(x_front), 70], fill=180)
    b = io.BytesIO()
    im.save(b, format="PNG")
    return base64.b64encode(b.getvalue()).decode()


def review_run(page, stack, name, t0_c):
    lines = ["timestamp,rail_c,p_bar"] + [f"{datetime.fromtimestamp(START + i, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')},{t0_c + 0.01 * i:.4f},{P_BAR}" for i in range(120)]
    r = page.request.post(f"{stack.url}/api/setup/config", data={"mode": "CSV_IMPORT", "csv": dict(
        filename=f"{name}.csv", content="\n".join(lines) + "\n", time_column="timestamp", time_kind="timestamp", timezone="UTC", temperature_column="rail_c",
        temperature_unit="degC", pressure_column="p_bar", pressure_unit="bar", pressure_basis="absolute")})
    assert r.status == 200, r.text()
    run = page.request.post(f"{stack.url}/api/lab-runs", data={"template_id": "B", "name": name, "gas": "CH4", "liquid": "water", "capillary": {"id": "cap-1"}, "idempotency_key": name})
    assert run.status == 200, run.text()
    rid = run.json()["run"]["run_id"]
    _start_via_api(page, stack, rid)
    assert page.request.post(f"{stack.url}/api/lab-runs/{rid}/finish", data={"final_notes": "reviewed"}).status == 200
    return rid


def analysed(page, stack, rid, rate_px_s, calibration=CAL, tag="q"):
    marks = []
    for i in range(N):
        x = X0 + rate_px_s * i * DT
        body = {"request_id": f"{tag}f{i}", "filename": f"seq_{i}.png", "content_base64": png(x), "alignment": {"offset_s": 0.0},
                "acquired_utc": datetime.fromtimestamp(START + i * DT, timezone.utc).isoformat()}
        if calibration:
            body["calibration"] = calibration
        r = page.request.post(f"{stack.url}/api/portal/runs/{rid}/evidence/frames", data=body)
        assert r.status == 201, r.text()
        fid = r.json()["evidence"]["id"]
        o = page.request.post(f"{stack.url}/api/portal/runs/{rid}/observations", data={"request_id": f"{tag}m{i}", "evidence_id": fid, "kind": "front_position", "x_px": x, "y_px": 50})
        assert o.status == 201, o.text()
        marks.append(o.json()["observation"]["id"])
    a = page.request.post(f"{stack.url}/api/portal/runs/{rid}/front-analyses", data={"request_id": f"{tag}-a", "mark_ids": marks, "shared_reference": True})
    assert a.status == 201, a.text()
    return a.json()["analysis"]["id"]


def test_a_conditions_chart_window_comparison_and_csv(page, stack):
    cold = review_run(page, stack, "cold", 3.0)
    ac = analysed(page, stack, cold, 20.0)                       # 50 um/s
    warm = review_run(page, stack, "warm", 6.0)
    aw = analysed(page, stack, warm, 10.0)                       # 25 um/s
    bare = review_run(page, stack, "bare", 3.0)
    ab = analysed(page, stack, bare, 20.0, calibration=None, tag="u")

    # reopen a finished run's saved analysis: the conditions of exactly its fit interval
    page.goto(f"{stack.url}/hydrate?view=run-analysis&run={cold}&analysis={ac}")
    page.get_by_test_id("ra-conditions").wait_for(timeout=20000)
    assert "13 samples" in page.get_by_test_id("ra-cond-coverage").inner_text()
    assert "60.00 bar" in page.get_by_test_id("ra-cond-pressure").inner_text() and "basis absolute" in page.get_by_test_id("ra-cond-pressure").inner_text()
    assert "not in the fluid" in page.get_by_test_id("ra-cond-temp").inner_text()
    sub = page.get_by_test_id("ra-cond-subcooling").inner_text()
    assert "ESTIMATED" in sub and "measured by the rail sensor" in sub and "not included" in sub
    page.get_by_test_id("ra-conditions").scroll_into_view_if_needed()
    shot(page, "step7-conditions.png")

    # the chart link opens Thermal & Pressure on exactly that window
    page.get_by_test_id("ra-open-chart").click()
    page.get_by_test_id("window-from").wait_for(timeout=20000)
    assert page.get_by_test_id("window-from").input_value().startswith("2026-03-03T10:00:00")
    assert page.get_by_test_id("window-to").input_value().startswith("2026-03-03T10:00:12")

    # the comparison: two physical rates against subcooling, the pixel-only analysis listed but not plotted
    page.goto(f"{stack.url}/kinetics")
    page.get_by_role("tab", name="Front rate vs subcooling").click()
    page.get_by_test_id("front-comparison").wait_for()
    page.wait_for_function("() => document.querySelector('[data-testid=fc-count]')?.textContent.startsWith('2 of 3')", timeout=20000)
    pts = {p.get_attribute("data-analysis"): p for p in page.get_by_test_id("rate-point").all()}
    assert set(pts) == {str(ac), str(aw)} and str(ab) not in pts
    rc, rw = float(pts[str(ac)].get_attribute("data-rate")), float(pts[str(aw)].get_attribute("data-rate"))
    sc, sw = float(pts[str(ac)].get_attribute("data-subcooling")), float(pts[str(aw)].get_attribute("data-subcooling"))
    assert abs(rc - 50.0) < 1e-6 and abs(rw - 25.0) < 1e-6 and abs((sc - sw) - 3.0) < 0.05       # the colder run has ~3 K more subcooling and the faster front
    assert page.get_by_test_id("rate-ybar").count() == 2 and page.get_by_test_id("rate-xbar").count() == 2
    assert page.get_by_test_id("fc-source-cell").first.inner_text().lower().startswith("imported data")
    assert {p.get_attribute("data-source") for p in page.get_by_test_id("rate-point").all()} == {"CSV_IMPORT"}
    page.get_by_test_id("fc-source").select_option("SIMULATION")
    page.wait_for_function("() => document.querySelector('[data-testid=fc-count]')?.textContent.startsWith('0 of 3')", timeout=20000)
    assert "not the selected source" in page.locator("[data-testid=fc-row]").first.inner_text()
    page.get_by_test_id("fc-source").select_option("")
    page.wait_for_function("() => document.querySelector('[data-testid=fc-count]')?.textContent.startsWith('2 of 3')", timeout=20000)
    bare_row = page.locator("[data-testid=fc-row]", has_text="px/s").first
    assert bare_row.get_attribute("data-plotted") == "no" and "no physical rate" in bare_row.inner_text()
    page.get_by_test_id("rate-chart").scroll_into_view_if_needed()
    shot(page, "step7-rate-vs-subcooling.png")

    # the first plot is on the measured rail basis and its CSV link uses the same basis; the fluid estimate is opt-in and lower by exactly the offset
    assert page.get_by_test_id("fc-basis").input_value() == "rail" and "subcooling_basis=rail" in page.get_by_test_id("fc-csv").get_attribute("href")
    assert {p.get_attribute("data-basis") for p in page.get_by_test_id("rate-point").all()} == {"rail"}
    page.get_by_test_id("fc-basis").select_option("fluid_estimate")
    page.wait_for_function("() => [...document.querySelectorAll('[data-testid=rate-point]')].every(p => p.dataset.basis === 'fluid_estimate')", timeout=20000)
    assert "provisional" in page.get_by_test_id("front-comparison").inner_text()
    est_sc = float(page.locator(f"[data-testid=rate-point][data-analysis='{ac}']").get_attribute("data-subcooling"))
    assert abs((sc - est_sc) - 0.34) < 1e-6
    page.get_by_test_id("fc-basis").select_option("rail")
    page.wait_for_function("() => [...document.querySelectorAll('[data-testid=rate-point]')].every(p => p.dataset.basis === 'rail')", timeout=20000)
    page.get_by_test_id("fc-water-min").fill("0.5")
    page.wait_for_function("() => document.querySelector('[data-testid=fc-count]')?.textContent.startsWith('0 of 3')", timeout=20000)
    assert "no water flow reading" in page.locator("[data-testid=fc-row]").first.inner_text()
    page.get_by_test_id("fc-water-min").fill("")
    page.wait_for_function("() => document.querySelector('[data-testid=fc-count]')?.textContent.startsWith('2 of 3')", timeout=20000)

    # open the analysis behind a point from the comparison
    page.locator(f"[data-testid=rate-point][data-analysis='{ac}']").click()
    page.get_by_test_id("fc-detail").wait_for()
    assert "stage micrometer 2026-02-01" in page.get_by_test_id("fc-detail").inner_text()
    page.get_by_test_id("fc-open-analysis").click()
    page.get_by_test_id("ra-conditions").wait_for(timeout=20000)

    # the CSV carries run ids, analysis ids, intervals, calibration references and links back to the frames
    text = page.request.get(f"{stack.url}/api/portal/front-analyses/compare.csv").text()
    rows = {r["analysis_id"]: r for r in csv.DictReader(io.StringIO(text))}
    r1 = rows[str(ac)]
    assert r1["plotted"] == "yes" and r1["run_id"] == cold and r1["calibration_reference"] == CAL["reference"] and float(r1["interval_t_to_s"]) == pytest.approx((N - 1) * DT)
    assert len(r1["frame_links"].split(";")) == N and r1["frame_links"].split(";")[0].startswith(f"/experiments/{cold}?tab=evidence")
    assert r1["subcooling_basis"] == "rail" and float(r1["subcooling_k"]) == pytest.approx(sc)                       # the CSV matches the first plot
    assert rows[str(ab)]["plotted"] == "no" and rows[str(ab)]["rate_um_s"] == ""
    assert not page.errors
