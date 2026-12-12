"""Raman hydrate onset: per-location tracks, robust O-H change with persistence, CO₂ dyad as a candidate only, brackets,
censoring, operator reviews, and the coated / uncoated comparison."""
from __future__ import annotations

import asyncio
import math
import os
import time

import numpy as np
import pytest

from mh100_app import labspec_watch as lw
from mh100_app import onset as on
from mh100_app import raman_peaks as rp

from . import ls6_fixtures as ls6f
from .test_run_control import SIM, confirm_all, create, save_source

X_OH = np.arange(2800.0, 3900.0, 1.0)          # the lab's spectra cover one window or the other, never both
X_CO2 = np.arange(1100.0, 1500.0, 0.5)


def g(x, a, c, w):
    return a * np.exp(-0.5 * ((x - c) / w) ** 2)


def oh_spectrum(ice=0.0, seed=0, level=1000.0):
    rng = np.random.default_rng(seed)
    y = 500 + g(X_OH, level, 3400, 120) + g(X_OH, 0.4 * level, 3230, 90) + g(X_OH, ice, 3150, 35)
    return y + rng.normal(0, 3.0, X_OH.size)


def co2_spectrum(state="gas", seed=0):
    rng = np.random.default_rng(seed)
    lo, up = (1285.0, 1388.0) if state == "gas" else (1275.5, 1381.0)
    y = 300 + g(X_CO2, 480, lo, 1.6) + g(X_CO2, 800, up, 1.6)
    return y + rng.normal(0, 3.0, X_CO2.size)


def rows(specs, t0=1_800_000_000.0, dt=60.0):
    """Tracking rows like raman_peaks.run_tracking makes, from (x, y) pairs."""
    return [{"evidence_id": f"raman/s-{i:03d}.csv", "acquired_unix_s": t0 + i * dt, "scan": None, "site": "A",
             "peaks": rp.measure(x, y)} for i, (x, y) in enumerate(specs)]


def test_indicators_classify_the_co2_dyad_by_position_and_see_the_ice_like_band():
    gas, aq = rp.measure(X_CO2, co2_spectrum("gas")), rp.measure(X_CO2, co2_spectrum("aq"))
    assert on.co2_state(gas) == "gas" and on.co2_state(aq) == "aqueous_or_hydrate"
    assert on.co2_state(rp.measure(X_OH, oh_spectrum())) is None               # no CO₂ window: no claim
    liquid, ordered = rp.measure(X_OH, oh_spectrum()), rp.measure(X_OH, oh_spectrum(ice=2500))
    assert on.oh_peak(liquid) is False and on.oh_peak(ordered) is True
    assert on.oh_ratio(ordered) > 2 * on.oh_ratio(liquid)


def test_a_persistent_o_h_change_is_the_onset_and_its_bracket_starts_at_the_last_unchanged_spectrum():
    ice = [0, 0, 0, 0, 0, 0, 2500, 2700, 2900, 3000]
    t = on.analyse_track(rows([(X_OH, oh_spectrum(a, seed=k)) for k, a in enumerate(ice)]), t_enter=None)
    oh = t["indicators"]["oh_ratio"]
    assert oh["status"] == "onset" and oh["baseline_n"] == on.MIN_BASELINE and "first spectra" in oh["baseline"]
    o = t["onset"]
    assert o["evidence_id"] == "raman/s-006.csv" and o["bracket_from_t"] == 1_800_000_000.0 + 5 * 60
    assert o["indicator"] == "oh_ratio" and o["confidence"] == "corroborated" and "O-H band" in o["corroborated_by"][0]


def test_noise_a_one_spectrum_blip_and_too_few_spectra_give_no_onset():
    quiet = on.analyse_track(rows([(X_OH, oh_spectrum(0, seed=k)) for k in range(10)]), None)
    assert "onset" not in quiet and quiet["indicators"]["oh_ratio"]["status"] == "no change past threshold"
    blip = on.analyse_track(rows([(X_OH, oh_spectrum(2500 if k == 6 else 0, seed=k)) for k in range(10)]), None)
    assert "onset" not in blip                                                  # needs PERSIST more spectra to agree
    late = on.analyse_track(rows([(X_OH, oh_spectrum(2500 if k >= 8 else 0, seed=k)) for k in range(10)]), None)
    assert "onset" not in late                                                  # changed, but too late in the run to confirm
    few = on.analyse_track(rows([(X_OH, oh_spectrum(0, seed=k)) for k in range(4)]), None)
    assert few["indicators"]["oh_ratio"]["status"].startswith("too few O-H spectra")


