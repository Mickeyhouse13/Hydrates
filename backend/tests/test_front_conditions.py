"""Step 7: conditions during a measured front-propagation fit, the chart window link, and the cross-run rate-versus-subcooling comparison."""
from __future__ import annotations

import base64
import csv
import io
import json
import zipfile
from datetime import datetime, timezone

import pytest

from mh100_app import front_conditions as fc
from mh100_app import physics

from .test_front_analysis import CAL, DT_S, N, V_PX_S, V_TRUE_UM_S, X0_PX, frame_png, stamp
from .test_portal_api import finished_sim_run
from .test_run_control import ready_run, save_source

P_BAR = 60.0


def source_csv(t0_c: float, p_bar: float = P_BAR, rows: int = 300, basis: str = "absolute", name: str = "src.csv") -> dict:
    """A 1 Hz imported record starting at 2026-03-03T10:00:00Z with a KNOWN pressure and a rail temperature rising 0.01 degC/s."""
    start = 1_772_532_000
    lines = ["timestamp,rail_c,p_bar"] + [f"{datetime.fromtimestamp(start + i, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')},{t0_c + 0.01 * i:.4f},{p_bar}" for i in range(rows)]
    return {"mode": "CSV_IMPORT", "csv": dict(filename=name, content="\n".join(lines) + "\n", time_column="timestamp", time_kind="timestamp", timezone="UTC",
                                              temperature_column="rail_c", temperature_unit="degC", pressure_column="p_bar", pressure_unit="bar", pressure_basis=basis)}


async def review_run(client, key: str, **kw):
    await save_source(client, source_csv(**kw))
    rid = await ready_run(client, key)
    assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "reviewed"})).status_code == 200
    return rid


async def sequence(client, rid, tag="s", n=N, align=True, calibration=CAL, shift=None, rate_px_s=V_PX_S):
    """Frames of the known-rate sequence, each stamped and (when asked) explicitly aligned to the run's timestamp axis; returns (frames, marks)."""
    frames, marks = [], []
    for i in range(n):
        x = X0_PX + rate_px_s * i * DT_S
        body = {"request_id": f"{tag}-f{i}", "filename": f"seq_{i}.png", "content_base64": base64.b64encode(frame_png(x)).decode(), "acquired_utc": stamp(i)}
        if calibration:
            body["calibration"] = calibration
        if align:
            body["alignment"] = {"offset_s": (shift or {}).get(i, 0.0)}
        r = await client.post(f"/api/portal/runs/{rid}/evidence/frames", json=body)
        assert r.status_code == 201, r.text
        fid = r.json()["evidence"]["id"]
        o = await client.post(f"/api/portal/runs/{rid}/observations", json={"request_id": f"{tag}-m{i}", "evidence_id": fid, "kind": "front_position", "x_px": x, "y_px": 50})
        assert o.status_code == 201, o.text
        frames.append(fid)
        marks.append(o.json()["observation"]["id"])
    return frames, marks


async def save(client, rid, marks, rid_tag="a", **kw):
    r = await client.post(f"/api/portal/runs/{rid}/front-analyses", json={"request_id": rid_tag, "mark_ids": marks, "shared_reference": True, **kw})
    assert r.status_code == 201, r.text
    return r.json()["analysis"]


def sample_means(t0_c: float, i0: int, i1: int):
    ts = [t0_c + 0.01 * i for i in range(i0, i1 + 1)]
    return sum(ts) / len(ts)


