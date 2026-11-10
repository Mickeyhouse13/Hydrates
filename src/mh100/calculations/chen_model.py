"""Chen, Pinho & Hartman, Lab Chip 2017, 17, 3051 -- benchmark data and propagation model.

Source: main text supplied by the user (ESI NOT available: Figs S1-S4 and the model derivations are unread).
The fitted parameters are APPARATUS DEPENDENT (silicon/Pyrex microchannel, annular flow, TEC cooling) and are
NOT transferable to the TSU capillary. Use only to benchmark and to bound expectations.

Published apparatus (Sec. 2): 200x200 um etched silicon channels, 1 mm Pyrex lid; mixing zone 4.5 uL, crystallization
zone 27.7 uL; flow 2-80 uL/min -> residence 0.4-16.1 min; TEC TE Technology HP-127-1.4-1.5-74 (65 W max), cooling rate
1.05 K/s, thermistor MP-2444 + PID; dry-air-purged heat sink; IR camera map of temperature; ISCO 65DM pumps;
Equilibar ZF1SNN8 BPR; WIKA A-10 transducers (+/-0.5 %); Raman: 532 nm, 48 mW, 10x/0.25 NA/10.6 mm WD;
camera 2.78 um/px at 15 fps (rate accuracy 0.20 um/s); T_eq +/-0.01 K, control +/-0.05 K.
"""
import math

# Table 2: Teq [K], P [bar], h' [W K^-2.5 m^-2], k' [m/s], kC [m/s], M_H, beta_B(4 K), beta_B(1 K)
TABLE2 = [
    (274.65, 30.0, 2.36e3, 1.48e-3, 5.98e-3, 0.50, 0.79, 25.1),
    (277.65, 39.6, 2.55e3, 2.01e-3, 6.70e-3, 0.55, 1.31, 41.4),
    (279.65, 49.5, 2.65e3, 2.46e-3, 7.18e-3, 0.59, 1.92, 60.6),
    (281.35, 60.8, 3.09e3, 2.91e-3, 7.59e-3, 0.62, 2.40, 75.6),
    (283.15, 71.5, 3.44e3, 3.54e-3, 8.07e-3, 0.66, 3.08, 97.0),
    (284.25, 80.9, 3.57e3, 3.86e-3, 8.31e-3, 0.68, 3.69, 116.0),
]
TABLE2_KEYS = ("Teq_K", "P_bar", "h_prime", "k_prime", "kC", "M_H", "beta_B_4K", "beta_B_1K")

N_EXP = 2.5                    # fitted, constant for all conditions
RHO_H = 920.0                  # kg/m^3, hydrate density (~)
DH_KJ_PER_KG = 436.5           # kJ/kg hydrate (Sloan & Koh, cited by Chen)
OMEGA_CH4 = 0.13               # weight fraction of CH4 in hydrate (~)
M_CH4 = 0.016                  # kg/mol (as used by Chen)
DELTA_S = 0.13e-6              # m, stagnant-film thickness (Chen, from eq 7)
EA = 64.83e3                   # J/mol, activation energy of surface integration
A_PRE = 3.25e9                 # m/s, pre-exponential factor
CH4_TO_H2O_SOLUBILITY_RATIO = 1.0 / 571.0   # Cmethane/Cwater at 50 bar, 273.15 K
DC_STATED = 1.5e3              # mol/m^3, "driving force" stated at 60 bar, dT = 2 K

# Apparatus
CHANNEL_W = 200e-6
V_MIX = 4.5e-9                 # 4.5 uL in m^3
V_CRYST = 27.7e-9              # 27.7 uL in m^3
FLOW_RANGE_ULMIN = (2.0, 80.0)
RESIDENCE_RANGE_MIN = (0.4, 16.1)
RE_RANGE = (0.7, 68.9)
P_RANGE_BAR = (30.0, 80.9)
SUBCOOL_RANGE_K = (1.0, 4.0)
V_PROP_RANGE = (3.1e-6, 196.3e-6)


def params_at(P_bar):
    for row in TABLE2:
        if abs(row[1] - P_bar) < 1e-9:
            return dict(zip(TABLE2_KEYS, row))
    raise KeyError(f"no Table 2 row for P={P_bar} bar")


def dh_per_mol_hydrate_ch4(n_h=5.75, m_ch4=0.016043, m_w=0.01801528):
    """J per mol CH4 (hydrate molar mass CH4.nH2O x 436.5 kJ/kg)."""
    return DH_KJ_PER_KG * 1e3 * (m_ch4 + n_h * m_w)


def ch4_weight_fraction(n_h=5.75, m_ch4=0.016043, m_w=0.01801528):
    return m_ch4 / (m_ch4 + n_h * m_w)


def r_heat(h_prime, dT, n=N_EXP, rho_h=RHO_H, dh=DH_KJ_PER_KG * 1e3):
    """Eq 3: dx/dt = h'(Teq - Tb)^n / (rho_H dH)  [m/s]; dT = subcooling Teq - Tb."""
    return h_prime * dT**n / (rho_h * dh)