def test_the_baseline_is_what_was_measured_before_the_stability_zone_when_there_is_enough():
    ice = [0, 0, 0, 0, 0, 2500, 2600, 2700]
    r = rows([(X_OH, oh_spectrum(a, seed=k)) for k, a in enumerate(ice)])
    t = on.analyse_track(r, t_enter=r[4]["acquired_unix_s"])                     # four spectra before the zone
    oh = t["indicators"]["oh_ratio"]
    assert oh["baseline_n"] == 4 and oh["baseline"].startswith("spectra taken before")
    assert t["onset"]["evidence_id"] == "raman/s-005.csv"


def test_a_co2_dyad_shift_alone_is_only_a_candidate():
    states = ["gas", "gas", "gas", "aq", "aq", "aq"]
    t = on.analyse_track(rows([(X_CO2, co2_spectrum(s, seed=k)) for k, s in enumerate(states)]), None)
    assert t["onset"]["indicator"] == "co2" and t["onset"]["confidence"] == "candidate"
    assert "dissolved" in t["indicators"]["co2"]["status"]
    never_gas = on.analyse_track(rows([(X_CO2, co2_spectrum("aq", seed=k)) for k in range(5)]), None)
    assert "onset" not in never_gas and "not gas-like from the start" in never_gas["indicators"]["co2"]["status"]


def test_tracks_keep_locations_apart():
    assert on.track_of({"scan": {"position": -20.0, "axis": "Z", "position_unit": "um"}})[1] == "Z -20 µm"
    assert on.track_of({"scan": None, "site": "Site 3"}) == ("site:Site 3", "LabSpec site Site 3")
    assert on.track_of({"scan": None, "site": None})[0] == "run"
    # the same Site folder, but the stage moved: two locations; a 1 µm wobble stays one
    a = on.track_of({"scan": None, "site": "S", "stage_um": {"x": 0.0, "y": 0.0, "z": 500.0}})
    b = on.track_of({"scan": None, "site": "S", "stage_um": {"x": 0.0, "y": 0.0, "z": 800.0}})
    c = on.track_of({"scan": None, "site": "S", "stage_um": {"x": 0.4, "y": 0.0, "z": 501.0}})
    assert a[0] != b[0] and a[0] == c[0] and a[1] == "LabSpec site S · stage X 0, Y 0, Z 500 µm"


def test_the_reader_finds_labspecs_acquisition_and_instrument_settings():
    from mh100_app import ls6
    x = ls6f.axis()
    s = {"Acq. time (s)": 60.0, "Accumulations": 2, "Spike filter": "Off", "Dark correction": "Off", "Range (cm-\xb9)": "3000...3800",
         "inst:Objective": "x50_Nir", "inst:Grating": "1800 (500nm)", "inst:ND Filter": "3.2%", "inst:Laser": "532nm_Edge",
         "inst:Hole": 150.00125, "inst:Range": "Visible", "Unknown thing": "ignored"}
    got = ls6.read_spectra(ls6f.spectra_file(x, np.ones(x.size), settings=s))["meta"]["settings"]
    assert got == {"acq_time_s": 60.0, "accumulations": 2, "spike_filter": "Off", "dark_correction": "Off", "range_cm1": "3000...3800",
                   "objective": "x50_Nir", "grating": "1800 (500nm)", "nd_filter": "3.2%", "laser": "532nm_Edge",
                   "hole_um": 150.001, "spectrometer_range": "Visible"}
    assert ls6.read_spectra(ls6f.spectra_file(x, np.ones(x.size)))["meta"]["settings"] is None


def _with(rows, settings_of):
    return [{**r, "settings": settings_of(i)} for i, r in enumerate(rows)]


BASE = {"objective": "x50_Nir", "grating": "1800 (500nm)", "laser": "532nm_Edge", "hole_um": 150.0, "range_cm1": "3000...3800", "nd_filter": "3.2%"}