@pytest.mark.asyncio
async def test_conditions_match_the_known_record_and_the_chart_window_opens_on_the_fit_interval(client, bus):
    rid = await review_run(client, "k1", t0_c=4.0)
    _, marks = await sequence(client, rid)
    a = await save(client, rid, marks)
    c = a["conditions"]
    assert c["available"] and c["window"]["available"] and c["window"]["basis"] == "timestamp"
    x0 = 1_772_532_000.0
    assert c["window"]["x_from"] == pytest.approx(x0) and c["window"]["x_to"] == pytest.approx(x0 + (N - 1) * DT_S)
    link = c["window"]["chart_link"]
    assert link.startswith("/thermal?") and f"run={rid}" in link and "basis=timestamp" in link and f"from={x0:.3f}" in link and f"to={x0 + (N - 1) * DT_S:.3f}" in link
    # samples at 1 Hz inside [0, 12] s: 13 of them; pressure is constant, temperature rises 0.01 degC/s
    assert c["pressure"]["n"] == 13 and c["pressure"]["mean"] == pytest.approx(P_BAR) and c["pressure"]["sd"] == pytest.approx(0.0, abs=1e-9)
    assert c["pressure"]["basis"] == "absolute" and c["pressure_basis"] == "absolute"
    t_mean = sample_means(4.0, 0, 12)
    assert c["temperature"]["mean"] == pytest.approx(t_mean) and "not in the fluid" in c["temperature"]["label"]
    assert c["coverage"]["status"] == "full" and c["coverage"]["fraction"] == pytest.approx(1.0) and c["coverage"]["max_gap_s"] == pytest.approx(1.0)
    teq = physics.t_eq_c(P_BAR)
    sub = c["subcooling"]
    assert sub["available"] and sub["rail"]["mean_k"] == pytest.approx(teq - t_mean)
    assert sub["fluid_estimate"]["mean_k"] == pytest.approx(teq - t_mean - 0.34)
    assert "ESTIMATED" in sub["fluid_estimate"]["label"] and "measured by the rail sensor" in sub["rail"]["label"]
    assert sub["fluid_estimate"]["spread_k"] > sub["rail"]["spread_k"] > 0                                    # the offset estimate adds to the spread
    assert "not included" in sub["note"] and "Klauda" in sub["equilibrium_reference"]
    assert c["flow"]["available"] is False and "No flow read-backs" in c["flow"]["reason"]                   # imported records carry none
    # the same record opened again reports the same conditions, and the link points at the experiment record's own run
    again = (await client.get(f"/api/portal/runs/{rid}/front-analyses")).json()["analyses"][0]["conditions"]
    assert again["subcooling"]["rail"]["mean_k"] == pytest.approx(sub["rail"]["mean_k"])


@pytest.mark.asyncio
async def test_subcooling_needs_an_absolute_pressure_basis_but_measured_conditions_still_show(client, bus):
    rid = await review_run(client, "k1", t0_c=4.0, basis="gauge")
    _, marks = await sequence(client, rid)
    c = (await save(client, rid, marks))["conditions"]
    assert c["available"] and c["pressure"]["mean"] == pytest.approx(P_BAR) and c["pressure"]["basis"] == "gauge"
    assert c["subcooling"]["available"] is False and "gauge" in c["subcooling"]["reasons"][0] and "rail" not in c["subcooling"]
    unk = await review_run(client, "k2", t0_c=4.0, basis="unknown")
    _, m2 = await sequence(client, unk)
    c2 = (await save(client, unk, m2))["conditions"]
    assert c2["subcooling"]["available"] is False and "unknown" in c2["subcooling"]["reasons"][0]


@pytest.mark.asyncio
async def test_unaligned_or_inconsistently_aligned_frames_give_no_window_and_no_chart_link(client, bus):
    rid = await review_run(client, "k1", t0_c=4.0)
    _, marks = await sequence(client, rid, align=False)
    c = (await save(client, rid, marks))["conditions"]
    assert c["available"] is False and c["window"]["available"] is False and "chart_link" not in c["window"]
    assert any("not explicitly aligned" in r for r in c["reasons"])
    bad = await review_run(client, "k2", t0_c=4.0)
    _, m2 = await sequence(client, bad, shift={3: 6.0})                     # one frame placed 6 s away from where its acquisition time says
    c2 = (await save(client, bad, m2))["conditions"]
    assert c2["available"] is False and any("disagrees" in r for r in c2["reasons"])


@pytest.mark.asyncio
async def test_sparse_telemetry_is_reported_as_partial_coverage(client, bus):
    await save_source(client, {"mode": "CSV_IMPORT", "csv": {**source_csv(4.0)["csv"], "content": "timestamp,rail_c,p_bar\n" + "\n".join(
        f"{datetime.fromtimestamp(1_772_532_000 + s, timezone.utc).strftime('%Y-%m-%dT%H:%M:%S')},{4.0 + s * 0.01},{P_BAR}" for s in (0, 5, 12, 60, 120)) + "\n"}})
    rid = await ready_run(client, "k1")
    await client.post(f"/api/lab-runs/{rid}/start")
    await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "x"})
    _, marks = await sequence(client, rid)
    cov = (await save(client, rid, marks))["conditions"]["coverage"]
    assert cov["n_samples"] == 3 and cov["max_gap_s"] == pytest.approx(7.0) and cov["status"] == "full"
    # frames reach only the middle of that record: the first window sample is 5 s in
    rid2 = await ready_run(client, "k2")
    await client.post(f"/api/lab-runs/{rid2}/start")
    await client.post(f"/api/lab-runs/{rid2}/finish", json={"final_notes": "x"})
    _, m2 = await sequence(client, rid2, n=5)                                # window 0..8 s: samples at 0 and 5 only
    c = (await save(client, rid2, m2))["conditions"]["coverage"]
    assert c["n_samples"] == 2 and c["fraction"] == pytest.approx(5 / 8) and c["status"] == "partial" and c["end_gap_s"] == pytest.approx(3.0)


