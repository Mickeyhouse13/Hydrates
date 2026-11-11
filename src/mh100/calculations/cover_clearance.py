"""Optical-cover clearance: dimensional tolerance stack between the capillary top and the cover underside (Rev A interface review).

Clearance c = S - (2 r - D) - lift - ... with
  S    stand-off of the cover underside above the rail top face (the cover seat / ledge height; NOT yet designed: the CAD pocket has no ledge),
  r    finished-OD radius of the seated capillary, D = groove depth (floor to rail top).
Nominal CAD (capillary_seating = floor, cover_gap = 0): S = 199.2 um, 2r = 363 um, D = 168.8 um  ->  c = 5.0 um nominal. This is the 'approximately 5 um' of the visual review.
The tolerance entries are ASSUMED (typical micro-machining / lapping / glass); they are inputs to be replaced by supplier values. Each entry is (minus, plus) in um: the amount by
which it can reduce / increase the clearance. Worst-case = linear sum; statistical = root-sum-square of half-ranges about the mid-range shift.
"""
from __future__ import annotations

import math

STACK = [
    # name, reduces clearance by (um), increases by (um), basis
    ("finished OD (diameter +/-10 um, coating variation included)", 10.0, 10.0, "CAD od_tol; Molex finished OD unconfirmed"),
    ("groove depth (floor to rail top)", 10.0, 10.0, "ASSUMED machining +/-10 um"),
    ("cover stand-off S (ledge / shim height)", 10.0, 10.0, "ASSUMED +/-10 um; the ledge does not exist yet"),
    ("rail floor flatness / particles lifting the capillary", 5.0, 0.0, "ASSUMED 5 um peak-valley; one-sided (lift-off only)"),
    ("rail top (cover seat) flatness", 2.5, 2.5, "ASSUMED 5 um peak-valley over the seat"),
    ("cover flatness and tilt over the 30 mm opening", 5.0, 5.0, "ASSUMED"),
    ("thermal displacement (rail, groove and 0.2 mm stand-off at -17 K)", 0.5, 0.5, "alpha_Cu 16.5e-6 x (4 mm + 0.17 mm + 0.2 mm) x 17 K = 1.2 um for the whole rail, 0.1 um differential across the stack"),
    ("cartridge / cover re-seating repeatability", 5.0, 5.0, "ASSUMED"),
]


def nominal_um(p, cover_gap_mm=None):
    s = (p.z_cover_bottom - p.z_rail_top) * 1e3 if cover_gap_mm is None else (p.r_max + cover_gap_mm - p.z_rail_top) * 1e3
    return s - (p.finished_od * 1e3 - p.groove_depth * 1e3), s


def stack(p, rail_bow_um=0.0, cover_gap_mm=None, entries=STACK):
    nom, s = nominal_um(p, cover_gap_mm)
    rows = list(entries)
    if rail_bow_um:
        rows = rows + [("rail bow under the TEC preload (end-reacted load path)", rail_bow_um, 0.0, "tec_mounting.rail_bow_um (beam theory)")]
    minus = sum(r[1] for r in rows)
    plus = sum(r[2] for r in rows)
    wc_min, wc_max = nom - minus, nom + plus
    mid = (plus - minus) / 2.0
    half = [(r[1] + r[2]) / 2.0 for r in rows]
    rss = math.sqrt(sum(h * h for h in half))
    return {"nominal_um": nom, "S_um": s, "worst_min_um": wc_min, "worst_max_um": wc_max, "stat_min_um": nom + mid - rss, "stat_max_um": nom + mid + rss, "rss_um": rss, "rows": rows,
            "interference_possible": wc_min < 0.0}


def nominal_for_minimum(min_clearance_um, p, rail_bow_um=0.0, statistical=False):
    """Nominal clearance that keeps the minimum (worst-case or statistical) at least min_clearance_um."""
    st = stack(p, rail_bow_um)
    if statistical:
        return min_clearance_um - (st["stat_min_um"] - st["nominal_um"])
    return min_clearance_um - (st["worst_min_um"] - st["nominal_um"])
