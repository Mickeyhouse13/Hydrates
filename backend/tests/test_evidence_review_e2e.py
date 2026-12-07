"""Imaging & Raman evidence review acceptance E2E (Step 5), driven through the normal UI of the BUILT dashboard.

A simulated run -> import a frame, mark candidate onset and front position, reload, reopen the same frame from the portal;
  an uncalibrated frame shows pixel coordinates only, a verified-scale frame shows a scale bar.
B LabSpec text export: preview, plotted values against the fixture, peak annotation, reload, raw next to the processed result,
  malformed input leaves no partial record.
C aligned and unaligned evidence: only the aligned one links to the chart interval; both stay with the run after the source changes.
D run package carries originals, observations and provenance; saved evidence opens with the instrument disconnected.
Isolated stack per test, fixtures only. Set MH100_SHOT_DIR to write the desktop screenshots.
"""
from __future__ import annotations

import io
import json
import os
import pathlib
import time
import zipfile

import pytest
from PIL import Image, ImageDraw

from .test_instrument_setup_e2e import Stack
from .test_run_control_e2e import _live_run_via_api, _start_via_api, api, page, save_csv, save_sim, stack  # noqa: F401

pytestmark = pytest.mark.browser

FIXTURE = pathlib.Path(__file__).parent / "fixtures" / "labspec_sample_export.txt"


def shot(page, name):
    d = os.environ.get("MH100_SHOT_DIR")
    if d:
        pathlib.Path(d).mkdir(parents=True, exist_ok=True)
        page.screenshot(path=str(pathlib.Path(d) / name))


def make_png(path: pathlib.Path, w=640, h=480, seed=0):
    im = Image.new("L", (w, h), 40 + seed)
    dr = ImageDraw.Draw(im)
    for i in range(0, w, 40):
        dr.line([(i, 0), (i, h)], fill=70 + seed)
    dr.ellipse([w * 0.4, h * 0.3, w * 0.6, h * 0.5], outline=200, width=3)
    im.save(path)
    return path


def finished_run(page, stack, name="evid-run", seconds=5):
    save_sim(page)
    page.wait_for_function("fetch('/api/setup/samples').then(r=>r.json()).then(d=>d.samples.length>=2)", timeout=20000)
    rid = _live_run_via_api(page, stack, name)
    _start_via_api(page, stack, rid)
    time.sleep(seconds)
    r = page.request.post(f"{stack.url}/api/lab-runs/{rid}/finish", data={"final_notes": "done"})
    assert r.status == 200, r.text()
    return rid


def evidence(page, stack, rid):
    return api(page, stack, f"/api/portal/runs/{rid}/evidence")["evidence"]


def import_frame_ui(page, png, calibration=None):
    page.get_by_test_id("frame-import-open").click()
    page.get_by_test_id("frame-file").set_input_files(str(png))
    if calibration:
        um, sigma, ref = calibration
        page.get_by_test_id("frame-um").fill(str(um))
        page.get_by_test_id("frame-sigma").fill(str(sigma))
        page.get_by_test_id("frame-calref").fill(ref)
    page.get_by_test_id("frame-import-submit").click()
    page.get_by_test_id("frame-import").wait_for(state="detached", timeout=15000)


def click_frame(page, fx, fy):
    page.get_by_test_id("frame-viewer").click(position={"x": None, "y": None} if False else _pos(page, fx, fy))


def _pos(page, fx, fy):
    box = page.get_by_test_id("frame-image").bounding_box()
    return {"x": box["width"] * fx, "y": box["height"] * fy}


