"""Thermal identification and heat-release onset, on synthetic records with a known answer, then through the API."""
import numpy as np
import pytest

from mh100_app import heat_release as hr, thermal_id as ti
from mh100_app.run_series import RunSeries, Series

TAU, GAIN, T_FREE, DELAY = 120.0, -17.33, 20.0, 2.0     # plant: tau dT/dt = (T_free - T) + K u(t - delay)


def closed_loop(schedule, dt=0.5, seed=1, kp=0.25, ki=0.004, noise=0.01):
    """The stage plant under a PI loop, with a setpoint schedule [(t_from, setpoint), ...]; readings every dt."""
    rng = np.random.default_rng(seed)
    t_end = schedule[-1][0] + 600
    n = int(t_end / dt)
    t = np.arange(n) * dt
    sp = np.array([next(s for a, s in reversed(schedule) if a <= x) for x in t])
    T, u, integ = np.empty(n), np.empty(n), 0.0
    T[0] = T_FREE
    lag = int(DELAY / dt)
    for i in range(n):
        e = T[i] - sp[i]                              # positive drive cools (K is negative)
        integ += e * dt
        u[i] = max(0.0, kp * e + ki * integ)
        if i + 1 < n:
            ud = u[i - lag] if i >= lag else 0.0
            T[i + 1] = T[i] + dt * ((T_FREE - T[i]) + GAIN * ud) / TAU
    return t, T + rng.normal(0, noise, n), sp, u


def series(**channels) -> RunSeries:
    t = channels.pop("t")
    return RunSeries("r1", "LAB_CONTROLLER", True, None, {k: Series(t, np.asarray(v, float)) for k, v in channels.items()},
                     {k: "measured" for k in channels})


def test_thermal_identification_recovers_the_plant_and_heat_leak():
    t, T, sp, u = closed_loop([(0, 5.0), (900, 10.0), (1800, 2.0)])
    out = ti.identify(series(t=t, te_control_temp_c=T, te_setpoint_c=sp, te_output_power_pct=u))
    assert out["available"] and out["channels"]["drive"] == "te_output_power_pct" and out["channels"]["drive_unit"] == "%"
    plant = out["plant"]
    assert plant["usable"] and plant["r2"] > 0.9
    assert plant["tau_s"] == pytest.approx(TAU, rel=0.15)
    assert plant["gain_k_per_unit"] == pytest.approx(GAIN, rel=0.15)
    assert plant["t_free_c"] == pytest.approx(T_FREE, abs=1.0)
    assert plant["delay_s"] == pytest.approx(DELAY, abs=1.5)
    assert [s["setpoint_c"] for s in out["steps"]] == [5.0, 10.0, 2.0]          # every setpoint change is a step
    first = out["steps"][0]
    assert first["step_k"] == pytest.approx(-15.0, abs=0.1) and first["settled"] and first["t63_s"] < first["settling_s"]
    leak = out["heat_leak"]                                                        # steady drive = (T - T_free)/K
    assert leak["usable"] and leak["n_setpoints"] == 3
    assert leak["drive_per_k"] == pytest.approx(1 / GAIN, rel=0.1)
    assert leak["zero_drive_c"] == pytest.approx(T_FREE, abs=1.0)


def test_without_drive_only_step_metrics_and_reasons():
    t, T, sp, _ = closed_loop([(0, 5.0)])
    out = ti.identify(series(t=t, te_control_temp_c=T, te_setpoint_c=sp))
    assert out["available"] and len(out["steps"]) == 1
    assert out["plant"]["usable"] is False and "drive" in out["plant"]["reason"]
    assert ti.identify(series(t=t, te_control_temp_c=T))["available"] is False      # no setpoint: nothing to compare with


def probe_record(event_at=None, amp=0.08, dur=1800, dt=1.0, noise=0.004, seed=3, settle_at=200):
    rng = np.random.default_rng(seed)
    t = np.arange(0, dur, dt)
    sp = np.full(len(t), 4.0)
    block = np.where(t < settle_at, 4.0 + 16.0 * np.exp(-t / 40.0), 4.0) + rng.normal(0, 0.01, len(t))
    wall = block + 0.3 + rng.normal(0, noise, len(t))
    if event_at is not None:
        x = t - event_at
        wall += np.where(x > 0, amp * (1 - np.exp(-x / 8.0)) * np.exp(-x / 180.0), 0.0)
    return series(t=t, te_control_temp_c=block, te_setpoint_c=sp, capillary_wall_c=np.round(wall, 2))   # input 2 reads in 0.01 K


