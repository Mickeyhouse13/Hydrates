"""Start-up, dead volume and gas-side capacitance.

Liquid-side: volumes upstream of the cooled zone are swept at the total flow; concentration settles after ~3 volumes
(plug flow with some dispersion): t_settle = 3 V_dead / Q.
Gas-side capacitance: a gas volume V_g at pressure P fed by a positive-displacement pump at actual volumetric rate Q_g (at P)
changes pressure at  dP/dt = P Q_g / V_g  (isothermal ideal gas, Z constant), i.e. a time constant  tau_c = V_g / Q_g  for
pressure or composition to respond to a setpoint change. In constant-flow mode this is the time for a pressure step
    t = (V_g / Q_g) ln(P_2 / P_1).
Pressure stability: a temperature drift dT of the gas volume changes P by P dT / T at constant volume.
"""
from __future__ import annotations

import math


def settle_time_s(v_dead_m3: float, q_m3_s: float, volumes: float = 3.0) -> float:
    return volumes * v_dead_m3 / q_m3_s


def gas_time_constant_s(v_gas_m3: float, q_gas_actual_m3_s: float) -> float:
    return v_gas_m3 / q_gas_actual_m3_s


def pressure_step_time_s(v_gas_m3: float, q_gas_actual_m3_s: float, p1_pa: float, p2_pa: float) -> float:
    return v_gas_m3 / q_gas_actual_m3_s * math.log(p2_pa / p1_pa)


def dp_dt_pa_s(p_pa: float, q_gas_actual_m3_s: float, v_gas_m3: float) -> float:
    return p_pa * q_gas_actual_m3_s / v_gas_m3


def tube_volume_m3(id_m: float, length_m: float) -> float:
    return math.pi / 4.0 * id_m**2 * length_m


def thermal_pressure_drift_pa(p_pa: float, dT_k: float, t_k: float) -> float:
    return p_pa * dT_k / t_k