def test_a_frame_import_marks_reload_and_portal_reopen(page, stack, tmp_path):
    rid = finished_run(page, stack)
    png = make_png(tmp_path / "frame_A.png")
    page.goto(f"{stack.url}/imaging?run={rid}")
    page.get_by_test_id("run-frame-evidence").wait_for()
    page.get_by_test_id("frame-none").wait_for(timeout=15000)
    import_frame_ui(page, png)
    page.get_by_test_id("frame-viewer").wait_for()
    # uncalibrated: pixel coordinates only
    assert "pixel coordinates only" in page.get_by_test_id("frame-calibration").inner_text()
    assert page.get_by_test_id("scale-bar").count() == 0
    assert page.get_by_test_id("frame-run-id").inner_text().endswith(rid)
    assert "no acquisition timestamp recorded" in page.get_by_test_id("frame-acquired").inner_text()
    assert page.get_by_test_id("frame-source").inner_text().startswith("Source: imported file")
    page.wait_for_function("() => { const i = document.querySelector('[data-testid=frame-image]'); return i && i.complete && i.naturalWidth > 0; }")
    # candidate onset, then front position
    page.get_by_test_id("frame-viewer").click(position=_pos(page, 0.5, 0.4))
    coords = page.get_by_test_id("mark-pending-coords").inner_text()
    assert "px" in coords and "µm" not in coords
    page.get_by_test_id("mark-save").click()
    page.get_by_test_id("mark-candidate_onset").wait_for()
    page.get_by_text("Front position", exact=True).first.click()
    page.get_by_test_id("frame-viewer").click(position=_pos(page, 0.75, 0.6))
    page.get_by_test_id("mark-save").click()
    page.get_by_test_id("mark-front_position").wait_for()
    shot(page, "step5-frame-annotation.png")
    expect_on = float(page.get_by_test_id("mark-candidate_onset").get_attribute("data-x"))
    expect_fr = (float(page.get_by_test_id("mark-front_position").get_attribute("data-x")), float(page.get_by_test_id("mark-front_position").get_attribute("data-y")))
    assert abs(expect_on - 320) < 2.5 and abs(expect_fr[0] - 480) < 2.5 and abs(expect_fr[1] - 288) < 2.5
    assert "µm" not in page.get_by_test_id("mark-list").inner_text()           # no physical distance without a verified scale

    # reload: the same frame and the same pixel coordinates
    page.reload()
    page.get_by_test_id("mark-candidate_onset").wait_for(timeout=15000)
    assert float(page.get_by_test_id("mark-candidate_onset").get_attribute("data-x")) == expect_on
    saved = [o for e in evidence(page, stack, rid) for o in e["observations"]]
    assert {o["kind"] for o in saved} == {"candidate_onset", "front_position"} and all(o["data"]["image_width_px"] == 640 for o in saved)

    # reopen the same frame from the portal (exact item) and from the log
    page.goto(f"{stack.url}/experiments/{rid}?tab=evidence")
    page.get_by_test_id("evidence-imported").wait_for(timeout=15000)
    assert "2 observations" in page.get_by_test_id("evidence-obs-count").inner_text().lower()
    page.get_by_role("button", name="Open", exact=True).click()
    viewer = page.get_by_test_id("evidence-viewer")
    viewer.wait_for()
    page.wait_for_function("() => { const i = document.querySelector('[data-testid=evidence-viewer] img'); return i && i.complete && i.naturalWidth > 0; }")
    assert viewer.get_by_test_id("mark-front_position").count() == 1 and viewer.get_by_test_id("mark-candidate_onset").count() == 1
    assert "pixel coordinates only" in viewer.get_by_test_id("evidence-calibration").inner_text()
    url_with_item = page.url
    assert "item=" in url_with_item
    page.goto(url_with_item)                                                   # the address alone reopens the same frame
    page.get_by_test_id("evidence-viewer").wait_for(timeout=15000)
    assert page.get_by_test_id("mark-candidate_onset").count() == 1
    page.get_by_test_id("evidence-open-review").click()                       # ... and back to the marking view
    page.get_by_test_id("mark-front_position").wait_for(timeout=15000)

    # a second frame with a verified scale gets a scale bar and a physical separation
    png2 = make_png(tmp_path / "frame_B.png", seed=10)
    page.goto(f"{stack.url}/imaging?run={rid}")
    page.get_by_test_id("frame-import-open").wait_for()
    import_frame_ui(page, png2, calibration=(2.5, 0.1, "stage micrometer 2026-02-01"))
    page.get_by_test_id("scale-bar").wait_for()
    assert "stage micrometer 2026-02-01" in page.get_by_test_id("frame-calibration").inner_text()
    page.get_by_test_id("frame-viewer").click(position=_pos(page, 0.3, 0.3))
    page.get_by_test_id("mark-save").click()
    page.get_by_text("Front position", exact=True).first.click()
    page.get_by_test_id("frame-viewer").click(position=_pos(page, 0.6, 0.3))
    page.get_by_test_id("mark-save").click()
    page.get_by_test_id("mark-separation").wait_for()
    assert "µm" in page.get_by_test_id("mark-separation").inner_text()
    assert not page.errors