def test_a_settings_change_is_never_taken_for_hydrate():
    # the operator opens the hole at spectrum 6 and the ratio jumps: not an onset
    ice = [0, 0, 0, 0, 0, 0, 2500, 2600, 2700, 2800]
    r = _with(rows([(X_OH, oh_spectrum(a, seed=k)) for k, a in enumerate(ice)]), lambda i: {**BASE, "hole_um": 500.0 if i >= 6 else 150.0})
    t = on.analyse_track(r, None)
    oh = t["indicators"]["oh_ratio"]
    assert "onset" not in t and len(oh["segments"]) == 2
    assert oh["segments"][1]["changed"] == [{"setting": "hole_um", "from": 150, "to": 500}]
    assert "settings changed 1" in oh["status"]
    # a real change later, within the new settings, is still found
    ice2 = [0] * 8 + [2500, 2700, 2900]
    r2 = _with(rows([(X_OH, oh_spectrum(a, seed=k)) for k, a in enumerate(ice2)]), lambda i: {**BASE, "objective": "x10_VIS" if i >= 4 else "x50_Nir"})
    t2 = on.analyse_track(r2, None)
    assert t2["onset"]["evidence_id"] == "raman/s-008.csv" and t2["indicators"]["oh_ratio"]["onset"]["segment"] == 1


def test_settings_changes_are_reported_without_counting_the_alternating_windows():
    mixed = rows([(X_OH, oh_spectrum(0, seed=0)), (X_CO2, co2_spectrum("gas")), (X_OH, oh_spectrum(0, seed=1)), (X_CO2, co2_spectrum("gas", seed=2))])
    mixed = _with(mixed, lambda i: {**BASE, "range_cm1": "3000...3800" if i % 2 == 0 else "1100...1500", "nd_filter": "10%" if i >= 2 else "3.2%"})
    ch = on.settings_changes(mixed)
    assert [c["window"] for c in ch] == ["oh", "co2"]
    assert all(c["changes"] == [{"setting": "nd_filter", "from": "3.2%", "to": "10%"}] and not c["splits_oh"] for c in ch)
    # the ND filter does not split the O-H series
    assert len(on.analyse_track(mixed, None)["indicators"]["oh_ratio"]["segments"]) == 1


def test_the_reader_finds_the_stage_position_of_a_single_spectrum():
    from mh100_app import ls6
    x = ls6f.axis()
    r = ls6.read_spectra(ls6f.spectra_file(x, np.ones(x.size), stage_um={"x": -0.1, "y": -50.45, "z": 1000.0}))
    assert r["meta"]["stage_um"] == {"x": -0.1, "y": -50.45, "z": 1000.0}
    assert ls6.read_spectra(ls6f.spectra_file(x, np.ones(x.size)))["meta"]["stage_um"] is None


# -- through the API, with files saved by the LabSpec watcher -------------------------------------------------------

@pytest.fixture
def watch(tmp_path, monkeypatch):
    monkeypatch.setenv("MH100_LABSPEC_SETTINGS", str(tmp_path / "none.bin"))
    lw.configure(tmp_path / "data")
    lw._state.update({"latest": None, "latest_image": None, "events": [], "scan_error": None, "format_seen": None})
    lw._pending.clear()
    folder = tmp_path / "LabSpec"
    folder.mkdir()
    return folder


async def co2_run(client, key, capillary):
    r = await create(client, key, gas="CO2", capillary=capillary, params={"pressure_bar": 26.5, "subcooling_k": 3})
    assert r.status_code == 200, r.text
    rid = r.json()["run"]["run_id"]
    await confirm_all(client, rid)
    assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
    return rid


def drop(folder, site, ice_series, minute0=0):
    d = folder / "P" / "S" / site
    d.mkdir(parents=True, exist_ok=True)
    for k, a in enumerate(ice_series):
        m = minute0 + k
        raw = ls6f.spectra_file(X_OH, oh_spectrum(a, seed=k + minute0), acquired=f"09.12.2026 10:{m:02d}:00", full_time="00:30")
        p = d / f"{site}_{k:02d}.l6s"
        p.write_bytes(raw)
        t = time.time() - 30
        os.utime(p, (t, t))


async def save_all():
    for _ in range(2):
        await asyncio.to_thread(lw.scan_once, lw._recording_run())


