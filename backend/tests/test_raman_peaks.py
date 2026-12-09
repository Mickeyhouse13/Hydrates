"""Raman peak tracking: band measurements on spectra with known answers, and a run's spectra matched to its temperature."""
from __future__ import annotations

import asyncio
import os
import time

import numpy as np
import pytest

from mh100_app import labspec_watch as lw
from mh100_app import raman_peaks as rp

from . import ls6_fixtures as ls6f
from .test_portal_api import SIM, ready_run, save_source

X = np.arange(1000.0, 3900.0, 0.5)


def g(x, a, c, w):
    return a * np.exp(-0.5 * ((x - c) / w) ** 2)


def water(ice=0.0, co2=0.0, spike_at=None, noise=2.0, seed=0):
    """Background 500 + liquid-water O-H band (3400) + optional ice band (3150) + optional gas CO2 doublet."""
    rng = np.random.default_rng(seed)
    y = 500 + g(X, 1000, 3400, 120) + g(X, 400, 3230, 90) + g(X, ice, 3150, 35)
    y += g(X, co2 * 0.6, 1285, 1.5) + g(X, co2, 1388, 1.5)
    y += rng.normal(0, noise, X.size)
    if spike_at is not None:
        y[np.argmin(abs(X - spike_at))] += 5000
    return y


def test_ice_raises_the_h_bonded_ratio():
    liquid = rp.measure(X, water())["oh"]
    ice = rp.measure(X, water(ice=3000))["oh"]
    assert liquid["measured"] and liquid["bonded_ratio"] < 0.8
    assert ice["bonded_ratio"] > 2 * liquid["bonded_ratio"]
    assert abs(ice["bonded_peak_cm1"] - 3150) < 5


def test_gas_co2_doublet_positions_and_split():
    co2 = rp.measure(X, water(co2=800))["co2"]
    assert co2["found"] and abs(co2["lower"]["position_cm1"] - 1285) < 0.3 and abs(co2["upper"]["position_cm1"] - 1388) < 0.3
    assert abs(co2["split_cm1"] - 103) < 0.5
    assert rp.measure(X, water())["co2"]["found"] is False        # no CO2: nothing claimed


def test_a_one_point_spike_is_not_a_peak():
    ch4 = rp.measure(X, water(spike_at=2905.0))["ch4"]
    assert ch4["band"]["spike"] is True and ch4["band"]["found"] is False and "classification" not in ch4


def test_bands_outside_the_spectrum_are_not_measured():
    x = np.arange(3000.0, 3800.0, 0.5)                              # LabSpec range 3000-3800, as on the lab PC
    m = rp.measure(x, 500 + g(x, 1000, 3400, 120))
    assert m["oh"]["measured"] and m["oh"]["background"] == "mean 3750-3800 cm-1"
    assert m["co2"] == {"measured": False, "reason": "spectrum does not cover 1260-1400 cm-1"}
    assert m["ch4"]["measured"] is False


def test_background_uses_the_lower_side_when_fluorescence_lifts_the_other():
    y = water() + np.clip(X - 3550, 0, None) * 8                    # steep rise above 3550, like the real CO2 export
    oh = rp.measure(X, y)["oh"]
    assert oh["background"] == "mean 2960-3010 cm-1" and 0 < oh["bonded_ratio"] < 0.8


@pytest.fixture
def watch(tmp_path, monkeypatch):
    monkeypatch.setenv("MH100_LABSPEC_SETTINGS", str(tmp_path / "none.bin"))
    lw.configure(tmp_path / "data")
    lw._state.update({"latest": None, "latest_image": None, "events": [], "scan_error": None, "format_seen": None})
    lw._pending.clear()
    folder = tmp_path / "LabSpec"
    folder.mkdir()
    return folder


def export(folder, name, y):
    p = folder / name
    p.write_text("".join(f"{a:.2f}\t{b:.2f}\n" for a, b in zip(X, y)))
    t = time.time() - 5
    os.utime(p, (t, t))


@pytest.mark.asyncio
async def test_a_runs_spectra_are_tracked_against_its_temperature(client, watch):
    await save_source(client, SIM)
    rid = await ready_run(client, "rp1")
    assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
    await asyncio.sleep(1.5)                                        # the simulated source records a few samples
    await client.post("/api/labspec/config", json={"folder": str(watch), "units_cm1_confirmed": True})
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 60})
    export(watch, "liquid_01.txt", water())
    export(watch, "ice_02.txt", water(ice=3000))
    for _ in range(2):
        await asyncio.to_thread(lw.scan_once, lw._recording_run())
    out = (await client.get(f"/api/raman-peaks/runs/{rid}")).json()
    assert out["run_id"] == rid and len(out["rows"]) == 2
    ratios = sorted(r["peaks"]["oh"]["bonded_ratio"] for r in out["rows"])
    assert ratios[0] < 0.8 and ratios[1] > 2 * ratios[0]
    assert out["temperature"]["label"] == "Rail temperature" and out["temperature"]["available"]
    assert all(r["temperature_c"] is not None and abs(r["temperature_dt_s"]) <= 30 for r in out["rows"])
    assert out["references"]["ch4"]["hydrate_large_cage_cm1"] == 2904