def test_b_labspec_import_plot_peak_processing_and_malformed_input(page, stack, tmp_path):
    rid = finished_run(page, stack)
    page.goto(f"{stack.url}/raman?run={rid}")
    page.get_by_test_id("raman-none").wait_for(timeout=15000)

    # malformed first: an error and NO record
    bad = tmp_path / "bad.txt"
    bad.write_text("Raman shift (cm-1)\tIntensity\n" + "\n".join(f"{2850 + i}\t{100 + i}" for i in range(9)) + "\n2859\tnan\n")
    page.get_by_test_id("raman-import-open").click()
    assert "tab" in page.get_by_test_id("raman-formats").inner_text() and "cm-1" in page.get_by_test_id("raman-formats").inner_text()
    page.get_by_test_id("raman-file").set_input_files(str(bad))
    err = page.get_by_test_id("raman-import-error")
    err.wait_for()
    assert "non-finite" in err.inner_text() and page.get_by_test_id("raman-import-submit").count() == 0
    assert evidence(page, stack, rid) == []

    # the fixture: preview first (nothing saved), then save
    page.get_by_test_id("raman-file").set_input_files(str(FIXTURE))
    page.get_by_test_id("raman-preview-facts").wait_for()
    facts = page.get_by_test_id("raman-preview-facts").inner_text().lower()
    assert "201 points" in facts and "delimiter: tab" in facts and "units stated" in facts
    assert "Laser (nm)" in page.get_by_test_id("raman-header-table").inner_text()
    assert evidence(page, stack, rid) == []                                    # preview saves nothing
    page.get_by_test_id("raman-location").fill("capillary 2, 3 mm from inlet")
    page.get_by_test_id("raman-import-submit").click()
    page.get_by_test_id("raman-import").wait_for(state="detached", timeout=15000)
    plot = page.get_by_test_id("raman-plot")
    plot.wait_for()
    page.wait_for_function("() => document.querySelector('[data-testid=raman-plot]')?.dataset.points === '201'", timeout=15000)

    # plotted values against the fixture (same scaling the plot uses)
    xs, ys = [], []
    for line in FIXTURE.read_text().splitlines():
        if line.startswith("#") or line.startswith("Raman"):
            continue
        a, b = line.split("\t")
        xs.append(float(a)); ys.append(float(b))
    W, H, PL, PB, PT, PR = 640, 260, 56, 34, 12, 12
    sx = lambda x: PL + (x - min(xs)) / (max(xs) - min(xs)) * (W - PL - PR)
    sy = lambda y: H - PB - (y - min(ys)) / (max(ys) - min(ys)) * (H - PB - PT)
    pts = [tuple(map(float, p.split(","))) for p in plot.locator("polyline").first.get_attribute("points").split()]
    assert len(pts) == 201
    assert all(abs(px - sx(x)) < 1e-3 and abs(py - sy(y)) < 1e-3 for (px, py), x, y in zip(pts, xs, ys))
    assert "capillary 2" in page.get_by_test_id("raman-location-shown").inner_text()
    assert "not recorded" in page.get_by_test_id("raman-acquired").inner_text()        # nothing was filled in

    # annotate a peak at 2904 cm-1, reload, confirm
    box = plot.bounding_box()
    page.get_by_test_id("raman-plot").click(position={"x": box["width"] * sx(2904.0) / W, "y": box["height"] * 0.5})
    assert "2904.0 cm⁻¹" in page.get_by_test_id("peak-pending").inner_text()
    page.get_by_test_id("peak-save").click()
    page.get_by_test_id("peak-manual").wait_for()
    page.reload()
    page.get_by_test_id("peak-manual").wait_for(timeout=15000)
    assert page.get_by_test_id("peak-status").inner_text().lower() == "manual marker"
    page.get_by_test_id("peak-assignment").fill("sI large-cavity C-H stretch")
    page.get_by_test_id("peak-confirm").click()
    page.get_by_test_id("peak-confirmed").wait_for()

    # processing: raw survives alongside the saved processed result with its parameters
    raw_points = plot.locator("polyline").first.get_attribute("points")
    page.get_by_test_id("proc-preview").click()
    page.get_by_test_id("proc-suggestions").wait_for()
    assert page.get_by_test_id("raman-plot").get_attribute("data-view") == "processed"
    page.get_by_test_id("proc-save").click()
    page.get_by_test_id("proc-history-item").wait_for(timeout=15000)
    shot(page, "step5-raman-review.png")
    page.reload()
    page.get_by_test_id("proc-history-item").wait_for(timeout=15000)
    page.get_by_test_id("proc-history-item").click()
    page.wait_for_function("() => document.querySelector('[data-testid=raman-plot]')?.dataset.view === 'processed'")
    page.get_by_text("Raw", exact=True).first.click()
    page.wait_for_function("() => document.querySelector('[data-testid=raman-plot]')?.dataset.view === 'raw'")
    assert page.get_by_test_id("raman-plot").locator("polyline").first.get_attribute("points") == raw_points
    ev = evidence(page, stack, rid)
    assert len(ev) == 1 and len(ev[0]["processing"]) == 1
    proc = ev[0]["processing"][0]
    meta = json.loads(page.request.get(f"{stack.url}/api/portal/runs/{rid}/evidence/file", params={"path": proc["file"].replace(".csv", ".json")}).text())
    import hashlib
    raw_csv = page.request.get(f"{stack.url}/api/portal/runs/{rid}/evidence/file", params={"path": ev[0]["file"]}).body()
    assert meta["parameters"]["baseline"] == {"method": "polynomial", "order": 3, "iterations": 50}
    assert meta["input_sha256"] == hashlib.sha256(raw_csv).hexdigest()                 # the processed result names the raw spectrum it came from
    assert not page.errors


