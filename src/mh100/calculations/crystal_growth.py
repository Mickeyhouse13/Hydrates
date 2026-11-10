"""8.10 Growth distance and 8.6 stoichiometry."""
from . import fluids

HYDRATION_NUMBER_SI = 5.75  # CH4 . 5.75 H2O, ideal full occupancy

# Chen, Pinho, Hartman, Lab Chip 2017, 17, 3051 (abstract): propagation rate range in a silicon microreactor
V_GROWTH_MIN = 3.1e-6    # m/s
V_GROWTH_MAX = 196.3e-6  # m/s


def growth_distance(v, t):
    """L = v t [m]"""
    return v * t


def time_to_traverse(length, v):
    return length / v


def stoich_water_for_methane(n_ch4_dot, n_h=HYDRATION_NUMBER_SI):
    """mol/s of water required to convert all methane to ideal sI hydrate."""
    return n_h * n_ch4_dot


def stoich_summary(q_std_ch4, q_water, rho_water, n_h=HYDRATION_NUMBER_SI):
    """Stoichiometric LIMITS only (not kinetic conversion).

    Returns methane [mol/s], water [mol/s], water-required-per-methane, and which feed is limiting.
    """
    n_ch4 = fluids.methane_molar_flow(q_std_ch4)
    n_w = q_water * rho_water / fluids.WATER_M
    n_w_req = n_h * n_ch4
    if n_w_req > n_w:
        limiting, max_conv_ch4, max_conv_w = "water", n_w / n_w_req, 1.0
    else:
        limiting, max_conv_ch4, max_conv_w = "methane", 1.0, n_w_req / n_w
    return {
        "n_ch4_mol_s": n_ch4, "n_water_mol_s": n_w, "n_water_required_mol_s": n_w_req,
        "water_to_methane_ratio": n_w / n_ch4, "limiting": limiting,
        "max_methane_conversion": max_conv_ch4, "max_water_conversion": max_conv_w,
    }