async def simulated_sequence(client, bus, key="k1"):
    """A finished SIMULATION run with a known-rate sequence aligned on its elapsed-time axis; returns (run id, mark ids)."""
    rid, *_ = await finished_sim_run(client, bus, key=key)
    tele = (await client.get(f"/api/portal/runs/{rid}/telemetry")).json()
    assert tele["n_samples"] >= 3
    xs = [s["t_run_s"] for s in tele["samples"]]
    span = xs[-1] - xs[0]
    frames, marks = [], []
    for i in range(5):
        stamp_i = datetime.fromtimestamp(1_772_532_000.0 + i * span / 4, timezone.utc).isoformat()
        x = X0_PX + 10 * i
        r = await client.post(f"/api/portal/runs/{rid}/evidence/frames", json={"request_id": f"f{i}", "filename": f"s{i}.png", "calibration": CAL,
                              "content_base64": base64.b64encode(frame_png(x)).decode(), "acquired_utc": stamp_i, "alignment": {"offset_s": xs[0] + i * span / 4}})
        assert r.status_code == 201, r.text
        fid = r.json()["evidence"]["id"]
        marks.append((await client.post(f"/api/portal/runs/{rid}/observations", json={"request_id": f"m{i}", "evidence_id": fid, "kind": "front_position", "x_px": x, "y_px": 50})).json()["observation"]["id"])
    return rid, marks


@pytest.mark.asyncio
async def test_simulated_run_reports_flow_readbacks_on_the_elapsed_axis(client, bus):
    rid, marks = await simulated_sequence(client, bus)
    c = (await save(client, rid, marks))["conditions"]
    assert c["available"] and c["window"]["basis"] == "elapsed" and "basis=elapsed" in c["window"]["chart_link"]
    assert c["flow"]["available"] and c["flow"]["water"]["unit"] == "uL/min" and c["flow"]["water"]["mean"] > 0 and c["flow"]["methane"]["unit"] == "sccm"
    assert c["temperature"]["kinds"] == ["simulated"]


