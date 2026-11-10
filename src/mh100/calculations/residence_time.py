"""8.3 Nominal (homogeneous, no-slip) residence time. Not a measured phase residence time."""


def nominal_residence_time(volume, q_gas_r, q_liq):
    """tau = V / (Q_g,r + Q_l). Gas and liquid residence times differ with slip/holdup."""
    q = q_gas_r + q_liq
    if q <= 0:
        raise ValueError("total flow must be > 0")
    return volume / q


def no_slip_gas_fraction(q_gas_r, q_liq):
    """beta = Q_g/(Q_g+Q_l). Homogeneous value; NOT a measured void fraction."""
    return q_gas_r / (q_gas_r + q_liq)
