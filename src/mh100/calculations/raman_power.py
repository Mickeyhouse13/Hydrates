"""Raman laser power: REPORTED SOURCE power versus actual SAMPLE power, and a heating order-of-magnitude.

Chen 2017 reports a 532 nm DPSS laser with 48 mW source power. That figure is the SOURCE power, NOT the power at the sample: filters/ND
settings, the objective, the optical windows and the capillary all attenuate it, and none of those transmissions is known for the
current laboratory. The 532 nm wavelength is published historical evidence, not confirmation of the installed laser.
`sample_power_mw` therefore returns None until every attenuation term is supplied.
"""
from __future__ import annotations

import math

N_GLASS = 1.46          # fused silica order (ASSUMED for Fresnel losses)
K_WATER = 0.6           # W/m.K


def fresnel_surface_reflectance(n1=1.0, n2=N_GLASS):
    return ((n2 - n1) / (n2 + n1)) ** 2


def window_transmission(n_air_glass_surfaces=4, n=N_GLASS):
    """Ideal uncoated Fresnel transmission through the cover and the enclosure window (4 air/glass surfaces). Excludes absorption and coatings."""
    return (1.0 - fresnel_surface_reflectance(1.0, n)) ** n_air_glass_surfaces


def sample_power_mw(p_source_mw, t_filters=None, t_objective=None, t_windows=None, t_other=None):
    """Power at the sample [mW] = source x filters x objective x windows x other. Returns (value, reason); value is None if any term is unknown."""
    terms = {"filters/ND": t_filters, "objective": t_objective, "windows": t_windows, "other optics": t_other}
    missing = [k for k, v in terms.items() if v is None]
    if missing:
        return None, "UNKNOWN transmission: " + ", ".join(missing) + f" (source {p_source_mw} mW is NOT the sample power)"
    p = p_source_mw
    for v in terms.values():
        if not 0.0 <= v <= 1.0:
            raise ValueError("transmissions must be in [0, 1]")
        p *= v
    return p, "ok"


def upper_bound_sample_power_mw(p_source_mw, n_air_glass_surfaces=4):
    """Hard upper bound: source power x ideal window transmission only (all other attenuation set to 1). Not an estimate of the real power."""
    return p_source_mw * window_transmission(n_air_glass_surfaces)


def irradiance_w_cm2(p_mw, spot_radius_um):
    return (p_mw * 1e-3) / (math.pi * (spot_radius_um * 1e-4) ** 2)


def spot_radius_um(wavelength_nm, na):
    """Diffraction-limited spot radius ~ 0.61 lambda / NA (Airy first zero); real spots are larger (aberration, overfill)."""
    return 0.61 * wavelength_nm * 1e-3 / na


def heating_rise_k(p_sample_mw, absorbed_fraction, spot_radius_um_, k=K_WATER):
    """Steady point-source estimate dT = f P / (4 pi k a). ORDER OF MAGNITUDE ONLY: the absorbed fraction f is UNKNOWN (swept by the caller),
    and the method ignores convection, the capillary wall and the hydrate's own conductivity."""
    return absorbed_fraction * p_sample_mw * 1e-3 / (4 * math.pi * k * spot_radius_um_ * 1e-6)


def collection_ratio(na_a, na_b):
    """Relative collected signal (NA^2 scaling, geometric) of objective a versus b."""
    return (na_a / na_b) ** 2