@pytest.mark.asyncio
async def test_comparison_plots_only_physical_rates_with_subcooling_and_exports_the_csv(client, bus):
    # two runs: the warmer one has less subcooling and a slower front; a third is uncalibrated (pixels only); a fourth is on a gauge pressure record
    cold = await review_run(client, "k1", t0_c=3.0)
    warm = await review_run(client, "k2", t0_c=6.0)
    nocal = await review_run(client, "k3", t0_c=3.0)
    gauge = await review_run(client, "k4", t0_c=3.0, basis="gauge")
    _, mc = await sequence(client, cold)
    _, mw = await sequence(client, warm, rate_px_s=V_PX_S / 2)
    _, mn = await sequence(client, nocal, calibration=None)
    _, mg = await sequence(client, gauge)
    ac, aw = await save(client, cold, mc), await save(client, warm, mw)
    an, ag = await save(client, nocal, mn), await save(client, gauge, mg)
    r = await client.get("/api/portal/front-analyses/compare")
    assert r.status_code == 200
    body = r.json()
    rows = {x["analysis_id"]: x for x in body["rows"]}
    assert body["n_total"] == 4 and body["n_plotted"] == 2 and body["subcooling_basis"] == "rail"
    c, w = rows[ac["id"]], rows[aw["id"]]
    assert c["plotted"] and w["plotted"] and c["rate_um_s"] == pytest.approx(V_TRUE_UM_S) and w["rate_um_s"] == pytest.approx(V_TRUE_UM_S / 2)
    assert c["subcooling_k"] > w["subcooling_k"] and c["subcooling_k"] - w["subcooling_k"] == pytest.approx(3.0, abs=0.05)
    assert c["rate_sigma_total_um_s"] == pytest.approx(1.0) and c["calibration_reference"] == CAL["reference"] and c["um_per_px"] == 2.5
    n, g = rows[an["id"]], rows[ag["id"]]
    assert not n["plotted"] and "no physical rate" in n["exclusion_reason"] and n["rate_um_s"] is None and n["rate_px_s"] == pytest.approx(V_PX_S)
    assert not g["plotted"] and "subcooling not established" in g["exclusion_reason"] and g["rate_um_s"] == pytest.approx(V_TRUE_UM_S)
    # the default is the measured rail basis, identical in the plot data and the CSV; the fluid estimate is opt-in, provisional and lower by the offset
    assert c["subcooling_basis"] == "rail" and "measured by the rail sensor" in c["subcooling_label"]
    dflt_csv = {x["analysis_id"]: x for x in csv.DictReader(io.StringIO((await client.get("/api/portal/front-analyses/compare.csv")).text))}
    assert dflt_csv[str(ac["id"])]["subcooling_basis"] == "rail" and float(dflt_csv[str(ac["id"])]["subcooling_k"]) == pytest.approx(c["subcooling_k"])
    assert (await client.get("/api/portal/front-analyses/compare?subcooling_basis=nonsense")).json()["subcooling_basis"] == "rail"      # unknown values never select the estimate
    fl = {x["analysis_id"]: x for x in (await client.get("/api/portal/front-analyses/compare?subcooling_basis=fluid_estimate")).json()["rows"]}
    assert c["subcooling_k"] - fl[ac["id"]]["subcooling_k"] == pytest.approx(physics.FLUID_OFFSET_K) and fl[ac["id"]]["subcooling_basis"] == "fluid_estimate"
    assert "ESTIMATED" in fl[ac["id"]]["subcooling_label"]
    fl_csv = {x["analysis_id"]: x for x in csv.DictReader(io.StringIO((await client.get("/api/portal/front-analyses/compare.csv?subcooling_basis=fluid_estimate")).text))}
    assert fl_csv[str(ac["id"])]["subcooling_basis"] == "fluid_estimate" and float(fl_csv[str(ac["id"])]["subcooling_k"]) == pytest.approx(fl[ac["id"]]["subcooling_k"])
    # a flow comparison range excludes records with no flow read-back instead of guessing
    f = (await client.get("/api/portal/front-analyses/compare?water_min=0.5&water_max=2")).json()
    assert f["n_plotted"] == 0 and all("no water flow reading" in x["exclusion_reason"] for x in f["rows"] if x["rate_um_s"] is not None)
    # CSV: every analysis, with the traceability columns and px/s kept out of the plotted rows
    text = (await client.get("/api/portal/front-analyses/compare.csv")).text
    out = {x["analysis_id"]: x for x in csv.DictReader(io.StringIO(text))}
    assert list(csv.DictReader(io.StringIO(text)).fieldnames) == fc.COMPARE_COLUMNS
    oc = out[str(ac["id"])]
    assert oc["plotted"] == "yes" and oc["run_id"] == cold and oc["experiment_id"] and oc["calibration_reference"] == CAL["reference"]
    assert float(oc["rate_um_s"]) == pytest.approx(V_TRUE_UM_S) and float(oc["interval_t_to_s"]) == pytest.approx((N - 1) * DT_S)
    assert len(oc["frame_ids"].split(";")) == N and all(l.startswith(f"/experiments/{cold}?tab=evidence&item=images") for l in oc["frame_links"].split(";"))
    assert oc["chart_link"].startswith("/thermal?") and oc["analysis_link"].startswith("/hydrate?view=run-analysis")
    on = out[str(an["id"])]
    assert on["plotted"] == "no" and on["rate_um_s"] == "" and float(on["rate_px_s_not_plotted"]) == pytest.approx(V_PX_S)


@pytest.mark.asyncio
async def test_conditions_travel_in_the_run_package(client, bus):
    rid = await review_run(client, "k1", t0_c=4.0)
    _, marks = await sequence(client, rid)
    a = await save(client, rid, marks)
    z = zipfile.ZipFile(io.BytesIO((await client.get(f"/api/portal/runs/{rid}/package")).content))
    meta = json.loads(z.read(f"run/front_propagation/analysis_{a['id']}.json"))
    assert meta["conditions"]["subcooling"]["rail"]["mean_k"] == pytest.approx(a["conditions"]["subcooling"]["rail"]["mean_k"])
    assert meta["conditions"]["window"]["chart_link"] == a["conditions"]["window"]["chart_link"]
    man = json.loads(z.read("run/MH100_RUN_PACKAGE_MANIFEST.json"))
    assert man["front_propagation_analyses"][0]["conditions"]["pressure"]["mean"] == pytest.approx(P_BAR)