def test_heat_release_onset_is_found_where_the_warming_starts():
    out = hr.analyse(probe_record(event_at=700))
    assert out["available"] and out["n_events"] == 1
    ev = out["first_event"]
    assert ev["onset_s"] == pytest.approx(700, abs=15)
    assert ev["alarm_s"] >= ev["onset_s"] and ev["peak_k"] == pytest.approx(0.07, abs=0.02)
    assert ev["area_k_s"] > 0 and ev["snr"] > 5
    assert ev["after_hold_start_s"] == pytest.approx(ev["onset_s"] - out["holds"][0]["from_s"], abs=0.2)


def test_no_event_reports_how_small_an_event_could_be_missed():
    out = hr.analyse(probe_record())
    assert out["available"] and out["n_events"] == 0 and out["onset_s"] is None
    assert 0.005 < out["detection_limit_k"] < 0.05                              # 3 noise widths, never below quantisation
    long_quiet = hr.analyse(probe_record(dur=7200, seed=11))                       # two hours of noise: no false alarm
    assert long_quiet["n_events"] == 0


def test_heat_release_says_what_is_missing():
    t = np.arange(0, 600.0)
    no_probe = hr.analyse(series(t=t, te_control_temp_c=np.full(600, 4.0), te_setpoint_c=np.full(600, 4.0)))
    assert no_probe["available"] is False and "input 2" in no_probe["reason"]
    cooling = hr.analyse(probe_record(dur=150, settle_at=1000))                  # never settled: nothing analysed
    assert cooling["n_analysed"] == 0 and cooling["reason"]


@pytest.mark.asyncio
async def test_api_on_a_simulated_run(client):
    from tests.test_run_control import SIM, confirm_all, create, save_source
    import asyncio
    await save_source(client, SIM)
    r = await create(client, "thermal-1")
    rid = r.json()["run"]["run_id"]
    await confirm_all(client, rid)
    assert (await client.post(f"/api/lab-runs/{rid}/start")).status_code == 200
    for _ in range(60):
        if (await client.get(f"/api/lab-runs/{rid}/samples")).json().get("samples"):
            break
        await asyncio.sleep(0.25)
    await asyncio.sleep(1.0)
    assert (await client.post(f"/api/lab-runs/{rid}/finish", json={})).status_code == 200
    tid = (await client.get(f"/api/portal/runs/{rid}/thermal-identification")).json()
    assert tid["available"] and tid["simulated"] and tid["channels"]["temperature"] == "t_rail_c"
    assert tid["channels"]["drive"] == "tec_current_a"
    heat = (await client.get(f"/api/portal/runs/{rid}/heat-release")).json()
    assert heat["available"] and heat["simulated"] and heat["probe_channel"] == "capillary_wall_c"
    combined = (await client.get("/api/portal/thermal-identification")).json()
    assert combined["n_runs"] == 0                                                 # simulated runs only on request
    assert (await client.get("/api/portal/thermal-identification?include_simulated=true")).json()["n_runs"] == 1
    assert (await client.get("/api/portal/runs/nope/heat-release")).status_code == 404


def test_a_drive_in_lockstep_with_temperature_is_refused_not_fitted():
    """One clean exponential step (what a purely proportional response gives): drive is a linear function of temperature,
    so plant and loop are not separable. The fit must say so instead of returning a confident wrong time constant."""
    rng = np.random.default_rng(5)
    t = np.arange(0, 300, 0.5)
    T = 4.4 + 15.6 * np.exp(-t / 40.0)
    u = (120.0 * (-(T - 4.4) / 40.0) - (20.0 - T)) / -17.33                 # the drive that produces exactly this response
    out = ti.identify(series(t=t, te_control_temp_c=T + rng.normal(0, 0.02, len(t)), te_setpoint_c=np.full(len(t), 4.4),
                            tec_current_a=u + rng.normal(0, 0.01, len(t))))
    plant = out["plant"]
    assert plant["usable"] is False and plant["drive_explained_by_temperature"] > 0.99
    assert "cannot be told apart" in plant["reason"] and "tau_s" not in plant
    assert out["steps"][0]["t63_s"] == pytest.approx(40, abs=3)             # the closed-loop step metrics still hold
