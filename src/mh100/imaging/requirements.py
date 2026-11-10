"""Imaging requirement calculators (pure numpy-free maths). The camera, relay optics and microscope are UNKNOWN: every camera-dependent
quantity is a function of an explicit input, never a built-in assumption.

Objectives:
  LCPLN50XIR  50x / NA 0.65 / OFN 22 / WD 4.35-5.09 mm (glass)  -- user-supplied Evident/Edmund listings (existing Raman objective)
  MPlanN 10x  10x / NA 0.25 / WD 10.6 mm                        -- used by Chen et al. 2017 for Raman; OFN NOT given (assumed 22 for FOV maths only, TO VERIFY)
  5x          UNKNOWN model: NA, WD and OFN must be taken from a datasheet before any choice.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

V_FAST = 196.3e-6      # m/s  Chen 2017 fastest propagation rate
V_SLOW = 3.1e-6        # m/s  slowest


@dataclass(frozen=True)
class Objective:
    name: str
    mag: float
    na: float | None
    wd_mm: tuple | None
    ofn_mm: float | None
    status: str


OBJECTIVES = {
    "50x": Objective("Olympus LCPLN50XIR", 50.0, 0.65, (4.35, 5.09), 22.0, "user-supplied listings (WD conflict with Edmund 3.76-4.50 mm)"),
    "10x": Objective("Olympus MPlanN 10x (Chen 2017)", 10.0, 0.25, (10.6, 10.6), None, "NA and WD from Chen 2017; OFN not given, verify"),
    "5x": Objective("5x (model unknown)", 5.0, None, None, None, "UNKNOWN: choose only after datasheet and working-distance check"),
}


def rayleigh_um(wavelength_nm: float, na: float) -> float:
    """Rayleigh lateral resolution 0.61 lambda / NA [um]."""
    return 0.61 * wavelength_nm * 1e-3 / na


def object_field_mm(ofn_mm: float, mag: float) -> float:
    return ofn_mm / mag


def object_pixel_um(pixel_um: float, mag_total: float) -> float:
    return pixel_um / mag_total


def max_object_pixel_um(resolution_um: float, oversample: float = 2.0) -> float:
    """Largest object-plane pixel that still samples a feature of size `resolution_um` at `oversample` samples per resolution length."""
    return resolution_um / oversample


def required_magnification(sensor_dim_mm: float, field_mm: float) -> float:
    return sensor_dim_mm / field_mm


def frame_displacement_um(v_m_s: float, fps: float) -> float:
    return v_m_s / fps * 1e6


def max_exposure_ms(blur_um: float, v_m_s: float) -> float:
    """Longest exposure keeping motion blur below blur_um [ms]."""
    return blur_um * 1e-6 / v_m_s * 1e3


def time_to_leave_fov_s(fov_um: float, v_m_s: float) -> float:
    return fov_um * 1e-6 / v_m_s


def fields_to_tile(length_mm: float, fov_mm: float) -> float:
    return length_mm / fov_mm


def velocity_uncertainty_um_s(sigma_x_um: float, n_frames: int, fps: float) -> float:
    """1-sigma slope uncertainty of a straight-line fit to n equally spaced frames: sigma_v = sigma_x sqrt(12/(N(N^2-1))) * fps."""
    if n_frames < 3:
        raise ValueError("need >= 3 frames")
    return sigma_x_um * math.sqrt(12.0 / (n_frames * (n_frames**2 - 1))) * fps


def frames_for_velocity_precision(sigma_x_um: float, fps: float, target_sigma_v_um_s: float) -> int:
    n = 3
    while velocity_uncertainty_um_s(sigma_x_um, n, fps) > target_sigma_v_um_s and n < 10**6:
        n += 1
    return n


def data_rate_mb_s(width_px: int, height_px: int, bits: int, fps: float) -> float:
    return width_px * height_px * bits / 8 * fps / 1e6


def storage_gb(rate_mb_s: float, hours: float) -> float:
    return rate_mb_s * 3600 * hours / 1e3


def ring_buffer_seconds(buffer_gb: float, rate_mb_s: float) -> float:
    return buffer_gb * 1e3 / rate_mb_s


def induction_storage_gb(hours: float, slow_fps: float, w: int, h: int, bits: int, burst_s: float, burst_fps: float, n_bursts: int = 1) -> float:
    """Continuous slow recording plus n high-speed bursts (event-triggered)."""
    slow = data_rate_mb_s(w, h, bits, slow_fps)
    fast = data_rate_mb_s(w, h, bits, burst_fps)
    return (slow * 3600 * hours + fast * burst_s * n_bursts) / 1e3
