"""Detection limits: what the camera and the differential-pressure transducer can each see, and which sees a film first.

Camera: a film of thickness delta spans delta / s_obj pixels (s_obj = camera pixel / magnification); edge detection needs
>= n_px pixels (ASSUMED 3) and the Rayleigh limit 0.61 lambda / NA. Optical contrast of hydrate against water is weak
(n_hydrate ~ 1.35 vs 1.333, textbook order): detection relies on scattering/texture of the porous film and on Raman, not on
refractive contrast; no contrast threshold is modelled here.
Pressure: a Taylor bubble wrapped in a rigid shell no longer translates; the liquid must pass the annular wall film of width h:
    Q = 2 pi r h^3 dP / (12 mu L)   ->  dP_annulus = 12 mu L Q / (2 pi r h^3)          (thin-annulus Poiseuille)
so a lodged shelled bubble is a full blockage at the pump limit, not a graded signal. Before lodging, a film of thickness
delta on the bubble changes the slug/cap balance little; the graded pressure signal is the liquid-slug friction rise in a
partly constricted bore, (r / (r - delta))^4 - 1 over the constricted length fraction f.
"""
from __future__ import annotations

import math


def object_pixel_m(camera_pixel_m: float, magnification: float) -> float:
    return camera_pixel_m / magnification


def min_film_optical_m(camera_pixel_m: float, magnification: float, na: float, n_px: int = 3, wavelength_m: float = 550e-9) -> float:
    return max(n_px * object_pixel_m(camera_pixel_m, magnification), 0.61 * wavelength_m / na)


def pixels_across_film(delta_m: float, camera_pixel_m: float, magnification: float) -> float:
    return delta_m / object_pixel_m(camera_pixel_m, magnification)


def annulus_dp_pa(q_m3_s: float, mu: float, length_m: float, r_m: float, h_m: float) -> float:
    return 12.0 * mu * length_m * q_m3_s / (2.0 * math.pi * r_m * h_m**3)


def constriction_dp_ratio(delta_m: float, r_m: float, length_fraction: float) -> float:
    """Total liquid-friction pressure drop ratio when a fraction of the length is constricted by a wall film delta."""
    return 1.0 - length_fraction + length_fraction * (r_m / (r_m - delta_m)) ** 4


def min_film_pressure_m(dp_baseline_pa: float, resolution_pa: float, r_m: float, length_fraction: float, snr: float = 3.0) -> float:
    """Smallest wall film the transducer resolves (snr x resolution) as a friction rise over the given length fraction."""
    target = 1.0 + snr * resolution_pa / dp_baseline_pa
    ratio_needed = (target - 1.0 + length_fraction) / length_fraction        # (r/(r-d))^4
    if ratio_needed <= 1.0:
        return 0.0
    return r_m * (1.0 - ratio_needed ** -0.25)
