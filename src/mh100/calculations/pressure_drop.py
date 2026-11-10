"""8.5 Pressure loss. Single-phase laminar Hagen-Poiseuille plus a homogeneous two-phase ESTIMATE.

The homogeneous estimate is NOT a bound and not a validated two-phase correlation: it can fall BELOW
the liquid-only value (gas-rich mixture viscosity), whereas real slug flow adds Bretherton bubble
terms, fittings, and hydrate-growth blockage. A proper two-phase analysis is still open.
"""
import math


def hagen_poiseuille(mu, length, q, d):
    """dP = 128 mu L Q / (pi d^4)  [Pa]. Laminar, fully developed, incompressible."""
    return 128.0 * mu * length * q / (math.pi * d**4)


def homogeneous_two_phase(mu_l, mu_g, length, q_l, q_g, d):
    """Mixture viscosity from no-slip volumetric quality (harmonic). Rough estimate only, not a bound."""
    beta = q_g / (q_g + q_l)
    mu_m = 1.0 / (beta / mu_g + (1.0 - beta) / mu_l)
    return hagen_poiseuille(mu_m, length, q_g + q_l, d)


def sensitivity_exponent():
    """dP ~ d^-4 at fixed Q."""
    return -4