@pytest.mark.asyncio
async def test_unknown_run_is_404(client):
    assert (await client.get("/api/raman-peaks/runs/nope")).status_code == 404
    assert (await client.get("/api/raman-peaks/runs/nope/scans")).status_code == 404


@pytest.mark.asyncio
async def test_a_depth_scan_is_one_matrix_with_a_time_per_point_and_its_image(client, watch, monkeypatch):
    await save_source(client, SIM)
    rid = await ready_run(client, "rp2")
    assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
    await asyncio.sleep(0.3)
    await client.post("/api/labspec/config", json={"folder": str(watch), "units_cm1_confirmed": True})
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 600})
    ice = [0, 0, 1500, 3000]                                         # deeper points are icier
    Y = np.vstack([water(ice=a, co2=400, seed=k) for k, a in enumerate(ice)])
    for name, raw in (("Z scan_01.l6m", ls6f.spectra_file(X, Y, [-30, -20, -10, 0], full_time="04:00")), ("Z scan_01.l6v", ls6f.image_file()[0])):
        p = watch / name
        p.write_bytes(raw)
        t = time.time() - 20
        os.utime(p, (t, t))
    for _ in range(2):
        await asyncio.to_thread(lw.scan_once, lw._recording_run())
    out = (await client.get(f"/api/raman-peaks/runs/{rid}/scans")).json()
    assert len(out["scans"]) == 1
    s = out["scans"][0]
    assert s["format"] == "LS6" and s["axis"] == "Z" and s["position_unit"] == "um" and s["positions"] == [-30, -20, -10, 0]
    assert s["count"] == 4 and s["complete"] and s["time_per_point"] and s["image"].startswith("images/")
    assert len(s["z"]) == 4 and len(s["x"]) == len(s["z"][0]) <= rp.MAX_GRID
    band = (await client.get(f"/api/raman-peaks/runs/{rid}/scans", params={"lo": 3000, "hi": 3500})).json()["scans"][0]
    assert band["x"][0] >= 3000 and band["x"][-1] <= 3500
    assert (s["binned"] is None) == (len(X) <= rp.MAX_GRID)
    # more points than columns: each column is the mean of the points in it, so a narrow band cannot fall between samples
    monkeypatch.setattr(rp, "MAX_GRID", 40)
    small = (await client.get(f"/api/raman-peaks/runs/{rid}/scans")).json()["scans"][0]
    assert small["binned"] == {"native_points": len(X), "columns": 40} and len(small["x"]) == 40
    edges = np.linspace(X.min(), X.max(), 41)
    for col in (0, 17, 39):
        inside = (X >= edges[col]) & ((X < edges[col + 1]) if col < 39 else (X <= edges[-1]))
        assert small["z"][2][col] == pytest.approx(Y[2][inside].mean(), abs=0.01)
    # peak tracking: each point of the scan has its own time, so the ratio rises along the scan's own timeline
    rows = (await client.get(f"/api/raman-peaks/runs/{rid}")).json()["rows"]
    assert len({r["acquired_utc"] for r in rows}) == 4 and all(r["time_per_point"] for r in rows)
    assert all(r["scan"]["position_unit"] == "um" and r["scan"]["axis"] == "Z" for r in rows)
    assert sum(r["image"] == s["image"] for r in rows) == 1           # the image goes with one spectrum of the scan
    ratios = [r["peaks"]["oh"]["bonded_ratio"] for r in rows]
    assert ratios[-1] > 2 * ratios[0]


@pytest.mark.asyncio
async def test_latest_labspec_spectrum_carries_its_peaks(client, watch):
    await client.post("/api/labspec/config", json={"folder": str(watch), "units_cm1_confirmed": True})
    lw._save_config({**lw.load_config(), "since_unix": time.time() - 60})
    export(watch, "co2_01.txt", water(co2=800))
    lw.scan_once(None)
    lw.scan_once(None)
    latest = (await client.get("/api/labspec/latest")).json()["latest"]
    assert latest["peaks"]["co2"]["found"] and latest["peaks"]["oh"]["measured"]
