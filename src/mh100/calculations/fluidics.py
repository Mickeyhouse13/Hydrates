"""Phase 4 fluidic connections: dead volume vs reactor volume. Seal/ferrule design is undetermined, so dead volume is a
function of the unsealed bore length, not a prediction."""
import math

from . import geometry as g

MICROTEE_P888_NL = 29.0     # README sec. 7: IDEX P-888, ~150 um bore, 29 nL (candidate, not confirmed compatible)
MICROTEE_UH750_NL = 84.0    # README sec. 7: IDEX UH-750, ~250 um bore, 84 nL


def bore_volume_per_mm(bore_d):
    """Volume of an open cylindrical bore per mm length [uL/mm] (bore_d in m)."""
    return math.pi / 4 * bore_d**2 * 1e-3 * 1e9


def annulus_dead_volume(bore_d, capillary_od, open_length):
    """Fluid-filled annulus between a fitting bore and the capillary OD over open_length [m] -> uL."""
    return math.pi / 4 * (bore_d**2 - capillary_od**2) * open_length * 1e9


def dead_volume_fraction(dead_ul, d_cap=100e-6, cooled=0.05):
    """Dead volume as a fraction of the cooled capillary volume."""
    return dead_ul / (g.volume(d_cap, cooled) * 1e9)


def length_for_fraction(bore_d, fraction, d_cap=100e-6, cooled=0.05):
    """Open bore length [mm] whose volume equals `fraction` of the cooled capillary volume."""
    v_ul = fraction * g.volume(d_cap, cooled) * 1e9
    return v_ul / bore_volume_per_mm(bore_d)