@pytest.mark.asyncio
async def test_onset_per_site_review_censoring_and_the_coating_comparison(client, watch, monkeypatch):
    # the simulator's own pressure (~50 bar) is above the CO2 curve, so the measured pressure is stood in for the lab's 26.5 bar
    monkeypatch.setattr(on, "_pressure", lambda exp, ctx: {"bar_abs": 26.5, "source": "measured upstream pressure (median over the run)", "n": 10, "verified": True})
    await save_source(client, SIM)
    await client.post("/api/capillaries", json={"id": "SBA15-01", "coating": "SBA-15", "pore_size_nm": 7.8})
    rid = await co2_run(client, "k1", {"registry_id": "SBA15-01"})
    await client.post("/api/labspec/config", json={"folder": str(watch), "units_cm1_confirmed": True})
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 600})
    drop(watch, "Site A", [0, 0, 0, 0, 0, 2500, 2700, 2900])                    # hydrate-like change at the 6th spectrum
    drop(watch, "Site B", [0] * 8, minute0=20)                                  # another spot: no change
    await save_all()
    o = (await client.get(f"/api/onset/runs/{rid}")).json()
    assert {t["label"] for t in o["tracks"]} == {"LabSpec site Site A", "LabSpec site Site B"}
    assert o["auto"]["found"] and o["auto"]["track"] == "LabSpec site Site A" and o["auto"]["confidence"] == "corroborated"
    assert o["final"]["source"] == "automatic" and o["final"]["censored"] is False
    assert o["final"]["bracket_from_utc"] < o["final"]["utc"]
    assert o["capillary"]["coating_label"] == "SBA-15" and o["conditions"]["gas"] == "CO2"
    assert o["conditions"]["pressure"]["source"].startswith("measured") and 5.5 < o["conditions"]["t_eq_c"] < 7.0
    assert o["confinement"]["shift_k"] > 0 and "ESTIMATE" in o["confinement"]["basis"]
    # reviews: confirm keeps the automatic onset; reject alone makes the run inconclusive (not censored); reject naming the last
    # usable observation censors it there; set names another spectrum; clear goes back
    c = (await client.post(f"/api/onset/runs/{rid}/review", json={"action": "confirm", "note": "clear 3150 band"})).json()
    assert c["final"]["source"] == "operator" and c["final"]["confidence"] == "confirmed" and "stale" not in c["final"]
    r = (await client.post(f"/api/onset/runs/{rid}/review", json={"action": "reject"})).json()
    assert r["final"]["found"] is False and r["final"]["censored"] is False and r["final"]["outcome"] == "inconclusive" and r["auto"]["found"]
    assert "observed_without_onset_s" not in r["final"] and "no verified no-onset interval" in r["final"]["inconclusive_reason"]
    site_a = next(t for t in o["tracks"] if t["label"].endswith("Site A"))["indicators"]["oh_ratio"]["series"]
    through = site_a[3]                                                          # e.g. frost obscured the view after the 4th spectrum
    rc = (await client.post(f"/api/onset/runs/{rid}/review", json={"action": "reject", "last_usable_evidence_id": through["evidence_id"],
                                                                    "note": "frost on the window after this spectrum"})).json()
    assert rc["final"]["outcome"] == "censored" and rc["final"]["censored"] is True
    assert rc["final"]["censored_at_utc"] < o["last_spectrum_utc"]                # at the last usable observation, not the last spectrum
    assert (await client.post(f"/api/onset/runs/{rid}/review", json={"action": "no_onset", "note": "x"})).status_code == 422
    assert (await client.post(f"/api/onset/runs/{rid}/review", json={"action": "inconclusive"})).status_code == 422   # needs a reason
    inc = (await client.post(f"/api/onset/runs/{rid}/review", json={"action": "inconclusive", "note": "spectra saturated"})).json()
    assert inc["final"]["outcome"] == "inconclusive"
    other = next(t for t in o["tracks"] if t["label"].endswith("Site B"))["indicators"]["oh_ratio"]["series"][3]["evidence_id"]
    s = (await client.post(f"/api/onset/runs/{rid}/review", json={"action": "set", "evidence_id": other})).json()
    assert s["final"]["evidence_id"] == other and s["final"]["confidence"] == "operator set" and s["final"]["bracket_from_utc"]
    assert len(s["reviews"]) == 5 and all("actor" in v and v["utc"] for v in s["reviews"])
    back = (await client.post(f"/api/onset/runs/{rid}/review", json={"action": "clear"})).json()
    assert back["final"]["source"] == "automatic"
    assert (await client.post(f"/api/onset/runs/{rid}/review", json={"action": "set", "evidence_id": "nope"})).status_code == 422
    assert (await client.post(f"/api/onset/runs/{rid}/review", json={"action": "maybe"})).status_code == 422
    assert (await client.get("/api/onset/runs/none-such")).status_code == 404
    # a bare-glass run with no change: censored, and grouped apart
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={"final_notes": "x"})).status_code == 200
    await client.post("/api/capillaries", json={"id": "GL-01", "coating": "none"})
    rid2 = await co2_run(client, "k2", {"registry_id": "GL-01"})
    drop(watch, "Site C", [0] * 7, minute0=40)
    await save_all()
    o2 = (await client.get(f"/api/onset/runs/{rid2}")).json()
    assert o2["final"]["found"] is False and o2["final"]["censored"] is True and o2["final"]["censored_at_utc"]
    cmp = (await client.get("/api/onset/compare")).json()
    by = {g["coating"]: g for g in cmp["by_coating"]}
    assert by["SBA-15"]["with_onset"] == 1 and by["bare glass"]["censored"] == 1
    assert {r["run_id"] for r in cmp["runs"]} == {rid, rid2} and "survival" in cmp["note"]


