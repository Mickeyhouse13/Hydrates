"""Acceptance (browser): the saved run record in the BUILT dashboard after the ACTIVE data source is switched and the page reloaded:
P-T export keeps the plan and source metadata; the portal shows stage revision, the observed flow-regime link, and the saved analysis settings.
Simulation only. Real-instrument checks stay Pending."""
from __future__ import annotations

import base64
import io
import time

import pytest
from PIL import Image

from .test_run_control_e2e import _start_via_api, api, page, save_csv, save_sim, stack  # noqa: F401

pytestmark = pytest.mark.browser

PLAN = [{"id": "s1", "name": "Cool", "t0C": 20, "t1C": 4, "p0Bar": 60, "p1Bar": 60, "minutes": 30},
        {"id": "s2", "name": "Hold", "t0C": 4, "t1C": 4, "p0Bar": 60, "p1Bar": 62, "minutes": 60}]


def post(page, stack, path, body, ok=(200, 201)):
    r = page.request.post(stack.url + path, data=body)
    assert r.status in ok, f"{path}: {r.status} {r.text()}"
    return r.json()


def test_acceptance_reopen_after_source_switch_portal_and_pt_export(page, stack):
    save_sim(page)
    page.wait_for_function("fetch('/api/setup/samples').then(r=>r.json()).then(d=>d.samples.length>=2)", timeout=20000)
    rev = api(page, stack, "/api/stage/revision")
    run = post(page, stack, "/api/lab-runs", {"template_id": "B", "name": "acc-e2e", "gas": "CH4", "liquid": "water", "idempotency_key": "acc-e2e",
                                              "capillary": {"kind": "stage", "label": "stage-1"}, "stage_revision": rev["id"]})
    rid = run["run"]["run_id"]
    _start_via_api(page, stack, rid)
    time.sleep(6)
    post(page, stack, f"/api/portal/runs/{rid}/plan-tracking", {"request_id": "p", "plan": PLAN, "plan_name": "Custom 4C hold", "tol_t": 1.0, "tol_p": 2.0, "time_basis": "elapsed"})
    buf = io.BytesIO()
    Image.new("L", (64, 48), 90).save(buf, "PNG")
    fid = post(page, stack, f"/api/portal/runs/{rid}/evidence/frames", {"request_id": "f", "filename": "frame_A.png", "content_base64": base64.b64encode(buf.getvalue()).decode()})["evidence"]["id"]
    post(page, stack, f"/api/portal/runs/{rid}/observations", {"request_id": "o", "evidence_id": fid, "kind": "flow_regime", "regime": "taylor_slug"})
    post(page, stack, f"/api/portal/runs/{rid}/residence-estimates", {"request_id": "r", "inner_diameter_um": 500, "length_mm": 1000, "assumptions": ["plug flow"],
                                                                      "flow_sources": [{"label": "w", "source": "manual", "q_ul_min": 100}]})
    post(page, stack, f"/api/lab-runs/{rid}/finish", {"final_notes": "acceptance"})

    save_csv(page)                                                               # switch the ACTIVE data source
    page.reload()

    # portal: stage revision, flow-regime observation with its frame link
    page.goto(f"{stack.url}/experiments/{rid}", wait_until="domcontentloaded")
    assert rev["id"] in page.get_by_test_id("summary-stage-revision").inner_text(timeout=20000)
    link = api(page, stack, f"/api/portal/runs/{rid}/observations")["observations"][0]["open_link"]
    page.goto(stack.url + link, wait_until="domcontentloaded")                  # the saved link opens the exact frame
    page.get_by_test_id("evidence-observation").first.wait_for(timeout=20000)
    assert "Observed flow regime: taylor slug" in page.get_by_test_id("evidence-observation").first.inner_text()

    # P-T export of the reopened run: original plan and source, not the now-active CSV source
    page.goto(f"{stack.url}/pt-trajectory?run={rid}", wait_until="domcontentloaded")
    btn = page.get_by_role("button", name="CSV", exact=True)
    btn.wait_for(timeout=20000)
    page.wait_for_function("document.querySelector('[data-testid=pt-data-info]') && Number(document.querySelector('[data-testid=pt-data-info]').dataset.count) > 0", timeout=20000)
    with page.expect_download() as dl:
        btn.click()
    text = open(dl.value.path()).read()
    head = [ln for ln in text.splitlines() if ln.startswith("#")]
    joined = "\n".join(head)
    assert "Custom 4C hold" in joined, joined
    assert "SIMULATION" in joined.upper() and "plan_revision: none" not in joined, joined
    import csv as _csv
    rows = list(_csv.DictReader(ln for ln in text.splitlines() if not ln.startswith("#")))
    assert rows and any(r["t_setpoint_c"] not in ("", None) for r in rows), "the plan saved with the run supplies the setpoints"
    assert all(r["run_id"] == rid for r in rows)
    assert dl.value.suggested_filename == f"pt_trajectory_{rid}.csv"
    assert not page.errors, page.errors
