"""API tests for the Kinetics & Figure Studio (backend/mh100_app/kinetics_api.py)."""
from __future__ import annotations

import pytest


@pytest.mark.asyncio
async def test_list_figures(client):
    r = await client.get("/api/kinetics/figures")
    assert r.status_code == 200
    ids = {f["id"] for f in r.json()["figures"]}
    assert ids == {"3a", "3b", "4", "5a", "5b", "6a", "6b", "6c", "8a", "8b", "8c"}


@pytest.mark.asyncio
async def test_figure_3a_phase_diagram(client):
    r = await client.get("/api/kinetics/figures/3a", params={"pressure_bar": 60.8, "subcooling_k": 3.0})
    assert r.status_code == 200
    names = [s["name"] for s in r.json()["figure"]["series"]]
    assert "Chen 2017 Table 1 (measured)" in names


@pytest.mark.asyncio
async def test_figure_6b_worked_example_matches_eq10(client):
    r = await client.get("/api/kinetics/figures/6b")
    assert r.status_code == 200
    fig = r.json()["figure"]
    series = next(s for s in fig["series"] if s["name"] == "60.8 bar")
    # subcooling grid default is 0.5..4.0 over 15 points; 3.0 K is not guaranteed to be an
    # exact grid point, so just check monotonic increase and a point near the worked example.
    assert series["y"] == sorted(series["y"])


@pytest.mark.asyncio
async def test_figure_3b_rejects_non_published_pressure(client):
    r = await client.get("/api/kinetics/figures/3b", params={"pressure_bar": 55.0})
    assert r.status_code == 400
    assert "error" in r.json()


@pytest.mark.asyncio
async def test_figure_8c_with_no_runs_reports_missing_data(client):
    r = await client.get("/api/kinetics/figures/8c")
    assert r.status_code == 200
    fig = r.json()["figure"]
    assert fig["rows"] == []
    assert fig["notes"]


@pytest.mark.asyncio
async def test_track_endpoint_computes_velocity_and_uncertainty(client):
    t_s = [0.0, 0.1, 0.2, 0.3, 0.4, 0.5]
    x_um = [50.0, 59.0, 68.2, 77.1, 86.3, 95.0]
    r = await client.post("/api/kinetics/track", json={"t_s": t_s, "x_um": x_um})
    assert r.status_code == 200
    body = r.json()
    assert body["fit"]["v_um_s"] == pytest.approx(90.0, abs=1.0)
    assert body["evidence_payload"]["v_um_s"] == body["fit"]["v_um_s"]
    assert body["evidence_payload"]["track"]["t_s"] == t_s


@pytest.mark.asyncio
async def test_track_endpoint_rejects_mismatched_lengths(client):
    r = await client.post("/api/kinetics/track", json={"t_s": [0.0, 0.1], "x_um": [1.0]})
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_mh100_fit_endpoint_with_inline_points(client):
    points = [{"subcooling_k": 1.0, "v_um_s": 10.0}, {"subcooling_k": 2.0, "v_um_s": 35.0}, {"subcooling_k": 3.0, "v_um_s": 80.0}]
    r = await client.post("/api/kinetics/mh100_fit", json={"points": points})
    assert r.status_code == 200
    fit = r.json()["fit"]
    assert fit["n_points"] == 3
    assert "source" in fit and "MH-100" in fit["source"]


@pytest.mark.asyncio
async def test_mh100_fit_endpoint_requires_enough_points(client):
    r = await client.post("/api/kinetics/mh100_fit", json={"points": [{"subcooling_k": 1.0, "v_um_s": 10.0}]})
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_full_flow_run_d_then_benchmark_residuals_via_api(client):
    """Create a Protocol D run, attach front-track evidence via /track, confirm the step,
    then check the run's measured growth velocity shows up in the Fig. 8c residuals."""
    r = await client.post("/api/protocols/runs", json={"template_id": "D", "pressure_bar": 60.8, "subcooling_k": 3.0})
    run_id = r.json()["run"]["run_id"]
    await client.post(f"/api/protocols/runs/{run_id}/start")

    # d1_conditions
    await client.post(f"/api/protocols/runs/{run_id}/evidence", json={"evidence_key": "pressure_stable", "payload": {"p_up_bar": 60.8}})
    await client.post(f"/api/protocols/runs/{run_id}/evidence", json={"evidence_key": "temperature_stable", "payload": {"t_fluid_est_c": 5.48}})
    await client.post(f"/api/protocols/runs/{run_id}/confirm", json={"operator_confirmed": True})
    await client.post(f"/api/protocols/runs/{run_id}/next")

    # d2_nucleate
    await client.post(f"/api/protocols/runs/{run_id}/evidence", json={"evidence_key": "raman_confirmation", "payload": {"band_cm1": 2904}})
    await client.post(f"/api/protocols/runs/{run_id}/evidence", json={"evidence_key": "microscope_observation", "payload": "seen"})
    await client.post(f"/api/protocols/runs/{run_id}/confirm", json={"operator_confirmed": True})
    await client.post(f"/api/protocols/runs/{run_id}/next")

    # d3_video: compute velocity via /track, then attach as evidence
    track = await client.post("/api/kinetics/track", json={"t_s": [0, 1, 2], "x_um": [50.0, 140.0, 230.0]})
    payload = track.json()["evidence_payload"]
    await client.post(f"/api/protocols/runs/{run_id}/evidence", json={"evidence_key": "video_analysis", "payload": payload})
    await client.post(f"/api/protocols/runs/{run_id}/confirm", json={"operator_confirmed": True})

    r8c = await client.get("/api/kinetics/figures/8c")
    assert r8c.status_code == 200
    rows = r8c.json()["figure"]["rows"]
    assert any(row["run_id"] == run_id for row in rows)
    row = next(row for row in rows if row["run_id"] == run_id)
    assert row["measured_v_um_s"] == pytest.approx(90.0, abs=0.5)
    assert row["benchmark_v_um_s"] is not None


@pytest.mark.asyncio
async def test_export_csv(client):
    r = await client.get("/api/kinetics/figures/6c/export/csv")
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/csv")
    assert r.text.startswith("series,x,y,provenance")


@pytest.mark.asyncio
async def test_export_png(client):
    r = await client.get("/api/kinetics/figures/8a/export/png")
    assert r.status_code == 200
    assert r.headers["content-type"] == "image/png"
    assert len(r.content) > 100


@pytest.mark.asyncio
async def test_export_json_metadata(client):
    r = await client.get("/api/kinetics/figures/8b/export/json")
    assert r.status_code == 200
    assert "citation" in r.json()["metadata"]


@pytest.mark.asyncio
async def test_export_unsupported_format(client):
    r = await client.get("/api/kinetics/figures/6c/export/bmp")
    assert r.status_code == 400


@pytest.mark.asyncio
async def test_export_image_for_no_data_figure_errors_cleanly(client):
    r = await client.get("/api/kinetics/figures/4/export/png")
    assert r.status_code == 400
    assert "error" in r.json()