def _row(rid, coating, found, lo=None, hi=None, observed=None, dt=3.0, **kw):
    return {"run_id": rid, "coating": coating, "gas": "CO2", "found": found, "cycle": kw.get("cycle", 1),
            "induction_bracket_s": [lo, hi] if found else None, "observed_without_onset_s": observed,
            "hold_subcooling_k": dt, "t_eq_c": 6.2, "induction_note": kw.get("note"), "review": kw.get("review"),
            "inner_diameter_um": kw.get("id_um"), "water_length_mm": kw.get("length")}


def test_induction_statistics_by_coating_with_censoring_and_rates():
    rows = [_row("b1", "bare glass", True, 540, 600, id_um=100, length=20), _row("b2", "bare glass", True, 1140, 1200, id_um=100, length=20),
            _row("b3", "bare glass", True, 1740, 1800, id_um=100, length=20), _row("b4", "bare glass", False, observed=3600, id_um=100, length=20),
            _row("s1", "SBA-15", True, 60, 120, id_um=100, length=20), _row("s2", "SBA-15", True, 120, 180, note="lower bound"),
            _row("s3", "SBA-15", False, observed=3600), _row("x1", "SBA-15", False),
            {**_row("m1", "SBA-15", True, 10, 20), "gas": "CH4"}]
    st = on.induction_statistics(rows, gas="CO2", subcooling_bin_k=1.0)
    g = {x["group"]: x for x in st["groups"]}
    assert [x["group"] for x in st["groups"]] == ["bare glass", "SBA-15"]          # fixed order, same subcooling bin
    assert {e["run_id"] for e in st["excluded"]} == {"x1", "m1"}
    b = g["bare glass"]
    assert (b["n"], b["events"], b["censored"]) == (4, 3, 1) and b["km"]["median_s"] == 1170
    assert b["km"]["median_range_s"] == [1140, 1200]
    lam = b["exponential"]["lambda"]
    assert b["exponential"]["lambda_ci"][0] < lam < b["exponential"]["lambda_ci"][1]
    vol, area = math.pi * (50e-6) ** 2 * 0.02, 2 * math.pi * 50e-6 * 0.02
    assert b["j_v_m3_s"] == pytest.approx(lam / vol) and b["j_a_m2_s"] == pytest.approx(lam / area)
    s = g["SBA-15"]
    assert "j_v_m3_s" not in s and s["n_without_length"] == 2 and s["lower_bound_runs"] == 1
    assert any("SBA-15: 2 event(s)" in m for m in st["guards"]) and any("lower bounds" in m for m in st["guards"])
    lr = st["log_rank"][0]
    assert lr["df"] == 1 and 0 < lr["p"] < 1 and lr["subcooling_bin_k"] == [3.0, 4.0]
    # a different subcooling bin is not tested against the others
    st2 = on.induction_statistics(rows + [_row("b9", "bare glass", True, 30, 60, dt=5.2)], gas="CO2")
    assert len([x for x in st2["groups"] if x["group"] == "bare glass"]) == 2 and len(st2["log_rank"]) == 1
    # reviewed only, and grouping by reuse
    assert on.induction_statistics(rows, include="reviewed")["groups"] == []
    cyc = on.induction_statistics([*rows[:4], {**rows[0], "run_id": "b5", "cycle": 2}], group_by="coating_cycle")
    assert {x["group"] for x in cyc["groups"]} == {"bare glass · first use", "bare glass · reused"}


