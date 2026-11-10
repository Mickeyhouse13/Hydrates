"""8.4 Hydrodynamics. Superficial velocities, dimensionless groups, Bretherton film.

Interfacial tension sigma is a REQUIRED input (no sourced water-methane value is embedded).
"""
import math
from .geometry import area

G = 9.80665


def superficial(q, d):
    """j = Q/A [m/s]"""
    return q / area(d)


def reynolds(rho, u, d, mu):
    return rho * u * d / mu


def capillary_number(mu, u, sigma):
    return mu * u / sigma


def weber(rho, u, d, sigma):
    return rho * u**2 * d / sigma


def bond(delta_rho, d, sigma):
    return delta_rho * G * d**2 / sigma


def bretherton_film(d, ca):
    """Aussilous-Quere film thickness for a wetting-liquid film around a slug, valid for Ca << 1.
    delta/r = 1.34 Ca^(2/3) / (1 + 3.35 Ca^(2/3)). Assumes bubble slug flow with fully wetting liquid;
    must be validated against observed morphology."""
    r = d / 2.0
    c = ca ** (2.0 / 3.0)
    return r * 1.34 * c / (1.0 + 3.35 * c)


def diffusion_time(delta, diffusivity):
    """t_D ~ delta^2 / D. delta is the diffusion length, NOT assumed equal to the capillary radius."""
    return delta**2 / diffusivity