def r_cryst(k_prime, kC, Cm, omega=OMEGA_CH4, rho_h=RHO_H, M=M_CH4):
    """Eq 9: dx/dt = (k' kC/(k'+kC)) (M/(omega rho_H)) Cm  [m/s]."""
    return (k_prime * kC / (k_prime + kC)) * (M / (omega * rho_h)) * Cm


def r_total(h_prime, k_prime, kC, dT, Cm):
    """Eq 10 (= eq 2 with eqs 3, 9): series resistance of heat transfer and mixed MT-crystallization."""
    return 1.0 / (1.0 / r_heat(h_prime, dT) + 1.0 / r_cryst(k_prime, kC, Cm))


def implied_Cm(h_prime, k_prime, kC, dT, v_obs):
    """Cm required for eq 10 to return v_obs. Cm(P,T) itself is in the unread ESI."""
    rh = r_heat(h_prime, dT)
    if v_obs >= rh:
        raise ValueError("observed rate exceeds heat-transfer limit")
    rc = 1.0 / (1.0 / v_obs - 1.0 / rh)
    return rc / ((k_prime * kC / (k_prime + kC)) * (M_CH4 / (OMEGA_CH4 * RHO_H)))


def diffusivity_from_film(kC, delta=DELTA_S):
    """Eq 7 inverted: D = kC delta."""
    return kC * delta


def residence_time_min(flow_ul_min, volume_m3=V_MIX + V_CRYST):
    return volume_m3 / (flow_ul_min * 1e-9 / 60.0) / 60.0


def channel_reynolds(rho, mu, q_m3s, w=CHANNEL_W):
    """Re = rho u Dh / mu for a square channel (Dh = w)."""
    return rho * (q_m3s / w**2) * w / mu


def channel_length_equivalent(volume_m3=V_CRYST, w=CHANNEL_W):
    return volume_m3 / w**2


# ---- additions after reading the ESI (S5-S11, Figs S1-S4) ----
KAPPA_WATER, RHO_WATER, CP_WATER = 0.58, 1.00e3, 4.18e3   # ESI: constants used for Le

# ESI Fig S2: IR map, temperature distribution across the observation zone = 0.1033 K (zone size not stated)
IR_UNIFORMITY_K = 0.1033
# ESI Fig S4: at 59.8 bar, 1.0 K subcooling, 20 uL/min CH4, dP rose at ~4 min = onset of constriction
CLOG_ONSET_MIN = 4.0
CLOG_CONDITIONS = {"P_bar": 59.8, "subcooling_K": 1.0, "ch4_ul_min": 20.0, "dP_bar_before": 0.02, "dP_bar_after_5min": 0.09}


def cm_from_beta(h_prime, k_prime, dT, beta_B, n=N_EXP):
    """Invert ESI eq. S9: beta_B = k' Cm M dH / (omega h' dT^n)  ->  Cm [mol/m^3].
    Cm(P,T) is not tabulated in the paper; the Table 2 beta_B columns determine it."""
    return beta_B * OMEGA_CH4 * h_prime * dT**n / (k_prime * M_CH4 * DH_KJ_PER_KG * 1e3)


def cm_row(row):
    """Cm from the 4 K and the 1 K beta_B of a Table-2 row: they should agree (Cm independent of subcooling)."""
    d = row if isinstance(row, dict) else dict(zip(TABLE2_KEYS, row))
    return (cm_from_beta(d["h_prime"], d["k_prime"], 4.0, d["beta_B_4K"]),
            cm_from_beta(d["h_prime"], d["k_prime"], 1.0, d["beta_B_1K"]))


def cm_at(P_bar):
    """Mean Cm [mol/m^3] at a Table-2 pressure (average of the 4 K and 1 K inversions)."""
    a, b = cm_row(params_at(P_bar))
    return 0.5 * (a + b)


def hatta(k_prime, kC):
    """ESI S8: M_H = sqrt(k'/kC)."""
    return math.sqrt(k_prime / kC)


def lewis(D, kappa=KAPPA_WATER, rho=RHO_WATER, cp=CP_WATER):
    """ESI S10: Le = kappa / (rho D cp)."""
    return kappa / (rho * D * cp)


def annular_flow_area_fraction(r_bore, film):
    """Open-core fraction of the cross-section when a uniform wall film of thickness `film` forms [-]."""
    return ((r_bore - film) / r_bore) ** 2


def hp_dp_factor(r_bore, film):
    """Hagen-Poiseuille dP multiplier for a bore reduced from r to (r - film), at fixed Q and viscosity: (r/(r-film))^4.
    GEOMETRIC illustration only (uniform smooth film); ignores two-phase effects and the real constriction mechanism."""
    return (r_bore / (r_bore - film)) ** 4
