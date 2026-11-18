"""Hot-side heat path (copper strap + external sink), TEC power leads and PT100 cables, and the enclosure wall penetrations they need.

Concept envelopes only: the TEC module, the sink, the wiring and the penetration seals are NOT designed. Topology (see cooling_budget):
rail (cold) -> TEC -> heat block (hot) -> strap -> external sink; the TEC leads attach to the HOT side; PT100 cables leave from the cold rail pockets
(manganin leads recommended: low conduction).
"""
from __future__ import annotations

from .common import Part, box, cyl_y, cyl_z


def _zmid(p):
    return 0.5 * (p.z_heat_bottom + p.z_tec_bottom)


def _geom(p):
    hx, hy, hz = p.heat_block
    ex, ey = p.base[0] - 2 * p.enclosure_inset, p.base[1] - 2 * p.enclosure_inset
    return hx, hy, ex, ey


def shell_cuts(p):
    """Solids to subtract from the enclosure shell: strap notch (T1) or coolant holes (T2), TEC lead hole
    (PW-01), PT100 cable holes (IN-03), dry-N2 purge holes (EN-01/EN-02), humidity-probe hole (IN-04).

    AUDIT FIX 2026-11-17 (docs/dry_feedthrough_sealing.md, SEALS dict): the earlier version of this
    function only cut TH-01/TH-02 correctly; PW-01 was a rectangular slot (the selected MISUMI gland
    needs a round hole), IN-03 was sized from tube clearance (2.6 mm) instead of the selected gland's 6 mm
    mounting hole, and EN-01/EN-02/IN-04 had NO cut at all even though enclosure.py/sensors.py already
    draw their tubing/probe parts at known, fixed positions -- those three parts sat flush against the
    OUTSIDE of an uncut wall. All five are corrected here against the real selected catalogue parts (see
    parameters.py's pw01_mount_hole_d / pt100_mount_hole_d / purge_mount_hole_d / humidity_probe_mount_hole_d).
    IN-03b (TC-720 control thermistor lead) is NOT included: its own envelope is still not drawn anywhere
    in the CAD (tec_integration_decision.md Sec.6), so there is no real position to cut a hole at without
    inventing geometry -- left unfixed on purpose, not overlooked.
    """
    hx, hy, ex, ey = _geom(p)
    w, c = p.enclosure_wall, p.penetration_clearance
    # V0.2 fix, 2026-11-17: cut to wr (enclosure_rim_wall, the shell's local thicker wall near the top rim
    # -- see enclosure.py build()), not the plain w, wherever a cut's Z-extent can reach into the rim band.
    # Using wr everywhere below is always safe outside the rim band too (wr >= w, so it just cuts slightly
    # further into what is already open cavity there -- a no-op). Without this, several of these holes left
    # an un-penetrated sliver of the rim boss's extra thickness (found as a genuine sub-mm-thin wall).
    wr = p.enclosure_rim_wall
    zm = _zmid(p)
    if p.thermal_topology == "T2":
        # TH-01/TH-02: cut for the SELECTED real part's mounting hole (SMC KQ2E04-00 bulkhead union,
        # M12x1 -> 13 mm), not just clearance around the 4 mm tube passing through it -- the fitting
        # body is what actually has to fit in the wall. See parameters.py's coolant_feedthrough_mount_hole_d.
        cuts = [cyl_y(ey / 2 - wr - 1, ey / 2 + 1, x, zm, p.coolant_feedthrough_mount_hole_d) for x in p.coolant_x]     # coolant supply/return holes
    else:
        cuts = [box(p.strap_x - p.strap_w / 2 - c, p.strap_x + p.strap_w / 2 + c, ey / 2 - wr - 1, ey / 2 + 1, zm - p.strap_t / 2 - c, zm + p.strap_t / 2 + c)]
    # PW-01: ONE round bundled-gland hole (MISUMI CRMPT-M6-2540, 6 mm) centred on the two TEC lead
    # positions, not a rectangular clearance slot spanning both -- both leads are bundled through the
    # same gland at the wall (the leads still separate again inside, at their own tec_lead_x positions).
    xs = p.tec_lead_x
    x_bundle = 0.5 * (xs[0] + xs[1])
    cuts.append(cyl_y(ey / 2 - wr - 1, ey / 2 + 1, x_bundle, zm, p.pw01_mount_hole_d))
    zs = 0.5 * (p.z_rail_top + p.z_rail_bottom)
    for x in (-p.cooled_length / 2 + 3.0, 0.0, p.cooled_length / 2 - 3.0):     # IN-03, x3 (inlet/mid/outlet)
        cuts.append(cyl_y(-ey / 2 - 1, -ey / 2 + wr + 1, x, zs - p.pt100_v0_exit_drop_mm, p.pt100_mount_hole_d))
    # EN-01/EN-02 (dry-N2 purge supply/exhaust) and IN-04 (humidity/dew-point probe): same x and z as the
    # tubing/probe Parts already drawn in enclosure.py (purge_inlet/purge_outlet) and sensors.py
    # (humidity_dewpoint_probe) -- these positions are real and fixed, just never had a matching shell cut.
    zp = 0.5 * (p.z_base_top + p.z_lid_bottom)
    cuts.append(cyl_y(-ey / 2 - 1, -ey / 2 + wr + 1, -40.0, zp, p.purge_mount_hole_d))              # EN-01, -Y wall, x=-40
    cuts.append(cyl_y(ey / 2 - wr - 1, ey / 2 + 1, 40.0, zp, p.purge_mount_hole_d))                  # EN-02, +Y wall, x=+40
    cuts.append(cyl_y(ey / 2 - wr - 1, ey / 2 + 1, -40.0, zp, p.humidity_probe_mount_hole_d))        # IN-04, +Y wall, x=-40
    return cuts


