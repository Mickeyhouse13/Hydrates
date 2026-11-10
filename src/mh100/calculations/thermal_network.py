"""Phase 4 thermal model: stage temperature vs FLUID temperature, contact strategy, cooling-load budget, time constants.

Steady 1-D (per unit length) resistance network from the cold rail to the fluid, plus ambient heat gain and hydrate heat.
EVERY conductivity, h, contact angle and gap below is an ASSUMED range (flagged), not a measured or cited value; results are
sensitivity studies, not predictions. The model deliberately excludes TEC performance (module not selected).

Network per unit length [K*m/W]:   T_rail --R'_contact--> capillary outer wall --R'_wall--> fluid
  R'_wall    = [ln(r_si/r_i)/(2 pi k_si) + ln(r_f/r_si)/(2 pi k_af)] / phi     (phi = fraction of circumference in the heat path)
  R'_contact = gap / (k_fill * r_f * theta)                                     (gas film or filler over the contact arc theta)
Heat gains per length: q'_amb = h_amb * pi * r_f * (T_amb - T_fluid)  (exposed upper half), q'_hyd = P_hydrate / L_cooled.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

# ---- ASSUMED material/boundary values (unsourced; ranges used in sensitivity) ----
K_N2 = 0.024            # W/m.K, dry N2/air near 270 K (textbook value, unsourced)
K_PASTE_RANGE = (1.0, 3.0)   # W/m.K thermal paste/pad: ASSUMED range
K_INS_RANGE = (0.03, 0.25)   # W/m.K insulation: foam ... PEEK-like; material NOT selected
H_AMB_RANGE = (5.0, 30.0)    # W/m2.K enclosure gas, natural convection ... purge flow: ASSUMED
CU_K, AL_K = 390.0, 200.0
CU_RHO, CU_CP, AL_RHO, AL_CP = 8960.0, 385.0, 2700.0, 900.0


@dataclass(frozen=True)
class Assumptions:
    h_amb: float = 10.0
    t_amb: float = 295.15
    k_si: float = 1.4
    k_af: float = 0.15
    contact_arc_deg: float = 60.0       # groove contact angle on the lower half (partial contact; ASSUMED)
    gap: float = 50e-6                  # film thickness across the contact arc ~ groove clearance (ASSUMED)
    k_fill: float = K_N2                # dry: N2 film; paste/pad: use K_PASTE_RANGE
    wall_phi: float = 1.0 / 6.0         # fraction of circumference carrying heat (= arc/360 deg by default, set in properties)

    @property
    def phi(self):
        return self.contact_arc_deg / 360.0


def r_wall(r_i, r_si, r_f, k_si, k_af, phi):
    return (math.log(r_si / r_i) / (2 * math.pi * k_si) + math.log(r_f / r_si) / (2 * math.pi * k_af)) / phi


def r_contact(r_f, arc_deg, gap, k_fill):
    return gap / (k_fill * r_f * math.radians(arc_deg))


def fluid_rail_offset(geo: dict, a: Assumptions, t_fluid: float, hydrate_power_w=0.0, l_cooled=0.05):
    """geo: r_i, r_si, r_f (m). Returns fluid-minus-rail temperature offsets [K] (positive = fluid warmer than rail)."""
    rw = r_wall(geo["r_i"], geo["r_si"], geo["r_f"], a.k_si, a.k_af, a.phi)
    rc = r_contact(geo["r_f"], a.contact_arc_deg, a.gap, a.k_fill)
    q_amb = a.h_amb * math.pi * geo["r_f"] * (a.t_amb - t_fluid)           # W/m
    q_hyd = hydrate_power_w / l_cooled
    return {"R_wall": rw, "R_contact": rc, "R_total": rw + rc, "q_amb_W_m": q_amb, "q_hyd_W_m": q_hyd,
            "dT_ambient_K": q_amb * (rw + rc), "dT_hydrate_K": q_hyd * (rw + rc),
            "dT_total_K": (q_amb + q_hyd) * (rw + rc), "contact_fraction_of_resistance": rc / (rw + rc)}


def thermal_length(mdot_cp_w_per_k, r_total):
    """Fluid cools to the wall temperature with e-folding length L_th = mdot*cp*R'  [m]."""
    return mdot_cp_w_per_k * r_total


def rail_axial_gradient(q_w_per_m, length, k=CU_K, area=12e-3 * 4e-3):
    """Upper-bound axial conduction gradient if the rail were heated at one end only: dT = q L^2/(8 k A) for uniform loading."""
    return q_w_per_m * length**2 / (8 * k * area)


def cooling_load(exposed_cold_area_m2, h_amb, d_t, ins_area_m2, ins_thickness_m, k_ins, hydrate_w=0.0, sensible_w=0.0):
    """Cooling load on the cold side [W] by contributor. d_t = T_amb - T_cold."""
    conv = exposed_cold_area_m2 * h_amb * d_t
    ins = k_ins * ins_area_m2 * d_t / ins_thickness_m
    return {"convection_exposed_metal_W": conv, "insulation_leak_W": ins, "hydrate_W": hydrate_w, "sensible_W": sensible_w,
            "total_W": conv + ins + hydrate_w + sensible_w}


def lumped_cooldown_time(c_j_per_k, d_t, q_net_w):
    """Time to pull a lumped cold mass down by d_t with a constant net cooling power."""
    if q_net_w <= 0:
        raise ValueError("net cooling power must be > 0")
    return c_j_per_k * d_t / q_net_w


def lumped_mass_heat_capacity(volume_m3, rho, cp):
    return volume_m3 * rho * cp