def _api_frame(page, stack, rid, png, **kw):
    import base64
    body = {"filename": png.name, "content_base64": base64.b64encode(png.read_bytes()).decode(), **kw}
    r = page.request.post(f"{stack.url}/api/portal/runs/{rid}/evidence/frames", data=body)
    assert r.status == 201, r.text()
    return r.json()["evidence"]


def test_c_aligned_and_unaligned_evidence_and_source_switch(page, stack, tmp_path):
    rid = finished_run(page, stack, seconds=6)
    aligned = _api_frame(page, stack, rid, make_png(tmp_path / "aligned.png"), request_id="al", alignment={"offset_s": 2.0}, acquired_utc="2026-03-03T10:00:00Z")
    plain = _api_frame(page, stack, rid, make_png(tmp_path / "plain.png", seed=5), request_id="pl")
    for ev in (aligned, plain):
        r = page.request.post(f"{stack.url}/api/portal/runs/{rid}/observations", data={"request_id": "o-" + ev["id"], "evidence_id": ev["id"], "kind": "candidate_onset", "x_px": 100, "y_px": 100})
        assert r.status == 201
    page.goto(f"{stack.url}/experiments/{rid}?tab=log")
    page.get_by_test_id("portal-log").wait_for(timeout=15000)
    rows = page.get_by_test_id("log-evidence_imported")
    assert rows.count() == 2
    linked = [r for r in range(2) if rows.nth(r).get_by_test_id("log-open-chart").count() == 1]
    assert len(linked) == 1 and "time aligned" in rows.nth(linked[0]).inner_text()                 # only the aligned item links to the chart
    obs_rows = page.get_by_test_id("log-evidence_observation")
    assert obs_rows.count() == 2 and sum(obs_rows.nth(i).get_by_test_id("log-open-chart").count() for i in range(2)) == 1
    unlinked = rows.nth(1 - linked[0])
    assert "time alignment unknown" in unlinked.inner_text() and unlinked.get_by_test_id("log-open-evidence").count() == 1   # still reviewable
    # the aligned link opens the matching Thermal & Pressure interval of THIS run
    rows.nth(linked[0]).get_by_test_id("log-open-chart").click()
    page.wait_for_url("**/thermal?**")
    assert f"run={rid}" in page.url and "basis=elapsed" in page.url and "evidence=" in page.url
    page.get_by_test_id("thermal-data-info").wait_for(timeout=20000)
    # unaligned evidence reopens its exact item
    page.goto(f"{stack.url}/experiments/{rid}?tab=log")
    page.get_by_test_id("log-evidence_imported").first.wait_for(timeout=15000)
    rows = page.get_by_test_id("log-evidence_imported")
    for i in range(rows.count()):
        if "time alignment unknown" in rows.nth(i).inner_text():
            rows.nth(i).get_by_test_id("log-open-evidence").click()
    page.get_by_test_id("evidence-viewer").wait_for(timeout=15000)
    assert "unknown" in page.get_by_test_id("evidence-alignment").inner_text()
    assert page.get_by_test_id("evidence-chart-link").count() == 0

    # switch the active source: both items still belong to the original run
    page.goto(stack.url + "/setup")
    save_csv(page, after=1)
    ev = evidence(page, stack, rid)
    assert {e["id"] for e in ev} == {aligned["id"], plain["id"]} and all(e["run_id"] == rid for e in ev)
    rec = api(page, stack, f"/api/portal/runs/{rid}")["record"]
    assert rec["run_id"] == rid and rec["evidence_counts"]["images"] == 2 and rec["header"]["source_mode"] == "SIMULATION"
    assert not page.errors