def insulation_channels(p):
    """Solids to subtract from the lateral insulation: strap channel, TEC lead holes."""
    hx, hy, ex, ey = _geom(p)
    ix, iy = p.insulation_outer
    c = p.penetration_clearance
    zm = _zmid(p)
    if p.thermal_topology == "T2":
        cuts = [cyl_y(hy / 2 - 0.1, iy / 2 + 1, x, zm, p.coolant_line_d + 2 * c) for x in p.coolant_x]
    else:
        cuts = [box(p.strap_x - p.strap_w / 2 - c, p.strap_x + p.strap_w / 2 + c, hy / 2 - 0.1, iy / 2 + 1, zm - p.strap_t / 2 - c, zm + p.strap_t / 2 + c)]
    for x in p.tec_lead_x:
        cuts.append(cyl_y(hy / 2 - 0.1, iy / 2 + 1, x, zm, p.tec_lead_d + 2 * c))
    return cuts


def build(p):
    hx, hy, ex, ey = _geom(p)
    zm = _zmid(p)
    x0, x1 = p.strap_x - p.strap_w / 2, p.strap_x + p.strap_w / 2
    z0, z1 = zm - p.strap_t / 2, zm + p.strap_t / 2
    parts = []
    if p.thermal_topology == "T2":
        for x, tag in zip(p.coolant_x, ("supply", "return")):
            parts.append(Part(f"coolant_line_{tag}", cyl_y(hy / 2, p.strap_end_y, x, zm, p.coolant_line_d), "tubing", "thermal", provisional=True,
                              notes="liquid-cooling line envelope from the cold plate, through the insulation and a shell hole; hose/tube, fitting and penetration seal NOT designed"))
        mx, my, mz = p.coolant_manifold
        xc = 0.5 * (p.coolant_x[0] + p.coolant_x[1])
        parts.append(Part("external_coolant_manifold", box(xc - mx / 2, xc + mx / 2, p.strap_end_y, p.strap_end_y + my, zm - mz / 2, zm + mz / 2), "aluminium", "thermal",
                          provisional=True, notes="external manifold / quick-connect ENVELOPE; pump, chiller or radiator, coolant and connector NOT selected"))
    else:
        parts.append(Part("hot_side_strap", box(x0, x1, hy / 2, p.strap_end_y, z0, z1), "copper", "thermal", provisional=True,
                          notes="copper strap from the heat block +Y face, through the insulation and a shell notch, to the external sink; contact resistance unknown; penetration seal NOT designed"))
        sx, sy, sz = p.sink_block
        parts.append(Part("external_sink_block", box(p.strap_x - sx / 2, p.strap_x + sx / 2, p.strap_end_y, p.strap_end_y + sy, zm - sz / 2, zm + sz / 2), "aluminium", "thermal",
                          provisional=True, notes="external finned-sink ENVELOPE outside the sealed enclosure; fin area, airflow or liquid cold plate NOT designed; mount not designed"))
    for i, x in enumerate(p.tec_lead_x):
        parts.append(Part(f"tec_lead_{i+1}", cyl_y(hy / 2, p.strap_end_y + 0.0, x, zm, p.tec_lead_d), "copper", "power", provisional=True,
                          notes="TEC power lead from the HOT side to an external terminal; gauge from the Joule/voltage-drop sweep; module current UNKNOWN. "
                                "role='power' (corrected 2026-11-16 from 'sensor'): these carry the TEC drive current, not a signal -- the "
                                "distinction is what lets the +Y-power / -Y-sensor EMI-separation invariant (docs/interface_control_port_map.md) be checked by role"))
    parts.append(Part("tec_terminal_block", box(min(p.tec_lead_x) - 4, max(p.tec_lead_x) + 4, p.strap_end_y, p.strap_end_y + 8, zm - 4, zm + 4), "peek", "power", provisional=True,
                      notes="external TEC power terminal envelope; connector not selected. role='power' (corrected 2026-11-16 from 'sensor')"))
    zs = 0.5 * (p.z_rail_top + p.z_rail_bottom)
    y_far = -(p.base[1] / 2 + 8.0)
    xs = (-p.cooled_length / 2 + 3.0, 0.0, p.cooled_length / 2 - 3.0)
    for i, x in enumerate(xs):
        if p.pt100_v0_exit_drop_mm > 0:
            # V0 nonfunctional cable routing only. Actual PT100 position is unchanged.
            # No real-wire bend radius, gland seal or strain relief is qualified.
            z_exit = zs - p.pt100_v0_exit_drop_mm
            y_turn = -ey / 2 + p.enclosure_rim_wall + 2.0
            mock_cable = (cyl_y(y_far, y_turn, x, z_exit, p.pt100_wire_d)
                          .union(cyl_z(z_exit, zs, x, y_turn, p.pt100_wire_d))
                          .union(cyl_y(y_turn, -p.rail_width / 2 - 4.0, x, zs, p.pt100_wire_d)))
        else:
            mock_cable = cyl_y(y_far, -p.rail_width / 2 - 4.0, x, zs, p.pt100_wire_d)
        parts.append(Part(f"pt100_cable_{('inlet', 'mid', 'outlet')[i]}", mock_cable, "tubing", "sensor", provisional=True,
                          notes="PT100 cable (4-wire) through the insulation pocket and a shell hole; manganin leads recommended; hole seal NOT designed"))
    parts.append(Part("pt100_terminal_block", box(min(xs) - 4, max(xs) + 4, y_far - 8, y_far, zs - 4, zs + 4), "peek", "sensor", provisional=True,
                      notes="external terminal envelope; connector not selected"))
    return parts
