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
