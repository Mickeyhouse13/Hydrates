"""SIMULATION adapters: physically plausible signals built from the repository models. Every sample is tagged kind=simulated.

Scenario (default): pressure 50 bar abs with transducer noise; rail cools from 20 C to the setpoint with the TEC first-order time constant;
feeds 0.1 sccm / 1 uL/min with pump ripple; dP from the design-study Taylor-flow model plus bubble-passage ripple; at t_induction an
optical front appears in the synthetic video (mh100.imaging.analysis.synthetic_front_video) growing at a Chen-range velocity for the
current subcooling; after a delay the Raman spectrum gains the 2904 cm-1 band; dP rises as the film thickens (restriction developing).
"""
from __future__ import annotations

import math

import numpy as np

from .. import physics
from ..models import InstrumentStatus, Kind, Quality, RamanSpectrum, Sample
from .base import CameraAdapter, RamanAdapter, SensorAdapter
from mh100.imaging import raman as rm
from mh100.imaging.analysis import synthetic_front_video


class Scenario:
    def __init__(self, p_bar=50.0, setpoint_c=4.4, t_induction_s=90.0, raman_delay_s=25.0, tau_rail_s=40.0, q_ch4_sccm=0.1, q_h2o_ul_min=1.0,
                 rail_start_c=20.0, seed=0):
        self.p_bar, self.setpoint_c, self.t_induction_s, self.raman_delay_s = p_bar, setpoint_c, t_induction_s, raman_delay_s
        self.tau_rail_s, self.q_ch4_sccm, self.q_h2o_ul_min, self.rail_start_c = tau_rail_s, q_ch4_sccm, q_h2o_ul_min, rail_start_c
        self.rng = np.random.default_rng(seed)
        self.t_eq_c = physics.t_eq_c(p_bar) or 9.4
        v = physics.hydro_summary(100.0, 50.0, p_bar, setpoint_c, 0.0 + 1.84, q_h2o_ul_min)
        self._path, self._followed = None, None
        self.dp_model_mbar = v["dP_total_mbar"]
        self.bubble_freq = v["bubble_freq_Hz"]

    # The stage as a plant the controller drives: tau_plant * dT/dt = (T_free - T) - G * I. The closed loop is faster than the
    # plant (tau_rail_s), so the current starts high and falls to the holding current: the drive a real loop would show.
    tau_plant_s, gain_k_per_a = 120.0, -17.33

    def tec_current_a(self, t):
        rail = self.rail_c(t)
        setpoint = self._followed[2] if self._followed else self.setpoint_c
        d_rail_dt = -(rail - setpoint) / self.tau_rail_s
        return (self.tau_plant_s * d_rail_dt - (self.rail_start_c - rail)) / self.gain_k_per_a

    # Capillary-wall probe at the viewing spot (controller input 2): the rail plus a steady offset, plus the warming of the
    # hydrate's heat of formation while the front grows (rises over ~8 s, fades over ~3 min). Amplitude 0.08 K: within the
    # 0.1-1 K the design thermal model gives for the 3.9 mW upper-bound heat (thermal_network.fluid_rail_offset).
    wall_offset_k, release_k = 0.3, 0.08

    def capillary_wall_c(self, t):
        x = t - self.t_induction_s
        bump = self.release_k * (1 - math.exp(-x / 8.0)) * math.exp(-x / 180.0) if x > 0 else 0.0
        return self.rail_c(t) + self.wall_offset_k + bump

    def follow(self, path) -> None:
        """Follow a run's planned path instead of the scenario: path() gives (rail setpoint C, pressure bar) now. None: stop."""
        self._path, self._followed = path, None

    def step(self, t) -> tuple[float, float]:
        """(rail setpoint, pressure) at t. While following, the rail trails the moving setpoint with the same time constant."""
        now = self._path() if self._path else None
        if now is None:
            self._followed = None
            return self.setpoint_c, self.p_bar
        target, p = now
        last_t, rail = self._followed[:2] if self._followed else (t, target)         # a followed run begins at its warm start
        self._followed = (t, target + (rail - target) * math.exp(-max(t - last_t, 0.0) / self.tau_rail_s), target)
        return target, p

    def rail_c(self, t):
        if self._followed:
            return self._followed[1]
        return self.setpoint_c + (self.rail_start_c - self.setpoint_c) * math.exp(-t / self.tau_rail_s)

    def subcooling_k(self, t):
        return self.t_eq_c - (self.rail_c(t) + physics.FLUID_OFFSET_K)

    def front_speed_um_s(self, t):
        # Chen-range: 3.1 um/s at 1 K to 124 um/s at 4 K, ~ dT^2.5 scaling of the study model
        d = max(self.subcooling_k(t), 0.0)
        return float(min(3.1 * (d / 1.0) ** 2.5, 196.3)) if d > 0 else 0.0

    def film_fraction(self, t):
        if t < self.t_induction_s:
            return 0.0
        return min((t - self.t_induction_s) / 240.0, 1.0)        # film covers the cooled length over ~4 min


