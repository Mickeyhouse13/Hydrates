"""Rev B heating-mode feasibility screen — design calculation only.

This does NOT specify a heater, controller, wiring, power supply or safety interlock.
Values come entirely from caller-provided boundary assumptions; no operating
approval, heating-control algorithm or glass-pressure rating is implied.
"""
from __future__ import annotations

from dataclasses import dataclass
from math import isfinite


@dataclass(frozen=True)
class HeatingAssumptions:
    initial_c: float
    target_c: float
    ambient_c: float
    cold_mass_g: float
    heat_capacity_j_gk: float
    exposed_area_m2: float
    ambient_h_w_m2k: float
    conduction_ua_w_k: float
    requested_ramp_s: float


def heating_screen(a: HeatingAssumptions) -> dict:
    """Return required average heating power under a lumped, constant-property model.

    Energy/mass: E=m cp (Ttarget-Tinitial).
    Conservative heat losses for upward ramps use the greater of zero and the
    target-to-ambient temperature difference. Additional support losses UA
    are treated in parallel with convection. This is a screening bound only.
    """
    vals = tuple(vars(a).values())
    if any(not isfinite(float(v)) for v in vals):
        raise ValueError("All heating assumptions must be finite")
    if a.target_c <= a.initial_c:
        raise ValueError("Heating target must exceed initial temperature")
    if (a.cold_mass_g <= 0 or a.heat_capacity_j_gk <= 0
        or a.exposed_area_m2 < 0 or a.ambient_h_w_m2k < 0
        or a.conduction_ua_w_k < 0 or a.requested_ramp_s <= 0):
        raise ValueError("Invalid nonpositive mass, capacity or ramp, or negative losses")
    delta_t = a.target_c - a.initial_c
    energy = a.cold_mass_g * a.heat_capacity_j_gk * delta_t
    heat_loss = max(a.target_c - a.ambient_c, 0.0) * (
        a.exposed_area_m2 * a.ambient_h_w_m2k + a.conduction_ua_w_k
    )
    ramp_power = energy / a.requested_ramp_s
    return {
        "energy_j": energy,
        "average_ramp_power_w": ramp_power,
        "upper_loss_at_target_w": heat_loss,
        "minimum_nominal_heater_w": ramp_power + heat_loss,
        "status": "MODEL_ONLY / ASSUMED / NOT HARDWARE-QUALIFIED",
        "limitations": [
            "Lumped uniform body; no spatial gradients, thermal contact or sensor lag",
            "No heater or electrical control component selected",
            "No glass stress, condensation, overshoot or fault interlock qualification",
            "No authority to operate methane or a pressure boundary",
        ],
    }
