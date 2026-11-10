"""Moisture balance for the purged enclosure: derives the leakage and purge requirements from a target dew point instead of assuming a gap limit.

Model: well-mixed enclosure, dry purge of concentration c_p in, leakage paths k to the room (concentration c_o). Each path is a 1-D
advection-diffusion channel of area A_k and length L_k with outward volumetric flow q_k (set by the overpressure) and diffusion G_k = D A_k / L_k.
Steady species balance gives the enclosure concentration c_i:

    c_i = ( Q c_p + c_o * sum_k  G_k Pe_k/(e^Pe_k - 1) ) / ( sum_k G_k Pe_k/(1 - e^-Pe_k) ),   Pe_k = q_k / G_k   (Pe -> 0: diffusion only)

For a slit of gap h driven by overpressure dp: u = h^2 dp/(12 mu L), so Pe = h^2 dp/(12 mu D)  (independent of the path length and perimeter).
The earlier "35 um" figure is the DIFFUSION-ONLY bound (Pe = 0 for the lid gap: the purge leaves through a separate vent); it is NOT a physical requirement.
ASSUMED inputs: D, ambient state, purge-gas moisture, vent conductance, the maximum overpressure the lid gasket tolerates. Moisture desorbing from materials,
permeation through the foam/polymer and transients are NOT included (see purge_down_time_s for the dilution time constant only).
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import CoolProp.CoolProp as CP

P_ATM = 101325.0
D_H2O = 2.5e-5            # m2/s water vapour in air/N2 (textbook order, ASSUMED)
MU_N2 = 1.75e-5
RHO_GAS = 1.145           # kg/m3 N2 near 22 C
M_W, M_G = 18.015, 28.013


def vapour_conc_kg_m3(t_k=295.15, rh=0.5):
    w = CP.HAPropsSI("W", "T", t_k, "P", P_ATM, "R", rh)
    return w * RHO_GAS


def conc_from_ppmv(ppmv):
    """Water-vapour mass concentration of a gas containing `ppmv` mole fraction (1e-6) of H2O."""
    return ppmv * 1e-6 * M_W / M_G * RHO_GAS


def dew_point_c(c_kg_m3, t_k=295.15):
    """Dew/frost point [C] of a gas with water mass concentration c (humidity ratio ~ c / rho_gas)."""
    if c_kg_m3 <= 0:
        return float("-inf")
    return CP.HAPropsSI("D", "T", t_k, "P", P_ATM, "W", c_kg_m3 / RHO_GAS) - 273.15


def conc_at_dew_point(td_c, t_k=295.15):
    return CP.HAPropsSI("W", "T", t_k, "P", P_ATM, "D", td_c + 273.15) * RHO_GAS


@dataclass(frozen=True)
class Path:
    name: str
    area_m2: float
    length_m: float
    q_out_m3_s: float = 0.0

    @property
    def g(self):
        return D_H2O * self.area_m2 / self.length_m

    @property
    def pe(self):
        return self.q_out_m3_s / self.g


def slit_conductance(h_m, width_m, length_m):
    """Viscous conductance C = q/dp [m3/s/Pa] of a slit."""
    return h_m**3 * width_m / (12 * MU_N2 * length_m)


def pe_gap(h_m, dp_pa):
    """Peclet number of an outward-flowing slit: h^2 dp / (12 mu D)."""
    return h_m**2 * dp_pa / (12 * MU_N2 * D_H2O)


def dp_for_pe(h_m, pe):
    return pe * 12 * MU_N2 * D_H2O / h_m**2


def enclosure_concentration(paths, q_purge_m3_s, c_p, c_o):
    num = q_purge_m3_s * c_p
    den = max(q_purge_m3_s - sum(k.q_out_m3_s for k in paths), 0.0)       # purge not leaving through a modelled leak path exits via a vent and carries c_i out
    for k in paths:
        g, pe = k.g, k.pe
        if pe < 1e-12:
            num += c_o * g
            den += g
        elif pe > 600.0:                                   # exp overflow guard: ingress term -> 0, outflow term -> q
            den += g * pe
        else:
            num += c_o * g * pe / math.expm1(pe)
            den += g * pe / (-math.expm1(-pe))
    return num / den


def lid_state(h_m, purge_slpm, perimeter_m, path_m=2e-3, vent_conductance_m3_s_pa=0.0, other_open_area_m2=0.0, t_amb_k=295.15, rh_amb=0.5,
              purge_ppmv=5.0, dp_max_pa=200.0, extra_paths=()):
    """Enclosure state for a uniform lid gap h (+ optional dedicated vent conductance and other open area, e.g. unplugged notches).
    Overpressure follows from the purge flow and the total outflow conductance (capped at dp_max_pa: the excess leaves by lifting the lid, flagged)."""
    q = purge_slpm * 1e-3 / 60.0 * (t_amb_k / 273.15)                    # actual m3/s
    c_o, c_p = vapour_conc_kg_m3(t_amb_k, rh_amb), conc_from_ppmv(purge_ppmv)
    c_gap = slit_conductance(h_m, perimeter_m, path_m) if h_m > 0 else 0.0
    # other open area (e.g. unplugged notches): laminar duct, square-ish section, d_h ~ sqrt(A): C = A d_h^2 / (32 mu L)  (approximate, ASSUMED)
    c_other = other_open_area_m2 * other_open_area_m2 / (32 * MU_N2 * path_m) if other_open_area_m2 > 0 else 0.0
    c_tot = c_gap + vent_conductance_m3_s_pa + c_other
    dp = q / c_tot if c_tot > 0 else float("inf")
    flag = dp > dp_max_pa
    dp_eff = min(dp, dp_max_pa)
    paths = []
    if h_m > 0:
        paths.append(Path("lid gap", h_m * perimeter_m, path_m, c_gap * dp_eff))
    if other_open_area_m2 > 0:
        paths.append(Path("other open area", other_open_area_m2, path_m, c_other * dp_eff))
    paths += list(extra_paths)
    q_out_paths = sum(k.q_out_m3_s for k in paths)
    c_i = enclosure_concentration(paths, q, c_p, c_o) if paths else c_p
    return {"dp_Pa": dp, "dp_capped": flag, "Pe_lid": pe_gap(h_m, dp_eff) if h_m > 0 else float("nan"), "c_enclosure": c_i, "dew_point_C": dew_point_c(c_i, t_amb_k),
            "q_through_leaks_m3_s": q_out_paths, "q_purge_m3_s": q}


def annulus_conductance(od_m, clearance_m, length_m):
    """Viscous conductance [m3/s/Pa] of a concentric annulus (capillary through a plug bore with radial clearance c): C = pi d c^3 / (12 mu L)."""
    return math.pi * od_m * clearance_m**3 / (12 * MU_N2 * length_m)


def annulus_path(name, od_m, clearance_m, length_m):
    bore = od_m + 2 * clearance_m
    area = math.pi / 4 * (bore**2 - od_m**2)
    return {"name": name, "area_m2": area, "length_m": length_m, "conductance": annulus_conductance(od_m, clearance_m, length_m)}


def slit_path(name, h_m, width_m, length_m):
    return {"name": name, "area_m2": h_m * width_m, "length_m": length_m, "conductance": slit_conductance(h_m, width_m, length_m)}


def layout_state(paths, purge_slpm, vent_conductance=0.0, t_amb_k=295.15, rh_amb=0.5, purge_ppmv=5.0, dp_max_pa=50.0):
    """Enclosure state for an explicit set of leak paths (dicts: name, area_m2, length_m, conductance) plus a dedicated vent (linear restrictor conductance).
    dp = Q/(sum C + C_vent), capped at dp_max (the gasket cannot hold more: the excess leaves as extra venting, flagged). Returns dew point, dp, per-path Pe."""
    q = purge_slpm * 1e-3 / 60.0 * (t_amb_k / 273.15)
    c_o, c_p = vapour_conc_kg_m3(t_amb_k, rh_amb), conc_from_ppmv(purge_ppmv)
    c_tot = sum(p["conductance"] for p in paths) + vent_conductance
    dp = q / c_tot if c_tot > 0 else float("inf")
    dp_eff = min(dp, dp_max_pa)
    objs = [Path(p["name"], p["area_m2"], p["length_m"], p["conductance"] * dp_eff) for p in paths]
    c_i = enclosure_concentration(objs, q, c_p, c_o)
    pes = {k.name: k.pe for k in objs}
    return {"dp_Pa": dp, "dp_capped": dp > dp_max_pa, "dew_point_C": dew_point_c(c_i, t_amb_k), "Pe": pes, "Pe_min": min(pes.values()) if pes else float("nan"),
            "vent_flow_fraction": (vent_conductance * dp_eff) / q if q > 0 else 0.0}


def vent_conductance_for_dp(purge_slpm, dp_pa, leak_conductance=0.0, t_amb_k=295.15):
    """Linear vent conductance that gives overpressure dp at the purge flow, given the leak conductance already present."""
    q = purge_slpm * 1e-3 / 60.0 * (t_amb_k / 273.15)
    return max(q / dp_pa - leak_conductance, 0.0)


def diffusion_only_dew_point_c(h_m, purge_slpm, perimeter_m, path_m=2e-3, t_amb_k=295.15, rh_amb=0.5, purge_ppmv=5.0):
    """Bounding case: the lid gap carries NO outflow (purge leaves through a separate vent); moisture enters by diffusion and is removed by the purge."""
    q = purge_slpm * 1e-3 / 60.0 * (t_amb_k / 273.15)
    c_o, c_p = vapour_conc_kg_m3(t_amb_k, rh_amb), conc_from_ppmv(purge_ppmv)
    g = D_H2O * h_m * perimeter_m / path_m
    c_i = (q * c_p + c_o * g) / (q + g)
    return dew_point_c(c_i, t_amb_k)


def max_gap_um(td_target_c, purge_slpm, perimeter_m, mode="overpressure", **kw):
    """Largest uniform gap giving dew point <= target. mode 'overpressure' (outflow through the gap, via lid_state) or 'diffusion_only' (bound)."""
    t_amb_k, rh = kw.get("t_amb_k", 295.15), kw.get("rh_amb", 0.5)
    ppmv, path = kw.get("purge_ppmv", 5.0), kw.get("path_m", 2e-3)

    def td(h):
        if mode == "diffusion_only":
            return diffusion_only_dew_point_c(h, purge_slpm, perimeter_m, path, t_amb_k, rh, ppmv)
        return lid_state(h, purge_slpm, perimeter_m, **kw)["dew_point_C"]

    lo, hi = 1e-7, 5e-3
    if td(lo) > td_target_c:
        return None                                       # even a closed lid cannot meet it (purge gas moisture)
    if td(hi) <= td_target_c:
        return hi * 1e6
    for _ in range(80):
        mid = math.sqrt(lo * hi)
        if td(mid) <= td_target_c:
            lo = mid
        else:
            hi = mid
    return lo * 1e6


def purge_down_time_s(volume_m3, purge_slpm, c_start, c_target, t_amb_k=295.15):
    """Time for the well-mixed enclosure to dilute from c_start to c_target by purge alone (exponential, tau = V/Q); wall desorption NOT included."""
    q = purge_slpm * 1e-3 / 60.0 * (t_amb_k / 273.15)
    tau = volume_m3 / q
    if c_target >= c_start:
        return 0.0
    return tau * math.log(c_start / c_target)
