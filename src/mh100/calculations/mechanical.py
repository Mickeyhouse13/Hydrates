"""8.12 Mechanical estimates. Elastic stress only; NOT an allowable working pressure for brittle silica."""


def lame_hoop_inner(p_int, r_i, r_o, p_ext=0.0):
    """Hoop stress at bore [Pa]: sigma = (p_i(ro^2+ri^2) - 2 p_o ro^2)/(ro^2-ri^2)."""
    return (p_int * (r_o**2 + r_i**2) - 2.0 * p_ext * r_o**2) / (r_o**2 - r_i**2)


def lame_hoop_factor(r_i, r_o):
    return (r_o**2 + r_i**2) / (r_o**2 - r_i**2)


def thermal_strain(alpha, dT):
    return alpha * dT


def free_expansion(alpha, length, dT):
    """Unconstrained length change [m]."""
    return alpha * length * dT


# ---- Phase 4 mechanical constraints (elastic, unsourced material constants flagged; NOT allowable stresses) ----
E_SILICA = 73e9        # Pa, textbook, UNSOURCED
RHO_SILICA = 2200.0    # kg/m^3, textbook, UNSOURCED
CTE_CU = 16.5e-6       # 1/K, textbook, UNSOURCED
CTE_AL = 23e-6
CTE_SILICA = 0.55e-6
G = 9.80665


def annulus_area(d_out, d_in):
    import math
    return math.pi / 4 * (d_out**2 - d_in**2)


def second_moment(d_out, d_in):
    import math
    return math.pi / 64 * (d_out**4 - d_in**4)


MIN_BEND_RADIUS_M = 42.1e-3       # Molex written reply 2026-11-15: recommended minimum for lifetime (40 kpsi)
BEND_STRESS_LIMIT_PA = 40e3 * 6894.757   # 40 kpsi, the stress Molex associates with that radius
PROOF_TEST_PA = 100e3 * 6894.757         # 100 kpsi proof test: flaw screen only


def bend_radius_ok(bend_radius, limit=MIN_BEND_RADIUS_M):
    """True if a routing bend respects the Molex recommended minimum radius."""
    return bend_radius >= limit


def bending_stress(d_out, bend_radius, E=E_SILICA):
    """Surface bending stress for a tube bent to radius R: sigma = E (D/2)/R. Elastic; says nothing about allowable stress."""
    return E * (d_out / 2) / bend_radius


def min_radius_for_stress(d_out, sigma, E=E_SILICA):
    return E * (d_out / 2) / sigma


def self_weight_per_length(d_out, d_in, rho=RHO_SILICA):
    return rho * annulus_area(d_out, d_in) * G


def cantilever_tip_deflection_self_weight(d_out, d_in, length, E=E_SILICA):
    return self_weight_per_length(d_out, d_in) * length**4 / (8 * E * second_moment(d_out, d_in))


def simply_supported_mid_deflection_self_weight(d_out, d_in, span, E=E_SILICA):
    return 5 * self_weight_per_length(d_out, d_in) * span**4 / (384 * E * second_moment(d_out, d_in))


def differential_expansion(length, d_t, cte_a, cte_b):
    """Length mismatch between two parts over d_t [m]."""
    return abs(cte_a - cte_b) * length * d_t
