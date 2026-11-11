"""High-pressure interface study: documented commercial options (with sources and what each rating does NOT cover) and credible hydrate-blockage / trapped-pressure / rupture
scenarios with order-of-magnitude numbers. Nothing here finalises a pressure-bearing part: the capillary finished OD, its pressure rating (Molex), the fitting-to-capillary
sealing and the facility pressure-system safety review are all still open.

All scenario inputs marked ASSUMED are bounding values chosen to show the size of the hazard, not measured values.
"""
from __future__ import annotations

import math

R_GAS = 8.314462618
PSI_BAR = 0.0689476

# item, option, documented rating [bar], source, role / limitation
OPTIONS = [
    ("capillary", "Molex TSU100375 (100 um ID, 363 um coated OD provisional)", None,
     "datasheet 987651-3471 (repo); 100 kpsi is a PROOF TEST of the bare tube, not an internal-pressure rating; no rating obtained", "weakest unquantified element; finished OD pending Molex"),
    ("union (polymer)", "IDEX MicroTight union P-772, 360 um OD, PEEK body, 0.15 mm through-hole, ~5 nL swept volume", 5000 * PSI_BAR,
     "https://www.idex-hs.com/store/product-detail/microtight_unions_assembly_360um ; https://biotechfluidics.com/products/connectors/microtight-connectors/", "documented 5000 psi: sealing on a 363 um coated OD (not 360 um) is NOT covered"),
    ("union (very high pressure)", "IDEX VHP MicroTight union UH-436 for 360 um OD (one-piece fitting)", 15000 * PSI_BAR,
     "https://www.biotechfluidics.com/?p=12375 ; https://www.idex-hs.com/store/product-detail/vhp_one_piece_fitting_pk_360", "documented 15,000 psi (reseller listing): rating applies with the specified tubing; same OD caveat"),
    ("fitting (fused silica, metal)", "VICI Valco 360 um fused-silica fitting set (stainless nut, electroformed nickel ferrule)", 10000 * PSI_BAR,
     "https://vici.com/cfit/360um_fittings.pdf (catalog: 'fused silica tubing 10,000 psi and above')", "components must not be mixed between tubing materials; ferrule swages onto the capillary (permanent); coated-OD fit unconfirmed"),
    ("fitting (VICI polymer)", "VICI Cheminert polymer fittings, finger-tight", 5000 * PSI_BAR, "https://vici.com/cfit/360um_fittings.pdf ; VICI catalog pages (chromtech.net.au flip catalog)", "polymer-only fittings are documented at 5000 psi"),
    ("pump", "Teledyne ISCO 65DM syringe pump (historical Chen et al. equipment)", 10000 * PSI_BAR,
     "https://aiche.org/product/65dm-precision-syringe-pump ; https://pdf.directindustry.com/pdf/teledyne-isco/65dm-syringe-pump/22360-398419.html", "pump range 10-10,000 psi EXCEEDS the 5000 psi union and the unrated capillary: a set-point pressure limit is mandatory"),
    ("back-pressure regulator", "Equilibar ZF1SNN8 (historical)", 200.0, "repo: published 200 bar (docs/equipment); not re-verified in this review", "sets the upper regulation range; not a relief device"),
]

WEAKEST_DOCUMENTED_BAR = min(o[2] for o in OPTIONS if o[2] is not None and o[0] not in ("pump",))


def liquid_overpressure_rate_bar_s(q_ul_min, v_ml, beta_per_pa=4.6e-10):
    """Blocked outlet, constant-rate liquid pump: dP/dt = Q / (beta V)  (water compressibility 4.6e-10 /Pa at 20 degC; lines assumed rigid: upper bound)."""
    return (q_ul_min * 1e-9 / 60.0) / (beta_per_pa * v_ml * 1e-6) / 1e5


def time_to_pressure_s(p_from_bar, p_to_bar, q_ul_min, v_ml):
    return (p_to_bar - p_from_bar) / liquid_overpressure_rate_bar_s(q_ul_min, v_ml)


def gas_overpressure_rate_bar_s(p_bar, q_actual_ul_min, v_ml):
    """Blocked outlet, constant-rate GAS delivery into a gas-filled volume (isothermal): dP/dt = P Q / V."""
    return p_bar * (q_actual_ul_min * 1e-9 / 60.0) / (v_ml * 1e-6)


def hydrate_methane_mol(plug_length_mm, bore_um=100.0, hydration_number=5.75, rho_hydrate=913.0):
    """Methane released by dissociating a full-bore hydrate plug (structure I, hydration number 5.75, 913 kg/m3): n = rho V / M_hydrate."""
    v = math.pi * (bore_um * 0.5e-6) ** 2 * plug_length_mm * 1e-3
    m_h = 16.043e-3 + hydration_number * 18.015e-3
    return rho_hydrate * v / m_h


def trapped_dissociation_bar(plug_length_mm, v_trap_ul, t_k=290.0, bore_um=100.0):
    """UPPER BOUND pressure rise when a plug dissociates in a rigid, liquid-full trap of volume v_trap (all methane as ideal gas, none dissolved, no creep)."""
    n = hydrate_methane_mol(plug_length_mm, bore_um)
    return n * R_GAS * t_k / (v_trap_ul * 1e-9) / 1e5


def stored_gas_energy_j(p_bar, v_ml):
    """Isothermal expansion energy of a gas volume released to atmosphere: E = P V ln(P/P0)."""
    return p_bar * 1e5 * v_ml * 1e-6 * math.log(p_bar * 1e5 / 101325.0)


def enclosure_overpressure_bar(p_bar, v_gas_ml, v_enclosure_ml, z=0.85):
    """Gas released into a sealed enclosure: P_final = P0 + P_gas V_gas/(Z) / V_enc (isothermal, ideal-gas approximation with a compressibility correction Z of the stored gas)."""
    return (p_bar * v_gas_ml / z) / v_enclosure_ml - 0.0


def enclosure_volume_ml(p):
    """Free volume of the sealed enclosure (shell inside x clear height; internal parts NOT subtracted: upper bound)."""
    ox = (p.base[0] - 2 * p.enclosure_inset) - 2 * p.enclosure_wall
    oy = (p.base[1] - 2 * p.enclosure_inset) - 2 * p.enclosure_wall
    h = p.z_lid_bottom - p.z_base_top
    return ox * oy * h / 1e3