def test_pressure_is_verified_only_when_recorded_on_an_absolute_basis_else_declared_for_planning(monkeypatch):
    samples = [{"source_timestamp_utc": f"2026-12-09T00:00:0{i}+00:00", "channels": {"p_up_bar": {"value": v, "quality": q}}}
               for i, (v, q) in enumerate(((26.0, "ok"), (26.5, "ok"), (27.0, "ok"), (None, "missing"), (99.0, "stale")))]
    lab = {"available": True, "source_mode": "LAB_CONTROLLER", "pressure_basis": "absolute", "samples": samples}
    monkeypatch.setattr(on.pa, "_telemetry", lambda exp, ctx: lab)
    m = on._pressure(None, {})
    assert m["bar_abs"] == 26.5 and m["verified"] is True and m["basis"] == "measured"       # a stale reading is not used
    assert [v for _, v in m["points"]] == [26.0, 26.5, 27.0]
    # the same readings on an unknown basis (the Lab Controller today: no verified reactor-pressure source) are not verified
    monkeypatch.setattr(on.pa, "_telemetry", lambda exp, ctx: {**lab, "pressure_basis": "unknown"})
    tpl = {"template_snapshot": {"params": {"pressure_bar": 30}}}
    d = on._pressure(None, tpl)
    assert d["bar_abs"] == 30 and d["verified"] is False and d["basis"] == "declared" and "planning" in d["source"]
    assert "unknown" in d["reason"]
    monkeypatch.setattr(on.pa, "_telemetry", lambda exp, ctx: {"available": False})
    assert on._pressure(None, tpl)["reason"] == "no reactor pressure was recorded with this run"
    assert on._pressure(None, {})["bar_abs"] is None


def test_a_declared_pressure_gives_a_planning_estimate_never_measured_subcooling(monkeypatch):
    monkeypatch.setattr(on, "_pressure", lambda exp, ctx: {"bar_abs": 26.5, "source": "declared", "n": 0, "verified": False,
                                                          "basis": "declared", "reason": "no reactor pressure was recorded with this run"})
    monkeypatch.setattr(on, "equilibrium_key", lambda g: "CO2", raising=False)
    from mh100_app import front_conditions as fc
    monkeypatch.setattr(fc, "run_gas", lambda exp, ctx: "CO2")
    temps = [(1000.0 + 60 * i, 10.0 - i) for i in range(12)]                       # cools through T_eq (~6 °C at 26.5 bar)
    cond = on._conditions(None, None, temps, "Rail temperature")
    assert cond["measured"] is False and cond["t_eq_c"] is not None
    assert any("not verified absolute reactor pressure" in r for r in cond["planning_only_reasons"])
    final = {"source": "automatic", "found": True, "outcome": "onset", "t": temps[-1][0], "bracket_from_t": temps[-2][0]}
    on._timing(final, cond, temps, None, None)
    assert "subcooling_k" not in final and "induction_s" not in final and "hold_subcooling_k" not in final
    pe = final["planning_estimate"]
    assert pe["subcooling_k"] is not None and pe["induction_s"] is not None and pe["why_not_measured"]
    # the same run on verified pressure: measured
    cond2 = {**cond, "measured": True, "planning_only_reasons": []}
    f2 = {"source": "automatic", "found": True, "outcome": "onset", "t": temps[-1][0], "bracket_from_t": temps[-2][0]}
    on._timing(f2, cond2, temps, None, None)
    assert f2["subcooling_k"] == pe["subcooling_k"] and "planning_estimate" not in f2
    # and without a temperature basis, nothing is measured either
    assert on._conditions(None, None, temps, None)["measured"] is False
    # statistics keep such a run out, with the reason
    row = {"run_id": "p1", "gas": "CO2", "coating": "bare glass", "found": True, "outcome": "onset", "measured": False,
           "planning_only_reasons": cond["planning_only_reasons"], "induction_bracket_s": None}
    st = on.induction_statistics([row], gas="CO2")
    assert st["excluded"][0]["reason"].startswith("measured subcooling unavailable (planning estimate only)")
    inc = on.induction_statistics([{**row, "measured": True, "outcome": "inconclusive", "inconclusive_reason": "candidate rejected"}], gas="CO2")
    assert inc["excluded"][0]["reason"] == "review outcome inconclusive: candidate rejected"