def test_window_and_subcooling_are_pure_and_refuse_without_a_basis():
    assert fc.window({"points": []}, {}, "k")["available"] is False
    assert fc.subcooling([(60.0, 4.0)], "unknown")["available"] is False
    assert fc.subcooling([], "absolute")["available"] is False
    s = fc.subcooling([(60.0, 4.0), (60.0, 4.2)], "absolute")
    assert s["available"] and s["rail"]["n"] == 2


@pytest.mark.asyncio
async def test_a_simulated_run_is_labelled_and_never_mixed_into_a_lab_comparison_unlabelled(client, bus):
    imported = await review_run(client, "k1", t0_c=3.0)
    _, mi = await sequence(client, imported)
    ai = await save(client, imported, mi)
    sim, ms = await simulated_sequence(client, bus, key="k9")
    asim = await save(client, sim, ms)
    body = (await client.get("/api/portal/front-analyses/compare")).json()
    rows = {r["analysis_id"]: r for r in body["rows"]}
    assert rows[ai["id"]]["source_mode"] == "CSV_IMPORT" and rows[ai["id"]]["source_label"] == "Imported data (review)"
    assert rows[asim["id"]]["source_mode"] == "SIMULATION" and rows[asim["id"]]["source_label"] == "Simulation"
    assert rows[ai["id"]]["plotted"] and rows[asim["id"]]["plotted"] and body["source_filter"] is None          # both qualify, each carries its label
    only = {r["analysis_id"]: r for r in (await client.get("/api/portal/front-analyses/compare?source=CSV_IMPORT")).json()["rows"]}
    assert only[ai["id"]]["plotted"] and not only[asim["id"]]["plotted"] and "Simulation is not the selected source" in only[asim["id"]]["exclusion_reason"]
    sim_only = (await client.get("/api/portal/front-analyses/compare?source=SIMULATION")).json()
    assert sim_only["source_filter"] == "SIMULATION" and sim_only["n_plotted"] == 1
    assert sim_only["n_plotted"] == sum(1 for r in sim_only["rows"] if r["plotted"] and r["source_mode"] == "SIMULATION")
    text = (await client.get("/api/portal/front-analyses/compare.csv?source=SIMULATION")).text
    out = {r["analysis_id"]: r for r in csv.DictReader(io.StringIO(text))}
    assert out[str(asim["id"])]["source_mode"] == "SIMULATION" and out[str(asim["id"])]["plotted"] == "yes"
    assert out[str(ai["id"])]["source_mode"] == "CSV_IMPORT" and out[str(ai["id"])]["plotted"] == "no" and "not the selected source" in out[str(ai["id"])]["exclusion_reason"]


def test_subcooling_uses_the_runs_own_gas_and_never_another_gas_curve():
    from mh100_app import front_conditions as fc
    ps = [(26.5, 2.0), (26.5, 2.2)]                       # 370 psi gauge is about 26.5 bar absolute; rail at ~2 degC
    co2 = fc.subcooling(ps, "absolute", "CO2")
    ch4 = fc.subcooling(ps, "absolute", "CH4")
    assert co2["available"] and co2["gas"] == "CO2" and "CO2 + water" in co2["equilibrium_reference"]
    assert co2["t_eq_c_mean"] == pytest.approx(physics.t_eq_c(26.5, "CO2"))
    assert 5.5 < co2["t_eq_c_mean"] < 7.0 and co2["rail"]["mean_k"] == pytest.approx(co2["t_eq_c_mean"] - 2.1)
    # the methane curve starts at 28 bar, so a methane run at 26.5 bar gets no equilibrium reference at all
    assert not ch4["available"] and "returns no temperature at 26.50 bar" in ch4["reasons"][0]
    n2 = fc.subcooling(ps, "absolute", "N2")
    assert not n2["available"] and "no hydrate equilibrium curve for N2" in n2["reasons"][0]
    old = fc.subcooling([(50.0, 2.0)], "absolute", None)          # a run that recorded no gas keeps the methane default it always had
    assert old["available"] and old["gas"] == "CH4" and old["t_eq_c_mean"] == pytest.approx(physics.t_eq_c(50.0))