def test_d_package_and_saved_evidence_with_the_instrument_disconnected(page, stack, tmp_path):
    rid = finished_run(page, stack)
    png = make_png(tmp_path / "f.png")
    frame = _api_frame(page, stack, rid, png, request_id="pk", alignment={"offset_s": 1.0})
    import base64
    sp = page.request.post(f"{stack.url}/api/portal/runs/{rid}/evidence/raman", data={"request_id": "rs", "filename": "s.txt", "content_base64": base64.b64encode(FIXTURE.read_bytes()).decode(), "sample_location": "capillary 2"})
    assert sp.status == 201
    spec = sp.json()["evidence"]
    assert page.request.post(f"{stack.url}/api/portal/runs/{rid}/observations", data={"request_id": "ob", "evidence_id": frame["id"], "kind": "front_position", "x_px": 321.5, "y_px": 200}).status == 201
    assert page.request.post(f"{stack.url}/api/portal/runs/{rid}/observations", data={"request_id": "pk1", "evidence_id": spec["id"], "kind": "peak", "position_cm1": 2904.0, "intensity": 2300}).status == 201

    pkg = page.request.get(f"{stack.url}/api/portal/runs/{rid}/package")
    assert pkg.status == 200
    z = zipfile.ZipFile(io.BytesIO(pkg.body()))
    names = set(z.namelist())
    assert "evidence/" + frame["original_file"] in names and "evidence/" + spec["original_file"] in names and "run/evidence_observations.json" in names
    assert z.read("evidence/" + spec["original_file"]) == FIXTURE.read_bytes() and z.read("evidence/" + frame["original_file"]) == png.read_bytes()
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    entry = next(e for e in man["included_artifacts"] if e.get("evidence_id") == frame["id"])
    assert entry["alignment"]["offset_s"] == 1.0 and entry["imported_utc"] and entry["time_basis"] == "elapsed" and entry["sha256"] == frame["sha256"]
    assert {o["kind"] for o in json.loads(z.read("run/evidence_observations.json"))} == {"front_position", "peak"}
    sidecar = json.loads(z.read("evidence/" + frame["id"].rsplit(".", 1)[0] + ".json"))
    assert sidecar["run_id"] == rid and sidecar["experiment_id"] == frame["experiment_id"] and sidecar["import"]["sha256"] == frame["sha256"]

    # a fresh server on the SAME data in hardware mode, with no instrument attached: saved evidence still opens
    stack.stop()
    live = Stack(stack.data_dir, mode="LIVE")
    live.start()
    try:
        assert page.request.get(live.url + "/api/video/frame").status == 503            # no camera connected
        pg = page.context.new_page()
        pg.errors = []
        pg.on("pageerror", lambda e: pg.errors.append(str(e)))
        pg.goto(f"{live.url}/experiments/{rid}?tab=evidence&item={frame['id']}")
        viewer = pg.get_by_test_id("evidence-viewer")
        viewer.wait_for(timeout=30000)
        pg.wait_for_function("() => { const i = document.querySelector('[data-testid=evidence-viewer] img'); return i && i.complete && i.naturalWidth > 0; }")
        assert viewer.get_by_test_id("mark-front_position").count() == 1
        pg.goto(f"{live.url}/experiments/{rid}?tab=evidence&item={spec['id']}")
        pg.get_by_test_id("spectrum-plot").wait_for(timeout=30000)
        assert pg.get_by_test_id("peak-manual").count() == 1
        assert page.request.get(f"{live.url}/api/portal/runs/{rid}/package").status == 200
        assert not pg.errors
    finally:
        live.stop()
