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


def bretherton_bubble_dp(ca, sigma, r):
    """Pressure drop across one long bubble [Pa], Bretherton (1961, J. Fluid Mech. 10:166), Ca -> 0, valid Ca < 5e-3:
        P = 3.58 (3 Ca)^(2/3) sigma / r      (equivalently 7.16 (3 Ca)^(2/3) sigma / D, Warnier et al. 2010).
    NOTE: 7.16 multiplies sigma/D, not sigma/r (the earlier repo form 7.16 sigma/r overstated the cap term by 2x)."""
    return 3.58 * (3.0 * ca) ** (2.0 / 3.0) * sigma / r


def bretherton_slip(ca):
    """Fractional excess of bubble speed over the mean flow, W = 1.29 (3 Ca)^(2/3) (Bretherton 1961; <=10 % error for Ca < 5e-3)."""
    return 1.29 * (3.0 * ca) ** (2.0 / 3.0)


def gas_holdup(beta, ca):
    """Gas holdup from the no-slip fraction beta and Bretherton slip: eps_g = beta / (1 + W)."""
    return beta / (1.0 + bretherton_slip(ca))
