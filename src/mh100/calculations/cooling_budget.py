"""Cooling-load budget by MECHANISM: conduction, convection, radiation, purge enthalpy, process heat.

Combines the enclosure model (gas-gap conduction, natural/forced convection, humidity) with the support-isolation paths.
Classification:
  conduction  = gas-gap conduction (frame top->lid, cover->window) + PEEK spacers + fasteners + gas gap under the stack + wiring
  convection  = natural + purge-driven convection from frame edges and the insulated stack outer surface to the enclosure gas
  radiation   = radiative exchange across the thin gaps and under the stack
  purge       = enthalpy carried by the dry-N2 purge (sensible)
  process     = hydrate formation heat (upper bound) + sensible heat of the fluid feeds
Inputs are ASSUMED where flagged in enclosure_thermal / isolation_supports. Results are sensitivities, not predictions.
"""
from __future__ import annotations

from . import enclosure_thermal as et
from . import isolation_supports as iso
from mh100.cad.parameters import Params

SIGMA = et.SIGMA


def _rad_g(area, eps_eff, t_mean):
    return eps_eff * 4 * SIGMA * t_mean**3 * area


def breakdown(T_cold, purge_slpm, p: Params, a: et.EnclosureAssumptions = et.EnclosureAssumptions(), s: iso.Supports | None = None,
              hydrate_w=3.89e-3, sensible_w=0.365e-3, t_struct=None, eps_frame=0.1, eps_lid=0.9):
    """Return load [W] by mechanism plus detail. t_struct = temperature of the structural frame (default ambient)."""
    ar = et.areas_from(p)
    T_amb = a.t_amb
    t_struct = T_amb if t_struct is None else t_struct
    base = et.cold_load(T_cold, purge_slpm, p, a)
    # radiation in parallel with the gas-gap conduction paths (frame top -> lid, cover -> window): separate it out
    eps_eff = 1.0 / (1 / eps_frame + 1 / eps_lid - 1)
    t_mean = 0.5 * (T_amb + T_cold)
    g_rad_top = a.frame_cold_fraction * _rad_g(ar.frame_top, eps_eff, t_mean)
    g_rad_cov = _rad_g(ar.cover_open, 0.8, t_mean)          # glass-to-glass, emissivity ~0.9 each (ASSUMED)
    q_rad_gaps = (g_rad_top + g_rad_cov) * (T_amb - T_cold)
    # supports and other conduction paths from the structure (default ambient) to the cooled assembly
    s = s or iso.Supports(wires=0.0)
    dT_s = t_struct - T_cold
    sp = iso.paths(s, dT_s)
    q_support_cond = sp["PEEK spacers"]["Q_W"] + sp["fasteners"]["Q_W"] + sp["gas gap over footprint"]["Q_W"] + sp["wiring (assumed)"]["Q_W"]
    q_support_rad = sp["radiation across gap"]["Q_W"]
    q_gap_cond = base["Q_frame_top_W"] + base["Q_cover_W"]
    q_conv = base["Q_frame_sides_W"] + base["Q_insulated_stack_W"]
    out = {
        "conduction_gas_gaps_W": q_gap_cond,                 # frame top -> lid, cover -> window (plus their series polymer/outside films)
        "conduction_supports_W": q_support_cond,            # spacers + fasteners + gas gap under the stack + wiring
        "convection_W": q_conv,
        "radiation_W": q_rad_gaps + q_support_rad,
        "purge_enthalpy_W": base["Q_purge_into_node_W"],
        "process_W": hydrate_w + sensible_w,
    }
    out["conduction_W"] = out["conduction_gas_gaps_W"] + out["conduction_supports_W"]
    out["TOTAL_W"] = out["conduction_W"] + out["convection_W"] + out["radiation_W"] + out["purge_enthalpy_W"] + out["process_W"]
    out["T_cold_C"] = T_cold - 273.15
    out["purge_slpm"] = purge_slpm
    out["detail"] = {"spacers_W": sp["PEEK spacers"]["Q_W"], "fasteners_W": sp["fasteners"]["Q_W"], "gas_under_stack_W": sp["gas gap over footprint"]["Q_W"],
                     "wiring_W": sp["wiring (assumed)"]["Q_W"], "frame_top_gap_W": base["Q_frame_top_W"], "cover_window_W": base["Q_cover_W"],
                     "frame_edges_W": base["Q_frame_sides_W"], "insulated_stack_W": base["Q_insulated_stack_W"],
                     "rad_frame_top_W": g_rad_top * (T_amb - T_cold), "rad_cover_W": g_rad_cov * (T_amb - T_cold), "rad_under_stack_W": q_support_rad}
    return out
