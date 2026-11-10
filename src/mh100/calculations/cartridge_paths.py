"""Quantitative T1 vs T2 comparison pieces: cold-node conduction of the T2 cartridge carriers, rail-end temperature rise, focus drift on cooling,
and the alignment tolerance chain.

T1 (Phase 4/5 as built): base -> PEEK spacers -> hot block -> TEC -> rail. The rail position depends on the TEC/interface thickness chain.
T2 (preferred): base -> ball-end PEEK adjusters (kinematic) -> PEEK end carriers -> rail; TEC is only a thermal path, spring-loaded cold plate.
All lengths in metres unless noted. ASSUMED values are flagged; nothing here is a measurement.
"""
from __future__ import annotations

import math

from . import isolation_supports as iso
from mh100.cad.parameters import Params

H_NAT_ENCLOSURE = 3.0          # W/m2K natural convection + radiation inside the purged enclosure at small dT (ASSUMED)
K_CU = 390.0


def carrier_paths(p: Params, dT=17.0, k_peek=iso.K_PEEK, k_air=iso.K_AIR):
    """Cold-node heat gain through the T2 carriers [W]: (a) conduction down the three adjuster screws to the base (the only solid path),
    (b) gas conduction across the carrier-to-base air gap, (c) gain into the exposed carrier surfaces (isothermal-cold upper bound: PEEK k is low,
    so a real block is warmer than the rail)."""
    bx, by = (v * 1e-3 for v in p.cart_block)
    adj_area = math.pi / 4 * (p.cart_adjuster_d * 1e-3) ** 2
    rows = []
    g_adj = 0.0
    for (x, y, kind, zc) in p.cart_adjusters:
        length = (p.z_rail_top - p.cart_adjuster_top_gap - zc) * 1e-3          # ball centre to the thread engagement near the carrier top
        g = k_peek * adj_area / length
        g_adj += g
        rows.append((kind, length * 1e3, g))
    gap = p.cart_block_clear * 1e-3
    g_gas = 2 * k_air * bx * by / gap
    h_blk = (p.z_rail_top - p.cart_block_bottom) * 1e-3
    a_exp = 2 * (bx * by + 2 * bx * h_blk + by * h_blk)                           # per block: top, two x-faces... (outer end + two sides + top), x2 blocks
    g_exp = H_NAT_ENCLOSURE * a_exp
    return {"adjusters_G": g_adj, "gas_gap_G": g_gas, "exposed_G": g_exp, "adjusters_W": g_adj * dT, "gas_gap_W": g_gas * dT, "exposed_W": g_exp * dT,
            "TOTAL_W": (g_adj + g_gas + g_exp) * dT, "adjuster_rows": rows}


def stainless_adjuster_penalty(p: Params, dT=17.0, k=iso.K_FASTENER["stainless"]):
    """Same adjusters in stainless steel: why PEEK screws are specified."""
    return carrier_paths(p, dT, k_peek=k)["adjusters_W"]


def rail_end_rise_k(q_end_w, g_per_area_w_m2k, rail_width=12e-3, rail_t=4e-3, half_length=25e-3, k=K_CU):
    """Temperature rise at the rail end for a concentrated end load, rail as a fin cooled over its length by the TEC (conductance per area
    g_per_area = K_module/A_module, i.e. the passive path only): theta_end = Q / (kA m tanh(m L))."""
    ka = k * rail_width * rail_t
    m = math.sqrt(g_per_area_w_m2k * rail_width / ka)
    return q_end_w / (ka * m * math.tanh(m * half_length))


def end_loads(p: Params, dT=17.0, include_carriers=True):
    """Concentrated heat load per rail end [W]: capillary silica + water conduction from the warm post (always) + half the carrier gain (T2)."""
    g_cap = iso.capillary_conductance(p.silica_od * 1e-3, p.capillary_id * 1e-3, 0.022)
    q = g_cap * dT
    if include_carriers:
        q += 0.5 * carrier_paths(p, dT)["TOTAL_W"]
    return q


def focus_drop_um(p: Params, topology, dT_rail=17.0, dT_hot_above_base=0.0):
    """Vertical drop of the capillary relative to the base after cooling [um] (positive = moves down). CTEs ASSUMED.
    T2: contraction of the PEEK adjuster screws (linear profile: warm ball end, cold thread end -> mean dT = dT_rail/2) + rail.
    T1: spacers/hot block at ~ambient with a liquid-cooled hot side (dT_hot_above_base) + TEC + rail."""
    rail = iso.CTE["copper"] * 4e-3 * dT_rail
    if topology == "T2":
        lengths = [(p.z_rail_top - p.cart_adjuster_top_gap - a[3]) * 1e-3 for a in p.cart_adjusters]
        screw = iso.CTE_PEEK * (sum(lengths) / len(lengths)) * (dT_rail / 2)
        return (screw + rail) * 1e6
    tec = iso.CTE["ceramic_tec"] * 3.5e-3 * (dT_rail / 2)
    spacers = iso.CTE_PEEK * 5e-3 * dT_hot_above_base          # the T1 spacers sit under the hot block
    plate = iso.CTE["aluminium"] * 6e-3 * dT_hot_above_base
    return (rail + tec + spacers + plate) * 1e6


# alignment tolerance chains (ASSUMED typical values; replace with measured/datasheet values)
T1_CHAIN_UM = {"TEC thickness tolerance (+/-0.1 mm typical, ASSUMED)": 100.0, "thermal interface thickness (+/-0.05 mm, ASSUMED)": 50.0, "plate/spacer machining (+/-0.05 mm)": 50.0}
T2_CHAIN_UM = {"ball/seat repeatability (ASSUMED)": 3.0, "adjuster thread backlash/lock (ASSUMED)": 10.0, "carrier machining (set out by the adjusters)": 0.0}


def chain_rss_um(chain):
    return math.sqrt(sum(v * v for v in chain.values()))