class SimSensors(SensorAdapter):
    id, name, kind, data_kind = "sim-sensors", "Simulated sensor bus", "sensor", Kind.SIMULATED
    channels = ("p_up_bar", "p_down_bar", "dp_mbar", "t_rail_c", "t_rail_setpoint_c", "t_hot_c", "t_coolant_in_c", "tec_current_a",
                "capillary_wall_c", "q_ch4_sccm", "q_h2o_ul_min", "purge_slpm", "enclosure_dewpoint_c")

    def __init__(self, scenario: Scenario):
        super().__init__()
        self.s = scenario

    async def connect(self):
        self._connected = True

    async def read(self, t):
        s, r = self.s, self.s.rng
        setpoint, p_bar = s.step(t)
        p_up = p_bar + r.normal(0, 0.02)
        film = s.film_fraction(t)
        dp = s.dp_model_mbar * (1 + 0.5 * film + 15.0 * max(film - 0.8, 0.0) / 0.2) * (1 + 0.15 * math.sin(2 * math.pi * s.bubble_freq * t)) + r.normal(0, 0.3)
        rail = s.rail_c(t) + r.normal(0, 0.02)
        vals = {"p_up_bar": p_up, "p_down_bar": p_up - dp / 1000.0 + r.normal(0, 0.02), "dp_mbar": dp, "t_rail_c": rail,
                "t_rail_setpoint_c": setpoint, "t_hot_c": 24.0 + 3.0 * (1 - math.exp(-t / s.tau_rail_s)) + r.normal(0, 0.05),
                "t_coolant_in_c": 20.0 + r.normal(0, 0.05), "tec_current_a": s.tec_current_a(t) + r.normal(0, 0.01),
                "capillary_wall_c": s.capillary_wall_c(t) + r.normal(0, 0.004),
                "q_ch4_sccm": s.q_ch4_sccm * (1 + r.normal(0, 0.01)), "q_h2o_ul_min": s.q_h2o_ul_min * (1 + 0.02 * math.sin(2 * math.pi * t / 7.0)),
                "purge_slpm": 0.2 + r.normal(0, 0.002), "enclosure_dewpoint_c": -25.0 + r.normal(0, 0.2)}
        self.last_update_s = t
        return {k: Sample(t_s=t, channel=k, value=float(v), kind=Kind.SIMULATED, quality=Quality.OK, source=self.id) for k, v in vals.items()}


class SimCamera(CameraAdapter):
    id, name, data_kind = "sim-camera", "Simulated microscope camera", Kind.SIMULATED
    fps = 10.0
    um_per_px, um_per_px_sigma = 0.86, 0.02          # 4x objective on a 3.45 um pixel (example, not a selection)

    def __init__(self, scenario: Scenario, h=120, w=480):
        super().__init__()
        self.s, self.h, self.w = scenario, h, w
        self._cache: dict[int, np.ndarray] = {}

    async def connect(self):
        self._connected = True

    def _render(self, t):
        s = self.s
        v_px = s.front_speed_um_s(t) / self.um_per_px
        frames, _, _ = synthetic_front_video(n_frames=1, fps=self.fps, h=self.h, w=self.w, x0_px=60.0, v_px_s=0.0, t_start_s=0.0 if t >= s.t_induction_s else 1e9,
                                             noise=2.0, seed=int(t * 10) % 100000, drift_px_per_s=0.0)
        img = frames[0]
        if t >= s.t_induction_s:
            # front position integrates the (slowly varying) speed since induction; approximate with current speed x elapsed
            xf = 60.0 + v_px * (t - s.t_induction_s)
            xx = np.arange(self.w)[None, :]
            edge = 0.5 * (1 - np.tanh((xx - xf) / 2.0))
            tex = 25.0 * (np.random.default_rng(int(t)).random((self.h, self.w)) - 0.5) * edge
            img = 100 + 0.02 * (xx - self.w / 2) + 60.0 * edge + tex + np.random.default_rng(int(t * 10)).normal(0, 2.0, (self.h, self.w))
        # capillary walls: dark bands top and bottom (bore occupies the middle 100 um ~ 116 px at 0.86 um/px)
        bore = int(100 / self.um_per_px)
        y = np.arange(self.h)[:, None]
        wall = ((y < (self.h - bore) / 2) | (y > (self.h + bore) / 2)).astype(float)
        img = img * (1 - 0.45 * wall)
        return np.clip(img, 0, 255).astype(np.uint8)

    async def frame(self, t):
        self.last_update_s = t
        return self._render(t), {"t_s": t, "kind": "simulated", "um_per_px": self.um_per_px, "source": self.id, "timestamp_source": "host"}


class SimRaman(RamanAdapter):
    id, name, data_kind = "sim-raman", "Simulated Raman spectrometer", Kind.SIMULATED
    acquisition_s = 5.0

    def __init__(self, scenario: Scenario):
        super().__init__()
        self.s = scenario

    async def connect(self):
        self._connected = True

    async def spectrum(self, t):
        s = self.s
        t_conf = s.t_induction_s + s.raman_delay_s
        hyd = 0.0 if t < t_conf else min((t - t_conf) / 60.0, 1.0) * 60.0
        x, y = rm.synthetic_spectrum(hydrate_amp=hyd, gas_amp=40.0, noise=1.5, seed=int(t) % 10000)
        self.last_update_s = t
        return RamanSpectrum(t_s=t, x_cm1=[float(v) for v in x], y=[float(v) for v in y], kind=Kind.SIMULATED, source=self.id, acquisition_s=self.acquisition_s)


def simulated_status(a, now_s):
    st = a.status(now_s)
    return InstrumentStatus(**{**st.model_dump(), "state": "simulated", "detail": "SIMULATION mode: generated signal, not an instrument"})
